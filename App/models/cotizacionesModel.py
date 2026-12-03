"""Cotizaciones (pos_cotizacion y pos_detalle_cotizacion). Nunca toca el stock."""

from database.bd import conectar


def _conexion():
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    return conexion


def guardar(cabecera: dict, lineas: list[dict]) -> int:
    """Cabecera y líneas en una sola transacción; devuelve el id de la cotización."""
    conexion = _conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "INSERT INTO pos_cotizacion (fecha, id_cliente, id_usuario, total, vigente_hasta, notas) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (cabecera["fecha"], cabecera["id_cliente"], cabecera["id_usuario"], cabecera["total"],
             cabecera["vigente_hasta"], cabecera.get("notas") or None))
        id_cotizacion = cursor.lastrowid
        cursor.executemany(
            "INSERT INTO pos_detalle_cotizacion "
            "(id_cotizacion, id_producto, cantidad, factor, presentacion, precio, descuento, subtotal) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [(id_cotizacion, l["id_producto"], l["cantidad"], l["factor"], l["presentacion"], l["precio"],
              l["descuento"], l["subtotal"]) for l in lineas])
        conexion.commit()
        return id_cotizacion
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def listar(estado: str | None, texto: str | None) -> list[dict]:
    """Últimas 200 cotizaciones, por estado y por número o nombre del cliente."""
    condiciones, parametros = [], []
    if estado:
        condiciones.append("c.estado = %s")
        parametros.append(estado)
    texto = (texto or "").strip()
    if texto:
        condiciones.append("(c.id_cotizacion = %s OR cl.nombre LIKE %s)")
        parametros += [int(texto) if texto.isdigit() else 0, f"%{texto}%"]
    conexion = _conexion()
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(
            "SELECT c.id_cotizacion, c.fecha, c.id_cliente, cl.nombre AS cliente, c.total, c.vigente_hasta, "
            "c.estado, c.id_venta FROM pos_cotizacion c LEFT JOIN clientes cl ON cl.id_cliente = c.id_cliente "
            + ("WHERE " + " AND ".join(condiciones) + " " if condiciones else "")
            + "ORDER BY c.id_cotizacion DESC LIMIT 200", parametros)
        return cursor.fetchall()
    finally:
        conexion.close()


def obtener(id_cotizacion) -> dict | None:
    """Cabecera con `cliente` (dict o None) y `lineas` (con nombre y código del producto si aún existe)."""
    conexion = _conexion()
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT * FROM pos_cotizacion WHERE id_cotizacion = %s", (id_cotizacion,))
        cabecera = cursor.fetchone()
        if not cabecera:
            return None
        cursor.execute("SELECT * FROM clientes WHERE id_cliente = %s", (cabecera["id_cliente"],))
        cabecera["cliente"] = cursor.fetchone()
        cursor.execute(
            "SELECT d.*, p.nombre, p.codigo FROM pos_detalle_cotizacion d "
            "LEFT JOIN producto p ON p.id_producto = d.id_producto WHERE d.id_cotizacion = %s ORDER BY d.id",
            (id_cotizacion,))
        cabecera["lineas"] = cursor.fetchall()
        return cabecera
    finally:
        conexion.close()


def producto_actual(id_producto) -> dict | None:
    """La fila vigente del producto (stock y oferta de hoy), o None si ya no existe."""
    conexion = _conexion()
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT * FROM producto WHERE id_producto = %s", (id_producto,))
        return cursor.fetchone()
    finally:
        conexion.close()


def _cerrar_abierta(id_cotizacion, nuevo_estado: str, id_venta=None) -> bool:
    """Pasa una cotización ABIERTA a otro estado; False si ya no estaba abierta."""
    conexion = _conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("UPDATE pos_cotizacion SET estado = %s, id_venta = %s "
                       "WHERE id_cotizacion = %s AND estado = 'ABIERTA'", (nuevo_estado, id_venta, id_cotizacion))
        conexion.commit()
        return cursor.rowcount == 1
    finally:
        conexion.close()


def marcar_convertida(id_cotizacion, id_venta) -> bool:
    return _cerrar_abierta(id_cotizacion, "CONVERTIDA", id_venta)


def anular(id_cotizacion) -> bool:
    return _cerrar_abierta(id_cotizacion, "ANULADA")
