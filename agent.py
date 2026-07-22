"""Agente de clasificación y primera respuesta — Challenge CORIS.

Uso:
    python agent.py                      # procesa los 4 mensajes del enunciado
    python agent.py --mensaje "texto"    # procesa un mensaje arbitrario

Requiere ANTHROPIC_API_KEY como variable de entorno (o en un archivo .env).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

MENSAJES_OFICIALES = [
    "Hola, soy Andrea Gómez, estoy en Madrid y tuve un accidente, necesito "
    "atención médica urgente",
    "Llamo por el caso COR-2026-0892 abierto el martes, quería saber si ya "
    "tienen al médico asignado",
    "Soy el Dr. Ramírez del Hospital Británico, tengo un paciente de "
    "ustedes, código póliza 77421",
    "Quisiera saber los países donde tienen cobertura para contratar un "
    "plan familiar",
]

ANCHO = 74


def _linea(caracter: str = "=") -> str:
    return caracter * ANCHO


def _resumir(valor: str, limite: int = 300) -> str:
    valor = valor.replace("\n", " ")
    return valor if len(valor) <= limite else valor[: limite - 1] + "…"


def imprimir_resultado(indice: int, total: int, resultado) -> None:
    print(_linea())
    print(f"MENSAJE {indice}/{total} RECIBIDO:")
    print(f'  "{resultado.mensaje}"')
    print(_linea("-"))
    if not resultado.traza:
        print("  (no se ejecutaron tools)")
    for llamada in resultado.traza:
        estado = "ERROR" if llamada.es_error else "ok"
        print(f"  -> Tool llamada: {llamada.nombre} [{estado}]")
        print(f"     input:     {_resumir(json.dumps(llamada.entrada, ensure_ascii=False))}")
        print(f"     resultado: {_resumir(llamada.resultado)}")
        if llamada.meta and llamada.nombre == "generar_respuesta":
            origen = llamada.meta.get("origen")
            motivo = llamada.meta.get("motivo_plantilla")
            detalle = f" (motivo: {motivo})" if motivo else ""
            print(f"     origen:    {origen}{detalle}")
    if resultado.error:
        print(f"  !! Aviso: {resultado.error}")
    print(_linea("-"))
    print("RESPUESTA GENERADA:")
    for renglon in resultado.respuesta.splitlines():
        print(f"  {renglon}")
    print(_linea())
    print()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Agente de clasificación de mensajes — Coris"
    )
    parser.add_argument(
        "--mensaje",
        help="Procesar un único mensaje arbitrario en lugar de los 4 oficiales.",
    )
    args = parser.parse_args()

    load_dotenv()  # permite definir ANTHROPIC_API_KEY en un archivo .env
    if not os.getenv("ANTHROPIC_API_KEY"):
        print(
            "ERROR: falta la variable de entorno ANTHROPIC_API_KEY.\n"
            "Definila en tu shell o copiá .env.example a .env y completala.",
            file=sys.stderr,
        )
        return 1

    # Imports después de validar la key para que el error sea claro.
    import anthropic

    from coris_agent import config
    from coris_agent.casos import AlmacenCasos
    from coris_agent.medicion import ClienteInstrumentado
    from coris_agent.orquestador import procesar_mensaje

    cliente = ClienteInstrumentado(anthropic.Anthropic())  # key desde el entorno
    almacen = AlmacenCasos()

    mensajes = [args.mensaje] if args.mensaje else MENSAJES_OFICIALES
    print(f"\nAgente Coris — procesando {len(mensajes)} mensaje(s)...")
    print(f"Orquestador: {config.MODELO_ORQUESTADOR} | "
          f"Clasificador: {config.MODELO_CLASIFICADOR} | "
          f"Redactor: {config.MODELO_REDACTOR}\n")

    codigo_salida = 0
    for i, mensaje in enumerate(mensajes, start=1):
        antes = cliente.metricas.copia()
        resultado = procesar_mensaje(mensaje, cliente=cliente, almacen=almacen)
        uso_mensaje = cliente.metricas.delta_desde(antes)
        imprimir_resultado(i, len(mensajes), resultado)
        print(f"  Uso del mensaje: {uso_mensaje.resumen()}\n")
        if resultado.error:
            codigo_salida = 2

    print(_linea())
    print(f"TOTAL de la corrida: {cliente.metricas.resumen()}")
    print(_linea())
    return codigo_salida


if __name__ == "__main__":
    sys.exit(main())
