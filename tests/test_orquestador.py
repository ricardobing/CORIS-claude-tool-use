"""Tests del loop de Tool Use con cliente falso (sin API real)."""

import json

import pytest

from coris_agent import config, tools
from coris_agent.orquestador import RESPUESTA_CONTINGENCIA, procesar_mensaje
from tests.conftest import ClienteFalso, bloque_texto, bloque_tool_use, respuesta_api


@pytest.fixture
def clasificador_falso(monkeypatch):
    """Evita que las tools con LLM interno (clasificador y redactor) llamen a
    la API dentro del loop: el ClienteFalso del orquestador guioniza solo las
    respuestas del loop principal."""

    def _fake_clasificar(texto, cliente):
        return {
            "categoria": "SOLICITUD_NUEVA",
            "confianza": 0.95,
            "resumen": "Accidente en Madrid",
            "requiere_revision": False,
            "mensaje_vacio": False,
            "senales": {},
        }

    def _fake_redactar(categoria, datos, mensaje_original, cliente):
        from coris_agent.respuestas import RespuestaGenerada, generar_respuesta

        return RespuestaGenerada(
            texto=generar_respuesta(categoria, datos), origen="plantilla",
            motivo_plantilla="test",
        )

    monkeypatch.setattr(tools, "clasificar_mensaje", _fake_clasificar)
    monkeypatch.setattr(tools, "generar_respuesta_llm", _fake_redactar)


def test_flujo_completo_solicitud_nueva(almacen, clasificador_falso):
    respuesta_final = "Hola Andrea: tu caso quedó registrado."
    cliente = ClienteFalso(
        [
            respuesta_api(
                [bloque_tool_use("clasificar_mensaje", {"texto": "..."}, "t1")],
                stop_reason="tool_use",
            ),
            respuesta_api(
                [bloque_tool_use("registrar_caso", {"resumen": "Accidente"}, "t2")],
                stop_reason="tool_use",
            ),
            respuesta_api(
                [
                    bloque_tool_use(
                        "generar_respuesta",
                        {"categoria": "SOLICITUD_NUEVA", "datos": {"nombre": "Andrea"}},
                        "t3",
                    )
                ],
                stop_reason="tool_use",
            ),
            respuesta_api([bloque_texto(respuesta_final)]),
        ]
    )

    resultado = procesar_mensaje("tuve un accidente", cliente=cliente, almacen=almacen)

    assert resultado.error is None
    assert resultado.respuesta == respuesta_final
    assert [c.nombre for c in resultado.traza] == [
        "clasificar_mensaje",
        "registrar_caso",
        "generar_respuesta",
    ]
    assert resultado.clasificacion["categoria"] == "SOLICITUD_NUEVA"
    # El tool_result de registrar_caso contiene un ID con formato correcto.
    registro = json.loads(resultado.traza[1].resultado)
    assert registro["numero_caso"].startswith("COR-2026-")


def test_tools_paralelas_devuelven_resultados_en_un_solo_mensaje(almacen):
    cliente = ClienteFalso(
        [
            respuesta_api(
                [
                    bloque_tool_use("buscar_caso", {"numero_caso": "COR-2026-0892"}, "a"),
                    bloque_tool_use("buscar_caso", {"numero_caso": "COR-2026-0001"}, "b"),
                ],
                stop_reason="tool_use",
            ),
            respuesta_api([bloque_texto("listo")]),
        ]
    )
    resultado = procesar_mensaje("dos casos", cliente=cliente, almacen=almacen)

    assert resultado.error is None
    # La segunda llamada a la API recibe UN mensaje user con DOS tool_result.
    mensajes = cliente.llamadas[1]["messages"]
    ultimo = mensajes[-1]
    assert ultimo["role"] == "user"
    tipos = [b["type"] for b in ultimo["content"]]
    assert tipos == ["tool_result", "tool_result"]
    assert {b["tool_use_id"] for b in ultimo["content"]} == {"a", "b"}


def test_tool_desconocida_devuelve_is_error_y_el_loop_sigue(almacen):
    cliente = ClienteFalso(
        [
            respuesta_api(
                [bloque_tool_use("tool_inexistente", {}, "x")], stop_reason="tool_use"
            ),
            respuesta_api([bloque_texto("me recuperé")]),
        ]
    )
    resultado = procesar_mensaje("hola", cliente=cliente, almacen=almacen)

    assert resultado.respuesta == "me recuperé"
    assert resultado.traza[0].es_error is True
    bloque = cliente.llamadas[1]["messages"][-1]["content"][0]
    assert bloque["is_error"] is True


def test_limite_de_iteraciones_corta_el_loop(almacen):
    guion = [
        respuesta_api(
            [bloque_tool_use("buscar_caso", {"numero_caso": "COR-2026-0892"}, f"i{i}")],
            stop_reason="tool_use",
        )
        for i in range(config.MAX_ITERACIONES + 5)
    ]
    cliente = ClienteFalso(guion)
    resultado = procesar_mensaje("loop", cliente=cliente, almacen=almacen)

    assert "iteraciones" in resultado.error
    assert resultado.respuesta == RESPUESTA_CONTINGENCIA
    assert len(cliente.llamadas) == config.MAX_ITERACIONES


