# Mapa del POS

Una página para entender cómo está armado el POS sin leer todo el código.
Las comparaciones son con el Marketplace (Node/Express), que tiene la misma idea por capas.

## Las capas, de arriba hacia abajo

| Carpeta (`App/`) | Qué hace | En el Marketplace sería |
|---|---|---|
| `main.py` | Arranca la app: abre la ventana, aplica el tema y muestra el login | `server.js` / `app.js` |
| `ui/` | La ventana única: menú lateral, teclado, tema y componentes comunes | El layout y los componentes compartidos de tus páginas |
| `routers/navegacion.py` | Dice qué pantalla corresponde a cada ítem del menú | `routes/` |
| `views/` | Las pantallas (lo que ve el cajero) | Las vistas / páginas |
| `controllers/` | Las reglas del negocio: calcular totales, validar, decidir qué guardar | `controllers/` |
| `models/` | Las consultas SQL a la base del POS (`tienda_db` si comparte la de la tienda; el nombre sale de `DB_NAME` en `.env`) | `models/` |
| `utils/` | Diálogos reutilizables (buscar producto, método de pago...) y el ticket/PDF | `helpers/` o `utils/` |
| `database/bd.py` | La conexión a MySQL (lee `.env`) | `config/db.js` |
| `tests/` (en la raíz) | Pruebas automáticas con `assert` | Tus tests, si los tienes |

Regla de oro: **una pantalla casi nunca habla directo con la base**. Pasa por el controller y este por el model, igual que en Express. Excepciones: `vender.py` (busca productos), `shell.py` (cuenta pedidos por entregar) y `login.py` (inicia sesión) importan un model directamente.

## La ventana (`ui/`)

- `shell.py`: la carcasa. Muestra el login y, al entrar, el menú lateral con las secciones. Construye cada sección una sola vez y la guarda, para que una venta a medias no se pierda al cambiar de sección. También maneja **todo el teclado**: Esc cierra el diálogo abierto, Ctrl+1…9 cambia de sección y el resto de las teclas va a la pantalla activa. Pone el candado de admin y el contador de pedidos web.
- `componentes.py`: piezas comunes: `aviso` (mensajes abajo), `boton_accion` (botón con su atajo), `confirmar`, `aviso_pdf` y `celda_editable` (la celda de cantidad que se aplica con Enter).
- `tema.py`: colores. Verde = cobrar, rojo = borrar/anular, ámbar = pendiente.

## Las secciones (`views/`)

| Sección | Archivo | Lógica que usa |
|---|---|---|
| Vender | `vender.py` | `ventasController`, `esperaController`, `cotizacionesController` |
| Cotizaciones | `cotizaciones.py` | `cotizacionesController`, `utils/pdfCotizacion.py` |
| Caja (turnos y cierres) | `caja.py` | `cajaController`, `utils/cajaDialogos.py` |
| Pedidos web | `pedidosWeb.py` | `ventasController.entregar_pedido_web` |
| Facturas (consultar, editar, anular, reimprimir) | `facturas.py` | `facturasController`, `actualizarDocumentosController`, `actualizarDocumentosModel` |
| Inventario | `inventario.py` | `inventarioModel`, `utils/InformeExcel.py` |
| Compras | `comprar.py` | `comprasController` |
| Remisiones | `remision.py` | `remisionController` |
| Entradas (admin) | `entradas.py` | `entradasController` |
| Admin (usuarios, permisos, bitácora, negocio, impresión) | `adminPanel.py`, `adminNegocio.py`, `adminImpresion.py` | `adminController`, `permisosModel`, `bitacoraModel`, `configModel`, `utils/impresora.py` |

**Documentos en espera** (`controllers/esperaController.py`): con F4 se aparta la venta, compra o remisión actual y se empieza una nueva. Viven en memoria: si cierras sesión con alguno abierto, el POS te avisa antes.

## Dónde se mueve el dinero y el stock

Son las partes que hay que tocar con más cuidado:

