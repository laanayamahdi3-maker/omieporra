"""Lectura de los datos públicos de Red Eléctrica (sin conexión: respuestas de ejemplo)."""
import fuentes_ree as ree


def serie(tecnologia, tipo, valores):
    return {"type": tecnologia, "attributes": {"type": tipo, "values": [
        {"value": v, "datetime": f"2026-11-0{i + 1}T00:00:00.000+01:00"} for i, v in enumerate(valores)]}}


RESPUESTA = {"included": [
    serie("Eólica", "Renovable", [400_000, 100_000]),
    serie("Solar fotovoltaica", "Renovable", [100_000, 100_000]),
    serie("Solar térmica", "Renovable", [5_000, 5_000]),
    serie("Ciclo combinado", "No-Renovable", [50_000, 200_000]),
    serie("Cogeneración", "No-Renovable", [40_000, 40_000]),
    serie("Generación total", "total", [595_000, 445_000]),
]}


def test_agrupa_tecnologias_y_calcula_renovable():
    dias = ree.leer_generacion(RESPUESTA)
    d = ree.resumen_dia(dias["2026-11-01"], 670_000)
    assert d["gen"]["Eólica"] == 400.0
    assert d["gen"]["Solar"] == 105.0  # fotovoltaica + térmica
    assert d["gen"]["Ciclo combinado (gas)"] == 50.0
    assert d["gen"]["Otras"] == 40.0  # cogeneración
    assert d["gen"]["Nuclear"] == 0.0
    assert d["renovable"] == round(505_000 / 595_000, 4)
    assert d["demanda"] == 670.0


def test_lee_la_demanda():
    respuesta = {"included": [serie("Demanda", None, [670_000, 680_000])]}
    assert ree.leer_demanda(respuesta) == {"2026-11-01": 670_000, "2026-11-02": 680_000}


def test_si_ree_falla_usa_lo_guardado(monkeypatch, tmp_path):
    import requests
    from datetime import date
    monkeypatch.setattr(ree, "CARPETA", tmp_path)
    (tmp_path / "2026-12.json").write_text('{"2026-12-01": {"gen": {}, "renovable": 0.5}}', encoding="utf-8")
    def falla(anio, mes):
        raise requests.ConnectionError("sin red")
    monkeypatch.setattr(ree, "descargar_mes", falla)
    assert ree.datos_mes(2026, 12, date(2026, 12, 9)) == {"2026-12-01": {"gen": {}, "renovable": 0.5}}


def test_mes_completo_no_se_vuelve_a_descargar(monkeypatch, tmp_path):
    import json
    from datetime import date
    monkeypatch.setattr(ree, "CARPETA", tmp_path)
    guardado = {f"2026-11-{d:02d}": {"gen": {}, "renovable": 0.5} for d in range(1, 31)}
    (tmp_path / "2026-11.json").write_text(json.dumps(guardado), encoding="utf-8")
    monkeypatch.setattr(ree, "descargar_mes", lambda a, m: (_ for _ in ()).throw(AssertionError("no debería descargar")))
    assert ree.datos_mes(2026, 11, date(2026, 12, 9)) == guardado
