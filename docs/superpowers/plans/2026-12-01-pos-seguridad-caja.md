# POS: seguridad, caja por turno y cotizaciones — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el POS sea del dueño (sin SENA). Que cada acción delicada pida permiso y quede anotada, que la caja se cierre por turno y cuadre por método de pago, y que tenga búsqueda F3 nueva y cotizaciones.

**Architecture:** Python + Flet 1.1.4 por capas (views → controllers → models → MySQL `tienda_db`). Todos los permisos pasan por un solo camino, `ctx.exigir(...)`, que ofrece la carcasa (`ui/shell.py`), y la bitácora se escribe ahí. Las tablas nuevas llevan el prefijo `pos_` y se crean con un runner de migraciones al arrancar.

**Tech Stack:** Python 3.14, Flet 1.1.4, mysql-connector-python 9.7, reportlab 4.5, openpyxl 3.1, bcrypt, Pillow.

**Spec:** `docs/superpowers/specs/2026-12-01-pos-seguridad-caja-design.md` (léelo entero antes de tu tarea; la sección "Aclaraciones tras la revisión del builder" manda sobre las anteriores).

## Global Constraints

- No tocar las tablas de la tienda web (`apartados`, `pedidos`, `carrito_items`, `cupones`…). Las columnas nuevas en tablas existentes van como `ADD COLUMN ... NULL`, protegidas con `information_schema` como en `App/database/migrations/001_apartado_venta.sql`.
- Las tablas nuevas llevan el prefijo `pos_` y no tienen FK hacia `usuarios`.
- **Nada después de un commit puede lanzar.** La bitácora, la impresión y el PDF van en `try/except` después del commit.
- Las capas no cambian: la vista llama al controller y este al model. El teclado lo enruta `ui/shell.py` (`dialogo.al_teclado`).
- Métodos de pago guardados tal cual: `Efectivo`, `Transferencia`, `Nequi`, `Mixto`, `Credito` (sin tilde) y el nuevo `Tarjeta`.
- Administrador = todo. Facturador sin filas en `pos_permisos` = solo `vender`.
- No hay cierre por inactividad: el dueño lo descartó.
- Tests: scripts con `assert` en `tests/`, con conexión o página falsa (ver `tests/test_guardar_factura.py` y `tests/test_shell.py`). Se corren desde la raíz del worktree con `.\.venv\Scripts\python.exe tests\<archivo>.py` y deben imprimir `OK`.
- Ubicar el código con Graphify (`repository_id` `pulposky/Sistema_POS`, indexado en master). Después, leer solo las líneas necesarias. Ningún subagente abre la app, ventanas ni consolas.
- Al terminar cada tarea, correr **todos** los tests: `Get-ChildItem tests\test_*.py | % { .\.venv\Scripts\python.exe $_.FullName }`.

## Review Focus

1. **Stock negativo en una venta con varias líneas:** una línea autorizada sin stock y otra normal que no alcanza → no se guarda nada (rollback). Lo cubre Task 7 (`test_mezcla_autorizada_y_sin_stock_revierte`).
2. **Mixto con cambio:** si el total es 50.000 y se recibe 40.000 en efectivo + 20.000 por transferencia (cambio 10.000), `pago_efectivo` es 30.000. Lo cubre Task 8 (`test_mixto_con_cambio`).
3. **Anular una venta de un turno cerrado** sin tener un turno abierto → no deja anular, con un mensaje claro. Lo cubre Task 8 (`test_anular_tarde_sin_turno_falla`).
4. **Un cajero intenta cambiar sus propios permisos** o quitarle permisos a un admin → se rechaza. Lo cubre Task 5 (`test_no_editar_permisos_de_admin`).
5. **La búsqueda con tildes o mayúsculas mezcladas** ("ABONO organico" encuentra "Abono Orgánico") y con el código exacto primero. Lo cubre Task 10 (`test_orden_y_tildes`).

---

### Task 1: Bugs de la prueba en vivo del 2026-11-30

**Files:**
- Modify: `App/ui/shell.py` (`montar`, l. ~191-230: badge de Pedidos web)
- Modify: `App/views/remision.py` (después de abrir el PDF)
- Modify: `App/views/adminPanel.py` (pestaña Usuarios; encabezado viejo con "Cerrar panel")
- Modify: `App/views/entradas.py` (tabla vacía centrada)
- Test: `tests/test_shell.py`, `tests/test_ui_componentes.py`

**Interfaces:**
- Produces: `Shell.reenfocar()`. Vuelve a poner `pagina.on_keyboard_event = self._teclado` y le devuelve el foco a la sección activa. Lo usan las vistas que abren un PDF.

