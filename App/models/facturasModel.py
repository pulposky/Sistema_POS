"""
Módulo de consulta de documentos del sistema POS.
Este archivo genera informes consolidados de todos los documentos
comerciales del sistema (ventas, compras y remisiones) en una lista
unificada para su visualización en la interfaz.

Funcionalidades (filtran en la base y devuelven como máximo LIMITE filas):
  - obtener_documentos(): Lista consolidada de ventas, compras y remisiones
  - obtener_ventas_detalladas(): Lista desglosada de ventas con productos

Ambas funciones construyen diccionarios con un formato estándar para
que la capa de presentación pueda mostrar los datos de forma homogénea,
independientemente del tipo de documento.
"""

# Importa la función de conexión a la base de datos MySQL
from database.bd import conectar


def _notas_legible(notas):
    """
    Convierte las notas de una venta a texto legible.

    Las notas nuevas pueden guardarse como JSON por empresa:
        {"Empresa": "nota"}
    Las notas antiguas son texto plano. Esta función normaliza
    ambas a una cadena legible para los reportes.

    Args:
        notas: Contenido de la columna notas (o None).

    Returns:
        str: Texto legible de las notas.
    """
    if not notas:
        return ""
    texto = str(notas).strip()
    if not texto:
        return ""
    try:
        data = __import__("json").loads(texto)
        if isinstance(data, dict):
            return " | ".join(
                f"{k}: {v}" for k, v in data.items() if str(v).strip()
            )
    except (ValueError, TypeError):
        pass
    return texto

# Tope de filas por consulta: la lista no se vuelve lenta aunque haya años de ventas.
LIMITE = 1000

# tipo -> (tabla, id, tabla de detalle, tabla del tercero, id del tercero, columna total)
_FUENTES = {
    "VENTA": ("venta", "id_venta", "detalle_venta", "clientes", "id_cliente", "total"),
    "COMPRA": ("compras", "id_compra", "detalle_compras", "proveedores", "id_proveedor", "total"),
    "REMISION": ("remision", "id_remision", "detalle_remision", "clientes", "id_cliente", None),
}


def _contiene(texto):
    """Patrón LIKE que busca el texto tal cual: % y _ escritos por el usuario no son comodines."""
    return "%" + str(texto).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _tope(limite):
    """Cláusula LIMIT y su valor; sin límite (None) para exportar todo."""
    return (" LIMIT %s", [limite]) if limite else ("", [])


def _condiciones(id_doc, detalle, numero, tercero, usuario, desde, hasta, producto):
    """WHERE con los filtros que vienen llenos (el alias del documento es d)."""
    donde, valores = [], []
    if numero:
        donde.append(f"CAST(d.{id_doc} AS CHAR) LIKE %s"); valores.append(_contiene(numero))
    if tercero:
        donde.append("t.nombre LIKE %s"); valores.append(_contiene(tercero))
    if usuario:
        donde.append("u.nombre LIKE %s"); valores.append(_contiene(usuario))
    if desde:
        donde.append("d.fecha >= %s"); valores.append(desde)
    if hasta:
        donde.append("d.fecha <= %s"); valores.append(hasta)
    if producto:
        donde.append(f"EXISTS (SELECT 1 FROM {detalle} x JOIN producto px ON px.id_producto = x.id_producto "
                     f"WHERE x.{id_doc} = d.{id_doc} AND px.nombre LIKE %s)")
        valores.append(_contiene(producto))
    return (" WHERE " + " AND ".join(donde) if donde else ""), valores


