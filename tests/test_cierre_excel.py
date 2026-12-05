"""El Excel del cierre trae el mismo resumen que la pantalla y una fila por venta del turno."""
import os, sys, tempfile
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "App"))

from openpyxl import load_workbook
from controllers.cajaController import resumen
from utils.InformeExcel import crear_informe_cierre, filas_cierre

turno = {"id_turno": 7, "base_efectivo": 100000, "nombre": "Cajero 1", "apertura": datetime(2026, 12, 5, 8, 0)}
ventas = [
    {"id_venta": 1, "metodo_pago": "Efectivo", "total": 20000, "estado": "ACTIVA", "pago_efectivo": 20000,
     "pago_transferencia": 0, "id_apartado": None, "fecha": datetime(2026, 12, 5, 9, 0), "cliente": "Ana"},
    {"id_venta": 2, "metodo_pago": "Mixto", "total": 30000, "estado": "ACTIVA", "pago_efectivo": 10000,
     "pago_transferencia": 20000, "id_apartado": None, "fecha": datetime(2026, 12, 5, 10, 0), "cliente": "-"},
    {"id_venta": 3, "metodo_pago": "Nequi", "total": 5000, "estado": "ANULADA", "pago_efectivo": 0,
     "pago_transferencia": 5000, "id_apartado": None, "fecha": datetime(2026, 12, 5, 11, 0), "cliente": "Luis"},
]
r = resumen(turno, ventas, [])
r["contado"] = 130000.0000000001
r["diferencia"] = r["contado"] - r["esperado_efectivo"]
filas = dict(filas_cierre(r))
assert filas["Esperado en caja"] == 130000 and filas["Diferencia"] == 0 and filas["Mixto (1)"] == 30000

with tempfile.TemporaryDirectory() as carpeta:
    ruta = crear_informe_cierre(r, turno, ventas, carpeta)
    libro = load_workbook(ruta)
    cierre = {f[0]: f[1] for f in libro["Cierre"].iter_rows(values_only=True)}
    assert cierre["Cajero"] == "Cajero 1" and cierre["Base en efectivo"] == 100000
    assert cierre["Esperado en caja"] == 130000 and cierre["Diferencia"] == 0
    filas_ventas = list(libro["Ventas"].iter_rows(values_only=True))
    assert len(filas_ventas) == 4 and filas_ventas[3][7] == "ANULADA" and filas_ventas[2][5] == 10000
    libro.close()

sin_conteo = dict(filas_cierre({**r, "contado": None, "diferencia": None}))
assert sin_conteo["Contado"] == "Sin conteo" and sin_conteo["Diferencia"] == "Sin conteo"
print("OK")
