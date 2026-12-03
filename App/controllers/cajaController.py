"""Caja por turno: cuánto efectivo entró de cada venta y el resumen para el cierre."""

from datetime import date

from models import bitacoraModel, cajaModel
from utils.roles import es_administrador

METODOS_TRANSFERENCIA = ("Transferencia", "Nequi", "Tarjeta")


def pagos(pago: dict, total: float) -> tuple[float, float]:
    """(efectivo, transferencia) que la venta suma a la caja. Efectivo y Mixto: el cambio sale del efectivo."""
    metodo = pago["metodo_pago"]
    if metodo in ("Efectivo", "Mixto"):
        return (float(pago.get("efectivo") or 0) - float(pago.get("cambio") or 0),
                float(pago.get("transferencia") or 0))
    if metodo in METODOS_TRANSFERENCIA:
        return 0, total
    return 0, 0  # Crédito


def _plata(valor) -> float:
    return float(valor or 0)


def resumen(turno: dict, ventas: list[dict], devoluciones: list[dict]) -> dict:
    """Función pura: las cuentas del turno. Solo las ACTIVAS suman; los pedidos web van aparte del mostrador."""
    # Una venta anulada en OTRO turno sigue contando aquí: su plata entró a esta caja y la devolución
    # sale de la caja de quien anuló (devoluciones_en_turno).
    def cuenta(v):
        otro = v.get("anulada_en_turno")
        return v["estado"] == "ACTIVA" or (otro is not None and otro != turno.get("id_turno"))
    activas = [v for v in ventas if cuenta(v)]
    mostrador = [v for v in activas if not v.get("id_apartado")]
    web = [v for v in activas if v.get("id_apartado")]
    anuladas = [v for v in ventas if not cuenta(v)]

    por_metodo = {}
    for v in mostrador:
        fila = por_metodo.setdefault(v["metodo_pago"], {"cantidad": 0, "total": 0.0})
        fila["cantidad"] += 1
        fila["total"] += _plata(v["total"])
    mixtas = [v for v in mostrador if v["metodo_pago"] == "Mixto"]

    efectivo_devuelto = sum(_plata(d["pago_efectivo"]) for d in devoluciones)
    base = _plata(turno["base_efectivo"])
    return {
        "base": base,
        "por_metodo": por_metodo,
        "mixto_efectivo": sum(_plata(v["pago_efectivo"]) for v in mixtas),
        "mixto_transferencia": sum(_plata(v["pago_transferencia"]) for v in mixtas),
        "anuladas": {"cantidad": len(anuladas), "total": sum(_plata(v["total"]) for v in anuladas)},
        "web": {"cantidad": len(web), "total": sum(_plata(v["total"]) for v in web),
                "efectivo": sum(_plata(v["pago_efectivo"]) for v in web)},
        "devoluciones": {"cantidad": len(devoluciones), "efectivo": efectivo_devuelto},
        "esperado_efectivo": base + sum(_plata(v["pago_efectivo"]) for v in activas) - efectivo_devuelto,
    }


def cerrar_turno(usuario: dict, turno: dict, contado: float | None, forzado_por: dict | None = None) -> dict:
    """Cierra el turno y deja la bitácora. contado None = forzado sin conteo. Devuelve el resumen con
    `contado` y `diferencia`. Lanza si no se pudo guardar; la bitácora va después y no lanza.
    PermissionError si `forzado_por` no es administrador."""
    if forzado_por is not None and not es_administrador(forzado_por.get("rol")):
        raise PermissionError("Solo un administrador puede forzar el cierre")
    r = resumen(turno, cajaModel.ventas_del_turno(turno["id_turno"]),
                cajaModel.devoluciones_en_turno(turno["id_turno"]))
    r["contado"] = contado
    r["diferencia"] = None if contado is None else contado - r["esperado_efectivo"]
    quien = forzado_por or usuario
    cajaModel.cerrar(turno["id_turno"], contado, r["esperado_efectivo"], r, quien.get("id_usuario"))
    detalle = (f"Turno #{turno['id_turno']}" + (f" del usuario {turno['id_usuario']}" if forzado_por else "") + f": esperado ${r['esperado_efectivo']:,.0f}, "
               + ("sin conteo" if contado is None else f"contado ${contado:,.0f}, diferencia ${r['diferencia']:,.0f}"))
    bitacoraModel.registrar(quien.get("id_usuario"), "forzar_cierre" if forzado_por else "cerrar_caja", detalle)
    return r


def puede_cobrar(usuario: dict) -> tuple[bool, str | None]:
    turno = cajaModel.turno_abierto(usuario.get("id_usuario"))
    if not turno:
        return False, "Abre la caja para cobrar"
    if turno["apertura"].date() < date.today():
        return False, f"Tienes una caja abierta desde el {turno['apertura']:%d/%m}; ciérrala para seguir"
    return True, None
