# Cotizaciones sin base de datos ni ventana.
# Ejecutar: .venv\Scripts\python tests\test_cotizaciones.py
import os
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
from models import bitacoraModel, cotizacionesModel
from controllers import cotizacionesController as cc
from controllers import ventasController as vc
import utils.generarFactura as gf
import utils.pdfCotizacion as pdf

bitacora = []
bitacoraModel.registrar = lambda *a, **k: bitacora.append((a, k))
admin = {"id_usuario": 1, "rol": "admin"}
cajero = {"id_usuario": 2, "rol": "facturador", "permisos": {}}
linea = {"id_producto": 7, "id": 7, "nombre": "Resma", "cantidad": 2, "factor": 10, "unidad": "Caja x10", "precio": 5000,
         "descuento": 10, "subtotal": 9000, "stock": 0}


class Cursor:
    def __init__(self, sqls):
        self.sqls, self.lastrowid, self.rowcount = sqls, 55, 1

    def execute(self, sql, params=None):
        self.sqls.append(sql)

    def executemany(self, sql, filas):
        self.sqls.append(sql)

    def fetchall(self):
        return []

    def fetchone(self):
        return None


class Conexion:
    def __init__(self):
        self.sqls = []

    def cursor(self, **k):
        return Cursor(self.sqls)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_guardar_no_toca_stock():
    con = Conexion()
    cotizacionesModel.conectar = lambda: con
    assert cc.guardar([linea], None, admin) == 55
    escrituras = [s for s in con.sqls if s.split()[0] in ("INSERT", "UPDATE", "DELETE")]
    assert escrituras and all("pos_cotizacion" in s or "pos_detalle_cotizacion" in s for s in escrituras), escrituras
    assert not any("stock" in s.lower() for s in con.sqls)


def test_vigencia_15_dias():
    guardado = []
    cotizacionesModel.guardar = lambda cab, lineas: guardado.append((cab, lineas)) or 9
    cc.guardar([linea], {"id_cliente": 4}, admin)
    cab, lineas = guardado[0]
    assert cab["vigente_hasta"] == date.today() + timedelta(days=15) and cab["id_cliente"] == 4
    assert lineas[0]["presentacion"] == "Caja x10" and lineas[0]["factor"] == 10 and lineas[0]["descuento"] == 10
    configModel._cache["dias_vigencia_cotizacion"] = "30"
    cc.guardar([linea], None, admin)
    assert guardado[1][0]["vigente_hasta"] == date.today() + timedelta(days=30) and guardado[1][0]["id_cliente"] == 0  # consumidor final
    configModel._cache["dias_vigencia_cotizacion"] = "15"
    # Si la bitácora lanza después del commit, igual devuelve el número (no se guardaría dos veces)
    bitacoraModel.registrar = lambda *a, **k: 1 / 0
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        assert cc.guardar([dict(linea)], None, cajero) == 9
    bitacoraModel.registrar = lambda *a, **k: bitacora.append((a, k))
    # El descuento sobre el tope del cajero queda en la bitácora; el del admin no
    bitacora.clear()
    cc.guardar([dict(linea, id_autoriza_descuento=1)], None, cajero)
    assert bitacora and bitacora[0][0][1] == "descuento" and bitacora[0][1]["id_autoriza"] == 1
    bitacora.clear()
    cc.guardar([linea], None, admin)
    assert not bitacora


def test_vencida_calculada():
    ayer, manana = date.today() - timedelta(days=1), date.today() + timedelta(days=1)
    cotizacionesModel.listar = lambda estado, texto: [
        {"estado": "ABIERTA", "vigente_hasta": ayer}, {"estado": "ABIERTA", "vigente_hasta": manana},
        {"estado": "CONVERTIDA", "vigente_hasta": ayer}, {"estado": "ABIERTA", "vigente_hasta": date.today()}]
    assert [c["vencida"] for c in cc.listar(None, None)] == [True, False, False, False]


def _cotizacion(estado="ABIERTA", vigente=None):
    return {"id_cotizacion": 3, "estado": estado, "vigente_hasta": vigente or date.today() + timedelta(days=5),
            "cliente": {"id_cliente": 4, "nombre": "Ana"}, "fecha": date.today(), "total": 9000,
            "lineas": [{"id_producto": 7, "nombre": "Resma", "codigo": "R1", "cantidad": 2, "factor": 10,
                        "presentacion": "Caja x10", "precio": 5000, "descuento": 10, "subtotal": 9000},
                       {"id_producto": 8, "nombre": "Borrado", "cantidad": 1, "factor": 1, "presentacion": "UND",
                        "precio": 100, "descuento": 0, "subtotal": 100},
                       {"id_producto": 9, "nombre": "Inactivo", "cantidad": 1, "factor": 1, "presentacion": "UND",
                        "precio": 100, "descuento": 0, "subtotal": 100}]}


