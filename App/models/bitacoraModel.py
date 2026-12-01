"""Bitácora de acciones sensibles (tabla pos_bitacora)."""

from database.bd import conectar


def registrar(id_usuario, accion: str, detalle: str = "", id_autoriza=None, motivo=None) -> None:
    """Anota una acción; nunca lanza (la bitácora no puede romper lo que ya se guardó)."""
    try:
        conexion = conectar()
        if conexion is None:
            raise ConnectionError("sin conexión a la base de datos")
        try:
            cursor = conexion.cursor()
            cursor.execute(
                "INSERT INTO pos_bitacora (fecha, id_usuario, id_autoriza, accion, detalle, motivo) "
                "VALUES (NOW(), %s, %s, %s, %s, %s)",
                (id_usuario, id_autoriza, accion, detalle, motivo))
            conexion.commit()
        finally:
            conexion.close()
    except Exception as err:
        print(f"Error al escribir la bitácora: {err}")


def listar(desde: str | None, hasta: str | None, id_usuario: int | None, accion: str | None,
           limite=500) -> list[dict]:
    """Más recientes primero; desde/hasta son fechas 'AAAA-MM-DD' (hasta inclusive)."""
    filtros, args = [], []
    if desde:
        filtros.append("b.fecha >= %s")
        args.append(desde)
    if hasta:
        filtros.append("b.fecha < DATE_ADD(%s, INTERVAL 1 DAY)")
        args.append(hasta)
    if id_usuario:
        filtros.append("b.id_usuario = %s")
        args.append(id_usuario)
    if accion:
        filtros.append("b.accion = %s")
        args.append(accion)
    donde = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(
            "SELECT b.id, b.fecha, b.id_usuario, b.id_autoriza, b.accion, b.detalle, b.motivo, "
            "u.nombre AS nombre_usuario, a.nombre AS nombre_autoriza "
            "FROM pos_bitacora b LEFT JOIN usuarios u ON u.id_usuario = b.id_usuario "
            f"LEFT JOIN usuarios a ON a.id_usuario = b.id_autoriza {donde} "
            "ORDER BY b.fecha DESC, b.id DESC LIMIT %s", (*args, int(limite)))
        return cursor.fetchall()
    finally:
        conexion.close()