def obtener_documentos(tipo="TODOS", numero="", tercero="", usuario="", desde=None, hasta=None, producto="",
                       limite=LIMITE):
    """Ventas, compras y remisiones que cumplen los filtros, las más recientes primero y como máximo `limite`
    (None: todas, para exportar).
    Filtra en la base (una consulta por tipo, sin una consulta por documento). Lista vacía si hay error."""
    documentos = []
    conexion = cursor = None
    try:
        conexion = conectar()
        if conexion is None:
            print("[ERROR] conectar() devolvió None")
            return documentos
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SET SESSION group_concat_max_len = 65535")  # el tope de 1024 cortaba la lista de productos
        tope, valor_tope = _tope(limite)
        for nombre, (tabla, id_doc, detalle, terceros, id_tercero, total) in _FUENTES.items():
            if tipo not in ("TODOS", nombre):
                continue
            donde, valores = _condiciones(id_doc, detalle, numero, tercero, usuario, desde, hasta, producto)
            sin_tercero = {"VENTA": "Consumidor final", "REMISION": "Sin cliente"}.get(nombre, "-")
            cursor.execute(f"""
                SELECT d.{id_doc} AS numero, d.fecha, d.estado, {f"d.{total}" if total else "0"} AS total,
                       COALESCE(t.nombre, %s) AS tercero, COALESCE(u.nombre, '-') AS usuario,
                       {"d.notas" if nombre == "VENTA" else "''"} AS notas,
                       (SELECT GROUP_CONCAT(p.nombre SEPARATOR ', ') FROM {detalle} x
                        JOIN producto p ON p.id_producto = x.id_producto WHERE x.{id_doc} = d.{id_doc}) AS productos
                FROM {tabla} d
                LEFT JOIN {terceros} t ON t.{id_tercero} = d.{id_tercero}
                LEFT JOIN usuarios u ON u.id_usuario = d.id_usuario
                {donde}
                ORDER BY d.fecha DESC{tope}""", (sin_tercero, *valores, *valor_tope))
            for fila in cursor.fetchall():
                fila["tipo"] = nombre
                fila["productos"] = fila["productos"] or "-"
                fila["notas"] = _notas_legible(fila["notas"])
                documentos.append(fila)
        documentos.sort(key=lambda x: x["fecha"], reverse=True)
        if limite:
            del documentos[limite:]
    except Exception as err:
        import traceback
        traceback.print_exc()
        print(f"[ERROR obtener_documentos] {err}")
    finally:
        try:
            if cursor:
                cursor.close()
            if conexion:
                conexion.close()
        except Exception:
            pass
    return documentos


def obtener_ventas_detalladas(numero="", tercero="", usuario="", desde=None, hasta=None, producto="",
                              limite=LIMITE):
    """Una fila por producto vendido (para informes y Excel), las más recientes primero y como máximo `limite`
    (None: todas, para exportar).
    Lista vacía si hay error."""
    documentos = []
    conexion = cursor = None
    try:
        conexion = conectar()
        if conexion is None:
            print("[ERROR] conectar() devolvió None")
            return documentos
        cursor = conexion.cursor(dictionary=True)
        donde, valores = _condiciones("id_venta", "detalle_venta", numero, tercero, usuario, desde, hasta, None)
        if producto:
            donde += (" AND " if donde else " WHERE ") + "p.nombre LIKE %s"
            valores.append(_contiene(producto))
        cursor.execute(f"""
            SELECT d.id_venta, d.fecha, d.estado, d.notas, COALESCE(t.nombre, 'Consumidor final') AS tercero,
                   COALESCE(u.nombre, '-') AS usuario, p.nombre AS producto, dv.cantidad,
                   dv.precio_unitario, dv.subtotal
            FROM venta d
            JOIN detalle_venta dv ON dv.id_venta = d.id_venta
            JOIN producto p ON p.id_producto = dv.id_producto
            LEFT JOIN clientes t ON t.id_cliente = d.id_cliente
            LEFT JOIN usuarios u ON u.id_usuario = d.id_usuario
            {donde}
            ORDER BY d.fecha DESC, d.id_venta DESC, p.nombre ASC{_tope(limite)[0]}""", (*valores, *_tope(limite)[1]))
        for r in cursor.fetchall():
            documentos.append({
                'tipo': 'VENTA DETALLADA', 'numero': r['id_venta'], 'fecha': r['fecha'], 'estado': r['estado'],
                'tercero': r['tercero'], 'usuario': r['usuario'], 'producto': r['producto'],
                'cantidad': r['cantidad'], 'precio_unitario': r['precio_unitario'], 'subtotal': r['subtotal'],
                'notas': _notas_legible(r.get('notas', '')),
            })
    except Exception as err:
        import traceback
        traceback.print_exc()
        print(f"[ERROR obtener_ventas_detalladas] {err}")
    finally:
        try:
            if cursor:
                cursor.close()
            if conexion:
                conexion.close()
        except Exception:
            pass
    return documentos
