"""Fixtures y dobles de prueba compartidos (sin tocar la API real)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from coris_agent.casos import AlmacenCasos


# ---------------------------------------------------------------- dobles ---
def bloque_texto(texto: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=texto)


def bloque_tool_use(nombre: str, entrada: dict, id_: str = "toolu_1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=id_, name=nombre, input=entrada)


def respuesta_api(contenido: list, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(content=contenido, stop_reason=stop_reason)


def respuesta_clasificacion_json(
    categoria: str = "SOLICITUD_NUEVA",
    confianza: float = 0.95,
    resumen: str = "Resumen de prueba",
) -> SimpleNamespace:
    texto = json.dumps(
        {"categoria": categoria, "confianza": confianza, "resumen": resumen}
    )
    return respuesta_api([bloque_texto(texto)])


class ClienteFalso:
    """Cliente Anthropic falso: devuelve un guion de respuestas en orden."""

    def __init__(self, guion: list):
        self._guion = list(guion)
        self.llamadas: list[dict] = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.llamadas.append(kwargs)
        if not self._guion:
            raise AssertionError("El guion del ClienteFalso se agotó.")
        return self._guion.pop(0)


# -------------------------------------------------------------- fixtures ---
@pytest.fixture
def almacen():
    """Almacén de casos en memoria pura (sin archivo)."""
    return AlmacenCasos(ruta_archivo=None)
