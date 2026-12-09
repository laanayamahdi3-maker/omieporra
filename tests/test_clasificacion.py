"""Ranking del mes, puntos, nombres unificados y premios."""
import pandas as pd

import extras
import omieporra as o


def test_ranking_por_cercania_y_empates():
    apuestas = pd.DataFrame({"nombre": ["Lejos", "Cerca", "Empate"], "prediccion": [200.0, 101.0, 99.0]})
    r = o.ranking(apuestas, 100.0)
    assert list(r["Nombre"]) == ["Cerca", "Empate", "Lejos"]
    assert list(r["Puesto"]) == [1, 1, 3]  # a la misma distancia, mismo puesto
    assert list(r["Diferencia (€/MWh)"]) == [1.0, -1.0, 100.0]  # apuesta − media


def mes(etiqueta, final, *filas):
    return {"mes": etiqueta, "mes_nombre": etiqueta, "final": final, "media": 100.0,
            "ranking": [{"nombre": n, "puesto": p, "apuesta": a, "diferencia": round(a - 100.0, 2)}
                        for n, p, a in filas]}


ALIAS = {"imanol gil ors": "Imanol", "imanol": "Imanol"}


def test_puntos_por_puesto():
    assert [extras.puntos(p) for p in (1, 2, 3, 4, 5, 9)] == [10, 7, 5, 3, 1, 1]


def test_general_suma_puntos_y_junta_nombres():
    resultados = [
        mes("2026-11", True, ("Imanol Gil Ors", 1, 101.0), ("Ana", 2, 95.0)),
        mes("2026-12", True, ("Imanol", 2, 90.0), ("Ana", 1, 99.0)),
    ]
    g = extras.clasificacion_general(resultados, ALIAS)
    # Los dos suman 17 puntos y 1 victoria: gana el menor error medio (Ana 3,00 frente a Imanol 5,50)
    assert [(x["nombre"], x["puntos"], x["meses"]) for x in g] == [("Ana", 17, 2), ("Imanol", 17, 2)]


def test_general_ignora_meses_sin_terminar():
    g = extras.clasificacion_general([mes("2026-12", False, ("Ana", 1, 100.0))], {})
    assert g == []


def test_alias_desde_el_fichero(tmp_path):
    f = tmp_path / "p.json"
    f.write_text('{"_explicacion": "x", "Imanol": ["Imanol Gil Ors"]}', encoding="utf-8")
    alias = extras.leer_alias(f)
    assert extras.nombre_bueno("  imanol  gil ors ", alias) == "Imanol"
    assert extras.nombre_bueno("Otro", alias) == "Otro"


def test_fichero_de_participantes_del_repositorio_es_valido():
    alias = extras.leer_alias()
    assert alias, "config/participantes.json debería tener nombres"


def test_premios_del_mes():
    l = extras.logros([mes("2026-11", True, ("Ana", 1, 101.0), ("Luis", 2, 150.0), ("Eva", 3, 60.0))], {})
    premios = {p["titulo"]: p["nombre"] for p in l["meses"][0]["premios"]}
    assert premios == {"Francotirador": "Ana", "Optimista": "Luis", "Pesimista": "Eva"}


def test_perfiles_incluyen_el_mes_en_curso_sin_puntos():
    p = extras.perfiles([mes("2026-12", False, ("Ana", 1, 100.0))], {})
    assert p[0]["meses"][0]["puntos"] is None


def test_tarjeta_de_resumen(tmp_path):
    import json
    from pathlib import Path

    import resumen
    r = json.loads(Path("resultados/2026-11.json").read_text(encoding="utf-8"))
    fichero = tmp_path / "resumen.png"
    resumen.tarjeta(r, fichero, 166.66, "Octubre 2026")
    assert fichero.stat().st_size > 10_000
    frases = resumen.datos_curiosos(r, 166.66, "Octubre 2026")
    assert frases[2].startswith("Frente a octubre de 2026: +1,23")
