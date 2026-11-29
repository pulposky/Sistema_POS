# Prueba del contador de pedidos web por entregar (base falsa, no toca la real).
# Ejecutar: .venv\Scripts\python tests\test_pedidos_contador.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import ventasModel as vm


def falla():
    raise RuntimeError('sin base')


# Sin base: None y no lanza
vm.conectar = falla
assert vm.contar_pedidos_por_entregar() is None

# Con 3 pedidos devuelve 3
vm.obtener_pedidos_por_entrega = lambda: [{'id_pedido': 1}, {'id_pedido': 2}, {'id_pedido': 3}]
assert vm.contar_pedidos_por_entregar() == 3
print('OK: 2 casos')
