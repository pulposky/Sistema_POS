# Opciones nuevas del ticket, colores de marca y datos del negocio. Ejecutar: .venv\Scripts\python tests\test_ticket_personalizado.py
import itertools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = {**configModel.DEFECTOS, "nombre_negocio": "Ferretería El Tornillo Feliz de la Quinta", "nit": "900.123.456-7",
                      "eslogan": "Todo para su obra", "ciudad": "Bogotá", "whatsapp": "3001234567", "correo": "a@b.co",
                      "red_social": "@tornillofeliz", "direccion": "Calle 1 # 2-3", "telefono": "6011234"}
from ui import tema
from utils import generarFactura as gf, impresora, marca
from views.adminImpresion import _MUESTRA


def test_colores_de_marca():
    def contraste(h):
        c = [v / 255 for v in tema._rgb(h)]
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return 1.05 / (.2126 * c[0] + .7152 * c[1] + .0722 * c[2] + .05)
    assert len(tema.PALETA_MARCA) == 8
    for nombre, color in tema.PALETA_MARCA:
        azul, oscuro, suave = tema.derivados(color)
        assert contraste(azul) >= 4.5 and contraste(oscuro) >= 4.5, (nombre, contraste(azul))
        assert contraste(suave) < 1.5  # el fondo suave es casi blanco
    assert tema.derivados("basura") == tema.derivados("#1E5AA8") == ("#1E5AA8", "#123B70", "#E8F0FB")


