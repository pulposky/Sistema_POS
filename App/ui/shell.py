"""Carcasa del POS: una sola ventana con login, menú lateral y un teclado central."""

import asyncio
import inspect
from datetime import datetime, timedelta
from dataclasses import dataclass, replace
from typing import Callable

import flet as ft

from models import permisosModel
from models.ventasModel import contar_pedidos_por_entregar
from ui.componentes import aviso, confirmar
from ui.tema import crear_tema
from utils.permisos import SECCION_PERMISO, tiene
from utils.marca import logo_ui
from utils.roles import es_administrador, es_facturador


@dataclass
class Seccion:
    contenido: ft.Control
    al_teclado: Callable[[ft.KeyboardEvent], bool] | None = None
    al_mostrar: Callable[[], None] | None = None
    puede_salir: Callable[[], str | None] | None = None
    # Recibe lo que otra sección le manda con ir_a(clave, carga=...) (p. ej. una cotización en Vender)
    al_recibir: Callable[[object], None] | None = None


@dataclass
class Contexto:
    pagina: object
    usuario: dict
    ir_a: Callable[..., None]
    pedir_admin: Callable[[Callable[[dict], None]], None]
    admin: dict | None = None  # administrador que desbloqueó la sección (si hubo candado)
    # Recuenta los pedidos web por entregar y actualiza el contador del menú
    actualizar_pedidos: Callable[[], None] = lambda: None
    # Devuelve el teclado a la sección activa (tras abrir un PDF en otra ventana)
    reenfocar: Callable[[], None] = lambda: None
    # exigir(permiso, al_autorizar(admin|None, motivo|None), motivo=False, accion=None, detalle="", extra=None):
    # la llena el Shell; sin permiso pide la clave de un admin
    exigir: Callable[..., None] = lambda *a, **k: None


# (clave, texto, icono, solo_admin)
ITEMS_MENU = [
    ("vender", "Vender", ft.Icons.POINT_OF_SALE, False),
    ("cotizaciones", "Cotizaciones", ft.Icons.REQUEST_QUOTE, False),
    ("caja", "Caja", ft.Icons.ACCOUNT_BALANCE_WALLET, False),
    ("pedidos_web", "Pedidos web", ft.Icons.SHOPPING_BAG, False),
    ("facturas", "Facturas", ft.Icons.RECEIPT_LONG, False),
    ("inventario", "Inventario", ft.Icons.INVENTORY_2, False),
    ("compras", "Compras", ft.Icons.SHOPPING_CART, False),
    ("remisiones", "Remisiones", ft.Icons.LOCAL_SHIPPING, False),
    ("entradas", "Entradas", ft.Icons.MOVE_TO_INBOX, True),
    ("admin", "Admin", ft.Icons.ADMIN_PANEL_SETTINGS, True),
    ("soporte", "Soporte", ft.Icons.HELP_OUTLINE, False),
    ("salir", "Salir", ft.Icons.LOGOUT, False),
]
_TEXTOS = {clave: texto for clave, texto, _, _ in ITEMS_MENU}
# Claves que exigen administrador
SOLO_ADMIN = {clave for clave, _, _, solo_admin in ITEMS_MENU if solo_admin}


def _bloqueado(usuario: dict, clave: str) -> bool:
    """True si abrir la sección pide clave de admin (solo admin, o permiso que el usuario no tiene)."""
    if clave == "admin":
        return not es_administrador(usuario.get("rol"))
    return clave in SECCION_PERMISO and not tiene(usuario, SECCION_PERMISO[clave])


def items_visibles(usuario: dict) -> list[tuple[str, bool]]:
    """Ítems del menú para el usuario; los que no puede abrir llevan candado."""
    rol = usuario.get("rol")
    if not (es_administrador(rol) or es_facturador(rol)):
        raise PermissionError(f"rol sin acceso al POS: {rol}")
    return [(clave, _bloqueado(usuario, clave)) for clave, *_ in ITEMS_MENU]


