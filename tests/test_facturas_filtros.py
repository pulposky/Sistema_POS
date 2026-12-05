"""Los filtros de Facturas se arman en SQL con parámetros (nada de texto del usuario pegado en la consulta)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "App"))

from datetime import datetime
from models.facturasModel import _condiciones, _contiene, _tope

donde, valores = _condiciones("id_venta", "detalle_venta", "", "", "", None, None, "")
assert donde == "" and valores == []

desde, hasta = datetime(2026, 12, 1), datetime(2026, 12, 5, 23, 59, 59)
donde, valores = _condiciones("id_venta", "detalle_venta", "12", "carl'os", "ana", desde, hasta, "bisagra")
assert donde.startswith(" WHERE ") and donde.count(" AND ") == 6, donde
assert "carl'os" not in donde and donde.count("%s") == len(valores) == 6
assert valores == ["%12%", "%carl'os%", "%ana%", desde, hasta, "%bisagra%"]
assert "EXISTS (SELECT 1 FROM detalle_venta" in donde
assert _contiene("a_b%c") == r"%a\_b\%c%"  # el usuario busca el texto tal cual, sin comodines
assert _tope(None) == ("", []) and _tope(1000) == (" LIMIT %s", [1000])
print("OK")
