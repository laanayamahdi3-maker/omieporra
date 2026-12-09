"""Cálculos extra de la OMIEporra para la web: curva del día por cuartos de hora,
España frente a Portugal, el mismo mes de otros años, rivales automáticos y
clasificación general.

Todo es opcional: omieporra.py llama a estas funciones dentro de try/except, así
que si algo falla aquí la actualización diaria sigue funcionando igual.
"""

import calendar
import json
import statistics
from datetime import date
from pathlib import Path

import requests

CARPETA_DATOS = Path("datos")
DIAS_TENDENCIA = 7  # «últimos 7 días» del mes anterior
MAX_DIAS_QUE_FALTAN = 3  # en un año anterior, se acepta el mes si faltan como mucho 3 días
URL_VERSION = (
    "https://www.omie.es/es/file-download?parents%5B0%5D=marginalpdbc"
    "&filename=marginalpdbc_{fecha}.{version}"
)


# ---------------------------------------------------------------- precios por cuarto de hora


def leer_es_pt(dia):
    """Precios de España y Portugal de cada periodo de un día, desde la caché de datos/."""
    fichero = CARPETA_DATOS / f"marginalpdbc_{dia:%Y%m%d}.1"
    if not fichero.exists():
        return None
    es, pt = [], []
    for linea in fichero.read_text(encoding="latin-1").splitlines()[1:]:
        linea = linea.strip()
        if not linea or linea.startswith("*"):
            continue
        campos = linea.rstrip(";").split(";")
        if len(campos) < 6:
            continue
        pt.append(float(campos[4].replace(",", ".")))
        es.append(float(campos[5].replace(",", ".")))
    return (es, pt) if es else None


def a_cuartos(periodos):
    """Convierte los periodos de un día en 96 cuartos de hora (00:00 a 23:45).

    - 96 periodos: día normal de 15 minutos.
    - 100: día del cambio de hora de octubre (la hora de 02:00 se repite): se quita la repetición.
    - 92: día del cambio de marzo (no existe la hora de 02:00): esos cuartos quedan vacíos (None).
    - 24, 25 o 23: días antiguos con precios por hora; cada hora vale para sus 4 cuartos.
    """
    n = len(periodos)
    if n == 96:
        return list(periodos)
    if n == 100:
        return list(periodos[:12]) + list(periodos[16:])
    if n == 92:
        return list(periodos[:8]) + [None] * 4 + list(periodos[8:])
    if n in (23, 24, 25):
        horas = list(periodos)
        if n == 25:
            horas = horas[:3] + horas[4:]
        if n == 23:
            horas = horas[:2] + [None] + horas[2:]
        return [h for h in horas for _ in range(4)]
    return None  # formato desconocido: mejor no inventar


def detalle_de_dias(fechas):
    """Para cada día: sus 96 cuartos de hora (España), la media de Portugal y cuántos
    periodos tuvieron un precio distinto en los dos países."""
    detalle = {}
    for dia in fechas:
        datos = leer_es_pt(dia)
        if not datos:
            continue
        es, pt = datos
        cuartos = a_cuartos(es)
        detalle[dia.isoformat()] = {
            "cuartos": [None if c is None else round(c, 2) for c in cuartos] if cuartos else None,
            "pt": round(sum(pt) / len(pt), 2),
            "distintos": sum(1 for a, b in zip(es, pt) if abs(a - b) > 0.005),
            "periodos_totales": len(es),
        }
    return detalle


# ---------------------------------------------------------------- otros años y rivales


def mes_anterior(anio, mes):
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


def otra_version(dia):
    """Si OMIE no tiene el fichero .1 de un día, prueba las versiones corregidas .2 y .3."""
    for version in (2, 3):
        cache = CARPETA_DATOS / f"marginalpdbc_{dia:%Y%m%d}.{version}"
        if cache.exists():
            return cache.read_text(encoding="latin-1")
        try:
            r = requests.get(URL_VERSION.format(fecha=f"{dia:%Y%m%d}", version=version), timeout=30)
        except requests.RequestException:
            return None
        texto = r.content.decode("latin-1") if r.status_code == 200 else ""
        if texto.lstrip().upper().startswith("MARGINALPDBC"):
            CARPETA_DATOS.mkdir(exist_ok=True)
            cache.write_text(texto, encoding="latin-1")
            print(f"  descargado marginalpdbc_{dia:%Y%m%d}.{version} (versión corregida)")
            return texto
    return None


