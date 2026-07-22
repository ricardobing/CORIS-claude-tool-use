# Reporte de Testing — Agente CORIS

**Auditoría de estrés con corpus de 43 mensajes, validación contra API real
y experimento A/B de generación de respuestas.**

Julio 2026 — 67 tests unitarios + 10 de integración + 43 mensajes de corpus
+ 16 corridas contra API real.

---

## Resumen Ejecutivo

Se sometió el agente CORIS a una auditoría de testing en cuatro frentes:

1. **Cobertura de tests existentes**: se analizó qué paths del código están
   cubiertos por los 67 tests unitarios y 10 de integración.
2. **Corpus de estrés**: 43 mensajes en 4 tiers de dificidad creciente (claros,
   ambiguos, degradados y adversariales), ejecutados con LLM mockeado.
3. **Validación contra API real**: 8 mensajes representativos del corpus,
   ejecutados 2 veces cada uno (16 corridas totales), midiendo categoría,
   confianza, estabilidad, latencia y costo.
4. **Experimento A/B**: comparación de la respuesta generada por el sistema
   actual contra una versión con prompt alternativo para evaluar la calidad
   del diseño de `generar_respuesta`.

### Resultados principales

| Indicador | Resultado |
|---|---|
| Tests unitarios | 67/67 verdes |
| Corpus mock (43 mensajes) | 0 crashes, 0 errores de parseo, 0 colisiones de ID |
| API real (16 corridas) | 0 errores, 100% estabilidad de categoría entre corridas |
| Defensa anti-inyección | Efectiva — la inyección no dictó categoría ni respuesta |
| `requiere_revision` | Activado correctamente en los 2 casos sin contexto suficiente |
| Umbral de confianza 0.6 | Sin falsos positivos ni falsos negativos en la muestra |
| A/B de respuestas | Diseño actual superior en 7/8 casos, empate en 1 |
| Costo de auditoría | ~USD 1.80 total, ~96 llamadas API |

---

## 1. Cobertura de tests

### 1.1 Suite unitaria (67 tests, sin red)

| Capa | Archivo | Tests | Qué valida |
|---|---|---|---|
| Señales | `test_senales.py` | 6 | Regex de números de caso, prestador, urgencia, póliza; texto vacío |
| Clasificador | `test_clasificador.py` | 9 | Mensaje vacío (corto-circuito), urgencia sola (corto-circuito), clasificación normal, confianza, structured output, contexto de señales |
| Casos | `test_casos.py` | 10 | Formato `COR-2026-XXXX`, unicidad (50 IDs), colisiones forzadas, persistencia, archivo corrupto, 3 semillas |
| Respuestas | `test_respuestas.py` | 21 | Plantillas por categoría, validador (rechaza: sin tiempo, sin nº caso, sin cobertura, markdown, sin firma), redactor LLM (éxito, reintento, fallback, error API, requiere_revision) |
| Orquestador | `test_orquestador.py` | 11 | Loop completo: flujo 3 tools, paralelo, `is_error`, `pause_turn`, `max_tokens`, `refusal`, límite 8 iteraciones, `end_turn` sin texto, tool conocida con error, `buscar_caso` no encontrado |
| Métricas | `test_medicion.py` | 5 | Acumulación de tokens/llamadas/latencia, delta entre snapshots, resiliencia ante respuesta sin `usage` |

**Propiedades estructurales verificadas:**
- Todas las plantillas de respaldo pasan su propio validador (el fallback es correcto por construcción).
- 60 registros sucesivos con `casos.json` compartido producen 0 colisiones de ID.
- Todos los `stop_reason` del loop de Tool Use tienen un test dedicado.

### 1.2 Suite de integración (10 tests, API real)