def test_no_abiertas_avisa_si_otro_equipo_la_cerro():  # M5
    cotizacionesModel.obtener = lambda i: _cotizacion("CONVERTIDA") if i == 3 else _cotizacion()
    assert cc.no_abiertas([{"origen_cotizacion": 3}, {"origen_cotizacion": 4}, {}]) == [(3, "convertida")]
    cotizacionesModel.obtener = lambda i: None
    assert cc.no_abiertas([{"origen_cotizacion": 3}]) == [(3, "borrada")]
    assert cc.no_abiertas([{"id": 1}]) == []


def test_a_carrito_conserva_precios_y_descuento_autorizado():
    cotizacionesModel.obtener = lambda i: _cotizacion()
    filas = {7: {"id_producto": 7, "nombre": "Resma", "codigo": "R1", "precio": 800, "unidad": "UND", "stock": 3,
                 "estado": "activo", "descuento": 0},
             9: {"id_producto": 9, "nombre": "Inactivo", "precio": 1, "stock": 1, "estado": "inactivo"}}
    cotizacionesModel.producto_actual = lambda i: filas.get(i)
    vc.obtener_presentaciones = lambda i: [{"nombre": "Caja x10", "factor": 10}]
    r = cc.a_carrito(3)
    assert r["omitidas"] == ["Borrado"] and [x["id"] for x in r["productos"]] == [7, 9] and not r["vencida"] and r["cliente"]["nombre"] == "Ana"
    assert r["id_cotizacion"] == 3
    cotizacionesModel.obtener = lambda i: dict(_cotizacion(), id_cliente=0, cliente=None)  # consumidor final
    assert cc.a_carrito(3)["cliente"] is None
    cotizacionesModel.obtener = lambda i: _cotizacion()
    p = r["productos"][0]  # el producto inactivo también se carga (M7)
    assert p["precio"] == 5000 and p["factor"] == 10 and p["unidad"] == "Caja x10" and p["precio_unidad"] == 500
    assert p["descuento"] == 10 and p["descuento_autorizado"] == 10 and p["origen_cotizacion"] == 3
    assert p["subtotal"] == 9000 and p["stock"] == 3 and p["id"] == 7 and not p["es_oferta"]
    assert vc.necesita_autorizacion_stock(p, p["cantidad"]) is True  # 20 unidades > stock 3
    # Las mismas claves que produce el carrito normal, y cambiar la presentación funciona
    normal = vc.agregar_producto_a_venta([], dict(filas[7], cantidad=1))
    assert set(normal) <= set(p), set(normal) - set(p)
    vc.cambiar_presentacion(p, 1)
    assert p["precio"] == 500 and p["subtotal"] == 900
    # Vencida, y solo las ABIERTAS se cargan
    cotizacionesModel.obtener = lambda i: _cotizacion(vigente=date.today() - timedelta(days=1))
    assert cc.a_carrito(3)["vencida"] is True
    cotizacionesModel.obtener = lambda i: _cotizacion("CONVERTIDA")
    try:
        cc.a_carrito(3)
        raise AssertionError("debía lanzar")
    except ValueError:
        pass


def test_convertir_y_anular_solo_abiertas():
    estado = {"3": "ABIERTA"}

    def cerrar(nuevo):
        def f(i, *a):
            if estado[str(i)] != "ABIERTA":
                return False
            estado[str(i)] = nuevo
            return True
        return f
    cotizacionesModel.marcar_convertida = cerrar("CONVERTIDA")
    cotizacionesModel.anular = cerrar("ANULADA")
    bitacora.clear()
    cc.marcar_convertida(3, 70, 2)
    cc.marcar_convertida(3, 71, 2)  # ya no está abierta: no hace nada ni anota
    assert estado["3"] == "CONVERTIDA" and [b[0][1] for b in bitacora] == ["cotizacion_convertida"]
    try:
        cc.anular(3, admin, None)
        raise AssertionError("debía lanzar")
    except ValueError:
        pass
    try:
        cc.anular(3, cajero, None)
        raise AssertionError("debía lanzar")
    except PermissionError:
        pass
    estado["4"] = "ABIERTA"
    cc.anular(4, cajero, admin)  # un admin autoriza
    assert estado["4"] == "ANULADA"


def test_confirmar_factura_marca_convertida_y_si_falla_no_rompe():
    marcadas = []
    vc.guardar_factura = lambda datos, productos: 88
    vc.cajaModel.turno_abierto = lambda i: {"id_turno": 1}
    vc.imprimir_o_ofrecer_pdf = lambda *a, **k: (False, None)
    vc.generar_factura_pdf = lambda **k: None
    cc.marcar_convertida = lambda c, v, u=None: marcadas.append((c, v))
    pago = {"metodo_pago": "Efectivo", "dinero_recibido": 9000, "cambio": 0}
    r = vc.confirmar_factura(pago, [dict(linea, origen_cotizacion=3), dict(linea, origen_cotizacion=3)], None, admin)
    assert r["id_factura"] == 88 and marcadas == [(3, 88)]
    cc.marcar_convertida = lambda *a, **k: 1 / 0
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):  # el fallo se imprime a propósito
        assert vc.confirmar_factura(pago, [dict(linea, origen_cotizacion=3)], None, admin)["id_factura"] == 88