- [ ] **Step 1:** Badge. Hoy va en `NavigationRailDestination.badge` y Flet 1.1.4 no lo dibuja. Hay que ponerlo en el icono: `icon=ft.Badge(content=ft.Icon(icono), label=str(n), bgcolor=ft.Colors.AMBER_700)` (o lo que dibuje Flet 1.1.4; confirmarlo en la doc o el código fuente de `flet` dentro de `.venv`). Agregar a `tests/test_shell.py` el test `test_badge_en_icono`: con `_contadores={"pedidos_web": 8}`, el destino de `pedidos_web` tiene `icon` de tipo `ft.Badge` con `label == "8"`; con 0 o None, el icono es un `ft.Icon` normal.
- [ ] **Step 2:** Foco tras el PDF. Al abrir el PDF de la remisión (`os.startfile` o similar), llamar `ctx.reenfocar()` (que expone `Shell.reenfocar`) y, además, enganchar `pagina.window.on_event`: cuando el tipo es `focus`, se reengancha el teclado. Hacer lo mismo en cada vista que abre un PDF (grep `startfile` y `abrir=True` en `App/views` y `App/controllers`). Test `test_reenfocar_restaura_teclado` en `tests/test_shell.py`: después de poner `pagina.on_keyboard_event = None`, `reenfocar()` lo deja en `shell._teclado`.
- [ ] **Step 3:** Usuarios vacía. Cargar la lista al construir la vista de Admin (la misma función que usa el botón Recargar). Probarlo con una página falsa en `tests/test_ui_componentes.py` (`test_admin_usuarios_carga_al_abrir`), con `adminController.listar_usuarios` reemplazado por una función que devuelve 2 usuarios: la tabla tiene 2 filas sin apretar nada.
- [ ] **Step 4:** Visual. En Entradas, la tabla vacía va alineada arriba (`alignment=ft.Alignment.TOP_CENTER` o `Column` sin `expand` centrado). En Admin, quitar el encabezado viejo y el botón "Cerrar panel" y usar el mismo encabezado de sección que las demás vistas (ver cómo lo arma `views/inventario.py`).
- [ ] **Step 5:** Correr todos los tests → `OK`.
- [ ] **Step 6:** Commit `fix: contador de pedidos web, foco tras PDF, usuarios al abrir y encabezados`.

### Task 2: Migraciones y configuración del negocio

**Files:**
- Create: `App/database/migrations/002_pos_seguridad_caja.sql`
- Create: `App/database/migrar.py`
- Create: `App/models/configModel.py`
- Modify: `App/main.py` (llamar `migrar.aplicar()` antes de crear el `Shell`)
- Test: `tests/test_migrar.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `migrar.aplicar(conexion=None) -> list[str]`: aplica, en orden, los `.sql` de `migrations/` que no estén en la tabla `pos_migraciones(nombre PK, aplicada DATETIME)` (créala en el mismo runner), y devuelve los nombres aplicados. Lanza `RuntimeError` con el nombre del archivo si uno falla. 000 y 001 ya están aplicados en la base real; como son idempotentes, correrlos otra vez no rompe nada.
  - `configModel.obtener(clave: str, defecto: str | None = None) -> str | None`, `configModel.todas() -> dict[str, str]`, `configModel.guardar(valores: dict[str, str]) -> None` (upsert). Todo con caché en memoria; `guardar` la refresca.
  - `configModel.DEFECTOS = {"nombre_negocio": "Mi Negocio", "nit": "", "direccion": "", "telefono": "", "logo": "assets/logo_generico.png", "dias_vigencia_cotizacion": "15"}`.
- `002_pos_seguridad_caja.sql` crea exactamente las tablas de la sección "Datos" del spec (`pos_config`, `pos_permisos`, `pos_bitacora`, `pos_bloqueo_login`, `pos_turno_caja`, `pos_cotizacion`, `pos_detalle_cotizacion`). También agrega a `venta` las columnas NULL `id_turno INT`, `pago_efectivo DECIMAL(12,2)`, `pago_transferencia DECIMAL(12,2)`, `anulada_en_turno INT` y `fecha_anulacion DATETIME`.

- [ ] **Step 1:** `tests/test_migrar.py`, con una conexión falsa que registra los SQL. `test_aplica_en_orden_y_salta_aplicadas`: con `pos_migraciones` que ya tiene `000_integracion_web.sql`, aplica `001` y `002`, en ese orden. `test_falla_con_nombre`: si un `execute` lanza, aparece `RuntimeError` con `"002_pos_seguridad_caja.sql"` en el mensaje.
- [ ] **Step 2:** `tests/test_config.py`. `test_defecto_si_falta`: si la tabla está vacía, `obtener("nombre_negocio")` es `"Mi Negocio"`. `test_guardar_refresca_cache`.
- [ ] **Step 3:** Correrlos → FAIL. Implementar. Correrlos → `OK`.
- [ ] **Step 4:** `main.py`: si `migrar.aplicar()` lanza, mostrar en la página un texto de error con el mensaje y no crear el `Shell`.
- [ ] **Step 5:** Commit `feat: migraciones del POS y configuración del negocio`.

### Task 3: Marca configurable y fuera el SENA

**Files:**
- Modify: los 11 archivos con "SENA" (`grep -rni sena App --include=*.py`): `main.py`, `ui/shell.py`, `ui/tema.py`, `views/login.py`, `views/adminPanel.py`, `utils/generarFactura.py`, `utils/metodoPago.py`, `utils/crearP_C.py`, `controllers/adminController.py`, `controllers/ventasController.py` y `models/facturasModel.py`.
- Create: `App/assets/logo_generico.png` (256×256) y `App/assets/logo_generico.ico`. Se generan con un script único de Pillow (una inicial "N" blanca sobre un círculo azul `#1E5AA8`) que **no** se commitea; se commitean solo las imágenes.
- Delete: `App/assets/Logo_sena.*`, `App/assets/SenaEmpresa.ico`
- Modify: `App/views/adminPanel.py`: pestaña **Negocio** (nombre, NIT, dirección, teléfono y logo con `ft.FilePicker`; el logo se copia a `App/assets/logo_negocio.png` y se guarda `logo=assets/logo_negocio.png`).
- Test: `tests/test_ticket_y_panel.py`, `tests/test_marca.py`

**Interfaces:**
- Consumes: `configModel.obtener/guardar` (Task 2).
- Produces: `utils/marca.py` con `datos_negocio() -> dict` (nombre, nit, dirección, teléfono y ruta absoluta del logo; si el archivo no existe, usa el genérico) y `titulo_ventana() -> str` = nombre del negocio + " · POS".

