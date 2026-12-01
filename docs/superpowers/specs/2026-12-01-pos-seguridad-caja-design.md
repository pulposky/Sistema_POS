# POS: seguridad, caja por turno, cotizaciones y marca propia — diseño

Fecha: 2026-12-01. Parte de la propuesta aprobada `2026-11-30-pos-seguridad-caja-propuesta.md` (pedido, decisiones y respuestas del brainstorming). Base de código: master 30b8861 (rediseño terminado: ventana única, `ui/shell.py`).

## Para qué

El dueño usa el POS en su negocio, con varios cajeros que comparten la base `tienda_db` con su tienda web. Quiere tres cosas:

1. Que un cajero no pueda hacer fraude: vender sin stock, anular, regalar descuentos o cambiar precios sin que un admin lo autorice y quede anotado.
2. Saber al cerrar cada turno cuánta plata debe haber, por método de pago.
3. Que el sistema sea suyo, sin la marca SENA, y que tenga cotizaciones y una búsqueda más cómoda.

Éxito: un cajero de prueba con el permiso por defecto vende, cotiza y cierra su caja. Todo lo demás le pide la clave de un admin y queda en la bitácora. El cierre cuadra con la plata real.

## Objetivos

- Permisos por usuario, editables desde Admin.
- Turno de caja por cajero, con cierre ciego y PDF.
- Vender sin stock solo con autorización; el stock queda negativo.
- Bitácora de acciones delicadas, con filtros y exportable a Excel.
- Bloqueo de login y motivo obligatorio.
- Cotizaciones con PDF y conversión a venta.
- Búsqueda F3 nueva.
- Marca configurable (sin SENA).
- Arreglar los bugs de la prueba en vivo del 2026-11-30.

## Lo que no se hace

- Cierre de sesión por inactividad (el dueño lo descartó el 2026-12-01).
- Retiros o ingresos de efectivo a mitad de turno (no se pidieron). El cierre cuenta solo la base y las ventas.
- Cuentas por cobrar, abonos o la gestión de lo fiado. "Crédito" sigue siendo solo un método de pago.
- Cambiar la tienda web o sus tablas.
- Roles nuevos. Siguen Administrador y Facturador; lo fino va en permisos.

## Lo que lo haría fracasar aunque funcione

- Una venta guardada que no se cierra (doble cobro). Nada después del commit puede lanzar, y esto incluye escribir en la bitácora.
- Un camino que salte el permiso, por ejemplo cuando el mismo cambio se puede hacer desde dos pantallas.
- Un cierre de caja que no cuadra porque un pago mixto o un pedido web se cuenta mal.
- Tocar `usuarios` u otra tabla de la tienda con columnas obligatorias.

## Restricciones

- Tablas nuevas solo del POS, con el prefijo `pos_`. Las columnas nuevas en tablas compartidas o del POS se agregan con `ADD COLUMN ... NULL` (`Marketplace/docs/PARA-EL-POS.md`). `venta` es solo del POS.
- Las capas de siempre: la vista llama al controller y el controller al model.
- Flet 1.1.4. El teclado lo enruta `shell.py`.
- Las migraciones siguen el patrón de `App/database/migrations/00N_*.sql`: un archivo nuevo `002_pos_seguridad_caja.sql`, idempotente (`CREATE TABLE IF NOT EXISTS`, y `ADD COLUMN` protegido con `information_schema`, como en `001`). Hay que crear `App/database/migrar.py`, un runner nuevo que aplica los `.sql` en orden. El POS lo llama al arrancar, antes del login. Si falla, muestra el error y no deja entrar, porque sin las tablas nuevas los permisos y la caja no funcionan.
- Tests con `assert` en `tests/`, como los que hay.

## Enfoques considerados

**Cómo se exigen los permisos**
- A (elegido): una pieza central. `utils/permisos.py` define el catálogo y `tiene(usuario, permiso)`. El `Contexto` de la carcasa ofrece `ctx.exigir(permiso, al_autorizar, motivo=False, detalle="")`: si el usuario tiene el permiso, llama a `al_autorizar(None)`; si no, abre la clave de admin (y el motivo si se pide) y llama a `al_autorizar(admin)`. La bitácora se escribe ahí mismo. Un solo lugar para auditar.
- B: chequear pantalla por pantalla con `es_administrador` como hoy. Se descartó porque el caso de anular sin clave (revisión final del rediseño) mostró que así se escapan caminos.

