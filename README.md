# OMIEporra ⚡

Cada mes cada alumno apuesta el **precio medio (€/MWh) del mercado diario de OMIE (España)** del mes siguiente.
Este repositorio descarga solo los datos de OMIE todos los días, calcula la media del mes y hace el ranking.

## ¿Qué hace cada archivo?

| Archivo | Para qué sirve |
|---|---|
| `apuestas.csv` | Reserva: apuestas a mano, solo si un mes no tiene apuestas en el formulario. |
| `apuestas/AAAA-MM.csv` | Apuestas apuntadas a mano para un mes concreto; mandan sobre el formulario. |
| `omieporra.py` | El programa que descarga OMIE y calcula todo. |
| `fuentes_ree.py` | Descarga de Red Eléctrica (REData, sin token) la generación por tecnología y la demanda de la península. Guarda copia en `datos/ree/`. |
| `fuentes_gas.py` | Descarga de MIBGAS (sin token) el precio diario del gas natural en España. Guarda copia en `datos/gas/`. |
| `prevision.py` | Previsión de viento y sol (Open-Meteo, sin token) y «El modelo», que predice el precio con esos datos. Guarda el tiempo en `datos/tiempo/` y su apuesta de cada mes en `datos/modelo/`. |
| `resumen.py` | Dibuja la tarjeta de resumen de cada mes terminado. |
| `extras.py` | Cálculos opcionales para la web (curva del día, Portugal, otros años, rivales, clasificación general, premios y perfiles). |
| `config/participantes.json` | Nombre bueno de cada participante y otras formas en que lo ha escrito. |
| `requirements.txt` | Librerías de Python que necesita el programa. |
| `.github/workflows/omieporra.yml` | La "tarea automática" de GitHub Actions: se ejecuta cada día a las 14:00 UTC (15:00 en invierno / 16:00 en verano, hora de España). |
| `datos/` | Ficheros originales de OMIE descargados (uno por día). |
| `omieporra_AAAA-MM.xlsx` / `.png` | Los resultados de cada mes. |
| `resultados/AAAA-MM.json` | Resumen de cada mes que usa la web (historial). |
| `plantilla_web.html` | El diseño de la página de la porra (`porra.html`). |
| `plantilla_inicio.html` | La página de inicio (portada) de la web. |

## Cómo apuesta cada compañero (Google Forms)

Cada uno rellena el formulario de Google con su **nombre**, el **mes** por el que apuesta y su **predicción (€/MWh)**.
El programa lee las respuestas solo, cada día. Reglas:
- Una apuesta para un mes **solo cuenta si se envía antes del día 1** de ese mes.
- Si alguien apuesta varias veces para el mismo mes, **cuenta la última**.
- En la web se ven ya las apuestas para el mes siguiente (nombre y cifra), comparadas con la media del mes actual y la de los últimos 7 días.

