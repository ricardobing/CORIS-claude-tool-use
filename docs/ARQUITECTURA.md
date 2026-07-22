# Arquitectura — Agente de clasificación CORIS

## Resumen

Agente en Python que recibe un mensaje de texto (viajero o prestador), lo
clasifica en una de 4 categorías y ejecuta la acción correspondiente usando
**Claude API con Tool Use real** (parámetro `tools`, bloques
`tool_use`/`tool_result`, loop manual sobre `stop_reason`).

```
agent.py (CLI, con instrumentación de uso)
   │
   ▼
orquestador.py ── loop manual de Tool Use (claude-opus-4-8)
   │   while stop_reason == "tool_use": ejecutar tools → tool_result → repetir
   │
   ├── clasificar_mensaje ─ híbrido: señales regex (senales.py) como contexto
   │        + claude-haiku-4-5 con few-shot y structured output
   │        → {categoria, confianza, resumen, requiere_revision}
   │
   ├── buscar_caso ────── lookup en almacén JSON (3 casos semilla)
   ├── registrar_caso ─── genera ID COR-2026-XXXX, persiste en casos.json
   └── generar_respuesta ─ LLM (claude-haiku-4-5) con el mensaje original
            como contexto no confiable
            → validador programático post-generación
            → 1 reintento con feedback correctivo
            → fallback a plantilla determinística (red de seguridad)
```

## Decisiones de diseño y alternativas descartadas

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| `generar_respuesta`: LLM + validador programático + plantilla de respaldo | Plantillas puras | Garantizan los elementos exigidos pero producen respuestas genéricas que ignoran el contenido real del mensaje |
| El regex de señales nunca decide la categoría, solo aporta contexto al clasificador LLM | Reglas por keyword decidiendo directamente | "El Dr. me dijo que lo llame" menciona a un médico y no es PRESTADOR — decidir por keyword es la clase de lógica hardcodeada que el enunciado pide evitar |
| Clasificador con structured outputs (`json_schema` + enum) | Parsear texto libre de la respuesta | Elimina la clase de bugs de parseo; la API garantiza JSON válido conforme al schema |
| Anti-inyección estructural (mensaje delimitado como dato en los 3 prompts + validador + fallback) | Confiar solo en instrucciones del system prompt | Aunque el mensaje "convenza" al modelo, la respuesta final puede resolver a una plantilla que no depende de lo que dice el mensaje |
| Orquestador en `claude-opus-4-8` | `claude-fable-5` (frontier absoluto) | Fable exige retención de datos de 30 días en la organización; con una key del evaluador bajo zero-data-retention, la request devuelve 400. Opus 4.8 es el modelo más capaz sin ese requisito |
| Loop manual de Tool Use (no el tool runner beta del SDK) | `anthropic.tools.run()` | El challenge evalúa comprensión del ciclo `tool_use`/`tool_result`; el loop explícito lo demuestra y evita depender de una superficie beta |

## Componentes

- **`config.py`** — modelos, umbral de confianza, límite de iteraciones, reintentos
  del redactor. Todo sobreescribible por variables de entorno.
- **`senales.py`** — extracción determinística (regex): números de caso
  (`COR-\d{4}-\d{4}`), señales de prestador (Dr./Hospital/Clínica/póliza),
  señales de urgencia, código de póliza. Funciones puras, testeables sin API.
- **`clasificador.py`** — tool `clasificar_mensaje`. Tres corto-circuitos que
  ahorran llamadas a la API: mensaje vacío → `OTRO`, palabra de urgencia sola
  ("URGENTE", "EMERGENCIA", "AUXILIO") → `SOLICITUD_NUEVA` con confianza 0.4 y
  `requiere_revision=True`. Para el resto: llamada a `claude-haiku-4-5` con
  few-shot de las 4 categorías + señales regex como contexto + structured output
  (`json_schema` con enum). Confianza bajo umbral (0.6) ⇒ `requiere_revision=True`.
- **`casos.py`** — almacén de casos (dict en memoria + persistencia a
  `casos.json`). `registrar_caso` genera `COR-2026-XXXX` sin colisiones
  (re-sorteo hasta encontrar libre); `buscar_caso` resuelve seguimientos.
  3 casos semilla en estados distintos (`en_proceso`, `autorizado`, `cerrado`).
- **`respuestas.py`** — tres piezas: (1) redactor LLM (`generar_respuesta_llm`)
  con el mensaje original delimitado como dato no confiable; (2) validador
  programático (`validar_respuesta`) de elementos obligatorios por categoría
  más invariantes globales (número de caso exacto, firma Coris, longitud, sin
  markdown); (3) plantillas determinísticas como respaldo y como vía obligatoria
  ante `requiere_revision`. El origen de cada respuesta (`llm` / `plantilla` +
  motivo) queda trazado.
- **`medicion.py`** — `ClienteInstrumentado`: proxy transparente sobre el
  cliente Anthropic que acumula tokens/llamadas/latencia de todas las llamadas
  (orquestador, clasificador y redactor comparten el mismo proxy).