**Cómo se arma una cotización**
- A (elegido): desde Vender. Con el carrito y el cliente cargados, "Guardar como cotización" la guarda sin tocar el stock. Una sección "Cotizaciones" la lista, la reimprime y la convierte en venta (la vuelve a cargar en Vender).
- B: una pantalla de cotización aparte. Se descartó porque duplicaría la tabla, la búsqueda y los cálculos de Vender.

**Dónde viven los permisos**
- Elegido: una tabla `pos_permisos`. No se usan columnas en `usuarios` (es compartida con la tienda, y la propuesta lo descarta).

## Diseño

### Datos (tablas nuevas, todas del POS)

```
pos_config(clave VARCHAR(40) PK, valor TEXT)
  nombre_negocio="Mi Negocio", nit, direccion, telefono, logo (ruta),
  dias_vigencia_cotizacion=15

pos_permisos(id_usuario INT, permiso VARCHAR(40), tope DECIMAL(5,2) NULL,
             PRIMARY KEY(id_usuario, permiso))
  -- la fila existe = tiene el permiso. "tope" solo para descuentos (% máximo).

pos_bitacora(id BIGINT PK AI, fecha DATETIME, id_usuario INT, id_autoriza INT NULL,
             accion VARCHAR(40), detalle TEXT, motivo TEXT NULL)

pos_bloqueo_login(usuario VARCHAR(100) PK, intentos INT, bloqueado_hasta DATETIME NULL)

pos_turno_caja(id_turno INT PK AI, id_usuario INT, apertura DATETIME, base_efectivo DECIMAL,
               cierre DATETIME NULL, efectivo_contado DECIMAL NULL, efectivo_esperado DECIMAL NULL,
               diferencia DECIMAL NULL, resumen_json TEXT NULL, estado ENUM('ABIERTO','CERRADO'),
               id_cierra INT NULL)

pos_cotizacion(id_cotizacion INT PK AI, fecha DATETIME, id_cliente INT, id_usuario INT,
               total DECIMAL, vigente_hasta DATE, estado ENUM('ABIERTA','CONVERTIDA','ANULADA'),
               id_venta INT NULL, notas TEXT NULL)
pos_detalle_cotizacion(id INT PK AI, id_cotizacion INT, id_producto INT, cantidad DECIMAL,
                       factor DECIMAL, presentacion VARCHAR(60) NULL, precio DECIMAL,
                       descuento DECIMAL, subtotal DECIMAL)
```

Columnas nuevas en `venta` (todas NULL): `id_turno`, `pago_efectivo`, `pago_transferencia`. Las llena `guardar_factura` en el mismo INSERT. Una cotización "vencida" no es un estado guardado: se calcula con `vigente_hasta < hoy`.

### Permisos

Catálogo en `utils/permisos.py` (clave → texto):

| Clave | Qué habilita | Facturador por defecto |
|---|---|---|
| `vender` | Vender, cotizar y abrir/cerrar su propia caja | sí (no se puede quitar) |
| `vender_sin_stock` | Vender con stock insuficiente (queda negativo) | no |
| `editar_productos` | Editar producto, precio y stock (búsqueda e inventario) | no |
| `remisiones` | Sección Remisiones | no |
| `anular_editar` | Anular o editar facturas, compras y cotizaciones | no |
| `descuentos` | Descuento por línea hasta `tope` % | no |
| `entradas_compras` | Secciones Entradas y Compras | no |
| `ver_cierres` | Ver los cierres de caja de todos | no |
| `credito` | Cobrar con método Crédito | no |
| `reimprimir` | Reimprimir una factura (sale con sello COPIA) | no |
| `ver_costos` | Ver el precio de compra y la ganancia | no |
| `pedidos_web` | Sección Pedidos web (entregar con F9) | no |

- El Administrador tiene todo, siempre; sus permisos no se guardan.
- Un facturador sin filas en `pos_permisos` tiene solo `vender`. No hay migración de datos.
- Las secciones con permiso de sección (Remisiones, Compras, Entradas, Pedidos web) aparecen con candado y piden la clave al entrar, como hoy Entradas. `items_visibles` pasa a recibir el usuario con sus permisos.
- Admin sigue siendo solo de administradores. Ahí hay una pestaña nueva, **Permisos**: se elige un usuario facturador y se marcan casillas, más el tope de descuento. Cada cambio va a la bitácora (`cambiar_permisos`).
- `ctx.exigir` es el único camino. `anular_requiere_admin` y los chequeos sueltos de rol en vistas y controllers se reemplazan por él. Los controllers que guardan algo delicado reciben `usuario` y `autoriza` y vuelven a validar con `tiene(...)`: defensa en profundidad si una vista se olvida.
- Clave de admin: `autenticar_admin` no cambia. El diálogo cuenta los intentos fallidos; al 5.º se cierra, anota `clave_admin_fallida` en la bitácora y no deja volver a pedir la clave por 5 minutos en esa sesión.

