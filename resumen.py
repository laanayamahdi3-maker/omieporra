"""Tarjeta de resumen de un mes terminado (imagen PNG para compartir en clase).

Usa solo lo que ya está en resultados/AAAA-MM.json: media final, ranking,
precios de cada día y el mismo mes del año anterior. Si algo falla, omieporra.py
solo avisa: la actualización diaria sigue igual.
"""

import calendar
from datetime import date

import matplotlib

matplotlib.use("Agg")  # sin pantalla (GitHub Actions)
import matplotlib.pyplot as plt  # noqa: E402

import extras  # noqa: E402

# Colores de la web (tema claro)
FONDO = "#f9f9f7"
TARJETA = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
SUAVE = "#898781"
REJILLA = "#e1e0d9"
BARRA = "#c3c2b7"
AZUL = "#2a78d6"
NARANJA = "#eb6834"
WEB = "laanayamahdi3-maker.github.io/omieporra"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def eur(v):
    """1234.5 -> '1.234,50' (formato español)."""
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def con_signo(v):
    return ("+" if v > 0 else "−" if v < 0 else "") + eur(abs(v))


def fecha_corta(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]}"


def datos_curiosos(r, media_anterior=None, nombre_anterior=None):
    """Frases cortas con lo más llamativo del mes."""
    dias = r["dias"]
    caro = max(dias, key=lambda d: d["precio"])
    barato = min(dias, key=lambda d: d["precio"])
    frases = [
        f"Día más caro: {fecha_corta(caro['fecha'])} ({eur(caro['precio'])} €/MWh)",
        f"Día más barato: {fecha_corta(barato['fecha'])} ({eur(barato['precio'])} €/MWh)",
    ]
    if media_anterior:
        cambio = (r["media"] - media_anterior) / media_anterior
        frases.append(f"Frente a {nombre_anterior.lower().replace(" 2", " de 2")}: {con_signo(r['media'] - media_anterior)} €/MWh "
                      f"({'+' if cambio >= 0 else '−'}{abs(cambio):.0%})".replace(".", ","))
    hace_un_anio = next((o for o in r.get("otros_anios", []) if o["anio"] == int(r["mes"][:4]) - 1), None)
    if hace_un_anio:
        frases.append(f"Frente al mismo mes de {hace_un_anio['anio']}: "
                      f"{con_signo(r['media'] - hace_un_anio['media'])} €/MWh")
    ceros = sum(1 for d in dias for c in (d.get("cuartos") or []) if c is not None and c <= 0)
    if ceros:
        frases.append(f"Cuartos de hora a 0 o negativos: {ceros}")
    return frases[:4]  # caben 4 en la tarjeta


def ancho_en_figura(fig, texto):
    """Dónde empieza y acaba un texto, en coordenadas de 0 a 1 de la imagen."""
    caja = texto.get_window_extent(renderer=fig.canvas.get_renderer())
    return caja.x0 / fig.bbox.width, caja.x1 / fig.bbox.width


