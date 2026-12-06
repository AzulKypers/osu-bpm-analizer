# osu-bpm-analizer

Saca el BPM de cualquier canción a partir del archivo de audio y detecta **todos los
cambios de BPM**, con el minuto y segundo exactos (milisegundos) en que ocurren.

## Descargar

Las descargas están en la página de **[Releases](https://github.com/AzulKypers/osu-bpm-analizer/releases/latest)**:

| Sistema | Archivo | Cómo se abre |
|---|---|---|
| **Windows** 10 / 11 | [osu-BPM-Analizer-windows.zip](https://github.com/AzulKypers/osu-bpm-analizer/releases/latest/download/osu-BPM-Analizer-windows.zip) | Descomprime el zip y abre `osu-BPM-Analizer\osu-BPM-Analizer.exe` |
| **Linux** x86_64 | [osu-BPM-Analizer-linux-x86_64.tar.gz](https://github.com/AzulKypers/osu-bpm-analizer/releases/latest/download/osu-BPM-Analizer-linux-x86_64.tar.gz) | `tar -xzf osu-BPM-Analizer-linux-x86_64.tar.gz` y luego `./osu-BPM-Analizer-linux/osu-BPM-Analizer` |

No hace falta instalar Python. Si Windows muestra "Windows protegió su PC", pulsa *Más información →
Ejecutar de todas formas* (el programa no está firmado). En Linux también se puede instalar desde el
código con `bash linux/install.sh` (ver [Linux](#linux)).

## App con ventana (.exe)

Descomprime el zip de Windows y haz doble clic en **`osu-BPM-Analizer.exe`**. No necesita Python
instalado. El programa es la carpeta entera (el .exe y `_internal`): para moverlo, mueve la carpeta completa.
Así arranca en unos 2 s, frente a los 4–6 s del antiguo .exe de un solo archivo.
La interfaz está en **inglés por defecto**; se cambia a español con **Ctrl+L**, con el botón
de abajo a la izquierda o en *Settings → Language*, y la app lo recuerda.

Tiene estas páginas en la barra lateral:

* **Analyzer / Analizador** (Ctrl+1)
  * Arrastra canciones o carpetas a la ventana, o usa Ctrl+O / Ctrl+Shift+O.
  * Muestra el BPM principal, la forma de onda con el BPM encima y la tabla de cambios con su
    minuto exacto. Los acelerandos van marcados.
  * **Zoom en la gráfica** para ver los tiempos exactos:
    * La rueda del ratón acerca o aleja donde está el cursor; también **Z** / **X**, y **0** vuelve a la
      canción entera.
    * Para moverse, arrastra con el clic derecho (o el central), usa Mayús+rueda o pincha en la barrita de
      arriba.
    * Al acercarte, la regla de tiempo baja hasta las centésimas, cada cambio lleva su hora exacta y se ven
      las líneas de cada beat (más marcadas cada 4) sobre una forma de onda detallada.
    * Al pasar el ratón ves el instante exacto en m:ss.mmm y en ms (como en el editor de osu!) y el BPM
      de ese punto.
    * **W** cambia la forma de onda (con zoom de 20 s o menos) entre completa, graves (bombo) y agudos
      (platillos y caja).
  * **Buscar BPM de una zona** (tecla **B**), idea tomada de ArrowVortex:
    * Selecciona con Mayús+arrastrar en la gráfica. Sin selección se usa lo que se ve o 30 s alrededor del
      cursor.
    * Salen los 3 BPM más probables, con su primer beat (offset) y la confianza de cada uno.
    * El candidato elegido se dibuja como una rejilla verde para compararlo con la forma de onda.
    * **M** escucha la zona con el metrónomo de ese BPM y Ctrl+C lo copia como línea roja de osu!.
  * **Velocidad de reproducción** del 25% al 200% (selector, o las teclas **,** y **.**), para comprobar el
    timing despacio. Como en osu!, cambia el tempo sin cambiar el tono (time-stretch WSOLA, la misma
    idea que SoundTouch, escrita desde cero): la canción no se oye más grave al bajarla. El metrónomo y
    los ticks de las notas suenan donde se oye cada golpe.
  * **Normalizar con SV** (botón rosa, o Ctrl+Shift+N): da los `[TimingPoints]` de la canción ya
    normalizados.
    * Las líneas rojas salen del timing detectado y se añade una verde en cada una:
      `SV = BPM_ref / BPM_tramo`. Por defecto la referencia es el BPM principal, y puedes elegir otra.
    * Se pueden copiar (para pegarlos bajo `[TimingPoints]`) o guardar en un .txt.
    * Si en la carpeta hay un mapa de esa canción, puedes crear una dificultad nueva `[... (SV 190)]` con
      ese timing. Se conservan las notas y los efectos de SV propios del mapa, y el original no se toca.
  * Reproductor con metrónomo: suena un clic en cada beat detectado, más agudo al empezar cada
    tramo, para comprobar el timing de oído.
  * Copia los cambios o los `[TimingPoints]`, o los guarda en JSON.
  * **Modo directo** (casilla *Live recording* o tecla **L**): para conciertos y grabaciones
    sin metrónomo, donde el batería acelera y frena un poco cada compás.
    * El BPM se sigue compás a compás, con una línea roja en cada compás donde la rejilla fija
      ya no encaja, como hace un mapper al cronometrar un directo. Donde el tempo se mantiene,
      se queda con la rejilla fija.
    * Se activa solo si el título o la carpeta dicen "Live"; para cualquier otra canción se
      activa a mano.
    * En la consola: `--directo`.
  * **Tempo ½× / 2×** (botones junto a *Speed*, teclas **H** y **D**): divide o multiplica por dos el BPM
    de esa canción y se recuerda, igual que el modo directo.
    * Que una canción sea 117 o 234 depende sobre todo de cómo la cronometró el mapper, y el audio
      casi nunca lo deja claro. Por eso se elige con un toque en lugar de adivinarlo.
    * La rejilla no se divide sin más: se vuelve a elegir cuál de los dos beats cae en los golpes.
    * En la consola: `--octava 0.5` o `--octava 2`.
* **Editor** (Ctrl+E): para mapear osu!mania dentro de la app.
  * Abre una dificultad de mania de la canción seleccionada, o crea una nueva (1–10 teclas) con el
    timing que detectó el analizador o con el de otra dificultad. Se guarda como un `.osu` más en la
    carpeta de la canción, y **Exportar .osz** empaqueta la carpeta para abrirla con osu!.
  * Las notas bajan hacia la línea rosa, como en el juego, con la forma de onda al lado, los beats
    coloreados por snap (1/1 … 1/16) y un minimapa con la densidad de notas a la derecha.
  * Ratón: clic pone una nota; clic y arrastrar hacia arriba, una nota larga; clic derecho (o arrastrar
    con él) borra; arrastrar una nota la mueve; Mayús+arrastrar selecciona un área.
  * Teclado: en pausa, las teclas de columna (1–9 0, o las de osu!: D F J K en 4K, S D F B J K L en 7K…)
    ponen o quitan una nota en la línea. **Mientras suena, graban lo que tocas**, ajustado al snap;
    si mantienes la tecla sale una nota larga.
  * ↑ ↓ o la rueda avanzan un snap; RePág/AvPág, un compás; ← → o Mayús+rueda cambian el snap;
    Ctrl+rueda o + − cambian la velocidad de scroll; Mayús+flechas mueven la selección.
  * Ctrl+Z / Ctrl+Y deshacer y rehacer; Ctrl+C / X / V copiar, cortar y pegar en la línea; Ctrl+A todo;
    Ctrl+H espejo; Supr borra la selección; Ctrl+S guarda.
  * F3 metrónomo con las líneas rojas del mapa; F4 un hitsound en cada nota para oír lo que mapeas;
    velocidad de reproducción del 25 al 100%.
  * **Pantalla al estilo del editor de osu!**: línea de tiempo arriba con zoom y divisor de ritmo, herramientas
    Select / Nota / Hold y hitsounds Whistle / Finish / Clap a la izquierda, el fondo de la dificultad detrás de
    las columnas (oscurecido a tu gusto) y abajo el tiempo, el %, la barra de la canción, ▶ ⏸ ■ y la velocidad.
  * **Vista**: separación de las notas en el tiempo (para que no se vean pegadas) y espacio entre columnas,
    como el column spacing de las skins de osu!.
  * **Panel de patrón** (F6): un patrón de la guía queda abierto a la izquierda mientras mapeas. Se abre
    haciendo clic en un patrón de la página Patrones; "Insertar en el cursor" lo pone en el mapa con el snap
    actual y "Copiar" lo deja listo para Ctrl+V.
  * **Mapa al lado** (F7): otra dificultad de la canción, u otro `.osu`, se ve junto a la tuya con los mismos
    tiempos.
  * **Timing** (líneas rojas), en el mismo editor:
    * Arrastrar la marca rosa a la derecha de las columnas mueve su línea; arrastrar una marca de beat
      cambia el BPM para que ese beat caiga donde lo sueltas (útil para ajustar a oído o con la forma de onda).
    * Ctrl+← → mueve el offset de la línea activa ±1 ms (Mayús ±10); Ctrl+↑ ↓ cambia el BPM ±0,01 (Mayús ±0,1).
    * **T** añade una línea roja en la línea de reproducción; Ctrl+T abre su ventana (tiempo, BPM, beats por
      compás, borrar); Ctrl+Supr la borra.
    * **Ctrl+G** mide el BPM de esa parte de la canción con el *Find BPM* del analizador y ajusta la línea.
    * Con **"Las notas siguen al timing"** (activado por defecto) las notas y las líneas verdes de esa parte
      se mueven con la línea, conservando su beat. Todo se deshace con Ctrl+Z.
  * **Panel de Timing** (F8, botón "⏱ Timing"): todas las líneas rojas y verdes en una lista. Al elegir una
    se edita su tiempo, BPM, compás y "omitir la primera línea de compás" (rojas) o su SV (verdes), y el
    sampleset, el volumen y el kiai. Añade líneas rojas o verdes en el cursor, las borra, y "Mover todo"
    corre el mapa entero (líneas, notas y marcadores) unos ms para arreglar el offset.
  * **Información del mapa** (F5, botón "ⓘ Info del mapa"), como el Song Setup de osu!: artista y título
    (romanizado y original), mapper, nombre de la dificultad, fuente, tags, HP, OD, preview, silencio inicial
    y sampleset. Avisa si hay letras que osu! no acepta en los campos romanizados, y al guardar puede poner
    artista, título, mapper, fuente y tags también en las otras dificultades del set (cada archivo guarda
    antes un `.bak` y sólo cambian esas líneas).
  * **Marcadores** (Ctrl+B): líneas azules como los bookmarks del editor de osu!; Ctrl+Mayús+B quita el más
    cercano. Se guardan en `[Editor] Bookmarks` del `.osu`.
  * **Kiai**: "⇄ Kiai entre marcadores" une los marcadores de dos en dos (1º→2º, 3º→4º…) y cada pareja se
    convierte en un kiai. Ctrl+I entre dos marcadores pone o quita el kiai de uno a otro; con notas
    seleccionadas, en ese tramo; si no, empieza o termina un kiai en el cursor. Se ve como una franja
    naranja en las columnas y en el minimapa, y se guarda en el `.osu` como el kiai de osu!.
  * **✕ Cerrar** (Ctrl+W) cierra la dificultad que estás editando y vuelve a la lista. Si hay cambios sin
    guardar, pregunta antes.
  * Al guardar sobre una dificultad que ya existía se deja una copia `.bak` la primera vez. Los
    hitsounds y samples de cada nota se conservan.
* **Normalizer / Normalizador** (Ctrl+2): el normalizado de SV para osu!mania, inspirado en
  [reamber](https://github.com/Eve-ning/reamber) pero escrito desde cero.
  * Eliges un `.osu` y la dificultad, o pulsas Ctrl+N para usar el mapa de la canción del
    analizador. También puedes arrastrar un `.osu` a la ventana.
  * Sale la lista de BPMs del mapa con cuánto dura cada uno. Clic en uno lo fija como
    referencia; por defecto se usa el que más dura.
  * Añade o ajusta las líneas verdes para que las notas vayan a la misma velocidad en todos los
    tramos: `SV = SV_original × BPM_ref / BPM_tramo`.
  * Las líneas rojas, el volumen, los hitsounds y el kiai no se tocan.
  * Si el mapa ya estaba normalizado, lo detecta y lo tiene en cuenta, así que normalizar dos
    veces da el mismo resultado.
  * Opciones:
    * SV existente: conservar (multiplicar) o reemplazar.
    * Origen del timing: las rojas del mapa, el timing detectado en el audio, o texto pegado.
    * Salida: dificultad nueva (por defecto), sobrescribir dejando un `.bak`, o sólo copiar al
      portapapeles.
  * Ctrl+P muestra la vista previa y Ctrl+Enter normaliza. Luego pulsa F5 en osu!.
* **Tools / Herramientas** (Ctrl+5): para sacar la BPM a mano y comprobarla.
  * **Tap tempo**: pon la canción con Espacio y pulsa **T** en cada pulso. Con la canción sonando también
    mide el offset. "Afinar" busca la BPM y el offset exactos cerca de lo que tocaste. La velocidad
    (25–100 %, o , .) baja la canción para tocar mejor sin que cambie la BPM medida, y "Limpiar todo"
    borra toques, secciones y comprobación.
  * **Secciones de BPM**: el timing manual puede tener varias red lines. Se añaden en el cursor (**A**), se
    pegan desde los `[TimingPoints]` de un .osu o se cargan del análisis.
  * **Comprobar contra la canción** (Intro):
    * Una gráfica, con la forma de onda de fondo, enseña el desfase de cada pulso: verde a tiempo, rojo
      desfasado, amarillo acentos a contratiempo.
    * Una tabla dice en qué sección y qué pasa: otra BPM (con su BPM local), deriva u offset desplazado.
      Cada sección muestra su % de encaje.
    * Si una sección encaja mejor con otra BPM o con otro inicio, sale una sugerencia que se aplica con un clic.
    * "Escuchar con esta rejilla" pone el metrónomo en tu timing, y "Copiar timing" copia las red lines
      para `[TimingPoints]`.
  * **Calculadoras**: duración de cada snap, SV para una BPM de referencia, ms por pulso ↔ BPM y un
    conversor ms ↔ mm:ss:ms que dice en qué sección, compás y pulso cae un instante.
* **Patterns / Patrones** (Ctrl+6): guía de patrones de osu!mania.
  * Cada patrón va dibujado como ejemplo (streams, jacks, trills, LN, 7K…) con su nombre en inglés, como lo
    usa la comunidad, y una explicación corta. Un clic lo abre en el panel del editor.
  * Incluye los términos de mapping y de SV, un buscador (Ctrl+F) y un botón que abre la
    [guía de patrones de la wiki de osu!](https://osu.ppy.sh/wiki/en/Beatmap/Pattern/osu%21mania).
* **Metrónomo**: suena con clic, con batería (bombo, caja y charles siguiendo el compás, como el beat tick de
  ArrowVortex) o solo con bombo. Se elige en Ajustes, en el editor, en Herramientas o con Shift+M.
* **History / Historial** (Ctrl+3): canciones analizadas y normalizaciones hechas.
* **Settings / Ajustes** (Ctrl+4): apariencia, idioma, sensibilidad, BPM típico, carpeta Songs y base de datos.
  * **Temas**: Sakura (rosa, el de siempre), Medianoche, Bosque, Brasa, Violeta, Alto contraste y Claro.
    Ctrl+Shift+L pasa al siguiente.
  * También se elige el color de acento (o uno propio) y el tamaño del texto (90–130 %).
* **Help / Ayuda** (F1): explica cómo funciona el programa, paso a paso.
  * Secciones: primeros pasos, Analizador, cómo detecta el BPM, editor de mania, timing en el editor,
    herramientas, normalizador, historial y ajustes, atajos y guía de patrones.
  * Tiene índice a la izquierda (marca la sección que estás leyendo) y buscador (Ctrl+F; Intro salta a
    la siguiente coincidencia).
  * Se abre sola la primera vez que arrancas la app.

**Base de datos SQLite** (`%APPDATA%\osu-BPM-Analizer\library.db`):

* Guarda la biblioteca, los ajustes, el historial y una caché de cada análisis.
* Al reabrir la app, las canciones ya analizadas salen al instante. Si cambias el archivo o
  los ajustes, se vuelven a analizar.

**Teclado**:

* **Ctrl+K** abre la paleta de comandos: escribe, flechas, Intro.
* **F1** abre la Ayuda y **F2** lista todos los atajos.
* En el analizador:

  | Tecla | Acción |
  |---|---|
  | Espacio | reproducir / pausa |
  | ← → | ±5 s |
  | RePág / AvPág | cambio de BPM anterior / siguiente |
  | Inicio | volver al principio |
  | M | metrónomo |
  | + / − | volumen |
  | Supr | quitar la canción de la biblioteca |
  | Ctrl+R | reanalizar |
  | Ctrl+F | filtrar la biblioteca |
  | Ctrl+Shift+C | copiar cambios |
  | Ctrl+Shift+T | copiar TimingPoints |
  | Ctrl+S | guardar JSON |
  | Ctrl+Shift+N | normalizar la canción con SV |
  | Rueda / Z / X / 0 | zoom en la gráfica / acercar / alejar / canción entera |
  | Mayús+arrastrar | seleccionar una zona |
  | B | buscar el BPM de la zona |
  | Esc | quitar la selección |
  | W | forma de onda: completa / graves / agudos |
  | , / . | más lento / más rápido |

* Tab / Mayús+Tab recorren todos los controles, y el que tiene el foco se marca en rosa.
* Los atajos de una tecla no actúan mientras escribes en un cuadro de texto.

**Rendimiento**:

* La ventana sale antes porque scipy se carga en segundo plano: importar la app bajó de 2,4 s a 0,65 s.
* El programa va en una carpeta en lugar de un único .exe, así que no hay que descomprimir nada al arrancar.
* La gráfica y el editor juntan los eventos seguidos (rueda, arrastrar, redimensionar) en un solo
  redibujo. Ocho pasos de rueda ya no hacen ocho redibujos, sino uno.
* El fantasma de la nota bajo el ratón se pinta sin redibujar el editor entero. La lista de dificultades
  sólo lee la cabecera de cada .osu.

Para volver a generar el .exe:

```powershell
pyinstaller --noconfirm osu-BPM-Analizer.spec
```

El resultado queda en `dist\osu-BPM-Analizer\`; cópialo a la carpeta `osu-BPM-Analizer` del proyecto.

## Linux

Funciona en cualquier distribución (Ubuntu, Debian, Mint, Fedora, Arch, Manjaro, openSUSE, Void, Alpine...).

```bash
bash linux/install.sh
```

* Instala con el gestor de paquetes de tu distro lo que falte: Python 3.8+, tkinter, venv y libsndfile. Si
  hace falta, te pide la contraseña con `sudo`.
* Crea un entorno de Python propio en `~/.local/share/osu-bpm-analizer`.
* Añade la app al menú de aplicaciones y los comandos `osu-bpm-analizer` (ventana) y
  `osu-bpm-analizer-cli` (consola).
* Arrastrar archivos a la ventana funciona gracias a `tkinterdnd2`.
* La biblioteca se guarda en `~/.local/share/osu-BPM-Analizer/library.db`.
* La carpeta Songs se busca sola en las rutas típicas de osu! con Wine (osu-winello, `~/.wine`...).
* Para desinstalar: `bash linux/uninstall.sh`.

Otras formas:

* **Sin instalar:** `bash linux/run.sh`, o `bash linux/run.sh --cli cancion.mp3`.
* **Ejecutable ya hecho:** el `.tar.gz` de [Releases](https://github.com/AzulKypers/osu-bpm-analizer/releases/latest)
  (compilado en Ubuntu 22.04, funciona en distros de 2022 en adelante).
* **Ejecutable único** (como el .exe): `bash linux/build.sh` crea `osu-BPM-Analizer-linux-x86_64`.
  * Con `bash linux/build.sh --container` se compila dentro de Docker o Podman sobre Debian 11. Así el
    ejecutable funciona también en distros más antiguas.

## Instalación (versión de consola)

```powershell
pip install -r requirements.txt
```

Lee mp3, ogg, wav, flac y aiff. Para m4a, aac, opus o wma hace falta tener `ffmpeg` en el PATH.

## Uso

```powershell
python -m bpm_analyzer "E:\osu!\Songs\123 Artista - Cancion\audio.mp3"
```

También puedes arrastrar archivos o carpetas sobre `analizar.bat`.

Ejemplo de salida:

```
  Duración: 05:17.910
  BPM principal: 200   rango: 180 - 246

    #        Desde        Hasta       BPM      Dura
    1    00:00.031    02:46.830    200.00    166.8s
    2    02:46.830    03:06.836    179.98     20.0s
    3    03:06.836    04:53.240    200.00    106.4s
    4    04:53.240    05:17.910    245.99     24.7s

  Cambios de BPM:
      02:46.830      200 -> 180    (baja)
      03:06.836      180 -> 200    (sube)
      04:53.240      200 -> 246    (sube)
```

Opciones:

| Opción | Qué hace |
|---|---|
| `--json salida.json` | guarda los resultados (tramos y cambios) en JSON |
| `--osu` | imprime los tramos como `[TimingPoints]` de un `.osu` |
| `--centro 120` | BPM "típico" para decidir entre el doble y la mitad (por defecto 170, el típico de osu!; usa ~120 para pop/rock) |
| `--sensibilidad 1.5` | más de 1 detecta más cambios, menos de 1 detecta menos |
| `--octava 0.5` | mitad (o `2`, doble) del BPM detectado, como lo cronometre el mapa |
| `--directo` | grabación en directo: el tempo se sigue compás a compás |
| `--min-bpm` / `--max-bpm` | rango de búsqueda (por defecto 40–320) |

Varios tramos cortos seguidos que suben o bajan se muestran como un único
**cambio gradual** (accelerando/ritardando).

Desde Python:

```python
from bpm_analyzer import analyze_file
res = analyze_file("cancion.mp3")
for s in res.segments:
    print(s.start, s.end, s.bpm)
```

## Cómo funciona

1. **Onsets**: spectral flux sobre un banco de filtros logarítmico (dónde empiezan los golpes).
2. **Tempograma**: DFT por ventanas de 8 s. Cada tempo suma su energía y la de sus
   armónicos ×2 y ×4, así el tempo real le gana a su doble aunque los charles marquen corcheas.
3. **Viterbi**: busca el camino de tempo más probable a lo largo de la canción, con un
   coste por cada cambio, para que el ruido no genere cambios falsos.
4. **Consolidación**: si un tramo se explica casi igual de bien con el BPM de otro
   tramo (pasar al doble o a la mitad, o un salto de 3–6%), se le asigna ese BPM.
5. **BPM fino**: DFT larga sobre todo el tramo, con precisión de centésimas.
6. **Timing beat a beat** (para acelerandos y escalones cortos): se sigue cada beat con
   programación dinámica, se parte la secuencia en tramos ajustando una recta
   tiempo = offset + n·periodo, y el BPM se redondea (231, 120, 125…) si encaja igual.
   Los tramos que son fallos del seguimiento se descartan comprobando contra el audio.
   En cada parte de la canción se usa esta rejilla sólo si encaja con los golpes
   claramente mejor que la del análisis por tramos.
7. **Instante del cambio**: el beat a partir del cual la rejilla nueva explica mejor
   los golpes que la anterior. Si a continuación hay un hueco o un build-up, se
   avanza hasta el primer golpe fuerte de la sección nueva.
8. **Rampas**: en cada cambio de tempo real (no doble ni mitad) se mira si los beats seguidos
   van cambiando poco a poco de un tempo al otro. Si esa rampa encaja con los golpes mejor que
   un cambio de golpe, se pone una línea por beat, como hacen los mappers en un ritardando.
9. **Fase**: la rejilla de beats se alinea con los golpes, corrigiendo 15 ms de latencia
   calibrados con los offsets de los mapas de osu!. Después se miran por separado el bajo
   profundo (20–90 Hz) y los medios (200 Hz–4 kHz): si el bajo suena seguido (igual de fuerte
   entre pulsos) y los medios marcan más el contratiempo, la rejilla se corre medio pulso.
10. **BPM entero**: si el BPM queda a menos de 0,07 de un entero y la rejilla entera encaja
    con los golpes al menos el 97 % de bien, se usa el entero (209,95 → 210).
11. **Octava**: la preferencia por tempos cercanos a 170 BPM tiene un ancho de 0,95 octavas,
    medido con los mapas rankeados; así una canción a 276 (como *Kaishin no Ichigeki!*) no
    se queda en 138.

## Validación con la carpeta Songs de osu!

`tools/` contiene las herramientas usadas para ajustar el algoritmo. Comparan el
resultado con los timing points que pusieron los mappers:

```powershell
python tools/scan_osu.py "E:\osu!\Songs" tools/osu_index.json
python tools/evaluate.py 60 30 0
```

Resultados en 91 canciones que no se usaron para ajustar el algoritmo (60 con BPM
variable, 30 con BPM fijo y el mapa de Haiboku no Altra Vita):

* **Beats exactos** (beats del mapa con un beat del programa a ±25 ms): 79% en canciones de
  BPM fijo y 71% en las de BPM variable (92% y 81% si se acepta caer a medio beat).
  El error típico de los que coinciden es de 7 ms.
* BPM correcto (±2%) el 96% del tiempo en canciones de BPM fijo y el 78% en variables
  (99% y 94% contando el doble y la mitad).
* Haiboku no Altra Vita: el acelerando de 120 a 231 sale escalón a escalón y coincide
  con el 99% de los beats del mapa.
* Tres mapas rankeados de osu!mania (beats del mapa con un beat del programa a ±25 ms):
  * *terminal 11 - tilde's revenge*: 99.8%. El mapa tiene 582 líneas rojas que alternan
    200.000 / 200.015; son ajustes del mapper, la rejilla es la misma.
  * *Terminal 11 - Bullets Over Brainwaves*: 93.7% con **½×**. El mapa está a 117 y el programa
    propone 234 (el doble). El ritardando de 1:40 a 1:46 (117 → 93) sale con una línea por beat.
    En los primeros 20 s las líneas del mapa van ~20 ms por detrás de los golpes del audio, y ahí
    está casi todo lo que falta.
  * *Queen - Bohemian Rhapsody*: 49% con **½×**. La balada (hasta 3:00) coincide bien, pero es
    una canción tocada sin metrónomo, con el mapa a mano (394 líneas rojas) y partes de 72, 105,
    140, 74 y 116 BPM. Una sola octava para toda la canción no encaja en todas.
* Los cambios con el mismo BPM aparecen como "reajuste de offset", como cuando un mapper
  recoloca la rejilla en una canción grabada en directo.

Comparación con 650 mapas **rankeados y loved** de osu!mania de la carpeta Songs (500 de BPM
fijo y 150 de BPM variable, elegidos al azar; el BPM de un mapa rankeado está revisado):

| | antes | ahora |
|---|---|---|
| BPM fijo: BPM exacto del mapa (±0,05) | 83,8 % | 85,4 % |
| BPM fijo: doble o mitad del mapa | 14,0 % | 13,2 % |
| BPM fijo: casi exacto (209,95 en vez de 210) | 1,2 % | 0,6 % |
| Pulsos del mapa a ±25 ms (BPM fijo) | 85,0 % | 87,7 % |
| Pulsos del mapa a ±25 ms (BPM variable) | 82,3 % | 84,5 % |
| Fase correcta (rejilla no corrida medio pulso) | 84,5 % | 87,5 % |

El doble o la mitad que queda es convención del mapper: hay mapas de 128 cronometrados a 256
y otros a 128 con el mismo tipo de música. Para esos están **½×** / **2×**.

Limitaciones:

* Las secciones a medio tiempo o a doble tiempo (160 → 80) se suelen reportar con el
  mismo BPM. Musicalmente el pulso es el mismo, aunque en osu! a veces se mapeen distinto.
* Las intros y outros sin batería (ambient, fade-out) pueden dar un BPM dudoso.
* Un cambio de BPM que el mapper pone de golpe puede salir como una subida por escalones,
  y al revés.
* En música en directo hay que usar el modo directo. Con él, en *Parannoul - Into the Endless
  Night (Live)* coinciden el 84% de los beats del mapa en la parte con batería, frente al 71%
  con BPM fijo. En la parte ambiental (min 26–32) y donde el mapper dobla el tempo (120 → 240)
  sigue fallando bastante.
* El modo directo no se activa siempre: en canciones de estudio pone líneas de más y baja la
  precisión (71% → 68% de beats exactos).

## Ideas tomadas de ArrowVortex

Se revisó el código de [ArrowVortex](https://github.com/uvcat7/ArrowVortex) 1.1.0, el editor de
Etterna/StepMania que también usan los mappers de osu!. Es GPL‑3, así que **no se copió código**: tres
ideas se reescribieron desde cero sobre el motor propio.

| ArrowVortex | Aquí |
|---|---|
| *Find BPM* sobre la zona seleccionada, con los 3 mejores candidatos | Tecla **B**. Cada BPM candidato se prueba plegando los golpes sobre su periodo (con medio peso para los contratiempos) y quitando la tendencia de los periodos largos. Luego se afina con la DFT larga del analizador, se redondea a entero o a .5 si encaja igual y se ordena dando preferencia al BPM típico. En 38 mapas de BPM fijo (12 s de cada uno) el primer candidato es el BPM del mapa el 89% de las veces, y el 97% está entre los 3. |
| Velocidad de reproducción 10–400% | Selector del 25% al 200%, con el metrónomo alineado. |
| Filtro de graves/agudos en la forma de onda | Tecla **W** con zoom. |

* Del editor de ArrowVortex se tomaron, también reescritas desde cero: notas por tecla de columna en la
  línea, colores por snap, cambiar el snap con ← →, tick en cada nota (F4) y en cada beat (F3), minimapa
  de densidad, forma de onda junto a las columnas, espejo y copiar/pegar en la línea.
* ArrowVortex no detecta cambios de BPM a lo largo de la canción, ni modo directo, ni normalizado de SV.
  Eso ya lo hacía este programa.
* También comprueba el contratiempo para fijar el offset. Aquí se probó y empeoraba (76% → 59% de offsets
  a ±25 ms), así que no se usa.

## Licencia

[MIT](LICENSE).
