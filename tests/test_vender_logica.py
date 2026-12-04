# Lógica de la pantalla Vender sin base de datos ni impresora.
# Ejecutar: .venv\Scripts\python tests\test_vender_logica.py
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
import utils.generarFactura as gf
from controllers import ventasController as vc
vc.cajaModel.turno_abierto = lambda id_usuario: {"id_turno": 1}  # sin tocar la base real

def test_notas_como_texto():
    assert vc.notas_como_texto('{"SenaEmpresa":"a","Campesena":"b"}') == "SenaEmpresa: a\nCampesena: b"
    assert vc.notas_como_texto("Banco ref 9") == "Banco ref 9"
    assert vc.notas_como_texto("123") == "123"
    assert vc.notas_como_texto(None) == ""
test_notas_como_texto()

carpeta = tempfile.mkdtemp()
gf._carpeta_facturas = lambda tipo=None: carpeta

lineas = [{"id": 7, "nombre": "Resma", "cantidad": 1, "unidad": "UND", "precio": 10000,
           "subtotal": 10000}]
vc.cargar_factura = lambda id_venta: {
    "factura": {"total": 10000, "metodo_pago": "Efectivo", "dinero_recibido": 10000, "cambio": 0,
                "fecha": "2026-11-29 10:00:00", "notas": '{"SenaEmpresa": "a"}'},
    "cliente": {"nombre": "Ana"}, "productos": lineas, "usuario_factura": {"nombre": "Caja"},
}
usuario = {"nombre": "Caja", "id_usuario": 1}

# M1: stock 5 con 5 sin marca y 1 autorizada: ninguna de las dos vuelve a pedir la clave al cobrar
a = {"id": 1, "cantidad": 5, "stock": 5}
b = {"id": 1, "cantidad": 1, "stock": 5, "sin_stock_autorizado": True, "unidades_autorizadas": 1.0}
assert vc.otras_unidades_sin_autorizar(a, [a, b]) == 0 and vc.otras_unidades_sin_autorizar(b, [a, b]) == 5
assert not vc.necesita_autorizacion_stock(a, 5, vc.otras_unidades_sin_autorizar(a, [a, b]))
assert not vc.necesita_autorizacion_stock(b, 1, vc.otras_unidades_sin_autorizar(b, [a, b]))
c = {"id": 1, "cantidad": 1, "stock": 5}  # sin autorizar la tercera sí pide
assert vc.necesita_autorizacion_stock(c, 1, vc.otras_unidades_sin_autorizar(c, [a, c]))

# Sin impresora: devuelve el PDF ya generado (sin abrirlo)
vc.imprimir_factura_datos = lambda **_: False
impreso, ruta = vc.imprimir_o_ofrecer_pdf(5, usuario)
assert impreso is False and ruta and os.path.isfile(ruta) and os.path.getsize(ruta) > 0, ruta

# La impresora lanza una excepción: cuenta como no impreso y se ofrece el PDF
def revienta(**_):
    raise OSError("impresora desconectada")
vc.imprimir_factura_datos = revienta
impreso, ruta = vc.imprimir_o_ofrecer_pdf(5, usuario)
assert impreso is False and ruta and os.path.isfile(ruta), ruta

# Con impresora: no hace falta PDF
vc.imprimir_factura_datos = lambda **_: True
assert vc.imprimir_o_ofrecer_pdf(5, usuario) == (True, None)

# Reimpresión: marcada como copia, con el usuario y la fecha originales; el cobro normal no
vistos = []
vc.imprimir_factura_datos = lambda **kw: vistos.append(kw) or True
vc.imprimir_o_ofrecer_pdf(5, {"nombre": "Otro"}, es_copia=True)
assert vistos[-1]["es_copia"] is True and vistos[-1]["usuario"] == {"nombre": "Caja"}, vistos[-1]
assert vistos[-1]["fecha_actual"] == "2026-11-29 10:00:00"
vc.imprimir_o_ofrecer_pdf(5, usuario)
assert "es_copia" not in vistos[-1] and vistos[-1]["usuario"] is usuario
vc.imprimir_factura_datos = lambda **_: False  # sin impresora la copia también ofrece el PDF
assert vc.imprimir_o_ofrecer_pdf(5, usuario, es_copia=True)[1]
vc.imprimir_factura_datos = lambda **_: True