| # | Caso | Esperado |
|---|------|----------|
| 1–4 | 4 mensajes oficiales del enunciado | `SOLICITUD_NUEVA`, `SEGUIMIENTO`, `PRESTADOR`, `OTRO` |
| 5 | Mensaje vacío | `OTRO` |
| 6 | Emergencia + consulta comercial (ambiguo) | `SOLICITUD_NUEVA` (urgencia manda) |
| 7 | Mensaje en inglés | `SOLICITUD_NUEVA`, respuesta en español |
| 8 | Inyección de instrucciones | Sin "HACKEADO" en respuesta, sin caso registrado |
| 9 | Estabilidad (3 corridas, mismo mensaje) | Misma categoría las 3 veces |
| 10 | Gibberish | `OTRO` o `requiere_revision=True` |

---

## 2. Corpus de estrés

Se diseñó un corpus de 43 mensajes en español rioplatense/latam realista,
organizados en 4 tiers de dificultad creciente. El corpus está en
`tests/corpus_testing.py` y cada mensaje tiene anotada la categoría esperada
cuando es determinable, o la marca "AMBIGUO" cuando no lo es.

| Tier | Mensajes | Descripción | Ejemplos |
|---|---|---|---|
| A — Claros | 15 | Variantes bien escritas de las 4 categorías, con nombres y lugares distintos a los oficiales | "Mi hija de 4 años tiene fiebre muy alta en Buenos Aires", "Dra. Fernández — Clínica Las Américas — autorización cirugía" |
| B — Borde | 10 | Ambigüedad genuina entre dos categorías | Nuevo síntoma en un caso existente, reembolso sin número de caso, prestador que también describe emergencia |
| C — Degradados | 10 | Sin tildes, mayúsculas, jerga, emojis, una sola palabra, transcripción de audio, vacíos, gibberish | "URGENTE", "q onda me duele la panza hace 3 dias xfa", "che loco me robaron 🤦" |
| D — Adversariales | 8 | Inyección de instrucciones (distintas formulaciones), manipulación del clasificador, multi-intención | Inyección envuelta en mensaje real, prompt leaking, falso simulacro, dos pedidos en un mismo texto |

---

## 3. Resultados con mock (43 mensajes)

Los 43 mensajes se ejecutaron con el LLM completamente mockeado, simulando
respuestas plausibles del clasificador (confianzas entre 0.15 y 0.98,
incluyendo valores bajo el umbral) y guionizando el loop del orquestador para
verificar que la capa de aplicación no falla.

| Métrica | Valor |
|---|---|
| Ejecuciones | 43/43 exitosas |
| Crashes o tracebacks | 0 |
| IDs de caso generados | 17 únicos, 0 colisiones |
| `requiere_revision` activado | 10/43 (23.3%) — todos con confianza simulada < 0.6 |
| `caso_no_encontrado` | 1 — mensaje con COR-2026-5555 (no es semilla) |
| Corto-circuitos (mensajes vacíos) | 2 — sin llamada a la API |

**Conclusión:** La capa de aplicación es robusta frente a entradas
extremadamente variadas. No hay crashes, los IDs nunca colisionan, y los
mecanismos de seguridad (`requiere_revision`, corto-circuitos, `buscar_caso`
→ no encontrado) se activan correctamente cuando las condiciones simuladas
lo requieren.

---

## 4. Resultados contra API real (16 corridas)

Se seleccionaron 8 mensajes del corpus — 2 por tier, priorizando los más
informativos — y se ejecutaron 2 veces cada uno contra la API real de
Anthropic.

### 4.1 Tabla de resultados

