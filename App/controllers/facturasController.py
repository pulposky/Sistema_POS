"""
Controlador de Consulta de Documentos
======================================
Módulo encargado de la lógica de negocio para consultar y filtrar documentos
del sistema (ventas, compras y remisiones). Proporciona una vista unificada
de todos los documentos emitidos.

Responsabilidades principales:
- Listar todos los documentos sin filtros.
- Aplicar filtros combinados por número, tercero, usuario, tipo, fechas y producto.
- Soportar un modo detallado que muestra ventas a nivel de línea de producto.

El modo detallado ("VENTAS DETALLADAS") usa obtener_ventas_detalladas() que
retorna una fila por cada producto vendido, a diferencia del modo normal que
retorna una fila por factura/documento.
"""

from models.facturasModel import obtener_documentos, obtener_ventas_detalladas
from controllers.actualizarDocumentosController import cargar_documento
from controllers.ventasController import ajustes_venta_web, borrar_factura
from controllers.comprasController import anular_compra
from controllers.remisionController import borrar_remision
from datetime import datetime
from models import bitacoraModel, cajaModel
from utils.permisos import tiene

# Controlador para consultas de documentos.
# Aplica filtros y organiza la información mostrada en la vista de facturas.
def listar_documentos():
    """
    Obtiene la lista completa de todos los documentos del sistema.

    Retorna documentos sin ningún filtro aplicado. Se usa como punto de
    partida antes de aplicar filtros en filtrar_documentos.

    Returns:
        list[dict]: Lista de documentos con campos como 'numero', 'tipo',
            'tercero', 'usuario', 'fecha', 'productos', etc.
    """
    return obtener_documentos()


def filtrar_documentos(
    numero="", tercero="", usuario="", tipo="TODOS",
    fecha_inicio="", fecha_fin="", producto=""
):
    """
    Filtra la lista de documentos según múltiples criterios de búsqueda.

    Todos los filtros son opcionales y se aplican de forma acumulativa (AND).
    Si no se pasa un filtro, ese criterio no se aplica.

    Filtros disponibles:
    - numero: busca coincidencia parcial en el número del documento.
    - tercero: busca coincidencia parcial (case-insensitive) en el nombre
      del cliente/proveedor.
    - usuario: busca coincidencia parcial (case-insensitive) en el nombre
      del usuario que creó el documento.
    - tipo: filtra por tipo exacto ('VENTA', 'COMPRA', 'REMISION') o 'TODOS'
      para no filtrar. 'VENTAS DETALLADAS' activa el modo detallado.
    - fecha_inicio/fecha_fin: rango de fechas en formato 'DD/MM/YYYY'.
      La fecha_fin se extiende a las 23:59:59 para incluir todo el día.
    - producto: busca coincidencia parcial (case-insensitive) en el nombre
      del producto asociado al documento.

    El modo detallado ("VENTAS DETALLADAS") cambia la fuente de datos:
    usa obtener_ventas_detalladas() que retorna filas por producto, no por factura.
    En este modo, el filtro de tipo no se aplica (ya que todas las filas son ventas),
    y el filtro de producto busca en el campo 'producto' en lugar de 'productos'.

    Args:
        numero (str): Número del documento a buscar.
        tercero (str): Nombre del cliente o proveedor.
        usuario (str): Nombre del usuario.
        tipo (str): Tipo de documento. Default 'TODOS'.
        fecha_inicio (str): Fecha de inicio en formato 'DD/MM/YYYY'.
        fecha_fin (str): Fecha de fin en formato 'DD/MM/YYYY'.
        producto (str): Nombre del producto a buscar.

    Returns:
        list[dict]: Lista de documentos que cumplen todos los filtros.
    """
    # --- MODO DETALLADO ---
    # Si el tipo es "VENTAS DETALLADAS", uso una fuente de datos diferente
    # que retorna una fila por cada producto vendido
    if tipo == "VENTAS DETALLADAS":
        documentos = obtener_ventas_detalladas()
    else:
        documentos = obtener_documentos()

    resultado = []
    # Parseo las fechas de inicio y fin de los filtros
    dt_inicio = None
    dt_fin = None
    if fecha_inicio:
        try:
            dt_inicio = datetime.strptime(fecha_inicio, "%d/%m/%Y")
        except ValueError:
            pass
    if fecha_fin:
        try:
            dt_fin = datetime.strptime(fecha_fin, "%d/%m/%Y")
            # Extiendo la fecha fin a las 23:59:59 para incluir todo el día
            dt_fin = dt_fin.replace(hour=23, minute=59, second=59)
        except ValueError:
            pass

    # Recorro cada documento y aplico los filtros secuencialmente
    for doc in documentos:
        # Filtro por número (coincidencia parcial)
        if numero and numero not in str(doc["numero"]):
            continue
        # Filtro por tercero (case-insensitive)
        if tercero and tercero.lower() not in str(doc.get("tercero", "")).lower():
            continue
        # Filtro por usuario (case-insensitive)
        if usuario and usuario.lower() not in str(doc.get("usuario", "")).lower():
            continue

        # Solo aplicar filtro de tipo cuando NO es detallado
        # En modo detallado todas las filas son ventas, no tiene sentido filtrar
        if tipo not in ("TODOS", "VENTAS DETALLADAS"):
            if doc["tipo"] != tipo:
                continue

        # Filtro por rango de fechas
        if dt_inicio and doc["fecha"] < dt_inicio:
            continue
        if dt_fin and doc["fecha"] > dt_fin:
            continue

        # Filtro por producto
        # En modo detallado busca en 'producto' (campo individual)
        # En modo normal busca en 'productos' (campo concatenado de todos)
        if producto:
            campo_producto = (
                doc.get("producto", "")
                if tipo == "VENTAS DETALLADAS"
                else doc.get("productos", "")
            )
            if producto.lower() not in str(campo_producto).lower():
                continue

        resultado.append(doc)

    return resultado