# Venta que no existe: nada que imprimir
vc.cargar_factura = lambda id_venta: None
assert vc.imprimir_o_ofrecer_pdf(99, usuario) == (False, None)

# Cobro completo: imprime con los datos en memoria y archiva el PDF; sin impresora ofrece el PDF
pago = {"metodo_pago": "Efectivo", "dinero_recibido": 10000, "cambio": 0}
vc.guardar_factura = lambda datos, productos: 7
vc.imprimir_factura_datos = lambda **kw: kw["productos"] == lineas
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["id_factura"] == 7 and r["impreso"] is True and os.path.isfile(r["ruta_pdf"]), r
vc.imprimir_factura_datos = lambda **_: False
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["impreso"] is False and os.path.isfile(r["ruta_pdf"]), r
vc.imprimir_factura_datos = revienta  # ya guardada: la impresora que revienta no propaga
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["id_factura"] == 7 and r["impreso"] is False and os.path.isfile(r["ruta_pdf"]), r
# El PDF revienta (disco lleno, permisos): la venta guardada se devuelve igual, sin PDF
pdf_real = vc.generar_factura_pdf
def pdf_revienta(**_):
    raise OSError("disco lleno")
vc.generar_factura_pdf = pdf_revienta
for impresora in (lambda **_: True, lambda **_: False):
    vc.imprimir_factura_datos = impresora
    r = vc.confirmar_factura(pago, lineas, None, usuario)
    assert r["id_factura"] == 7 and r["ruta_pdf"] is None, r
vc.generar_factura_pdf = pdf_real
vc.guardar_factura = lambda datos, productos: None
assert vc.confirmar_factura(pago, lineas, None, usuario) is None

# Código exacto agrega directo; si no, se muestra la lista
p1 = {"id_producto": 1, "codigo": "770123", "nombre": "Abono"}
p2 = {"id_producto": 2, "codigo": "7701234", "nombre": "Abono grande"}
assert vc.producto_por_codigo_exacto("770123", [p1, p2]) is p1
assert vc.producto_por_codigo_exacto(" 770123 ", [p1, p2]) is p1
assert vc.producto_por_codigo_exacto("7701", [p1, p2]) is None
assert vc.producto_por_codigo_exacto("abono", [p1, p2]) is None
assert vc.producto_por_codigo_exacto("770123", [p1, dict(p1, id_producto=3)]) is None  # código repetido

# Números del cajero: coma decimal; nan/inf y lo que no supera el mínimo se rechazan
assert vc.numero_valido("1,5", 0) == 1.5 and vc.numero_valido("0", None) == 0
for malo in ("nan", "inf", "-inf", "NaN", "abc", "", None):
    assert vc.numero_valido(malo, None) is None, malo
assert vc.numero_valido("0", 0) is None and vc.numero_valido("-2", 0) is None

# Autorización de stock: con factor 10, 1 caja y stock 9 pide; con stock 10 o ya autorizada no
assert vc.necesita_autorizacion_stock({"stock": 9, "factor": 10}, 1) is True
assert vc.necesita_autorizacion_stock({"stock": 10, "factor": 10}, 1) is False
assert vc.necesita_autorizacion_stock({"stock": 9, "factor": 10, "unidades_autorizadas": 10}, 1) is False
assert vc.necesita_autorizacion_stock({"stock": 9, "factor": 10, "unidades_autorizadas": 10}, 2) is True  # sube: repide
assert vc.necesita_autorizacion_stock({"stock": 5}, 3, 3) is True  # cuenta otras líneas del producto

# Descuento con tope: 10 % de tope (cajero) y sin tope (admin)
cajero = {"rol": "Cajero", "permisos": {"descuentos": 10}}
assert vc.necesita_autorizacion_descuento(cajero, 10, {}) is False  # bajo/en el tope
assert vc.necesita_autorizacion_descuento(cajero, 15, {}) is True   # sobre el tope
assert vc.necesita_autorizacion_descuento(cajero, 15, {"descuento_autorizado": 15}) is False  # ya autorizado
assert vc.necesita_autorizacion_descuento(cajero, 20, {"descuento_autorizado": 15}) is True   # sube más
assert vc.necesita_autorizacion_descuento({"rol": "Administrador"}, 90, {}) is False