### Crear el formulario (una sola vez)
1. En [Google Forms](https://forms.google.com) crea un formulario con 3 preguntas obligatorias:
   - **Nombre** (respuesta corta)
   - **Mes** (desplegable con opciones como `Noviembre 2026`, `Diciembre 2026`...)
   - **Predicción (€/MWh)** (respuesta corta; en *⋮ → Validación de respuestas* elige *Número*)
2. Pestaña **Respuestas → Vincular con Hojas de cálculo** → *Crear una hoja de cálculo nueva*.
3. En la hoja: **Archivo → Compartir → Publicar en la Web** → elige la hoja de respuestas y el formato **Valores separados por comas (.csv)** → **Publicar** → copia el enlace.
4. Pon ese enlace en `.github/workflows/omieporra.yml`, en la línea `APUESTAS_URL: ""` (entre las comillas).
5. Pon el enlace para **rellenar** el formulario (botón *Enviar → 🔗* del formulario) en la línea `FORMULARIO_URL: ""`. Así la web muestra el formulario dentro de la página (botón **Apostar ahora**) mientras las apuestas están abiertas.

Cada mes solo tienes que añadir al desplegable "Mes" el mes siguiente.

> `apuestas.csv` sigue funcionando como reserva: se usa si no hay enlace del formulario o si el formulario no tiene apuestas para ese mes.

### Apuestas apuntadas a mano para un mes
Si las apuestas de un mes se deciden fuera del formulario (por ejemplo, en la pizarra), crea el archivo `apuestas/AAAA-MM.csv` (por ejemplo `apuestas/2026-11.csv`) con el mismo formato:

```
nombre;prediccion
Imanol Gil Ors;157,26
```

Ese archivo **manda sobre el formulario** solo para ese mes. Puede tener además las columnas opcionales `argumento` y `margen`:

```
nombre;prediccion;argumento;margen
Imanol Gil Ors;157,26;Mucha eólica prevista;10
```

### Argumento y margen (opcional)
Si añades al formulario estas preguntas opcionales, la web las mostrará:
- **«¿Por qué apuestas esa cifra?»** (respuesta corta o párrafo): el argumento de cada uno, junto a su apuesta.
- **«Margen (± €/MWh)»** (respuesta corta, número): la web dice si la media final cae dentro de ese margen.

El título de la primera debe contener «por qué» o «argumento», y el de la segunda, «margen». No uses la palabra «mes» en ninguna de las dos.

## Ver los resultados

- En la página principal del repositorio abre `omieporra_AAAA-MM.png` (se ve directamente) o descarga `omieporra_AAAA-MM.xlsx`
  (hoja **Ranking** con la gráfica, y hoja **Datos OMIE** con el precio de cada día).
- Puesto 1 = la apuesta más cercana a la media acumulada del mes. La clasificación es "provisional" hasta que termina el mes.
- En la web, el apartado **Precios de cada día** guarda la tabla de todos los días de cada mes (se puede ordenar por cualquier columna).
- **Así va el mes:** lo que necesita cada uno en los días que quedan, si acertó con su margen, los **rivales automáticos** 🤖 (media del mes anterior, últimos 7 días y mismo mes del año pasado) y quién iba primero cada día.
- **Entender el precio:** curva del día por cuartos de hora (laborables y fines de semana), mapa de calor por horas, España frente a Portugal y el mismo mes en los dos años anteriores.
- **Entender el precio** empieza con los **indicadores del mes**: cuarto de hora más caro y más barato, diferencia media en un día, volatilidad (desviación típica) y periodos a 0 o negativos, más una gráfica con el máximo, la media y el mínimo de cada día.
- **Lo que viene: previsión y El modelo 🤖:** viento y sol previstos para los próximos 16 días y la predicción de «El modelo» (una regresión lineal: precio ≈ a + b·viento + c·sol + d·fin de semana, aprendida con los últimos 90 días). Se ve cuánto acierta en las últimas semanas y su error medio. Su predicción para el mes siguiente queda fijada el día 1 y desde entonces compite como rival 🤖 en «Así va el mes».
- **Cómo se produjo la luz** (en «Entender el precio»): electricidad de cada día por tecnología (hidráulica, gas, eólica, solar, nuclear y otras), % renovable, demanda y un gráfico de puntos «¿más renovables, luz más barata?» con su correlación. Datos públicos de Red Eléctrica, que llegan con unos días de retraso.
- **El precio del gas** (en «Entender el precio»): precio diario del gas (MIBGAS) junto al de la luz, cambio frente al mes anterior, cuánto cuesta el gas necesario para producir 1 MWh de luz y el gas mes a mes del último año. No se usa en «El modelo»: se probó y apenas mejoraba su error (26,6 → 26,1 €/MWh), porque estos meses el gas ha estado casi quieto.
- **Comparar dos días:** eliges dos fechas y ves sus curvas por cuarto de hora y una tabla con media, extremos, volatilidad, Portugal, periodos a 0, precio del gas y, si REE ya los ha publicado, renovable, eólica, solar, gas, nuclear y demanda.
- **Clasificación general** (meses terminados) por **puntos**: 1º 10, 2º 7, 3º 5, 4º 3 y 1 por participar. A igualdad, más victorias y menor error medio.
- **Premios** (no suman puntos): 🎯 Francotirador, 📈 Optimista y 📉 Pesimista de cada mes; 🧠 Analista, ⚖️ Regular y 🔥 Remontada de todos los meses.
- **Perfiles**: historial de cada participante (apuesta, media real, puesto y puntos de cada mes).
- **Fuentes** para informarse y **glosario**.
- **Resumen de fin de mes:** cuando termina un mes se dibuja una tarjeta (`resultados/resumen_AAAA-MM.png`) con la media final, el podio, los premios y datos curiosos. Sale en la página de inicio, con botón para descargarla, y en «Todos los meses» (enlace **Resumen**).

### Mismo participante con nombres distintos
Si alguien escribe su nombre de varias formas (por ejemplo «Imanol» y «Imanol Gil Ors»), apúntalo en `config/participantes.json`:

```
"Imanol Gil Ors": ["Imanol"]
```

A la izquierda, el nombre bueno; a la derecha, las otras formas. La clasificación general, los premios y los perfiles los juntan. La clasificación de cada mes no cambia.
- Estos apartados son opcionales: si algo falla (por ejemplo, descargar años anteriores), la actualización sigue igual y solo se avisa en el registro.

## Tests automáticos

La carpeta `tests/` comprueba que los cálculos siguen bien: lectura de OMIE (días de 23 a 100 periodos), media del mes (y que octubre y noviembre de 2026 dan la misma media que la publicada), apuestas (plazo, repeticiones, formatos), ranking, puntos, nombres unificados, premios y meses de otros años.

Se pasan solos en GitHub (pestaña **Actions → Tests**) cada vez que cambia el código. Si sale en rojo, un cambio ha roto algo y conviene no publicarlo.

## Ejecutarlo a mano

Pestaña **Actions** → **OMIEporra** → botón **Run workflow**.
Si dejas el campo vacío calcula el mes actual; si escribes `2026-10` calcula ese mes.

## Si sale en rojo ❌

La ejecución falla a propósito (y GitHub te avisa por correo) cuando:
- OMIE no responde o bloquea la descarga,
- falta el precio de un día que ya debería estar publicado (no hay datos nuevos),
- `apuestas.csv` tiene un formato incorrecto (p. ej. una apuesta que no es un número).

Pulsa sobre la ejecución en rojo → paso con la ❌ → al final del texto verás un mensaje `ERROR: ...` explicando el motivo.

## Configuración inicial (una sola vez)

*Settings → Actions → General → Workflow permissions →* **Read and write permissions** → *Save*.

## Página web para la clase 🌐

Cada ejecución publica el ranking y la gráfica en GitHub Pages:
**https://laanayamahdi3-maker.github.io/omieporra/**

La dirección principal abre la **página de inicio** (qué es, cifras del mes y accesos). La porra completa está en `porra.html`, con un menú para saltar a Competición, Análisis, Comparar días y Aprender.

Para que funcione (una sola vez):
1. *Settings → General →* abajo del todo, *Danger Zone → Change visibility →* **Public** (GitHub Pages gratis solo funciona en repositorios públicos).
2. *Settings → Pages → Build and deployment → Source:* **GitHub Actions**.
3. *Actions → OMIEporra → Run workflow* para publicarla la primera vez.
