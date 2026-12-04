"""Impresora de este computador y diseño del ticket (pos_config).
La impresora y el papel son de cada equipo; el diseño es común a todas las cajas."""

import os

import win32con
import win32print

from models import configModel
from utils.marca import datos_negocio

EQUIPO = os.environ.get("COMPUTERNAME", "equipo")[:20]
PAPELES = {"58": "Rollo de 58 mm", "80": "Rollo de 80 mm", "hoja": "Hoja normal (impresora de oficina)"}
_COLUMNAS = {"58": 32, "80": 48, "hoja": 48}
_COLUMNAS_PEQUENA = {"58": 42, "80": 64, "hoja": 64}  # la letra pequeña (fuente B) deja más columnas
_PUNTOS = {"58": 384, "80": 576}  # ancho imprimible del cabezal a 203 ppp
MARCA_GRANDE = ""  # prefijo de una línea que sale en letra grande (nombre del negocio); lo quitan los renderizadores

# Cada opción del ticket con su valor de siempre: lo que no esté guardado (o venga raro) usa este.
_SI = {  # casillas
    "logo": False, "nit": True, "direccion": True, "telefono": True, "cliente": True, "cajero": True, "codigo": True,
    "total_grande": True, "cortar": False, "eslogan": True, "ciudad": True, "whatsapp": True, "correo": True,
    "red": True, "numero": True, "fecha": True, "doc_cliente": True, "metodo": True, "subtotal": True,
    "descuento": True, "recibido": True, "cambio": True, "notas": True, "articulos": False, "cajon": False,
    "compacto": False, "nombre_grande": False, "qr": False}
OPCIONES = tuple(_SI)
ELEGIBLES = {  # opción -> {valor guardado: nombre}; el primero es el de siempre
    "alinear": {"centro": "Centrado", "izquierda": "A la izquierda", "derecha": "A la derecha"},
    "separador": {"guion": "Guiones", "igual": "Iguales", "punto": "Puntos", "espacio": "Espacio"},
    "letra": {"normal": "Normal", "pequena": "Pequeña"},
    "logo_tam": {"mediano": "Mediano", "pequeno": "Pequeño", "grande": "Grande"},
}
SEPARADORES = {"guion": "-", "igual": "=", "punto": ".", "espacio": " "}
NUMEROS = {"espacio_prod": (0, 2, 1), "lineas_fin": (0, 10, 3), "copias": (1, 3, 1)}  # mínimo, máximo, de siempre
BLOQUES = {"venta": "Datos de la venta", "productos": "Productos", "notas": "Notas", "totales": "Totales"}
_TEXTOS = {"mensaje": "Gracias por su compra", "pie": "", "titulo": "", "encabezado": "", "qr_texto": ""}
_ORDEN = tuple(BLOQUES)


def normalizar(d: dict | None = None) -> dict:
    """Diseño completo y válido a partir de uno a medias o con valores raros (nunca lanza)."""
    d = d if isinstance(d, dict) else {}
    r = {}
    for k, v in _SI.items():
        x = d.get(k)
        r[k] = v if x is None else (str(x).strip() == "1" if isinstance(x, str) else bool(x))
    for k, opciones in ELEGIBLES.items():
        r[k] = d.get(k) if d.get(k) in opciones else next(iter(opciones))
    for k, (minimo, maximo, defecto) in NUMEROS.items():
        try:
            r[k] = max(minimo, min(maximo, int(float(d.get(k)))))
        except (TypeError, ValueError):
            r[k] = defecto
    for k, defecto in _TEXTOS.items():
        x = d.get(k)
        r[k] = defecto if x is None else str(x)
    r["qr_texto"] = r["qr_texto"].strip()[:200]
    pedido = [b for b in str(d.get("orden") or "").split(",") if b in _ORDEN]
    pedido = list(dict.fromkeys(pedido))
    r["orden"] = ",".join(pedido + [b for b in _ORDEN if b not in pedido])
    r["papel"] = d.get("papel") if d.get("papel") in PAPELES else "58"
    return r


def _es_virtual(p: dict) -> bool:
    """True si no imprime en papel (PDF, OneNote...): suelen abrir una ventana para guardar."""
    return any(v in f"{p['pPortName']} {p['pDriverName']}".lower()
               for v in ("nul:", "portprompt", "onenote", "print to pdf", "xps document"))


