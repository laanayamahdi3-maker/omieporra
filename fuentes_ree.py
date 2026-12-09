"""Datos públicos de Red Eléctrica (REData, apidatos.ree.es): cómo se produjo la
electricidad cada día (por tecnología) y cuánta se consumió, en la península
(donde se fija el precio de OMIE; las islas tienen su propio sistema). No necesita token.

Se guarda una copia de cada mes en datos/ree/AAAA-MM.json. Todo es opcional:
si REE no responde, omieporra.py solo avisa y la porra sigue igual.
"""

import calendar
import json
from datetime import date
from pathlib import Path

import requests

CARPETA = Path("datos") / "ree"
URL = "https://apidatos.ree.es/es/datos/{ruta}"
RUTA_GENERACION = "generacion/estructura-generacion"
RUTA_DEMANDA = "demanda/evolucion"

# Las tecnologías de REE, agrupadas en 6 para que la gráfica se lea bien.
# El orden es el de la gráfica (de abajo arriba).
GRUPOS = {
    "Hidráulica": ["Hidráulica", "Turbinación bombeo"],
    "Ciclo combinado (gas)": ["Ciclo combinado"],
    "Eólica": ["Eólica"],
    "Solar": ["Solar fotovoltaica", "Solar térmica"],
    "Nuclear": ["Nuclear"],
}
OTRAS = "Otras"  # cogeneración, carbón, residuos, biocombustibles, etc.
PENINSULA = {"geo_trunc": "electric_system", "geo_limit": "peninsular", "geo_ids": "8741"}
NO_SUMAN = {"Generación total", "Saldo almacenamiento", "Entrega batería", "Carga batería", "Consumos bombeo"}


def grupo_de(tecnologia):
    for grupo, lista in GRUPOS.items():
        if tecnologia in lista:
            return grupo
    return OTRAS


def pedir(ruta, anio, mes, sesion):
    ultimo = calendar.monthrange(anio, mes)[1]
    r = sesion.get(URL.format(ruta=ruta), timeout=40, params={
        "start_date": f"{anio}-{mes:02d}-01T00:00",
        "end_date": f"{anio}-{mes:02d}-{ultimo}T23:59",
        "time_trunc": "day",
        **PENINSULA,
    })
    r.raise_for_status()
    return r.json()


def leer_generacion(respuesta):
    """{fecha: {"gen": {grupo: MWh}, "renovable": MWh, "total": MWh}} a partir de la respuesta de REE."""
    dias = {}
    for serie in respuesta.get("included", []):
        tecnologia = serie.get("type", "")
        tipo = (serie.get("attributes", {}) or {}).get("type")
        for v in serie.get("attributes", {}).get("values", []):
            fecha = v["datetime"][:10]
            d = dias.setdefault(fecha, {"gen": {}, "renovable": 0.0, "total": 0.0})
            if tecnologia == "Generación total":
                d["total"] = v["value"]
                continue
            if tecnologia in NO_SUMAN or v["value"] is None:
                continue
            g = grupo_de(tecnologia)
            d["gen"][g] = d["gen"].get(g, 0.0) + v["value"]
            if tipo == "Renovable":
                d["renovable"] += v["value"]
    return dias


def leer_demanda(respuesta):
    """{fecha: MWh} a partir de la respuesta de REE."""
    for serie in respuesta.get("included", []):
        if serie.get("type") == "Demanda":
            return {v["datetime"][:10]: v["value"] for v in serie["attributes"]["values"]}
    return {}


def resumen_dia(gen, demanda):
    """Lo que se guarda de cada día, en GWh (1 GWh = 1.000 MWh) y con el % renovable."""
    total = gen["total"] or sum(gen["gen"].values())
    dia = {
        "gen": {g: round(gen["gen"].get(g, 0.0) / 1000, 1) for g in [*GRUPOS, OTRAS]},
        "renovable": round(gen["renovable"] / total, 4) if total else None,
    }
    if demanda is not None:
        dia["demanda"] = round(demanda / 1000, 1)
    return dia


def descargar_mes(anio, mes):
    sesion = requests.Session()
    sesion.headers["User-Agent"] = "omieporra (GitHub Actions, uso educativo)"
    gen = leer_generacion(pedir(RUTA_GENERACION, anio, mes, sesion))
    try:
        demanda = leer_demanda(pedir(RUTA_DEMANDA, anio, mes, sesion))
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  AVISO: REE sin demanda de {mes:02d}/{anio}: {e}")
        demanda = {}
    return {fecha: resumen_dia(g, demanda.get(fecha)) for fecha, g in sorted(gen.items())}


def datos_mes(anio, mes, hoy):
    """Datos de REE del mes, usando la copia guardada si el mes ya está completo."""
    fichero = CARPETA / f"{anio}-{mes:02d}.json"
    guardado = json.loads(fichero.read_text(encoding="utf-8")) if fichero.exists() else {}
    dias_mes = calendar.monthrange(anio, mes)[1]
    completo = len(guardado) >= dias_mes and date(anio, mes, dias_mes) < hoy
    if completo:
        return guardado
    try:
        nuevos = descargar_mes(anio, mes)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  AVISO: REE no responde para {mes:02d}/{anio}: {e}")
        return guardado
    if len(nuevos) >= len(guardado):
        CARPETA.mkdir(parents=True, exist_ok=True)
        fichero.write_text(json.dumps(nuevos, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  REE: {len(nuevos)} días de {mes:02d}/{anio}")
        return nuevos
    return guardado