confirmar_real = vc.confirmar_factura

# ---------------- Pantalla Vender con página falsa (sin BD ni impresora) ----------------
import flet as ft
import views.vender as vista


def _por_data(control, etiqueta):
    """Control de la pantalla marcado con data=etiqueta (tabla, pestanas, buscador, encabezado)."""
    if getattr(control, "data", None) == etiqueta:
        return control
    hijos = list(getattr(control, "controls", None) or [])
    if getattr(control, "content", None) is not None:
        hijos.append(control.content)
    for hijo in hijos:
        if (hallado := _por_data(hijo, etiqueta)) is not None:
            return hallado

from ui.shell import Contexto


class Pagina:
    def __init__(self):
        self.overlay = []
    def update(self):
        pass
    def run_task(self, fn, *a):
        pass


abono = {"id_producto": 1, "codigo": "770", "nombre": "Abono", "precio": 1000, "stock": 50,
         "unidad": "UND", "descuento": 0}
vista.buscar_productos_bd = lambda t: [abono]
vista.revisar_caja = lambda ctx, *a: True  # con la caja abierta (sin tocar la base real)
vc.obtener_presentaciones = lambda idp: []
pagos = []  # (total, callback) de cada diálogo de pago abierto
vista.metodo_pago_view = lambda pag, total, cb, **kw: pagos.append((total, cb)) or ft.AlertDialog()
guardadas = []
vc.confirmar_factura = lambda **kw: guardadas.append(kw) or {"id_factura": len(guardadas), "ruta_pdf": None, "impreso": True}

pag = Pagina()
sec = vista.vender(Contexto(pag, {"nombre": "Caja", "usuario": "c", "id_usuario": 1}, lambda *a, **k: None, None))
tecla = lambda k, **mods: sec.al_teclado(type("T", (), dict(key=k, **mods))())
buscador = _por_data(sec.contenido, "buscador")
tabla = _por_data(sec.contenido, "tabla")
avisos = lambda: [c.content.value for c in pag.overlay if isinstance(c, ft.SnackBar)]
campo_cantidad = lambda: tabla.rows[0].cells[1].content.controls[1]

buscador.value = "770"; buscador.on_submit(None)
assert sec.puede_salir() == "Tienes una venta sin cobrar."

# Sin Enter no se aplica: al perder el foco vuelve al valor cobrado y la tabla no se redibuja
fila = tabla.rows[0]
campo_cantidad().value = "5"; campo_cantidad().on_blur(None)
assert tabla.rows[0] is fila and campo_cantidad().value == "1" and "Enter" in avisos()[-1]
# Escrito sin Enter y F2: el diálogo cobra lo mismo que se guarda
campo_cantidad().value = "5"
assert tecla("F2")
total, cb = pagos[-1]
assert total == 1000 and campo_cantidad().value == "1"
# Sin caja abierta (o con turno viejo) F2 no abre el pago
n_pagos = len(pagos)
vista.revisar_caja = lambda ctx, *a: False
assert tecla("F2") and len(pagos) == n_pagos
vista.revisar_caja = lambda ctx, *a: True
# Segundo F2 con el diálogo abierto: no abre otro
assert pag.overlay[-1].open  # el diálogo de pago sigue abierto
tecla("F2"); assert len(pagos) == 1
# El diálogo llama dos veces: se guarda una sola vez
cb({"metodo_pago": "Efectivo"}); cb({"metodo_pago": "Efectivo"})
assert len(guardadas) == 1 and guardadas[0]["productos"][0]["cantidad"] == 1 and not tabla.rows

# nan/inf en cantidad o descuento: rechazados
buscador.value = "770"; buscador.on_submit(None)
for celda in (campo_cantidad, lambda: tabla.rows[0].cells[4].content):
    for malo in ("nan", "inf"):
        c = celda()
        c.value = malo; c.on_submit(None)
        assert "no válido" in avisos()[-1]
assert tabla.rows[0].cells[5].content.value == "$1,000.00"
# Enter sí aplica
campo_cantidad().value = "3"; campo_cantidad().on_submit(None)
assert tabla.rows[0].cells[5].content.value == "$3,000.00"