class Shell:
    def __init__(self, pagina):
        self.pagina = pagina
        self.usuario = None
        self._fabricas = {}
        self._secciones = {}
        self._activa = None
        self._clave_activa = None
        self._contadores = {}
        self._contar = contar_pedidos_por_entregar
        self._claves_falladas = 0  # no se reinicia al cerrar el diálogo: solo al acertar o al vencer el bloqueo
        self._clave_bloqueada_hasta = None  # tras 5 claves de admin falladas: no se vuelve a pedir hasta esa hora
        self._sesion = 0  # cambia al entrar y al salir: corta el recuento periódico de la sesión anterior
        pagina.window.maximized = True
        pagina.theme = crear_tema()
        pagina.on_keyboard_event = self._teclado
        pagina.window.on_event = self._al_evento_ventana

    # ---------- API ----------
    def registrar(self, clave, fabrica: Callable[[Contexto], Seccion]):
        self._fabricas[clave] = fabrica

    def mostrar_login(self):
        from views.login import login_view
        self.usuario = None
        self._sesion += 1
        self._clave_activa = None
        self._secciones.clear()
        self._contadores.clear()
        self._activa = login_view(self.pagina, self.entrar)
        self.pagina.on_keyboard_event = self._teclado
        self.pagina.clean()
        self.pagina.add(ft.Container(self._activa.contenido, alignment=ft.Alignment.CENTER, expand=True))
        self.pagina.update()

    def entrar(self, usuario: dict, clave="vender"):
        """Al iniciar sesión: arma la ventana con menú y abre Vender (u otra sección)."""
        if not (es_administrador(usuario.get("rol")) or es_facturador(usuario.get("rol"))):
            aviso(self.pagina, "Este usuario no tiene acceso al sistema.", "error")
            return
        usuario["permisos"] = {}  # el administrador no los necesita; si falla la carga, el facturador solo vende
        if not es_administrador(usuario.get("rol")):
            try:
                usuario["permisos"] = permisosModel.cargar(usuario.get("id_usuario"))
            except Exception as err:
                print(f"Error al cargar los permisos: {err}")
        self._visibles = items_visibles(usuario)
        self.usuario = usuario
        self._ctx = Contexto(self.pagina, usuario, self.ir_a, self.pedir_admin,
                             actualizar_pedidos=self.actualizar_pedidos, reenfocar=self.reenfocar,
                             exigir=self.exigir)
        self.montar()
        self.actualizar_pedidos()
        self._vigilar_pedidos()
        self.ir_a(clave)

    def ir_a(self, clave, **kw):
        carga = kw.pop("carga", None)  # va solo a la sección que se abre; nada queda guardado en la carcasa
        if clave == "salir":
            self.salir()
            return
        if clave == "soporte":  # no es una sección: abre un diálogo
            from ui.soporte import abrir_soporte
            abrir_soporte(self.pagina)
            self._pintar()
            return
        if _bloqueado(self.usuario, clave) and "admin" not in kw:
            self.exigir(SECCION_PERMISO.get(clave, "admin"), lambda admin, _: self.ir_a(clave, admin=admin, carga=carga),
                        accion="abrir_seccion", detalle=clave)
            return
        if clave not in self._fabricas:
            aviso(self.pagina, f"{_TEXTOS.get(clave, clave)}: próximamente", "info")
            self._pintar()
            return
        if clave not in self._secciones:
            ctx = replace(self._ctx, admin=kw["admin"]) if kw.get("admin") else self._ctx
            self._secciones[clave] = self._fabricas[clave](ctx)
        self._clave_activa = clave
        self._activa = self._secciones[clave]
        self._pintar()
        if self._activa.al_mostrar:
            self._activa.al_mostrar()
        if carga is not None and self._activa.al_recibir:
            self._activa.al_recibir(carga)

    def reenfocar(self):
        """Reengancha el teclado: tras abrir un PDF en otra ventana Flet deja de enviar atajos."""
        self.pagina.on_keyboard_event = self._teclado
        self.pagina.update()

    def _al_evento_ventana(self, e):
        if e.type == ft.WindowEventType.FOCUS:
            self.reenfocar()

    def poner_contador(self, clave, n: int | None):
        self._contadores[clave] = n
        if self.usuario:
            self._pintar()

    def actualizar_pedidos(self):
        """Recuenta los pedidos web por entregar (None, sin insignia, si la base falla)."""
        self.poner_contador("pedidos_web", self._contar())

    def _vigilar_pedidos(self):
        """Recuenta cada 60 s mientras siga esta sesión; al salir o entrar otro usuario la tarea termina."""
        self._sesion += 1
        sesion = self._sesion

        async def vigilar():
            while True:
                await asyncio.sleep(60)
                if self.usuario is None or self._sesion != sesion:
                    return
                try:  # un fallo de un recuento no debe matar el bucle
                    n = await asyncio.to_thread(self._contar)  # la base no congela la ventana
                    if self.usuario is not None and self._sesion == sesion:
                        self.poner_contador("pedidos_web", n)
                except Exception as err:
                    print(f"Error al actualizar el contador de pedidos: {err}")

        self.pagina.run_task(vigilar)

    def pedir_admin(self, al_autorizar: Callable[[dict], None]):
        from utils.solicitarAdmin import solicitar_password_admin

        hasta = self._clave_bloqueada_hasta
        if hasta and datetime.now() < hasta:
            aviso(self.pagina, f"Demasiados intentos; espera hasta {hasta:%H:%M}", "error")
            self._pintar()
            return
        if hasta:  # el bloqueo ya venció
            self._clave_bloqueada_hasta, self._claves_falladas = None, 0

        def respuesta(admin):
            if admin:
                self._claves_falladas = 0
                al_autorizar(admin)
            else:
                self._pintar()  # el riel vuelve a marcar la sección actual

        def bloquear():
            self._clave_bloqueada_hasta = datetime.now() + timedelta(minutes=5)

        def fallar(total):
            self._claves_falladas = total

        self._mostrar(solicitar_password_admin(self.pagina, respuesta, (self.usuario or {}).get("id_usuario"), bloquear,
                                               self._claves_falladas, fallar))

    def _mostrar(self, dialogo):
        self.pagina.overlay.append(dialogo)
        dialogo.open = True
        self.pagina.update()

    def exigir(self, permiso: str, al_autorizar: Callable[[dict | None, str | None], None], motivo: bool = False,
               accion: str | None = None, detalle: str = "", extra: ft.Control | None = None):
        """Con permiso (o admin) sigue sin clave; si no, pide la de un admin. Con motivo=True pide el motivo.
        Si se cancela no llama a nada. `accion` escribe la bitácora solo cuando autorizó un admin."""
        from models import bitacoraModel
        from utils.autorizar import pedir_motivo
        usuario = self.usuario

        def terminar(admin, texto):
            if admin and accion:
                bitacoraModel.registrar(usuario.get("id_usuario"), accion, detalle,
                                        id_autoriza=admin.get("id_usuario"), motivo=texto)
            al_autorizar(admin, texto)

        def con_motivo(admin):
            if not motivo:
                terminar(admin, None)
                return
            self._mostrar(pedir_motivo(self.pagina, "Motivo", lambda t: terminar(admin, t) if t else self._pintar(), extra))

        if tiene(usuario, permiso):
            con_motivo(None)
        else:
            self.pedir_admin(con_motivo)

    def salir(self):
        avisos = [t for s in self._secciones.values() if s.puede_salir and (t := s.puede_salir())]

        def cerrar(si=True):
            if si:
                self.mostrar_login()
            else:
                self._pintar()

        if avisos:
            confirmar(self.pagina, "\n".join(avisos) + "\n¿Salir igual?", cerrar)
        else:
            cerrar()

    # ---------- Ventana ----------
    def montar(self):
        """(Re)arma el menú y el área de contenido."""
        self.pagina.window.maximized = True
        self.pagina.on_keyboard_event = self._teclado
        self.pagina.horizontal_alignment = ft.CrossAxisAlignment.START
        self.pagina.vertical_alignment = ft.MainAxisAlignment.START
        self._rail = ft.NavigationRail(on_change=self._al_elegir, label_type=ft.NavigationRailLabelType.ALL,
                                       leading=ft.Image(src=logo_ui(), width=72))
        self._titulo = ft.Text(size=18, weight=ft.FontWeight.BOLD)
        self._area = ft.Container(expand=True)
        self.pagina.clean()
        self.pagina.add(ft.Row([self._rail, ft.VerticalDivider(width=1),
                                ft.Column([self._titulo, self._area], expand=True)], expand=True))
        if self._activa and self._clave_activa:
            self._pintar()

    def _pintar(self):
        iconos = {clave: icono for clave, _, icono, _ in ITEMS_MENU}
        self._rail.destinations = [
            ft.NavigationRailDestination(
                # Flet 1.1.4 no dibuja badge en el destino: va en el icono
                icon=ft.Icon(ft.Icons.LOCK if bloqueado else iconos[clave],
                             badge=(ft.Badge(label=str(self._contadores[clave]), bgcolor=ft.Colors.AMBER_700,
                                             text_color=ft.Colors.BLACK)
                                    if self._contadores.get(clave) else None)),
                label=_TEXTOS[clave],
            )
            for clave, bloqueado in self._visibles
        ]
        claves = [c for c, _ in self._visibles]
        self._rail.selected_index = claves.index(self._clave_activa) if self._clave_activa in claves else None
        if self._activa:
            self._area.content = self._activa.contenido
            self._titulo.value = f"{_TEXTOS.get(self._clave_activa, '')} · {self.usuario.get('nombre', '')}"
        self.pagina.update()

    def _al_elegir(self, e):
        self.ir_a(self._visibles[e.control.selected_index][0])

    # ---------- Teclado ----------
    def _dialogo_abierto(self):
        """El diálogo abierto que está encima: los de show_dialog y los del overlay (no avisos)."""
        pila = getattr(getattr(self.pagina, "_dialogs", None), "controls", [])
        for control in list(reversed(pila)) + list(reversed(self.pagina.overlay)):
            if isinstance(control, ft.DialogControl) and not isinstance(control, ft.SnackBar) and control.open:
                return control
        return None

    def _cerrar_dialogo(self, dialogo):
        if dialogo in getattr(getattr(self.pagina, "_dialogs", None), "controls", []):
            self.pagina.pop_dialog()  # los de show_dialog se cierran por la pila de la página
        else:
            dialogo.open = False
            self.pagina.update()

    def _teclado(self, e):
        dialogo = self._dialogo_abierto()
        if dialogo:
            # Un diálogo con su propio teclado (Enter, flechas, cancelar con Esc) lo recibe todo
            propio = getattr(dialogo, "al_teclado", None)
            if propio:
                self._ejecutar(propio, e)
            elif e.key == "Escape":
                self._cerrar_dialogo(dialogo)
            return
        # Ctrl+1..9; AltGr llega como ctrl+alt y no debe cambiar de sección al escribir @, # o |
        if self.usuario and e.ctrl and not e.alt and not e.shift and len(e.key) == 1 and e.key in "123456789":
            indice = int(e.key) - 1
            if indice < len(self._visibles):
                clave = self._visibles[indice][0]
                if clave != self._clave_activa:
                    self.ir_a(clave)
            return
        if self._activa and self._activa.al_teclado:
            self._ejecutar(self._activa.al_teclado, e)

    def _ejecutar(self, manejador, e):
        """Llama al manejador; si es asíncrono lo lanza como tarea de la página."""
        resultado = manejador(e)
        if inspect.iscoroutine(resultado):
            async def esperar():
                await resultado
            self.pagina.run_task(esperar)