def test_pdf_se_genera():
    carpeta = tempfile.mkdtemp()
    pedidas = []
    gf._carpeta_facturas = lambda tipo=None: pedidas.append(tipo) or carpeta
    cotizacionesModel.obtener = lambda i: _cotizacion()
    ruta = pdf.generar(3)
    assert pedidas == ["cotizaciones"] and os.path.isfile(ruta) and os.path.getsize(ruta) > 0
    cotizacionesModel.obtener = lambda i: dict(_cotizacion(), id_cliente=0, cliente=None)
    assert os.path.getsize(pdf.generar(3)) > 0  # sin cliente: "Consumidor final"


def test_carpeta_cotizaciones():
    import importlib
    importlib.reload(gf)
    os.makedirs = lambda *a, **k: None  # sin crear carpetas reales
    assert os.path.basename(gf._carpeta_facturas("cotizaciones")) == "cotizaciones"


# ---------- Vender con una página falsa ----------
def _vender():
    from types import SimpleNamespace
    import flet as ft
    import views.vender as v
    from ui.shell import Contexto
    exigidas, avisos, pagos = [], [], []
    pagina = SimpleNamespace(overlay=[], update=lambda: None, run_task=lambda f, *a: None)
    v.revisar_caja = lambda c: True
    v.aviso = lambda p, texto, tipo="info", **k: avisos.append(texto)
    v.metodo_pago_view = lambda *a, **k: pagos.append(1) or ft.AlertDialog()
    ctx = Contexto(pagina, cajero, lambda *a, **k: None, lambda cb: None,
                   exigir=lambda perm, cb, **k: exigidas.append((perm, cb, k)))
    seccion = v.vender(ctx)

    def f2():
        seccion.al_teclado(SimpleNamespace(key="F2", ctrl=False, alt=False, shift=False, meta=False))

    def interruptor(control):
        if isinstance(control, ft.Switch):
            return control
        for hijo in getattr(control, "controls", None) or [getattr(control, "content", None)]:
            if hijo is not None and (hallado := interruptor(hijo)):
                return hallado

    return seccion, pagina, exigidas, avisos, pagos, f2, interruptor(seccion.contenido)


def _datos(id_cotizacion):
    producto = {"id": 1, "id_producto": 1, "nombre": "X", "cantidad": 5, "factor": 1, "precio": 10, "subtotal": 50,
                "stock": 0, "unidad": "UND", "presentaciones": [], "descuento": 0, "origen_cotizacion": id_cotizacion}
    return {"id_cotizacion": id_cotizacion, "productos": [producto], "cliente": None, "omitidas": []}


def test_vender_carga_cotizacion_y_cobra_pidiendo_stock():
    import flet as ft
    seccion, pagina, exigidas, avisos, pagos, f2, cotizando = _vender()
    seccion.al_recibir(_datos(3))
    assert seccion.puede_salir() == "Tienes una venta sin cobrar."
    # Otra cotización con la venta abierta: la actual pasa a espera
    seccion.al_recibir(_datos(4))
    assert seccion.puede_salir() == "Tienes una venta sin cobrar. Tienes 1 ventas en espera."
    # Cobrar pide vender_sin_stock; un F2 repetido con el diálogo abierto no arranca otra cadena
    f2()
    assert [e[0] for e in exigidas] == ["vender_sin_stock"] and exigidas[0][2]["motivo"] is True and not pagos
    dialogo = ft.AlertDialog()
    dialogo.open = True
    pagina.overlay.append(dialogo)
    f2()
    assert len(exigidas) == 1
    # Cancelar: no se abre el pago; sin diálogo abierto F2 vuelve a empezar
    dialogo.open = False
    f2()
    assert len(exigidas) == 2 and not pagos
    # Autorizar: se abre el pago una sola vez
    exigidas[1][1]({"id_usuario": 1}, "motivo")
    assert pagos == [1]


def test_vender_cotizando_se_apaga_al_cargar_y_no_duplica():
    seccion, pagina, exigidas, avisos, pagos, f2, cotizando = _vender()
    from types import SimpleNamespace
    cotizando.on_change(SimpleNamespace(control=SimpleNamespace(value=True)))
    seccion.al_recibir(_datos(3))
    assert cotizando.value is False
    # La misma cotización en la venta actual: no se vuelve a cargar
    seccion.al_recibir(_datos(3))
    assert avisos == ["La cotización #3 ya está abierta en Vender."]
    assert seccion.puede_salir() == "Tienes una venta sin cobrar."
    # ...ni cuando quedó en espera
    seccion.al_recibir(_datos(4))
    seccion.al_recibir(_datos(3))
    assert len(avisos) == 2 and seccion.puede_salir() == "Tienes una venta sin cobrar. Tienes 1 ventas en espera."


for nombre, f in list(globals().items()):
    if nombre.startswith("test_"):
        f()
print("OK")