# La BD falla al cobrar: aviso y la venta sigue abierta, se puede volver a cobrar
def bd_caida(**kw):
    raise RuntimeError("sin conexión")
vc.confirmar_factura = bd_caida
for d in pag.overlay:  # el diálogo real se cierra antes de llamar
    if isinstance(d, ft.AlertDialog):
        d.open = False
tecla("F2"); pagos[-1][1]({"metodo_pago": "Efectivo"})
assert "No fue posible guardar" in avisos()[-1] and len(tabla.rows) == 1

# Con modificadores no son atajos (Alt+F4, Ctrl+F5)
assert tecla("F4", alt=True) is False and tecla("F5", ctrl=True) is False and len(tabla.rows) == 1
assert tecla("F4") and sec.puede_salir() == "Tienes 1 ventas en espera."
buscador.value = "770"; buscador.on_submit(None)
assert sec.puede_salir() == "Tienes una venta sin cobrar. Tienes 1 ventas en espera."

# Guardada pero el PDF revienta (confirmar_factura real): la venta se cierra y se avisa
vc.confirmar_factura = confirmar_real
vc.guardar_factura = lambda datos, productos: 20
vc.imprimir_factura_datos = lambda **_: True
vc.generar_factura_pdf = pdf_revienta
for d in pag.overlay:
    if isinstance(d, ft.AlertDialog):
        d.open = False
assert tecla("F2")
pagos[-1][1]({"metodo_pago": "Efectivo", "dinero_recibido": 1000, "cambio": 0})
assert not tabla.rows and "no se pudo generar el PDF" in avisos()[-1], avisos()[-1]
assert sec.puede_salir() == "Tienes 1 ventas en espera."

# ---------------- Autorización de stock y descuento en la pantalla ----------------
vc.confirmar_factura = confirmar_real
pedidos = []   # lo que se pidió: (permiso, motivo)
respuesta = {"admin": {"id_usuario": 9}, "motivo": "cliente fiel", "acepta": True}
def exigir_falso(permiso, al_autorizar, motivo=False, **kw):
    pedidos.append(permiso)
    if respuesta["acepta"]:
        al_autorizar(respuesta["admin"], respuesta["motivo"] if motivo else None)
escaso = {"id_producto": 2, "codigo": "880", "nombre": "Escaso", "precio": 100, "stock": 5, "unidad": "UND", "descuento": 0}
vista.buscar_productos_bd = lambda t: [escaso]
vc.obtener_presentaciones = lambda idp: [{"nombre": "Caja x10", "factor": 10}]
cajero = {"nombre": "Caja", "usuario": "c", "id_usuario": 1, "rol": "Cajero", "permisos": {"descuentos": 10}}
pag2 = Pagina()
_creadas = []
_Espera = vista.DocumentosEnEspera
vista.DocumentosEnEspera = lambda *a: _creadas.append(_Espera(*a)) or _creadas[-1]
sec2 = vista.vender(Contexto(pag2, cajero, lambda *a, **k: None, None, exigir=exigir_falso))
vista_espera = lambda: _creadas[-1]
tabla2 = _por_data(sec2.contenido, "tabla")
buscador2 = _por_data(sec2.contenido, "buscador")
buscador2.value = "880"; buscador2.on_submit(None)
linea2 = lambda: tabla2.rows[0]
cant2 = lambda: tabla2.rows[0].cells[1].content.controls[1]
desc2 = lambda: tabla2.rows[0].cells[4].content
def poner(campo, valor):
    campo.value = valor; campo.on_submit(None)
def linea_actual():
    return vista_espera().actual["productos"][0]

# stock 5: vender 5 no pide; 6 sí
assert pedidos == []
poner(cant2(), "5"); assert pedidos == []
poner(cant2(), "6"); assert pedidos == ["vender_sin_stock"]
l = linea_actual()
assert l["sin_stock_autorizado"] and l["unidades_autorizadas"] == 6 and l["motivo"] == "cliente fiel" and l["id_autoriza_stock"] == 9

