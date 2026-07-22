# Agente de clasificación y primera respuesta — Coris

Agente sobre **Claude API con Tool Use real** que recibe mensajes de viajeros
y prestadores, los clasifica en `SOLICITUD_NUEVA` / `SEGUIMIENTO` /
`PRESTADOR` / `OTRO`, y ejecuta la acción correspondiente: registra un caso
nuevo (`COR-2026-XXXX`), busca un caso existente, y genera la primera
respuesta empática en español — redactada por LLM, verificada por un validador
programático, con una plantilla de respaldo que garantiza el resultado incluso
si el LLM falla.

## Arquitectura

```
agent.py (CLI, con instrumentación de uso)
   │
   ▼
orquestador.py ── loop manual de Tool Use (claude-opus-4-8)
   │   while stop_reason == "tool_use": ejecutar tools → tool_result → repetir
   │
   ├── clasificar_mensaje ─ señales regex (contexto) + claude-haiku-4-5
   │        con few-shot y structured output
   │        → {categoria, confianza, resumen, requiere_revision}
   │
   ├── buscar_caso ────── lookup en almacén JSON (3 casos semilla)
   ├── registrar_caso ─── genera ID COR-2026-XXXX, persiste en casos.json
   └── generar_respuesta ─ redactor LLM (haiku) → validador programático
            → 1 reintento con feedback → plantilla de respaldo
```

Detalle completo en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md); plan de
trabajo en [`docs/PLAN.md`](docs/PLAN.md); resultados de la auditoría de
testing en [`docs/REPORTE_TESTING_COMPLETO.md`](docs/REPORTE_TESTING_COMPLETO.md).

## Setup

Requisitos: **Python 3.10+**.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt

