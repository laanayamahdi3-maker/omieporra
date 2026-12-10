"""OMIEporra: compara las apuestas de la clase con el precio medio del mercado
diario de OMIE (España) del mes.

Uso:
    python omieporra.py            # mes actual
    python omieporra.py 2026-10    # un mes concreto

Genera:
    omieporra_AAAA-MM.xlsx  (hojas "Ranking" y "Datos OMIE")
    omieporra_AAAA-MM.png   (gráfica)
    resultados/AAAA-MM.json (resumen del mes para la web)
    web/index.html          (portada para GitHub Pages, desde plantilla_inicio.html)
    web/porra.html          (la porra completa, desde plantilla_web.html)

Si OMIE no responde, si un fichero tiene un formato raro o si faltan datos que
ya deberían estar publicados, el script termina con error (código 1) y explica
el motivo, para que GitHub Actions marque la ejecución en rojo.
"""

import calendar
import io
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import extras  # cálculos opcionales para la web (si fallan, no paran nada)
import fuentes_ree  # generación por tecnología y demanda (Red Eléctrica, sin token)
import fuentes_gas  # precio diario del gas (MIBGAS, sin token)
import prevision  # previsión del tiempo (Open-Meteo) y «El modelo»
import resumen  # tarjeta de resumen de cada mes terminado
import matplotlib

matplotlib.use("Agg")  # sin ventana: necesario en GitHub Actions
import matplotlib.pyplot as plt
import pandas as pd
import requests
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage

URL_OMIE = (
    "https://www.omie.es/es/file-download?parents%5B0%5D=marginalpdbc"
    "&filename=marginalpdbc_{fecha}.1"
)
CARPETA_DATOS = Path("datos")
FICHERO_APUESTAS = Path("apuestas.csv")
# Apuestas apuntadas a mano para un mes concreto (apuestas/AAAA-MM.csv). Si existe, manda sobre el formulario.
CARPETA_APUESTAS = Path("apuestas")
# Enlace CSV de la hoja de respuestas del Google Form (se configura en el workflow).
URL_FORMULARIO = os.environ.get("APUESTAS_URL", "").strip()
# Enlace para rellenar el formulario (botón "Apostar ahora" de la web). Opcional.
URL_FORMULARIO_APOSTAR = os.environ.get("FORMULARIO_URL", "").strip()
CARPETA_RESULTADOS = Path("resultados")
PLANTILLA_WEB = Path("plantilla_web.html")
PLANTILLA_INICIO = Path("plantilla_inicio.html")
ZONA = ZoneInfo("Europe/Madrid")
INTENTOS = 4


class ErrorOmie(Exception):
    """Error que se muestra al usuario tal cual y para el programa."""


# ---------------------------------------------------------------- descarga


def leer_fichero_omie(texto, dia):
    """Convierte el texto de un marginalpdbc en una lista de precios de España.

    Formato esperado:
        MARGINALPDBC;
        2026;10;26;1;63.42;63.42;
        ...
        *
    Columnas: año;mes;día;periodo;precio_PT;precio_ES
    Acepta cualquier número de periodos (24 horarios, 96 cuartohorarios,
    92/100 en los días de cambio de hora...).
    """
    lineas = [l.strip() for l in texto.strip().splitlines() if l.strip()]
    if not lineas or not lineas[0].upper().startswith("MARGINALPDBC"):
        raise ErrorOmie(
            f"El fichero de OMIE del {dia} no empieza por 'MARGINALPDBC' "
            f"(empieza por: {lineas[0][:60]!r} si hay algo). "
            "Puede que OMIE haya cambiado el formato o devuelto una página de error."
        )
    precios = []
    for linea in lineas[1:]:
        if linea.startswith("*"):
            break
        campos = linea.rstrip(";").split(";")
        if len(campos) < 6:
            raise ErrorOmie(f"Línea con menos de 6 columnas en el fichero del {dia}: {linea!r}")
        anio, mes, d = int(campos[0]), int(campos[1]), int(campos[2])
        if date(anio, mes, d) != dia:
            raise ErrorOmie(f"El fichero del {dia} contiene datos de otra fecha: {linea!r}")
        precios.append(float(campos[5].replace(",", ".")))
    if not precios:
        raise ErrorOmie(f"El fichero de OMIE del {dia} no tiene ningún periodo.")
    return precios