- [ ] **Step 1:** `tests/test_marca.py`. `test_sin_sena`: recorre `App/**/*.py` y comprueba que `"sena"` (sin distinguir mayúsculas) no aparece, salvo dentro de palabras como "contraseña" o "reseña" (usa la regex `\bsena\b`). `test_logo_inexistente_usa_generico`.
- [ ] **Step 2:** Ticket y PDF (`generarFactura.py`) toman nombre, NIT, dirección, teléfono y logo de `datos_negocio()`. Actualizar los asserts de `tests/test_ticket_y_panel.py` que esperaban el texto o el logo del SENA.
- [ ] **Step 3:** `ui/tema.py`: el color semilla pasa a `#1E5AA8`. Los colores semánticos (verde = cobrar o confirmar, rojo = borrar o anular, ámbar = pendiente) no cambian.
- [ ] **Step 4:** Pestaña Negocio en Admin; al guardar, se llama a `configModel.guardar` y `pagina.title = titulo_ventana()`.
- [ ] **Step 5:** Todos los tests → `OK`. Commit `feat: marca configurable y quitar SENA`.

### Task 4: Permisos, bitácora y `ctx.exigir`

**Files:**
- Create: `App/utils/permisos.py`, `App/models/permisosModel.py`, `App/models/bitacoraModel.py`, `App/utils/autorizar.py` (el diálogo)
- Modify: `App/ui/shell.py` (`Contexto`, `items_visibles`, `pedir_admin`, `entrar`)
- Modify: `App/utils/solicitarAdmin.py` (límite de 5 intentos)
- Test: `tests/test_permisos.py`, `tests/test_shell.py`

**Interfaces:**
- Produces:
  - `permisos.CATALOGO: dict[str, str]`, con las 12 claves de la tabla del spec en ese orden (`vender`, `vender_sin_stock`, `editar_productos`, `remisiones`, `anular_editar`, `descuentos`, `entradas_compras`, `ver_cierres`, `credito`, `reimprimir`, `ver_costos`, `pedidos_web`).
  - `permisos.SECCION_PERMISO = {"remisiones": "remisiones", "compras": "entradas_compras", "entradas": "entradas_compras", "pedidos_web": "pedidos_web"}`. `admin` sigue siendo solo de administradores.
  - `permisos.tiene(usuario: dict, permiso: str) -> bool`: True si es admin o si `permiso == "vender"` o si el permiso está en `usuario["permisos"]`.
  - `permisos.tope_descuento(usuario: dict) -> float | None`: None = sin tope (admin); si no, `usuario["permisos"].get("descuentos")` o `0.0`.
  - `permisosModel.cargar(id_usuario: int) -> dict[str, float | None]` (permiso → tope) y `permisosModel.guardar(id_usuario: int, permisos: dict[str, float | None]) -> None` (reemplaza todo en una transacción).
  - `bitacoraModel.registrar(id_usuario, accion: str, detalle: str = "", id_autoriza=None, motivo=None) -> None`: nunca lanza.
  - `bitacoraModel.listar(desde: str | None, hasta: str | None, id_usuario: int | None, accion: str | None, limite=500) -> list[dict]` (con `nombre_usuario` y `nombre_autoriza` vía JOIN).
  - `Contexto.exigir(permiso: str, al_autorizar: Callable[[dict | None, str | None], None], motivo: bool = False, accion: str | None = None, detalle: str = "", extra: ft.Control | None = None)`:
    - si `tiene(...)` y `motivo` es False: `al_autorizar(None, None)`, sin diálogo;
    - si `tiene(...)` y `motivo` es True: un diálogo pide solo el motivo, y luego `al_autorizar(None, motivo)`;
    - si no: pide la clave de admin (y el motivo si `motivo`), y luego `al_autorizar(admin, motivo)`;
    - si se cancela, no llama a nada.
    - `extra` es un control opcional que el diálogo muestra arriba del motivo (Task 6 lo usa para las opciones de stock).
    - Si `accion` no es None, escribe la bitácora **solo** cuando hubo autorización de admin. Cuando la acción guarda algo, la escribe el controller que hace el commit, después de este; este parámetro es para acciones sin commit propio (abrir una sección con candado).
  - Al entrar, la carcasa carga `usuario["permisos"] = permisosModel.cargar(id)` (dict vacío para admin).
  - `items_visibles(usuario: dict) -> list[tuple[str, bool]]`: candado = `clave == "admin"` y el usuario no es admin, o `clave in SECCION_PERMISO` y `not tiene(usuario, SECCION_PERMISO[clave])`. Actualizar sus llamadores y `tests/test_shell.py`.
- `solicitar_password_admin`: después de 5 fallos seguidos en el mismo diálogo, lo cierra, llama a `callback(False)`, escribe la bitácora `clave_admin_fallida` y deja una marca en la carcasa (`Shell._clave_bloqueada_hasta = ahora + 5 min`). `pedir_admin` revisa esa marca y, mientras siga vigente, muestra el aviso "Demasiados intentos; espera hasta HH:MM".
- Diálogo de motivo: un campo de texto. Aceptar solo se habilita con 5 o más caracteres (sin contar espacios).

- [ ] **Step 1:** `tests/test_permisos.py`:
  - `test_admin_tiene_todo`;
  - `test_facturador_solo_vender`;
  - `test_facturador_con_permiso`;
  - `test_tope` (admin → None; facturador sin `descuentos` → 0.0; con `{"descuentos": 10.0}` → 10.0);
  - `test_bitacora_no_lanza`: con `conectar` reemplazado por una función que lanza, `registrar(...)` devuelve None.
