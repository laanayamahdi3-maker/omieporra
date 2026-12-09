"""Apuestas: números, meses, plazos y repeticiones."""
import pandas as pd

import omieporra as o


def test_numeros_con_coma_y_euro():
    assert list(o.a_numero(pd.Series(["75,5 €", "80.25", " 100 "]))) == [75.5, 80.25, 100.0]


def test_texto_de_mes():
    assert o.a_mes("Noviembre 2026") == "2026-11"
    assert o.a_mes("diciembre de 2026") == "2026-12"
    assert o.a_mes("2027-01") == "2027-01"
    assert o.a_mes("1/2027") == "2027-01"
    assert o.a_mes("cualquier cosa") is None
    assert o.a_mes("2026-13") is None


def formulario(*filas):
    return pd.DataFrame(filas, columns=["fecha_envio", "nombre", "mes", "prediccion"]).assign(
        fecha_envio=lambda d: pd.to_datetime(d["fecha_envio"]))


def test_solo_cuentan_las_enviadas_antes_del_dia_1():
    f = formulario(("2026-11-30 23:59", "Ana", "2026-12", 100.0),
                   ("2026-12-01 00:01", "Luis", "2026-12", 120.0))
    assert list(o.apuestas_del_mes(f, "2026-12")["nombre"]) == ["Ana"]


def test_si_apuesta_dos_veces_cuenta_la_ultima():
    f = formulario(("2026-11-10", "Ana", "2026-12", 100.0),
                   ("2026-11-20", "ana ", "2026-12", 130.0))
    r = o.apuestas_del_mes(f, "2026-12")
    assert len(r) == 1 and r["prediccion"].iloc[0] == 130.0


def test_apuestas_de_otro_mes_no_cuentan():
    f = formulario(("2026-11-10", "Ana", "2027-01", 100.0))
    assert o.apuestas_del_mes(f, "2026-12").empty


def test_csv_manual(tmp_path):
    fichero = tmp_path / "2026-12.csv"
    fichero.write_text("nombre;prediccion\nAna;150,5\nLuis;160\n", encoding="utf-8")
    df = o.leer_apuestas(fichero)
    assert list(df["prediccion"]) == [150.5, 160.0]
