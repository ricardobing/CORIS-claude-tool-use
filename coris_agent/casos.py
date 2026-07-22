"""Tools `registrar_caso` y `buscar_caso`: almacén simulado de casos.

Dict en memoria con persistencia opcional a un archivo JSON (simulación
pedida por el enunciado; explícitamente NO es una base de datos real).
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from . import config

# Casos semilla: el primero es el que consulta el mensaje oficial 2 del
# enunciado; los otros dos dan cobertura realista a buscar_caso (estados
# distintos) para que el flujo de SEGUIMIENTO no caiga casi siempre en
# "no encontrado" durante pruebas manuales.
CASOS_SEMILLA = [
    {
        "numero_caso": "COR-2026-0892",
        "estado": "en_proceso",
        "descripcion": "Asistencia médica en el exterior; médico en asignación.",
        "fecha_apertura": "2026-07-14T10:30:00+00:00",
        "datos": {"canal": "telefono"},
    },
    {
        "numero_caso": "COR-2026-0341",
        "estado": "autorizado",
        "descripcion": (
            "Internación autorizada en clínica de Bogotá; pendiente de "
            "facturación del prestador."
        ),
        "fecha_apertura": "2026-07-02T08:15:00+00:00",
        "datos": {"canal": "email", "pais": "Colombia"},
    },
    {
        "numero_caso": "COR-2026-1207",
        "estado": "cerrado",
        "descripcion": (
            "Consulta ambulatoria en Santiago de Chile resuelta; caso cerrado."
        ),
        "fecha_apertura": "2026-06-20T16:40:00+00:00",
        "datos": {"canal": "whatsapp", "pais": "Chile"},
    },
]

# Compatibilidad retro con tests/documentación previos.
CASO_SEMILLA = CASOS_SEMILLA[0]


class AlmacenCasos:
    """Almacén de casos con IDs formato COR-2026-XXXX."""

    def __init__(self, ruta_archivo: str | None = config.ARCHIVO_CASOS):
        self._ruta = Path(ruta_archivo) if ruta_archivo else None
        self._casos: dict[str, dict] = {}
        self._cargar()
        # Garantizar las semillas incluso con archivo preexistente.
        for semilla in CASOS_SEMILLA:
            self._casos.setdefault(semilla["numero_caso"], dict(semilla))

    # -- persistencia -----------------------------------------------------
    def _cargar(self) -> None:
        if self._ruta and self._ruta.exists():
            try:
                self._casos = json.loads(self._ruta.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                # Archivo corrupto: se ignora y se arranca limpio (simulación).
                self._casos = {}

    def _guardar(self) -> None:
        if self._ruta:
            self._ruta.write_text(
                json.dumps(self._casos, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    # -- API de las tools -------------------------------------------------
    def _nuevo_numero(self) -> str:
        for _ in range(10_000):
            numero = f"{config.PREFIJO_CASO}-{random.randint(0, 9999):04d}"
            if numero not in self._casos:
                return numero
        raise RuntimeError("Espacio de IDs de caso agotado.")

    def registrar_caso(self, datos: dict) -> dict:
        """Crea un caso nuevo y devuelve el registro completo."""
        numero = self._nuevo_numero()
        caso = {
            "numero_caso": numero,
            "estado": "abierto",
            "descripcion": str(datos.get("resumen") or datos.get("descripcion") or ""),
            "fecha_apertura": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "datos": {
                k: v
                for k, v in datos.items()
                if k not in {"resumen", "descripcion"} and v is not None
            },
        }
        self._casos[numero] = caso
        self._guardar()
        return caso

    def buscar_caso(self, numero_caso: str) -> dict:
        """Busca un caso por número. Devuelve encontrado=False si no existe."""
        numero = (numero_caso or "").strip().upper()
        caso = self._casos.get(numero)
        if caso is None:
            return {"encontrado": False, "numero_caso": numero}
        return {"encontrado": True, **caso}
