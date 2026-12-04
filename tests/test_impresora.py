# Impresora por equipo y diseño del ticket. Ejecutar: .venv\Scripts\python tests\test_impresora.py
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
from utils import generarFactura as gf, impresora
from views.adminImpresion import _MUESTRA

# Sin configurar: XPrinter automática, 58 mm, y nada del teléfono ni el horario viejos
assert impresora.de_este_equipo() == ("", "58")
estilo = impresora.diseno()
assert not estilo["logo"] and not estilo["cortar"] and estilo["cliente"] and estilo["total_grande"]
texto = gf._crear_texto_ticket(**_MUESTRA)
assert "Gracias por su compra" in texto and "3125290330" not in texto and "HORARIO" not in texto

# El papel cambia el ancho y las opciones quitan o agregan líneas
for papel, ancho in (("58", 32), ("80", 48), ("hoja", 48)):
    t = gf._crear_texto_ticket(**_MUESTRA, diseno={**estilo, "papel": papel, "pie": "Lunes a sábado\nCambios en 5 días con factura"})
    assert max(map(len, t.split("\r\n"))) == ancho and "Lunes a sábado" in t
t = gf._crear_texto_ticket(**_MUESTRA, diseno={**estilo, "cliente": False, "cajero": False, "codigo": False, "mensaje": ""})
assert "Cliente" not in t and "Atendido" not in t and "Cod:" not in t and "Gracias" not in t

# Bytes de la térmica: total resaltado, corte y logo solo si se piden
datos = impresora.datos_termica(texto, estilo, True)
assert b"\x1b!\x18TOTAL:" in datos and b"\x1dV" not in datos and b"\x1dv0" not in datos
datos = impresora.datos_termica(texto, {**estilo, "cortar": True, "logo": True, "total_grande": False}, True)
assert datos.endswith(b"\x1dV\x42\x00") and b"\x1b!" not in datos
i = datos.index(b"\x1dv0\x00") + 4
ancho, alto = int.from_bytes(datos[i:i + 2], "little"), int.from_bytes(datos[i + 2:i + 4], "little")
assert ancho == 24 and datos[i + 4 + ancho * alto:][:4] == b"\n\x1ba\x00"  # el tamaño declarado es el que va
assert b"\x1dv0" not in impresora.datos_termica(texto, {**estilo, "logo": True}, False)  # el cierre de caja no lleva logo

# Cada equipo guarda lo suyo; el diseño es común
guardado = {}
configModel.guardar = guardado.update
impresora.guardar("EPSON", "80", estilo)
assert guardado[f"impresora_{impresora.EQUIPO}"] == "EPSON" and guardado["ticket_logo"] == "0"
assert all(len(clave) <= 40 for clave in guardado)  # pos_config.clave es VARCHAR(40)
configModel._cache.update(guardado)
enviado = []
puerto = {"EPSON": "USB001", "PDF": "PORTPROMPT:"}
impresora.win32print = SimpleNamespace(
    OpenPrinter=lambda n: n, ClosePrinter=lambda h: None,
    GetPrinter=lambda h, nivel: {"pPortName": puerto[h], "pDriverName": h})
impresora._imprimir_termica = lambda nombre, datos: enviado.append(nombre)
assert gf.imprimir_ticket_termico("hola") is True and enviado == ["EPSON"]
# Una virtual abre una ventana para guardar: al cobrar se salta (el POS ofrece el PDF); la prueba sí la usa
assert gf.imprimir_ticket_termico("hola", "PDF") is False and enviado == ["EPSON"]
assert impresora.imprimir("hola", "PDF", estilo, virtual=True) and enviado == ["EPSON", "PDF"]


def falla(*a):
    raise OSError("apagada")


impresora._imprimir_termica = falla
assert gf.imprimir_ticket_termico("hola") is False and gf.imprimir_ticket_termico("hola", "otra") is False  # una venta guardada nunca se cae por la impresora

# La configuración se relee cada minuto (cambios de otra caja) y, sin base, sigue con lo último leído
configModel._leida = -1000.0
configModel.conectar = lambda: None
configModel._cache = {**configModel.DEFECTOS, "ticket_mensaje": "Vuelva pronto"}
assert configModel.obtener("ticket_mensaje") == "Vuelva pronto" and configModel.cargada()
configModel._cache = None  # nunca se leyó: defectos, pero avisa que no son los guardados
assert configModel.obtener("ticket_mensaje") == "Gracias por su compra" and not configModel.cargada()
print("OK")