### Bitácora

- `models/bitacoraModel.registrar(id_usuario, accion, detalle, id_autoriza=None, motivo=None)` nunca lanza: hace try/except, imprime el error y sigue. Va **después** del commit de la operación.
- Acciones: `anular`, `editar_factura`, `cambiar_precio` (editar producto), `descuento` (cuando supera el tope o lo autoriza un admin), `vender_sin_stock`, `credito`, `reimprimir`, `cambiar_permisos`, `abrir_caja`, `cerrar_caja`, `forzar_cierre`, `login_bloqueado`, `clave_admin_fallida`, `cotizacion_convertida`.
- Pestaña **Bitácora** en Admin: tabla con filtros por fecha (desde/hasta), usuario y acción, y "Exportar a Excel" con openpyxl, como `utils/InformeExcel.py`.

### Motivo obligatorio

Anular y vender sin stock piden un motivo (texto, mínimo 5 caracteres) en el mismo diálogo de autorización. Si el usuario tiene el permiso, el diálogo pide solo el motivo. El motivo va a la bitácora.

### Bloqueo de login

`iniciar_sesion` cuenta los fallos por nombre de usuario en `pos_bloqueo_login`. Al 5.º fallo seguido, el usuario queda bloqueado 15 minutos, aunque luego escriba bien la clave. Un acierto pone el contador en cero. El mensaje es el mismo para un usuario que no existe y para una clave errada, salvo "Usuario bloqueado hasta HH:MM". En Admin, la pestaña Usuarios muestra los bloqueados y tiene un botón "Desbloquear".


### Caja por turno

- Al entrar a Vender sin un turno ABIERTO propio, sale "Abrir caja": se pide la base en efectivo (puede ser 0). Sin turno no se cobra. Cada usuario tiene como máximo un turno abierto, y puede haber varios turnos en el día.
- `guardar_factura` guarda `id_turno` (el abierto del usuario), `pago_efectivo` y `pago_transferencia`:
  - Efectivo: `pago_efectivo = total`.
  - Transferencia, Nequi o Tarjeta: `pago_transferencia = total`, con el método guardado tal cual.
  - Mixto: los dos montos que ya entrega `metodo_pago_view`. El cambio sale del efectivo.
  - Crédito: los dos en 0.
- Método nuevo **Tarjeta** en `metodo_pago_view`: se comporta como Transferencia (cobra el total completo).
- **Cerrar caja** (botón en Vender y sección nueva **Caja**):
  1. Cierre ciego. El cajero escribe el efectivo contado; antes no ve lo esperado.
  2. Después el sistema muestra el resumen del turno: base; ventas por método (Efectivo, Transferencia, Nequi, Tarjeta, Mixto con el desglose efectivo/transferencia y Crédito), con su cantidad y total; anuladas (cuántas y cuánto, aparte); pedidos web entregados en el turno (informativo: ya cobrados en línea); esperado en efectivo = base + Σ pago_efectivo de las ventas ACTIVAS del turno; contado; diferencia (en rojo si no es 0).
  3. Se guarda el turno CERRADO con `resumen_json`, se escribe la bitácora y se imprime el ticket de 80 mm (o se ofrece el PDF de ese ancho, como el ticket de venta).
- Los pedidos web entregados con F9 también llevan `id_turno` del que entrega. `pago_efectivo` y `pago_transferencia` quedan en NULL: no suman a la caja.
- La sección Caja muestra el turno propio. Con `ver_cierres` (y siempre para el admin) muestra también los turnos de todos, con filtro por fecha, reimpresión del ticket y, solo para el admin, "Forzar cierre" de un turno abierto de otro usuario (cierre sin conteo, contado = NULL, a la bitácora).
- Las ventas anteriores a esta versión tienen `id_turno` NULL y no entran en ningún cierre.

### Vender sin stock

