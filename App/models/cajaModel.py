"""Turnos de caja (tabla pos_turno_caja) y las ventas que cuentan en cada uno."""

import json

from database.bd import conectar


def _consultar(sql, args=()):
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(sql, args)
        return cursor.fetchall()
    finally:
        conexion.close()


def turno_abierto(id_usuario) -> dict | None:
    """El turno ABIERTO del usuario (como mucho hay uno) o None."""
    filas = _consultar("SELECT * FROM pos_turno_caja WHERE id_usuario = %s AND estado = 'ABIERTO' "
                       "ORDER BY id_turno DESC LIMIT 1", (id_usuario,))
    return filas[0] if filas else None


def turno_de_venta(id_venta) -> dict | None:
    """{'id_turno', 'estado'} del turno de la venta, o None si no tiene (ventas anteriores a la caja)."""
    filas = _consultar("SELECT t.id_turno, t.estado FROM venta v JOIN pos_turno_caja t ON t.id_turno = v.id_turno "
                       "WHERE v.id_venta = %s", (id_venta,))
    return filas[0] if filas else None


def abrir(id_usuario, base: float) -> int:
    """Abre un turno con la base en efectivo. Lanza ValueError si el usuario ya tiene uno abierto."""
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        # FOR UPDATE en la lectura evita que dos aperturas simultáneas pasen la validación
        cursor.execute("SELECT id_turno FROM pos_turno_caja WHERE id_usuario = %s AND estado = 'ABIERTO' "
                       "FOR UPDATE", (id_usuario,))
        if cursor.fetchone():
            raise ValueError("Ya tienes una caja abierta")
        cursor.execute("INSERT INTO pos_turno_caja (id_usuario, apertura, base_efectivo, estado) "
                       "VALUES (%s, NOW(), %s, 'ABIERTO')", (id_usuario, base))
        id_turno = cursor.lastrowid
        conexion.commit()
        return id_turno
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def cerrar(id_turno, contado: float | None, esperado: float, resumen: dict, id_cierra: int) -> None:
    """Cierra el turno. contado None = cierre forzado sin conteo (diferencia queda NULL)."""
    diferencia = None if contado is None else contado - esperado
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "UPDATE pos_turno_caja SET estado = 'CERRADO', cierre = NOW(), efectivo_contado = %s, "
            "efectivo_esperado = %s, diferencia = %s, resumen_json = %s, id_cierra = %s "
            "WHERE id_turno = %s AND estado = 'ABIERTO'",
            (contado, esperado, diferencia, json.dumps(resumen, default=str), id_cierra, id_turno))
        if cursor.rowcount != 1:
            raise ValueError("El turno ya está cerrado")
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def ventas_del_turno(id_turno) -> list[dict]:
    return _consultar("SELECT id_venta, metodo_pago, total, estado, pago_efectivo, pago_transferencia, id_apartado, "
                      "anulada_en_turno FROM venta WHERE id_turno = %s", (id_turno,))


def devoluciones_en_turno(id_turno) -> list[dict]:
    """Ventas de otros turnos anuladas estando este turno abierto (su efectivo se resta del esperado)."""
    return _consultar("SELECT id_venta, metodo_pago, total, estado, pago_efectivo, pago_transferencia, id_apartado "
                      "FROM venta WHERE anulada_en_turno = %s AND id_turno != %s", (id_turno, id_turno))


def ventas_para_informe(id_turno) -> list[dict]:
    """Las ventas del turno con hora y cliente, para el Excel del cierre."""
    return _consultar("SELECT v.id_venta, v.fecha, COALESCE(c.nombre, 'Consumidor final') AS cliente, v.metodo_pago, v.total, "
                      "v.pago_efectivo, v.pago_transferencia, v.estado, v.id_apartado FROM venta v "
                      "LEFT JOIN clientes c ON c.id_cliente = v.id_cliente WHERE v.id_turno = %s ORDER BY v.id_venta",
                      (id_turno,))


def turnos_abiertos() -> list[dict]:
    return _consultar("SELECT t.*, u.nombre FROM pos_turno_caja t LEFT JOIN usuarios u ON u.id_usuario = t.id_usuario "
                      "WHERE t.estado = 'ABIERTO'")


def listar_turnos(desde, hasta) -> list[dict]:
    """Turnos con apertura entre las fechas (inclusive), con el nombre del cajero, del más nuevo al más viejo."""
    return _consultar("SELECT t.*, u.nombre FROM pos_turno_caja t LEFT JOIN usuarios u ON u.id_usuario = t.id_usuario "
                      "WHERE t.apertura >= %s AND t.apertura < %s + INTERVAL 1 DAY ORDER BY t.id_turno DESC", (desde, hasta))
