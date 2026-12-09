"""Previsión del tiempo (Open-Meteo, gratis y sin token) y «El modelo», una
predicción sencilla del precio a partir del viento, el sol y el día de la semana.

Cómo funciona el modelo (regresión lineal):
    precio del día ≈ a + b × viento + c × sol + d × (es fin de semana)
Los números a, b, c y d se calculan con los días pasados (precio real de OMIE y
tiempo de ese día). Luego se aplican al tiempo previsto de los próximos 16 días.
Para los días más lejanos, sin previsión, se usa el tiempo «normal» (la media de
los últimos 30 días).

Todo es opcional: si algo falla, omieporra.py solo avisa y la porra sigue igual.
"""

import calendar
import json
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import requests

URL = "https://api.open-meteo.com/v1/forecast"
CARPETA_TIEMPO = Path("datos") / "tiempo"
CARPETA_MODELO = Path("datos") / "modelo"

# Zonas con muchos parques eólicos y con mucha solar (aproximado)
PUNTOS_VIENTO = [
    ("Galicia", 43.1, -8.2), ("Burgos", 42.3, -4.0), ("Zaragoza", 41.7, -1.5),
    ("Albacete", 39.0, -1.9), ("Cádiz", 36.2, -5.6), ("Zamora", 41.0, -5.5),
]
PUNTOS_SOL = [("Badajoz", 38.9, -6.6), ("Ciudad Real", 39.0, -3.9), ("Sevilla", 37.4, -5.9), ("Murcia", 38.0, -1.1)]
DIAS_ENTRENAMIENTO = 90
DIAS_PRUEBA = 14  # se apartan para medir el error del modelo


def pedir(puntos, variables):
    """Pide a Open-Meteo los últimos 92 días y los próximos 16, de dos en dos puntos."""
    resultado = []
    for i in range(0, len(puntos), 2):
        grupo = puntos[i:i + 2]
        params = {
            "latitude": ",".join(str(p[1]) for p in grupo),
            "longitude": ",".join(str(p[2]) for p in grupo),
            "past_days": 92, "forecast_days": 16, "timezone": "Europe/Madrid", **variables,
        }
        for intento in range(4):
            try:
                r = requests.get(URL, params=params, timeout=60,
                                 headers={"User-Agent": "omieporra (GitHub Actions, uso educativo)"})
                r.raise_for_status()
                datos = r.json()
                break
            except (requests.RequestException, ValueError):
                if intento == 3:
                    raise
                time.sleep(3)
        resultado += datos if isinstance(datos, list) else [datos]
    return resultado


def leer_tiempo(viento, sol):
    """{fecha: {"viento": km/h a 100 m (media del día y de las zonas), "sol": MJ/m² (media)}}."""
    acumulado = {}
    for zona in viento:
        for t, v in zip(zona["hourly"]["time"], zona["hourly"]["wind_speed_100m"]):
            if v is not None:
                acumulado.setdefault(t[:10], {"viento": [], "sol": []})["viento"].append(v)
    for zona in sol:
        for t, v in zip(zona["daily"]["time"], zona["daily"]["shortwave_radiation_sum"]):
            if v is not None:
                acumulado.setdefault(t, {"viento": [], "sol": []})["sol"].append(v)
    return {
        f: {"viento": round(sum(x["viento"]) / len(x["viento"]), 2), "sol": round(sum(x["sol"]) / len(x["sol"]), 2)}
        for f, x in sorted(acumulado.items()) if x["viento"] and x["sol"]
    }


def tiempo_actualizado(hoy):
    """Descarga el tiempo y lo junta con el histórico guardado (datos/tiempo/historico.json).
    Devuelve (pasado, previsto): días anteriores a hoy y días desde hoy."""
    nuevo = leer_tiempo(pedir(PUNTOS_VIENTO, {"hourly": "wind_speed_100m"}),
                        pedir(PUNTOS_SOL, {"daily": "shortwave_radiation_sum"}))
    fichero = CARPETA_TIEMPO / "historico.json"
    pasado = json.loads(fichero.read_text(encoding="utf-8")) if fichero.exists() else {}
    pasado.update({f: v for f, v in nuevo.items() if f < hoy.isoformat()})
    CARPETA_TIEMPO.mkdir(parents=True, exist_ok=True)
    fichero.write_text(json.dumps(dict(sorted(pasado.items())), indent=0), encoding="utf-8")
    previsto = {f: v for f, v in nuevo.items() if f >= hoy.isoformat()}
    return pasado, previsto


def variables(fecha, t):
    finde = 1.0 if date.fromisoformat(fecha).weekday() >= 5 else 0.0
    return [1.0, t["viento"], t["sol"], finde]