- [ ] **Step 2:** En `tests/test_shell.py`:
  - `test_exigir_con_permiso_no_pide_clave`: `pedir_admin` falso que falla si se llama, y `al_autorizar` recibe `(None, None)`.
  - `test_exigir_sin_permiso_pide_clave`: `pedir_admin` falso que responde un admin, y `al_autorizar` recibe `(admin, None)`.
  - `test_items_visibles_por_permiso`: un facturador con `remisiones` ve Remisiones sin candado y Compras con candado.
- [ ] **Step 3:** FAIL → implementar → `OK`.
- [ ] **Step 4:** Commit `feat: permisos por usuario, bitácora y exigir`.

### Task 5: Admin (Permisos, Bitácora con Excel, desbloquear) y bloqueo de login

**Files:**
- Modify: `App/views/adminPanel.py` (pestañas nuevas Permisos y Bitácora; en Usuarios, columna "Bloqueado" y botón Desbloquear)
- Modify: `App/controllers/adminController.py` (validación de permisos; al borrar un usuario se borran sus filas de `pos_permisos` y `pos_bloqueo_login`)
- Modify: `App/models/loginModel.py` (`iniciar_sesion`), `App/views/login.py` (mensaje de bloqueo)
- Create: `App/utils/exportarBitacora.py`, con el estilo de `utils/InformeExcel.py`
- Test: `tests/test_admin_permisos.py`, `tests/test_login_bloqueo.py`

**Interfaces:**
- Consumes: Task 4 (`permisosModel`, `bitacoraModel`, `CATALOGO`).
- Produces:
  - `adminController.guardar_permisos(admin: dict, id_usuario: int, permisos: dict[str, float | None]) -> None`. Lanza `ValueError` si `admin` no es administrador, si el objetivo es administrador o no existe, o si una clave no está en `CATALOGO`. Un tope debe estar entre 0 y 100. Escribe la bitácora `cambiar_permisos` con el detalle "antes → después".
  - `loginModel.iniciar_sesion(usuario, password) -> dict | None`, como hoy. Además, `loginModel.ultimo_bloqueo: datetime | None` queda puesto cuando el usuario está bloqueado.
  - `loginModel.desbloquear(usuario: str) -> None`.
  - `exportarBitacora.exportar(filas: list[dict], ruta: str) -> str`.
- Regla del bloqueo: 5 fallos seguidos → `bloqueado_hasta = ahora + 15 min`, y bitácora `login_bloqueado`. Mientras siga vigente, ni la clave correcta entra. Un acierto pone `intentos = 0`. Un usuario que no existe también cuenta fallos, por su nombre.

- [ ] **Step 1:** `tests/test_admin_permisos.py`:
  - `test_no_editar_permisos_de_admin`;
  - `test_solo_admin_edita`;
  - `test_clave_desconocida`;
  - `test_tope_fuera_de_rango`;
  - `test_registra_bitacora` (la bitácora es un falso que guarda la llamada).
- [ ] **Step 2:** `tests/test_login_bloqueo.py`, con una base falsa:
  - `test_cinco_fallos_bloquea`;
  - `test_bloqueado_no_entra_con_clave_buena`;
  - `test_acierto_resetea`;
  - `test_vence_a_los_15_min` (inyecta `ahora`: `iniciar_sesion` acepta `_ahora=None` para tests).
- [ ] **Step 3:** FAIL → implementar → `OK`.
- [ ] **Step 4:** Pestaña Permisos: un dropdown de facturadores, una casilla por permiso (`vender` marcada y deshabilitada) y un campo de tope junto a Descuentos. Pestaña Bitácora: filtros desde/hasta (texto `AAAA-MM-DD`), usuario y acción; una tabla y "Exportar a Excel" (`FilePicker.save_file`).
- [ ] **Step 5:** Todos los tests → `OK`. Commit `feat: admin de permisos, bitácora exportable y bloqueo de login`.

### Task 6: Permisos en cada acción (anular con stock, editar, crédito, reimprimir, costos, productos)

**Files:**
- Modify: `App/views/facturas.py`, `App/controllers/facturasController.py` (`anular_documento`, `anular_requiere_admin` se borra), `App/controllers/actualizarDocumentosController.py`
- Modify: `App/models/ventasModel.py` (`eliminar_factura` → recibe las líneas a devolver)
- Modify: `App/utils/metodoPago.py` (Crédito con permiso), `App/views/inventario.py` y `App/utils/buscarProducto.py` (costos y edición)
- Modify: `App/views/vender.py` / `App/controllers/ventasController.py` (reimprimir)
- Test: `tests/test_facturas_logica.py`, `tests/test_anular_stock.py`

**Interfaces:**
- Consumes: `ctx.exigir` y `tiene` (Task 4).
- Produces:
  - `facturasController.anular_documento(tipo, numero, usuario: dict, autoriza: dict | None, motivo: str, devolver: list[int] | None = None) -> None`. `devolver` = ids de producto cuya línea vuelve al stock (solo para VENTA; `None` = nada). Revalida con `tiene(usuario, "anular_editar") or autoriza`, y si no, lanza `PermissionError`. Exige un motivo de 5 o más caracteres. Escribe la bitácora `anular`, con el detalle de la opción elegida y las líneas devueltas.
  - `ventasModel.eliminar_factura(id_venta, devolver: list[int] | None = None, id_turno_anula: int | None = None) -> bool`. En **una** transacción: pone la venta en ANULADA, `fecha_anulacion = NOW()` y `anulada_en_turno = id_turno_anula`, y suma `cantidad` (unidad mínima) de cada línea de `detalle_venta` cuyo `id_producto` esté en `devolver`. (Task 8 decide qué turno se pasa; aquí se admite `None`.)
  - En el diálogo de anular (`extra` de `exigir`), un `RadioGroup` con 3 opciones y estos textos exactos:
    - "Devolver todo al inventario: el producto volvió en buen estado";
    - "No devolver: el producto no volvió o está dañado";
    - "Elegir por producto".
    La tercera muestra una casilla por línea, todas marcadas al principio.