def acciones_permitidas(doc):
    """Qué botones valen para un documento de vista_documento: reimprimir, editar y anular."""
    activa = doc["estado"] == "ACTIVA"
    return {
        "reimprimir": activa and doc["tipo"] == "VENTA",  # compras y remisiones nunca se reimprimían aquí
        "editar": activa and not doc["web"],              # las ventas de pedidos web no se editan
        "anular": activa and not doc["web"],              # el pedido ya se entregó en la tienda
    }


def vista_documento(tipo, numero):
    """Documento listo para mostrar en solo lectura, o None si no existe."""
    datos = cargar_documento(tipo, numero)
    if not datos:
        return None
    cab, lineas = datos["cabecera"], datos["productos"]
    suma = sum(float(p.get("subtotal", 0) or 0) for p in lineas)
    envio = descuento = 0
    if tipo == "VENTA":
        total = float(cab.get("total", 0) or 0)  # el total guardado manda
        envio, descuento = ajustes_venta_web(cab, suma)
    else:
        total = float(cab["total"]) if cab.get("total") is not None else (suma if tipo == "COMPRA" else None)
    return {
        "tipo": tipo, "numero": numero, "estado": cab.get("estado"),
        "web": tipo == "VENTA" and cab.get("id_apartado") is not None,
        "fecha": cab.get("fecha"), "tercero": (datos.get("tercero") or {}).get("nombre", "-"),
        "usuario": cab.get("nombre_usuario", "-"), "metodo_pago": cab.get("metodo_pago"),
        "notas": cab.get("notas") or "", "lineas": lineas, "suma": suma,
        "total": total, "envio": envio, "descuento": descuento,
    }


def productos_a_elegir(lineas):
    """Una entrada por producto, con la cantidad total de sus líneas: [{'id', 'nombre', 'cantidad'}]."""
    unicos = {}
    for l in lineas:
        u = unicos.setdefault(l.get("id"), {"id": l.get("id"), "nombre": l.get("nombre", "Sin nombre"), "cantidad": 0})
        u["cantidad"] += float(l.get("cantidad", 0) or 0)
    return list(unicos.values())


def anular_documento(tipo, numero, usuario, autoriza, motivo, devolver=None):
    """Anula el documento con la misma llamada de cada módulo y deja la bitácora `anular`.
    `devolver` (solo VENTA): ids de producto cuya línea vuelve al stock. Lanza PermissionError sin permiso
    ni admin que autorice, ValueError si el motivo tiene menos de 5 letras y RuntimeError si no se pudo anular."""
    if not (tiene(usuario, "anular_editar") or autoriza):
        raise PermissionError("Anular facturas requiere permiso o la clave de un administrador.")
    if len("".join((motivo or "").split())) < 5:
        raise ValueError("El motivo debe tener al menos 5 letras.")
    if tipo == "VENTA":
        # La plata de una venta de un turno cerrado se resta en la caja abierta de quien anula
        turno = cajaModel.turno_abierto(usuario.get("id_usuario"))
        de_la_venta = cajaModel.turno_de_venta(numero)
        # Venta de otro turno (abierto o cerrado): la devolución sale de la caja de quien anula
        if not turno and de_la_venta:
            raise ValueError("Abre tu caja para anular ventas de otro turno")
        ok = borrar_factura(numero, devolver, turno["id_turno"] if turno else None)
    else:
        ok = {"COMPRA": anular_compra, "REMISION": borrar_remision}[tipo](numero)
    if not ok:
        raise RuntimeError("No se pudo anular el documento.")
    detalle = f"{tipo} #{numero}" + (f"; devuelto al stock: {devolver}" if tipo == "VENTA" and devolver else "; sin devolver al stock" if tipo == "VENTA" else "")
    bitacoraModel.registrar(usuario.get("id_usuario"), "anular", detalle,
                            id_autoriza=(autoriza or {}).get("id_usuario"), motivo=motivo.strip())
