import os
import sys
import textwrap
# Utilidad para generar PDFs y tickets de facturas, compras y remisiones.
from datetime import datetime
from xml.sax.saxutils import escape

import win32print

from utils import impresora
from utils.impresora import MARCA_GRANDE
from utils.marca import datos_negocio, lineas_contacto
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle,
    Paragraph, Spacer, Image
)

# ============================================================================
# MÓDULO DE GENERACIÓN DE FACTURAS, COMPRAS Y REMISIONES
# ============================================================================
# Este archivo se encarga de generar documentos (facturas de venta, compras,
# remisiones) en dos formatos:
#   1. PDF con formato de recibo/boleta de 58mm de ancho (usando ReportLab).
#   2. Ticket térmico RAW para impresoras XPrinter XP-58C (usando win32print).
#
# Flujo principal:
#   - generar_factura_pdf(): genera el PDF y opcionalmente imprime el ticket.
#   - imprimir_factura_datos(): imprime directamente el ticket térmico sin PDF.
#   - imprimir_ticket_termico(): bajo nivel, envía bytes RAW a la impresora.
#
# Dependencias externas:
#   - reportlab: para la generación del PDF.
#   - win32print: para la impresión directa en impresoras térmicas (Windows).
#
# Los documentos se guardan en OneDrive > GA BD Soft Factinven > Facturas.
# ============================================================================

# ---------------- CONSTANTES DE DISEÑO DEL TICKET ----------------
# Dimensiones físicas del ticket de 58mm
ANCHO_TICKET = 58 * mm          # Ancho total del papel térmico
MARGEN_TICKET = 5 * mm          # Margen izquierdo y derecho
ANCHO_CONTENIDO = ANCHO_TICKET - (MARGEN_TICKET * 2)  # Ancho útil para contenido

# Separadores visuales para imprimir en la térmica
LINEA_TICKET = "-" * 28         # Línea separadora para tickets de 28 caracteres
COLUMNAS_TERMICA = 32           # Ancho máximo en caracteres de la impresora
LINEA_TERMICA = "-" * COLUMNAS_TERMICA  # Línea separadora de 32 caracteres


def _ruta_recurso(ruta_relativa):
    """
    Resuelve la ruta absoluta de un recurso (ej. logo, imagen) buscándolo
    primero dentro de la carpeta App/ y luego en la raíz del proyecto.

    Parámetros:
        ruta_relativa (str): Ruta relativa al recurso (ej. "assets/logo_generico.png").

    Retorna:
        str: Ruta absoluta si se encontró, o la ruta original como fallback.
    """
    # Primero busco dentro de la carpeta App/ (un nivel arriba de utils/)
    base_app = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ruta_app = os.path.join(base_app, ruta_relativa)
    if os.path.exists(ruta_app):
        return ruta_app

    # Si no está ahí, busco en la raíz del proyecto (dos niveles arriba)
    base_proyecto = os.path.dirname(base_app)
    ruta_proyecto = os.path.join(base_proyecto, ruta_relativa)
    if os.path.exists(ruta_proyecto):
        return ruta_proyecto

    # Si no se encontró en ningún lado, devuelvo la ruta tal cual
    return ruta_relativa


def _carpeta_facturas(tipo=None):
    """
    Obtiene o crea la carpeta donde se guardan los PDFs generados.
    Organiza por subcarpeta según el tipo de documento.

    Parámetros:
        tipo (str, optional): Tipo de documento. Puede ser "compra",
            "remision" o cualquier otra cosa (que se tratará como "ventas").

    Retorna:
        str: Ruta absoluta a la carpeta correspondiente.
    """
    # Carpeta base donde se guardan los PDF generados por el sistema
    base = os.path.join(
        os.path.expanduser("~"),
        "OneDrive",
        "GA BD Soft Factinven",
        "Facturas"
    )

    # Determino la subcarpeta según el tipo de documento
    subcarpeta = ""
    if tipo:
        tipo = tipo.lower()
        if "compra" in tipo:
            subcarpeta = "compras"
        elif "remision" in tipo:
            subcarpeta = "remisiones"
        elif "cotizacion" in tipo:
            subcarpeta = "cotizaciones"
        else:
            subcarpeta = "ventas"

    carpeta = os.path.join(base, subcarpeta) if subcarpeta else base
    os.makedirs(carpeta, exist_ok=True)  # Creo la carpeta si no existe
    return carpeta


