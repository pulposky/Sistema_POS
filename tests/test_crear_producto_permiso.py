# Crear un producto desde F8 pasa por exigir("editar_productos") (I2).
# Ejecutar: .venv\Scripts\python tests\test_crear_producto_permiso.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)
from types import SimpleNamespace
from utils import crearP_C

actualizaciones = []
pag = SimpleNamespace(update=lambda: actualizaciones.append(1), overlay=[], run_task=lambda *a: None)
pedidos = []
crearP_C.existe_codigo_producto = lambda c: (_ for _ in ()).throw(AssertionError("escribió sin permiso"))
d = crearP_C.Crear(pag, lambda _: None, exigir=lambda permiso, al, **k: pedidos.append((permiso, al)))
confirmar = d.actions[1]
confirmar.on_click(None)  # elige "Producto" y muestra el formulario
assert pedidos == []
confirmar.on_click(None)  # guardar: debe pedir el permiso antes de tocar nada
assert [p for p, _ in pedidos] == ["editar_productos"]
antes = len(actualizaciones)
pedidos[0][1](None, None)  # autorizado: ahora sí corre la validación del formulario
assert len(actualizaciones) > antes
print("OK")