- Al agregar una línea, o al subir su cantidad, si la cantidad en unidad mínima supera el stock, se llama a `ctx.exigir("vender_sin_stock", motivo=True)`. Si se autoriza, la línea queda marcada `sin_stock_autorizado=True`. Si no, no se agrega o vuelve a la cantidad anterior.
- `guardar_factura`: las líneas marcadas descuentan con `UPDATE ... SET stock = stock - %s WHERE id_producto = %s`, sin la condición `stock >= %s`. Las no marcadas siguen con la condición; si falla, se revierte todo, como hoy. Todo sigue en una sola transacción.
- Después del commit, la bitácora registra cada línea marcada: producto, cantidad, stock previo y quién autorizó.
- Inventario y la búsqueda muestran el stock ≤ 0 en rojo.

### Descuentos

La celda de descuento por línea ya existe en Vender. Al aplicar un descuento X %:
- si X ≤ tope del usuario (admin: sin tope), se aplica;
- si no, `ctx.exigir("descuentos")` pide la clave de admin y se anota la acción `descuento`.

Facturador por defecto: tope 0, o sea, cualquier descuento pide la clave. Las ofertas del catálogo (`precio_original`) no cuentan como descuento manual.

### Búsqueda F3 nueva

- Reemplaza la fase de búsqueda de `utils/buscarProducto.py`. Mantiene la firma `buscar_producto_view(pagina, agregar_producto_a_tabla, mostrar_precio=True, texto_inicial="")`, así no cambian sus llamadores (Vender, Compras, Remisiones, Entradas).
- Un diálogo amplio, de alrededor del 80 % de la ventana. Un campo arriba y resultados mientras se escribe: espera 250 ms y busca a partir del 1.er carácter si es código, o del 2.º si es texto. Cada resultado es una fila: nombre, código, categoría, presentaciones (por ejemplo "Und · Caja x10"), precio (oculto si `mostrar_precio=False`) y stock (rojo si es ≤ 0).
- Busca ignorando tildes y mayúsculas, con varias palabras (todas deben aparecer, en cualquier orden) y por nombre, código o categoría. El builder decide si la comparación sin tildes va en SQL (`COLLATE utf8mb4_0900_ai_ci`, según la versión de MySQL del equipo) o en Python con `unicodedata` sobre los candidatos. Máximo 50 resultados, ordenados: primero el código exacto, luego los que empiezan con el texto, y luego el resto.
- Teclas: ↑/↓ mueven la selección; Enter elige y pasa a la cantidad (y presentación), como hoy; Esc cierra. La opción "Editar producto" (F4 dentro del diálogo) solo aparece con `editar_productos`. Guardar una edición anota `cambiar_precio` en la bitácora si cambió precio o stock.
- Las categorías salen de la tabla de categorías de la base, no de la lista fija que hay hoy en el código.

### Cotizaciones

- En Vender, "Guardar como cotización" (F8, o la tecla libre que elija el builder y muestre en el botón) guarda el carrito y el cliente en `pos_cotizacion` con `vigente_hasta = hoy + dias_vigencia_cotizacion`. No toca el stock. Deja la venta lista para limpiar, después de confirmar. Se puede cotizar con stock 0 sin permiso, porque no vende.
- PDF en hoja **carta** (reportlab): logo y datos del negocio (de `pos_config`), "COTIZACIÓN N.º", fecha, vigencia, cliente, tabla (producto, presentación, cantidad, precio, descuento, subtotal), total y nota "Precios sujetos a disponibilidad". Se guarda en la carpeta de PDF, subcarpeta `cotizaciones`, y se abre.
- Sección **Cotizaciones**: lista con filtro por estado o cliente y búsqueda por número. Acciones: ver o reimprimir el PDF; "Convertir en venta", que carga las líneas con sus precios en Vender (si Vender tiene algo, lo manda a espera con F4 primero) y al cobrar marca la cotización CONVERTIDA con `id_venta`; y anular (requiere `anular_editar`). Una cotización vencida se puede convertir solo con confirmación ("Vencida el …, ¿usar estos precios?"). Al convertir, el stock se valida normal: sin stock aplica la regla de arriba.

### Marca configurable (quitar SENA)