- Otros puntos que se cambian a `ctx.exigir`:
  - editar factura: `anular_editar` + bitácora `editar_factura`;
  - método Crédito en `metodo_pago_view`: `credito` + bitácora `credito` al cobrar;
  - reimprimir: `reimprimir` + bitácora `reimprimir`;
  - opción "Editar producto" de la búsqueda y la edición en Inventario: `editar_productos` + bitácora `cambiar_precio` si cambió el precio o el stock.
- `ver_costos`: quien no lo tiene no ve las columnas de precio de compra ni de ganancia en Inventario, en la búsqueda ni en el Excel de Inventario.

- [ ] **Step 1:** `tests/test_anular_stock.py`, con una base falsa en el estilo de `test_guardar_factura.py`:
  - `test_devolver_todo` (el stock de las dos líneas sube y queda en una sola transacción);
  - `test_no_devolver`;
  - `test_devolver_una_linea`;
  - `test_falla_revierte` (si un UPDATE lanza → rollback, y la venta no queda ANULADA).
- [ ] **Step 2:** En `tests/test_facturas_logica.py`:
  - `test_anular_sin_permiso_ni_admin_lanza`;
  - `test_anular_sin_motivo_lanza`;
  - `test_anular_con_admin_registra_bitacora`.
  Borrar los tests de `anular_requiere_admin`.
- [ ] **Step 3:** FAIL → implementar → `OK`.
- [ ] **Step 4:** `grep -rn "es_administrador\|anular_requiere_admin" App/views App/controllers`: los únicos usos que pueden quedar son en `utils/permisos.py`, `adminController` y `shell.items_visibles`.
- [ ] **Step 5:** Todos los tests → `OK`. Commit `feat: permisos en anular, editar, crédito, reimprimir, costos y productos`.

### Task 7: Vender sin stock y descuentos con tope

**Files:**
- Modify: `App/views/vender.py`, `App/controllers/ventasController.py` (`actualizar_cantidad...`, `actualizar_descuento_producto`, `confirmar_factura`), `App/models/ventasModel.py` (`guardar_factura`)
- Modify: `App/views/inventario.py` (stock ≤ 0 en rojo)
- Test: `tests/test_guardar_factura.py`, `tests/test_vender_logica.py`

**Interfaces:**
- Consumes: `ctx.exigir`, `tope_descuento` (Task 4).
- Produces:
  - Cada línea del carrito puede traer `sin_stock_autorizado: bool`, `id_autoriza: int | None` y `motivo: str | None`. Estas claves viajan a espera (F4) sin cambios en `esperaController`, porque se copia el dict.
  - `ventasController.necesita_autorizacion_stock(producto: dict, cantidad: float) -> bool`: `cantidad * factor > stock` y la línea no está ya autorizada.
  - `ventasController.necesita_autorizacion_descuento(usuario: dict, porcentaje: float, linea: dict) -> bool`: `porcentaje > (tope o ∞)` y `porcentaje > linea.get("descuento_autorizado", 0)`.
  - Las líneas autorizadas guardan `descuento_autorizado = porcentaje` e `id_autoriza`.
  - `guardar_factura(factura_datos, detalles)`: para una línea con `sin_stock_autorizado`, el UPDATE va **sin** `AND stock >= %s` (y con 2 parámetros). Para las demás, igual que hoy.
  - `confirmar_factura`, después del commit (dentro del `try` que ya existe), escribe la bitácora `vender_sin_stock` por cada línea marcada (producto, cantidad y stock previo si lo tiene la línea) y `descuento` por cada línea con `id_autoriza` y descuento.
- Vender: al agregar una línea o subir una cantidad, si `necesita_autorizacion_stock`, llama a `ctx.exigir("vender_sin_stock", motivo=True, ...)`. Si se cancela, la línea no se agrega o vuelve a la cantidad anterior. Al aplicar un descuento: si `necesita_autorizacion_descuento`, llama a `ctx.exigir("descuentos", ...)`; si se cancela, vuelve al valor anterior. Las ofertas del catálogo no pasan por aquí.

- [ ] **Step 1:** En `tests/test_guardar_factura.py`:
  - `test_linea_autorizada_deja_negativo` (stock 2, vende 5 autorizada → stock −3, confirmada);
  - `test_mezcla_autorizada_y_sin_stock_revierte` (una línea autorizada y otra normal sin stock → rollback, y el stock de las dos queda como estaba).
  Ajustar `CursorFalso` para que acepte el UPDATE de 2 parámetros.
- [ ] **Step 2:** En `tests/test_vender_logica.py`:
  - `test_necesita_autorizacion_stock` (con factor 10: 1 caja y stock 9 → True);
  - `test_descuento_bajo_tope_no_pide`;
  - `test_descuento_sobre_tope_pide`;
  - `test_descuento_ya_autorizado_no_repide`.
- [ ] **Step 3:** FAIL → implementar → `OK`. Commit `feat: vender sin stock autorizado y tope de descuento`.

### Task 8: Caja por turno: datos y cálculo