1. **Una venta.** `vender.py` → `ventasController.confirmar_factura` → `ventasModel.guardar_factura`. Guarda la venta, la liga al turno de caja abierto y descuenta el stock en una sola transacción. Sin caja abierta no se cobra. Si no alcanza el stock, no se guarda nada, salvo que el usuario tenga el permiso `vender_sin_stock` (o un admin ponga su clave) y escriba el motivo. Un descuento mayor al tope del usuario también pide la clave de un admin. Pagar a crédito pide el permiso `credito`. Después imprime el ticket o, si no hay impresora, ofrece el PDF. Una venta guardada **siempre** se cierra, aunque falle la impresión, para que no se pueda cobrar dos veces.
2. **Una compra.** `comprasModel.guardar_compra`: guarda la compra y **sube** el stock. Una compra a crédito **no** pide el permiso `credito`: ese permiso es solo de la venta.
3. **Una remisión.** `remisionesModel.guardar_remision`: descuenta stock sin revisar si alcanza, así que el stock puede quedar negativo (igual que antes).
4. **Un pedido web.** `ventasController.entregar_pedido_web` → `ventasModel.entregar_pedido`. El pedido ya lo cobró la tienda y la tienda ya descontó el stock: el POS solo lo marca entregado y crea la venta con envío y cupón. **No vuelve a descontar stock.**
5. **Anular.** `facturasController.anular_documento` pide el permiso `anular_editar` (o la clave de un admin) y un motivo de 5 letras o más. Al anular una **venta** se elige qué pasa con el stock: devolver todo, no devolver nada o elegir por producto. Compras y remisiones se marcan ANULADAS y **no devuelven el stock**. La plata de la venta anulada se resta de la caja **abierta de quien anula**; una venta vieja sin turno (anterior a la caja) no resta de ninguna caja. Las ventas de pedidos web no se pueden anular ni editar desde el POS.
6. **Caja por turno.** `cajaController` + `cajaModel`. Cada cajero abre su turno con una base en efectivo. Al cerrar escribe el efectivo contado **a ciegas**: la diferencia se muestra después. Un turno de un día anterior obliga a cerrarlo antes de cobrar. Un admin puede forzar el cierre (sin conteo) y quien tiene `ver_cierres` ve todos los turnos. Un pedido web en efectivo suma al turno de quien lo entrega. El cierre se exporta a Excel (`InformeExcel.crear_informe_cierre`, desde `cajaDialogos.exportar_cierre`): hoja Cierre con el resumen y hoja Ventas con cada venta del turno.

## Seguridad y permisos

- **Permisos por usuario** (`utils/permisos.py`, tabla `pos_permisos`). El admin tiene todos. El facturador solo `vender` y los que el admin le marque en Admin: vender sin stock, editar productos, remisiones, anular y editar, descuentos (con tope en %), entradas y compras, ver cierres, crédito, reimprimir y pedidos web. Sin el permiso, la acción pide la clave de un admin (`contexto.exigir`).
- **Bitácora** (`bitacoraModel`, tabla `pos_bitacora`): queda quién hizo qué (anular, descuentos, venta sin stock, crédito, reimprimir, clave de admin usada...). Se ve y se exporta a Excel en Admin.
- **Bloqueo de login** (`loginModel`, tabla `pos_bloqueo_login`): 5 claves malas seguidas bloquean al usuario 15 minutos.
- **Datos del negocio** (Admin → Negocio, `views/adminNegocio.py`, `configModel`, tabla `pos_config`): nombre, eslogan, NIT, dirección, ciudad, teléfono, WhatsApp, correo, red social y logo salen en el ticket y los PDF (`utils/marca.py`). Sin logo se usa `assets/logo_generico.png`. También guarda el color principal (`color_marca`, se aplica al reiniciar), la bienvenida del login, el método de pago inicial, la vigencia de las cotizaciones y el umbral de stock bajo. `configModel` guarda en caché 60 s y no deja guardar si no pudo leer la base (`cargada()`).
- **Impresión** (Admin, `views/adminImpresion.py`, `utils/impresora.py`): la impresora y el papel se guardan por computador (`impresora_<EQUIPO>`, `papel_<EQUIPO>` en `pos_config`); el diseño del ticket (`ticket_*`: título, líneas propias, qué sale, orden de bloques, letra, logo, separadores, QR, copias, corte y cajón) es común. El texto lo arma `generarFactura._crear_texto_ticket` y los bytes de la térmica `impresora.datos_termica`. Las copias solo aplican al cobrar; reimpresiones, prueba y cierre salen una vez.