def descargar_dia(dia, sesion):
    """Devuelve el texto del fichero del día, o None si OMIE aún no lo publica.

    Usa la carpeta datos/ como caché. Lanza ErrorOmie si OMIE no responde.
    """
    nombre = f"marginalpdbc_{dia:%Y%m%d}.1"
    cache = CARPETA_DATOS / nombre
    if cache.exists():
        return cache.read_text(encoding="latin-1")

    url = URL_OMIE.format(fecha=f"{dia:%Y%m%d}")
    ultimo_error = None
    for intento in range(1, INTENTOS + 1):
        try:
            r = sesion.get(url, timeout=30)
        except requests.RequestException as e:
            ultimo_error = f"sin respuesta ({e.__class__.__name__}: {e})"
        else:
            if r.status_code == 404:
                print(f"  {nombre}: OMIE responde 404 (no existe)")
                return None
            if r.status_code == 200:
                texto = r.content.decode("latin-1")
                if not texto.strip():
                    print(f"  {nombre}: OMIE devuelve un fichero vacío")
                    return None  # OMIE a veces devuelve vacío si no existe
                if not texto.lstrip().upper().startswith("MARGINALPDBC"):
                    # Página HTML en vez del fichero: lo tratamos como "no publicado"
                    if "<html" in texto[:500].lower():
                        print(f"  {nombre}: OMIE devuelve una página HTML en vez del fichero")
                        return None
                leer_fichero_omie(texto, dia)  # valida antes de guardar
                CARPETA_DATOS.mkdir(exist_ok=True)
                cache.write_text(texto, encoding="latin-1")
                print(f"  descargado {nombre}")
                return texto
            ultimo_error = f"HTTP {r.status_code}"
        if intento < INTENTOS:
            espera = 2**intento
            print(f"  {nombre}: {ultimo_error}; reintento en {espera} s")
            time.sleep(espera)
    raise ErrorOmie(f"OMIE no responde al pedir {nombre}: {ultimo_error}\nURL: {url}")


def datos_del_mes(anio, mes, ahora):
    """Tabla diaria (fecha, periodos, precio medio) del mes, hasta donde haya datos."""
    hoy = ahora.date()
    ultimo_dia_mes = date(anio, mes, calendar.monthrange(anio, mes)[1])
    # OMIE publica sobre las 13:00 el precio del día siguiente.
    hasta = min(ultimo_dia_mes, hoy + timedelta(days=1))
    if hasta < date(anio, mes, 1):
        raise ErrorOmie(f"El mes {anio}-{mes:02d} todavía no ha empezado.")

    filas = []
    sesion = requests.Session()
    sesion.headers["User-Agent"] = "omieporra (GitHub Actions, uso educativo)"
    dia = date(anio, mes, 1)
    while dia <= hasta:
        texto = descargar_dia(dia, sesion)
        if texto is None:
            # Solo es normal que falte el día de mañana (OMIE lo publica por la tarde).
            if dia <= hoy:
                raise ErrorOmie(
                    f"No hay datos de OMIE para el {dia:%d/%m/%Y}, y ya deberían estar "
                    "publicados. Revisa si la web de OMIE funciona o si ha cambiado la URL:\n"
                    + URL_OMIE.format(fecha=f"{dia:%Y%m%d}")
                )
            print(f"  AVISO: el precio del {dia:%d/%m/%Y} aún no está publicado (normal si es mañana)")
        else:
            precios = leer_fichero_omie(texto, dia)
            filas.append(
                {
                    "Fecha": dia,
                    "Periodos": len(precios),
                    "Precio medio diario (€/MWh)": round(sum(precios) / len(precios), 2),
                    "Mínimo (€/MWh)": min(precios),
                    "Máximo (€/MWh)": max(precios),
                }
            )
        dia += timedelta(days=1)

    tabla = pd.DataFrame(filas)
    tabla["Media acumulada (€/MWh)"] = (
        tabla["Precio medio diario (€/MWh)"].expanding().mean().round(2)
    )
    return tabla