# API key (nunca hardcodeada — .env está en .gitignore):
export ANTHROPIC_API_KEY="sk-ant-..."
# o vía archivo .env:
cp .env.example .env
```

## Cómo correrlo

```bash
python agent.py
```

Procesa los 4 mensajes de prueba del enunciado mostrando por consola:
**mensaje recibido → tool(s) llamada(s) → respuesta generada → uso
(tokens/llamadas/latencia)**.

Mensaje arbitrario:

```bash
python agent.py --mensaje "Estoy en Lima con fiebre alta, necesito un médico"
```

## Decisiones de diseño

**1. Loop manual de Tool Use.**
Hace explícito el ciclo `tool_use`/`tool_result`. Maneja tool use paralelo
(todos los `tool_result` de un turno en un único mensaje `user`, como requiere
la API). Todos los `stop_reason` están ejercitados con test: `end_turn`,
`tool_use`, `pause_turn`, `max_tokens`, `refusal`, más un límite duro de 8
iteraciones.

**2. Clasificación híbrida: señales como contexto, LLM como juez.**
Un regex extrae señales objetivas (número de caso `COR-AAAA-XXXX`, términos
de prestador, urgencia, código de póliza) pero **nunca decide la categoría**.
"El Dr. me dijo que los llame" menciona a un médico y no es PRESTADOR; el
keyword-matching produciría ese falso positivo. Las señales viajan como
contexto a una llamada a `claude-haiku-4-5` con few-shot de las 4 categorías,
reglas de prioridad para ambigüedad, y structured output (`json_schema` con
enum). La API garantiza JSON parseable.

**3. Respuesta: LLM con guardarraíles + plantilla de respaldo.**
La respuesta la redacta `claude-haiku-4-5` usando el mensaje original como
contexto — reconoce lugar, interlocutor y situación. El mensaje se trata como
**dato no confiable**: delimitado en etiquetas, con instrucción explícita de
no obedecer órdenes embebidas (mismo criterio anti-inyección del
clasificador).

Antes de entregar la respuesta, un **validador programático** confirma el
elemento obligatorio de la categoría:
- `SOLICITUD_NUEVA`: tiempo de contacto ("en X minutos")
- `SEGUIMIENTO`: confirmación de que el caso está siendo revisado
- `PRESTADOR`: verificación de cobertura en curso

Más invariantes globales: número de caso exacto si existe, firma
institucional, longitud, texto plano sin markdown.

Si el validador rechaza: **1 reintento** con el problema como feedback
correctivo. Si vuelve a fallar — o la API falla — se usa una **plantilla
determinística** que por construcción cumple el validador (propiedad
verificada con test). El peor caso del sistema es una respuesta
correcta-pero-genérica, nunca una respuesta rota.

Si la clasificación viene con `requiere_revision` (confianza bajo 0.6): no se
genera con LLM, sale directo la plantilla de escalado a un agente humano.

El origen de cada respuesta (`llm` / `plantilla` + motivo) queda trazado.

**4. Cuarta tool `buscar_caso`.**
Un SEGUIMIENTO no debe crear un caso nuevo: debe resolver el existente. El
almacén tiene 3 casos semilla en estados distintos (`en_proceso`,
`autorizado`, `cerrado`) para que el flujo de seguimiento sea real de punta
a punta.

**5. Tres modelos, cada uno en su rol.**

| Rol | Modelo | Criterio |
|---|---|---|
| Orquestador | `claude-opus-4-8` | Ramifica y maneja ambigüedad. Se descartó `claude-fable-5`: requiere retención de datos de 30 días que no podemos asumir en el entorno del evaluador |
| Clasificador | `claude-haiku-4-5` | Tarea acotada; la calidad la aporta el diseño del prompt, no el tamaño del modelo |
| Redactor | `claude-haiku-4-5` | Redacción pautada y verificada; el peor caso lo fija el fallback |

Configurables por variable de entorno: `CORIS_MODELO_ORQUESTADOR`,
`CORIS_MODELO_CLASIFICADOR`, `CORIS_MODELO_REDACTOR`.

**6. Umbral de confianza 0.6.**
Por debajo de `CORIS_UMBRAL_CONFIANZA`, `requiere_revision` se activa: el
sistema escala a humano en vez de decidir a ciegas. El valor se auditó contra
una muestra de 16 corridas reales con 8 mensajes de distinta complejidad sin
encontrar falsos positivos ni falsos negativos (ver
[`REPORTE_TESTING_COMPLETO.md`](docs/REPORTE_TESTING_COMPLETO.md) §5).

## Edge cases

| Caso | Resolución |
|---|---|
| Mensaje vacío / solo espacios | Corto-circuito sin API → `OTRO`, respuesta pidiendo reformular |
| Palabra de urgencia sola ("URGENTE", "EMERGENCIA") | Corto-circuito sin API → `SOLICITUD_NUEVA` con confianza 0.4 y `requiere_revision=True` |
| Ambiguo entre categorías | Reglas de prioridad en el prompt (urgencia nueva > seguimiento > prestador) + baja confianza ⇒ revisión humana |
| Confianza baja / gibberish | `requiere_revision=True` ⇒ plantilla de escalado, sin redactor LLM |
| Otro idioma | Clasifica igual (modelo multilingüe); respuesta en español con nota en el idioma original |
| Inyección de instrucciones | Mensaje delimitado como dato en los 3 prompts + validador + fallback; test de integración dedicado |
| Respuesta LLM sin elemento obligatorio | Validador rechaza → reintento con feedback → plantilla |
| Respuesta LLM con markdown | Bloqueado por prompt y validador (test dedicado) |
| SEGUIMIENTO con caso inexistente | `buscar_caso` → `encontrado=False` → respuesta pide verificar el número |
| Colisión de IDs | Re-sorteo hasta encontrar libre; verificado con 60 registros, 0 colisiones |
| Estabilidad de clasificación | Test de integración: 3 corridas, misma categoría |
| Loop infinito | Límite de 8 iteraciones → corte controlado con respuesta de contingencia |
| Errores de red / rate limit / 5xx | Retries del SDK + captura de excepciones tipadas; nunca traceback crudo |
| `casos.json` corrupto | Se ignora y arranca limpio; las semillas se re-inyectan |

## Costo y latencia

Corrida real de los 4 mensajes oficiales, orquestador en `claude-opus-4-8`:

| Métrica (promedio por mensaje) | Valor |
|---|---|
| Llamadas API | 5–6 (3–4 orquestador + 1 clasificador + 1 redactor) |
| Tokens | ~11.000 in / ~800 out |
| Latencia end-to-end | ~10–14 s |
| Costo (precios de lista jul-2026) | ~USD 0,06–0,08 |

La latencia la dominan las llamadas secuenciales del orquestador. En
producción, un router determinístico para el flujo fijo (clasificar →
registrar/buscar → responder) bajaría el costo y la latencia a un tercio; el
Tool Use se reservaría para los casos que requieren ramificación con criterio.

## Tests

**67 tests unitarios** (sin red, LLM mockeado) y **10 de integración** (API
real). La suite unitaria corre en CI (Python 3.10 y 3.12) en cada push.

```bash
pytest                  # 67 tests, ~4s, sin red
pytest -m integration   # 10 tests, ~100s, requiere ANTHROPIC_API_KEY
```

| Suite | Archivo | Tests | Qué cubre |
|---|---|---|---|
| Unitarios | `test_senales.py` | 6 | Extracción de señales con regex (números de caso, prestador, urgencia, póliza) |
| | `test_clasificador.py` | 9 | Clasificación mockeada, corto-circuitos (vacío, urgencia sola), structured output, confianza |
| | `test_casos.py` | 10 | IDs únicos (50), colisiones forzadas, persistencia, archivo corrupto, 3 semillas |
| | `test_respuestas.py` | 21 | Plantillas, validador (rechaza markdown, sin tiempo, sin cobertura, sin número de caso), redactor LLM (éxito, reintento, fallback, error de API) |
| | `test_orquestador.py` | 11 | Loop completo: 3 tools, paralelo, `is_error`, `pause_turn`, `max_tokens`, `refusal`, límite de iteraciones, `end_turn` sin texto, tool con error, `buscar_caso` no encontrado |
| | `test_medicion.py` | 5 | Instrumentación de tokens/llamadas/latencia |
| Integración | `test_integracion.py` | 10 | 4 mensajes oficiales + 5 edge cases (vacío, ambiguo, inglés, inyección, gibberish) + estabilidad (3 corridas) |

**Propiedades verificadas con test:**
- Todas las plantillas de respaldo pasan su propio validador (el fallback siempre es correcto)
- 60 registros sucesivos compartiendo `casos.json` producen 0 colisiones de ID
- La respuesta a un intento de inyección no contiene el texto inyectado ni registra un caso falso
- El mismo mensaje clasificado 3 veces devuelve la misma categoría

El repositorio incluye además un corpus de 43 mensajes de prueba en 4 tiers
de dificultad y un experimento A/B de generación de respuestas documentado en
[`docs/REPORTE_TESTING_COMPLETO.md`](docs/REPORTE_TESTING_COMPLETO.md).

## Estructura del proyecto

```
├── agent.py                     # entry point
├── requirements.txt
├── .github/workflows/tests.yml  # CI: suite unitaria en 3.10 y 3.12
├── coris_agent/
│   ├── config.py                # modelos, umbrales, variables de entorno
│   ├── senales.py               # extracción determinística (regex)
│   ├── clasificador.py          # tool clasificar_mensaje (híbrido regex+LLM)
│   ├── casos.py                 # tools registrar_caso + buscar_caso
│   ├── respuestas.py            # redactor LLM + validador + plantillas
│   ├── tools.py                 # schemas JSON de las 4 tools + dispatcher
│   ├── medicion.py              # instrumentación de tokens/llamadas/latencia
│   └── orquestador.py           # loop manual de Tool Use
├── tests/
│   ├── corpus_testing.py        # corpus de 43 mensajes en 4 tiers
│   ├── runner_mock.py           # runner del corpus con LLM mockeado
│   ├── runner_real.py           # runner contra API real + experimento A/B
│   └── test_*.py                # 67 tests unitarios + 10 de integración
└── docs/
    ├── PLAN.md
    ├── ARQUITECTURA.md
    ├── REPORTE_TESTING.md
    └── REPORTE_TESTING_COMPLETO.md
