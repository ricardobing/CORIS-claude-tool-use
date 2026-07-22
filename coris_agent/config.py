"""Configuración central del agente.

Todo es sobreescribible por variables de entorno para no tocar código
al ajustar modelos o umbrales.
"""

import os

# Modelo del orquestador: decide qué tools llamar y en qué orden.
MODELO_ORQUESTADOR = os.getenv("CORIS_MODELO_ORQUESTADOR", "claude-opus-4-8")

# Modelo del clasificador interno: tarea acotada con prompt rico -> Haiku.
MODELO_CLASIFICADOR = os.getenv("CORIS_MODELO_CLASIFICADOR", "claude-haiku-4-5")

# Modelo del redactor de respuestas (generación con guardarraíles + fallback
# a plantillas): tarea de redacción corta y pautada -> Haiku.
MODELO_REDACTOR = os.getenv("CORIS_MODELO_REDACTOR", "claude-haiku-4-5")

# Confianza mínima para aceptar una clasificación sin revisión humana.
UMBRAL_CONFIANZA = float(os.getenv("CORIS_UMBRAL_CONFIANZA", "0.6"))

# Límite duro de iteraciones del loop de Tool Use (evita loops infinitos).
MAX_ITERACIONES = int(os.getenv("CORIS_MAX_ITERACIONES", "8"))

# Tokens máximos por respuesta del orquestador / clasificador / redactor.
MAX_TOKENS_ORQUESTADOR = 4096
MAX_TOKENS_CLASIFICADOR = 600
MAX_TOKENS_REDACTOR = 800

# Reintentos del redactor LLM cuando la validación post-generación falla.
# Superado el límite, se cae a la plantilla determinística (red de seguridad).
REINTENTOS_REDACTOR = 1

# Persistencia simulada de casos.
ARCHIVO_CASOS = os.getenv("CORIS_ARCHIVO_CASOS", "casos.json")

# Prefijo/año del ID de caso simulado (formato COR-2026-XXXX del enunciado).
PREFIJO_CASO = "COR-2026"

# Tiempo de contacto prometido en SOLICITUD_NUEVA (minutos).
MINUTOS_CONTACTO = 5

CATEGORIAS = ("SOLICITUD_NUEVA", "SEGUIMIENTO", "PRESTADOR", "OTRO")
