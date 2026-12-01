# POS sin SENA, con permisos, caja y cotizaciones: propuesta

Fecha: 2026-11-30. Estado: propuesta con decisiones del usuario. Falta el diseño completo y el plan, que se hacen en una conversación nueva (brainstorming → diseño → writing-plans).

## Pedido del usuario (en sus palabras, resumido)

- Quitar todo lo relacionado con el SENA.
- Editar productos: solo el administrador. Remisiones: igual.
- Un POS con la seguridad necesaria para evitar fraude.
- Una búsqueda de productos nueva: misma tecla (F3), pero una ventana más intuitiva y agradable a la vista. Revisar y mejorar el sistema de búsqueda.
- Cierre de caja: saber lo que hay en caja por efectivo, transferencia o tarjeta.
- No vender un producto con stock 0. El administrador, o un rol al que el admin le dé ese permiso, puede habilitar esa venta, y el stock queda en negativo.
- En Admin, dar y quitar permisos del sistema.
- Un módulo de cotizaciones para clientes.
- Los usuarios de la tienda web no entran al POS; solo los de facturación. Crear más de 3 usuarios con ese rol.
- Se le invitó a sumar ideas para mejorar y optimizar el sistema.

## Decisiones del usuario

1. Marca: un nombre y logo **configurables**. Por defecto, uno genérico ("Mi Negocio") con logo neutro, editables desde Admin o un archivo de configuración.
2. Caja: **turno por cajero**: apertura con una base en efectivo y cierre por turno. Puede haber varios turnos por día.
3. Seguridad extra: **todas las ideas propuestas** (lista abajo).
4. Se ejecuta en una **conversación nueva**.

## Bloques propuestos

1. Arreglar los bugs de la prueba en vivo del 2026-11-30, que están en el ledger de `.claude/worktrees/rediseno-pos/.superpowers/sdd/2026-11-27-rediseno-pos/progress.md`:
   - el contador de Pedidos web no se dibuja (`shell.py`, badge en `NavigationRailDestination`);
   - los atajos se quedan sin foco después de que la remisión abre su PDF;
   - la pestaña Usuarios de Admin sale vacía hasta apretar Recargar;
   - visual: encabezado de la tabla vacía de Entradas al medio, y encabezado viejo de Admin con "Cerrar panel".
2. Quitar el SENA:
   - 26 menciones en 11 archivos (main, ui/shell, ui/tema, views/login, views/adminPanel, utils/generarFactura, utils/metodoPago, utils/crearP_C, controllers/adminController, controllers/ventasController, models/facturasModel);
   - los assets `Logo_sena.*` y `SenaEmpresa.ico`;
   - el ticket y el PDF;
   - el verde del tema.
3. Permisos por usuario (pestaña "Permisos" en Admin). El admin tiene todo; un facturador, por defecto, vende, cotiza y cierra su caja. Sin el permiso, la acción pide la clave de un admin. Permisos:
   - vender sin stock;
   - editar productos y precios;
   - remisiones;
   - anular y editar facturas;
   - descuentos, con un tope por usuario;
   - entradas y compras;
   - ver los cierres de caja.
4. Vender sin stock: bloqueado por defecto. Con permiso, o con la clave de admin en el momento, se permite y el stock queda en negativo, en rojo en Inventario. Hoy `guardar_factura` exige `stock >= cantidad`, así que hay que permitir el caso autorizado sin perder la atomicidad.
5. Cierre de caja por turno:
   - al abrir, se registra la base en efectivo;
   - al cerrar, se muestran las ventas por método (efectivo, transferencia, Nequi, **tarjeta (método nuevo)**, mixto y crédito);
   - el cajero ingresa el efectivo contado (cierre **ciego**: no ve lo esperado hasta ingresar lo que contó) y el sistema muestra la diferencia;
   - sale un PDF del cierre.
6. Búsqueda de productos nueva (F3): un panel amplio con resultados mientras se escribe. Ignora tildes y mayúsculas, acepta varias palabras y busca por código o categoría. Cada resultado muestra stock (rojo si es 0), precio y presentaciones. Se maneja con flechas y Enter.
7. Cotizaciones: crear, guardar e imprimir un PDF con vigencia; convertir una cotización en venta.
8. Usuarios: crear al menos 4 usuarios de prueba con el rol facturador.
9. Seguridad extra:
   - una bitácora de acciones delicadas (anular, cambiar precio, descuento, vender sin stock, cambiar permisos, abrir o cerrar caja), visible en Admin;
   - motivo obligatorio al anular o vender sin stock;
   - cierre de caja ciego;
   - bloqueo tras 5 intentos fallidos de clave;
   - cierre de sesión por inactividad;
   - ninguna venta se borra; solo se anula.

## Restricciones

- No se tocan las tablas de la tienda web (`apartados`, `pedidos`, `carrito_items`, `cupones`, etc.). Las tablas nuevas son solo del POS (permisos, turnos de caja, cotizaciones, bitácora). Si una tabla compartida necesita una columna, se agrega con `ADD COLUMN` y admitiendo NULL (`Marketplace/docs/PARA-EL-POS.md`).
- La tabla `usuarios` es compartida con la tienda. Los permisos van en una tabla aparte del POS, no como columnas nuevas obligatorias.
- Se mantienen las reglas del rediseño: Graphify siempre, nada después de un commit puede lanzar, prueba en vivo con respaldo y restauración, y avisar al celular.

## Pendiente de la conversación nueva

Brainstorming corto para lo que falta definir:
- el formato del PDF de cierre y de cotización;
- la lista final de permisos;
- el tiempo de inactividad;
- si la bitácora se puede exportar.

Después: diseño completo, revisión del diseño por un agente, aprobación, plan, y ejecución con un revisor por tarea.

## Respuestas del brainstorming (2026-11-30, sesión pos-seguridad-caja)

1. PDF: el **cierre de caja** sale en ticket de 80 mm (térmica o PDF de ese ancho). La **cotización** sale en hoja carta con logo, datos del cliente, tabla y vigencia.
2. Inactividad: **10 minutos por defecto, configurable en Admin**. La venta a medias queda en espera y se avisa al volver a entrar.
3. Bitácora: se ve en Admin con filtros (fecha, usuario, tipo) y **se exporta a Excel** (mismo generador que Inventario).
4. Permisos: los 7 de la propuesta **más** vender a crédito (fiado), reimprimir facturas, ver costos y ganancias, y entregar pedidos web.

Hallazgo para el diseño: `venta` no guarda cuánto de un pago Mixto fue efectivo y cuánto transferencia (solo `dinero_recibido` y `cambio`). Para el cierre por método hace falta agregar columnas a `venta` (NULL permitido; es tabla solo del POS) y que `guardar_factura` las llene.

Siguiente paso: escribir el diseño completo en `docs/superpowers/specs/2026-11-30-pos-seguridad-caja-design.md`, pasarlo por el builder check y pedir aprobación. Después, writing-plans (primer bloque: los bugs de la prueba en vivo).