- `pos_config` guarda el nombre, NIT, dirección, teléfono y logo. Pestaña **Negocio** en Admin para editarlos; el logo se elige con FilePicker y se copia a `App/assets/logo_negocio.png`.
- Por defecto: "Mi Negocio" y un logo neutro (`App/assets/logo_generico.png` y `.ico`, una inicial sobre un círculo, generados una vez con Pillow).
- Se reemplazan las 26 menciones en los 11 archivos de la propuesta: título de la ventana, login, shell, admin, ticket, PDF y textos. Se borran `Logo_sena.*` y `SenaEmpresa.ico`. Ticket y PDF leen la marca de `pos_config`, con caché al arrancar y recarga al guardar en Admin.
- Tema: el color semilla deja el verde SENA y pasa a un azul neutro. El verde se queda solo como color de "cobrar o confirmar", y el rojo y el ámbar no cambian (`ui/tema.py`).

### Usuarios de prueba

El script `App/database/crear_cajeros_prueba.py` crea `cajero1` a `cajero4` (rol Facturador) con una clave que se le pasa como argumento. Si ya existen, los salta. Usa `crear_usuario_admin`. No guarda claves en el repo.

### Bloque 0: bugs de la prueba en vivo del 2026-11-30

1. El contador de Pedidos web no se dibuja: hoy va en `NavigationRailDestination.badge` (`shell.py`). Se pasa al icono (`ft.Badge` envolviendo el `Icon`, o `icon=ft.Icon(..., badge=...)`, según lo que Flet 1.1.4 dibuje) y se verifica en vivo. `tests/test_pedidos_contador.py` sigue pasando.
2. Los atajos se quedan sin foco después de que la remisión abre su PDF: al volver, la vista devuelve el foco a su control principal (o la carcasa reengancha `on_keyboard_event` cuando la ventana recupera el foco: evento de ventana `focus` en Flet). Revisar también que Vender, Compras y la Cotización nueva, que abren PDF, no tengan el mismo problema.
3. La pestaña Usuarios de Admin sale vacía hasta apretar Recargar: cargar la lista al montar la pestaña o la vista.
4. Visual: el encabezado de la tabla vacía de Entradas aparece al medio (debe ir arriba), y Admin conserva el encabezado viejo con "Cerrar panel" (pasarlo al estilo de las otras secciones, sin ese botón).
5. Dudoso: tras F4, escribir en el buscador y dar Enter abrió una vez el diálogo vacío. Se reproduce y, si se confirma, se arregla. Queda resuelto de hecho con la búsqueda nueva si el texto inicial se pasa bien.

### Menú

Quedan: Vender, Cotizaciones, Caja, Pedidos web, Facturas, Inventario, Compras, Remisiones, Entradas, Admin, Soporte y Salir. Ctrl+1…9 se asigna a los primeros nueve; el builder ajusta `ITEMS_MENU` y las pruebas de `test_shell.py`.

## Aclaraciones tras la revisión del builder

Las marcadas **(usuario)** las decidió el dueño. Las demás son decisiones mías, para que las revise.

