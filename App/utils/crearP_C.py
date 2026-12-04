import flet as ft

from models.comprasModel import crear_proveedor
from models.ventasModel import crear_cliente, crear_producto, existe_codigo_producto
from ui.componentes import atajo, boton_principal, dialogo
from ui.tema import AZUL, AZUL_SUAVE, BORDE, TINTA, TINTA_SUAVE
from utils.listaBusqueda import fila_error
from utils.montos import leer_monto
from utils.notificaciones import mostrar_notificacion

# Crear producto, cliente o proveedor (F8). Primero se elige qué crear con dos tarjetas (←/→ o 1/2, Enter sigue)
# y luego sale el formulario; Enter guarda y Esc cierra. Crear un producto pide el permiso editar_productos.
# La carcasa (ui/shell.py) le pasa el teclado mientras está abierto (dialog.al_teclado).

CATEGORIAS = ["Abonos y Sustratos", "Frutas y Hortalizas", "Cereales, Granos y Forrajes", "Material Vegetal y Flores",
              "Embutidos y Cárnicos", "Bebidas y Refrescos", "Salsas y Conservas", "Lácteos y Derivados",
              "Repostería, Dulces y Licores", "Pecuario y Acuícola"]


def Crear(pagina: ft.Page, callback, tipo_tercero="cliente", exigir=None):
    """Diálogo de creación; callback(dict) recibe el registro creado (producto, cliente o proveedor).
    tipo_tercero ("cliente" o "proveedor") decide la segunda tarjeta; exigir es `contexto.exigir`."""
    proveedor = tipo_tercero == "proveedor"
    nombre_tercero = "Proveedor" if proveedor else "Cliente"
    opcion = "CrearP"
    fase = "elegir"  # elegir, crear_producto o crear_usuario
    cerrado = False

    # -------- tarjetas --------

    def tarjeta(valor, icono, titulo, detalle, tecla):
        return ft.Container(
            ft.Column([ft.Row([ft.Icon(icono, size=32, color=AZUL), ft.Container(expand=True),
                               atajo(tecla, "")], spacing=0),
                       ft.Text(titulo, size=20, weight=ft.FontWeight.BOLD, color=TINTA),
                       ft.Text(detalle, size=13, color=TINTA_SUAVE)], spacing=6),
            data=valor, expand=True, height=140, padding=16, ink=True, border_radius=12,
            on_click=lambda e: (marcar(valor), confirmar()))

    tarjetas = [tarjeta("CrearP", ft.Icons.INVENTORY_2_OUTLINED, "Producto", "Código, precio, stock y categoría.", "1"),
                tarjeta("CrearU", ft.Icons.STOREFRONT if proveedor else ft.Icons.PERSON_ADD_ALT_1_OUTLINED,
                        nombre_tercero, "Solo el nombre." if proveedor else "Nombre, documento y contacto.", "2")]
    vista_elegir = ft.Row(tarjetas, spacing=16)

    def marcar(valor, refrescar=True):
        nonlocal opcion
        opcion = valor
        for t in tarjetas:
            elegida = t.data == opcion
            t.bgcolor = AZUL_SUAVE if elegida else None
            t.border = ft.Border.all(2 if elegida else 1, AZUL if elegida else BORDE)
        if refrescar:
            pagina.update()

    # -------- formularios (dos columnas) --------

    def campo(etiqueta, **o):
        return ft.TextField(label=etiqueta, expand=True, **o)

    c_nombre, c_documento, c_direccion, c_telefono, c_rol = (campo("Nombre"), campo("Documento"), campo("Dirección"),
                                                              campo("Teléfono"), campo("Rol / cargo"))
    form_cliente = ft.Column([ft.Row([c_nombre, c_documento], spacing=12), ft.Row([c_telefono, c_rol], spacing=12),
                              ft.Row([c_direccion])], spacing=16, visible=False)
    c_nombre_prov = campo("Nombre")
    form_proveedor = ft.Column([ft.Row([c_nombre_prov])], spacing=16, visible=False)

    c_codigo, c_nombre_prod = campo("Código"), campo("Nombre")
    c_unidad = ft.Dropdown(label="Unidad", expand=True, value="UND",
                           options=[ft.dropdown.Option(u) for u in ("UND", "Kg", "Gr", "Lt")])
    c_categoria = ft.Dropdown(label="Categoría", expand=True, value=CATEGORIAS[0],
                              options=[ft.dropdown.Option(c) for c in CATEGORIAS])
    c_precio = campo("Precio", prefix=ft.Text("$"), text_align=ft.TextAlign.RIGHT)
    c_stock = campo("Stock", text_align=ft.TextAlign.RIGHT)
    c_descripcion = ft.TextField(label="Descripción", multiline=True, min_lines=2, max_lines=3)
    form_producto = ft.Column([ft.Row([c_codigo, c_nombre_prod], spacing=12), ft.Row([c_unidad, c_categoria], spacing=12),
                               ft.Row([c_precio, c_stock], spacing=12), c_descripcion], spacing=16, visible=False)
    franja_error, mostrar_error = fila_error()
    todos = (c_nombre, c_documento, c_direccion, c_telefono, c_rol, c_nombre_prov, c_codigo, c_nombre_prod, c_precio,
             c_stock)

    def invalido(c, texto):
        """Marca el error junto al campo y devuelve False (para encadenar validaciones)."""
        c.error = texto
        pagina.update()
        return False

    # -------- funciones --------

    def poner_titulo(texto, icono):
        dialog.title = dialogo(texto, ft.Container(), [], icono).title

    def cerrar():
        nonlocal cerrado
        if cerrado:
            return
        cerrado = True
        dialog.open = False
        pagina.update()

    def cancelar(e=None):
        cerrar()

    async def enfocar(c):
        import asyncio
        await asyncio.sleep(0.05)
        await c.focus()

    def ir_a(nueva):
        """Cambia entre la elección y cada formulario, y deja el botón y la ayuda al día."""
        nonlocal fase
        fase = nueva
        vista_elegir.visible = fase == "elegir"
        form_producto.visible = fase == "crear_producto"
        form_cliente.visible = fase == "crear_usuario" and not proveedor
        form_proveedor.visible = fase == "crear_usuario" and proveedor
        mostrar_error()
        for c in todos:
            c.error = None
        atras.visible = fase != "elegir"
        principal.content = "Continuar" if fase == "elegir" else "Guardar"
        principal.icon = ft.Icons.ARROW_FORWARD if fase == "elegir" else ft.Icons.CHECK
        ayuda.controls = [atajo(*p) for p in (
            [("← →", "Elegir"), ("Enter", "Continuar")] if fase == "elegir" else [("Enter", "Guardar")]) + [("Esc", "Cerrar")]]
        poner_titulo(*{"elegir": ("¿Qué deseas crear?", ft.Icons.ADD_CIRCLE_OUTLINE),
                       "crear_producto": ("Crear producto", ft.Icons.INVENTORY_2_OUTLINED),
                       "crear_usuario": (f"Crear {nombre_tercero.lower()}", ft.Icons.PERSON_ADD_ALT_1_OUTLINED)}[fase])
        pagina.update()
        if fase != "elegir":
            pagina.run_task(enfocar, {"crear_producto": c_codigo, "crear_usuario": c_nombre_prov if proveedor else c_nombre}[fase])

    def guardado(datos, llave, id_nuevo, que):
        datos[llave] = id_nuevo
        callback(datos)
        cerrar()
        mostrar_notificacion(pagina, f"{que} '{datos['nombre']}' creado correctamente.")

    def guardar_proveedor():
        nombre = c_nombre_prov.value.strip()
        if not nombre:
            return invalido(c_nombre_prov, "El nombre es obligatorio")
        datos = {"nombre": nombre}
        id_nuevo = crear_proveedor(datos)
        if id_nuevo:
            guardado(datos, "id_proveedor", id_nuevo, "Proveedor")
        else:
            mostrar_error("No se pudo guardar el proveedor.")
            pagina.update()

    def guardar_cliente():
        if not c_nombre.value.strip():
            return invalido(c_nombre, "El nombre es obligatorio")
        datos = {"nombre": c_nombre.value.strip(), "documento": c_documento.value.strip(),
                 "direccion": c_direccion.value.strip(), "telefono": c_telefono.value.strip(),
                 "rol": c_rol.value.strip() or "Cliente"}
        id_nuevo = crear_cliente(datos)
        if id_nuevo:
            guardado(datos, "id_cliente", id_nuevo, "Cliente")
        else:
            mostrar_error("No se pudo guardar el cliente.")
            pagina.update()

    def guardar_producto():
        """Código único, nombre, precio y stock obligatorios; cada error sale junto a su campo."""
        for c in todos:
            c.error = None
        codigo = c_codigo.value.strip()
        if not codigo:
            return invalido(c_codigo, "El código es obligatorio")
        if existe_codigo_producto(codigo):
            return invalido(c_codigo, f"El código '{codigo}' ya existe")
        if not c_nombre_prod.value.strip():
            return invalido(c_nombre_prod, "El nombre es obligatorio")
        if not c_precio.value.strip():
            return invalido(c_precio, "El precio es obligatorio")
        precio = leer_monto(c_precio.value)
        if precio is None or precio < 0:
            return invalido(c_precio, "El precio debe ser un número")
        if not c_stock.value.strip():
            return invalido(c_stock, "El stock es obligatorio")
        try:
            stock = int(c_stock.value)
        except ValueError:
            return invalido(c_stock, "El stock debe ser un número entero")
        datos = {"codigo": codigo, "nombre": c_nombre_prod.value.strip(), "unidad": c_unidad.value or "UND",
                 "precio": precio, "stock": stock, "descripcion": c_descripcion.value.strip(),
                 "categoria": c_categoria.value or CATEGORIAS[0]}
        id_nuevo = crear_producto(datos)
        if id_nuevo:
            guardado(datos, "id_producto", id_nuevo, "Producto")
        else:
            mostrar_error("No se pudo guardar el producto.")
            pagina.update()

    def confirmar(e=None):
        """Enter o el botón: según la fase, sigue al formulario o guarda."""
        if cerrado:
            return
        if fase == "elegir":
            ir_a("crear_producto" if opcion == "CrearP" else "crear_usuario")
        elif fase == "crear_usuario":
            guardar_proveedor() if proveedor else guardar_cliente()
        elif exigir:
            exigir("editar_productos", lambda admin, motivo: guardar_producto())
        else:
            guardar_producto()

    async def teclado(e: ft.KeyboardEvent):
        if e.key == "Escape":
            cancelar()
        elif e.key == "Enter":
            confirmar()
        elif fase == "elegir":  # las letras solo cuentan aquí: en un formulario se escriben
            if e.key in ("1", "2"):
                marcar("CrearP" if e.key == "1" else "CrearU")
            elif e.key in ("Arrow Left", "Arrow Right", "Arrow Up", "Arrow Down"):
                marcar("CrearU" if e.key in ("Arrow Right", "Arrow Down") else "CrearP")

    # -------- diálogo --------

    ayuda = ft.Row(spacing=16)
    atras = ft.TextButton("Atrás", icon=ft.Icons.ARROW_BACK, visible=False, on_click=lambda e: ir_a("elegir"))
    principal = boton_principal("Continuar", ft.Icons.ARROW_FORWARD, confirmar)
    dialog = dialogo("¿Qué deseas crear?", ft.Column([vista_elegir, form_producto, form_cliente, form_proveedor,
                                                      franja_error, ayuda], spacing=16),
                     [atras, principal], ft.Icons.ADD_CIRCLE_OUTLINE, ancho=640)
    dialog.al_teclado = teclado  # la carcasa enruta el teclado (ui/shell.py)
    marcar("CrearP", False)
    ir_a("elegir")
    return dialog