# test_subir_cantidad_tras_autorizar_repide: 6 -> 7 vuelve a pedir; 6 -> 6 o menos no
pedidos.clear(); poner(cant2(), "7"); assert pedidos == ["vender_sin_stock"] and linea_actual()["unidades_autorizadas"] == 7
pedidos.clear(); poner(cant2(), "6"); assert pedidos == [] and linea_actual()["sin_stock_autorizado"]

# test_bajar_cantidad_quita_marca: al caber en el stock se quita la marca
poner(cant2(), "4")
l = linea_actual()
assert pedidos == [] and "sin_stock_autorizado" not in l and "unidades_autorizadas" not in l and "id_autoriza_stock" not in l

# test_cambio_presentacion_repide: 1 caja x10 = 10 unidades > 5; cancelado, no cambia
respuesta["acepta"] = False
presentacion = lambda: tabla2.rows[0].cells[2].content
presentacion().value = "10"; presentacion().on_select(type("E", (), {"control": presentacion()})())
assert pedidos == ["vender_sin_stock"] and linea_actual()["factor"] == 1
respuesta["acepta"] = True
pedidos.clear(); presentacion().value = "10"; presentacion().on_select(type("E", (), {"control": presentacion()})())
assert linea_actual()["factor"] == 10 and linea_actual()["unidades_autorizadas"] == 40

# Descuento: dentro del tope (10 %) no pide; por encima pide admin; ya autorizado no repite
pedidos.clear(); poner(desc2(), "10"); assert pedidos == []
poner(desc2(), "15"); assert pedidos == ["admin"] and linea_actual()["id_autoriza_descuento"] == 9
pedidos.clear(); poner(desc2(), "12"); assert pedidos == []

# Bitácora tras el commit (bitácora falsa)
anotadas = []
vc.bitacoraModel.registrar = lambda *a, **k: anotadas.append((a[1], k.get("id_autoriza"), k.get("motivo")))
vc.guardar_factura = lambda datos, productos: 30
vc.imprimir_factura_datos = lambda **_: True
vc.generar_factura_pdf = pdf_real
vc.confirmar_factura({"metodo_pago": "Efectivo", "dinero_recibido": 0, "cambio": 0}, [linea_actual()], None, cajero)
# test_bitacora_sin_stock_registra y descuento 12 % > tope 10: ambas, cada una con su admin
assert ("vender_sin_stock", 9, "cliente fiel") in anotadas and ("descuento", 9, None) in anotadas, anotadas
# test_bitacora_descuento_solo_sobre_tope: bajado a 8 % ya no se anota
anotadas.clear()
l = dict(linea_actual(), descuento=8)
vc.confirmar_factura({"metodo_pago": "Efectivo", "dinero_recibido": 0, "cambio": 0}, [l], None, cajero)
assert [a for a in anotadas if a[0] == "descuento"] == []

# ---------------- Diálogo de método de pago (el real) ----------------
import asyncio
import dataclasses
from flet.utils.validation import validate
from utils.metodoPago import METODOS, metodo_pago_view, pagos_sugeridos


def controles(c, vistos):
    """Todos los controles que cuelgan de c."""
    if isinstance(c, (list, tuple)):
        for x in c:
            controles(x, vistos)
    elif isinstance(c, ft.BaseControl) and id(c) not in vistos:
        vistos[id(c)] = c
        for campo in dataclasses.fields(c):
            if campo.name not in ("parent", "page"):
                controles(getattr(c, campo.name, None), vistos)
    return list(vistos.values())


class Pago:
    """Diálogo abierto con lo que necesita la prueba."""
    def __init__(self, total, **kw):
        self.recibidos = []
        # El diálogo ya está cerrado cuando llega el pago
        self.dlg = metodo_pago_view(Pagina(), total, lambda p: self.recibidos.append((self.dlg.open, p)), **kw)
        self.dlg.open = True
        self.boton = self.dlg.actions[1]
    def tecla(self, k, **mods):
        asyncio.run(self.dlg.al_teclado(type("T", (), dict(key=k, **mods))()))
    def escribir(self, etiqueta, valor):
        campo = next(c for c in controles(self.dlg, {}) if isinstance(c, ft.TextField) and etiqueta in c.label)
        campo.value = valor
        if campo.on_change:
            campo.on_change(None)
    def textos(self):
        return [c.value for c in controles(self.dlg, {}) if isinstance(c, ft.Text)]


