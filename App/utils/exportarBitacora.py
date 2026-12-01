"""Exporta la bitácora a Excel, con el mismo estilo de utils/InformeExcel.py."""

COLUMNAS = ["Fecha", "Usuario", "Acción", "Detalle", "Autorizó", "Motivo"]


def exportar(filas: list[dict], ruta: str) -> str:
    """Escribe las filas de bitacoraModel.listar en 'ruta' (.xlsx) y devuelve la ruta."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("Falta instalar openpyxl para crear el informe.") from exc

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Bitácora"
    hoja.append(COLUMNAS)
    for celda in hoja[1]:
        celda.font = Font(color="FFFFFF")
        celda.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    hoja.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNAS))}1"

    for f in filas:
        fecha = f.get("fecha")
        hoja.append([
            fecha.strftime("%Y-%m-%d %H:%M:%S") if hasattr(fecha, "strftime") else str(fecha or ""),
            f.get("nombre_usuario") or "", f.get("accion") or "", f.get("detalle") or "",
            f.get("nombre_autoriza") or "", f.get("motivo") or "",
        ])

    for columna in hoja.columns:
        largo = max(len("" if c.value is None else str(c.value)) for c in columna)
        hoja.column_dimensions[get_column_letter(columna[0].column)].width = min(max(largo + 2, 12), 60)

    libro.save(ruta)
    return ruta
