"""El modelo: aprende la relación entre tiempo y precio y la aplica a los días que faltan."""
from datetime import date, timedelta

import prevision


def tiempo_y_precios(dias=60, desde=date(2026, 10, 1)):
    """Días inventados en los que el precio sigue exactamente: 300 − 5·viento − 2·sol − 20·finde."""
    tiempo, precios = {}, {}
    for i in range(dias):
        f = (desde + timedelta(days=i)).isoformat()
        t = {"viento": 10 + (i * 7) % 25, "sol": 5 + (i * 3) % 10}
        tiempo[f] = t
        precios[f] = 300 - 5 * t["viento"] - 2 * t["sol"] - (20 if date.fromisoformat(f).weekday() >= 5 else 0)
    return tiempo, precios


def test_aprende_los_coeficientes():
    tiempo, precios = tiempo_y_precios()
    coef, error, n = prevision.entrenar(precios, tiempo, date(2026, 12, 1))
    assert [round(c, 3) for c in coef] == [300, -5, -2, -20]
    assert error < 0.01 and n == 60


def test_necesita_al_menos_30_dias():
    tiempo, precios = tiempo_y_precios(dias=20)
    try:
        prevision.entrenar(precios, tiempo, date(2026, 12, 1))
    except ValueError:
        return
    raise AssertionError("debería pedir más días")


def test_media_del_mes_usa_reales_prevision_y_normal():
    coef = [100.0, 0.0, 0.0, 0.0]  # el modelo siempre dice 100
    precios = {"2026-12-01": 200.0}
    previsto = {"2026-12-02": {"viento": 10, "sol": 5}}
    media, cuenta = prevision.media_del_mes(2026, 12, precios, coef, previsto, {"viento": 10, "sol": 5})
    assert cuenta == {"reales": 1, "previstos": 1, "normales": 29}
    assert media == round((200 + 100 * 30) / 31, 2)


def test_lee_el_tiempo_de_open_meteo():
    viento = [{"hourly": {"time": ["2026-12-09T00:00", "2026-12-09T01:00"], "wind_speed_100m": [10, 20]}},
              {"hourly": {"time": ["2026-12-09T00:00"], "wind_speed_100m": [30]}}]
    sol = [{"daily": {"time": ["2026-12-09"], "shortwave_radiation_sum": [8.0]}}]
    assert prevision.leer_tiempo(viento, sol) == {"2026-12-09": {"viento": 20.0, "sol": 8.0}}


def test_rival_fijado(monkeypatch, tmp_path):
    monkeypatch.setattr(prevision, "CARPETA_MODELO", tmp_path)
    assert prevision.rival_del_mes("2027-01") is None
    (tmp_path / "2027-01.json").write_text('{"prediccion": 175.8, "calculado": "2026-12-31"}', encoding="utf-8")
    assert prevision.rival_del_mes("2027-01")["apuesta"] == 175.8
