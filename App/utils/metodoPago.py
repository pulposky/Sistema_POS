"""Diálogo para elegir el método de pago de una venta o compra y calcular el cambio."""

import asyncio
import math
import traceback

import flet as ft

from ui.componentes import etiqueta, panel
from models import configModel
from ui.tema import (AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, COLOR_PENDIENTE, RADIO,
                     TINTA, TINTA_SUAVE)
from utils.montos import leer_monto

# (valor que se guarda, nombre, icono); la posición da la tecla: F1 a F6.
# Transferencia va en F2 porque F2 abre el diálogo: pulsarla dos veces no cambia el método inicial.
METODOS = [
    ("Efectivo", "Efectivo", ft.Icons.PAYMENTS),
    ("Transferencia", "Transferencia", ft.Icons.ACCOUNT_BALANCE),
    ("Nequi", "Nequi", ft.Icons.PHONE_ANDROID),
    ("Tarjeta", "Tarjeta", ft.Icons.CREDIT_CARD),
    ("Mixto", "Mixto", ft.Icons.CALL_SPLIT),
    ("Credito", "Crédito", ft.Icons.RECEIPT_LONG),
]
_ALTO_METODO = 52
_ALTO_PANEL = _ALTO_METODO * len(METODOS) + 8 * (len(METODOS) - 1)


def pagos_sugeridos(total) -> list[int]:
    """Hasta 5 montos mayores al total con los que suele pagar un cliente (billetes colombianos)."""
    billetes = (2000, 5000, 10000, 20000, 50000, 100000)
    montos = {math.ceil(total / b) * b for b in billetes if b > 2000 or total < 2000}
    return sorted(m for m in montos if m > total)[:5]


