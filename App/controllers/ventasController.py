"""
Controlador de Ventas
======================
Módulo encargado de toda la lógica de negocio relacionada con el módulo de ventas
del punto de venta (POS). Gestiona la creación, consulta, edición y eliminación
de facturas de venta.

Responsabilidades principales:
- Preparar y validar productos antes de agregarlos a la venta.
- Calcular subtotales, descuentos y totales de la venta.
- Confirmar una venta: guardar en BD y generar el PDF de la factura.
- Cargar facturas existentes para consulta o reimpresión.
- Listar y eliminar facturas registradas.

Flujo típico de una venta:
1. El usuario agrega productos uno a uno (agregar_producto_a_venta).
2. Puede modificar cantidades y descuentos (actualizar_cantidad_producto,
   actualizar_descuento_producto).
3. Al confirmar, se llama a confirmar_factura que guarda en BD y genera el PDF.
4. La factura puede consultarse después con cargar_factura.
"""

from datetime import datetime
import json
import math
from models.ventasModel import (

# Controlador de ventas.
# Aquí van las reglas de negocio relacionadas con facturas, totales y carga de datos.    
    obtener_todas_facturas,
    obtener_factura_por_id,
    obtener_detalles_factura,
    obtener_cliente_por_id,
    obtener_producto_por_id,
    eliminar_factura,
    guardar_factura,
    obtener_presentaciones,
    obtener_pedidos_por_entrega,
    entregar_pedido,
    resumen_pedido,
)
from models import bitacoraModel, cajaModel, ventasModel
from controllers import cajaController, cotizacionesController
from utils.permisos import tope_descuento
from utils.generarFactura import generar_factura_pdf, imprimir_factura_datos

from datetime import datetime as _datetime