def test_combinaciones_alineadas():
    base = impresora.diseno()
    abc = [{"alinear": a, "separador": s, "letra": l, "compacto": c, "nombre_grande": g}
           for a, s, l, c, g in itertools.product(("centro", "izquierda", "derecha"), ("guion", "igual", "punto", "espacio"),
                                                  ("normal", "pequena"), (False, True), (False, True))]
    for papel, extra in itertools.product(("58", "80", "hoja"), abc):
        d = {**base, **extra, "papel": papel, "pie": "Cambios en 5 días", "encabezado": "Sede norte\nAbierto 24 h",
             "titulo": "COMPROBANTE", "articulos": True, "orden": "totales,notas,productos,venta"}
        ancho = impresora.columnas(papel, d["letra"])
        for marcas in (False, True):
            t = gf._crear_texto_ticket(**_MUESTRA, diseno=d, envio=1500, marcas=marcas)
            lineas = [l for _, l in impresora.separar(t)] if marcas else t.split("\r\n")
            grandes = [l for m, l in impresora.separar(t) if m == "G"]
            assert all(len(l) <= (ancho // 2 if l in grandes else ancho) for l in lineas), (papel, extra, lineas)
            total = [l for l in lineas if l.startswith("TOTAL:")][0]
            assert len(total) == ancho and total.endswith("$47,000"), (papel, extra, total)
            for etiqueta in ("Subtotal:", "Recibido:", "Cambio:"):
                fila = [l for l in lineas if l.startswith(etiqueta)][0]
                assert len(fila) == ancho, (papel, extra, fila)
            assert lineas.index("NOTAS") < lineas.index("PRODUCTOS") < lineas.index([l for l in lineas if l.startswith("Factura")][0])
            assert "COMPROBANTE" in t and "FACTURA DE VENTA" not in t and "Sede norte" in t
        if d["compacto"]:
            fila = [l for l in lineas if "$28,500" in l][0]
            assert len(fila) == ancho and fila.endswith("$28,500") and "x $9,500" not in t
        datos = impresora.datos_termica(t, d, True, abrir_cajon=True)  # nunca lanza, aun con todo activo


def test_datos_y_opciones():
    t = gf._crear_texto_ticket(**_MUESTRA, diseno={**impresora.diseno(), "articulos": True})
    for esperado in ("Todo para su obra", "Bogotá", "WhatsApp 3001234567", "a@b.co", "@tornillofeliz", "NIT 900.123.456-7", "Artículos: 4"):
        assert esperado in t, esperado
    t = gf._crear_texto_ticket(**_MUESTRA, diseno={**impresora.diseno(), "eslogan": False, "ciudad": False, "whatsapp": False,
                                                    "correo": False, "red": False, "numero": False, "fecha": False,
                                                    "doc_cliente": False, "metodo": False, "subtotal": False, "descuento": False,
                                                    "recibido": False, "cambio": False})
    for sobra in ("obra", "Bogotá", "WhatsApp", "a@b.co", "Factura:", "Fecha", "Documento", "Pago:", "Subtotal", "Descuento", "Recibido", "Cambio"):
        assert sobra not in t, sobra
    assert "TOTAL:" in t
    # valores raros o a medias nunca impiden imprimir
    for raro in (None, {}, {"orden": "basura,,venta", "alinear": "x", "copias": "nueve", "lineas_fin": -5, "espacio_prod": 99, "papel": "?"}):
        d = impresora.normalizar(raro)
        assert d["papel"] == "58" and d["orden"].split(",")[0] in impresora.BLOQUES and 1 <= d["copias"] <= 3
        assert gf._crear_texto_ticket(**_MUESTRA, diseno=raro) and impresora.datos_termica("hola", raro, True)
    assert impresora.normalizar({"orden": "totales,venta"})["orden"] == "totales,venta,productos,notas"
    # el diseño original es el que salía antes: guardar y leer da lo mismo
    guardado = {}
    configModel.guardar = guardado.update
    impresora.guardar("X", "80", impresora.normalizar({}))
    assert all(len(k) <= 40 for k in guardado) and guardado["ticket_copias"] == "1" and guardado["ticket_orden"] == "venta,productos,notas,totales"
    configModel._cache.update(guardado)
    assert impresora.diseno() == impresora.normalizar({"papel": "80"})


def test_bytes_nuevos():
    d = {**impresora.diseno(), "qr": True, "qr_texto": "https://wa.me/573001234567", "letra": "pequena", "nombre_grande": True,
         "lineas_fin": 4, "logo": True, "logo_tam": "pequeno"}
    t = gf._crear_texto_ticket(**_MUESTRA, diseno=d, marcas=True)
    datos = impresora.datos_termica(t, d, True, abrir_cajon=True)
    assert b"\x1bM\x01" in datos and b"\x1bp\x00\x19\xfa" in datos and b"\x1b!\x39" in datos and b"\x1b!\x19TOTAL:" in datos
    assert datos.count(b"\x1dv0") == 2 and datos.endswith(b"\r\n" * 4)  # logo y QR; las líneas en blanco van después del QR
    assert b"\x1bp" not in impresora.datos_termica(t, d, True) and b"\x1dv0" not in impresora.datos_termica(t, d, False)
    qr = impresora.imagen_qr("hola", 240)
    assert qr is not None and qr.width == qr.height <= 240
    assert impresora.imagen_qr("x" * 5000) is None  # no cabe: se omite, no se cae
    assert b"\x1dv0" not in impresora.datos_termica(t, {**d, "qr_texto": ""}, True).split(b"TOTAL")[1]


def test_datos_en_pdf():
    assert marca.lineas_contacto()[0] == "NIT 900.123.456-7" and "WhatsApp 3001234567" in marca.lineas_contacto()[-1]
    assert marca.bienvenida() == "Punto de venta"
    import tempfile
    gf._carpeta_facturas = lambda tipo=None: tempfile.mkdtemp()
    ruta = gf.generar_factura_pdf(1, {"nombre": "Ana"}, {"nombre": "Caja"}, _MUESTRA["productos"], 47000, "Efectivo", 50000, 3000, abrir=False)
    assert ruta and os.path.getsize(ruta) > 0


def test_reimpresion_una_copia():
    vistos = []
    real_imprimir, real_diseno = impresora.imprimir, impresora.diseno
    impresora.imprimir = lambda texto, nombre, estilo, con_logo, abrir_cajon=False: vistos.append(estilo["copias"]) or True
    impresora.diseno = lambda: {**real_diseno(), "copias": 3}
    try:
        gf.imprimir_ticket_termico("x", "XP-58")
        gf.imprimir_ticket_termico("x", "XP-58", una_copia=True)
    finally:
        impresora.imprimir, impresora.diseno = real_imprimir, real_diseno
    assert vistos == [3, 1], vistos


for prueba in (test_colores_de_marca, test_combinaciones_alineadas, test_datos_y_opciones, test_bytes_nuevos, test_datos_en_pdf, test_reimpresion_una_copia):
    prueba()
print("OK")
