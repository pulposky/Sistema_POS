"""Lógica de las cotizaciones: guardar desde el carrito, listar, volver a cargar en Vender, convertir y anular."""

from datetime import date, datetime, timedelta

from models import bitacoraModel, configModel, cotizacionesModel
from utils.permisos import tiene, tope_descuento


def _dias_vigencia() -> int:
    try:
        return int(configModel.obtener("dias_vigencia_cotizacion", "15"))
    except (TypeError, ValueError):
        return 15


def guardar(productos: list[dict], cliente: dict | None, usuario: dict, notas: str = "") -> int:
    """Guarda el carrito como cotización ABIERTA (no toca el stock). Devuelve su número."""
    if not productos:
        raise ValueError("No hay productos que cotizar")
    lineas = [{
        "id_producto": p.get("id_producto") or p.get("id"), "cantidad": float(p["cantidad"]),
        "factor": float(p.get("factor") or 1), "presentacion": p.get("unidad"), "precio": float(p["precio"]),
        "descuento": float(p.get("descuento") or 0), "subtotal": float(p["subtotal"]),
    } for p in productos]
    id_cotizacion = cotizacionesModel.guardar({
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "id_cliente": cliente["id_cliente"] if cliente else 0,  # 0 = consumidor final (el cliente 1 es una persona real)
        "id_usuario": usuario.get("id_usuario", 1),
        "total": sum(l["subtotal"] for l in lineas),
        "vigente_hasta": date.today() + timedelta(days=_dias_vigencia()),
        "notas": notas,
    }, lineas)
    # Ya está guardada: nada de aquí en adelante puede lanzar, o se guardaría dos veces
    try:
        tope = tope_descuento(usuario)
        for p in productos:
            if tope is not None and float(p.get("descuento") or 0) > tope:
                bitacoraModel.registrar(
                    usuario.get("id_usuario"), "descuento",
                    f"Cotización #{id_cotizacion}: {p.get('nombre')} al {float(p['descuento']):g}%",
                    id_autoriza=p.get("id_autoriza_descuento"))
    except Exception as err:
        print(f"Cotización {id_cotizacion} guardada; falló la bitácora: {err}")
    return id_cotizacion


def _vencida(c: dict) -> bool:
    return c["estado"] == "ABIERTA" and c["vigente_hasta"] < date.today()


def listar(estado: str | None, texto: str | None) -> list[dict]:
    return [dict(c, vencida=_vencida(c)) for c in cotizacionesModel.listar(estado, texto)]


def a_carrito(id_cotizacion) -> dict:
    """Líneas de una cotización ABIERTA listas para Vender, con las claves de `preparar_producto_venta`.
    Conserva precio, presentación, factor y descuento de la cotización; el stock es el de hoy.
    Un producto que ya no existe no se carga: queda en `omitidas`."""
    from controllers import ventasController as ventas
    cotizacion = cotizacionesModel.obtener(id_cotizacion)
    if not cotizacion:
        raise ValueError("La cotización no existe")
    if cotizacion["estado"] != "ABIERTA":
        raise ValueError(f"La cotización está {cotizacion['estado'].lower()}")
    productos, omitidas = [], []
    for d in cotizacion["lineas"]:
        producto = cotizacionesModel.producto_actual(d["id_producto"])
        if not producto:  # un producto 'inactivo' sí se vende (el POS crea los nuevos así)
            omitidas.append(d.get("nombre") or f"producto {d['id_producto']}")
            continue
        factor, precio, descuento = int(d["factor"]), float(d["precio"]), float(d["descuento"])
        linea = ventas.preparar_producto_venta(dict(producto, cantidad=float(d["cantidad"])))
        linea.update(
            id=linea["id_producto"], factor=factor, precio=precio, precio_original=precio,
            precio_unidad=precio / factor, precio_original_unidad=precio / factor, es_oferta=False,
            descuento_oferta=0, unidad=d.get("presentacion") or linea.get("unidad"),
            presentaciones=ventas.armar_presentaciones(
                producto.get("unidad") or "UND", ventas.obtener_presentaciones(linea["id_producto"])),
            descuento_autorizado=descuento, origen_cotizacion=cotizacion["id_cotizacion"])
        if not any(o["factor"] == factor for o in linea["presentaciones"]):  # presentación que ya no existe
            linea["presentaciones"].append({"nombre": linea["unidad"], "factor": factor})
        productos.append(ventas.actualizar_descuento_producto(linea, descuento))
    return {"id_cotizacion": cotizacion["id_cotizacion"], "productos": productos, "omitidas": omitidas, "cliente": cotizacion["cliente"],
            "vencida": _vencida(cotizacion), "vigente_hasta": cotizacion["vigente_hasta"]}


def no_abiertas(productos: list[dict]) -> list[tuple]:
    """(id, estado) de las cotizaciones de origen de estas líneas que otro equipo ya convirtió o anuló."""
    ids = {l["origen_cotizacion"] for l in productos if l.get("origen_cotizacion")}
    cerradas = []
    for i in sorted(ids):
        c = cotizacionesModel.obtener(i)
        if not c or c["estado"] != "ABIERTA":
            cerradas.append((i, c["estado"].lower() if c else "borrada"))
    return cerradas


def marcar_convertida(id_cotizacion, id_venta, id_usuario=None) -> None:
    """Solo una ABIERTA pasa a CONVERTIDA; si ya no lo está no hace nada."""
    if cotizacionesModel.marcar_convertida(id_cotizacion, id_venta):
        bitacoraModel.registrar(id_usuario, "cotizacion_convertida", f"Cotización #{id_cotizacion} -> venta #{id_venta}")


def anular(id_cotizacion, usuario: dict, autoriza: dict | None) -> None:
    """Anula una cotización ABIERTA; exige el permiso anular_editar o un administrador que autorice."""
    if not (autoriza or tiene(usuario, "anular_editar")):
        raise PermissionError("Anular una cotización requiere el permiso anular_editar")
    if not cotizacionesModel.anular(id_cotizacion):
        raise ValueError("Solo se puede anular una cotización abierta")
    bitacoraModel.registrar(usuario.get("id_usuario"), "cotizacion_anulada", f"Cotización #{id_cotizacion}",
                            id_autoriza=autoriza.get("id_usuario") if autoriza else None)
