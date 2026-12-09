"""Lectura de los ficheros de OMIE y cálculo de la media del mes."""
import json
from datetime import date, datetime
from pathlib import Path

import pytest

import omieporra as o
from conftest import fichero_omie

DIA = date(2026, 12, 1)


@pytest.mark.parametrize("periodos", [23, 24, 25, 92, 96, 100])
def test_lee_cualquier_numero_de_periodos(periodos):
    precios = o.leer_fichero_omie(fichero_omie(DIA, [50.0] * periodos), DIA)
    assert len(precios) == periodos


def test_lee_decimales_con_coma():
    texto = "MARGINALPDBC;\n2026;12;01;1;10,5;12,25;\n*\n"
    assert o.leer_fichero_omie(texto, DIA) == [12.25]  # la 6ª columna es España


def test_rechaza_una_pagina_de_error():
    with pytest.raises(o.ErrorOmie):
        o.leer_fichero_omie("<html>Error</html>", DIA)


def test_rechaza_datos_de_otro_dia():
    with pytest.raises(o.ErrorOmie):
        o.leer_fichero_omie(fichero_omie(date(2026, 12, 2), [50.0] * 96), DIA)


def test_media_del_mes_es_la_media_de_las_medias_diarias(monkeypatch):
    precios = {1: [100.0] * 96, 2: [50.0] * 48 + [150.0] * 48, 3: [10.0] * 92}
    monkeypatch.setattr(o, "descargar_dia", lambda dia, sesion: fichero_omie(dia, precios[dia.day]) if dia.day in precios else None)
    ahora = datetime(2026, 12, 2, 18, 0, tzinfo=o.ZONA)  # el día 3 ya está publicado
    tabla = o.datos_del_mes(2026, 12, ahora)
    assert list(tabla["Precio medio diario (€/MWh)"]) == [100.0, 100.0, 10.0]
    assert tabla["Media acumulada (€/MWh)"].iloc[-1] == 70.0
    assert list(tabla["Periodos"]) == [96, 96, 92]


def test_falla_si_falta_un_dia_que_ya_deberia_estar(monkeypatch):
    monkeypatch.setattr(o, "descargar_dia", lambda dia, sesion: None if dia.day == 2 else fichero_omie(dia, [50.0] * 96))
    with pytest.raises(o.ErrorOmie):
        o.datos_del_mes(2026, 12, datetime(2026, 12, 5, 18, 0, tzinfo=o.ZONA))


def test_no_falla_si_solo_falta_manana(monkeypatch):
    monkeypatch.setattr(o, "descargar_dia", lambda dia, sesion: None if dia.day == 6 else fichero_omie(dia, [50.0] * 96))
    tabla = o.datos_del_mes(2026, 12, datetime(2026, 12, 5, 10, 0, tzinfo=o.ZONA))
    assert len(tabla) == 5


@pytest.mark.parametrize("mes", ["2026-10", "2026-11"])
def test_meses_cerrados_dan_la_misma_media_que_la_publicada(mes, monkeypatch):
    """Con los ficheros guardados en datos/, la media sale igual que la publicada
    (octubre incluye el cambio de hora, con 100 periodos)."""
    def solo_cache(dia, sesion):
        f = Path("datos") / f"marginalpdbc_{dia:%Y%m%d}.1"
        if not f.exists():
            pytest.skip(f"falta {f} en datos/")
        return f.read_text(encoding="latin-1")
    monkeypatch.setattr(o, "descargar_dia", solo_cache)
    anio, m = map(int, mes.split("-"))
    tabla = o.datos_del_mes(anio, m, datetime(2026, 12, 9, tzinfo=o.ZONA))
    publicado = json.loads(Path(f"resultados/{mes}.json").read_text(encoding="utf-8"))
    assert tabla["Media acumulada (€/MWh)"].iloc[-1] == publicado["media"]
