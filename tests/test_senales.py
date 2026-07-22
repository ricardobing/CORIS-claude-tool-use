from coris_agent.senales import extraer_senales


def test_detecta_numero_de_caso():
    s = extraer_senales("Llamo por el caso COR-2026-0892 abierto el martes")
    assert s["numeros_caso"] == ["COR-2026-0892"]
    assert s["menciona_caso_existente"] is True


def test_numero_de_caso_case_insensitive():
    s = extraer_senales("mi caso es cor-2026-1234")
    assert s["numeros_caso"] == ["COR-2026-1234"]


def test_detecta_senales_de_prestador_y_poliza():
    s = extraer_senales(
        "Soy el Dr. Ramírez del Hospital Británico, tengo un paciente de "
        "ustedes, código póliza 77421"
    )
    assert s["menciona_prestador"] is True
    assert "dr" in s["terminos_prestador"]
    assert "hospital" in s["terminos_prestador"]
    assert s["codigo_poliza"] == "77421"


def test_detecta_urgencia():
    s = extraer_senales("tuve un accidente, necesito atención médica urgente")
    assert s["menciona_urgencia"] is True
    assert "accidente" in s["terminos_urgencia"]


def test_mensaje_sin_senales():
    s = extraer_senales("Quisiera saber los países donde tienen cobertura")
    assert s["menciona_caso_existente"] is False
    assert s["menciona_prestador"] is False
    assert s["menciona_urgencia"] is False
    assert s["codigo_poliza"] is None


def test_texto_vacio_o_none():
    for texto in ("", None):
        s = extraer_senales(texto)
        assert s["numeros_caso"] == []
        assert s["menciona_prestador"] is False