def mes_de_otro_anio(anio, mes, descargar_dia, leer_precios):
    """Precio medio de cada día de un mes pasado, aceptando que falte algún día suelto."""
    sesion = requests.Session()
    sesion.headers["User-Agent"] = "omieporra (GitHub Actions, uso educativo)"
    dias, faltan = [], []
    for d in range(1, calendar.monthrange(anio, mes)[1] + 1):
        dia = date(anio, mes, d)
        try:
            texto = descargar_dia(dia, sesion) or otra_version(dia)
            precios = leer_precios(texto, dia) if texto else None
        except Exception:  # noqa: BLE001 - un día raro no debe tumbar el mes
            precios = None
        if not precios:
            faltan.append(d)
            continue
        dias.append({"dia": d, "precio": round(sum(precios) / len(precios), 2)})
    return dias, faltan


def otros_anios(anio, mes, descargar_dia, leer_precios, cuantos=2):
    """El mismo mes de los años anteriores (precio medio de cada día y media del mes).
    Si a un año le faltan demasiados días, se salta con un aviso."""
    resultado = []
    for atras in range(1, cuantos + 1):
        try:
            dias, faltan = mes_de_otro_anio(anio - atras, mes, descargar_dia, leer_precios)
        except Exception as e:  # noqa: BLE001 - nunca debe parar la actualización diaria
            print(f"  AVISO: no se ha podido obtener {mes:02d}/{anio - atras}: {e}")
            continue
        if not dias or len(faltan) > MAX_DIAS_QUE_FALTAN:
            print(f"  AVISO: {mes:02d}/{anio - atras} se omite: faltan los días {faltan[:10]}")
            continue
        if faltan:
            print(f"  AVISO: a {mes:02d}/{anio - atras} le faltan los días {faltan}; la media usa los demás")
        resultado.append({
            "anio": anio - atras,
            "media": round(sum(d["precio"] for d in dias) / len(dias), 2),
            "dias": dias,
            "faltan": faltan,
        })
    return resultado


def rivales(anio, mes, ahora, datos_del_mes, anios_anteriores):
    """Predicciones automáticas con lo que se sabía antes de empezar el mes."""
    lista = []
    a, m = mes_anterior(anio, mes)
    try:
        anterior = datos_del_mes(a, m, ahora)
        precios = anterior["Precio medio diario (€/MWh)"]
        lista.append({
            "nombre": "🤖 Persistencia",
            "apuesta": round(float(precios.mean()), 2),
            "explicacion": f"La media del mes anterior ({m:02d}/{a}).",
        })
        lista.append({
            "nombre": "🤖 Últimos 7 días",
            "apuesta": round(float(precios.tail(DIAS_TENDENCIA).mean()), 2),
            "explicacion": f"La media de los últimos {DIAS_TENDENCIA} días del mes anterior.",
        })
    except Exception as e:  # noqa: BLE001
        print(f"  AVISO: sin rivales del mes anterior: {e}")
    hace_un_anio = next((x for x in anios_anteriores if x["anio"] == anio - 1), None)
    if hace_un_anio:
        lista.append({
            "nombre": "🤖 Año pasado",
            "apuesta": hace_un_anio["media"],
            "explicacion": f"La media del mismo mes del año anterior ({mes:02d}/{anio - 1}).",
        })
    return lista


# ---------------------------------------------------------------- clasificación general

FICHERO_PARTICIPANTES = Path("config") / "participantes.json"
PUNTOS_POR_PUESTO = {1: 10, 2: 7, 3: 5, 4: 3}  # del 5º en adelante, 1 punto por participar


def clave_nombre(nombre):
    return " ".join(str(nombre).lower().split())


def leer_alias(fichero=FICHERO_PARTICIPANTES):
    """{nombre en minúsculas: nombre bueno}, a partir de config/participantes.json."""
    if not fichero.exists():
        return {}
    datos = json.loads(fichero.read_text(encoding="utf-8"))
    alias = {}
    for bueno, otros in datos.items():
        if bueno.startswith("_"):
            continue
        for n in [bueno, *otros]:
            alias[clave_nombre(n)] = bueno
    return alias


def nombre_bueno(nombre, alias):
    return alias.get(clave_nombre(nombre), str(nombre).strip())


def puntos(puesto):
    return PUNTOS_POR_PUESTO.get(puesto, 1)