def _abrir_archivo(ruta):
    """Abre un archivo PDF con el visor predeterminado del sistema operativo."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(ruta)
    except Exception as err:
        print(f"No se pudo abrir el PDF: {err}")


def _buscar_impresora_xprinter(nombre_preferido="XP-58C"):
    """
    Busca entre las impresoras instaladas una XPrinter compatible.
    Primero busca el nombre exacto preferido, luego cualquier impresora
    que contenga "XP-58" o "XPRINTER" en su nombre.

    Parámetros:
        nombre_preferido (str): Nombre exacto de la impresora a buscar primero.

    Retorna:
        str: Nombre de la impresora encontrada, o el nombre preferido como fallback.
    """
    try:
        # Obtengo la lista de todas las impresoras locales y de red
        impresoras = win32print.EnumPrinters(
            win32print.PRINTER_ENUM_LOCAL
            | win32print.PRINTER_ENUM_CONNECTIONS
        )
    except Exception:
        return nombre_preferido

    # Extraigo solo los nombres de las impresoras
    nombres = [impresora[2] for impresora in impresoras]

    # Busco primero la impresora con el nombre exacto
    if nombre_preferido in nombres:
        return nombre_preferido

    # Si no la encuentro, busco cualquier impresora XPrinter
    for nombre in nombres:
        if "XP-58" in nombre.upper() or "XPRINTER" in nombre.upper():
            return nombre

    return nombre_preferido


def _nombre_usuario(usuario):
    """
    Extrae el nombre del usuario desde distintos formatos posibles.
    El usuario puede llegar como string, diccionario con diversas claves,
    o None.

    Parámetros:
        usuario: Puede ser str, dict con claves como 'nombre', 'usuario',
                 'username', 'user', o None.

    Retorna:
        str: Nombre del usuario o "-" si no se pudo determinar.
    """
    # Obtengo el nombre del usuario aunque llegue como diccionario o texto
    if not usuario:
        return "-"
    if isinstance(usuario, dict):
        return (
            usuario.get("nombre")
            or usuario.get("usuario")
            or usuario.get("username")
            or usuario.get("user")
            or "-"
        )
    return str(usuario)


def _moneda(valor):
    """
    Formatea un valor numérico como moneda colombiana sin decimales
    para ahorrar espacio en el ticket de 58mm.

    Parámetros:
        valor: Número a formatear.

    Retorna:
        str: Valor formateado como "$1.234.567" o "$0" si hay error.
    """
    # Formato de dinero para ticket de 58mm, sin decimales para ahorrar espacio
    try:
        return f"${float(valor):,.0f}"
    except Exception:
        return "$0"


def _cantidad_texto(cantidad):
    """
    Convierte una cantidad a texto, mostrando sin decimales si es entero.
    Ejemplo: 5.0 → "5", 5.5 → "5.5".

    Parámetros:
        cantidad: Número a convertir.

    Retorna:
        str: Representación textual de la cantidad.
    """
    return (
        str(int(cantidad))
        if isinstance(cantidad, (int, float)) and cantidad == int(cantidad)
        else str(cantidad)
    )


def _envolver(texto, ancho=COLUMNAS_TERMICA):
    """
    Divide un texto en líneas de un ancho máximo dado, usando word-wrap.
    Útil para ajustar nombres largos de productos al ancho del ticket.

    Parámetros:
        texto (str): Texto a dividir.
        ancho (int): Número máximo de caracteres por línea.

    Retorna:
        list[str]: Lista de líneas envueltas.
    """
    return textwrap.wrap(str(texto), width=ancho) or [""]


def _campo_ticket(etiqueta, valor, ancho=COLUMNAS_TERMICA):
    """
    Formatea un campo con etiqueta y valor para el ticket.
    Ejemplo: "Cliente: Juan Pérez", envuelto si es muy largo.

    Parámetros:
        etiqueta (str): Nombre del campo.
        valor (str): Valor del campo.

    Retorna:
        list[str]: Líneas formateadas del campo.
    """
    return _envolver(f"{etiqueta}: {valor}", ancho)


def _dinero_ticket(etiqueta, valor, ancho=COLUMNAS_TERMICA):
    """
    Formatea una línea de dinero con la etiqueta a la izquierda y el
    monto alineado a la derecha. Esto crea el alineado típico de tickets.

    Parámetros:
        etiqueta (str): Nombre del concepto (ej. "TOTAL:").
        valor: Monto numérico a formatear.

    Retorna:
        list[str]: Línea(s) formateadas con alineación derecha.
    """
    etiqueta = str(etiqueta)
    monto = _moneda(valor)
    espacio = ancho - len(etiqueta) - len(monto)

    # Si la etiqueta + monto no caben en una línea, las pongo en líneas separadas
    if espacio < 1:
        return [etiqueta[:ancho], monto.rjust(ancho)]

    return [f"{etiqueta}{' ' * espacio}{monto}"]


def _centrar_ticket(texto, ancho=COLUMNAS_TERMICA):
    """Centra un texto dentro del ancho del ticket."""
    return str(texto).center(ancho)


def _a_numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return 0.0


def _pie_ticket(diseno, es_venta):
    """Párrafos del final del ticket: el mensaje y las líneas que escribió el administrador."""
    mensaje = diseno["mensaje"] if es_venta else "Documento de remisión"
    return [t for t in (mensaje, *str(diseno["pie"] or "").splitlines()) if t.strip()]


def _crear_texto_ticket(
    id_factura,
    fecha_actual,
    etiqueta_documento,
    titulo_documento,
    nombre_cliente,
    doc_cliente,
    nombre_usuario,
    metodo_pago_txt,
    productos,
    total,
    dinero_recibido,
    cambio,
    mostrar_precios,
    es_mixto,
    efectivo=None,
    transferencia=None,
    es_copia=False,
    notas=None,
    envio=0,
    descuento=0,
    diseno=None,
    marcas=False,
):
    """
    Construye el texto completo del ticket térmico línea por línea.

    Este es el corazón de la impresión térmica: genera un bloque de texto
    formateado con los datos de la factura que se enviaráRAW a la impresora.

    Parámetros:
        id_factura (int): Número/ID de la factura.
        fecha_actual (str): Fecha formateada como "dd/mm/yyyy HH:MM AM/PM".
        etiqueta_documento (str): "Factura" o "Remision".
        titulo_documento (str): Título grande del documento.
        nombre_cliente (str): Nombre del cliente.
        doc_cliente (str): Número de documento del cliente.
        nombre_usuario (str): Nombre del cajero/vendedor.
        metodo_pago_txt (str): Texto del método de pago.
        productos (list[dict]): Lista de productos vendidos, cada uno con
            nombre, cantidad, unidad, precio, subtotal, id.
        total (float): Total de la venta.
        dinero_recibido (float): Dinero recibido del cliente.
        cambio (float): Cambio a devolver.
        mostrar_precios (bool): Si es False, oculta montos (usado en remisiones).
        es_mixto (bool): True si el pago es mixto (efectivo + transferencia).
        efectivo (float, optional): Monto pagado en efectivo.
        transferencia (float, optional): Monto pagado por transferencia.
        es_copia (bool): Si es True, agrega el sello "COPIA" al ticket.
        notas (str, optional): Notas de la venta, ya como texto plano.
        diseno (dict, optional): Diseño del ticket; por defecto, el guardado (utils/impresora.py).

    Retorna:
        str: Texto completo del ticket con saltos de línea \r\n.
    """
    diseno = impresora.normalizar(diseno or impresora.diseno())  # a medias o con valores raros: se completa
    ancho = impresora.columnas(diseno["papel"], diseno["letra"])
    linea = {"guion": "-", "igual": "=", "punto": ".", "espacio": ""}[diseno["separador"]] * ancho

    def envolver(texto, ancho=ancho):
        return _envolver(texto, ancho)

    def campo(etiqueta, valor):
        return _campo_ticket(etiqueta, valor, ancho)

    def dinero(etiqueta, valor):
        return _dinero_ticket(etiqueta, valor, ancho)

    def alinear(texto, ancho=ancho):
        t = str(texto)
        return {"centro": t.center(ancho).rstrip(), "izquierda": t, "derecha": t.rjust(ancho)}[diseno["alinear"]]

    negocio = datos_negocio()
    titulo = diseno["titulo"].strip() if mostrar_precios and etiqueta_documento == "Factura" else ""
    lineas = [alinear(titulo or titulo_documento)]
    if es_copia:
        lineas.append(alinear("COPIA"))
    if diseno["nombre_grande"]:  # el doble de ancho: caben la mitad de letras y se centra en esa mitad
        lineas.extend((MARCA_GRANDE if marcas else "") + alinear(l, ancho // 2) for l in envolver(negocio["nombre"], ancho // 2))
    else:
        lineas.extend(alinear(l) for l in envolver(negocio["nombre"]))
    extra = [l for l in diseno["encabezado"].splitlines() if l.strip()]
    for dato in (diseno["eslogan"] and negocio["eslogan"], *extra,
                 diseno["nit"] and negocio["nit"] and f"NIT {negocio['nit']}",
                 diseno["direccion"] and negocio["direccion"], diseno["ciudad"] and negocio["ciudad"],
                 diseno["telefono"] and negocio["telefono"],
                 diseno["whatsapp"] and negocio["whatsapp"] and f"WhatsApp {negocio['whatsapp']}",
                 diseno["correo"] and negocio["correo"], diseno["red"] and negocio["red"]):
        if dato:
            lineas.extend(alinear(l) for l in envolver(dato))

    # --- Bloques: cada uno con su contenido; el orden y los separadores se arman al final ---
    venta = []
    if diseno["numero"]:
        venta.extend(campo(etiqueta_documento, f"{id_factura:04d}"))
    if diseno["fecha"]:
        venta.extend(campo("Fecha", fecha_actual))
    if diseno["cliente"]:
        venta.extend(campo("Cliente", nombre_cliente))
        if diseno["doc_cliente"]:
            venta.extend(campo("Documento", doc_cliente))
    if diseno["cajero"]:
        venta.extend(campo("Atendido por", nombre_usuario))
    if mostrar_precios:
        if diseno["metodo"]:
            venta.extend(campo("Pago", metodo_pago_txt))
    elif metodo_pago_txt != "-":
        venta.extend(campo("Motivo", metodo_pago_txt))  # en remisiones se muestra "Motivo" en vez de "Pago"
    if mostrar_precios and es_mixto:
        venta.extend(dinero("Efectivo:", efectivo or 0))
        venta.extend(dinero("Transferencia:", transferencia or 0))

    articulos = []
    for p in productos:
        nombre = str(p.get("nombre", "-"))
        cantidad = p.get("cantidad", 1)
        unidad = str(p.get("unidad", "UND"))
        if diseno["codigo"]:
            nombre = f"{nombre} Cod: {p.get('id', '-')}"
        articulos.extend([""] * diseno["espacio_prod"])
        if diseno["compacto"]:  # una línea: cantidad y nombre a la izquierda, importe a la derecha
            importe = _moneda(p.get("subtotal", 0)) if mostrar_precios else ""
            izquierda = envolver(f"{_cantidad_texto(cantidad)} {unidad} {nombre}", max(ancho - len(importe) - 1, 8))
            if importe and len(izquierda[0]) + len(importe) < ancho:
                articulos.append(izquierda[0].ljust(ancho - len(importe)) + importe)
                articulos.extend(izquierda[1:])
            else:  # el importe no cabe junto al nombre: va solo, a la derecha
                articulos.extend(izquierda)
                articulos.extend([importe.rjust(ancho)] if importe else [])
        else:
            articulos.extend(envolver(nombre))
            if mostrar_precios:  # cantidad x precio = subtotal
                articulos.extend(envolver(f"{_cantidad_texto(cantidad)} {unidad} x {_moneda(p.get('precio', 0))} = {_moneda(p.get('subtotal', 0))}"))
            else:
                articulos.extend(campo("Cantidad", f"{_cantidad_texto(cantidad)} {unidad}"))  # remisión: solo la cantidad
    productos_txt = ["PRODUCTOS", *articulos]
    if diseno["articulos"]:
        unidades = sum(_a_numero(p.get("cantidad")) for p in productos)
        productos_txt.extend(["", *campo("Artículos", _cantidad_texto(unidades))])

    notas_txt = []
    if notas and diseno["notas"]:
        notas_txt = ["NOTAS"]
        for parrafo in str(notas).strip().splitlines():
            notas_txt.extend(envolver(parrafo))

    totales = []
    if mostrar_precios:
        if diseno["subtotal"]:
            totales.extend(dinero("Subtotal:", sum(p.get("subtotal", 0) for p in productos)))
        if diseno["descuento"]:
            totales.extend(dinero("Descuento:", descuento))
        if envio > 0:
            totales.extend(dinero("Envío:", envio))
        totales.extend(dinero("TOTAL:", total))
        if es_mixto:  # desglose de pago mixto en la sección de totales
            totales.extend(dinero("Efectivo:", efectivo or 0))
            totales.extend(dinero("Transferencia:", transferencia or 0))
        if diseno["recibido"]:
            totales.extend(dinero("Recibido:", dinero_recibido))
        if diseno["cambio"]:
            totales.extend(dinero("Cambio:", cambio))

    bloques = {"venta": venta, "productos": productos_txt, "notas": notas_txt, "totales": totales}
    lineas.append(linea)
    for i, nombre_bloque in enumerate([b for b in diseno["orden"].split(",") if bloques[b]]):
        if i:
            lineas.append(linea)
        lineas.extend(bloques[nombre_bloque])

    # --- Pie de página (Admin > Impresión) ---
    lineas.append(linea)
    for parrafo in _pie_ticket(diseno, mostrar_precios):
        lineas.extend(l.center(ancho).rstrip() for l in envolver(parrafo))
    lineas.extend([""] * diseno["lineas_fin"])

    return "\r\n".join(lineas)


def _en_efectivo(metodo, es_mixto, efectivo) -> bool:
    """True si la venta entra plata a la caja en efectivo (para abrir el cajón)."""
    return "efectivo" in str(metodo).lower() or (es_mixto and _a_numero(efectivo) > 0)


def imprimir_ticket_termico(texto_ticket, nombre_impresora=None, con_logo=True, abrir_cajon=False, una_copia=False):
    """
    Imprime el ticket en la impresora elegida en Admin > Impresión para este computador
    (o en una XPrinter, si no se ha elegido). True si salió; nunca lanza.
    """
    try:
        nombre = nombre_impresora or impresora.de_este_equipo()[0] or _buscar_impresora_xprinter()
        estilo = impresora.diseno()
        if una_copia:  # reimpresiones: las copias de Admin > Impresión son para la venta recién cobrada
            estilo = dict(estilo, copias=1)
        return impresora.imprimir(texto_ticket, nombre, estilo, con_logo, abrir_cajon=abrir_cajon)
    except Exception as err:
        print(f"No se pudo imprimir el ticket: {err}")
        return False


def imprimir_factura_datos(
    id_factura,
    cliente,
    usuario,
    productos,
    total,
    metodo_pago,
    dinero_recibido,
    cambio,
    nombre_impresora=None,
    efectivo=None,
    transferencia=None,
    titulo_documento="FACTURA DE VENTA",
    mostrar_precios=True,
    fecha_actual=None,
    es_copia=False,
    notas=None,
    envio=0,
    descuento=0,
):
    """
    Punto de entrada principal para imprimir un ticket térmico directamente
    (sin generar PDF previo).

    Recibe todos los datos de la factura, los formatea en un ticket de texto
    y lo envía a la impresora térmica.

    Parámetros:
        id_factura (int): Número de la factura.
        cliente (dict): Datos del cliente (nombre, documento, etc.).
        usuario: Datos del vendedor/cajero.
        productos (list[dict]): Lista de productos vendidos.
        total (float): Total de la venta.
        metodo_pago: Método de pago (str o dict con tipo, efectivo, transferencia).
        dinero_recibido (float): Dinero recibido del cliente.
        cambio (float): Cambio a entregar.
        nombre_impresora (str, optional): Impresora a usar.
        efectivo (float, optional): Monto en efectivo (para pago mixto).
        transferencia (float, optional): Monto por transferencia.
        titulo_documento (str): Título del documento.
        mostrar_precios (bool): False para remisiones (oculta montos).
        fecha_actual (str, optional): Fecha personalizada en formato "%Y-%m-%d %H:%M:%S".
        es_copia (bool): True si es una copia del documento.

    Retorna:
        bool: True si se imprimió correctamente, False si hubo error.
    """
    # Proceso el método de pago: puede llegar como string o como diccionario
    metodo_pago_txt = str(metodo_pago) if metodo_pago is not None else "-"
    if isinstance(metodo_pago, dict):
        # Si no se pasaron montos por separado, los extraigo del diccionario
        if efectivo is None:
            efectivo = metodo_pago.get("efectivo")
        if transferencia is None:
            transferencia = metodo_pago.get("transferencia")
        metodo_pago_txt = metodo_pago.get("tipo", "Mixto")

    es_mixto = "mixto" in metodo_pago_txt.lower()

    # Proceso la fecha: la convierto de formato ISO a formato legible
    if fecha_actual:
        try:
            fecha_actual = datetime.strptime(str(fecha_actual), "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %I:%M %p")
        except Exception:
            fecha_actual = str(fecha_actual)
    else:
        fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")

    # Extraigo los datos del cliente, con valores por defecto
    nombre_cliente = "Consumidor final"
    doc_cliente = "-"
    if cliente:
        nombre_cliente = cliente.get("nombre", "Consumidor final")
        doc_cliente = (
            cliente.get("documento")
            or cliente.get("cedula")
            or cliente.get("id_cliente")
            or "-"
        )

    # Genero el texto del ticket y lo envío a la impresora
    texto_ticket = _crear_texto_ticket(
        id_factura=id_factura,
        fecha_actual=fecha_actual,
        etiqueta_documento="Remision" if "remision" in titulo_documento.lower() else "Factura",
        titulo_documento=titulo_documento,
        nombre_cliente=nombre_cliente,
        doc_cliente=doc_cliente,
        nombre_usuario=_nombre_usuario(usuario),
        metodo_pago_txt=metodo_pago_txt,
        productos=productos,
        total=total,
        dinero_recibido=dinero_recibido,
        cambio=cambio,
        mostrar_precios=mostrar_precios,
        es_mixto=es_mixto,
        efectivo=efectivo,
        transferencia=transferencia,
        es_copia=es_copia,
        notas=notas,
        envio=envio,
        descuento=descuento,
        marcas=True,
    )
    return imprimir_ticket_termico(texto_ticket, nombre_impresora, abrir_cajon=not es_copia and _en_efectivo(metodo_pago_txt, es_mixto, efectivo),
                                   una_copia=es_copia)


def generar_factura_pdf(
    id_factura,
    cliente,
    usuario,
    productos,
    total,
    metodo_pago,
    dinero_recibido,
    cambio,
    abrir=True,
    logo_path=None,
    efectivo=None,
    transferencia=None,
    titulo_documento="FACTURA DE VENTA",
    prefijo_archivo="factura",
    mostrar_precios=True,
    notas=None,
    envio=0,
    descuento=0,
):
    """
    Genera un PDF con formato de recibo/boleta de 58mm y opcionalmente
    imprime el ticket térmico.

    Este es el flujo principal de generación de documentos. Crea un PDF
    con ReportLab con todos los datos de la factura, y luego intenta
    imprimir el ticket térmico. Si la impresora no está disponible,
    abre el PDF en el visor del sistema.

    Parámetros:
        id_factura (int): Número de la factura.
        cliente (dict): Datos del cliente.
        usuario: Datos del vendedor/cajero.
        productos (list[dict]): Lista de productos vendidos.
        total (float): Total de la venta.
        metodo_pago: Método de pago (str o dict).
        dinero_recibido (float): Dinero recibido.
        cambio (float): Cambio a entregar.
        abrir (bool): Si True, intenta imprimir o abrir el PDF automáticamente.
        logo_path (str): Ruta relativa al logo de la empresa.
        efectivo (float, optional): Monto en efectivo.
        transferencia (float, optional): Monto por transferencia.
        titulo_documento (str): Título del documento.
        prefijo_archivo (str): Prefijo para el nombre del archivo PDF
            (ej. "factura", "compra", "remision").
        mostrar_precios (bool): False para remisiones.

    Retorna:
        str o None: Ruta del PDF generado, o None si hubo error.
    """
    try:
        # Creo la carpeta de destino si no existe
        carpeta = _carpeta_facturas(prefijo_archivo)
        ruta_pdf = os.path.join(carpeta, f"{prefijo_archivo}_{id_factura:04d}.pdf")

        # Alto dinamico aproximado segun cantidad de productos
        alto_ticket = max(160 * mm, (120 + len(productos) * 18) * mm)

        # Creo el documento PDF con dimensiones de ticket de 58mm
        doc = SimpleDocTemplate(
            ruta_pdf,
            pagesize=(ANCHO_TICKET, alto_ticket),
            leftMargin=MARGEN_TICKET,
            rightMargin=MARGEN_TICKET,
            topMargin=4 * mm,
            bottomMargin=4 * mm,
        )

        estilos = getSampleStyleSheet()

        # ---------------- ESTILOS DE PÁRRAFO ----------------
        # Estos estilos definen la tipografía y alineación de cada
        # tipo de texto en el PDF del ticket.

        estilo_titulo = ParagraphStyle(
            "titulo_ticket",
            parent=estilos["Title"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=9,
            alignment=1,           # 1 = centrado
            spaceAfter=2,
        )

        estilo_centro = ParagraphStyle(
            "centro_ticket",
            parent=estilos["Normal"],
            fontName="Helvetica",
            fontSize=6,
            leading=7,
            alignment=1,           # centrado
        )

        estilo_normal = ParagraphStyle(
            "normal_ticket",
            parent=estilos["Normal"],
            fontName="Helvetica",
            fontSize=6,
            leading=7,
        )

        estilo_bold = ParagraphStyle(
            "bold_ticket",
            parent=estilo_normal,
            fontName="Helvetica-Bold",
        )

        elementos = []

        # ---------------- ENCABEZADO DEL PDF ----------------

        # Logo pequeño centrado en la parte superior
        negocio = datos_negocio()
        logo_resuelto = _ruta_recurso(logo_path or negocio["logo"])
        if os.path.exists(logo_resuelto):
            try:
                elementos.append(Image(logo_resuelto, width=18 * mm, height=18 * mm, hAlign="CENTER"))
                elementos.append(Spacer(1, 2 * mm))
            except Exception:
                pass

        # Título del documento y nombre del sistema
        elementos.append(Paragraph(titulo_documento, estilo_titulo))
        elementos.append(Paragraph(escape(negocio["nombre"]), estilo_centro))
        if negocio["eslogan"]:
            elementos.append(Paragraph(escape(negocio["eslogan"]), estilo_centro))
        for detalle in lineas_contacto(negocio):
            elementos.append(Paragraph(escape(detalle), estilo_centro))
        elementos.append(Paragraph(LINEA_TICKET, estilo_centro))

        fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")

        # ---------------- DATOS DEL CLIENTE ----------------

        nombre_cliente = "Consumidor final"
        doc_cliente = "-"

        if cliente:
            nombre_cliente = cliente.get("nombre", "Consumidor final")
            doc_cliente = (
                cliente.get("documento")
                or cliente.get("cedula")
                or cliente.get("id_cliente")
                or "-"
            )

        # ---------------- DATOS DEL USUARIO ----------------

        nombre_usuario = _nombre_usuario(usuario)

        # ---------------- METODO DE PAGO ----------------

        metodo_pago_txt = str(metodo_pago) if metodo_pago is not None else "-"
        es_mixto = "mixto" in metodo_pago_txt.lower()

        # Si el metodo de pago llega como diccionario, saco los montos de ahi
        if isinstance(metodo_pago, dict):
            if efectivo is None:
                efectivo = metodo_pago.get("efectivo")
            if transferencia is None:
                transferencia = metodo_pago.get("transferencia")
            metodo_pago_txt = metodo_pago.get("tipo", "Mixto")
            es_mixto = True

        # Agrego los campos de encabezado al PDF
        etiqueta_documento = "Remision" if "remision" in titulo_documento.lower() else "Factura"
        elementos.append(Paragraph(f"<b>{etiqueta_documento}:</b> {id_factura:04d}", estilo_normal))
        elementos.append(Paragraph(f"<b>Fecha:</b> {fecha_actual}", estilo_normal))
        elementos.append(Paragraph(f"<b>Cliente:</b> {nombre_cliente}", estilo_normal))
        elementos.append(Paragraph(f"<b>Documento:</b> {doc_cliente}", estilo_normal))
        elementos.append(Paragraph(f"<b>Atendido por:</b> {nombre_usuario}", estilo_normal))
        if mostrar_precios:
            elementos.append(Paragraph(f"<b>Pago:</b> {metodo_pago_txt}", estilo_normal))
        elif metodo_pago_txt != "-":
            elementos.append(Paragraph(f"<b>Motivo:</b> {metodo_pago_txt}", estilo_normal))

        # Si es pago mixto, muestro el desglose de efectivo y transferencia
        if mostrar_precios and es_mixto:
            # En pago mixto muestro separado cuanto fue en efectivo y transferencia
            efectivo_val = float(efectivo) if efectivo is not None else 0.0
            transferencia_val = float(transferencia) if transferencia is not None else 0.0
            elementos.append(Paragraph(f"<b>Efectivo:</b> {_moneda(efectivo_val)}", estilo_normal))
            elementos.append(Paragraph(f"<b>Transferencia:</b> {_moneda(transferencia_val)}", estilo_normal))

        elementos.append(Paragraph(LINEA_TICKET, estilo_centro))
        elementos.append(Paragraph("PRODUCTOS", estilo_bold))

        # ---------------- SECCIÓN DE PRODUCTOS ----------------

        # Productos en formato angosto: cada producto ocupa 3 líneas
        for p in productos:
            # Tomo los mismos campos que se cargan desde vender.py y buscarProducto.py
            nombre = str(p.get("nombre", "-"))
            cantidad = p.get("cantidad", 1)
            unidad = str(p.get("unidad", "UND"))
            precio = p.get("precio", 0)
            subtotal = p.get("subtotal", 0)
    
            cantidad_txt = _cantidad_texto(cantidad)

            elementos.append(Spacer(1, 1 * mm))
            elementos.append(Paragraph(f"<b>{nombre}</b> Cod: {p.get('id', '-')}", estilo_normal))
            if mostrar_precios:
                elementos.append(Paragraph(f"{cantidad_txt} {unidad} x {_moneda(precio)} = {_moneda(subtotal)}", estilo_normal))
            else:
                elementos.append(Paragraph(f"Cantidad: {cantidad_txt} {unidad}", estilo_normal))


        elementos.append(Paragraph(LINEA_TICKET, estilo_centro))

        # ---------------- NOTAS ----------------

        if notas:
            elementos.append(Paragraph("NOTAS", estilo_bold))
            elementos.append(Paragraph(escape(str(notas).strip()).replace("\n", "<br/>"), estilo_normal))
            elementos.append(Paragraph(LINEA_TICKET, estilo_centro))

        # ---------------- SECCIÓN DE TOTALES ----------------

        if mostrar_precios:
            subtotal_calc = sum(p.get("subtotal", 0) for p in productos)

            # Armo la tabla de totales como lista de filas [etiqueta, valor]
            totales = [
                ["Subtotal:", _moneda(subtotal_calc)],
                ["Descuento:", _moneda(descuento)],
            ]
            if envio > 0:
                totales.append(["Envío:", _moneda(envio)])
            fila_total = len(totales)  # la fila TOTAL se corre si hay envío
            totales.append(["TOTAL:", _moneda(total)])

            # Si es pago mixto, agrego el desglose en la tabla de totales
            if es_mixto:
                efectivo_val = float(efectivo) if efectivo is not None else 0.0
                transferencia_val = float(transferencia) if transferencia is not None else 0.0
                totales.append(["Efectivo:", _moneda(efectivo_val)])
                totales.append(["Transferencia:", _moneda(transferencia_val)])

            totales.append(["Recibido:", _moneda(dinero_recibido)])
            totales.append(["Cambio:", _moneda(cambio)])

            # Creo la tabla de totales con formato destacado para el TOTAL
            tabla_totales = Table(
                totales,
                colWidths=[18 * mm, ANCHO_CONTENIDO - (18 * mm)],
            )
            tabla_totales.setStyle(TableStyle([
                ("FONTSIZE", (0, 0), (-1, -1), 6),
                ("FONTNAME", (0, fila_total), (-1, fila_total), "Helvetica-Bold"),  # TOTAL en negrita
                ("FONTSIZE", (0, fila_total), (-1, fila_total), 8),                  # TOTAL más grande
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),               # Montos a la derecha
                ("LINEABOVE", (0, fila_total), (-1, fila_total), 0.7, colors.black), # Línea sobre TOTAL
                ("LINEBELOW", (0, fila_total), (-1, fila_total), 0.7, colors.black),# Línea bajo TOTAL
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            elementos.append(tabla_totales)

        # ---------------- PIE DE PÁGINA ----------------

        elementos.append(Spacer(1, 4 * mm))
        for parrafo in _pie_ticket(impresora.diseno(), mostrar_precios):
            elementos.append(Paragraph(escape(parrafo), estilo_centro))

        # Construyo el PDF
        doc.build(elementos)

        # Si se pidió abrir/imprimir, intento imprimir el ticket térmico
        if abrir:
            texto_ticket = _crear_texto_ticket(
                id_factura=id_factura,
                fecha_actual=fecha_actual,
                etiqueta_documento=etiqueta_documento,
                titulo_documento=titulo_documento,
                nombre_cliente=nombre_cliente,
                doc_cliente=doc_cliente,
                nombre_usuario=nombre_usuario,
                metodo_pago_txt=metodo_pago_txt,
                productos=productos,
                total=total,
                dinero_recibido=dinero_recibido,
                cambio=cambio,
                mostrar_precios=mostrar_precios,
                es_mixto=es_mixto,
                efectivo=efectivo,
                transferencia=transferencia,
                notas=notas,
                envio=envio,
                descuento=descuento,
                marcas=True,
            )
            # Si la impresión térmica falla, abro el PDF en el visor
            if not imprimir_ticket_termico(texto_ticket, abrir_cajon=_en_efectivo(metodo_pago_txt, es_mixto, efectivo)):
                _abrir_archivo(ruta_pdf)

        return ruta_pdf

    except Exception as err:
        print(f"Error generando PDF: {err}")
        import traceback
        traceback.print_exc()
        return None


# ---------------- CIERRE DE CAJA ----------------


def texto_cierre(resumen, usuario, turno, ancho=COLUMNAS_TERMICA):
    """Líneas del ticket de cierre de caja (las usan la impresora, el diálogo y el PDF)."""

    def plata(valor):
        valor = float(valor or 0)
        return f"-${-valor:,.0f}" if valor < 0 else f"${valor:,.0f}"

    def fila(etiqueta, valor):
        etiqueta = str(etiqueta)[:ancho - len(valor) - 1]
        return etiqueta + valor.rjust(ancho - len(etiqueta))

    def fecha(f):
        return f.strftime("%d/%m/%Y %H:%M") if hasattr(f, "strftime") else str(f or "-")

    negocio = datos_negocio()
    lineas = [l.center(ancho) for l in textwrap.wrap(str(negocio["nombre"]), ancho)]
    lineas += ["CIERRE DE CAJA".center(ancho), "-" * ancho]
    lineas += textwrap.wrap(f"Turno: #{turno.get('id_turno', '-')}  Cajero: {_nombre_usuario(usuario)}", ancho)
    lineas += [f"Apertura: {fecha(turno.get('apertura'))}", f"Cierre:   {fecha(turno.get('cierre') or datetime.now())}",
               fila("Base:", plata(resumen["base"])), "-" * ancho, "VENTAS POR METODO"]
    for metodo, d in resumen["por_metodo"].items():
        lineas.append(fila(f"{metodo} ({d['cantidad']})", plata(d["total"])))
    if "Mixto" in resumen["por_metodo"]:
        lineas += [fila("  En efectivo", plata(resumen["mixto_efectivo"])),
                   fila("  En transf.", plata(resumen["mixto_transferencia"]))]
    web, anuladas, dev = resumen["web"], resumen["anuladas"], resumen["devoluciones"]
    lineas += [fila(f"Pedidos web ({web['cantidad']})", plata(web["total"])),
               fila("  En efectivo", plata(web["efectivo"])),
               fila(f"Anuladas ({anuladas['cantidad']})", plata(anuladas["total"])),
               fila(f"Devoluciones ({dev['cantidad']})", plata(dev["efectivo"])), "-" * ancho,
               fila("Esperado:", plata(resumen["esperado_efectivo"]))]
    contado, diferencia = resumen.get("contado"), resumen.get("diferencia")
    lineas.append(fila("Contado:", "sin conteo" if contado is None else plata(contado)))
    lineas.append(fila("Diferencia:", "-" if diferencia is None else plata(diferencia)))
    return lineas


def imprimir_cierre(resumen, usuario, turno):
    """Imprime el cierre en la térmica. True si salió."""
    ancho = impresora.columnas(impresora.de_este_equipo()[1])
    return imprimir_ticket_termico("\r\n".join(texto_cierre(resumen, usuario, turno, ancho)) + "\r\n\r\n\r\n",
                                   con_logo=False)


def generar_cierre_pdf(resumen, usuario, turno, abrir=False):
    """PDF de 58 mm del cierre (respaldo sin impresora). Devuelve la ruta o None si falló."""
    try:
        from reportlab.platypus import Preformatted
        lineas = texto_cierre(resumen, usuario, turno)
        ruta = os.path.join(_carpeta_facturas("cierre"), f"cierre_{int(turno.get('id_turno') or 0):04d}.pdf")
        estilo = ParagraphStyle("cierre", fontName="Courier", fontSize=6.5, leading=8)  # Courier: 32 columnas caben en el ancho útil
        doc = SimpleDocTemplate(ruta, pagesize=(ANCHO_TICKET, len(lineas) * 8 + 40),
                                leftMargin=MARGEN_TICKET, rightMargin=MARGEN_TICKET, topMargin=4 * mm, bottomMargin=4 * mm)
        doc.build([Preformatted("\n".join(lineas), estilo)])
        if abrir:
            _abrir_archivo(ruta)
        return ruta
    except Exception as err:
        print(f"Error al generar el PDF del cierre: {err}")
        return None