# ---------------------------------------------------------------- apuestas


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def a_numero(serie):
    """'75,5 €' -> 75.5 (acepta coma o punto decimal)."""
    limpio = (serie.astype(str).str.replace("€", "", regex=False)
              .str.replace(" ", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(limpio, errors="coerce")


def a_mes(texto):
    """'2026-11', '11/2026' o 'Noviembre 2026' -> '2026-11' (None si no se entiende)."""
    t = str(texto).strip().lower()
    m = re.fullmatch(r"(\d{4})\s*[-/]\s*(\d{1,2})", t)
    if m:
        anio, mes = int(m[1]), int(m[2])
    elif m := re.fullmatch(r"(\d{1,2})\s*[-/]\s*(\d{4})", t):
        anio, mes = int(m[2]), int(m[1])
    elif m := re.fullmatch(r"([a-záéíóú]+)\s*(?:de\s*)?(\d{4})", t):
        if m[1] not in MESES:
            return None
        anio, mes = int(m[2]), MESES.index(m[1]) + 1
    else:
        return None
    return f"{anio}-{mes:02d}" if 1 <= mes <= 12 else None


def leer_formulario(url):
    """Lee las respuestas del Google Form (hoja publicada como CSV).

    Devuelve una tabla con: fecha_envio, nombre, mes (AAAA-MM), prediccion.
    """
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
    except requests.RequestException as e:
        raise ErrorOmie(f"No puedo descargar las respuestas del formulario de Google: {e}")
    if "<html" in r.text[:500].lower():
        raise ErrorOmie(
            "El enlace del formulario devuelve una página web, no un CSV. En la hoja de "
            "Google usa Archivo > Compartir > Publicar en la Web > formato CSV."
        )
    df = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")), dtype=str)
    if df.empty:
        return pd.DataFrame(columns=["fecha_envio", "nombre", "mes", "prediccion"])

    def columna(*claves):
        for k in claves:  # en orden de preferencia
            for c in df.columns:
                if k in c.lower():
                    return c
        raise ErrorOmie(
            f"No encuentro en el formulario una pregunta que contenga {claves}. "
            f"Preguntas encontradas: {list(df.columns)}"
        )

    def columna_opcional(*claves):
        for k in claves:
            for c in df.columns:
                if k in c.lower():
                    return c
        return None

    tabla = pd.DataFrame({
        "envio": df[df.columns[0]],  # Google pone siempre la marca temporal primero
        "nombre": df[columna("nombre")].fillna("").str.strip(),
        "mes_texto": df[columna("mes")],
        "prediccion": a_numero(df[columna("predic", "€", "precio")]),
    })
    # Fecha de envío: "27/10/2026 13:05:12" (España) o "10/27/2026 13:05:12" (EE. UU.)
    partes = tabla["envio"].str.extract(r"^(\d+)/(\d+)/")
    mes_primero = (pd.to_numeric(partes[1], errors="coerce") > 12).any()
    tabla["fecha_envio"] = pd.to_datetime(tabla["envio"], dayfirst=not mes_primero, errors="coerce")
    tabla["mes"] = tabla["mes_texto"].map(a_mes)
    # Preguntas opcionales: si el formulario no las tiene, quedan vacías
    col_argumento = columna_opcional("por qué", "por que", "argumento")
    col_margen = columna_opcional("margen")
    tabla["argumento"] = (df[col_argumento].fillna("").str.strip().str.slice(0, 300)
                          if col_argumento else "")
    tabla["margen"] = a_numero(df[col_margen]).abs() if col_margen else float("nan")

    malas = tabla[tabla["fecha_envio"].isna() | tabla["mes"].isna()
                  | tabla["prediccion"].isna() | (tabla["nombre"] == "")]
    for _, f in malas.iterrows():
        print(f"  AVISO: respuesta ignorada (datos incompletos o no válidos): "
              f"{f['nombre']!r}, mes {f['mes_texto']!r}, envío {f['envio']!r}")
    return tabla.drop(malas.index)[["fecha_envio", "nombre", "mes", "prediccion", "argumento", "margen"]]


def apuestas_del_mes(formulario, etiqueta):
    """Apuestas válidas para el mes: enviadas antes del día 1 y, si alguien
    apuesta varias veces, solo cuenta la última."""
    anio, mes = map(int, etiqueta.split("-"))
    limite = pd.Timestamp(anio, mes, 1)
    validas = formulario[(formulario["mes"] == etiqueta) & (formulario["fecha_envio"] < limite)]
    tarde = formulario[(formulario["mes"] == etiqueta) & (formulario["fecha_envio"] >= limite)]
    for _, f in tarde.iterrows():
        print(f"  AVISO: apuesta de {f['nombre']} enviada tarde ({f['fecha_envio']:%d/%m/%Y}), no cuenta")
    validas = validas.assign(clave=validas["nombre"].str.lower().str.split().str.join(" "))
    validas = validas.sort_values("fecha_envio").drop_duplicates("clave", keep="last")
    columnas = [c for c in ["nombre", "prediccion", "argumento", "margen"] if c in validas.columns]
    return validas[columnas].reset_index(drop=True)


def leer_apuestas(fichero=FICHERO_APUESTAS):
    if not fichero.exists():
        raise ErrorOmie(f"No encuentro {fichero} en la carpeta del repositorio.")
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            df = pd.read_csv(fichero, sep=";", dtype=str, encoding=codificacion)
            break
        except UnicodeDecodeError:
            continue
    df.columns = [c.strip().lower() for c in df.columns]
    if not {"nombre", "prediccion"} <= set(df.columns):
        raise ErrorOmie(
            f"{fichero} debe tener las columnas 'nombre;prediccion'. "
            f"Columnas encontradas: {list(df.columns)}"
        )
    opcionales = [c for c in ["argumento", "margen"] if c in df.columns]
    df = df[["nombre", "prediccion"] + opcionales].dropna(how="all", subset=["nombre", "prediccion"])
    df["nombre"] = df["nombre"].str.strip()
    df["prediccion"] = a_numero(df["prediccion"])
    if "argumento" in df.columns:
        df["argumento"] = df["argumento"].fillna("").str.strip().str.slice(0, 300)
    if "margen" in df.columns:
        df["margen"] = a_numero(df["margen"]).abs()
    malas = df[df["prediccion"].isna()]
    if not malas.empty:
        raise ErrorOmie(
            f"Hay apuestas que no son un número en {fichero}: "
            + ", ".join(malas["nombre"].fillna("(sin nombre)"))
        )
    return df  # puede estar vacía: entonces el mes sale "sin apuestas"


def ranking(apuestas, media):
    r = apuestas.rename(columns={"nombre": "Nombre", "prediccion": "Apuesta (€/MWh)"})
    r["Media OMIE (€/MWh)"] = round(media, 2)
    r["Diferencia (€/MWh)"] = (r["Apuesta (€/MWh)"] - media).round(2)
    r["Error absoluto"] = r["Diferencia (€/MWh)"].abs()
    r = r.sort_values("Error absoluto").reset_index(drop=True)
    r.insert(0, "Puesto", r["Error absoluto"].rank(method="min").astype(int))
    return r.drop(columns="Error absoluto")


# ---------------------------------------------------------------- salidas


def grafica(tabla, apuestas, etiqueta_mes, fichero):
    fig, ax = plt.subplots(figsize=(11, 6))
    fechas = pd.to_datetime(tabla["Fecha"])
    ax.bar(fechas, tabla["Precio medio diario (€/MWh)"], width=0.7, color="#c3c2b7",
           label="Precio medio diario")
    ax.plot(fechas, tabla["Media acumulada (€/MWh)"], lw=2.5, color="#2a78d6",
            label="Media acumulada del mes")

    anio, mes = map(int, etiqueta_mes.split("-"))
    inicio = pd.Timestamp(anio, mes, 1)
    fin = pd.Timestamp(anio, mes, calendar.monthrange(anio, mes)[1])
    for _, fila in apuestas.iterrows():
        ax.axhline(fila["prediccion"], color="#eb6834", lw=0.8, alpha=0.6)
        ax.annotate(f"{fila['nombre']} ({fila['prediccion']:g})",
                    xy=(fin, fila["prediccion"]), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=8, color="#52514e")

    ax.set_xlim(inicio - pd.Timedelta(days=0.5), fin + pd.Timedelta(days=0.5))
    ax.set_title(f"OMIEporra {etiqueta_mes} · media acumulada: "
                 f"{tabla['Media acumulada (€/MWh)'].iloc[-1]:.2f} €/MWh")
    ax.set_ylabel("€/MWh")
    ax.grid(axis="y", color="#e1e0d9")
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.legend(loc="upper left")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(fichero, dpi=120, bbox_inches="tight")
    plt.close(fig)


def excel(tabla_ranking, tabla_datos, imagen, fichero):
    with pd.ExcelWriter(fichero, engine="openpyxl") as w:
        tabla_ranking.to_excel(w, sheet_name="Ranking", index=False)
        tabla_datos.to_excel(w, sheet_name="Datos OMIE", index=False)
    libro = load_workbook(fichero)
    for hoja in libro.worksheets:
        for col in hoja.columns:
            ancho = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            hoja.column_dimensions[col[0].column_letter].width = ancho + 2
    img = XLImage(str(imagen))
    img.width, img.height = img.width * 0.6, img.height * 0.6
    libro["Ranking"].add_image(img, "H2")
    libro.save(fichero)


def nombre_mes(etiqueta):
    anio, mes = map(int, etiqueta.split("-"))
    return f"{MESES[mes - 1].capitalize()} {anio}"


def info_extra(apuestas):
    """Argumento y margen de cada apuesta, por nombre (si los hay)."""
    info = {}
    for _, f in apuestas.iterrows():
        datos = {}
        if isinstance(f.get("argumento"), str) and f["argumento"]:
            datos["argumento"] = f["argumento"]
        if pd.notna(f.get("margen", float("nan"))):
            datos["margen"] = round(float(f["margen"]), 2)
        info[str(f["nombre"])] = datos
    return info


def guardar_resultado(tabla_ranking, tabla_datos, etiqueta, ahora, extra=None):
    """Guarda resultados/AAAA-MM.json: lo usa la web para el historial."""
    anio, mes = map(int, etiqueta.split("-"))
    dias_mes = calendar.monthrange(anio, mes)[1]
    resultado = {
        "mes": etiqueta,
        "mes_nombre": nombre_mes(etiqueta),
        "dias_mes": dias_mes,
        "final": tabla_datos["Fecha"].iloc[-1] == date(anio, mes, dias_mes),
        "actualizado": ahora.strftime("%d/%m/%Y %H:%M"),
        "media": round(float(tabla_datos["Media acumulada (€/MWh)"].iloc[-1]), 2),
        "dias": [
            {
                "fecha": f["Fecha"].isoformat(),
                "periodos": int(f["Periodos"]),
                "precio": float(f["Precio medio diario (€/MWh)"]),
                "media": float(f["Media acumulada (€/MWh)"]),
                "min": float(f["Mínimo (€/MWh)"]),
                "max": float(f["Máximo (€/MWh)"]),
            }
            for _, f in tabla_datos.iterrows()
        ],
        "ranking": [
            {
                "puesto": int(f["Puesto"]),
                "nombre": str(f["Nombre"]),
                "apuesta": float(f["Apuesta (€/MWh)"]),
                "diferencia": float(f["Diferencia (€/MWh)"]),
            }
            for _, f in tabla_ranking.iterrows()
        ],
    }
    # Datos opcionales para la web (cuartos de hora, Portugal, rivales, otros años, argumentos)
    extra = extra or {}
    for d in resultado["dias"]:
        d.update(extra.get("detalle", {}).get(d["fecha"], {}))
    for f in resultado["ranking"]:
        f.update(extra.get("apuestas", {}).get(f["nombre"], {}))
    for r in extra.get("rivales", []):
        r["diferencia"] = round(r["apuesta"] - resultado["media"], 2)
    resultado["rivales"] = extra.get("rivales", [])
    resultado["otros_anios"] = extra.get("otros_anios", [])
    CARPETA_RESULTADOS.mkdir(exist_ok=True)
    (CARPETA_RESULTADOS / f"{etiqueta}.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultado


def pagina_web(resultado, proximo, apuestas_proximo, carpeta=Path("web")):
    """Crea web/porra.html y la portada web/index.html (para GitHub Pages),
    y copia ahí las gráficas y Excels de todos los meses."""
    carpeta.mkdir(exist_ok=True)
    historial = []
    meses = []  # precios de cada día de todos los meses, para la tabla de la web
    todos = []  # todos los resultados, para la clasificación general
    ficheros = sorted(CARPETA_RESULTADOS.glob("*.json"), reverse=True)
    for n, fichero in enumerate(ficheros):
        r = json.loads(fichero.read_text(encoding="utf-8"))
        if r["mes"] == resultado["mes"]:
            r = resultado
        tarjeta = tarjeta_resumen(r, ficheros[n + 1] if n + 1 < len(ficheros) else None,
                                  nueva=r is resultado, carpeta=carpeta)
        for ext in ("png", "xlsx"):
            origen = Path(f"omieporra_{r['mes']}.{ext}")
            if origen.exists():
                (carpeta / origen.name).write_bytes(origen.read_bytes())
        ganador = r["ranking"][0] if r["ranking"] else None
        historial.append({
            "mes": r["mes"],
            "mes_nombre": r["mes_nombre"],
            "media": r["media"],
            "final": r["final"],
            "ganador": " / ".join(x["nombre"] for x in r["ranking"] if x["puesto"] == 1) or None,
            "apuesta_ganador": ganador["apuesta"] if ganador else None,
            "png": f"omieporra_{r['mes']}.png",
            "xlsx": f"omieporra_{r['mes']}.xlsx",
            "resumen": tarjeta,
        })
        meses.append({
            "mes": r["mes"],
            "mes_nombre": r["mes_nombre"],
            "final": r["final"],
            "media": r["media"],
            "dias_mes": r["dias_mes"],
            "dias": con_precio_gas(r, con_datos_ree(r)),
            "otros_anios": r.get("otros_anios", []),
        })
        todos.append(r)

    anio, mes = map(int, proximo.split("-"))
    datos = dict(resultado)
    datos.update({
        "proximo": proximo,
        "proximo_nombre": nombre_mes(proximo),
        "cierre_proximo": datetime(anio, mes, 1, tzinfo=ZONA).isoformat(),
        "apuestas_proximo": [
            {"nombre": str(f["nombre"]), "apuesta": float(f["prediccion"]),
             **({"argumento": f["argumento"]} if isinstance(f.get("argumento"), str) and f["argumento"] else {})}
            for _, f in apuestas_proximo.iterrows()
        ],
        "formulario": URL_FORMULARIO_APOSTAR,
        "historial": historial,
        "meses": meses,
        "general": [],
    })
    try:
        datos["general"] = extras.clasificacion_general(todos)
        datos["perfiles"] = extras.perfiles(todos)
        datos["logros"] = extras.logros(todos)
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin clasificación general: {e}")
    try:
        datos["gas_meses"] = fuentes_gas.medias_mensuales(datetime.now(ZONA).date())
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin precios del gas: {e}")
    try:
        datos["prevision"] = prevision.calcular(todos, resultado["mes"], proximo, datetime.now(ZONA).date())
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin previsión del tiempo ni modelo: {e}")
    # "<\/" evita que un nombre con "</script>" rompa la página
    json_datos = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    plantilla = PLANTILLA_WEB.read_text(encoding="utf-8")
    (carpeta / "porra.html").write_text(plantilla.replace("/*__DATOS__*/", json_datos), encoding="utf-8")
    portada(datos, plantilla, carpeta)


def con_datos_ree(r):
    """Los días del mes con lo que publica Red Eléctrica (generación por tecnología,
    % renovable y demanda) añadido en "ree". Si REE falla, los días quedan igual."""
    try:
        anio, mes = map(int, r["mes"].split("-"))
        ree = fuentes_ree.datos_mes(anio, mes, datetime.now(ZONA).date())
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin datos de REE de {r['mes']}: {e}")
        return r["dias"]
    return [dict(d, ree=ree[d["fecha"]]) if d["fecha"] in ree else d for d in r["dias"]]


def con_precio_gas(r, dias):
    """Los días con el precio del gas de MIBGAS (€/MWh) añadido en "gas".
    Si MIBGAS falla, los días quedan igual."""
    try:
        anio, mes = map(int, r["mes"].split("-"))
        gas = fuentes_gas.datos_mes(anio, mes, datetime.now(ZONA).date())
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin precio del gas de {r['mes']}: {e}")
        return dias
    return [dict(d, gas=gas[d["fecha"]]) if d["fecha"] in gas else d for d in dias]


def tarjeta_resumen(r, fichero_anterior, nueva, carpeta):
    """Imagen de resumen de un mes terminado (resultados/resumen_AAAA-MM.png), copiada a la web.
    Se dibuja una vez al terminar el mes; devuelve su nombre, o None si el mes sigue en curso."""
    if not r.get("final"):
        return None
    nombre = f"resumen_{r['mes']}.png"
    fichero = CARPETA_RESULTADOS / nombre
    try:
        if nueva or not fichero.exists():
            anterior = json.loads(fichero_anterior.read_text(encoding="utf-8")) if fichero_anterior else {}
            resumen.tarjeta(r, fichero, anterior.get("media"), anterior.get("mes_nombre"))
            print(f"  Tarjeta de resumen: {fichero}")
        (carpeta / nombre).write_bytes(fichero.read_bytes())
        return nombre
    except Exception as e:  # noqa: BLE001 - lo extra nunca para la web
        print(f"  AVISO: sin tarjeta de resumen de {r['mes']}: {e}")
        return None


def portada(datos, plantilla_porra, carpeta):
    """Crea web/index.html: la página de inicio, con unas pocas cifras en directo.
    Usa los mismos colores que la porra (los copia de plantilla_web.html)."""
    primeros = [f for f in datos["ranking"] if f["puesto"] == 1]
    resumen = {
        "mes_nombre": datos["mes_nombre"],
        "media": datos["media"],
        "final": datos["final"],
        "dias": len(datos["dias"]),
        "dias_mes": datos["dias_mes"],
        "lider": {"nombre": " / ".join(f["nombre"] for f in primeros), "apuesta": primeros[0]["apuesta"]} if primeros else None,
        "participantes": len(datos["ranking"]),
        "proximo_nombre": datos["proximo_nombre"],
        "cierre_proximo": datos["cierre_proximo"],
        "apuestas_proximo": len(datos["apuestas_proximo"]),
        "actualizado": datos["actualizado"],
        "resumen": next(({"mes_nombre": h["mes_nombre"], "png": h["resumen"]}
                         for h in datos["historial"] if h.get("resumen")), None),
    }
    inicio = plantilla_porra.index("<style>") + len("<style>")
    tokens = plantilla_porra[inicio:plantilla_porra.index("* { box-sizing")].strip()
    json_resumen = json.dumps(resumen, ensure_ascii=False).replace("</", "<\\/")
    html = PLANTILLA_INICIO.read_text(encoding="utf-8")
    html = html.replace("/*__TOKENS__*/", tokens).replace("/*__DATOS__*/", json_resumen)
    (carpeta / "index.html").write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- principal


def main():
    ahora = datetime.now(ZONA)
    if len(sys.argv) > 1 and sys.argv[1].strip():
        try:
            anio, mes = map(int, sys.argv[1].strip().split("-"))
            date(anio, mes, 1)
        except ValueError:
            raise ErrorOmie(f"Mes no válido: {sys.argv[1]!r}. Usa el formato AAAA-MM, p. ej. 2026-10")
    else:
        anio, mes = ahora.year, ahora.month
    etiqueta = f"{anio}-{mes:02d}"
    print(f"OMIEporra {etiqueta} (hoy {ahora:%Y-%m-%d %H:%M} hora de Madrid)")

    proximo = f"{anio + mes // 12}-{mes % 12 + 1:02d}"
    apuestas_proximo = pd.DataFrame(columns=["nombre", "prediccion"])
    apuestas = pd.DataFrame()
    if URL_FORMULARIO:
        formulario = leer_formulario(URL_FORMULARIO)
        apuestas = apuestas_del_mes(formulario, etiqueta)
        apuestas_proximo = apuestas_del_mes(formulario, proximo)
        print(f"Formulario: {len(apuestas)} apuestas para {etiqueta}, "
              f"{len(apuestas_proximo)} para {proximo}")
    # Las apuestas apuntadas a mano para un mes mandan sobre las del formulario
    manual = CARPETA_APUESTAS / f"{etiqueta}.csv"
    if manual.exists():
        print(f"Uso las apuestas apuntadas a mano de {manual}")
        apuestas = leer_apuestas(manual)
    manual_proximo = CARPETA_APUESTAS / f"{proximo}.csv"
    if manual_proximo.exists():
        apuestas_proximo = leer_apuestas(manual_proximo)
    if apuestas.empty:
        print("Uso las apuestas de apuestas.csv")
        apuestas = leer_apuestas()
    tabla = datos_del_mes(anio, mes, ahora)
    if tabla.empty:
        raise ErrorOmie(f"Todavía no hay ningún dato de OMIE para {etiqueta}.")
    media = tabla["Media acumulada (€/MWh)"].iloc[-1]
    tabla_ranking = ranking(apuestas[["nombre", "prediccion"]], media)

    png = Path(f"omieporra_{etiqueta}.png")
    xlsx = Path(f"omieporra_{etiqueta}.xlsx")
    grafica(tabla, apuestas, etiqueta, png)
    excel(tabla_ranking, tabla, png, xlsx)
    # Extras para la web: si algo falla, se avisa y se sigue como siempre
    extra = {"apuestas": info_extra(apuestas)}
    try:
        extra["detalle"] = extras.detalle_de_dias(extras.fechas_de(tabla))
    except Exception as e:  # noqa: BLE001
        print(f"  AVISO: sin detalle por cuartos de hora: {e}")
    try:
        extra["otros_anios"] = extras.otros_anios(anio, mes, descargar_dia, leer_fichero_omie)
        extra["rivales"] = extras.rivales(anio, mes, ahora, datos_del_mes, extra["otros_anios"])
    except Exception as e:  # noqa: BLE001
        print(f"  AVISO: sin otros años ni rivales: {e}")
    try:
        modelo = prevision.rival_del_mes(etiqueta)  # fijado antes del día 1
        if modelo:
            extra.setdefault("rivales", []).append(modelo)
    except Exception as e:  # noqa: BLE001
        print(f"  AVISO: sin El modelo como rival: {e}")
    resultado = guardar_resultado(tabla_ranking, tabla, etiqueta, ahora, extra)
    pagina_web(resultado, proximo, apuestas_proximo)

    print(f"\nDías con datos: {len(tabla)} (último: {tabla['Fecha'].iloc[-1]})")
    print(f"Media acumulada: {media:.2f} €/MWh\n")
    print(tabla_ranking.to_string(index=False))
    print(f"\nGenerados: {xlsx} y {png}")


if __name__ == "__main__":
    try:
        main()
    except ErrorOmie as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        sys.exit(1)