def tarjeta(r, fichero, media_anterior=None, nombre_anterior=None, alias=None):
    """Dibuja la tarjeta de resumen (1080 × 1350 px, formato vertical para el móvil)."""
    alias = extras.leer_alias() if alias is None else alias
    ranking = [dict(f, nombre=extras.nombre_bueno(f["nombre"], alias)) for f in r["ranking"]]
    premios = extras.logros([dict(r, ranking=ranking)], alias)["meses"]
    premios = premios[0]["premios"] if premios else []

    fig = plt.figure(figsize=(10.8, 13.5), dpi=100, facecolor=FONDO)
    t = fig.text  # coordenadas de 0 a 1 en toda la imagen

    # Cabecera
    t(0.07, 0.95, "OMIEporra", fontsize=20, fontweight="bold", color=TINTA, va="top")
    t(0.93, 0.95, "Resultado final", fontsize=16, color=TINTA_2, va="top", ha="right")
    t(0.07, 0.905, r["mes_nombre"], fontsize=40, fontweight="bold", color=TINTA, va="top")
    t(0.07, 0.835, "Precio medio del mercado diario (OMIE, España)", fontsize=16, color=TINTA_2, va="top")
    cifra = t(0.07, 0.81, eur(r["media"]), fontsize=60, fontweight="bold", color=AZUL, va="top")
    fin_cifra = ancho_en_figura(fig, cifra)[1]
    t(fin_cifra + 0.015, 0.785, "€/MWh", fontsize=20, color=TINTA_2, va="top")

    # Precio de cada día
    ax = fig.add_axes([0.09, 0.53, 0.84, 0.17], facecolor=FONDO)
    dias = [int(d["fecha"][8:]) for d in r["dias"]]
    ax.bar(dias, [d["precio"] for d in r["dias"]], width=0.7, color=BARRA)
    ax.axhline(r["media"], color=AZUL, lw=2.5)
    if ranking:
        ax.axhline(ranking[0]["apuesta"], color=NARANJA, lw=2, ls=(0, (4, 3)))
    ax.set_xlim(0.4, calendar.monthrange(int(r["mes"][:4]), int(r["mes"][5:]))[1] + 0.6)
    ax.tick_params(colors=SUAVE, labelsize=12, length=0)
    ax.grid(axis="y", color=REJILLA)
    ax.set_axisbelow(True)
    for lado in ax.spines.values():
        lado.set_visible(False)
    t(0.07, 0.725, "Precio de cada día", fontsize=16, fontweight="bold", color=TINTA, va="top")
    leyenda = [("Media del mes", AZUL)] + ([("Apuesta ganadora", NARANJA)] if ranking else [])
    x = 0.93
    for texto, color in reversed(leyenda):
        etiqueta = t(x, 0.722, texto, fontsize=13, color=TINTA_2, va="top", ha="right")
        x = ancho_en_figura(fig, etiqueta)[0] - 0.008
        fig.add_artist(plt.Line2D([x - 0.03, x], [0.7135, 0.7135], color=color, lw=3,
                                  ls="-" if color == AZUL else (0, (2, 1.5))))
        x -= 0.06

    # Podio
    t(0.07, 0.475, "Podio", fontsize=16, fontweight="bold", color=TINTA, va="top")
    y = 0.44
    if not ranking:
        t(0.07, y, "Este mes no hubo apuestas.", fontsize=15, color=TINTA_2, va="top")
        y -= 0.05
    for f in [f for f in ranking if f["puesto"] <= 3][:5]:
        t(0.07, y, f"{f['puesto']}º", fontsize=22, fontweight="bold", color=AZUL if f["puesto"] == 1 else TINTA_2, va="top")
        t(0.15, y, f["nombre"], fontsize=22, fontweight="bold" if f["puesto"] == 1 else "normal", color=TINTA, va="top")
        t(0.93, y, f"apostó {eur(f['apuesta'])}  ·  {con_signo(f['diferencia'])}", fontsize=15,
          color=TINTA_2, va="top", ha="right")
        y -= 0.042

    # Premios y datos curiosos, en dos columnas
    y0 = y - 0.01
    columna_datos = 0.50 if premios else 0.07
    if premios:
        t(0.07, y0, "Premios", fontsize=16, fontweight="bold", color=TINTA, va="top")
        yp = y0 - 0.035
        for p in premios:
            t(0.07, yp, p["titulo"], fontsize=13, color=SUAVE, va="top")
            t(0.07, yp - 0.022, p["nombre"], fontsize=16, color=TINTA, va="top")
            yp -= 0.052
    t(columna_datos, y0, "Datos del mes", fontsize=16, fontweight="bold", color=TINTA, va="top")
    yd = y0 - 0.035
    for frase in datos_curiosos(r, media_anterior, nombre_anterior):
        titulo, _, valor = frase.partition(": ")
        t(columna_datos, yd, titulo, fontsize=13, color=SUAVE, va="top")
        t(columna_datos, yd - 0.022, valor, fontsize=16, color=TINTA, va="top")
        yd -= 0.052

    # Pie
    fig.add_artist(plt.Line2D([0.07, 0.93], [0.045, 0.045], color=REJILLA, lw=1))
    t(0.07, 0.032, "Datos: OMIE", fontsize=13, color=SUAVE, va="top")
    t(0.93, 0.032, WEB, fontsize=13, color=SUAVE, va="top", ha="right")

    fig.savefig(fichero, dpi=100, facecolor=FONDO)
    plt.close(fig)