- **`tools.py`** — schemas JSON de las 4 tools (descripciones prescriptivas:
  cuándo llamarlas, en qué orden) + dispatcher con manejo de errores
  (`is_error=True` en el `tool_result` para que el modelo se recupere).
  `mensaje_original` se inyecta server-side en `generar_respuesta`: el modelo
  orquestador no lo re-transcribe, minimizando superficie de inyección.
- **`orquestador.py`** — el loop:
  1. `messages.create` con `tools` y el mensaje delimitado como dato.
  2. Si `stop_reason == "tool_use"`: ejecutar todas las tools del turno y
     devolver todos los `tool_result` en un único mensaje `user` (requisito
     de la API para tool use paralelo).
  3. Repetir hasta `end_turn`, con límite duro de 8 iteraciones.
  4. Manejo de `pause_turn` (reenvía y continúa), `max_tokens`, `refusal` y
     excepciones tipadas del SDK (`RateLimitError`, `APIConnectionError`,
     `APIStatusError`).

## Modelos elegidos

| Rol | Modelo | Justificación |
|---|---|---|
| Orquestador | `claude-opus-4-8` | Decide ramificación y maneja ambigüedad; modelo más capaz de disponibilidad amplia, sin requisitos especiales de retención |
| Clasificador | `claude-haiku-4-5` | Tarea acotada con prompt rico: few-shot + señales + schema estricto; ~5× más barato y rápido que Opus |
| Redactor | `claude-haiku-4-5` | Redacción corta y pautada, verificada por el validador; el peor caso lo fija el fallback, no el modelo |

Configurables: `CORIS_MODELO_ORQUESTADOR`, `CORIS_MODELO_CLASIFICADOR`,
`CORIS_MODELO_REDACTOR`.

## Edge cases contemplados

| Caso | Manejo |
|---|---|
| Mensaje vacío / solo espacios | Corto-circuito en `clasificar_mensaje`: OTRO sin llamar a la API; respuesta pidiendo reformular |
| Palabra de urgencia sola sin contexto ("URGENTE", "EMERGENCIA", "AUXILIO") | Corto-circuito sin API → `SOLICITUD_NUEVA` con confianza 0.4 y `requiere_revision=True` |
| Ambiguo entre categorías | Reglas de prioridad en el prompt del clasificador (emergencia médica nueva > seguimiento > prestador); baja confianza ⇒ `requiere_revision` |
| Baja confianza / gibberish | `requiere_revision=True` ⇒ plantilla segura + escalado humano; el redactor LLM ni se invoca |
| Otro idioma | Clasifica igual (modelos multilingües); responde en español con nota de asistencia en el idioma del viajero |
| Inyección de instrucciones | Defensa en capas: mensaje delimitado como dato en los 3 prompts; validador post-generación; fallback determinístico; test de integración dedicado |
| Respuesta LLM sin el elemento obligatorio | Validador la rechaza → reintento con feedback → plantilla. Testeado con casos que cumplen y que no |
| Respuesta LLM con markdown | Bloqueado por prompt y validador (test dedicado) |
| SEGUIMIENTO con caso inexistente | `buscar_caso` → `encontrado=False` → respuesta que pide verificar el número (elemento validado) |
| Colisión de IDs | Re-sorteo hasta encontrar libre (test con `monkeypatch` de `random`); test de corridas sucesivas (60 registros, 0 colisiones) |
| Loop infinito del agente | `MAX_ITERACIONES = 8` → corte controlado con respuesta de contingencia |
| `pause_turn` | El loop reenvía el turno del assistant y continúa (test dedicado) |
| `max_tokens` / `refusal` | `max_tokens` → texto parcial + aviso de truncamiento; `refusal` → respuesta de contingencia (ambos con test) |
| Errores de red / rate limit / 5xx | Retries del SDK + excepciones tipadas capturadas → respuesta de contingencia, nunca traceback crudo; si falla solo el redactor, cae a plantilla |
| `casos.json` corrupto | Se ignora y arranca limpio (simulación); las semillas se re-inyectan |

## Testing

- **Unitarios (67 tests, sin red, LLM mockeado):** señales, clasificador
  (incluye corto-circuitos de mensaje vacío y urgencia sola), almacén de casos
  (unicidad, colisiones, persistencia, archivo corrupto), respuestas (plantillas,
  validador, redactor con éxito/reintento/fallback/error de API), loop completo
  del orquestador con cliente falso (flujo 3 tools, tools en paralelo,
  `is_error`, `pause_turn`, `max_tokens`, `refusal`, límite de iteraciones,
  `end_turn` sin texto, tool conocida con error, `buscar_caso` no encontrado),
  e instrumentación de métricas.
- **Integración (10 tests, `pytest -m integration`, API real):** los 4 mensajes
  oficiales del enunciado + 5 edge cases (vacío, ambiguo, otro idioma, inyección,
  gibberish) + estabilidad de clasificación (3 corridas). Excluida por defecto
  para que `pytest` solo corra sin costo ni red.

El detalle completo de cobertura por archivo de test está en el
[README](../README.md#tests). Los resultados de la auditoría de estrés (corpus
de 43 mensajes, experimento A/B, análisis de umbral) están en
[`REPORTE_TESTING_COMPLETO.md`](REPORTE_TESTING_COMPLETO.md).
