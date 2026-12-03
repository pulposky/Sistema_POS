"""PDF de una cotización en hoja carta."""

import os
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import utils.generarFactura as generar_factura
from models import cotizacionesModel
from utils.marca import datos_negocio


def _dinero(valor):
    return f"${float(valor or 0):,.2f}"


def _fecha(valor):
    return valor.strftime("%d/%m/%Y") if hasattr(valor, "strftime") else str(valor)


def generar(id_cotizacion) -> str:
    """Genera el PDF en la subcarpeta `cotizaciones` y devuelve su ruta."""
    cotizacion = cotizacionesModel.obtener(id_cotizacion)
    if not cotizacion:
        raise ValueError(f"La cotización {id_cotizacion} no existe")
    negocio = datos_negocio()
    estilos = getSampleStyleSheet()
    normal = ParagraphStyle("cot", parent=estilos["Normal"], fontSize=9, leading=12)
    titulo = ParagraphStyle("cot_titulo", parent=estilos["Title"], fontSize=16, alignment=0)
    cliente = cotizacion.get("cliente") or {}

    cabecera = [Paragraph(f"<b>{escape(str(negocio['nombre']))}</b>", estilos["Heading3"])]
    for texto in (f"NIT: {negocio['nit']}" if negocio["nit"] else "", negocio["direccion"], negocio["telefono"]):
        if texto:
            cabecera.append(Paragraph(escape(str(texto)), normal))
    logo = [Image(negocio["logo"], width=22 * mm, height=22 * mm)] if os.path.exists(negocio["logo"]) else [""]
    bloque_negocio = Table([[logo, cabecera]], colWidths=[26 * mm, 150 * mm])
    bloque_negocio.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))

    filas = [["Producto", "Presentación", "Cantidad", "Precio", "Desc. %", "Subtotal"]]
    for l in cotizacion["lineas"]:
        cantidad = float(l["cantidad"])
        filas.append([Paragraph(escape(str(l.get("nombre") or f"Producto {l['id_producto']}")), normal),
                      l.get("presentacion") or "", f"{cantidad:g}", _dinero(l["precio"]),
                      f"{float(l['descuento']):g}", _dinero(l["subtotal"])])
    tabla = Table(filas, colWidths=[62 * mm, 30 * mm, 20 * mm, 24 * mm, 16 * mm, 24 * mm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    ruta = os.path.join(generar_factura._carpeta_facturas("cotizaciones"), f"cotizacion_{int(id_cotizacion):04d}.pdf")
    SimpleDocTemplate(ruta, pagesize=letter, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm,
                      bottomMargin=15 * mm).build([
        bloque_negocio, Spacer(1, 6 * mm),
        Paragraph(f"COTIZACIÓN N.º {int(id_cotizacion)}", titulo),
        Paragraph(f"Fecha: {_fecha(cotizacion['fecha'])}", normal),
        Paragraph(f"Vigente hasta: {_fecha(cotizacion['vigente_hasta'])}", normal),
        Paragraph(f"Cliente: {escape(str(cliente.get('nombre') or 'Consumidor final'))}", normal),
        Spacer(1, 5 * mm), tabla, Spacer(1, 4 * mm),
        Paragraph(f"<b>TOTAL: {_dinero(cotizacion['total'])}</b>", ParagraphStyle(
            "cot_total", parent=normal, fontSize=12, alignment=2)),
        Spacer(1, 8 * mm), Paragraph("Precios sujetos a disponibilidad", normal),
    ])
    return ruta