## Listas rápidas con muchos datos

- **Facturas** filtra en la base (`facturasModel.obtener_documentos`): una consulta por tipo de documento, los productos con `GROUP_CONCAT` y como máximo los 1000 más recientes (`LIMITE`). Si llega al tope, la pantalla pide usar fechas o la búsqueda. Con 75.000 ventas carga en menos de medio segundo (antes, 23 s).
- **Inventario** y **Admin → Productos** muestran 50 filas por página (`Paginador`).

## Búsqueda y cotizaciones

- **F3** abre la búsqueda de productos (`utils/buscarProducto.py`); en ella F4 edita el producto marcado (pide `editar_productos`).
- **Cotizaciones**: **F12** en Vender guarda la venta actual como cotización (con o sin cliente) y genera su PDF. El interruptor **"Cotizando"** deja armar la lista sin pedir autorización de stock. La sección Cotizaciones lista, reimprime el PDF, **convierte en venta** (la carga en Vender) y anula (pide `anular_editar`). Vigencia: 15 días por defecto.

## Tablas del POS (`pos_*`)

Las crea la migración `002_pos_seguridad_caja.sql`. Son solo del POS; el Marketplace no las usa. La `003_indices_listas.sql` agrega índices por fecha (venta, compras, remisión) y por turno (venta) para que Facturas y el cierre sigan rápidos con muchos datos.

| Tabla | Guarda |
|---|---|
| `pos_migraciones` | Qué migraciones ya se aplicaron |
| `pos_config` | Datos del negocio y ajustes |
| `pos_permisos` | Permisos (y tope de descuento) por usuario |
| `pos_bitacora` | La bitácora |
| `pos_bloqueo_login` | Intentos fallidos y bloqueos |
| `pos_turno_caja` | Turnos de caja y su cierre |
| `pos_cotizacion`, `pos_detalle_cotizacion` | Cotizaciones y sus líneas |

**Migraciones automáticas:** al iniciar, `main.py` llama a `database/migrar.py`, que aplica en orden los `.sql` de `database/migrations/` que falten (se reconocen por nombre en `pos_migraciones`). Si una falla, la app avisa y no abre. Para crear cajeros de prueba: `.\.venv\Scripts\python.exe App\database\crear_cajeros_prueba.py <clave>` (crea `cajero1` a `cajero4`, rol Facturador, y salta los que ya existen).

## Cómo se conecta con tu Marketplace

Los dos usan la misma base (`tienda_db`; el nombre real sale de `DB_NAME` en `.env`) y el mismo stock (`producto.stock`, en unidad mínima). Las reglas están en `Marketplace/docs/PARA-EL-POS.md`. Resumen:

- **Lo comparten:** productos, presentaciones (Caja x10, Par...), categorías, usuarios y clientes.
- **Solo es del POS:** ventas, compras, remisiones y entradas.
- **Solo es de la tienda:** pedidos, apartados, carrito y cupones. El POS los lee y solo cambia el estado de los apartados a "entregado".

## Para empezar a leer código

Si quieres entender una cosa a la vez, en este orden:

1. `ui/shell.py`: cómo funciona la ventana. Unas 300 líneas.
2. `views/vender.py`: la pantalla más usada.
3. `controllers/ventasController.py`, función `confirmar_factura`: cómo se cierra una venta.
4. `models/ventasModel.py`, función `guardar_factura`: el SQL que guarda la venta y descuenta stock.

Para correr las pruebas, desde la carpeta del proyecto (`Proyecto`):

```powershell
.\.venv\Scripts\python.exe tests\test_guardar_factura.py
```

Cada archivo de `tests/` imprime `OK` si todo está bien.