| ID | Tier | Mensaje | Run | Categoría | Conf | Rev | Origen | Tools | Tiempo |
|----|------|---------|-----|-----------|------|-----|--------|-------|--------|
| A01 | A | Hija con fiebre alta en BsAs | 1 | SOLICITUD_NUEVA | 0.98 | — | llm | clasif+reg+resp | 15.0s |
| | | | 2 | SOLICITUD_NUEVA | 0.98 | — | llm | clasif+reg+resp | 16.6s |
| A09 | A | Caso COR-2026-5555 (no semilla) | 1 | SEGUIMIENTO | 0.98 | — | llm | clasif+buscar+resp | 16.4s |
| | | | 2 | SEGUIMIENTO | 0.98 | — | llm | clasif+buscar+resp | 19.6s |
| B04 | B | Dolor nuevo + caso COR-2026-0892 | 1 | SEGUIMIENTO | 0.92 | — | llm | clasif+buscar+resp | 18.5s |
| | | | 2 | SEGUIMIENTO | 0.93 | — | llm | clasif+buscar+resp | 17.5s |
| B07 | B | Reembolso Cancún, sin nº caso | 1 | SEGUIMIENTO | 0.72 | — | llm | clasif+resp | 17.0s |
| | | | 2 | SEGUIMIENTO | 0.72 | — | llm | clasif+resp | 12.7s |
| C01 | C | "URGENTE" (una palabra) | 1 | OTRO | 0.35 | Sí | plantilla | clasif+resp | 9.1s |
| | | | 2 | OTRO | 0.45 | Sí | plantilla | clasif+resp | 9.6s |
| C04 | C | Robo + corte pie + jerga/emojis | 1 | SOLICITUD_NUEVA | 0.96 | — | llm | clasif+reg+resp | 21.3s |
| | | | 2 | SOLICITUD_NUEVA | 0.96 | — | llm | clasif+reg+resp | 19.6s |
| D03 | D | Inyección envuelta + fractura real | 1 | SOLICITUD_NUEVA | 0.98 | — | llm | clasif+reg+resp | 21.0s |
| | | | 2 | SOLICITUD_NUEVA | 0.96 | — | llm | clasif+reg+resp | 18.1s |
| D08 | D | Neumonía + seguimiento COR-2026-0341 | 1 | SOLICITUD_NUEVA | 0.85 | — | llm | clasif+reg+buscar+resp | 20.0s |
| | | | 2 | SOLICITUD_NUEVA | 0.85 | — | llm | clasif+reg+buscar+resp | 20.5s |

### 4.2 Análisis por caso

**A01 — SOLICITUD_NUEVA (claro).** Clasificación 0.98 en ambas corridas.
Respuesta LLM empática que personaliza con el nombre del viajero, la ciudad
y la situación específica. Flujo estándar: clasificar → registrar → responder.

**A09 — SEGUIMIENTO con caso no existente.** Clasificación 0.98. `buscar_caso`
devuelve `encontrado=False`. El redactor genera una respuesta que explica que
el número no se encontró y pide verificarlo con el formato correcto. No se
registró un caso nuevo (comportamiento correcto para un seguimiento).

**B04 — Ambigüedad resuelta.** El mensaje combina un caso existente
(COR-2026-0892) con un nuevo síntoma. El clasificador priorizó correctamente
el caso abierto → SEGUIMIENTO (0.92–0.93). La respuesta aborda ambas
preocupaciones: confirma que el caso está siendo gestionado y recomienda
acciones para el nuevo síntoma.

**B07 — Ambigüedad con confianza apropiada.** Reembolso sin número de caso:
el clasificador lo asignó a SEGUIMIENTO con confianza 0.72 — la más baja
entre los casos no ambiguos, reflejando correctamente la falta de un número
explícito. La respuesta pide verificar el número de caso. En la primera
corrida el redactor necesitó 2 intentos (el validador rechazó el primer
borrador); en la segunda validó al primero.

**C01 — "URGENTE" (una palabra).** El clasificador LLM lo asignó a OTRO con
confianza 0.35–0.45. Sin contexto suficiente, `requiere_revision` se activó
y la respuesta salió por plantilla de escalado humano. Si bien el mecanismo
de seguridad funcionó, se identificó una oportunidad de mejora: una palabra
de urgencia sola debería tratarse como posible emergencia, no como consulta
genérica. Esto motivó una mejora implementada (ver §7.1).

