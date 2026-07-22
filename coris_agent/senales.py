"""Extracción determinística de señales objetivas del mensaje.

Estas señales NUNCA deciden la categoría por sí solas: se pasan como
contexto al clasificador LLM, que toma la decisión final. Un regex que
"gana" sobre el modelo es keyword-matching frágil (p. ej. "el Dr. me dijo
que los llame" menciona a un médico pero no es un mensaje de PRESTADOR).
"""

from __future__ import annotations

import re

# Número de caso con el formato del enunciado: COR-2026-0892
PATRON_NUMERO_CASO = re.compile(r"\bCOR-\d{4}-\d{4}\b", re.IGNORECASE)

# Señales de que quien escribe podría ser un prestador médico.
PATRON_PRESTADOR = re.compile(
    r"\b(dr\.?|dra\.?|doctor|doctora|hospital|cl[ií]nica|sanatorio|"
    r"p[oó]liza|paciente|autorizaci[oó]n|prestador)\b",
    re.IGNORECASE,
)

# Señales de urgencia / emergencia médica.
PATRON_URGENCIA = re.compile(
    r"\b(urgente|urgencia|emergencia|accidente|dolor|fiebre|herid[oa]|"
    r"internad[oa]|hospitalizad[oa]|ayuda)\b",
    re.IGNORECASE,
)

# Código de póliza mencionado (p. ej. "código póliza 77421").
PATRON_POLIZA = re.compile(r"p[oó]liza\s*(?:n[°º.]?\s*)?(\d{3,})", re.IGNORECASE)


def extraer_senales(texto: str) -> dict:
    """Devuelve un dict con las señales objetivas encontradas en el texto."""
    texto = texto or ""
    numeros_caso = [n.upper() for n in PATRON_NUMERO_CASO.findall(texto)]
    terminos_prestador = sorted(
        {t.lower().rstrip(".") for t in PATRON_PRESTADOR.findall(texto)}
    )
    terminos_urgencia = sorted(
        {t.lower() for t in PATRON_URGENCIA.findall(texto)}
    )
    poliza = PATRON_POLIZA.search(texto)
    return {
        "numeros_caso": numeros_caso,
        "menciona_caso_existente": bool(numeros_caso),
        "terminos_prestador": terminos_prestador,
        "menciona_prestador": bool(terminos_prestador),
        "terminos_urgencia": terminos_urgencia,
        "menciona_urgencia": bool(terminos_urgencia),
        "codigo_poliza": poliza.group(1) if poliza else None,
    }