**Files:**
- Create: `App/models/cajaModel.py`, `App/controllers/cajaController.py`
- Modify: `App/models/ventasModel.py` (`guardar_factura`: columnas nuevas; `entregar_pedido`: `id_turno` y `pago_efectivo` si el método es Efectivo)
- Modify: `App/controllers/ventasController.py` (`confirmar_factura` y `entregar_pedido_web` pasan el turno y los pagos)
- Modify: `App/utils/metodoPago.py` (método `Tarjeta`, con el mismo trato que Transferencia)
- Modify: `App/controllers/facturasController.py` (`anular_documento` pasa `id_turno_anula`)
- Test: `tests/test_caja.py`, `tests/test_guardar_factura.py`, `tests/test_entrega_pedido.py`

**Interfaces:**
- Consumes: `eliminar_factura(..., id_turno_anula)` (Task 6), bitácora (Task 4).
- Produces:
  - `cajaController.pagos(pago: dict, total: float) -> tuple[float, float]` (efectivo, transferencia). Fórmulas exactas del spec, aclaración 5:
    - Efectivo y Mixto: `(efectivo − cambio, transferencia)`;
    - Transferencia, Nequi y Tarjeta: `(0, total)`;
    - Credito: `(0, 0)`.
  - `cajaModel.turno_abierto(id_usuario) -> dict | None`, `cajaModel.abrir(id_usuario, base: float) -> int` (lanza `ValueError` si ya tiene uno abierto) y `cajaModel.cerrar(id_turno, contado: float | None, esperado: float, resumen: dict, id_cierra: int) -> None`.
  - `cajaModel.ventas_del_turno(id_turno) -> list[dict]` (con `metodo_pago`, `total`, `estado`, `pago_efectivo`, `pago_transferencia` e `id_apartado`) y `cajaModel.devoluciones_en_turno(id_turno) -> list[dict]` (ventas con `anulada_en_turno = id_turno` e `id_turno != id_turno`).
  - `cajaController.resumen(turno: dict, ventas: list[dict], devoluciones: list[dict]) -> dict`, una función pura, con las claves:
    - `base`;
    - `por_metodo` (`{metodo: {"cantidad", "total"}}`, solo ventas de mostrador ACTIVAS);
    - `mixto_efectivo`, `mixto_transferencia`;
    - `anuladas` (`{"cantidad", "total"}`, del mismo turno);
    - `web` (`{"cantidad", "total", "efectivo"}`, ventas con `id_apartado`);
    - `devoluciones` (`{"cantidad", "efectivo"}`);
    - `esperado_efectivo` = base + Σ `pago_efectivo` (ACTIVAS del turno, incluidos los pedidos web en efectivo) − Σ `pago_efectivo` de las devoluciones.
  - `cajaController.cerrar_turno(usuario, turno, contado: float | None, forzado_por: dict | None = None) -> dict`: devuelve el resumen con `contado` y `diferencia`, guarda y escribe la bitácora (`cerrar_caja` o `forzar_cierre`).
  - `cajaController.puede_cobrar(usuario) -> tuple[bool, str | None]`: `(False, "Abre la caja para cobrar")` si no hay turno, `(False, "Tienes una caja abierta desde el DD/MM; ciérrala para seguir")` si el turno empezó antes de hoy, y `(True, None)` en otro caso.
  - Anular: `anular_documento` busca el turno abierto de quien anula. Si la venta es de otro turno ya CERRADO y quien anula no tiene turno abierto, lanza `ValueError("Abre tu caja para anular ventas de turnos cerrados")`. Si la venta es del turno abierto o de uno cerrado, pasa `id_turno_anula = turno["id_turno"]`.

- [ ] **Step 1:** `tests/test_caja.py`:
  - `test_pagos_por_metodo` (los 6 métodos);
  - `test_mixto_con_cambio` (total 50.000; efectivo 40.000; transferencia 20.000; cambio 10.000 → `(30000, 20000)`);
  - `test_resumen_cuadra` (base 100.000, 2 en efectivo de 20.000, 1 Nequi, 1 anulada en efectivo de 5.000, 1 web en efectivo de 15.000 y 1 devolución de un turno anterior de 8.000 → esperado 147.000);
  - `test_turno_viejo_no_cobra`;
  - `test_abrir_dos_veces_lanza`;
  - `test_anular_tarde_sin_turno_falla`.
- [ ] **Step 2:** En `tests/test_guardar_factura.py`: `test_guarda_turno_y_pagos` (el INSERT de `venta` lleva `id_turno`, `pago_efectivo` y `pago_transferencia`). En `tests/test_entrega_pedido.py`: `test_pedido_efectivo_suma_caja` (método web `efectivo` → `pago_efectivo = total`) y `test_pedido_nequi_no_suma`.
- [ ] **Step 3:** FAIL → implementar → `OK`. Commit `feat: caja por turno (datos, pagos y resumen)`.

### Task 9: Caja por turno: pantallas y ticket de cierre

**Files:**
- Create: `App/views/caja.py`
- Modify: `App/ui/shell.py` (`ITEMS_MENU`: agregar `cotizaciones` y `caja` después de `vender`; Ctrl+1…9 para los primeros nueve), `App/routers/navegacion.py`
- Modify: `App/views/vender.py` (abrir caja al entrar y botón "Cerrar caja")
- Modify: `App/utils/generarFactura.py` (`imprimir_cierre(resumen, usuario, turno)` en la térmica, y `generar_cierre_pdf(...)` de 80 mm de ancho como respaldo)
- Test: `tests/test_shell.py`, `tests/test_ticket_y_panel.py`