def instaladas() -> list[dict]:
    """Todas las impresoras de Windows: nombre, predeterminada, virtual (guarda un archivo) y desconectada."""
    try:
        predeterminada = win32print.GetDefaultPrinter()
    except Exception:
        predeterminada = ""
    tipo = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return [{
        "nombre": p["pPrinterName"],
        "predeterminada": p["pPrinterName"] == predeterminada,
        "virtual": _es_virtual(p),
        "desconectada": bool(p["Attributes"] & win32print.PRINTER_ATTRIBUTE_WORK_OFFLINE),
    } for p in win32print.EnumPrinters(tipo, None, 2)]


def de_este_equipo() -> tuple[str, str]:
    """(nombre, papel) guardados para este computador; nombre vacío = buscar una XPrinter."""
    guardado = configModel.todas()
    papel = guardado.get(f"papel_{EQUIPO}")
    return guardado.get(f"impresora_{EQUIPO}") or "", papel if papel in PAPELES else "58"


def diseno() -> dict:
    """Diseño guardado del ticket, con el papel de este equipo."""
    guardado = configModel.todas()
    return normalizar({**{k: guardado.get(f"ticket_{k}") for k in (*OPCIONES, *ELEGIBLES, *NUMEROS, *_TEXTOS, "orden")},
                       "papel": de_este_equipo()[1]})


def guardar(nombre: str, papel: str, nuevo: dict) -> None:
    nuevo = normalizar({**nuevo, "papel": papel})
    texto = {k: ("1" if v else "0") if isinstance(v, bool) else str(v) for k, v in nuevo.items() if k != "papel"}
    configModel.guardar({f"impresora_{EQUIPO}": nombre, f"papel_{EQUIPO}": nuevo["papel"],
                         **{f"ticket_{k}": v for k, v in texto.items()}})


def columnas(papel: str, letra: str = "normal") -> int:
    return (_COLUMNAS_PEQUENA if letra == "pequena" else _COLUMNAS)[papel]


def separar(texto: str) -> list[tuple[str, str]]:
    """Líneas del ticket como (marca, texto): marca "G" si es de letra grande."""
    return [("G", l[1:]) if l.startswith(MARCA_GRANDE) else ("", l) for l in texto.split("\r\n")]


def sin_final(filas: list) -> tuple[list, int]:
    """Quita las líneas en blanco del final y dice cuántas eran (el QR va antes de ellas)."""
    filas = list(filas)
    n = 0
    while filas and not filas[-1][1].strip():
        filas.pop()
        n += 1
    return filas, n