def entrenar(precios, tiempo, hoy):
    """Calcula a, b, c y d con los últimos 90 días que tengan precio y tiempo.
    Devuelve los coeficientes y el error medio en los 14 días más recientes
    (calculado sin usarlos para entrenar)."""
    desde = (hoy - timedelta(days=DIAS_ENTRENAMIENTO)).isoformat()
    fechas = sorted(f for f in precios if f in tiempo and desde <= f < hoy.isoformat())
    if len(fechas) < 30:
        raise ValueError(f"solo hay {len(fechas)} días con precio y tiempo (hacen falta 30)")
    X = np.array([variables(f, tiempo[f]) for f in fechas])
    y = np.array([precios[f] for f in fechas])
    k = len(fechas) - DIAS_PRUEBA
    c_prueba, *_ = np.linalg.lstsq(X[:k], y[:k], rcond=None)
    error = float(np.abs(X[k:] @ c_prueba - y[k:]).mean())
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    return [float(c) for c in coef], round(error, 2), len(fechas)


def prever(coef, fecha, t):
    return round(float(np.dot(coef, variables(fecha, t))), 2)


def tiempo_normal(pasado, hoy, dias=30):
    recientes = [v for f, v in pasado.items() if f >= (hoy - timedelta(days=dias)).isoformat()]
    return {"viento": sum(v["viento"] for v in recientes) / len(recientes),
            "sol": sum(v["sol"] for v in recientes) / len(recientes)}


def media_del_mes(anio, mes, precios, coef, previsto, normal):
    """Media prevista del mes: precio real donde ya lo hay, el modelo con el tiempo
    previsto donde hay previsión y el modelo con tiempo normal en el resto."""
    valores, cuenta = [], {"reales": 0, "previstos": 0, "normales": 0}
    for d in range(1, calendar.monthrange(anio, mes)[1] + 1):
        f = date(anio, mes, d).isoformat()
        if f in precios:
            valores.append(precios[f]); cuenta["reales"] += 1
        elif f in previsto:
            valores.append(prever(coef, f, previsto[f])); cuenta["previstos"] += 1
        else:
            valores.append(prever(coef, f, normal)); cuenta["normales"] += 1
    return round(sum(valores) / len(valores), 2), cuenta


def calcular(resultados, mes_actual, proximo, hoy):
    """Todo lo que necesita la web. Además guarda la predicción del mes siguiente en
    datos/modelo/AAAA-MM.json mientras ese mes no haya empezado (así queda fijada el día 1)."""
    precios = {d["fecha"]: d["precio"] for r in resultados for d in r["dias"]}
    pasado, previsto = tiempo_actualizado(hoy)
    coef, error, n = entrenar(precios, pasado, hoy)
    normal = tiempo_normal(pasado, hoy)
    anio, mes = map(int, mes_actual.split("-"))
    anio_p, mes_p = map(int, proximo.split("-"))
    media_actual, cuenta_actual = media_del_mes(anio, mes, precios, coef, previsto, normal)
    media_proximo, cuenta_proximo = media_del_mes(anio_p, mes_p, precios, coef, previsto, normal)
    if hoy < date(anio_p, mes_p, 1):
        CARPETA_MODELO.mkdir(parents=True, exist_ok=True)
        (CARPETA_MODELO / f"{proximo}.json").write_text(json.dumps({
            "mes": proximo, "prediccion": media_proximo, "calculado": hoy.isoformat(),
            "error_diario": error, "dias_entrenamiento": n,
        }, indent=1), encoding="utf-8")

    ultimos = sorted(f for f in precios if f in pasado or f in previsto)[-21:]
    dias = [{"fecha": f, "real": precios[f], "modelo": prever(coef, f, pasado.get(f) or previsto[f]),
             **(pasado.get(f) or previsto[f])} for f in ultimos]
    dias += [{"fecha": f, "real": None, "modelo": prever(coef, f, t), **t}
             for f, t in sorted(previsto.items()) if f not in precios]
    proximos7 = [previsto[f] for f in sorted(previsto)[:7]]
    return {
        "coef": {"base": round(coef[0], 2), "viento": round(coef[1], 2), "sol": round(coef[2], 2), "finde": round(coef[3], 2)},
        "error_diario": error,
        "dias_entrenamiento": n,
        "normal": {k: round(v, 2) for k, v in normal.items()},
        "viento_7": round(sum(t["viento"] for t in proximos7) / len(proximos7), 2) if proximos7 else None,
        "sol_7": round(sum(t["sol"] for t in proximos7) / len(proximos7), 2) if proximos7 else None,
        "mes_actual": {"mes": mes_actual, "media": media_actual, **cuenta_actual},
        "proximo": {"mes": proximo, "media": media_proximo, **cuenta_proximo},
        "dias": dias,
    }


def rival_del_mes(mes):
    """La predicción de El modelo fijada antes de empezar el mes (o None si no la hay)."""
    fichero = CARPETA_MODELO / f"{mes}.json"
    if not fichero.exists():
        return None
    m = json.loads(fichero.read_text(encoding="utf-8"))
    return {"nombre": "🤖 El modelo", "apuesta": m["prediccion"],
            "explicacion": f"Predicción con viento, sol y día de la semana, calculada el {m['calculado']} con la previsión del tiempo."}
