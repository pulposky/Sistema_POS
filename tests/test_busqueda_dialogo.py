# Prueba del diálogo F3 con una página de Flet real sin ventana y base falsa.
# Ejecutar: .venv\Scripts\python tests\test_busqueda_dialogo.py
import asyncio
import dataclasses
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.utils.validation import validate
from ui.tema import AZUL
from utils import buscarProducto as bp

PRODS = [
    {"id_producto": 1, "nombre": "Abono Orgánico", "codigo": "A1", "categoria": "Abonos", "precio": 10, "stock": 0,
     "unidad": "UND", "presentaciones_texto": "Caja x10"},
    {"id_producto": 2, "nombre": "Abono Químico", "codigo": "A2", "categoria": "Abonos", "precio": 5, "stock": 4,
     "unidad": "UND"},
    {"id_producto": 3, "nombre": "Pala", "codigo": "P1", "categoria": "Herramientas", "precio": 2500, "stock": 80,
     "unidad": "UND"},
]
consultas, mensajes, agregados, guardados, bitacora = [], [], [], [], []
bp.buscar_candidatos = lambda t: consultas.append(t) or [dict(p) for p in PRODS]
bp.listar_categorias = lambda: ["Abonos"]
bp.obtener_presentaciones = lambda i: [{"nombre": "Caja x10", "factor": 10}]
bp.actualizar_producto = lambda p: guardados.append(dict(p))
bp.mostrar_notificacion = lambda *a: None
bp.bitacoraModel.registrar = lambda *a, **k: bitacora.append((a, k))
bp.conectar = lambda: SimpleNamespace(close=lambda: None)


class Conexion(Connection):
    pubsubhub = None

    def send_message(self, mensaje):
        mensajes.append(mensaje)


sesion = Session(Conexion())
pagina = sesion.page
pagina.width, pagina.height = 1000, 700
tareas = []
type(pagina).run_task = lambda self, f, *a: tareas.append((f, a)) or SimpleNamespace(
    cancel=lambda: tareas.append("cancelada"))


def recorrer(control, solo_visibles=True):
    """Todos los controles que se dibujan."""
    if isinstance(control, (list, tuple)):
        for c in control:
            yield from recorrer(c, solo_visibles)
    elif isinstance(control, ft.BaseControl) and (not solo_visibles or getattr(control, "visible", True)):
        yield control
        for campo in dataclasses.fields(control):
            if campo.name not in ("parent", "page", "data"):
                yield from recorrer(getattr(control, campo.name, None), solo_visibles)


def abrir(**kw):
    d = bp.buscar_producto_view(pagina, agregados.append, **kw)
    pagina.overlay.append(d)
    d.open = True
    pagina.update()
    return d


def revisar(d):
    """Un control inválido tumba toda la app: se valida cada estado, también lo oculto."""
    todos = list(recorrer(d, solo_visibles=False))
    assert len(todos) > 20
    for c in todos:
        validate(c)


textos = lambda d: [c.value for c in recorrer(d) if isinstance(c, ft.Text)]
campo = lambda d: next(c for c in recorrer(d) if isinstance(c, ft.TextField))  # el único visible en cada fase
filas = lambda d: [c for c in recorrer(d) if isinstance(c, ft.Container) and c.height == bp.ALTO_FILA]
tecla = lambda d, k: d.al_teclado(SimpleNamespace(key=k))
hay = lambda d, parte: any(parte in t for t in textos(d))

# estado inicial: invita a escribir, sin consultar la base
d = abrir()
revisar(d)
assert hay(d, "Escribe para buscar") and not consultas and not filas(d) and not hay(d, "F4")
tecla(d, "Arrow Down")  # sin resultados no hace nada
campo(d).on_submit(None)

# resultados: solo los que tienen todas las palabras; stock agotado o bajo también con texto
d = abrir(texto_inicial="abono organico", exigir=lambda *a: None)
revisar(d)
assert len(filas(d)) == 1 and consultas == ["abono organico"]
assert d.content.width == 800 and d.content.height == 560
assert {"1 resultado", "$10.00", "0", "Agotado", "F4"} <= set(textos(d)) and hay(d, "A1  ·  Abonos  ·  Caja x10")
d = abrir(texto_inicial="abono")
assert {"2 resultados", "Agotado", "Bajo"} <= set(textos(d))

# sin precio: no sale en los resultados ni en la cantidad
sin = abrir(mostrar_precio=False, texto_inicial="abono")
assert len(filas(sin)) == 2 and not hay(sin, "$") and not hay(sin, "Precio")
campo(sin).on_submit(None)
revisar(sin)
assert not hay(sin, "$") and not hay(sin, "Subtotal") and hay(sin, "Abono Orgánico")

# Enter elige -> cantidad -> agrega
campo(sin).value = "2"
campo(sin).on_submit(None)
assert agregados[-1] == dict(PRODS[0], id=1, cantidad=2, subtotal=20) and type(agregados[-1]["cantidad"]) is int
assert sin.open is False

# Enter antes de que corra la búsqueda de 250 ms: busca el texto actual y elige ese producto (I7)
d = abrir(texto_inicial="abono organico")
campo(d).value = "abono quimico"
campo(d).on_change(None)
campo(d).on_submit(None)
assert tareas.count("cancelada") == 1
campo(d).on_submit(None)
assert agregados[-1]["nombre"] == "Abono Químico" and consultas[-1] == "abono quimico"