# ---------------------------------------------------
# Calcula el precio final de un producto aplicando la
# oferta vigente (reglas idénticas a las de la web)
# ---------------------------------------------------
def calcular_precio_oferta(precio, descuento=0, fecha_inicio=None, fecha_fin=None):
    """
    Calcula el precio final de un producto aplicando su descuento de oferta
    siempre y cuando la oferta esté vigente.

    Reglas (idénticas a las del marketplace web):
      - descuento <= 0  -> se devuelve el precio normal (sin oferta).
      - si la fecha actual está FUERA del rango [fecha_inicio, fecha_fin]
        (alguno definido) -> se devuelve el precio normal.
      - si la oferta está vigente:
            precio_final = precio * (1 - descuento / 100)

    El descuento se aplica sobre el precio unitario ANTES de cualquier
    conversión de presentación (el precio de una caja = precio unidad * factor).

    Args:
        precio (int|float): Precio unitario (precio base del producto).
        descuento (int|float): Porcentaje de descuento (0 = sin oferta).
        fecha_inicio (datetime|str|None): Inicio de vigencia (None = sin límite).
        fecha_fin (datetime|str|None): Fin de vigencia (None = sin límite).

    Returns:
        float: Precio final con oferta aplicada (o el precio normal).
    """
    try:
        precio = float(precio)
        descuento = float(descuento or 0)
    except (TypeError, ValueError):
        return float(precio or 0)

    # Sin descuento -> precio normal
    if descuento <= 0:
        return precio

    ahora = _datetime.now()

    def a_fecha(valor):
        if valor is None:
            return None
        if isinstance(valor, _datetime):
            return valor
        if isinstance(valor, str):
            try:
                return _datetime.strptime(valor, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                try:
                    return _datetime.strptime(valor, "%Y-%m-%dT%H:%M:%S")
                except ValueError:
                    return _datetime.strptime(valor, "%Y-%m-%d %H:%M:%S.%f")
        return None

    inicio = a_fecha(fecha_inicio)
    fin = a_fecha(fecha_fin)

    # Si la fecha actual está fuera del rango -> precio normal
    if inicio is not None and ahora < inicio:
        return precio
    if fin is not None and ahora > fin:
        return precio

    # Oferta vigente
    return round(precio * (1 - descuento / 100), 2)


# ---------------------------------------------------
# Entrega de un pedido web completo (F9)
# ---------------------------------------------------
def entregar_pedido_web(id_pedido, usuario, lineas_vistas=None):
    """
    Entrega el pedido (el modelo valida y guarda todo en una transacción) y
    después genera el ticket. Si la impresión falla, la venta ya quedó
    guardada y se puede reimprimir desde Consultar (F6/F7).

    Returns:
        dict: {'id_venta', 'resumen', 'pedido', 'impreso': bool, 'ruta_pdf': str|None}.
        Si no se imprimió, ruta_pdf es el PDF generado (sin abrir) para ofrecerlo.
    Raises:
        ValueError: con el mensaje para el cajero si ya no se puede entregar.
    """
    # Sin turno abierto solo se entregan pedidos que no son en efectivo (lo rechaza el modelo)
    turno = cajaModel.turno_abierto(usuario.get("id_usuario", 1))
    resultado = entregar_pedido(id_pedido, usuario.get("id_usuario", 1), lineas_vistas,
                                id_turno=turno["id_turno"] if turno else None)
    pedido, resumen = resultado["pedido"], resultado["resumen"]

    # La venta ya está guardada: nada de aquí en adelante puede lanzar
    try:
        if resultado["id_cliente"] is not None:
            try:
                cliente = obtener_cliente_por_id(resultado["id_cliente"]) or {}
            except Exception as err:
                print(f"Pedido #{id_pedido}: no se leyó el cliente para el ticket: {err}")
                cliente = {}
        else:
            cliente = {"nombre": pedido.get("nombre_cliente") or "Consumidor final"}

        productos_ticket = [
            {
                "id": l.get("codigo"),
                "nombre": l["nombre"],
                "cantidad": l["cantidad_presentacion"],
                "unidad": l["nombre_presentacion"],
                "precio": l["precio_presentacion"],
                "subtotal": l["subtotal"],
            }
            for l in resumen["lineas"]
        ]
        ticket = dict(
            cliente=cliente,
            productos=productos_ticket,
            total=resumen["total"],
            metodo_pago=f"Pedido web #{id_pedido} ({pedido.get('metodo_pago') or 'pagado'})",
            dinero_recibido=resumen["total"],
            cambio=0,
            envio=resumen["envio"],
            descuento=resumen["descuento"],
        )
        impreso, ruta_pdf = imprimir_o_ofrecer_pdf(resultado["id_venta"], usuario, ticket)
    except Exception as err:
        print(f"Pedido #{id_pedido} entregado, pero falló la impresión: {err}")
        impreso, ruta_pdf = False, None
    return dict(resultado, impreso=impreso, ruta_pdf=ruta_pdf)


# ---------------------------------------------------
# Calcula el total general sumando los subtotales
# de todos los productos agregados a la venta
# ---------------------------------------------------
def calcular_total(productos):
    """
    Suma el campo 'subtotal' de cada producto en la lista.

    Args:
        productos (list[dict]): Lista de productos en la venta. Cada dict debe
            tener la clave 'subtotal' con el valor ya calculado.

    Returns:
        float: Suma de todos los subtotales (total de la venta antes de redondeos).
    """
    return sum(
        p.get("subtotal", 0)
        for p in productos
    )


# ---------------------------------------------------
# Formatea la cantidad para que si es un número entero
# no muestre decimales innecesarios
# ---------------------------------------------------
def formatear_cantidad(cantidad):
    """
    Convierte una cantidad numérica a string legible.

    Si la cantidad es un número entero (por ejemplo 5.0), retorna '5'.
    Si tiene decimales relevantes (por ejemplo 2.5), los muestra hasta 3
    decimales, eliminando ceros a la derecha.

    Args:
        cantidad (int|float): La cantidad a formatear.

    Returns:
        str: Cantidad formateada como cadena.
    """
    if float(cantidad).is_integer():
        return str(int(cantidad))
    return f"{cantidad:.3f}".rstrip("0").rstrip(".")


# ---------------------------------------------------
# Devuelve un resumen sencillo de los totales de la venta
# ---------------------------------------------------
def calcular_resumen_venta(productos):
    """
    Calcula el resumen financiero de la venta actual.

    Recorre todos los productos y calcula:
    - subtotal_total: suma de (cantidad * precio) de cada producto, sin descuento.
    - descuento_valor: suma del valor de descuento aplicado a cada producto.
    - total: subtotal_total - descuento_valor.

    Este resumen se muestra en el panel lateral derecho de la vista de ventas
    para que el cajero vea el desglose antes de confirmar.

    Args:
        productos (list[dict]): Lista de productos en la venta. Cada dict debe
            tener 'cantidad', 'precio' y 'descuento' (porcentaje, 0-100).

    Returns:
        dict: {'subtotal': float, 'descuento': float, 'total': float}
    """
    subtotal_total = sum(
        float(p.get("cantidad", 0)) * float(p.get("precio", 0))
        for p in productos
    )
    descuento_valor = sum(
        (float(p.get("cantidad", 0)) * float(p.get("precio", 0)))
        * (float(p.get("descuento", 0)) / 100)
        for p in productos
    )
    return {
        "subtotal": subtotal_total,
        "descuento": descuento_valor,
        "total": subtotal_total - descuento_valor,
    }


# ---------------------------------------------------
# Prepara un producto para agregarse a la venta con
# cantidad, descuento y subtotal calculados
# ---------------------------------------------------
def preparar_producto_venta(producto, cantidad=None):
    """
    Toma un producto del catálogo y lo adapta para la venta actual.

    Aplica las reglas de oferta del producto: lee las columnas de la tabla
    `producto` (`descuento`, `fecha_inicio_oferta`, `fecha_fin_oferta`) y
    calcula el precio final con `calcular_precio_oferta`. El descuento de la
    oferta queda reflejado en el precio unitario que se cobra (NO modifica
    el conteo de inventario ni el precio base del producto).

    Crea una copia del producto y le asigna:
    - 'cantidad': la que se pasa como parámetro o la que trae el dict (default 1).
    - 'precio_original': el precio base del producto sin oferta (para mostrarlo
      tachado en la interfaz).
    - 'es_oferta': bool que indica si la oferta está vigente.
    - 'descuento_oferta': porcentaje de la oferta aplicado.
    - 'descuento': se recorta al rango válido [0, 100] (descuento manual de línea).
    - 'subtotal': se calcula como cantidad * precio_con_oferta *
      (1 - descuento_manual/100). Se fuerza a mínimo 0.

    Esta función es el punto de entrada para agregar productos: tanto
    agregar_producto_a_venta como otros flujos la usan internamente.

    Args:
        producto (dict): Producto del catálogo. Debe tener 'precio'. Opcionalmente
            'cantidad', 'descuento', 'descuento_oferta', 'fecha_inicio_oferta',
            'fecha_fin_oferta'.
        cantidad (int|float|None): Cantidad a llevar. Si es None, se toma la del dict.

    Returns:
        dict: Copia del producto con cantidad, descuento y subtotal actualizados.
    """
    producto_venta = dict(producto)
    cantidad_valor = float(cantidad if cantidad is not None else producto_venta.get("cantidad", 1))
    producto_venta["cantidad"] = cantidad_valor

    # Precio base del producto (el que se cobra ya contempla la oferta)
    precio_base = float(producto_venta.get("precio", 0))

    # Si el precio llega pre-calculado desde un apartado web (precio_aplicado),
    # se respeta tal cual: ya incluye el descuento que se capturó al apartar.
    # Se ignora cuando es 0/None (apartados antiguos sin precio registrado).
    precio_desde_apartado = producto_venta.get("precio_aplicado")
    try:
        precio_desde_apartado_valido = (
            precio_desde_apartado is not None
            and float(precio_desde_apartado) > 0
        )
    except (TypeError, ValueError):
        precio_desde_apartado_valido = False

    if precio_desde_apartado_valido:
        precio_final = float(precio_desde_apartado)
        es_oferta = False
        descuento_oferta = 0
        precio_original = precio_base
        fecha_inicio = None
        fecha_fin = None
    else:
        # Aplica la oferta vigente del producto.
        # 'descuento' proviene de la columna `producto.descuento` (la oferta
        # del producto en BD), acompañado de las fechas de vigencia.
        fecha_inicio = producto_venta.get("fecha_inicio_oferta")
        fecha_fin = producto_venta.get("fecha_fin_oferta")
        descuento_oferta = float(producto_venta.get("descuento", 0))
        precio_final = calcular_precio_oferta(
            precio_base,
            descuento_oferta,
            fecha_inicio,
            fecha_fin,
        )
        es_oferta = precio_final < precio_base - 0.0001
        precio_original = precio_base

    producto_venta["precio"] = precio_final
    producto_venta["precio_original"] = precio_original
    producto_venta["es_oferta"] = es_oferta
    producto_venta["descuento_oferta"] = descuento_oferta
    producto_venta["fecha_inicio_oferta"] = fecha_inicio
    producto_venta["fecha_fin_oferta"] = fecha_fin

    # Descuento manual de la línea (independiente de la oferta). Se inicia en
    # 0; el cajero lo puede modificar editablemente sobre la fila de la venta.
    producto_venta["descuento"] = max(
        0,
        min(100, float(producto_venta.get("descuento_manual", 0)))
    )
    producto_venta["subtotal"] = max(
        0,
        cantidad_valor * precio_final
        * (1 - producto_venta["descuento"] / 100)
    )
    return producto_venta


# ---------------------------------------------------
# Actualiza la cantidad y el subtotal de un producto
# ---------------------------------------------------
def actualizar_cantidad_producto(producto, nueva_cantidad):
    """
    Modifica la cantidad de un producto que ya está en la lista de venta
    y recalcula su subtotal.

    Se usa cuando el cajero cambia la cantidad desde la interfaz (campo editable
    en la tabla de productos).

    Fórmula del subtotal: cantidad * precio * (1 - descuento/100).
    El subtotal nunca puede ser negativo (mínimo 0).

    Args:
        producto (dict): Producto actual en la venta (se modifica in-place).
        nueva_cantidad (int|float): Nueva cantidad ingresada por el usuario.

    Returns:
        dict: El mismo diccionario 'producto' modificado.
    """
    producto["cantidad"] = float(nueva_cantidad)
    producto["subtotal"] = max(
        0,
        float(producto["cantidad"]) * float(producto.get("precio", 0))
        * (1 - float(producto.get("descuento", 0)) / 100)
    )
    return producto


# ---------------------------------------------------
# Actualiza el descuento y el subtotal de un producto
# ---------------------------------------------------
def actualizar_descuento_producto(producto, nuevo_descuento):
    """
    Modifica el porcentaje de descuento de un producto en la venta
    y recalcula su subtotal.

    El descuento se valida para que esté en el rango [0, 100].
    Valores negativos se fuerzan a 0; valores mayores a 100 se fuerzan a 100.

    Se usa cuando el cajero cambia el descuento desde la interfaz.

    Args:
        producto (dict): Producto actual en la venta (se modifica in-place).
        nuevo_descuento (int|float): Porcentaje de descuento nuevo (0-100).

    Returns:
        dict: El mismo diccionario 'producto' modificado.
    """
    producto["descuento"] = max(0, min(100, float(nuevo_descuento)))
    producto["subtotal"] = max(
        0,
        float(producto.get("cantidad", 0)) * float(producto.get("precio", 0))
        * (1 - producto["descuento"] / 100)
    )
    return producto


def otras_unidades_sin_autorizar(linea, lineas):
    """Unidades (en mínima) de las demás líneas del mismo producto que NO tienen autorización de stock:
    las ya autorizadas por un admin no cuentan contra las líneas sin marcar."""
    clave = linea.get("id_producto") or linea.get("id")
    total = 0.0
    for p in lineas:
        if p is linea or (p.get("id_producto") or p.get("id")) != clave:
            continue
        unidades = float(p["cantidad"]) * float(p.get("factor") or 1)
        total += max(0.0, unidades - float(p.get("unidades_autorizadas") or 0))
    return total


def necesita_autorizacion_stock(producto, cantidad, otras_unidades=0):
    """True si las unidades de la línea (cantidad x factor) más las `otras_unidades` del mismo producto
    pasan el stock y la línea no las tiene ya autorizadas (`unidades_autorizadas`)."""
    try:
        propias = float(cantidad) * float(producto.get("factor") or 1)
        return (propias + float(otras_unidades) > float(producto.get("stock", 0))
                and propias > float(producto.get("unidades_autorizadas") or 0))
    except (TypeError, ValueError):
        return False


def quitar_marca_stock_si_alcanza(linea, otras_unidades=0):
    """Si la línea ya cabe en el stock, quita la autorización (no debe quedar bitácora falsa)."""
    propias = float(linea.get("cantidad", 0)) * float(linea.get("factor") or 1)
    if propias + float(otras_unidades) <= float(linea.get("stock", 0)):
        for clave in ("sin_stock_autorizado", "unidades_autorizadas", "motivo", "id_autoriza_stock"):
            linea.pop(clave, None)


def necesita_autorizacion_descuento(usuario, porcentaje, linea):
    """True si el descuento pasa el tope del usuario (None = sin tope) y no lo autorizó ya un admin."""
    tope = tope_descuento(usuario)
    return (tope is not None and porcentaje > tope
            and porcentaje > float(linea.get("descuento_autorizado") or 0))


# ---------------------------------------------------
# Agrega un producto a la lista de venta
# ---------------------------------------------------
def agregar_producto_a_venta(productos, producto):
    """
    Agrega un producto a la lista de productos de la venta actual.

    Internamente llama a preparar_producto_venta para calcular cantidad,
    descuento y subtotal antes de insertarlo en la lista.

    La lista 'productos' se modifica in-place (se le hace append).

    Args:
        productos (list[dict]): Lista acumulativa de productos en la venta.
        producto (dict): Producto del catálogo a agregar.

    Returns:
        dict: El producto preparado que se agregó a la lista.
    """
    producto_preparado = preparar_producto_venta(producto)
    # Presentaciones (Caja x10, Par...)
    producto_preparado["factor"] = 1
    producto_preparado["precio_unidad"] = producto_preparado["precio"]
    producto_preparado["precio_original_unidad"] = producto_preparado["precio_original"]
    id_producto = producto_preparado.get("id_producto") or producto_preparado.get("id")
    producto_preparado["presentaciones"] = armar_presentaciones(
        producto_preparado.get("unidad") or "UND",
        obtener_presentaciones(id_producto),
    )
    productos.append(producto_preparado)
    return producto_preparado


# ---------------------------------------------------
# Opciones de presentación de una fila de venta
# ---------------------------------------------------
def armar_presentaciones(unidad, presentaciones):
    """
    Devuelve las opciones de presentación con la unidad mínima primero.
    Si la tienda ya tiene una presentación de factor 1 (ej. 'Unidad'), se
    usa esa en lugar de agregar otra.
    """
    opciones = [{"nombre": p["nombre"], "factor": int(p["factor"])} for p in presentaciones]
    if not any(p["factor"] == 1 for p in opciones):
        opciones.insert(0, {"nombre": unidad, "factor": 1})
    opciones.sort(key=lambda p: p["factor"] != 1)  # la de factor 1 primero, el resto en su orden
    return opciones


# ---------------------------------------------------
# Cambia la presentación de una fila (Unidad -> Caja x10)
# ---------------------------------------------------
def cambiar_presentacion(producto, factor):
    """
    Fija la presentación de una fila de venta: precio = precio por unidad
    (con oferta) x factor, y recalcula el subtotal con su descuento manual.
    """
    factor = int(factor)
    opcion = next(p for p in producto["presentaciones"] if p["factor"] == factor)
    producto["factor"] = factor
    producto["unidad"] = opcion["nombre"]
    producto["precio"] = float(producto["precio_unidad"]) * factor
    producto["precio_original"] = float(producto["precio_original_unidad"]) * factor
    return actualizar_descuento_producto(producto, producto.get("descuento", 0))


# ---------------------------------------------------
# Elimina un producto de la lista de venta
# ---------------------------------------------------
def quitar_producto_de_venta(productos, index):
    """
    Elimina un producto de la lista de venta por su índice.

    Se valida que el índice esté dentro del rango válido para evitar
    errores de IndexError. Si el índice es inválido, la lista no se modifica.

    Args:
        productos (list[dict]): Lista de productos de la venta.
        index (int): Posición del producto a eliminar (0-based).

    Returns:
        list[dict]: La misma lista 'productos' modificada.
    """
    if 0 <= index < len(productos):
        productos.pop(index)
    return productos


# ---------------------------------------------------
# Calcula el stock restante luego de agregar una cantidad
# ---------------------------------------------------
def obtener_stock_restante(producto):
    """
    Calcula cuánto stock queda de un producto después de vender la cantidad
    seleccionada.

    Fórmula: stock_del_producto - cantidad_seleccionada * factor de presentación.

    Se usa en la vista para mostrar una advertencia visual cuando el stock
    restante es bajo o negativo (venta a crédito o sin stock suficiente).

    Args:
        producto (dict): Producto con claves 'stock' y 'cantidad'.

    Returns:
        float: Stock restante. Retorna 0 si hay error de conversión.
    """
    try:
        return float(producto.get("stock", 0)) - float(producto.get("cantidad", 0)) * float(producto.get("factor") or 1)
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------
# Formatea el stock para mostrarlo sin decimales innecesarios
# ---------------------------------------------------
def formatear_stock(stock):
    """
    Convierte el stock a string de forma legible.

    Si es un float entero (por ejemplo 10.0), lo muestra como '10'.
    Si tiene decimales reales, los mantiene.

    Args:
        stock (int|float): Valor de stock a formatear.

    Returns:
        str: Stock formateado.
    """
    if isinstance(stock, float) and stock.is_integer():
        return str(int(stock))
    return str(stock)


# ---------------------------------------------------
# Guarda la factura en la base de datos
# y genera automáticamente el PDF
# ---------------------------------------------------
def confirmar_factura(pago, productos, cliente, usuario):
    """
    Función principal que confirma y guarda una venta completa.

    Este es el flujo final de una venta. Hace lo siguiente:
    1. Calcula el total de la venta sumando subtotales.
    2. Arma el diccionario de datos de la cabecera (fecha, total, método de pago,
       cliente, usuario, dinero recibido, cambio y notas).
    3. Llama al modelo guardar_factura para persistir cabecera y detalles en BD.
    4. Si la inserción fue exitosa, genera automáticamente el PDF de la factura
       usando generar_factura_pdf.
    5. Retorna el ID de la factura y la ruta del PDF generado.

    Si la inserción falla (guardar_factura retorna None o 0), retorna None.

    Args:
        pago (dict): Datos del pago. Debe tener:
            - 'metodo_pago': str (ej: 'EFECTIVO', 'TARJETA', 'TRANSACCION')
            - 'dinero_recibido': float
            - 'cambio': float
            - 'notas': str (opcional)
            - 'efectivo': float (opcional, para pagos mixtos)
            - 'transferencia': float (opcional, para pagos mixtos)
        productos (list[dict]): Lista de productos vendidos con subtotal calculado.
        cliente (dict|None): Datos del cliente. Si es None, la venta queda sin cliente (consumidor final).
        usuario (dict): Datos del usuario logueado. Debe tener 'id_usuario'.

    Returns:
        dict|None: {'id_factura': int, 'ruta_pdf': str} o None si falla.
    """

    # Calculo el total final de la venta
    total_valor = calcular_total(productos)

    # Un admin pudo forzar el cierre con el diálogo de pago abierto: sin turno no se guarda nada
    turno = cajaModel.turno_abierto(usuario.get("id_usuario", 1))
    if not turno:
        ventasModel.ultimo_error_venta = "Tu caja ya no está abierta. Ábrela de nuevo para cobrar."
        return None
    pago_efectivo, pago_transferencia = cajaController.pagos(pago, total_valor)

    # Diccionario con los datos principales
    # que se guardarán en la factura
    factura_datos = {

        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": total_valor,
        "metodo_pago": pago["metodo_pago"],
        "id_cliente": cliente["id_cliente"] if cliente else None,  # el cliente 1 es una persona real de la tienda
        "id_usuario": usuario.get("id_usuario", 1),
        "dinero_recibido": pago["dinero_recibido"],
        "cambio": pago["cambio"],
        "notas": pago.get("notas", ""),
        "id_turno": turno["id_turno"] if turno else None,
        "pago_efectivo": pago_efectivo,
        "pago_transferencia": pago_transferencia,
    }

    # Guardo la factura (cabecera + detalles) en la base de datos
    id_factura = guardar_factura(
        factura_datos,
        productos
    )

    if not id_factura:
        return None

    # Lo que vino de una cotización la deja CONVERTIDA; si falla, el ticket sale igual y la venta se cierra
    try:
        for id_cotizacion in {l["origen_cotizacion"] for l in productos if l.get("origen_cotizacion")}:
            cotizacionesController.marcar_convertida(id_cotizacion, id_factura, usuario.get("id_usuario"))
    except Exception as err:
        print(f"Venta {id_factura} guardada; no se pudo marcar la cotización: {err}")

    # La venta ya está guardada: nada de aquí en adelante puede lanzar, o la venta
    # quedaría abierta en pantalla y se podría cobrar (y descontar stock) otra vez.
    impreso, ruta_pdf = False, None
    try:
        # Ticket con los datos en memoria (conserva presentación y desglose del pago mixto)
        ticket = dict(
            cliente=cliente,
            productos=list(productos),
            total=total_valor,
            metodo_pago=pago["metodo_pago"],
            dinero_recibido=pago["dinero_recibido"],
            cambio=pago["cambio"],
            efectivo=pago.get("efectivo", 0),
            transferencia=pago.get("transferencia", 0),
            notas=notas_como_texto(pago.get("notas")) or None,
        )
        if pago["metodo_pago"] == "Credito":
            bitacoraModel.registrar(usuario.get("id_usuario"), "credito", f"Venta #{id_factura} por ${total_valor:,.0f}",
                                    id_autoriza=pago.get("id_autoriza"))
        for linea in productos:
            nombre = linea.get("nombre") or linea.get("id_producto") or linea.get("id")
            if linea.get("sin_stock_autorizado"):
                bitacoraModel.registrar(
                    usuario.get("id_usuario"), "vender_sin_stock",
                    f"Venta #{id_factura}: {nombre} x{linea.get('cantidad')} (stock previo {linea.get('stock')})",
                    id_autoriza=linea.get("id_autoriza_stock"), motivo=linea.get("motivo"))
            tope = tope_descuento(usuario)
            ya_anotado = (linea.get("origen_cotizacion")  # el descuento de una cotización se anotó al cotizar
                          and float(linea.get("descuento") or 0) <= float(linea.get("descuento_autorizado") or 0))
            if tope is not None and float(linea.get("descuento") or 0) > tope and not ya_anotado:
                bitacoraModel.registrar(
                    usuario.get("id_usuario"), "descuento",
                    f"Venta #{id_factura}: {nombre} al {float(linea['descuento']):g}%",
                    id_autoriza=linea.get("id_autoriza_descuento"))
        impreso, ruta_pdf = imprimir_o_ofrecer_pdf(id_factura, usuario, ticket)
        if impreso:
            # El PDF se archiva siempre, como antes; sin abrirlo
            ruta_pdf = generar_factura_pdf(id_factura=id_factura, usuario=usuario, abrir=False, **ticket)
    except Exception as err:
        print(f"Venta {id_factura} guardada; falló el ticket o el PDF: {err}")

    return {
        "id_factura": id_factura,
        "ruta_pdf": ruta_pdf,
        "impreso": impreso,
    }


def ultimo_error_venta():
    """Motivo del último guardado fallido (p. ej. "No hay stock suficiente de 'X'") o None."""
    return ventasModel.ultimo_error_venta


def numero_valido(texto, minimo_exclusivo=None):
    """El número escrito por el cajero ("1,5" vale), o None si no es finito o no supera el mínimo."""
    try:
        numero = float(str(texto or "").strip().replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(numero):  # "nan"/"inf" pasan float() y romperían totales
        return None
    if minimo_exclusivo is not None and numero <= minimo_exclusivo:
        return None
    return numero


def producto_por_codigo_exacto(texto, encontrados):
    """El único producto cuyo código es exactamente el texto (lector de barras), o None."""
    texto = str(texto).strip()
    exactos = [p for p in encontrados if str(p.get("codigo") or "").strip() == texto]
    return exactos[0] if len(exactos) == 1 else None


def _ticket_de_venta_guardada(id_venta, datos=None):
    """Datos del ticket leídos de la BD, para una venta ya guardada."""
    datos = datos or cargar_factura(id_venta)
    if not datos:
        return None
    factura = datos["factura"]
    envio, descuento = ajustes_venta_web(
        factura, sum(float(p.get("subtotal", 0) or 0) for p in datos["productos"])
    )
    return dict(
        cliente=datos["cliente"],
        productos=datos["productos"],
        total=factura.get("total", 0),
        metodo_pago=factura.get("metodo_pago", ""),
        dinero_recibido=factura.get("dinero_recibido", 0),
        cambio=factura.get("cambio", 0),
        notas=notas_como_texto(factura.get("notas")) or None,
        envio=envio,
        descuento=descuento,
    )


def imprimir_o_ofrecer_pdf(id_venta, usuario, ticket=None, es_copia=False):
    """
    Intenta imprimir el ticket; si no se puede, genera el PDF sin abrirlo.

    ticket: datos de la venta recién hecha (los de imprimir_factura_datos);
    sin él se leen de la BD. es_copia: reimpresión; sale marcada como COPIA, con la
    fecha y el usuario originales de la factura. Devuelve (True, None) o (False, ruta_pdf).
    """
    extra = {}
    if es_copia and not ticket:
        datos = cargar_factura(id_venta)
        if datos:
            usuario = datos["usuario_factura"]
            extra = dict(es_copia=True, fecha_actual=datos["factura"].get("fecha"))
            ticket = _ticket_de_venta_guardada(id_venta, datos)
    ticket = ticket or _ticket_de_venta_guardada(id_venta)
    if not ticket:
        return False, None
    try:
        if imprimir_factura_datos(id_factura=id_venta, usuario=usuario, **ticket, **extra):
            return True, None
    except Exception as err:
        # La venta ya está guardada: un fallo al imprimir nunca debe dejarla cobrable otra vez
        print(f"Error al imprimir el ticket {id_venta}: {err}")
    # shortcut: el PDF no lleva sello COPIA ni la fecha original, generar_factura_pdf no los admite
    return False, generar_factura_pdf(id_factura=id_venta, usuario=usuario, abrir=False, **ticket)


def notas_como_texto(notas):
    """
    Devuelve `venta.notas` como texto plano. Las facturas antiguas guardaron
    JSON por empresa ({"Empresa": "nota"}): se muestran como líneas "Empresa: nota".
    """
    texto = str(notas or "").strip()
    try:
        data = json.loads(texto)
    except ValueError:
        return texto
    if isinstance(data, dict):
        return "\n".join(f"{k}: {v}" for k, v in data.items() if str(v).strip())
    return texto


# ---------------------------------------------------
# Carga una factura específica desde la base de datos
# junto con sus productos y cliente
# ---------------------------------------------------
def cargar_factura(id_venta):
    """
    Carga una factura completa desde la base de datos por su ID.

    Este método se usa para:
    - Consultar una factura existente (pantalla de consulta con F5/F6).
    - Reimprimir una factura.
    - Editar una factura (carga los datos en la vista).

    El flujo es:
    1. Busca la cabecera de la factura (obtener_factura_por_id).
    2. Obtiene los detalles/productos de la factura (obtener_detalles_factura).
    3. Busca los datos del cliente (obtener_cliente_por_id).
    4. Para cada detalle, busca el nombre del producto en el catálogo
       para completar la información que no está en los detalles.

    Args:
        id_venta (int): ID de la factura a cargar.

    Returns:
        dict|None: Diccionario con:
            - 'factura': dict con datos de la cabecera.
            - 'cliente': dict con datos del cliente (o None).
            - 'productos': list[dict] con los productos de la factura.
            - 'usuario_factura': dict con el nombre del usuario que creó la factura.
          Retorna None si no se encuentra la factura.
    """

    # Busco la cabecera de la factura en la BD
    factura = obtener_factura_por_id(id_venta)

    if not factura:
        return None

    # Obtengo los detalles (líneas de productos) de la factura
    detalles = obtener_detalles_factura(id_venta)

    # Busco los datos del cliente asociado a la factura
    cliente = obtener_cliente_por_id(
        factura["id_cliente"]
    )

    # Armo la lista de productos completando info desde el catálogo
    productos = []

    for detalle in detalles:

        # Busco el producto original para obtener nombre y unidad
        producto = obtener_producto_por_id(
            detalle["id_producto"]
        )
        productos.append({

            "id": detalle["id_producto"],
            "nombre": (
                producto["nombre"]
                if producto else "Sin nombre"
            ),
            "cantidad": detalle["cantidad"],
            "unidad": (
                producto["unidad"]
                if producto else "UND"
            ),
            "precio": detalle["precio_unitario"],
            "subtotal": detalle["subtotal"],
        })
    return {
        "factura": factura,
        "cliente": cliente,
        "productos": productos,
        "usuario_factura": {
            "nombre": factura["nombre_usuario"]
        }
    }


# ---------------------------------------------------
# Envío y cupón de una venta de pedido web (para reimprimir)
# ---------------------------------------------------
def ajustes_venta_web(factura, suma_lineas):
    """
    Devuelve (envio, descuento) para que el ticket cuadre con el total guardado.
    Usa los del pedido si cuadran; si no (pedido entregado en partes o venta
    normal), muestra solo la diferencia entre el total y la suma de líneas.
    """
    total = float(factura.get("total", 0) or 0)
    envio = float(factura.get("pedido_envio") or 0)
    descuento = float(factura.get("pedido_descuento") or 0)
    if envio or descuento:
        if abs(suma_lineas - min(suma_lineas, descuento) + envio - total) < 0.01:
            return envio, min(suma_lineas, descuento)
    diferencia = round(total - suma_lineas, 2)
    return (diferencia, 0) if diferencia > 0 else (0, -diferencia if diferencia < 0 else 0)


# ---------------------------------------------------
# Elimina una factura usando su ID
# ---------------------------------------------------
def borrar_factura(id_venta, devolver=None, id_turno_anula=None):
    """
    Anula una factura por su ID (queda ANULADA, no se borra).

    Args:
        id_venta (int): ID de la factura a anular.
        devolver (list[int] | None): ids de producto cuya línea vuelve al stock.
        id_turno_anula (int | None): turno de caja que anula (lo pasa anular_documento).

    Returns:
        bool: True si se anuló correctamente, False si hubo error.
    """
    return eliminar_factura(id_venta, devolver, id_turno_anula)