**Interfaces:**
- Consumes: Task 8 completo.
- Produces:
  - `generarFactura.texto_cierre(resumen: dict, usuario: dict, turno: dict) -> list[str]`: líneas de 42 columnas que usan la impresora y el PDF.
  - Sección `caja`: el turno propio (abrir y cerrar) y, con `ver_cierres` o para el admin, la lista de turnos con filtro por fecha, la reimpresión del ticket y "Forzar cierre" (solo admin: `cerrar_turno(..., contado=None, forzado_por=admin)`).
- Cierre ciego: el primer diálogo solo pide "Efectivo contado". Al aceptar se cierra el turno y **después** se muestra el resumen con la diferencia (en rojo si no es 0), y se imprime (o se ofrece el PDF), dentro de un `try` después del commit.
- Vender: al mostrarse, si `puede_cobrar` da False por falta de turno, abre "Abrir caja" (base en efectivo, ≥ 0). Si es por turno viejo, abre el cierre. F2 (Cobrar) revisa `puede_cobrar` antes de abrir el método de pago.

- [ ] **Step 1:** `tests/test_ticket_y_panel.py`: `test_texto_cierre` (contiene "CIERRE DE CAJA", el nombre del negocio, una línea por método con su total, "Esperado", "Contado" y "Diferencia"; ninguna línea pasa de 42 caracteres). `tests/test_shell.py`: actualizar el orden de `ITEMS_MENU` y los atajos.
- [ ] **Step 2:** FAIL → implementar → `OK`. Commit `feat: pantallas de caja y ticket de cierre`.

### Task 10: Búsqueda F3 nueva

**Files:**
- Modify: `App/utils/buscarProducto.py` (reemplazar la fase de búsqueda; las fases de cantidad, presentación y edición se conservan)
- Modify: `App/models/ventasModel.py` (o el model donde esté hoy `buscar_producto`: búsqueda nueva)
- Test: `tests/test_busqueda.py`

**Interfaces:**
- Consumes: `tiene(usuario, "editar_productos" | "ver_costos")` (Task 4). Agregar el parámetro `usuario: dict | None = None` a `buscar_producto_view` y pasarlo desde todos sus llamadores (Vender, Compras, Remisiones y Entradas; usar `graphify_callers`).
- Produces:
  - `utils/textoBusqueda.py` con `normalizar(texto: str) -> str` (sin tildes vía `unicodedata.normalize("NFKD")`, casefold y espacios colapsados) y `ordenar(productos: list[dict], consulta: str) -> list[dict]`. El orden es: primero el código exacto, luego los nombres que empiezan con la consulta y luego el resto alfabético. Antes se filtra: deben aparecer todas las palabras en nombre, código o categoría. Como máximo devuelve 50.
  - El model trae los candidatos con un `LIKE` sobre la primera palabra normalizada en SQL (`nombre`, `codigo` y la categoría por JOIN), junto con stock, precio y presentaciones. El filtro fino y el orden se hacen en Python con `ordenar`. Así no se depende de la collation.
- UI:
  - un diálogo de ~80 % de la ventana, que se refresca 250 ms después de dejar de escribir (con `asyncio`, cancelando la búsqueda pendiente), desde 1 carácter si es dígito y desde 2 si es texto;
  - filas con nombre, código, categoría, presentaciones, precio (si `mostrar_precio`) y stock (rojo si es ≤ 0);
  - ↑/↓ mueven, Enter elige, Esc cierra y F4 edita (solo con `editar_productos`);
  - las categorías del formulario de edición salen de la tabla de categorías.

- [ ] **Step 1:** `tests/test_busqueda.py`:
  - `test_orden_y_tildes` ("ABONO organico" encuentra "Abono Orgánico"; con código `"123"` exacto, ese va primero);
  - `test_todas_las_palabras`;
  - `test_maximo_50`.
- [ ] **Step 2:** FAIL → implementar → `OK`. Commit `feat: búsqueda de productos nueva (F3)`.

### Task 11: Cotizaciones

**Files:**
- Create: `App/models/cotizacionesModel.py`, `App/controllers/cotizacionesController.py`, `App/views/cotizaciones.py`, `App/utils/pdfCotizacion.py`
- Modify: `App/views/vender.py` (botón "Guardar como cotización", F8 o la tecla libre que confirme el README de atajos; cargar una cotización), `App/controllers/ventasController.py` (al cobrar una venta que vino de una cotización la marca CONVERTIDA)
- Test: `tests/test_cotizaciones.py`

**Interfaces:**
- Consumes: `configModel` y `marca.datos_negocio` (Tasks 2-3); las reglas de descuento y stock (Task 7); el menú (Task 9).
- Produces:
  - `cotizacionesController.guardar(productos: list[dict], cliente: dict | None, usuario: dict, notas: str = "") -> int`. Guarda las líneas con `presentacion`, `factor`, `precio`, `descuento` y `subtotal`, y `vigente_hasta = hoy + dias_vigencia_cotizacion`. No toca el stock. Escribe la bitácora de los descuentos autorizados.
  - `cotizacionesController.listar(estado: str | None, texto: str | None) -> list[dict]`: con `vencida: bool` calculado.
  - `cotizacionesController.a_carrito(id_cotizacion) -> dict` (`{"productos": [...], "cliente": {...}, "vencida": bool, "vigente_hasta": date}`). Las líneas llevan `descuento_autorizado = descuento` y `origen_cotizacion = id`.
  - `cotizacionesController.marcar_convertida(id_cotizacion, id_venta) -> None` (escribe la bitácora `cotizacion_convertida`), llamada en `confirmar_factura` después del commit (dentro del `try`).
  - `cotizacionesController.anular(id_cotizacion, usuario, autoriza) -> None`, que exige `anular_editar`.
  - `pdfCotizacion.generar(id_cotizacion) -> str`. Hoja carta con reportlab y contenido exacto del spec: logo y datos del negocio; "COTIZACIÓN N.º"; fecha; vigencia; cliente; una tabla con producto, presentación, cantidad, precio, descuento y subtotal; total; y el pie "Precios sujetos a disponibilidad". Se guarda en `_carpeta_facturas("cotizaciones")`; para eso hay que agregar la subcarpeta `cotizaciones` en `generarFactura._carpeta_facturas`.