# la búsqueda de 250 ms: pinta, y no pinta si el usuario siguió escribiendo
d = abrir()
campo(d).value = "pala"
campo(d).on_change(None)
asyncio.run(tareas[-1][0]())
assert len(filas(d)) == 1 and hay(d, "Pala")
campo(d).value = "abono"
campo(d).on_change(None)


async def seguir_escribiendo():
    espera = asyncio.create_task(tareas[-1][0]())
    await asyncio.sleep(0.05)
    campo(d).value = "abono q"
    await espera

asyncio.run(seguir_escribiendo())
assert hay(d, "Pala")

# sin resultados y error de conexión (el modelo devuelve [] sin conexión); Enter reintenta y no elige uno viejo
campo(d).value = "zzz"
campo(d).on_submit(None)
revisar(d)
assert hay(d, "Ningún producto coincide con «zzz»") and not filas(d)
buscar_bien, conectar_bien = bp.buscar_candidatos, bp.conectar
for buscar_mal in (lambda t: [], lambda t: 1 / 0):
    d = abrir(texto_inicial="pala")
    bp.buscar_candidatos, bp.conectar = buscar_mal, lambda: None
    campo(d).value = "abono"
    campo(d).on_submit(None)
    revisar(d)
    assert hay(d, "No se pudieron consultar") and not filas(d)
    bp.buscar_candidatos, bp.conectar = buscar_bien, conectar_bien
    campo(d).on_submit(None)
    assert hay(d, "Abono Orgánico") and hay(d, "Subtotal")

# cantidad: − y +, flechas, presentación, subtotal en vivo, error y volver sin cerrar
d = abrir(texto_inicial="abono")
campo(d).on_submit(None)
revisar(d)
assert {"Cantidad en UND", "$10.00", "Código A1", "0 UND", "Agotado"} <= set(textos(d))
tecla(d, "Arrow Up")
assert campo(d).value == "2" and hay(d, "$20.00")
tecla(d, "Arrow Down"); tecla(d, "Arrow Down")
assert campo(d).value == "1"  # nunca baja a 0
tecla(d, "F2")
revisar(d)
assert {"Cantidad en Caja x10", "= 10 UND", "$100.00"} <= set(textos(d))
for malo in ("0", "-1", "nan", "x"):
    campo(d).value = malo
    campo(d).on_change(None)
    antes = len(agregados)
    campo(d).on_submit(None)
    revisar(d)
    assert len(agregados) == antes and hay(d, "Escribe una cantidad mayor a 0") and hay(d, "—")
tecla(d, "F3")
assert d.open and len(filas(d)) == 2 and not hay(d, "mayor a 0")
campo(d).on_submit(None)
assert campo(d).value == "1" and hay(d, "Cantidad en UND")  # empieza de cero
tecla(d, "F2")
campo(d).value = "1,5"
campo(d).on_submit(None)
assert agregados[-1]["cantidad"] == 15 and agregados[-1]["subtotal"] == 150 and agregados[-1]["unidad"] == "UND"

# F4 pide permiso, guarda, deja bitácora y al volver la fila trae el precio nuevo
permisos = []
d = abrir(texto_inicial="pala", usuario={"id_usuario": 7},
          exigir=lambda permiso, cb: permisos.append(permiso) or cb({"id_usuario": 1}, None))
tecla(d, "F4")
revisar(d)
assert permisos == ["editar_productos"] and hay(d, "Editar producto")
precio = next(c for c in recorrer(d) if isinstance(c, ft.TextField) and c.label == "Precio")
guardar = next(c for c in recorrer(d) if isinstance(c, ft.Button) and any(
    isinstance(t, ft.Text) and "Guardar" in t.value for t in recorrer(c)))
precio.value = "x"
guardar.on_click(None)
assert hay(d, "deben ser números válidos") and not guardados
precio.value = "3.000"
guardar.on_click(None)
assert guardados[0]["precio"] == 3000 and bitacora[0][0][:2] == (7, "cambiar_precio")
assert bitacora[0][1] == {"id_autoriza": 1} and hay(d, "$3,000.00")
tecla(d, "F3")
assert hay(d, "$3,000.00") and filas(d)

# 50 resultados: una flecha cambia y envía solo dos filas
bp.buscar_candidatos = lambda t: [dict(PRODS[2], nombre=f"Pala {i:02}", id_producto=i) for i in range(60)]
d = abrir(texto_inicial="pala")
antes, controles = filas(d), [id(f) for f in filas(d)]
assert len(antes) == 50 and antes[0].bgcolor == AZUL and hay(d, "Primeros 50 resultados")
mensajes.clear()
inicio = time.perf_counter()
for _ in range(49):
    tecla(d, "Arrow Down")
por_flecha = (time.perf_counter() - inicio) / 49 * 1000
assert [id(f) for f in filas(d)] == controles and [f.bgcolor for f in filas(d)] == [None] * 49 + [AZUL]
assert len(mensajes) == 98 and {m.body.id for m in mensajes} == {f._i for f in antes}
tecla(d, "Arrow Down")  # en el tope no envía nada
assert len(mensajes) == 98 and tareas[-1][1] == (49,)  # y la fila marcada se lleva a la vista
tecla(d, "Escape")
assert d.open is False
print(f"OK ({por_flecha:.2f} ms por flecha con 50 resultados)")