def imagen_qr(texto: str, maximo: int = 240):
    """QR de reportlab como imagen blanco y negro de a lo más `maximo` puntos de lado; None si no se pudo."""
    try:
        from PIL import Image, ImageDraw
        from reportlab.graphics.barcode import qrencoder
        qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
        qr.addData(texto)
        qr.make()
        n = qr.getModuleCount()
        m = max(1, maximo // (n + 4))
        imagen = Image.new("1", ((n + 4) * m,) * 2, 1)
        pincel = ImageDraw.Draw(imagen)
        for f in range(n):
            for c in range(n):
                if qr.isDark(f, c):
                    pincel.rectangle(((c + 2) * m, (f + 2) * m, (c + 3) * m - 1, (f + 3) * m - 1), fill=0)
        return imagen
    except Exception as err:
        print(f"No se pudo hacer el QR: {err}")
        return None


def _logo(ancho: int):
    """Logo del negocio en blanco y negro, centrado en el ancho pedido y de máximo 240 puntos de alto
    (las térmicas económicas fallan con bloques de más de 255)."""
    from PIL import Image, ImageOps
    with Image.open(datos_negocio()["logo"]) as original:
        imagen = original.convert("RGBA")
    fondo = Image.new("RGBA", imagen.size, "white")
    imagen = Image.alpha_composite(fondo, imagen).convert("L")
    imagen = ImageOps.contain(imagen, (ancho, 240))
    lienzo = Image.new("L", (ancho, imagen.height), "white")
    lienzo.paste(imagen, ((ancho - imagen.width) // 2, 0))
    return lienzo.convert("1")


def _raster(imagen, ancho: int) -> bytes:
    """Imagen en blanco y negro centrada en `ancho` puntos, como bloque de bits ESC/POS (GS v 0)."""
    from PIL import Image
    lienzo = Image.new("1", (ancho, imagen.height), 1)
    lienzo.paste(imagen, ((ancho - imagen.width) // 2, 0))
    puntos = bytes(b ^ 0xFF for b in lienzo.tobytes())  # en la térmica 1 es negro
    return (b"\x1ba\x01\x1dv0\x00" + (ancho // 8).to_bytes(2, "little") + lienzo.height.to_bytes(2, "little")
            + puntos + b"\n\x1ba\x00")


_FRACCION_LOGO = {"pequeno": 3, "mediano": 2}  # el grande usa 3/4 del ancho


def _ancho_logo(estilo: dict) -> int:
    total = _PUNTOS[estilo["papel"]]
    return (total * 3 // 4 if estilo["logo_tam"] == "grande" else total // _FRACCION_LOGO[estilo["logo_tam"]]) // 8 * 8


def datos_termica(texto: str, estilo: dict, con_logo: bool, abrir_cajon: bool = False) -> bytes:
    """Bytes ESC/POS del ticket. `con_logo` es "documento de venta": con logo, QR y letra pequeña."""
    estilo = normalizar(estilo)
    pequena = con_logo and estilo["letra"] == "pequena"
    fuente = 1 if pequena else 0  # el bit 0 de ESC ! elige la fuente B
    salida = b"\x1b@\x1bt\x02"  # iniciar y página de códigos 850
    if pequena:
        salida += b"\x1bM\x01"
    if abrir_cajon and estilo["papel"] != "hoja":
        salida += b"\x1bp\x00\x19\xfa"  # pulso al cajón de dinero
    if con_logo and estilo["logo"]:
        try:
            salida += _raster(_logo(_ancho_logo(estilo)), _ancho_logo(estilo))
        except Exception as err:
            print(f"No se pudo preparar el logo del ticket: {err}")  # el ticket sale igual, sin logo
    filas, blancas = sin_final(separar(texto))
    for marca, linea in filas:
        datos = linea.encode("cp850", errors="replace")
        if marca == "G":
            datos = bytes([0x1b, 0x21, 0x38 | fuente]) + datos + bytes([0x1b, 0x21, fuente])  # doble ancho y alto
        elif estilo["total_grande"] and linea.startswith("TOTAL:"):
            datos = bytes([0x1b, 0x21, 0x18 | fuente]) + datos + bytes([0x1b, 0x21, fuente])  # negrita y doble alto: no cambia las columnas
        salida += datos + b"\r\n"
    if con_logo and estilo["qr"] and estilo["qr_texto"]:
        qr = imagen_qr(estilo["qr_texto"])
        if qr is not None:
            salida += _raster(qr, _PUNTOS[estilo["papel"]] // 8 * 8)
    return salida + b"\r\n" * blancas + (b"\x1dV\x42\x00" if estilo["cortar"] else b"")


def _imprimir_termica(nombre: str, datos: bytes) -> None:
    impresora = win32print.OpenPrinter(nombre)
    try:
        win32print.StartDocPrinter(impresora, 1, ("Ticket POS", None, "RAW"))
        win32print.StartPagePrinter(impresora)
        win32print.WritePrinter(impresora, datos)
        win32print.EndPagePrinter(impresora)
        win32print.EndDocPrinter(impresora)
    finally:
        win32print.ClosePrinter(impresora)


def _imprimir_hoja(nombre: str, texto: str, estilo: dict, con_logo: bool, archivo: str | None = None) -> None:
    """Impresora de oficina: se dibuja el ticket con el controlador de Windows (no entiende ESC/POS)."""
    import win32ui
    estilo = normalizar(estilo)
    pequena = con_logo and estilo["letra"] == "pequena"
    ancho_texto = columnas("hoja", "pequena" if pequena else "normal")
    lienzo = win32ui.CreateDC()
    lienzo.CreatePrinterDC(nombre)
    try:
        ppp = lienzo.GetDeviceCaps(win32con.LOGPIXELSY)
        fin = lienzo.GetDeviceCaps(win32con.VERTRES) - ppp // 2
        margen = ppp // 2

        def fuente(puntos, peso):
            return win32ui.CreateFont({"name": "Consolas", "height": -round(puntos * ppp / 72), "weight": peso})

        base = 7.5 if pequena else 10
        normal, grande, nombre_grande = fuente(base, 400), fuente(base * 1.3, 700), fuente(base * 2, 700)
        lienzo.StartDoc("Ticket POS", archivo)
        lienzo.StartPage()
        y = margen

        def imagen(dib, ancho_in):
            """Dibuja una imagen de ancho `ancho_in` pulgadas con el mismo ancho de margen; pasa de hoja si no cabe."""
            nonlocal y
            from PIL import ImageWin
            alto = round(ppp * ancho_in * dib.height / dib.width)
            if y + alto > fin:
                lienzo.EndPage()
                lienzo.StartPage()
                y = margen
            ImageWin.Dib(dib.convert("RGB")).draw(lienzo.GetHandleOutput(), (margen, y, margen + round(ppp * ancho_in), y + alto))
            y += alto + ppp // 8

        if con_logo and estilo["logo"]:
            try:
                imagen(_logo(240), {"pequeno": 0.7, "mediano": 1, "grande": 1.5}[estilo["logo_tam"]])
            except Exception as err:
                print(f"No se pudo preparar el logo del ticket: {err}")  # el ticket sale igual, sin logo
        filas, _ = sin_final(separar(texto))
        for marca, linea in filas:
            es_total = marca == "" and estilo["total_grande"] and linea.startswith("TOTAL:")
            paso = round(ppp * base / 72 * (1.6 if marca == "G" else 1.8 if es_total else 1.2))
            if y + paso > fin:
                lienzo.EndPage()
                lienzo.StartPage()
                y = margen
            lienzo.SelectObject(normal)
            if es_total:  # la letra grande ocupa más: el valor se alinea midiendo, no con espacios
                derecha = margen + lienzo.GetTextExtent("-" * ancho_texto)[0]
                lienzo.SelectObject(grande)
                valor = linea.split()[-1]
                lienzo.TextOut(margen, y, "TOTAL:")
                lienzo.TextOut(derecha - lienzo.GetTextExtent(valor)[0], y, valor)
            elif marca == "G":
                lienzo.SelectObject(nombre_grande)
                lienzo.TextOut(margen, y, linea)
            else:
                lienzo.TextOut(margen, y, linea)
            y += paso
        if con_logo and estilo["qr"] and estilo["qr_texto"]:
            qr = imagen_qr(estilo["qr_texto"])
            if qr is not None:
                imagen(qr, 1.3)
        lienzo.EndPage()
        lienzo.EndDoc()
    except Exception:
        try:
            lienzo.AbortDoc()  # que no quede media hoja en la cola
        except Exception:
            pass
        raise
    finally:
        lienzo.DeleteDC()


def imprimir(texto: str, nombre: str, estilo: dict, con_logo: bool = True, virtual: bool = False,
             abrir_cajon: bool = False) -> bool:
    """Imprime el ticket; False si no se pudo (nunca lanza). Las impresoras virtuales se saltan salvo que se
    pidan: su ventana de guardar congelaría el cobro, y sin impresora el POS ya ofrece el PDF.
    `con_logo` es "documento de venta" (logo, QR, copias); `abrir_cajon` solo lo piden las ventas en efectivo."""
    try:
        estilo = normalizar(estilo)
        if not virtual:
            abierta = win32print.OpenPrinter(nombre)
            try:
                if _es_virtual(win32print.GetPrinter(abierta, 2)):
                    return False
            finally:
                win32print.ClosePrinter(abierta)
        copias = estilo["copias"] if con_logo else 1
        if estilo["papel"] == "hoja":
            for _ in range(copias):
                _imprimir_hoja(nombre, texto, estilo, con_logo)
        else:
            primera = datos_termica(texto, estilo, con_logo, abrir_cajon and estilo["cajon"])  # el cajón se abre una vez
            _imprimir_termica(nombre, primera + datos_termica(texto, estilo, con_logo) * (copias - 1))
        return True
    except Exception as err:
        print(f"No se pudo imprimir en {nombre}: {err}")
        return False