1. **(usuario) Anular una venta de un turno ya cerrado.** El cierre viejo no se toca. Si la venta tenía efectivo, ese monto se resta del efectivo esperado del turno ABIERTO de quien anula, y su cierre lo muestra como "Devoluciones de turnos anteriores". Para eso hacen falta columnas nuevas en `venta` (NULL): `anulada_en_turno` y `fecha_anulacion`. Quien anula tiene que tener un turno abierto. Anular dentro del mismo turno simplemente saca la venta de las ACTIVAS. **(usuario) Stock al anular una venta.** En el mismo diálogo del motivo, quien anula elige una de tres opciones, cada una con su aclaración en pantalla: 1) "Devolver todo al inventario: el producto volvió en buen estado"; 2) "No devolver: el producto no volvió o está dañado"; 3) "Elegir por producto": una casilla por línea, marcada por defecto, que devuelve esa línea. La devolución va en la misma transacción que la anulación. La bitácora guarda la opción, las líneas devueltas y el motivo. Es un cambio respecto a hoy, donde anular nunca devuelve el stock. Vale para ventas; compras y remisiones anuladas siguen como hoy. Las ventas de pedidos web siguen sin poder anularse.
2. **(usuario) Pedidos web en efectivo (contra entrega).** Al entregarlos con F9, `entregar_pedido` pone `pago_efectivo = total` cuando el método mapeado es Efectivo, y la plata suma al esperado del turno de quien entrega. Los pedidos pagados en línea (Nequi o Transferencia) dejan los pagos en NULL y van solo en la línea informativa "Pedidos web entregados". En "ventas por método", los pedidos web van aparte de las ventas del mostrador.
3. **Editar facturas ya existe** (`actualizarDocumentosController.actualizar_documento`, desde Facturas). Solo se pone detrás de `anular_editar` y se anota `editar_factura`. Si la edición cambia el total o el método de una venta en efectivo de un turno abierto, el esperado se recalcula solo, porque se lee de `venta`. Editar una venta de un turno cerrado solo se permite si no cambia el total ni el método.
4. **Turno viejo.** Si el turno abierto de un cajero empezó antes de hoy, Vender no cobra hasta cerrarlo: sale el aviso "Tienes una caja abierta desde el …; ciérrala para seguir", con el cierre ciego de siempre. El cajero siempre puede cerrar su propio turno; no depende de un admin.
5. **Fórmulas.** Para Efectivo y Mixto: `pago_efectivo = efectivo recibido − cambio`, y `pago_transferencia = transferencia`. En el resto: `pago_transferencia = total`, salvo Crédito, que deja los dos en 0. Los métodos se guardan con los valores exactos que ya usa el código (`Efectivo`, `Transferencia`, `Nequi`, `Mixto`, `Credito` sin tilde), más el nuevo `Tarjeta`. El resumen agrupa por ese texto exacto y lo muestra con su nombre bonito.
6. **Autorizaciones en espera.** La línea guarda `sin_stock_autorizado`, `id_autoriza` y `motivo`, y viaja así a documentos en espera (F4). La autorización vale aunque cobre otro usuario. La bitácora se escribe al cobrar, con quien autorizó.
7. **Descuentos.** El tope se valida **por línea**. Al cotizar se aplica la misma regla. Al convertir una cotización en venta, los descuentos de la cotización ya cuentan como autorizados (la línea trae `id_autoriza`), y solo se revalida un descuento que se suba después.
8. **Bloqueo de login y FKs.** El bloqueo vale solo en el POS; la tienda web no lo lee. Las tablas `pos_*` no llevan FK hacia `usuarios`, para no amarrar la tabla compartida. Al borrar un usuario desde Admin se borran sus filas de `pos_permisos` y `pos_bloqueo_login`; los turnos y la bitácora se conservan como historial.

## Orden sugerido para el plan

0. Bugs de la prueba en vivo.
1. Migraciones y `pos_config`, con marca configurable y sin SENA.
2. Permisos (catálogo, `ctx.exigir`, pestaña Permisos) y bitácora (modelo, pestaña, Excel).
3. Bloqueo de login y límite de la clave de admin.
4. Reemplazar los chequeos de rol por permisos en cada acción (anular, editar, crédito, reimprimir, costos, secciones), con motivo.
5. Vender sin stock y descuentos con tope.
6. Caja por turno: columnas de `venta`, Tarjeta, apertura, cierre ciego, ticket y sección Caja.
7. Búsqueda F3 nueva.
8. Cotizaciones.
9. Cajeros de prueba y prueba en vivo con respaldo y restauración de `tienda_db`.

## Lo que queda a criterio del builder

- Cómo dibuja Flet 1.1.4 el badge y cómo detectar actividad del puntero.
- Si la búsqueda sin tildes va en SQL o en Python.
- La tecla exacta de "Guardar como cotización" y de "Cerrar caja", sin chocar con los atajos actuales (ver `README` de atajos).
- El diseño visual fino de los diálogos nuevos, con `ui/componentes.py` y `ui/tema.py`.

## Adición 2026-12-01: quitar "Empresa/Lugar" (decisión del dueño)

El campo "Empresa/Lugar" existía porque había productos de SenaEmpresa y de Campesena. Ahora el POS es de un solo negocio, así que el POS deja de usarlo:
- Se quitan la columna Empresa/Lugar de las tablas, los formularios y la búsqueda, los dropdowns con "SenaEmpresa"/"Campesena", las notas separadas por empresa del método de pago y la agrupación por empresa del ticket y del PDF. Queda una sola caja de notas.
- La columna `producto.lugar` **no se borra de la base**, porque la tienda web la usa (`Marketplace/controllers/productoController.js`, con valor por defecto 'Bodega Principal'). El POS deja de leerla y mostrarla. Cuando el POS crea o edita un producto, no la toca; si un INSERT la necesita, usa 'Bodega Principal', igual que la tienda.
- Las ventas viejas que tienen las notas en JSON por empresa se siguen mostrando y reimprimiendo, aplanadas como texto ("Empresa: nota"). No se migra ningún dato.