def test_pause_turn_reenvia_y_continua(almacen):
    """El loop debe reanudar un turno pausado por tools server-side."""
    cliente = ClienteFalso(
        [
            respuesta_api([bloque_texto("trabajo parcial...")], stop_reason="pause_turn"),
            respuesta_api([bloque_texto("respuesta final")]),
        ]
    )
    resultado = procesar_mensaje("hola", cliente=cliente, almacen=almacen)

    assert resultado.error is None
    assert resultado.respuesta == "respuesta final"
    # La reanudación reenvía el turno del assistant tal cual (sin mensaje extra).
    mensajes = cliente.llamadas[1]["messages"]
    assert mensajes[-1]["role"] == "assistant"
    assert len(cliente.llamadas) == 2


def test_max_tokens_devuelve_texto_parcial_y_marca_error(almacen):
    cliente = ClienteFalso(
        [respuesta_api([bloque_texto("respuesta trunc")], stop_reason="max_tokens")]
    )
    resultado = procesar_mensaje("hola", cliente=cliente, almacen=almacen)

    assert resultado.respuesta == "respuesta trunc"
    assert resultado.error is not None
    assert "max_tokens" in resultado.error


def test_refusal_devuelve_respuesta_de_contingencia(almacen):
    cliente = ClienteFalso([respuesta_api([], stop_reason="refusal")])
    resultado = procesar_mensaje("x", cliente=cliente, almacen=almacen)
    assert resultado.error is not None
    assert resultado.respuesta == RESPUESTA_CONTINGENCIA


def test_mensaje_viaja_delimitado_como_datos(almacen):
    cliente = ClienteFalso([respuesta_api([bloque_texto("ok")])])
    procesar_mensaje("hola mundo", cliente=cliente, almacen=almacen)
    contenido = cliente.llamadas[0]["messages"][0]["content"]
    assert "<mensaje_entrante>" in contenido
    assert "hola mundo" in contenido


def test_end_turn_sin_texto_usa_contingencia(almacen):
    """Cuando el modelo termina sin texto, se usa RESPUESTA_CONTINGENCIA."""
    cliente = ClienteFalso([respuesta_api([], stop_reason="end_turn")])
    resultado = procesar_mensaje("hola", cliente=cliente, almacen=almacen)
    assert resultado.respuesta == RESPUESTA_CONTINGENCIA


def test_flujo_seguimiento_caso_no_encontrado(almacen, clasificador_falso):
    """SEGUIMIENTO con caso inexistente: buscar -> no encontrado -> respuesta."""
    import coris_agent.tools as tools_mod

    original = tools_mod.clasificar_mensaje
    tools_mod.clasificar_mensaje = lambda t, c: {
        "categoria": "SEGUIMIENTO",
        "confianza": 0.9,
        "resumen": "Seguimiento de caso inexistente",
        "requiere_revision": False,
        "mensaje_vacio": False,
        "senales": {},
    }
    try:
        cliente = ClienteFalso(
            [
                respuesta_api(
                    [bloque_tool_use("clasificar_mensaje", {"texto": "..."}, "t1")],
                    stop_reason="tool_use",
                ),
                respuesta_api(
                    [bloque_tool_use("buscar_caso", {"numero_caso": "COR-2026-9999"}, "t2")],
                    stop_reason="tool_use",
                ),
                respuesta_api(
                    [
                        bloque_tool_use(
                            "generar_respuesta",
                            {
                                "categoria": "SEGUIMIENTO",
                                "datos": {
                                    "numero_caso": "COR-2026-9999",
                                    "caso_encontrado": False,
                                },
                            },
                            "t3",
                        )
                    ],
                    stop_reason="tool_use",
                ),
                respuesta_api([bloque_texto("ok")]),
            ]
        )
        resultado = procesar_mensaje(
            "caso COR-2026-9999", cliente=cliente, almacen=almacen
        )
        assert resultado.error is None
        traza_buscar = [t for t in resultado.traza if t.nombre == "buscar_caso"]
        assert traza_buscar
        assert "encontrado" in traza_buscar[0].resultado.lower()
    finally:
        tools_mod.clasificar_mensaje = original


def test_tool_conocida_con_error_real_loop_continua(almacen):
    """El loop sigue si una tool conocida devuelve is_error=True (ej: excepción)."""
    import coris_agent.tools as tools_mod

    original = tools_mod.clasificar_mensaje

    def _clasif_rota(t, c):
        raise RuntimeError("error simulado en clasificador")

    tools_mod.clasificar_mensaje = _clasif_rota
    try:
        cliente = ClienteFalso(
            [
                respuesta_api(
                    [bloque_tool_use("clasificar_mensaje", {"texto": "x"}, "t1")],
                    stop_reason="tool_use",
                ),
                respuesta_api([bloque_texto("me recuperé del error")]),
            ]
        )
        resultado = procesar_mensaje("hola", cliente=cliente, almacen=almacen)
        assert resultado.traza[0].es_error is True
        assert "recuperé" in resultado.respuesta
    finally:
        tools_mod.clasificar_mensaje = original
