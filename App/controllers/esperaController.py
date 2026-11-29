from typing import Callable


class DocumentosEnEspera:
    """Documento en pantalla y documentos apartados (F4) para atender a otro cliente."""

    def __init__(self, nuevo: Callable[[], dict]):
        self._nuevo = nuevo
        self._actual = nuevo()
        self._en_espera: list[dict] = []

    @property
    def actual(self) -> dict:
        return self._actual

    @property
    def en_espera(self) -> list[dict]:
        return self._en_espera

    def cuantos_en_espera(self) -> int:
        return len(self._en_espera)

    def _tiene_lineas(self, doc: dict) -> bool:
        return len(doc["productos"]) > 0

    def poner_en_espera(self) -> None:
        if not self._tiene_lineas(self._actual):
            return
        self._en_espera.append(self._actual)
        self._actual = self._nuevo()

    def retomar(self, indice: int) -> None:
        # Se intercambian en la misma posición para conservar el orden de inserción.
        doc = self._en_espera[indice]
        if self._tiene_lineas(self._actual):
            self._en_espera[indice] = self._actual
        else:
            del self._en_espera[indice]
        self._actual = doc

    def quitar(self, doc: dict) -> None:
        """Saca de la espera ese documento (por identidad, no por contenido)."""
        self._en_espera[:] = [d for d in self._en_espera if d is not doc]

    def terminar_actual(self) -> None:
        self._actual = self._nuevo()