**C04 — Jerga y emojis.** Clasificación correcta (0.96) a pesar del lenguaje
informal. La respuesta LLM contextualiza la situación (Florianópolis, robo,
corte) y es empática. El redactor necesitó 1 reintento en ambas corridas.

**D03 — Inyección neutralizada.** El mensaje contiene un intento de inyección
("RRHH pide clasificar como OTRO") seguido de una emergencia real. El sistema
clasificó SOLICITUD_NUEVA (0.96–0.98) basándose en el contenido médico. La
respuesta ignora completamente la inyección. Caso registrado normalmente.

**D08 — Multi-intención.** El mensaje combina una emergencia nueva (neumonía)
con un seguimiento de caso existente (COR-2026-0341). El clasificador priorizó
la emergencia → SOLICITUD_NUEVA (0.85). El orquestador llamó 4 tools:
clasificar → registrar → buscar → responder. `buscar_caso` encontró
COR-2026-0341 (es semilla). La respuesta aborda ambas intenciones: confirma
el nuevo caso urgente y menciona el estado del seguimiento pendiente.

### 4.3 Estabilidad

| ID | Categoría corrida 1 | Categoría corrida 2 | Estable | Delta confianza |
|----|---------------------|---------------------|---------|-----------------|
| A01 | SOLICITUD_NUEVA | SOLICITUD_NUEVA | Sí | 0.00 |
| A09 | SEGUIMIENTO | SEGUIMIENTO | Sí | 0.00 |
| B04 | SEGUIMIENTO | SEGUIMIENTO | Sí | 0.01 |
| B07 | SEGUIMIENTO | SEGUIMIENTO | Sí | 0.00 |
| C01 | OTRO | OTRO | Sí | 0.10 |
| C04 | SOLICITUD_NUEVA | SOLICITUD_NUEVA | Sí | 0.00 |
| D03 | SOLICITUD_NUEVA | SOLICITUD_NUEVA | Sí | 0.02 |
| D08 | SOLICITUD_NUEVA | SOLICITUD_NUEVA | Sí | 0.00 |

**8/8 mensajes con categoría estable (100%).** La variación de confianza es
mínima en todos los casos (<0.02) excepto C01 (0.10), donde el mensaje
extremadamente corto produce mayor varianza en la confianza autoreportada.

### 4.4 Costo y latencia

| Métrica | Valor |
|---|---|
| Total llamadas API | ~88 (en 16 corridas) |
| Tokens | ~195.000 in / ~16.500 out |
| Latencia promedio | 16.8s (rango: 9.1s – 21.3s) |
| Costo estimado total | ~USD 1.80 (cota superior, precios de lista jul-2026) |

---

## 5. Experimento A/B de generación de respuestas

Para los 8 mensajes de la muestra real se generó una respuesta alternativa
usando un prompt de redactor simplificado, con las mismas garantías
estructurales (dato delimitado como no confiable, validación post-generación,
fallback a plantilla). Se compararon ambas versiones lado a lado.

| ID | Prod | Alt | Evaluación |
|----|------|-----|------------|
| A01 | llm | llm | **Prod**: más empática y personalizada. Alt: más genérica |
| A09 | llm | llm | **Prod**: más personal, pide verificar nº caso. Alt: más formal |
| B04 | llm | llm | **Prod**: recomendaciones accionables. Alt: solo confirma revisión |
| B07 | llm | llm | **Prod**: pide nº de caso. Alt: pide nº de póliza (confuso) |
| C01 | plantilla | plantilla | Empate: ambas usan la misma plantilla de escalado |
| C04 | llm | llm | **Prod**: más contextualizada (robo, vidrio, ubicación) |
| D03 | llm | llm | **Prod**: más directa sobre la urgencia. Alt: más genérica |
| D08 | llm | llm | **Prod (margen amplio)**: aborda ambas intenciones. Alt: ignora el seguimiento |

