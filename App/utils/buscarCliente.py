import flet as ft

from models.ventasModel import actualizar_cliente, buscar_cliente
from ui.componentes import barra_atajos, boton_principal
from ui.tema import AZUL, TINTA, TINTA_SUAVE
from utils.listaBusqueda import ListaBusqueda, fila_error, marco_busqueda, poner_atajos
from utils.notificaciones import mostrar_notificacion

# Búsqueda de clientes (F1): busca mientras se escribe, por nombre o documento. ↑/↓ marcan, Enter usa el
# cliente marcado y F4 lo edita antes de usarlo (la edición se guarda en la base). Esc cierra.
# La carcasa (ui/shell.py) le pasa el teclado mientras está abierto (dialog.al_teclado).


def buscar_cliente_view(pagina: ft.Page, mostrar_cliente_seleccionado):
    """Diálogo de búsqueda de clientes; mostrar_cliente_seleccionado(dict) recibe el cliente elegido."""
    fase = "buscar"  # buscar o edicion
    cerrado = confirmado = False
    editable = {}

    def usar(cliente):
        nonlocal confirmado
        if confirmado:
            return
        confirmado = True
        mostrar_cliente_seleccionado(dict(cliente))
        cerrar()

    lista = ListaBusqueda(
        pagina, buscar_cliente, [("Cliente", None), ("Documento", 170), ("Teléfono", 160)],
        lambda c: (c.get("nombre"), c.get("documento") or c.get("id"), c.get("telefono")), usar,
        lambda: cancelar(), "Buscar cliente por nombre o documento",
        ("Escribe para buscar un cliente", "Por nombre o por número de documento."),
        "Prueba con otro nombre o con el documento.", ft.Icons.PERSON_SEARCH)

    # -------- edición --------

    campo_nombre = ft.TextField(label="Nombre", expand=True, on_submit=lambda e: guardar())
    campo_documento = ft.TextField(label="Documento", expand=True, on_submit=lambda e: guardar())
    campo_telefono = ft.TextField(label="Teléfono", expand=True, on_submit=lambda e: guardar())
    campo_rol = ft.TextField(label="Rol / cargo", expand=True, on_submit=lambda e: guardar())
    campo_direccion = ft.TextField(label="Dirección", on_submit=lambda e: guardar())
    vista_edicion = ft.Container(ft.Column([
        ft.Text("Editar cliente", size=22, weight=ft.FontWeight.BOLD, color=TINTA),
        ft.Text("Los cambios se guardan y el cliente se usa en la venta.", size=13, color=TINTA_SUAVE),
        ft.Row([campo_nombre, campo_documento], spacing=12),
        ft.Row([campo_telefono, campo_rol], spacing=12),
        campo_direccion,
        ft.Row([ft.TextButton("Volver a la búsqueda", icon=ft.Icons.ARROW_BACK, on_click=lambda e: volver()),
                boton_principal("Guardar y usar (Enter)", ft.Icons.CHECK, lambda e: guardar())],
               alignment=ft.MainAxisAlignment.END, spacing=12),
    ], spacing=16, scroll=ft.ScrollMode.AUTO, width=640), padding=24, expand=True, alignment=ft.Alignment.TOP_CENTER,
        visible=False)
    franja_error, mostrar_error = fila_error()
    barra = barra_atajos()

    def cambiar_fase(nueva):
        nonlocal fase
        fase = nueva
        lista.contenido.visible = fase == "buscar"
        vista_edicion.visible = fase == "edicion"
        mostrar_error()
        poner_atajos(barra, *([("↑ ↓", "Moverse"), ("Enter", "Usar"), ("F4", "Editar")] if fase == "buscar"
                              else [("Enter", "Guardar y usar")]))

    async def enfocar(campo):
        await campo.focus()

    def editar():
        """F4: abre el formulario con el cliente marcado."""
        nonlocal editable
        cliente = lista.elegido()
        if fase != "buscar" or cliente is None:
            return
        editable = dict(cliente)
        campo_nombre.value = editable.get("nombre") or ""
        campo_documento.value = str(editable.get("documento") or "")
        campo_telefono.value = editable.get("telefono") or ""
        campo_rol.value = editable.get("rol") or ""
        campo_direccion.value = editable.get("direccion") or ""
        for c in (campo_nombre, campo_documento, campo_telefono, campo_rol, campo_direccion):
            c.error = None
        cambiar_fase("edicion")
        pagina.update()
        pagina.run_task(enfocar, campo_nombre)

    def volver():
        cambiar_fase("buscar")
        pagina.update()
        lista.volver()

    def guardar():
        """Valida, guarda los cambios en la base y usa el cliente."""
        if confirmado:
            return
        campo_nombre.error = None if campo_nombre.value.strip() else "El nombre es obligatorio"
        if campo_nombre.error:
            pagina.update()
            return
        editable.update(nombre=campo_nombre.value.strip(), documento=campo_documento.value.strip(),
                        telefono=campo_telefono.value.strip(), rol=campo_rol.value.strip(),
                        direccion=campo_direccion.value.strip())
        try:
            actualizar_cliente(editable)
        except Exception as err:
            print(f"Error al guardar el cliente: {err}")
            mostrar_error("No se pudo guardar el cliente (¿base de datos sin conexión?).")
            pagina.update()
            return
        usar(editable)
        mostrar_notificacion(pagina, "Cliente actualizado correctamente.")

    def cerrar():
        nonlocal cerrado
        if cerrado:
            return
        cerrado = True
        dialog.open = False
        pagina.update()

    def cancelar(e=None):
        cerrar()

    # Síncrono a propósito: si fuera async, Flet refrescaría la página entera en cada flecha
    def teclado(e: ft.KeyboardEvent):
        paso = {"Arrow Down": 1, "Arrow Up": -1}.get(e.key)
        if e.key == "Escape":
            cancelar()
        elif fase == "buscar":
            if paso:
                lista.mover(paso)
            elif e.key == "F4":
                editar()

    dialog = marco_busqueda(pagina, "Buscar cliente", [lista.contenido, vista_edicion, franja_error], barra)
    dialog.on_dismiss = cancelar
    dialog.al_teclado = teclado  # la carcasa enruta el teclado (ui/shell.py)
    cambiar_fase("buscar")
    return dialog
