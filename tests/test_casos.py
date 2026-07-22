import re

from coris_agent import casos as modulo_casos
from coris_agent.casos import CASO_SEMILLA, CASOS_SEMILLA, AlmacenCasos

FORMATO_ID = re.compile(r"^COR-2026-\d{4}$")


def test_registrar_genera_id_con_formato(almacen):
    caso = almacen.registrar_caso({"resumen": "Accidente en Madrid"})
    assert FORMATO_ID.match(caso["numero_caso"])
    assert caso["estado"] == "abierto"
    assert caso["descripcion"] == "Accidente en Madrid"


def test_ids_unicos(almacen):
    ids = {almacen.registrar_caso({"resumen": "x"})["numero_caso"] for _ in range(50)}
    assert len(ids) == 50


def test_caso_semilla_del_enunciado_existe(almacen):
    resultado = almacen.buscar_caso("COR-2026-0892")
    assert resultado["encontrado"] is True
    assert resultado["estado"] == CASO_SEMILLA["estado"]


def test_buscar_caso_inexistente(almacen):
    resultado = almacen.buscar_caso("COR-2026-0001")
    assert resultado["encontrado"] is False


def test_buscar_normaliza_mayusculas_y_espacios(almacen):
    resultado = almacen.buscar_caso("  cor-2026-0892 ")
    assert resultado["encontrado"] is True


def test_datos_extra_se_guardan(almacen):
    caso = almacen.registrar_caso(
        {"resumen": "x", "nombre": "Andrea", "ubicacion": "Madrid", "urgente": True}
    )
    assert caso["datos"]["nombre"] == "Andrea"
    assert caso["datos"]["urgente"] is True


def test_persistencia_en_archivo(tmp_path):
    ruta = tmp_path / "casos.json"
    a1 = AlmacenCasos(ruta_archivo=str(ruta))
    caso = a1.registrar_caso({"resumen": "persistente"})

    a2 = AlmacenCasos(ruta_archivo=str(ruta))
    assert a2.buscar_caso(caso["numero_caso"])["encontrado"] is True


def test_todas_las_semillas_estan_disponibles(almacen):
    """Cobertura realista de buscar_caso: 3 semillas con estados distintos."""
    assert len(CASOS_SEMILLA) >= 3
    estados = set()
    for semilla in CASOS_SEMILLA:
        resultado = almacen.buscar_caso(semilla["numero_caso"])
        assert resultado["encontrado"] is True
        estados.add(resultado["estado"])
    assert len(estados) >= 3  # en_proceso / autorizado / cerrado


def test_colision_de_id_reintenta_hasta_encontrar_libre(almacen, monkeypatch):
    """Si el ID sorteado ya existe (la semilla 0892), debe re-sortear."""
    secuencia = iter([892, 892, 7777])  # dos colisiones con la semilla, luego libre
    monkeypatch.setattr(
        modulo_casos.random, "randint", lambda a, b: next(secuencia)
    )
    caso = almacen.registrar_caso({"resumen": "colisión forzada"})
    assert caso["numero_caso"] == "COR-2026-7777"


def test_corridas_sucesivas_no_colisionan_con_casos_persistidos(tmp_path):
    """Simula dos ejecuciones del agente compartiendo el mismo casos.json."""
    ruta = str(tmp_path / "casos.json")
    ids: set[str] = set()

    a1 = AlmacenCasos(ruta_archivo=ruta)
    for _ in range(30):
        ids.add(a1.registrar_caso({"resumen": "corrida 1"})["numero_caso"])

    a2 = AlmacenCasos(ruta_archivo=ruta)  # segunda "ejecución" del proceso
    for _ in range(30):
        ids.add(a2.registrar_caso({"resumen": "corrida 2"})["numero_caso"])

    assert len(ids) == 60  # ninguna colisión entre corridas
    # Y todos los de la corrida 1 siguen recuperables desde la corrida 2.
    for numero in ids:
        assert a2.buscar_caso(numero)["encontrado"] is True


def test_archivo_corrupto_no_rompe(tmp_path):
    ruta = tmp_path / "casos.json"
    ruta.write_text("{esto no es json", encoding="utf-8")
    almacen = AlmacenCasos(ruta_archivo=str(ruta))
    assert almacen.buscar_caso("COR-2026-0892")["encontrado"] is True