def metodo_pago_view(pagina: ft.Page, total, callback, exigir=None):
    """
    Crea el diálogo de selección de método de pago.

    Parámetros:
        pagina (ft.Page): Página de Flet donde se mostrará el diálogo.
        total (float): Monto total de la venta a pagar.
        callback (callable): Función que recibe un diccionario con la
            información del pago al confirmar. El diccionario contiene:
            - metodo_pago (str): "Transferencia", "Nequi", "Tarjeta", "Efectivo", "Mixto" o "Credito".
              Nequi y Tarjeta se cobran como Transferencia (el total completo en `transferencia`).
            - dinero_recibido (float): Suma de efectivo + transferencia.
            - efectivo (float): Monto en efectivo.
            - transferencia (float): Monto por transferencia.
            - cambio (float): Cambio a devolver (positivo si se dio de más).
            - notas (str): Notas adicionales (banco, comprobante, etc.).
            - id_autoriza (int | None): solo en Crédito, el administrador que lo autorizó.
        exigir (callable | None): `ctx.exigir`. Con él, el Crédito pide el permiso `credito`
            (o la clave de un administrador) antes de entregar el callback.

    Retorna:
        ft.AlertDialog: Componente de diálogo listo para mostrarse.
    """
    dialogo_cerrado = False
    cancelar_enfocado = False
    metodo_actual = str(configModel.obtener("metodo_pago_inicial", "Transferencia"))  # Admin > Negocio
    if metodo_actual not in [m[0] for m in METODOS]:
        metodo_actual = "Transferencia"

    # ---------------- CÁLCULO ----------------

    def leer(campo) -> float | None:
        """Monto del campo (vacío es 0); None si no es un número o es negativo."""
        if not (campo.value or "").strip():
            return 0
        monto = leer_monto(campo.value)
        return monto if monto is not None and monto >= 0 else None

    def montos():
        """(efectivo, transferencia) que se cobran con el método actual; None en el que no es válido."""
        if metodo_actual == "Credito":
            return 0, 0
        if metodo_actual in ("Transferencia", "Nequi", "Tarjeta"):
            return 0, total
        return leer(campo_efectivo), leer(campo_transferencia) if metodo_actual == "Mixto" else 0

    def problema() -> str | None:
        """Por qué no se puede confirmar, o None."""
        efectivo, transferencia = montos()
        if efectivo is None or transferencia is None:
            return "Monto no válido"
        # Medio peso de margen: un total con centavos se paga con el valor que se ve
        if metodo_actual != "Credito" and total - efectivo - transferencia > 0.5:
            return "Falta dinero"
        # El cambio sale del efectivo: si la transferencia se pasa del total, la caja quedaría en negativo
        if metodo_actual == "Mixto" and transferencia - total > 0.5:
            return "Transferencia mayor al total"
        return None

    def pintar():
        """Pone todo el diálogo de acuerdo con el método y los montos (sin refrescar la ventana)."""
        for valor, (caja, icono, marca) in opciones.items():
            elegido = valor == metodo_actual
            caja.bgcolor = AZUL_SUAVE if elegido else ft.Colors.WHITE
            caja.border = ft.Border.all(1, AZUL if elegido else BORDE)
            icono.color = AZUL if elegido else TINTA_SUAVE
            marca.visible = elegido

        con_montos = metodo_actual in ("Efectivo", "Mixto")
        entrada.visible = con_montos
        informe.visible = not con_montos
        campo_transferencia.visible = metodo_actual == "Mixto"
        billetes.visible = metodo_actual == "Efectivo"

        credito = metodo_actual == "Credito"
        icono_informe.icon = ft.Icons.SCHEDULE if credito else ft.Icons.CHECK_CIRCLE
        icono_informe.color = COLOR_PENDIENTE if credito else COLOR_COBRAR
        titulo_informe.value = "Queda pendiente de pago" if credito else f"Pago completo con {metodo_actual}"
        detalle_informe.value = ("La deuda queda registrada en el sistema." if credito
                                 else "No hay que escribir el monto.")

        error = problema()
        if con_montos:
            efectivo, transferencia = montos()
            color = COLOR_BORRAR if error else COLOR_COBRAR
            icono_resultado.icon = ft.Icons.ERROR_OUTLINE if error else ft.Icons.CHECK_CIRCLE
            icono_resultado.color = texto_resultado.color = valor_resultado.color = color
            if error == "Monto no válido":
                texto_resultado.value, valor_resultado.value = error, "—"
            else:
                diferencia = efectivo + transferencia - total
                texto_resultado.value = ("Sobra en la transferencia" if error == "Transferencia mayor al total"
                                         else "Falta" if error else "Cambio")
                valor_resultado.value = f"${abs(diferencia) if error else max(diferencia, 0):,.0f}"
        boton_confirmar.disabled = error is not None
        boton_confirmar.icon = ft.Icons.BLOCK if error else ft.Icons.CHECK
        boton_confirmar.content = error or "Confirmar (Enter)"

    def recalcular(e=None):
        pintar()
        pagina.update()

    # ---------------- ACCIONES ----------------

    async def _enfocar(campo):
        await asyncio.sleep(0.05)  # el campo puede estar apareciendo
        if dialogo_cerrado or not campo.visible or not entrada.visible:
            return
        try:
            await campo.focus()
        except RuntimeError:
            pass  # el diálogo ya no está en la página

    def seleccionar(metodo):
        nonlocal metodo_actual
        metodo_actual = metodo
        recalcular()
        if metodo in ("Efectivo", "Mixto"):
            pagina.run_task(_enfocar, campo_efectivo if metodo == "Efectivo" else campo_transferencia)

    def recibir(monto):
        """Escribe el efectivo recibido desde un botón de billete."""
        campo_efectivo.value = f"{monto:,.0f}"
        recalcular()
        pagina.run_task(_enfocar, campo_efectivo)

    def confirmar(e=None):
        """Cierra el diálogo y luego entrega el pago al callback."""
        if dialogo_cerrado:  # Enter sobre el botón llega como tecla y como clic
            return
        if problema():
            recalcular()
            pagina.run_task(_enfocar, campo_efectivo)  # Enter le quitó el foco al campo
            return
        efectivo, transferencia = montos()
        credito = metodo_actual == "Credito"
        pago = {
            "metodo_pago":     metodo_actual,
            "dinero_recibido": efectivo + transferencia,
            "efectivo":        efectivo,
            "transferencia":   transferencia,
            "cambio":          0 if credito else max(efectivo + transferencia - total, 0),
            "notas":           (campo_notas.value or "").strip(),
        }
        cerrar_dialogo()

        def entregar(admin=None, _motivo=None):
            if credito:
                pago["id_autoriza"] = (admin or {}).get("id_usuario")
            try:
                callback(pago)
            except Exception as err:
                print(f"[metodo_pago] Error en callback {pago['metodo_pago']}: {err}")
                traceback.print_exc()

        if credito and exigir:
            exigir("credito", entregar)
        else:
            entregar()

    def cerrar_dialogo(e=None):
        nonlocal dialogo_cerrado
        if dialogo_cerrado:
            return
        dialogo_cerrado = True
        dialog.open = False
        pagina.update()

    async def teclado(e: ft.KeyboardEvent):
        """F1 a F6 eligen el método, F7 pone el efectivo exacto, Enter confirma y Escape cancela."""
        if e.key == "Escape":
            cerrar_dialogo()
        elif e.key in ("Enter", "Numpad Enter"):
            cerrar_dialogo() if cancelar_enfocado else confirmar()
        elif any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta")):
            return  # Alt+F4 no elige método
        elif e.key == "F7" and metodo_actual == "Efectivo":
            recibir(total)
        elif e.key in teclas:
            seleccionar(teclas[e.key])

    def foco_cancelar(enfocado):
        nonlocal cancelar_enfocado
        cancelar_enfocado = enfocado

    # ---------------- MÉTODOS ----------------

    # Sin `ink`: así no toman el foco y Enter siempre es confirmar
    teclas = {f"F{i}": valor for i, (valor, _, _) in enumerate(METODOS, 1)}
    opciones = {}  # valor: (caja, icono, marca de elegido)
    for tecla, (valor, nombre, imagen) in zip(teclas, METODOS):
        icono = ft.Icon(imagen, size=24)
        marca = ft.Icon(ft.Icons.CHECK_CIRCLE, size=18, color=AZUL)
        caja = ft.Container(
            ft.Row([icono, ft.Text(nombre, size=15, weight=ft.FontWeight.W_600, color=TINTA, expand=True),
                    marca, etiqueta(tecla)], spacing=8),
            height=_ALTO_METODO, padding=ft.Padding.symmetric(horizontal=12), border_radius=RADIO,
            on_click=lambda e, v=valor: seleccionar(v),
        )
        opciones[valor] = (caja, icono, marca)

    # ---------------- MONTOS ----------------

    estilo = dict(prefix=ft.Text("$"), hint_text="0", text_size=24, text_align=ft.TextAlign.RIGHT,
                  border_radius=RADIO, border_color=BORDE, focused_border_color=AZUL, on_change=recalcular)
    campo_transferencia = ft.TextField(label="Recibido por transferencia", width=392, **estilo)
    campo_efectivo = ft.TextField(label="Recibido en efectivo", width=392, **estilo)

    def boton_monto(texto, monto):
        return ft.Container(
            ft.Text(texto, size=15, weight=ft.FontWeight.W_600, color=AZUL), width=124, height=40,
            alignment=ft.Alignment.CENTER, border=ft.Border.all(1, BORDE), border_radius=RADIO,
            on_click=lambda e: recibir(monto),
        )

    billetes = ft.Row([boton_monto("Exacto (F7)", total)]
                      + [boton_monto(f"${m:,.0f}", m) for m in pagos_sugeridos(total)],
                      wrap=True, spacing=8, run_spacing=8)

    icono_resultado = ft.Icon(ft.Icons.CHECK_CIRCLE, size=24)
    texto_resultado = ft.Text(size=16, weight=ft.FontWeight.W_600, expand=True)
    valor_resultado = ft.Text(size=40, weight=ft.FontWeight.BOLD)
    entrada = ft.Column(
        [ft.Column([campo_transferencia, campo_efectivo, billetes], spacing=12, tight=True),
         ft.Row([icono_resultado, texto_resultado, valor_resultado], spacing=8)],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )

    icono_informe = ft.Icon(ft.Icons.CHECK_CIRCLE, size=48)
    titulo_informe = ft.Text(size=20, weight=ft.FontWeight.BOLD, color=TINTA, text_align=ft.TextAlign.CENTER)
    detalle_informe = ft.Text(size=14, color=TINTA_SUAVE, text_align=ft.TextAlign.CENTER)
    informe = ft.Container(
        ft.Column([icono_informe, titulo_informe, detalle_informe], spacing=8, tight=True,
                  horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        alignment=ft.Alignment.CENTER,
    )

    campo_notas = ft.TextField(
        label="Notas (opcional)", hint_text="Banco, comprobante, referencia", prefix_icon=ft.Icons.NOTES,
        height=48, text_size=14, border_radius=RADIO, border_color=BORDE, focused_border_color=AZUL,
    )

    # ---------------- DIÁLOGO ----------------

    boton_confirmar = ft.Button(
        "Confirmar (Enter)", icon=ft.Icons.CHECK, width=240, height=48, on_click=confirmar,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DISABLED: BORDE, ft.ControlState.DEFAULT: COLOR_COBRAR},
            color={ft.ControlState.DISABLED: TINTA_SUAVE, ft.ControlState.DEFAULT: ft.Colors.WHITE},
            icon_color={ft.ControlState.DISABLED: TINTA_SUAVE, ft.ControlState.DEFAULT: ft.Colors.WHITE},
            text_style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD),
            shape=ft.RoundedRectangleBorder(radius=RADIO),
        ),
    )
    dialog = ft.AlertDialog(
        modal=True,
        bgcolor=ft.Colors.WHITE,
        # En el título el total queda visible aunque el contenido tenga que desplazarse
        title=ft.Container(width=696, content=ft.Row([
            ft.Text("Método de pago", size=22, weight=ft.FontWeight.BOLD, color=TINTA, expand=True),
            ft.Column([ft.Text("Total a pagar", size=13, color=TINTA_SUAVE),
                       ft.Text(f"${total:,.0f}", size=40, weight=ft.FontWeight.BOLD, color=TINTA)],
                      spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END),
        ])),
        content=ft.Container(width=696, height=_ALTO_PANEL + 16 + 48, content=ft.Column([
            ft.Row([
                ft.Column([caja for caja, _, _ in opciones.values()], width=256, spacing=8),
                panel(ft.Stack([entrada, informe], fit=ft.StackFit.EXPAND), width=424, height=_ALTO_PANEL),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
            campo_notas,
        ], spacing=16, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
        actions=[
            ft.TextButton("Cancelar (Esc)", height=48, on_click=cerrar_dialogo,
                          on_focus=lambda e: foco_cancelar(True), on_blur=lambda e: foco_cancelar(False)),
            boton_confirmar,
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    pintar()

    # El teclado del diálogo lo enruta la carcasa (ui/shell.py)
    dialog.al_teclado = teclado
    return dialog
