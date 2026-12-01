"""Permisos por usuario (tabla pos_permisos)."""

from database.bd import conectar


def cargar(id_usuario: int) -> dict[str, float | None]:
    """permiso -> tope (None si no aplica). Lanza si no hay base: quien llama decide."""
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT permiso, tope FROM pos_permisos WHERE id_usuario = %s", (id_usuario,))
        return {p: (float(t) if t is not None else None) for p, t in cursor.fetchall()}
    finally:
        conexion.close()


def guardar(id_usuario: int, permisos: dict[str, float | None]) -> None:
    """Reemplaza todos los permisos del usuario en una transacción."""
    conexion = conectar()
    if conexion is None:
        raise ConnectionError("sin conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM pos_permisos WHERE id_usuario = %s", (id_usuario,))
        for permiso, tope in permisos.items():
            cursor.execute("INSERT INTO pos_permisos (id_usuario, permiso, tope) VALUES (%s, %s, %s)",
                           (id_usuario, permiso, tope))
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()
