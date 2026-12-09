"""El mismo mes de otros años acepta días sueltos que falten."""
from datetime import date

import extras
from conftest import fichero_omie
import omieporra as o


def test_falta_un_dia_y_se_usa_el_resto(monkeypatch):
    monkeypatch.setattr(extras, "otra_version", lambda dia: None)
    descargar = lambda dia, sesion: None if dia.day == 27 else fichero_omie(dia, [float(dia.day)] * 24)  # noqa: E731
    r = extras.otros_anios(2026, 11, descargar, o.leer_fichero_omie, cuantos=1)
    assert r[0]["anio"] == 2025 and r[0]["faltan"] == [27] and len(r[0]["dias"]) == 29


def test_si_faltan_demasiados_dias_se_omite(monkeypatch):
    monkeypatch.setattr(extras, "otra_version", lambda dia: None)
    descargar = lambda dia, sesion: None if dia.day > 20 else fichero_omie(dia, [50.0] * 24)  # noqa: E731
    assert extras.otros_anios(2026, 11, descargar, o.leer_fichero_omie, cuantos=1) == []


def test_fechas_de_la_tabla():
    import pandas as pd
    assert extras.fechas_de(pd.DataFrame({"Fecha": [date(2026, 12, 1), "2026-12-02"]})) == [date(2026, 12, 1), date(2026, 12, 2)]
