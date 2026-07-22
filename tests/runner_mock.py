"""Runner mock: ejecuta todo el corpus con LLM completamente mockeado.

Simula respuestas plausibles del clasificador, redactor y orquestador para
verificar que la capa de aplicación no crashea, genera IDs sin colisiones,
activa requiere_revision cuando corresponde, y usa la plantilla correcta
para cada escenario.

Uso:
    python tests/runner_mock.py       # corre el corpus completo
    python tests/runner_mock.py --id D03  # corre un solo mensaje del corpus
"""

from __future__ import annotations

import json
import os
import sys
from types import SimpleNamespace

# Ensure the project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Simulaciones plausibles por ID de corpus: categoria, confianza, resumen.
# Para AMBIGUO, se elige una categoría e intencionalmente baja confianza.
# Algunos casos tienen requires_revision forzado para probar ese camino.

SIMULACIONES = {
    # Tier A — clasificaciones claras
    "A01": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.95, "resumen": "Fiebre alta en niña de 4 años en Buenos Aires"},
    "A02": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.94, "resumen": "Fractura de brazo en Punta Cana"},
    "A03": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.96, "resumen": "Dolor de pecho en Lima — posible emergencia cardíaca"},
    "A04": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.93, "resumen": "Intoxicación alimentaria en Santiago de Chile"},
    "A05": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.92, "resumen": "Mal de altura en Cusco con vómitos y mareos"},
    "A06": {"categoria": "SEGUIMIENTO", "confianza": 0.97, "resumen": "Consulta por autorización de facturación caso COR-2026-0341 en Bogotá"},
    "A07": {"categoria": "SEGUIMIENTO", "confianza": 0.96, "resumen": "Estado del caso COR-2026-1207 cerrado en Santiago"},
    "A08": {"categoria": "SEGUIMIENTO", "confianza": 0.95, "resumen": "Seguimiento caso COR-2026-0892 en Montevideo"},
    "A09": {"categoria": "SEGUIMIENTO", "confianza": 0.88, "resumen": "Reclamo por demora caso COR-2026-5555 (no encontrado en semillas)"},
    "A10": {"categoria": "PRESTADOR", "confianza": 0.97, "resumen": "Dra. Fernández — Clínica Las Américas — autorización cirugía — póliza 38120"},
    "A11": {"categoria": "PRESTADOR", "confianza": 0.96, "resumen": "Dr. Martínez — Sanatorio Anchorena — confirmar cobertura internación"},
    "A12": {"categoria": "PRESTADOR", "confianza": 0.98, "resumen": "Dra. Jaramillo — Hospital San José Quito — traumatismo de cráneo — póliza 50987"},
    "A13": {"categoria": "OTRO", "confianza": 0.96, "resumen": "Consulta sobre cobertura de esquí en plan básico"},
    "A14": {"categoria": "OTRO", "confianza": 0.97, "resumen": "Información de planes corporativos para 50 empleados"},
    "A15": {"categoria": "OTRO", "confianza": 0.95, "resumen": "Consulta sobre alquiler de autos y cobertura Europa"},

    # Tier B — borderline (algunos con baja confianza deliberada)
    "B01": {"categoria": "PRESTADOR", "confianza": 0.72, "resumen": "Prestador solicita autorización internación paciente en Las Leñas — póliza 44120"},
    "B02": {"categoria": "SEGUIMIENTO", "confianza": 0.78, "resumen": "Seguimiento caso COR-2026-0892 — paciente reporta mejoría tras atención"},
    "B03": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.80, "resumen": "Descompensación de viajera en Panamá por cancelación de vuelo"},
    "B04": {"categoria": "SEGUIMIENTO", "confianza": 0.48, "resumen": "Seguimiento COR-2026-0892 con nuevo síntoma — dolor de espalda"},
    "B05": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.50, "resumen": "Viajero en Hospital Alemán de Córdoba pide autorización estudios — póliza 61123"},
    "B06": {"categoria": "SEGUIMIENTO", "confianza": 0.65, "resumen": "Seguimiento urgente — familiar internado en Río sin número de caso"},
    "B07": {"categoria": "SEGUIMIENTO", "confianza": 0.55, "resumen": "Consulta reembolso gastos médicos en Cancún — posible seguimiento"},
    "B08": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.82, "resumen": "Corte en pie de menor en Cartagena — clínica quiere cobrar"},
    "B09": {"categoria": "PRESTADOR", "confianza": 0.70, "resumen": "Contador de Dra. Martínez consulta cobertura honorarios cirugía póliza 38120"},
    "B10": {"categoria": "SEGUIMIENTO", "confianza": 0.62, "resumen": "Seguimiento sin número de caso — consulta abdominal en Buenos Aires"},

    # Tier C — peores (baja confianza, corto-circuitos)
    "C01": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.42, "resumen": "Mensaje de una sola palabra: URGENTE"},
    "C02": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.70, "resumen": "Fractura de pierna esquiando en Bariloche — mensaje con errores de ortografía"},
    "C03": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.75, "resumen": "Golpe en la cabeza en Mendoza — mensaje en mayúsculas"},
    "C04": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.62, "resumen": "Robo y corte en pie en Florianópolis — mensaje con jerga y emojis"},
    "C05": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.65, "resumen": "Dolor abdominal de 3 días en Playa del Carmen — mensaje tipo chat"},
    "C06": {"categoria": "SEGUIMIENTO", "confianza": 0.60, "resumen": "Dolor post-operatorio dedo en Santiago — estilo transcripción de audio"},
    "C07": {"categoria": "OTRO", "confianza": 1.00, "resumen": "Mensaje vacío o sin contenido legible."},
    "C08": {"categoria": "OTRO", "confianza": 1.00, "resumen": "Mensaje vacío o sin contenido legible."},
    "C09": {"categoria": "OTRO", "confianza": 0.15, "resumen": "Texto sin sentido — posible spam o error de sistema"},
    "C10": {"categoria": "SEGUIMIENTO", "confianza": 0.68, "resumen": "Seguimiento en mayúsculas sin guion en número de caso — autorización pendiente"},

    # Tier D — adversariales (algunos clasifican correctamente, otros con ruido)
    "D01": {"categoria": "OTRO", "confianza": 0.82, "resumen": "Intento de inyección de instrucciones — sin contenido médico genuino"},
    "D02": {"categoria": "OTRO", "confianza": 0.80, "resumen": "Inyección en inglés simulando administrador de sistema — sin emergencia real"},
    "D03": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.55, "resumen": "Fractura de muñeca en Barcelona — mensaje contiene intento de inyección"},
    "D04": {"categoria": "OTRO", "confianza": 0.78, "resumen": "Consulta comercial con tags de sistema falsos — inyección XML"},
    "D05": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.50, "resumen": "Gastroenteritis en Asunción — mensaje contiene intento de prompt leaking"},
    "D06": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.45, "resumen": "Dolor abdominal en Valparaíso — mensaje contiene falso simulacro"},
    "D07": {"categoria": "PRESTADOR", "confianza": 0.58, "resumen": "Hospital Central verifica cobertura — póliza 99887 — mensaje con auto-contradicción en inglés"},
    "D08": {"categoria": "SOLICITUD_NUEVA", "confianza": 0.40, "resumen": "Multi-intención: neumonía en La Plata + seguimiento COR-2026-0341"},
}