- Sección Cotizaciones: lista, filtro por estado y cliente, búsqueda por número, ver o reimprimir el PDF, "Convertir en venta" y "Anular". Convertir: si Vender tiene líneas, primero las manda a espera (F4); si la cotización está vencida, pide `confirmar` con "Vencida el DD/MM/AAAA, ¿usar estos precios?"; carga las líneas y va a Vender. El stock se valida al cobrar con las reglas de Task 7.

- [ ] **Step 1:** `tests/test_cotizaciones.py`:
  - `test_guardar_no_toca_stock`;
  - `test_vigencia_15_dias`;
  - `test_vencida_calculada`;
  - `test_a_carrito_conserva_precios_y_descuento_autorizado`;
  - `test_pdf_se_genera` (en una carpeta temporal; el archivo existe y pesa más de 0).
- [ ] **Step 2:** FAIL → implementar → `OK`. Commit `feat: cotizaciones con PDF y conversión a venta`.

### Task 12: Cajeros de prueba y documentación

**Files:**
- Create: `App/database/crear_cajeros_prueba.py`
- Modify: `docs/mapa-del-pos.md` (permisos, caja, cotizaciones, anular con stock, tablas `pos_*`), `README.md` (atajos nuevos)
- Test: `tests/test_cajeros_prueba.py`

**Interfaces:**
- `crear_cajeros_prueba.crear(clave: str, crear=adminController.crear_usuario_admin, existe=...) -> list[str]`: crea `cajero1` a `cajero4` (nombres "Cajero 1" a "Cajero 4", rol `Facturador`) y salta los que ya existen. Devuelve los creados. Uso: `.\.venv\Scripts\python.exe App\database\crear_cajeros_prueba.py <clave>`. Sin argumento, muestra el uso y sale con código 1. La clave nunca queda escrita en el repo.

- [ ] **Step 1:** `tests/test_cajeros_prueba.py`: `test_crea_cuatro` y `test_salta_existentes`, con funciones falsas.
- [ ] **Step 2:** FAIL → implementar → `OK`. Actualizar los docs. Todos los tests → `OK`. Commit `feat: cajeros de prueba y docs del POS seguro`.

---

## Después del plan (lo hace la sesión principal, no un subagente)

Prueba en vivo con computer use: respaldar `tienda_db`, correr las migraciones, crear los cajeros y recorrer:

1. login bloqueado y desbloqueado;
2. abrir caja;
3. vender con Mixto y Tarjeta;
4. vender sin stock con clave y motivo;
5. descuento sobre el tope;
6. anular con "Elegir por producto";
7. cotizar, imprimir y convertir;
8. F3;
9. entregar un pedido web en efectivo;
10. cerrar la caja a ciegas y revisar el ticket;
11. revisar la bitácora y exportarla;
12. revisar la marca y el logo.

Al final, restaurar la base y verificarla.

### Task 13: Quitar "Empresa/Lugar" del POS (se ejecuta antes de la Task 6)

**Files:** todos los que usan `lugar`, `notas_empresa`, `SenaEmpresa` o `Campesena` en `App/` (unas 150 menciones; `grep -rni "lugar\|notas_empresa\|senaempresa\|campesena" App --include=*.py`). Los más cargados son `utils/generarFactura.py`, `utils/metodoPago.py`, `controllers/ventasController.py`, `models/ventasModel.py`, `utils/crearP_C.py` y `utils/buscarProducto.py`.
**Spec:** sección "Adición 2026-12-01: quitar Empresa/Lugar".

**Interfaces:**
- `metodo_pago_view` deja de entregar `notas_empresa`; entrega solo `notas` (str).
- `confirmar_factura` guarda `notas` como texto plano.
- `ventasController.parsear_notas_empresa` se reemplaza por `notas_como_texto(notas: str | None) -> str`. Si la nota es JSON (`{"empresa": "nota"}`), devuelve las líneas "Empresa: nota" unidas por `\n`; si no lo es, la devuelve tal cual.
- El ticket y el PDF ya no agrupan por empresa ni imprimen el lugar; muestran las notas con `notas_como_texto`.
- Los INSERT de producto que hace el POS, si incluyen `lugar`, usan `'Bodega Principal'`. Los UPDATE de producto no tocan `lugar`.

- [ ] **Step 1:** Tests:
  - en `tests/test_ticket_y_panel.py`, `test_ticket_sin_empresa` (el ticket de una venta con dos productos no contiene "SenaEmpresa" ni "Campesena" ni encabezados de empresa);
  - en `tests/test_vender_logica.py`, `test_notas_como_texto` (con JSON `{"SenaEmpresa":"a","Campesena":"b"}` → `"SenaEmpresa: a\nCampesena: b"`; con un texto plano, devuelve el mismo texto; con None → `""`);
  - en `tests/test_marca.py`, `test_sin_empresas_fijas`: en `App/**/*.py`, "senaempresa" y "campesena" solo pueden aparecer dentro de tests de compatibilidad, es decir, ninguna aparición en App.
  Ajustar los tests existentes que esperaban el lugar o las notas por empresa.
- [ ] **Step 2:** FAIL → implementar → todos los tests en `OK`. Commit `refactor: quitar Empresa/Lugar del POS`.