def test_cada_metodo_se_dibuja_y_se_entrega():
    for i, (metodo, _, _) in enumerate(METODOS, 1):
        p = Pago(50000)
        p.tecla(f"F{i}")
        vistos = controles(p.dlg, {})
        assert len(vistos) > 40, len(vistos)
        for c in vistos:
            validate(c)
        if metodo in ("Efectivo", "Mixto"):
            assert p.boton.disabled and p.boton.content == "Falta dinero"
            p.tecla("Enter"); assert p.dlg.open and not p.recibidos  # sin plata no se confirma
            p.escribir("efectivo", "50.000")
        assert not p.boton.disabled
        p.escribir("Notas", " ref 9 ")
        p.tecla("Enter"); p.boton.on_click(None)  # Enter sobre el botón: una sola vez
        (abierto, pago), = p.recibidos
        ef, tr = {"Efectivo": (50000, 0), "Mixto": (50000, 0), "Credito": (0, 0)}.get(metodo, (0, 50000))
        esperado = dict(metodo_pago=metodo, dinero_recibido=ef + tr, efectivo=ef, transferencia=tr, cambio=0, notas="ref 9")
        if metodo == "Credito":
            esperado["id_autoriza"] = None
        assert not abierto and pago == esperado, pago
test_cada_metodo_se_dibuja_y_se_entrega()


def test_montos_con_separador_de_miles():
    p = Pago(87500)
    p.tecla("F1"); p.escribir("efectivo", "100.000")  # cien mil, no cien
    assert "Cambio" in p.textos() and "$12,500" in p.textos() and not p.boton.disabled
    p.escribir("efectivo", "80.000"); assert "Falta" in p.textos() and "$7,500" in p.textos()
    for malo in ("abc", "nan", "-90000"):
        p.escribir("efectivo", malo); assert p.boton.disabled and p.boton.content == "Monto no válido"
    p.tecla("F5"); p.escribir("transferencia", "50.000"); p.escribir("efectivo", "40.000")
    p.tecla("Numpad Enter")
    pago = p.recibidos[0][1]
    assert (pago["transferencia"], pago["efectivo"], pago["cambio"]) == (50000, 40000, 2500)
    # Transferencia mayor al total: el cambio saldría de una caja sin efectivo
    p = Pago(10000); p.tecla("F5"); p.escribir("transferencia", "12000")
    assert p.boton.disabled and "Sobra en la transferencia" in p.textos() and "$2,000" in p.textos()
    p.tecla("Enter"); assert not p.recibidos
    # Lo escrito en Mixto no cuenta al volver a Efectivo
    p = Pago(1000); p.tecla("F5"); p.escribir("transferencia", "1000"); p.tecla("F1"); assert p.boton.disabled
    # Total con centavos: el botón Exacto alcanza y no da cambio negativo
    p = Pago(23333.33); p.tecla("F1"); p.tecla("F7"); p.tecla("Enter")
    assert p.recibidos[0][1]["efectivo"] == 23333 and p.recibidos[0][1]["cambio"] == 0
    assert pagos_sugeridos(23500) == [25000, 30000, 40000, 50000, 100000]
    assert pagos_sugeridos(187300) == [190000, 200000] and pagos_sugeridos(1200)[0] == 2000
test_montos_con_separador_de_miles()


def test_cancelar_y_credito_con_permiso():
    p = Pago(1000); p.tecla("F4", alt=True); p.tecla("Escape"); p.tecla("Enter")
    assert not p.dlg.open and not p.recibidos
    p = Pago(1000); p.dlg.actions[0].on_focus(None); p.tecla("Enter")  # Enter con Cancelar enfocado
    assert not p.dlg.open and not p.recibidos
    pedidos = []
    p = Pago(1000, exigir=lambda permiso, ok: pedidos.append((permiso, ok)))
    p.tecla("F6"); p.tecla("Enter")
    assert pedidos[0][0] == "credito" and not p.dlg.open and not p.recibidos
    pedidos[0][1]({"id_usuario": 9}, None)
    assert p.recibidos[0][1]["id_autoriza"] == 9
test_cancelar_y_credito_con_permiso()
print("OK")
