"""Definiciones (JSON Schema) de las tools y dispatcher de ejecución."""

from __future__ import annotations

import json

from .clasificador import clasificar_mensaje
from .respuestas import generar_respuesta_llm

DEFINICIONES_TOOLS = [
    {
        "name": "clasificar_mensaje",
        "description": (
            "Clasifica un mensaje entrante de un viajero o prestador en una "
            "de las categorías: SOLICITUD_NUEVA, SEGUIMIENTO, PRESTADOR u "
            "OTRO. Devuelve categoría, confianza (0-1), resumen en una "
            "línea, señales detectadas y si requiere revisión humana. "
            "SIEMPRE debe ser la PRIMERA tool llamada para cada mensaje."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {
                    "type": "string",
                    "description": "El mensaje entrante completo, sin modificar.",
                }
            },
            "required": ["texto"],
            "additionalProperties": False,
        },
    },
    {
        "name": "buscar_caso",
        "description": (
            "Busca un caso existente por su número (formato COR-AAAA-XXXX). "
            "Llamala cuando la clasificación sea SEGUIMIENTO y el mensaje "
            "mencione un número de caso, ANTES de generar la respuesta. "
            "Nunca registres un caso nuevo para un SEGUIMIENTO."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "numero_caso": {
                    "type": "string",
                    "description": "Número de caso mencionado, ej: COR-2026-0892.",
                }
            },
            "required": ["numero_caso"],
            "additionalProperties": False,
        },
    },
    {
        "name": "registrar_caso",
        "description": (
            "Registra un caso NUEVO de asistencia y devuelve su número "
            "(COR-2026-XXXX). Llamala SOLO cuando la clasificación sea "
            "SOLICITUD_NUEVA, antes de generar la respuesta. No la uses "
            "para SEGUIMIENTO, PRESTADOR ni OTRO."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "resumen": {
                    "type": "string",
                    "description": "Resumen en una línea de la solicitud.",
                },
                "nombre": {
                    "type": "string",
                    "description": "Nombre del viajero si lo menciona.",
                },
                "ubicacion": {
                    "type": "string",
                    "description": "Ciudad/país donde está el viajero si lo menciona.",
                },
                "urgente": {
                    "type": "boolean",
                    "description": "True si describe una emergencia en curso.",
                },
            },
            "required": ["resumen"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generar_respuesta",
        "description": (
            "Genera la respuesta final (empática, en español, diferenciada "
            "por categoría) para el viajero o prestador. Debe ser la ÚLTIMA "
            "tool llamada. Pasale en 'datos' todo el contexto disponible: "
            "nombre, numero_caso (el registrado o el consultado), "
            "caso_encontrado y estado (si hubo buscar_caso), codigo_poliza, "
            "requiere_revision (de la clasificación) y en_otro_idioma si el "
            "mensaje no está en español."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "categoria": {
                    "type": "string",
                    "enum": ["SOLICITUD_NUEVA", "SEGUIMIENTO", "PRESTADOR", "OTRO"],
                },
                "datos": {
                    "type": "object",
                    "description": "Contexto para la respuesta.",
                    "properties": {
                        "nombre": {"type": "string"},
                        "numero_caso": {"type": "string"},
                        "caso_encontrado": {"type": "boolean"},
                        "estado": {"type": "string"},
                        "codigo_poliza": {"type": "string"},
                        "requiere_revision": {"type": "boolean"},
                        "en_otro_idioma": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
            },
            "required": ["categoria"],
            "additionalProperties": False,
        },
    },
]


def ejecutar_tool(
    nombre: str,
    entrada: dict,
    cliente,
    almacen,
    mensaje_original: str = "",
) -> tuple[str, bool, dict | None]:
    """Ejecuta la tool pedida por el modelo.

    Devuelve (resultado_serializado, es_error, meta). Los errores se devuelven
    como tool_result con is_error=True para que el modelo pueda recuperarse.
    `mensaje_original` se inyecta server-side en generar_respuesta: el modelo
    orquestador no lo re-transcribe (menos superficie de inyección y de
    paráfrasis con pérdida).
    """
    try:
        if nombre == "clasificar_mensaje":
            resultado = clasificar_mensaje(entrada.get("texto", ""), cliente)
        elif nombre == "buscar_caso":
            resultado = almacen.buscar_caso(entrada.get("numero_caso", ""))
        elif nombre == "registrar_caso":
            resultado = almacen.registrar_caso(dict(entrada))
        elif nombre == "generar_respuesta":
            generada = generar_respuesta_llm(
                entrada.get("categoria", ""),
                entrada.get("datos") or {},
                mensaje_original,
                cliente,
            )
            meta = {
                "origen": generada.origen,
                "motivo_plantilla": generada.motivo_plantilla,
                "intentos_llm": generada.intentos_llm,
            }
            return generada.texto, False, meta  # texto plano, no JSON
        else:
            return f"Tool desconocida: {nombre}", True, None
        return json.dumps(resultado, ensure_ascii=False), False, None
    except Exception as exc:  # noqa: BLE001 — el modelo debe ver el error
        return f"Error ejecutando {nombre}: {type(exc).__name__}: {exc}", True, None