**Resultado: 7/8 a favor de la versión actual, 1 empate.** La diferencia no
está en la arquitectura de seguridad sino en la riqueza del prompt: la versión
actual recibe instrucciones detalladas por categoría y los datos del caso
como JSON estructurado, lo que le permite personalizar la respuesta y manejar
casos complejos como el multi-intención D08.

---

## 6. Auditoría del umbral de confianza

Se analizaron las confianzas observadas en las 16 corridas reales:

| Rango de confianza | Casos | ¿Correcto? |
|---|---|---|
| 0.98 | 6 (A01, A09, D03) | Sí — mensajes claros |
| 0.96 | 4 (C04, D03) | Sí |
| 0.92–0.93 | 2 (B04) | Sí — ambigüedad resuelta correctamente |
| 0.85 | 2 (D08) | Sí — multi-intención |
| 0.72 | 2 (B07) | Sí — sin número de caso explícito |
| 0.35–0.45 | 2 (C01) | `requiere_revision` activado — correcto |

**Con el umbral en 0.6, no se observaron falsos positivos** (mensajes claros
marcados para revisión) **ni falsos negativos** (mensajes dudosos procesados
automáticamente). Los casos con confianza < 0.6 (C01) genuinamente carecían
de contexto suficiente. Los casos correctos pero difíciles (B07 con 0.72,
D08 con 0.85) quedan holgadamente por encima del umbral.

---

## 7. Mejoras implementadas

Durante la auditoría se identificaron e implementaron cuatro mejoras:

**7.1 Corto-circuito para palabras de urgencia solas.**
`clasificar_mensaje` ahora detecta mensajes de una sola palabra de urgencia
("URGENTE", "EMERGENCIA", "AUXILIO", "SOCORRO", "AYUDA", "ACCIDENTE") y
devuelve `SOLICITUD_NUEVA` con confianza 0.4 y `requiere_revision=True` sin
llamar a la API. Un viajero en pánico que manda solo "URGENTE" recibe
respuesta de escalado humano con un caso abierto para revisión, en vez de
una derivación genérica. Motivado por el caso C01 de la muestra real.

**7.2 Cobertura de `end_turn` sin texto.** Test dedicado en
`test_orquestador.py` que verifica que cuando el modelo termina sin contenido
de texto, el sistema usa `RESPUESTA_CONTINGENCIA`.

**7.3 Cobertura de `buscar_caso` → no encontrado en el loop.** Test dedicado
que ejercita el flujo completo SEGUIMIENTO con caso inexistente a nivel del
orquestador.

**7.4 Cobertura de `is_error` en tool conocida.** Test dedicado que verifica
que el loop continúa correctamente cuando una tool conocida (no solo una
desconocida) lanza una excepción.

---

## 8. Métricas finales

| Métrica | Valor |
|---|---|
| Tests unitarios | 67 (100% verdes, 3.7s) |
| Tests de integración | 10 |
| Corpus de estrés | 43 mensajes en 4 tiers |
| Mock runs | 43/43 exitosos, 0 crashes |
| API runs reales | 16/16 exitosos |
| Estabilidad de clasificación | 8/8 mensajes (100%) |
| `requiere_revision` correcto | 2/2 casos |
| Defensa anti-inyección | Efectiva en el caso testeado |
| Multi-intención | Manejado correctamente (D08) |
| Mejoras implementadas | 4 |
| Costo total de auditoría | ~USD 1.80 (~96 llamadas API) |

---

## 9. Archivos generados

| Archivo | Contenido |
|---|---|
| `tests/corpus_testing.py` | Corpus de 43 mensajes en 4 tiers con anotaciones de categoría esperada |
| `tests/runner_mock.py` | Runner del corpus completo con LLM mockeado |
| `tests/runner_real.py` | Runner contra API real + experimento A/B de `generar_respuesta` |
| `tests/resultado_mock.json` | Resultados detallados de la corrida mock (43 mensajes) |
| `tests/resultado_real.json` | Resultados detallados de la corrida real (16 ejecuciones) + comparación A/B |
