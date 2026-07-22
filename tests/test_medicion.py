from types import SimpleNamespace

from coris_agent.medicion import ClienteInstrumentado, Metricas


class _ClienteBase:
    def __init__(self):
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        return SimpleNamespace(
            content=[],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=100, output_tokens=25),
        )


def test_acumula_llamadas_y_tokens():
    cliente = ClienteInstrumentado(_ClienteBase())
    cliente.messages.create(model="x", max_tokens=1, messages=[])
    cliente.messages.create(model="x", max_tokens=1, messages=[])

    m = cliente.metricas
    assert m.llamadas_api == 2
    assert m.input_tokens == 200
    assert m.output_tokens == 50
    assert m.segundos >= 0


def test_delta_entre_snapshots_mide_por_mensaje():
    cliente = ClienteInstrumentado(_ClienteBase())
    cliente.messages.create(model="x", max_tokens=1, messages=[])
    antes = cliente.metricas.copia()
    cliente.messages.create(model="x", max_tokens=1, messages=[])

    delta = cliente.metricas.delta_desde(antes)
    assert delta.llamadas_api == 1
    assert delta.input_tokens == 100


def test_respuesta_sin_usage_no_rompe():
    class SinUsage:
        def __init__(self):
            self.messages = SimpleNamespace(
                create=lambda **kw: SimpleNamespace(content=[], stop_reason="end_turn")
            )

    cliente = ClienteInstrumentado(SinUsage())
    cliente.messages.create(model="x", max_tokens=1, messages=[])
    assert cliente.metricas.llamadas_api == 1
    assert cliente.metricas.input_tokens == 0


def test_excepcion_igual_cuenta_la_llamada():
    class Roto:
        def __init__(self):
            def _boom(**kw):
                raise ConnectionError("x")

            self.messages = SimpleNamespace(create=_boom)

    cliente = ClienteInstrumentado(Roto())
    try:
        cliente.messages.create(model="x", max_tokens=1, messages=[])
    except ConnectionError:
        pass
    assert cliente.metricas.llamadas_api == 1


def test_resumen_legible():
    m = Metricas(llamadas_api=3, input_tokens=1000, output_tokens=200, segundos=4.5)
    r = m.resumen()
    assert "3 llamadas" in r and "1000 tokens in" in r and "4.5s" in r
