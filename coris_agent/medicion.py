"""Instrumentación de uso: tokens, llamadas y latencia por corrida.

`ClienteInstrumentado` envuelve cualquier cliente compatible con
`messages.create(...)` y acumula métricas de TODAS las llamadas que pasan por
él (orquestador, clasificador y redactor comparten el mismo cliente, así que
la contabilidad es completa sin tocar ningún otro módulo).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from types import SimpleNamespace


@dataclass
class Metricas:
    llamadas_api: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    segundos: float = 0.0

    def copia(self) -> "Metricas":
        return Metricas(
            self.llamadas_api, self.input_tokens, self.output_tokens, self.segundos
        )

    def delta_desde(self, previa: "Metricas") -> "Metricas":
        """Métricas acumuladas desde una copia anterior (para medir por mensaje)."""
        return Metricas(
            llamadas_api=self.llamadas_api - previa.llamadas_api,
            input_tokens=self.input_tokens - previa.input_tokens,
            output_tokens=self.output_tokens - previa.output_tokens,
            segundos=round(self.segundos - previa.segundos, 2),
        )

    def resumen(self) -> str:
        return (
            f"{self.llamadas_api} llamadas API | "
            f"{self.input_tokens} tokens in / {self.output_tokens} tokens out | "
            f"{self.segundos:.1f}s"
        )


class ClienteInstrumentado:
    """Proxy transparente sobre un cliente Anthropic que mide cada llamada."""

    def __init__(self, cliente):
        self._cliente = cliente
        self.metricas = Metricas()
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        inicio = time.monotonic()
        try:
            respuesta = self._cliente.messages.create(**kwargs)
        finally:
            self.metricas.segundos += time.monotonic() - inicio
            self.metricas.llamadas_api += 1
        uso = getattr(respuesta, "usage", None)
        if uso is not None:
            self.metricas.input_tokens += getattr(uso, "input_tokens", 0) or 0
            self.metricas.output_tokens += getattr(uso, "output_tokens", 0) or 0
        return respuesta