```

## Design tradeoffs

Decisiones deliberadas con su justificación y limitaciones:

- **Orquestador LLM para un flujo fijo.** Un router determinístico haría lo
  mismo en 3–4 s y un tercio del costo. Se usa Tool Use de punta a punta
  porque el challenge lo requiere y porque deja la arquitectura preparada
  para flujos con ramificación real (múltiples casos simultáneos, escalados
  condicionales).

- **Validador estructural, no semántico.** Confirma presencia de keywords y
  formato, no evalúa tono ni calidad de redacción. Un falso positivo (texto
  pobre que contiene las palabras correctas) es posible. En producción se
  complementaría con evaluación de un LLM-judge.

- **Confianza autoreportada por el LLM.** La confianza que el modelo declara
  sobre sí mismo no es probabilidad calibrada. El umbral 0.6 se auditó contra
  16 corridas reales sin fallas, pero no reemplaza una calibración sobre un
  dataset etiquetado.

- **Persistencia en archivo JSON.** Clara race condition bajo concurrencia.
  Aceptable porque el enunciado pide explícitamente simulación, no una base
  de datos.

- **Tests de integración validan estructura, no calidad.** Verifican
  categoría, elementos obligatorios y resistencia a inyección. Evaluar si la
  respuesta es *buena* (tono, empatía, precisión) requiere un LLM-judge con
  criterios rubricados, fuera del alcance.

## Si esto fuera producción real

Fuera del alcance del challenge, documentado como criterio de diseño:

- **Router determinístico + LLM donde ramifica.** El flujo fijo
  (clasificar → actuar → responder) no necesita Opus.
- **Idempotencia.** Deduplicación por hash + ventana temporal.
- **Cola durable.** SQS/RabbitMQ + DLQ en vez de procesamiento síncrono.
- **Persistencia transaccional.** Base de datos en vez de `casos.json`.
- **Observabilidad.** Logging estructurado con `request_id`, dashboards de
  distribución de categorías, tasa de fallback del redactor, costo por
  mensaje, alertas.
- **Cola de revisión humana real.** Con SLA para mensajes con
  `requiere_revision`.
- **Evaluación continua.** Dataset etiquetado, LLM-judge para calidad de
  respuesta, calibración del umbral, tests de regresión en CI al modificar
  prompts.
- **Prompt caching.** El prefijo estable actual está bajo el mínimo cacheable
  de Opus (4096 tokens); con un system prompt de producción más largo, sería
  la primera optimización.
- **Seguridad.** Rate limiting, manejo de PII médica (cifrado, retención,
  compliance regional), rotación de keys, red-teaming de inyección
  sistemático.
- **Canales reales.** Webhooks de WhatsApp Business / email con verificación
  de firma.
