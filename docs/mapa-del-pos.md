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
| `models/` | Las consultas SQL a `tienda_db` | `models/` |
| `utils/` | Diálogos reutilizables (buscar producto, método de pago...) y el ticket/PDF | `helpers/` o `utils/` |
| `database/bd.py` | La conexión a MySQL (lee `.env`) | `config/db.js` |
| `tests/` (en la raíz) | Pruebas automáticas con `assert` | Tus tests, si los tienes |

Regla de oro: **una pantalla casi nunca habla directo con la base**. Pasa por el controller y este por el model, igual que en Express. Excepciones: `vender.py` (busca productos), `shell.py` (cuenta pedidos por entregar) y `login.py` (inicia sesión) importan un model directamente.

## La ventana (`ui/`)

- `shell.py`: la carcasa. Muestra el login y, al entrar, el menú lateral con las secciones. Construye cada sección una sola vez y la guarda, para que una venta a medias no se pierda al cambiar de sección. También maneja **todo el teclado**: Esc cierra el diálogo abierto, Ctrl+1…7 cambia de sección y el resto de las teclas va a la pantalla activa. Pone el candado de admin y el contador de pedidos web.
- `componentes.py`: piezas comunes: `aviso` (mensajes abajo), `boton_accion` (botón con su atajo), `confirmar`, `aviso_pdf` y `celda_editable` (la celda de cantidad que se aplica con Enter).
- `tema.py`: colores. Verde = cobrar, rojo = borrar/anular, ámbar = pendiente.

## Las secciones (`views/`)

| Sección | Archivo | Lógica que usa |
|---|---|---|
| Vender | `vender.py` | `ventasController`, `esperaController` |
| Pedidos web | `pedidosWeb.py` | `ventasController.entregar_pedido_web` |
| Facturas (consultar, editar, anular, reimprimir) | `facturas.py` | `facturasController`, `actualizarDocumentosController`, `actualizarDocumentosModel` |
| Inventario | `inventario.py` | `inventarioModel`, `utils/InformeExcel.py` |
| Compras | `comprar.py` | `comprasController` |
| Remisiones | `remision.py` | `remisionController` |
| Entradas (admin) | `entradas.py` | `entradasController` |
| Admin | `adminPanel.py` | `adminController` |

**Documentos en espera** (`controllers/esperaController.py`): con F4 se aparta la venta, compra o remisión actual y se empieza una nueva. Viven en memoria: si cierras sesión con alguno abierto, el POS te avisa antes.

## Dónde se mueve el dinero y el stock

Son las partes que hay que tocar con más cuidado:

1. **Una venta.** `vender.py` → `ventasController.confirmar_factura` → `ventasModel.guardar_factura`. Guarda la venta y descuenta el stock en una sola transacción; si no alcanza el stock, no se guarda nada. Después imprime el ticket o, si no hay impresora, ofrece el PDF. Una venta guardada **siempre** se cierra, aunque falle la impresión, para que no se pueda cobrar dos veces.
2. **Una compra.** `comprasModel.guardar_compra`: guarda la compra y **sube** el stock.
3. **Una remisión.** `remisionesModel.guardar_remision`: descuenta stock sin revisar si alcanza, así que el stock puede quedar negativo (igual que antes).
4. **Un pedido web.** `ventasController.entregar_pedido_web` → `ventasModel.entregar_pedido`. El pedido ya lo cobró la tienda y la tienda ya descontó el stock: el POS solo lo marca entregado y crea la venta con envío y cupón. **No vuelve a descontar stock.**
5. **Anular.** `borrar_factura`, `anular_compra`, `borrar_remision`: marcan el documento como ANULADA y **no devuelven el stock**. Las ventas de pedidos web no se pueden anular ni editar desde el POS.

## Cómo se conecta con tu Marketplace

Los dos usan la misma base, `tienda_db`, y el mismo stock (`producto.stock`, en unidad mínima). Las reglas están en `Marketplace/docs/PARA-EL-POS.md`. Resumen:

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
