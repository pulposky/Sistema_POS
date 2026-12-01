"""Aplica en orden las migraciones .sql de migrations/ que aún no se han corrido."""

import os

from database import bd

CARPETA = os.path.join(os.path.dirname(__file__), "migrations")


def _sentencias(texto):
    """Parte el script en sentencias por ';' sin cortar dentro de comillas ni comentarios '--'."""
    sentencias, actual, comilla = [], [], None
    for linea in texto.splitlines():
        if comilla is None and linea.lstrip().startswith("--"):
            continue
        for c in linea:
            if comilla:
                if c == comilla:
                    comilla = None
            elif c in "'\"`":
                comilla = c
            elif c == ";":
                sentencias.append("".join(actual).strip())
                actual = []
                continue
            actual.append(c)
        actual.append("\n")
    sentencias.append("".join(actual).strip())
    return [s for s in sentencias if s]


def aplicar(conexion=None):
    """Aplica las migraciones pendientes y devuelve los nombres aplicados.

    Lanza RuntimeError con el nombre del archivo si alguno falla.
    """
    propia = conexion is None
    conexion = conexion or bd.conectar()
    if conexion is None:
        raise RuntimeError("No hay conexión a la base de datos")
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS pos_migraciones ("
            "nombre VARCHAR(100) NOT NULL PRIMARY KEY, aplicada DATETIME NOT NULL)"
        )
        cursor.execute("SELECT nombre FROM pos_migraciones")
        hechas = {fila[0] for fila in cursor.fetchall()}
        aplicadas = []
        for nombre in sorted(f for f in os.listdir(CARPETA) if f.endswith(".sql")):
            if nombre in hechas:
                continue
            try:
                with open(os.path.join(CARPETA, nombre), encoding="utf-8") as f:
                    for sentencia in _sentencias(f.read()):
                        cursor.execute(sentencia)
                        if cursor.with_rows:  # EXECUTE de 'SELECT 0' deja filas sin leer
                            cursor.fetchall()
                cursor.execute(
                    "INSERT INTO pos_migraciones (nombre, aplicada) VALUES (%s, NOW())", (nombre,)
                )
                conexion.commit()
            except Exception as error:
                raise RuntimeError(f"Falló la migración {nombre}: {error}") from error
            aplicadas.append(nombre)
        return aplicadas
    finally:
        if propia:
            conexion.close()
