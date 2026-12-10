"""Lectura del precio del gas de MIBGAS (sin conexión: un Excel de ejemplo)."""
import io
import json
from datetime import date

import pandas as pd
import pytest
import requests

import fuentes_gas as gas


@pytest.fixture(autouse=True)
def sin_memoria(monkeypatch, tmp_path):
    """Cada test empieza sin años ya leídos y con su propia carpeta."""
    monkeypatch.setattr(gas, "_ya_leidos", {})
    monkeypatch.setattr(gas, "CARPETA", tmp_path)


def excel_de_ejemplo():
    """Como el de MIBGAS: columnas con salto de línea y unidad, días del más nuevo al más viejo."""
    tabla = pd.DataFrame({
        "Delivery day": ["2026-12-10", "2026-12-09", "2026-11-30"],
        "MIBGAS PVB Last Price Index Day-Ahead\n[EUR/MWh]": [76.1, 78.61, 80.0],
        "MIBGAS PVB Average Price Index Day-Ahead\n[EUR/MWh]": [75.98, None, 88.0],
        "MIBGAS-ES Index\n[EUR/MWh]": [None, 78.22, 87.5],
    })
    salida = io.BytesIO()
    with pd.ExcelWriter(salida) as w:
        pd.DataFrame({"x": ["aviso legal"]}).to_excel(w, sheet_name="Disclaimer", index=False)
        tabla.to_excel(w, sheet_name="MIBGAS Indexes", index=False)
    return salida.getvalue()


def test_lee_el_indice_y_usa_el_de_reserva_si_falta():
    precios = gas.leer_excel(excel_de_ejemplo())
    assert precios == {"2026-11-30": 88.0, "2026-12-09": 78.22, "2026-12-10": 75.98}


def test_datos_del_mes_solo_ese_mes(monkeypatch):
    monkeypatch.setattr(gas, "descargar_anio", lambda anio: gas.leer_excel(excel_de_ejemplo()))
    assert gas.datos_mes(2026, 12, date(2026, 12, 10)) == {"2026-12-09": 78.22, "2026-12-10": 75.98}
    assert gas.datos_mes(2026, 11, date(2026, 12, 10)) == {"2026-11-30": 88.0}
    assert json.loads((gas.CARPETA / "2026.json").read_text(encoding="utf-8"))["2026-12-10"] == 75.98


def test_si_mibgas_falla_usa_lo_guardado(monkeypatch):
    (gas.CARPETA / "2026.json").write_text('{"2026-12-01": 81.0}', encoding="utf-8")
    def falla(anio):
        raise requests.ConnectionError("sin red")
    monkeypatch.setattr(gas, "descargar_anio", falla)
    assert gas.datos_mes(2026, 12, date(2026, 12, 10)) == {"2026-12-01": 81.0}


def test_anio_completo_no_se_vuelve_a_descargar(monkeypatch):
    (gas.CARPETA / "2025.json").write_text('{"2025-12-30": 30.0, "2025-12-31": 31.0}', encoding="utf-8")
    monkeypatch.setattr(gas, "descargar_anio", lambda a: (_ for _ in ()).throw(AssertionError("no debería descargar")))
    assert gas.datos_mes(2025, 12, date(2026, 12, 10)) == {"2025-12-30": 30.0, "2025-12-31": 31.0}


def test_medias_mensuales():
    gas._ya_leidos.update({2025: {"2025-12-31": 30.0}, 2026: {"2026-11-01": 80.0, "2026-11-02": 90.0, "2026-12-01": 70.0}})
    assert gas.medias_mensuales(date(2026, 12, 10)) == [
        {"mes": "2025-12", "media": 30.0, "dias": 1},
        {"mes": "2026-11", "media": 85.0, "dias": 2},
        {"mes": "2026-12", "media": 70.0, "dias": 1},
    ]


def test_excel_con_otro_formato_da_error():
    salida = io.BytesIO()
    with pd.ExcelWriter(salida) as w:
        pd.DataFrame({"otra cosa": [1]}).to_excel(w, sheet_name="MIBGAS Indexes", index=False)
    with pytest.raises(ValueError):
        gas.leer_excel(salida.getvalue())
