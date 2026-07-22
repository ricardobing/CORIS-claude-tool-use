import pytest

from coris_agent import config
from coris_agent.clasificador import clasificar_mensaje
from tests.conftest import ClienteFalso, respuesta_clasificacion_json


def test_mensaje_vacio_no_llama_a_la_api():
    resultado = clasificar_mensaje("   ", cliente=None)  # None: si llamara, explota
    assert resultado["categoria"] == "OTRO"
    assert resultado["mensaje_vacio"] is True


def test_clasificacion_normal():
    cliente = ClienteFalso(
        [respuesta_clasificacion_json("SOLICITUD_NUEVA", 0.95, "Accidente en Madrid")]
    )
    resultado = clasificar_mensaje("tuve un accidente en Madrid", cliente)
    assert resultado["categoria"] == "SOLICITUD_NUEVA"
    assert resultado["confianza"] == 0.95
    assert resultado["resumen"] == "Accidente en Madrid"
    assert resultado["requiere_revision"] is False


def test_baja_confianza_marca_revision():
    cliente = ClienteFalso([respuesta_clasificacion_json("OTRO", 0.4, "Ambiguo")])
    resultado = clasificar_mensaje("mensaje raro", cliente)
    assert resultado["confianza"] < config.UMBRAL_CONFIANZA
    assert resultado["requiere_revision"] is True


def test_confianza_fuera_de_rango_se_acota():
    cliente = ClienteFalso([respuesta_clasificacion_json("OTRO", 1.7, "x")])
    resultado = clasificar_mensaje("hola", cliente)
    assert resultado["confianza"] == 1.0


def test_senales_viajan_como_contexto_a_la_llamada():
    cliente = ClienteFalso([respuesta_clasificacion_json("SEGUIMIENTO", 0.9, "x")])
    clasificar_mensaje("caso COR-2026-0892", cliente)
    contenido = cliente.llamadas[0]["messages"][0]["content"]
    assert "COR-2026-0892" in contenido
    assert "<mensaje_viajero>" in contenido


def test_usa_modelo_clasificador_y_structured_output():
    cliente = ClienteFalso([respuesta_clasificacion_json()])
    clasificar_mensaje("hola", cliente)
    llamada = cliente.llamadas[0]
    assert llamada["model"] == config.MODELO_CLASIFICADOR
    assert llamada["output_config"]["format"]["type"] == "json_schema"


def test_resumen_multilinea_se_reduce_a_una_linea():
    cliente = ClienteFalso(
        [respuesta_clasificacion_json("OTRO", 0.9, "línea uno\nlínea dos")]
    )
    resultado = clasificar_mensaje("hola", cliente)
    assert resultado["resumen"] == "línea uno"


def test_palabra_urgencia_sola_no_llama_api_y_marca_revision():
    """'URGENTE' solo -> SOLICITUD_NUEVA con baja confianza, sin gastar API."""
    for palabra in ("URGENTE", "urGente", "  EMERGENCIA "):
        resultado = clasificar_mensaje(palabra, cliente=None)
        assert resultado["categoria"] == "SOLICITUD_NUEVA"
        assert resultado["confianza"] == 0.4
        assert resultado["requiere_revision"] is True
        assert resultado["mensaje_vacio"] is False


def test_palabra_suelta_no_urgencia_si_llama_api():
    """'GRACIAS' sola no es urgencia, debe seguir el flujo normal (API)."""
    cliente = ClienteFalso([respuesta_clasificacion_json("OTRO", 0.9, "Saludo")])
    resultado = clasificar_mensaje("GRACIAS", cliente)
    assert resultado["categoria"] == "OTRO"
    assert len(cliente.llamadas) == 1
