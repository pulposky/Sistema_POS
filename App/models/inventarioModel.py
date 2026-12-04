"""Informe de inventario: todos los productos, sus movimientos y su stock actual."""

# Importa la función de conexión a la base de datos MySQL
from database.bd import conectar

# Modelo para construir el informe de inventario desde los movimientos.


def obtener_informe_inventario():
    """Todos los productos con sus movimientos (entradas, compras, ventas y remisiones activas)
    y su stock actual, que es el mismo que usa Vender. Lanza ConnectionError sin conexión."""

    # Conecta a la base de datos
    conexion = conectar()

    if not conexion:
        raise ConnectionError("sin conexión a la base de datos")

    # Cursor diccionario para acceder a columnas por nombre
    cursor = conexion.cursor(dictionary=True)

    # Bloque try/finally para garantizar cierre de recursos
    try:
        # Consulta SQL compleja con 4 LEFT JOINs y subconsultas
        # Cada LEFT JOIN suma las cantidades de un tipo de movimiento
        # agrupadas por producto. Se usa LEFT JOIN (no INNER) para que
        # los productos sin movimientos en alguna categoría muestren 0
        # gracias a COALESCE (que convierte NULL en 0)
        sql = """
            SELECT
                p.id_producto,
                p.codigo,
                p.nombre,
                p.unidad,
                p.categoria,
                COALESCE(e.entradas, 0) AS entradas,
                COALESCE(c.compras, 0) AS compras,
                COALESCE(v.ventas, 0) AS ventas,
                COALESCE(r.remisiones, 0) AS remisiones,
                p.stock AS stock_final
            FROM producto p
            LEFT JOIN (
                SELECT de.id_producto, SUM(de.cantidad) AS entradas
                FROM detalle_entradas de
                INNER JOIN entradas e ON e.id_entrada = de.id_entrada
                WHERE e.estado = 'ACTIVA'
                GROUP BY de.id_producto
            ) e ON e.id_producto = p.id_producto
            LEFT JOIN (
                SELECT dc.id_producto, SUM(dc.cantidad) AS compras
                FROM detalle_compras dc
                INNER JOIN compras c ON c.id_compra = dc.id_compra
                WHERE c.estado = 'ACTIVA'
                GROUP BY dc.id_producto
            ) c ON c.id_producto = p.id_producto
            LEFT JOIN (
                SELECT dv.id_producto, SUM(dv.cantidad) AS ventas
                FROM detalle_venta dv
                INNER JOIN venta v ON v.id_venta = dv.id_venta
                WHERE v.estado = 'ACTIVA'
                GROUP BY dv.id_producto
            ) v ON v.id_producto = p.id_producto
            LEFT JOIN (
                SELECT dr.id_producto, SUM(dr.cantidad) AS remisiones
                FROM detalle_remision dr
                INNER JOIN remision r ON r.id_remision = dr.id_remision
                WHERE r.estado = 'ACTIVA'
                GROUP BY dr.id_producto
            ) r ON r.id_producto = p.id_producto
            -- Ordenar por código agrupa prefijos como LAC, FRU, ABN, etc.
            ORDER BY p.codigo ASC
        """
        # Ejecuta la consulta (sin parámetros porque no hay filtros dinámicos)
        cursor.execute(sql)

        # Retorna todos los resultados como lista de diccionarios
        return cursor.fetchall()
    finally:
        # Bloque finally: se ejecuta SIEMPRE para liberar recursos
        # Independientemente de si hubo error o no
        cursor.close()
        conexion.close()
