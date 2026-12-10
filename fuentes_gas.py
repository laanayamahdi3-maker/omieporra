"""Precio diario del gas natural en España (MIBGAS, el mercado ibérico del gas).
Es público y gratis, sin token: MIBGAS publica un Excel por año con todos los días.

Usamos el índice «MIBGAS PVB Average Price Index Day-Ahead»: el precio medio del
gas que se entrega ese día en la red española (en €/MWh de gas). Si falta, se usa
el «MIBGAS-ES Index».

¿Por qué importa? Cuando no hay bastante viento, sol, agua y nuclear, la luz la
producen las centrales de gas (ciclo combinado), y suelen ser las que fijan el
precio de OMIE. Si el gas sube, esas horas la luz sube.

Se guarda una copia de cada año en datos/gas/AAAA.json. Todo es opcional:
si MIBGAS no responde, omieporra.py solo avisa y la porra sigue igual.
"""

import io
import json
from datetime import date
from pathlib import Path

import pandas as pd
import requests

CARPETA = Path("datos") / "gas"
URL = "https://www.mibgas.es/es/file-access/MIBGAS_Data_{anio}.xlsx?path=AGNO_{anio}/XLS"
HOJA = "MIBGAS Indexes"
COLUMNAS = ["MIBGAS PVB Average Price Index Day-Ahead", "MIBGAS-ES Index"]  # por orden de preferencia
EFICIENCIA_CICLO = 0.55  # una central de ciclo combinado convierte ~55 % del gas en electricidad

_ya_leidos = {}  # para no descargar el mismo año varias veces en una ejecución


def columna(tabla, nombre):
    """Las columnas del Excel llevan saltos de línea y la unidad: «...Day-Ahead\\n[EUR/MWh]»."""
    for c in tabla.columns:
        if " ".join(str(c).split()).startswith(nombre):
            return c
    return None


def leer_excel(contenido):
    """{fecha: €/MWh} a partir del Excel anual de MIBGAS."""
    tabla = pd.read_excel(io.BytesIO(contenido), sheet_name=HOJA)
    dia = columna(tabla, "Delivery day")
    columnas = [columna(tabla, n) for n in COLUMNAS]
    if dia is None or all(c is None for c in columnas):
        raise ValueError("el Excel de MIBGAS ha cambiado de formato")
    precios = {}
    for _, fila in tabla.iterrows():
        if pd.isna(fila[dia]):
            continue
        for c in columnas:
            if c is not None and pd.notna(fila[c]):
                precios[pd.Timestamp(fila[dia]).date().isoformat()] = round(float(fila[c]), 2)
                break
    return dict(sorted(precios.items()))


def descargar_anio(anio):
    r = requests.get(URL.format(anio=anio), timeout=90,
                     headers={"User-Agent": "omieporra (GitHub Actions, uso educativo)"})
    r.raise_for_status()
    return leer_excel(r.content)


def precios_anio(anio, hoy):
    """Precios del gas de un año, usando la copia guardada si el año ya está completo."""
    if anio in _ya_leidos:
        return _ya_leidos[anio]
    fichero = CARPETA / f"{anio}.json"
    guardado = json.loads(fichero.read_text(encoding="utf-8")) if fichero.exists() else {}
    completo = f"{anio}-12-31" in guardado and date(anio, 12, 31) < hoy
    if not completo and anio <= hoy.year:
        try:
            nuevos = descargar_anio(anio)
            if len(nuevos) >= len(guardado):
                CARPETA.mkdir(parents=True, exist_ok=True)
                fichero.write_text(json.dumps(nuevos, indent=0), encoding="utf-8")
                print(f"  MIBGAS: {len(nuevos)} días de {anio}")
                guardado = nuevos
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  AVISO: MIBGAS no responde para {anio}: {e}")
    _ya_leidos[anio] = guardado
    return guardado


def datos_mes(anio, mes, hoy):
    """{fecha: €/MWh} de los días de ese mes."""
    prefijo = f"{anio}-{mes:02d}-"
    return {f: p for f, p in precios_anio(anio, hoy).items() if f.startswith(prefijo)}


def medias_mensuales(hoy, meses=13):
    """Media del gas de cada uno de los últimos meses: [{"mes": "AAAA-MM", "media": €/MWh, "dias": n}]."""
    precios = {**precios_anio(hoy.year - 1, hoy), **precios_anio(hoy.year, hoy)}
    por_mes = {}
    for f, p in precios.items():
        if f <= hoy.isoformat():
            por_mes.setdefault(f[:7], []).append(p)
    return [{"mes": m, "media": round(sum(v) / len(v), 2), "dias": len(v)}
            for m, v in sorted(por_mes.items())[-meses:]]