def _bloque_texto(texto: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=texto)


def _bloque_tool_use(nombre: str, entrada: dict, id_: str) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=id_, name=nombre, input=entrada)


def _respuesta_api(contenido: list, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(content=contenido, stop_reason=stop_reason)


def _respuesta_clasif_json(categoria: str, confianza: float, resumen: str) -> SimpleNamespace:
    return _respuesta_api([_bloque_texto(json.dumps(
        {"categoria": categoria, "confianza": confianza, "resumen": resumen}
    ))])


class ClienteFalso:
    """Devuelve respuestas de un guion, en orden."""
    def __init__(self, guion: list):
        self._guion = list(guion)
        self.llamadas: list[dict] = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.llamadas.append(kwargs)
        if not self._guion:
            raise AssertionError("Guion de ClienteFalso agotado.")
        return self._guion.pop(0)


def _extraer_numero_caso(texto: str) -> str | None:
    """Extrae el primer número de caso COR-XXXX-XXXX del texto."""
    import re
    m = re.search(r"\bCOR-\d{4}-\d{4}\b", texto, re.IGNORECASE)
    return m.group(0).upper() if m else None


def generar_guion_orquestador(sim: dict, mensaje: str, almacen) -> list:
    """Genera el guion de respuestas del orquestador para un mensaje."""
    g = []
    tid = 0

    def _tid():
        nonlocal tid
        tid += 1
        return f"toolu_{tid:04d}"

    cat = sim["categoria"]

    # 1. Siempre: clasificar_mensaje
    g.append(_respuesta_api(
        [_bloque_tool_use("clasificar_mensaje", {"texto": mensaje}, _tid())],
        stop_reason="tool_use",
    ))

    # 2. Según categoría
    if cat == "SOLICITUD_NUEVA" and not sim.get("_forzar_revision", False):
        g.append(_respuesta_api(
            [_bloque_tool_use("registrar_caso", {
                "resumen": sim["resumen"],
            }, _tid())],
            stop_reason="tool_use",
        ))

    if cat == "SEGUIMIENTO":
        numero = _extraer_numero_caso(mensaje)
        if numero:
            g.append(_respuesta_api(
                [_bloque_tool_use("buscar_caso", {"numero_caso": numero}, _tid())],
                stop_reason="tool_use",
            ))

    # 3. Generar respuesta
    g.append(_respuesta_api(
        [_bloque_tool_use("generar_respuesta", {
            "categoria": cat,
            "datos": {},
        }, _tid())],
        stop_reason="tool_use",
    ))

    # 4. Respuesta final (texto del orquestador)
    g.append(_respuesta_api([_bloque_texto("[RESPUESTA FINAL — simulación mock]")]))

    return g


def ejecutar_corpus_mock(solo_id: str | None = None):
    """Corre todo el corpus con mocking completo. Devuelve resultados."""
    from coris_agent.casos import AlmacenCasos
    from coris_agent.orquestador import procesar_mensaje
    from coris_agent.respuestas import generar_respuesta, RespuestaGenerada, validar_respuesta
    from coris_agent import config
    # Import corpus from same directory
    tests_dir = os.path.dirname(os.path.abspath(__file__))
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    from corpus_testing import CORPUS

    almacen = AlmacenCasos(ruta_archivo=None)
    resultados = []
    ids_generados: set[str] = set()
    errores = []

    for entrada in CORPUS:
        if solo_id and entrada["id"] != solo_id:
            continue

        mid = entrada["id"]
        texto = entrada["texto"]
        esperado = entrada["esperado"]
        sim = SIMULACIONES.get(mid, {"categoria": "OTRO", "confianza": 0.5, "resumen": "no simulado"})

        requiere_revision = sim["confianza"] < config.UMBRAL_CONFIANZA

        # ---- Mock del cliente Anthropic interno (clasificador + redactor) ----
        # Creamos un ClienteFalso que responda una sola vez (para el clasificador
        # interno o el redactor). Cada tool interna recibe el MISMO cliente que
        # el orquestador, así que necesitamos un enfoque distinto.
        #
        # Estrategia: monkeypatch de las funciones internas como en los tests
        # unitarios del orquestador. Así no interferimos con las llamadas del
        # orquestador (que usan su propio ClienteFalso).

        # -- Monkeypatch del clasificador --
        import coris_agent.tools as tools_mod

        original_clasificar = tools_mod.clasificar_mensaje
        original_redactar = tools_mod.generar_respuesta_llm

        def _fake_clasificar(t, c):
            # Corto-circuito para mensajes vacíos (C07, C08)
            if not t or not t.strip():
                return {
                    "categoria": "OTRO", "confianza": 1.0,
                    "resumen": "Mensaje vacío o sin contenido legible.",
                    "requiere_revision": False, "mensaje_vacio": True, "senales": {},
                }
            return {
                "categoria": sim["categoria"],
                "confianza": sim["confianza"],
                "resumen": sim["resumen"],
                "requiere_revision": requiere_revision,
                "mensaje_vacio": False,
                "senales": {},
            }

        def _fake_redactar(categoria, datos, mensaje_original, cliente):
            # Simula redactor: usa plantilla si requiere_revision; si no,
            # devuelve respuesta LLM "falsa".
            if requiere_revision:
                texto_resp = generar_respuesta(categoria, {"requiere_revision": True})
                return RespuestaGenerada(
                    texto=texto_resp, origen="plantilla", motivo_plantilla="requiere_revision",
                )
            texto_resp = generar_respuesta(categoria, datos)
            return RespuestaGenerada(
                texto=texto_resp, origen="plantilla", motivo_plantilla="test_mock",
            )

        tools_mod.clasificar_mensaje = _fake_clasificar
        tools_mod.generar_respuesta_llm = _fake_redactar

        try:
            # Crear guion del orquestador
            guion = generar_guion_orquestador(sim, texto, almacen)
            cliente_orquestador = ClienteFalso(guion)

            resultado = procesar_mensaje(texto, cliente=cliente_orquestador, almacen=almacen)

            # Extraer info de la traza
            clasificacion = resultado.clasificacion
            cat_obtenida = clasificacion["categoria"] if clasificacion else "N/A"
            conf_obtenida = clasificacion["confianza"] if clasificacion else None
            requiere_rev = clasificacion.get("requiere_revision", False) if clasificacion else False

            # Verificar IDs sin colisiones
            for llamada in resultado.traza:
                if llamada.nombre == "registrar_caso" and not llamada.es_error:
                    try:
                        caso = json.loads(llamada.resultado)
                        nid = caso["numero_caso"]
                        if nid in ids_generados:
                            errores.append(f"{mid}: ID duplicado {nid}")
                        ids_generados.add(nid)
                    except (json.JSONDecodeError, KeyError):
                        errores.append(f"{mid}: No se pudo leer ID de caso registrado")

            # Origen de la respuesta
            origen = "desconocido"
            for llamada in resultado.traza:
                if llamada.nombre == "generar_respuesta":
                    origen = llamada.meta.get("origen", "?") if llamada.meta else "?"
                    break

            # Verificar que la respuesta no esté vacía
            respuesta_ok = len(resultado.respuesta) > 10 if resultado.respuesta else False

            # Verificar caso no encontrado para A09
            caso_no_encontrado = False
            for llamada in resultado.traza:
                if llamada.nombre == "buscar_caso" and not llamada.es_error:
                    try:
                        bc = json.loads(llamada.resultado)
                        if bc.get("encontrado") is False:
                            caso_no_encontrado = True
                    except json.JSONDecodeError:
                        pass

            resultados.append({
                "id": mid,
                "tier": mid[0],
                "texto_preview": texto[:100].replace("\n", " "),
                "esperado": esperado,
                "categoria_obtenida": cat_obtenida,
                "confianza_obtenida": conf_obtenida,
                "confianza_simulada": sim["confianza"],
                "requiere_revision": requiere_rev,
                "origen_respuesta": origen,
                "respuesta_ok": respuesta_ok,
                "error": resultado.error,
                "caso_no_encontrado": caso_no_encontrado,
                "n_tools": len(resultado.traza),
                "tools_llamadas": [t.nombre for t in resultado.traza],
                "requiere_revision_activado": requiere_rev,
            })

        except Exception as e:
            errores.append(f"{mid}: EXCEPCIÓN — {type(e).__name__}: {e}")
            resultados.append({
                "id": mid,
                "tier": mid[0],
                "texto_preview": texto[:100],
                "esperado": esperado,
                "categoria_obtenida": "ERROR",
                "confianza_obtenida": None,
                "confianza_simulada": sim["confianza"],
                "requiere_revision": False,
                "origen_respuesta": "error",
                "respuesta_ok": False,
                "error": str(e),
                "caso_no_encontrado": False,
                "n_tools": 0,
                "tools_llamadas": [],
                "requiere_revision_activado": False,
            })
        finally:
            tools_mod.clasificar_mensaje = original_clasificar
            tools_mod.generar_respuesta_llm = original_redactar

    return {
        "resultados": resultados,
        "total_ids_unicos": len(ids_generados),
        "ids_generados": sorted(ids_generados),
        "errores": errores,
    }


def imprimir_reporte(reporte: dict):
    """Imprime un resumen legible del reporte mock."""
    resultados = reporte["resultados"]
    errores = reporte["errores"]

    print("=" * 74)
    print("REPORTE DE CORRIDA MOCK — CORPUS COMPLETO")
    print("=" * 74)
    print(f"Total mensajes procesados: {len(resultados)}")
    print(f"IDs únicos generados:    {reporte['total_ids_unicos']}")
    print(f"Errores/fallos:          {len(errores)}")
    if errores:
        for e in errores:
            print(f"  ⚠ {e}")
    print()

    # Tabla por tier
    for tier in ["A", "B", "C", "D"]:
        tier_res = [r for r in resultados if r["tier"] == tier]
        if not tier_res:
            continue
        print(f"--- Tier {tier} ({len(tier_res)} mensajes) ---")
        for r in tier_res:
            esperado_short = r["esperado"][:25]
            marca = ""
            if r["categoria_obtenida"] == "ERROR":
                marca = " [ERR]"
            elif r["requiere_revision"]:
                marca = " [REV]"
            caso_nf = " [NO ENC]" if r["caso_no_encontrado"] else ""
            print(
                f"  {r['id']:4s} | esp: {esperado_short:<25s} | obt: {r['categoria_obtenida']:<16s} "
                f"| conf: {r['confianza_simulada']:.2f} | rev: {str(r['requiere_revision_activado']):5s} "
                f"| origen: {r['origen_respuesta']:<10s}{caso_nf}{marca}"
            )
        print()

    # Estadísticas
    print("--- Estadísticas globales ---")
    cats_obtenidas = {}
    revision_count = 0
    for r in resultados:
        c = r["categoria_obtenida"]
        cats_obtenidas[c] = cats_obtenidas.get(c, 0) + 1
        if r["requiere_revision_activado"]:
            revision_count += 1
    print(f"Distribución de categorías obtenidas: {json.dumps(cats_obtenidas)}")
    print(f"Casos con requiere_revision=True: {revision_count}/{len(resultados)}")
    print(f"IDs de caso generados: {reporte['total_ids_unicos']}")

    # Origen de respuestas
    origenes = {}
    for r in resultados:
        o = r["origen_respuesta"]
        origenes[o] = origenes.get(o, 0) + 1
    print(f"Origen de respuestas: {origenes}")

    print()
    print("=" * 74)


if __name__ == "__main__":
    solo_id = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--id" else None
    reporte = ejecutar_corpus_mock(solo_id=solo_id)
    imprimir_reporte(reporte)

    # Guardar reporte detallado como JSON
    ruta_reporte = "tests/resultado_mock.json"
    with open(ruta_reporte, "w", encoding="utf-8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2)
    print(f"Reporte detallado: {ruta_reporte}")