def clasificacion_general(resultados, alias=None):
    """Suma de todos los meses TERMINADOS: puntos por puesto (10, 7, 5, 3 y 1),
    victorias, podios, error medio, sesgo (si suele pasarse o quedarse corto) y mejor puesto."""
    alias = leer_alias() if alias is None else alias
    jugadores = {}
    for r in resultados:
        if not r.get("final"):
            continue
        for f in r.get("ranking", []):
            nombre = nombre_bueno(f["nombre"], alias)
            j = jugadores.setdefault(clave_nombre(nombre), {
                "nombre": nombre, "meses": 0, "puntos": 0, "victorias": 0, "podios": 0,
                "errores": [], "difs": [], "mejor": None,
            })
            j["meses"] += 1
            j["puntos"] += puntos(f["puesto"])
            j["victorias"] += 1 if f["puesto"] == 1 else 0
            j["podios"] += 1 if f["puesto"] <= 3 else 0
            j["errores"].append(abs(f["diferencia"]))
            j["difs"].append(f["diferencia"])
            j["mejor"] = f["puesto"] if j["mejor"] is None else min(j["mejor"], f["puesto"])
    tabla = [
        {
            "nombre": j["nombre"],
            "meses": j["meses"],
            "puntos": j["puntos"],
            "victorias": j["victorias"],
            "podios": j["podios"],
            "error_medio": round(sum(j["errores"]) / len(j["errores"]), 2),
            "sesgo": round(sum(j["difs"]) / len(j["difs"]), 2),
            "mejor_puesto": j["mejor"],
        }
        for j in jugadores.values()
    ]
    # Primero quien más puntos tiene; a igualdad, más victorias y luego menor error medio
    return sorted(tabla, key=lambda x: (-x["puntos"], -x["victorias"], x["error_medio"]))


def perfiles(resultados, alias=None):
    """Historial de cada participante, mes a mes (también el mes en curso, marcado como provisional)."""
    alias = leer_alias() if alias is None else alias
    gente = {}
    for r in sorted(resultados, key=lambda x: x["mes"]):
        for f in r.get("ranking", []):
            nombre = nombre_bueno(f["nombre"], alias)
            p = gente.setdefault(clave_nombre(nombre), {"nombre": nombre, "meses": []})
            p["meses"].append({
                "mes": r["mes"], "mes_nombre": r["mes_nombre"], "final": bool(r.get("final")),
                "media": r["media"], "apuesta": f["apuesta"], "diferencia": f["diferencia"],
                "puesto": f["puesto"], "participantes": len(r["ranking"]),
                "puntos": puntos(f["puesto"]) if r.get("final") else None,
            })
    return sorted(gente.values(), key=lambda p: clave_nombre(p["nombre"]))


def logros(resultados, alias=None):
    """Premios curiosos. No suman puntos: son solo para presumir."""
    alias = leer_alias() if alias is None else alias
    del_mes = []
    finales = [r for r in sorted(resultados, key=lambda x: x["mes"]) if r.get("final") and r.get("ranking")]
    for r in finales:
        rk = r["ranking"]
        n = lambda f: nombre_bueno(f["nombre"], alias)  # noqa: E731
        cerca = min(rk, key=lambda f: abs(f["diferencia"]))
        alto = max(rk, key=lambda f: f["apuesta"])
        bajo = min(rk, key=lambda f: f["apuesta"])
        del_mes.append({"mes": r["mes"], "mes_nombre": r["mes_nombre"], "premios": [
            {"icono": "🎯", "titulo": "Francotirador", "nombre": n(cerca),
             "detalle": f"Se quedó a {abs(cerca['diferencia']):.2f} €/MWh".replace(".", ",")},
            {"icono": "📈", "titulo": "Optimista", "nombre": n(alto),
             "detalle": f"La apuesta más alta: {alto['apuesta']:.2f}".replace(".", ",")},
            {"icono": "📉", "titulo": "Pesimista", "nombre": n(bajo),
             "detalle": f"La apuesta más baja: {bajo['apuesta']:.2f}".replace(".", ",")},
        ]})

    historicos = []
    pf = [p for p in perfiles(finales, alias)]
    con_dos = [p for p in pf if len(p["meses"]) >= 2]
    if pf:
        mejor = min(pf, key=lambda p: statistics.mean(abs(m["diferencia"]) for m in p["meses"]))
        err = statistics.mean(abs(m["diferencia"]) for m in mejor["meses"])
        historicos.append({"icono": "🧠", "titulo": "Analista", "nombre": mejor["nombre"],
                           "detalle": f"Menor error medio: {err:.2f} €/MWh".replace(".", ",")})
    if con_dos:
        reg = min(con_dos, key=lambda p: statistics.pstdev(abs(m["diferencia"]) for m in p["meses"]))
        historicos.append({"icono": "⚖️", "titulo": "Regular", "nombre": reg["nombre"],
                           "detalle": "Su error cambia menos de un mes a otro"})
        subidas = [(p["meses"][i - 1]["puesto"] - p["meses"][i]["puesto"], p, i)
                   for p in con_dos for i in range(1, len(p["meses"]))]
        sube, p, i = max(subidas, key=lambda x: x[0])
        if sube > 0:
            historicos.append({"icono": "🔥", "titulo": "Remontada", "nombre": p["nombre"],
                               "detalle": f"Del {p['meses'][i - 1]['puesto']}º al {p['meses'][i]['puesto']}º en {p['meses'][i]['mes_nombre']}"})
    return {"meses": list(reversed(del_mes)), "historicos": historicos}


def fechas_de(tabla):
    return [f if isinstance(f, date) else date.fromisoformat(str(f)) for f in tabla["Fecha"]]
