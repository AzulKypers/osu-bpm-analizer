import re
import tkinter as tk
from tkinter import ttk

from . import i18n
from . import widgets as W
from .i18n import t
from .widgets import ACCENT, ACCENT_HI, BG, BLUE, BORDER, CARD, CARD2, FAINT, FG, GREEN, MUTED, WARN, card

ES = [
    ('start', '🚀', 'Primeros pasos', [
        ('p', 'osu! BPM Analizer escucha una canción y te dice a qué BPM va y dónde cambia, con la precisión '
              'que necesita un mapa de osu!. Con eso puedes copiar las líneas rojas a tu .osu, mapear '
              'osu!mania aquí mismo en el Editor y normalizar la velocidad de scroll (SV).'),
        ('steps', [
            'Arrastra un audio (mp3, ogg, wav, flac) a la ventana, o pulsa {Ctrl+O}. También puedes abrir una '
            'carpeta entera con {Ctrl+Shift+O}.',
            'Espera unos segundos: la barra de abajo dice cuántas quedan. El resultado se guarda en la '
            'biblioteca y la próxima vez carga al instante.',
            'Mira la gráfica y escucha con {Espacio}. Activa el metrónomo con {M}: si los clics caen en el '
            'golpe, el timing está bien.',
            'Copia el timing con {Ctrl+Shift+T} y pégalo bajo [TimingPoints] en tu .osu, o abre el Editor '
            '({Ctrl+E}) para mapear directamente.',
        ]),
        ('tip', 'Si el BPM sale al doble o a la mitad de lo que esperabas (117 en vez de 234), pulsa {H} o '
                '{D}. Es cuestión de criterio del mapper, no un error del audio.'),
    ]),
    ('analyzer', '♪', 'Analizador', [
        ('p', 'A la izquierda está la biblioteca con todas las canciones que abriste. Filtra con {Ctrl+F}, '
              'muévete con las flechas y quita una canción con {Supr}.'),
        ('h', 'La gráfica'),
        ('li', 'La línea de color es el BPM a lo largo de la canción; las líneas azules punteadas marcan cada '
               'cambio. Detrás se ve la forma de onda.'),
        ('li', 'Clic para saltar a ese punto. Rueda o {Z} / {X} para acercar y alejar, {0} para ver todo, '
               'arrastrar con clic derecho para desplazarte.'),
        ('li', 'Al acercarte aparecen las líneas de cada pulso: así compruebas que caen sobre los golpes de '
               'la onda. {W} cambia la onda entre completa, graves y agudos.'),
        ('li', '{Mayús}+arrastrar selecciona un tramo y {B} busca su BPM exacto, con candidatos para '
               'escuchar y copiar.'),
        ('h', 'Reproducción'),
        ('li', '{Espacio} reproduce o pausa, {←} / {→} saltan 5 s, {RePág} / {AvPág} van al cambio de BPM '
               'anterior o siguiente, {Inicio} vuelve al principio.'),
        ('li', '{M} metrónomo sobre el timing detectado ({Mayús+M} cambia el sonido: clic, batería o bombo), {,} / {.} velocidad (25–200 %, como en osu! el tono no cambia), {+} / {−} volumen.'),
        ('h', 'Resultado'),
        ('li', 'El número grande es el BPM principal. La tabla de cambios dice si cada cambio sube, baja, '
               'o es un acelerando / ritardando.'),
        ('li', 'Tempo ½× / 2× ({H} / {D}) cambia la octava sólo para esa canción y se recuerda.'),
        ('li', 'Modo directo ({L}) para grabaciones en vivo: pone una línea por compás donde el músico '
               'acelera o frena. Se activa solo si el título dice "live".'),
        ('li', 'Botones de abajo: copiar los cambios, copiar TimingPoints, guardar JSON, normalizar el mapa '
               'y reanalizar ({Ctrl+R}).'),
    ]),
    ('how', '⚙', 'Cómo detecta el BPM', [
        ('p', 'El análisis tiene varias pasadas, todas sobre el audio:'),
        ('steps', [
            'Detecta los ataques (golpes, notas) y calcula qué periodicidades se repiten en cada momento.',
            'Divide la canción en tramos de tempo estable y elige el camino más coherente entre ellos.',
            'Sigue los pulsos uno a uno y sólo cambia un tramo si su rejilla encaja claramente mejor con '
            'los golpes.',
            'Afina cada BPM y su desfase al milisegundo, y aplica la octava que elijas.',
            'Si el BPM queda a menos de 0,07 de un entero (209,95) y el entero encaja igual con los golpes, '
            'usa el entero (210), como hacen los mappers.',
            'Elige la fase mirando graves, medios y agudos por separado: si el bajo profundo suena seguido y '
            'los medios marcan el contratiempo, la línea roja va en el contratiempo.',
            'En los cambios de tempo graduales prueba un acelerando por pasos (una línea por pulso) y lo '
            'usa sólo si encaja al menos un 20 % mejor que un cambio brusco.',
        ]),
        ('p', 'Comparado con 650 mapas rankeados y loved de osu!mania: en canciones de BPM fijo da el BPM '
              'exacto del mapa en el 85 % y casi todo el resto es el doble o la mitad, que depende de cómo '
              'lo cronometró el mapper (usa ½× / 2×). El 88 % de los pulsos del mapa caen a ±25 ms. '
              'Canciones con rubato fuerte, como Bohemian Rhapsody, siguen necesitando retoque a mano.'),
        ('tip', 'Ajustes → Sensibilidad: "Baja" si ves cambios donde la canción es constante, "Alta" si se '
                'le escapan cambios reales. Después pulsa {Ctrl+R}.'),
    ]),
    ('editor', '✎', 'Editor de mania', [
        ('p', 'Abre una canción en el Analizador y ve al Editor ({Ctrl+E}). Verás los mapas de esa '
              'canción: haz clic en uno para editarlo, o crea una dificultad nueva (teclas, HP, OD y el '
              'timing detectado o copiado de otra dificultad).'),
        ('p', 'La pantalla se parece al editor de osu!: arriba la línea de tiempo (con {+} / {−} para el zoom) y el '
              'divisor de ritmo; a la izquierda las herramientas y los hitsounds; abajo el tiempo, el %, la barra '
              'de la canción (kiai en naranja, marcadores en azul, líneas rojas), ▶ ⏸ ■ y la velocidad.'),
        ('h', 'Ratón'),
        ('li', 'Herramientas: Select (solo seleccionar y mover), Nota (clic pone una nota, arrastrar hace una larga) '
               'y Hold (cada clic hace una nota larga).'),
        ('li', 'Whistle / Finish / Clap: con notas seleccionadas les pone o quita ese hitsound; sin selección, las '
               'notas nuevas lo llevan.'),
        ('li', 'Clic en una columna pone una nota; arrastrar hacia arriba la convierte en nota larga.'),
        ('li', 'Clic derecho (o arrastrar) borra. {Mayús}+arrastrar selecciona con un recuadro; arrastra la '
               'selección para moverla.'),
        ('li', 'Rueda para avanzar o retroceder, {Ctrl}+rueda zoom, {Mayús}+rueda cambia la división.'),
        ('h', 'Teclado'),
        ('li', 'Teclas de columna ({1}…{0} o la distribución de osu!, como {D} {F} {J} {K}): ponen notas '
               'en el cursor. Mientras suena la canción graban en vivo; mantener pulsado hace nota larga.'),
        ('li', '{←} / {→} división (1/1 … 1/16), {↑} / {↓} mover un paso, {RePág} / {AvPág} un compás, '
               '{Mayús}+flechas mueven la selección.'),
        ('li', '{Ctrl+Z} / {Ctrl+Y} deshacer y rehacer, {Ctrl+C} / {X} / {V} copiar, cortar y pegar, '
               '{Ctrl+A} todo, {Ctrl+H} espejo, {Supr} borrar.'),
        ('li', '{F3} metrónomo, {F4} sonido de cada nota, {Ctrl+S} guardar (la primera vez crea un .bak). '
               '"Exportar" genera un .osz.'),
        ('h', 'Vista'),
        ('li', '"Fondo del mapa" muestra el fondo de la dificultad detrás de las columnas, oscurecido con su deslizador.'),
        ('li', 'Separación "Notas" separa las notas en el tiempo para que no se vean pegadas (igual que {Ctrl}+rueda); '
               '"Columnas" deja un espacio entre columnas, como el column spacing de las skins de osu!.'),
        ('li', '"▦ Patrón" ({F6}) deja un patrón de la guía abierto a la izquierda mientras mapeas. Haz clic en '
               'cualquier patrón de la página Patrones para abrirlo aquí, o recórrelos con ◀ ▶. "Insertar en el '
               'cursor" lo pone en tu mapa con el snap actual; "Copiar" lo guarda para pegarlo con {Ctrl+V}.'),
        ('li', '"◫ Mapa al lado" ({F7}) muestra otra dificultad de la canción (u otro .osu) junto a la tuya, '
               'moviéndose con los mismos tiempos, para comparar o copiar ideas.'),
        ('h', 'Información y timing del mapa'),
        ('li', '"ⓘ Info del mapa" ({F5}) es el Song Setup de osu!: artista y título (romanizado y original), mapper, '
               'nombre de la dificultad, fuente, tags, HP, OD, el preview (con "Cursor" usa la posición actual), el '
               'silencio inicial y el sampleset. Avisa si pones letras que osu! no acepta en los campos romanizados. '
               'Puede copiar artista, título, mapper, fuente y tags a las otras dificultades del set al guardar.'),
        ('li', '"⏱ Timing" ({F8}) lista todas las líneas rojas y verdes. Elige una para editar su tiempo, BPM, '
               'compás y "omitir la primera línea de compás" (rojas) o su SV (verdes), además del sampleset, el '
               'volumen y el kiai. Hay botones para añadir una línea roja o verde en el cursor, eliminar, y '
               '"Mover todo" para correr el mapa entero unos ms (líneas, notas y marcadores) si el offset está mal.'),
        ('li', 'Todo se deshace con {Ctrl+Z}, también desde la ventana de Timing.'),
        ('tip', 'Tras guardar, pulsa {F5} en la selección de canciones de osu! para recargar el mapa.'),
    ]),
    ('timing', '⏱', 'Timing en el editor', [
        ('p', 'Las líneas rojas se ven como marcas gruesas, del color de acento, en la franja a la derecha de las columnas, junto '
              'a las rayitas de cada pulso.'),
        ('li', 'Arrastra una marca gruesa para mover la línea; arrastra una rayita de pulso para estirar o '
               'encoger el BPM desde esa línea.'),
        ('li', '{T} añade una línea roja en el cursor, {Ctrl+T} abre el editor de la línea actual, '
               '{Ctrl+Supr} la borra.'),
        ('li', '{Ctrl+←} / {Ctrl+→} mueven el offset 1 ms, {Ctrl+↑} / {Ctrl+↓} cambian el BPM; con '
               '{Mayús} el paso es más grande.'),
        ('li', '{Ctrl+G} busca el BPM exacto del tramo escuchando el audio.'),
        ('li', '{Ctrl+B} pone o quita un marcador (línea azul, como en el editor de osu!) en el cursor; '
               '{Ctrl+Mayús+B} quita el más cercano. Se guardan en el .osu.'),
        ('li', 'Kiai como en osu!: pon un marcador donde empieza cada estribillo y otro donde acaba, y pulsa '
               '"⇄ Kiai entre marcadores": une los marcadores de dos en dos (1º→2º, 3º→4º…) y cada pareja es un kiai.'),
        ('li', '{Ctrl+I} kiai: entre dos marcadores lo pone o quita de uno al otro; con notas seleccionadas, en ese '
               'tramo; si no, empieza un kiai en el cursor (o lo termina si ya estás dentro). Se ve como una franja naranja.'),
        ('li', '"✕ Cerrar" ({Ctrl+W}) cierra la dificultad que estás editando y pregunta si guardar los cambios.'),
        ('li', 'Con "Las notas siguen al timing" activado, las notas y líneas verdes de ese tramo se mueven '
               'con la línea roja y conservan su posición en el compás.'),
    ]),
    ('tools', '⌖', 'Herramientas: BPM manual', [
        ('p', 'La página Herramientas ({Ctrl+5}) sirve para sacar la BPM a mano y comprobar si tu timing '
              '(una o varias red lines) encaja con toda la canción.'),
        ('h', 'Tap tempo'),
        ('steps', [
            'Elige la canción en el Analizador y ve a Herramientas.',
            'Pon la canción con {Espacio} y pulsa {T} en cada pulso (o el botón Tocar). Con la canción sonando '
            'también se mide el offset.',
            'Tras 8–16 toques pulsa "Afinar": busca la BPM y el offset exactos cerca de lo que tocaste.',
            '"Usar →" pasa lo tocado a la sección seleccionada. {Esc} borra los toques.',
        ]),
        ('li', 'Velocidad 25 % / 50 % / 75 % / 100 % (o {,} / {.}) baja la canción para tocar con más precisión. '
               'Los toques se miden en tiempo de la canción, así que la BPM sale bien a cualquier velocidad.'),
        ('li', '"⟲ Limpiar todo" borra los toques, las secciones y la comprobación para empezar de cero.'),
        ('h', 'Varias BPM (secciones)'),
        ('li', 'Cada fila de "Secciones de BPM" es una red line: inicio, BPM y compás. La primera es el offset.'),
        ('li', '"+ Añadir" (o {A}) crea una red line en el cursor de reproducción, pegada al pulso. "− Quitar" (o {Supr}) la borra.'),
        ('li', '"Pegar .osu" lee las red lines que copies de [TimingPoints]; "Del análisis" carga las que encontró el analizador.'),
        ('li', 'Elige una fila para editar su BPM, inicio y compás a la derecha. ×2 y ÷2 cambian de octava. '
               'Rueda sobre la BPM: ±0,01 (Mayús ±1); sobre el inicio: ±1 ms (Mayús ±10).'),
        ('h', 'Comprobar contra la canción'),
        ('steps', [
            'Pulsa "Comprobar contra el audio" ({Intro}).',
            'La gráfica, con la forma de onda de fondo, enseña el desfase de cada pulso: verde a tiempo, rojo '
            'desfasado, amarillo acentos a contratiempo (suele estar bien). Las líneas discontinuas son tus red lines.',
            'La tabla dice en qué sección (#) y qué pasa: "Otra BPM" (con la BPM local), "Deriva" (la BPM está un '
            'poco mal) u "Offset desplazado" (hace falta otra red line ahí). La columna Encaje da el % por sección.',
            'Doble clic en una fila o clic en la gráfica para escuchar ese momento.',
        ]),
        ('li', 'Si una sección encaja mejor con otra BPM u otro inicio, sale la sugerencia; "Aplicar sugerencia" la copia y vuelve a comprobar.'),
        ('li', '"Escuchar con esta rejilla" pone el metrónomo en tu timing. El sonido puede ser clic, batería '
               '(bombo, caja y charles siguiendo el compás) o bombo; se cambia en el desplegable o con {Mayús+M}.'),
        ('li', '"Copiar timing (.osu)" copia tus red lines más una por cada sección marcada, listas para [TimingPoints].'),
        ('tip', 'La tolerancia (15 ms por defecto) decide cuándo un pulso cuenta como desfasado.'),
        ('h', 'Calculadoras'),
        ('li', 'Duración de cada snap (1/1 a 1/16) para la BPM de la sección elegida.'),
        ('li', 'SV para una BPM de referencia, ms por pulso ↔ BPM, y conversor de tiempo ms ↔ mm:ss:ms que dice '
               'en qué sección, compás y pulso cae.'),
    ]),
    ('patterns', '▦', 'Guía de patrones', [
        ('p', 'La página Patrones ({Ctrl+6}) dibuja un ejemplo de cada patrón de osu!mania (streams, jacks, trills, '
              'LN, 7K…) con una explicación corta, más los términos de mapping y de SV.'),
        ('li', 'Los nombres se dejan en inglés, que es como los usa la comunidad; la explicación va en tu idioma.'),
        ('li', 'Haz clic en un patrón para abrirlo en el panel del Editor ({F6}) y tenerlo a la vista mientras mapeas.'),
        ('li', 'Escribe en el buscador ({Ctrl+F}) para filtrar, por ejemplo "jack" o "LN".'),
        ('li', 'El botón "Guía en la wiki de osu!" abre la página oficial de patrones de osu!mania en tu navegador.'),
    ]),
    ('normalizer', '≈', 'Normalizador (SV)', [
        ('p', 'En osu!mania la velocidad de las notas depende del BPM. Si una canción cambia de BPM, el '
              'normalizador añade o ajusta líneas verdes para que todo se vea a la misma velocidad. Las '
              'líneas rojas no se tocan.'),
        ('steps', [
            'Elige el .osu (o "Usar la canción del analizador") y la dificultad.',
            'Elige el BPM de referencia: por defecto el que más dura.',
            'Decide si conservar el SV que ya tenía el mapa (se multiplica) o reemplazarlo.',
            'Mira la vista previa ({Ctrl+P}) y pulsa Normalizar ({Ctrl+Enter}).',
        ]),
        ('li', 'Salida: dificultad nueva (recomendado), sobrescribir con copia .bak, o portapapeles.'),
        ('li', 'Si el mapa ya estaba normalizado lo detecta, así que aplicarlo dos veces no lo estropea.'),
        ('li', 'Desde el Analizador, {Ctrl+Shift+N} crea el timing detectado ya normalizado, listo para pegar.'),
    ]),
    ('library', '◷', 'Historial y ajustes', [
        ('li', 'Historial: canciones analizadas y normalizaciones hechas. Doble clic para abrir una canción.'),
        ('li', 'Ajustes: idioma, sensibilidad, BPM típico (decide entre doble y mitad: 170 va bien para '
               'osu!), carpeta Songs de osu! y la base de datos.'),
        ('li', 'Todo se guarda en %APPDATA%\\osu-BPM-Analizer\\library.db. "Vaciar caché" obliga a '
               'reanalizar; tus mapas no se tocan.'),
    ]),
    ('keys', '⌨', 'Atajos generales', [
        ('li', '{Ctrl+K} paleta de comandos: escribe lo que quieres hacer y pulsa {Intro}.'),
        ('li', '{F1} esta ayuda, {F2} lista de todos los atajos.'),
        ('li', '{Ctrl+1} Analizador, {Ctrl+E} Editor, {Ctrl+5} Herramientas, {Ctrl+6} Patrones, {Ctrl+2} Normalizador, '
               '{Ctrl+3} Historial, {Ctrl+4} Ajustes.'),
        ('li', '{Ctrl+L} cambia el idioma, {Ctrl+Mayús+L} cambia de tema, {Ctrl+Q} sale.'),
        ('li', 'En Ajustes → Apariencia eliges tema (7), color de acento y tamaño del texto.'),
        ('li', '{Tab} / {Mayús+Tab} mueven el foco entre botones. Los atajos de una tecla no actúan '
               'mientras escribes en un cuadro de texto.'),
    ]),
]

EN = [
    ('start', '🚀', 'Getting started', [
        ('p', 'osu! BPM Analizer listens to a song and tells you its BPM and where it changes, as precisely '
              'as an osu! map needs. With that you can copy the red lines to your .osu, map osu!mania right '
              'here in the Editor and normalize scroll speed (SV).'),
        ('steps', [
            'Drop an audio file (mp3, ogg, wav, flac) on the window, or press {Ctrl+O}. You can also open a '
            'whole folder with {Ctrl+Shift+O}.',
            'Wait a few seconds: the bar at the bottom shows how many are left. The result is saved in the '
            'library and loads instantly next time.',
            'Look at the graph and listen with {Space}. Turn on the metronome with {M}: if the clicks land on '
            'the beat, the timing is right.',
            'Copy the timing with {Ctrl+Shift+T} and paste it under [TimingPoints] in your .osu, or open the '
            'Editor ({Ctrl+E}) to map directly.',
        ]),
        ('tip', 'If the BPM is double or half what you expected (117 instead of 234), press {H} or {D}. That '
                'is a mapper\'s choice, not an audio error.'),
    ]),
    ('analyzer', '♪', 'Analyzer', [
        ('p', 'On the left is the library with every song you opened. Filter with {Ctrl+F}, move with the '
              'arrows and remove a song with {Delete}.'),
        ('h', 'The graph'),
        ('li', 'The coloured line is the BPM over the song; the dashed blue lines mark each change. The '
               'waveform is drawn behind.'),
        ('li', 'Click to seek. Wheel or {Z} / {X} to zoom in and out, {0} to see everything, right-drag to '
               'pan.'),
        ('li', 'Zoomed in, a line appears on every beat so you can check it lands on the hits of the wave. '
               '{W} switches the wave between full, bass and treble.'),
        ('li', '{Shift}+drag selects a stretch and {B} finds its exact BPM, with candidates to listen to and '
               'copy.'),
        ('h', 'Playback'),
        ('li', '{Space} plays or pauses, {←} / {→} skip 5 s, {PgUp} / {PgDn} go to the previous or next BPM '
               'change, {Home} goes back to the start.'),
        ('li', '{M} metronome on the detected timing ({Shift+M} changes the sound: click, drums or kick), {,} / {.} speed (25–200 %, like osu! the pitch stays the same), {+} / {−} volume.'),
        ('h', 'Result'),
        ('li', 'The big number is the main BPM. The changes table says whether each change goes up, down, or '
               'is an accelerando / ritardando.'),
        ('li', 'Tempo ½× / 2× ({H} / {D}) changes the octave for that song only and is remembered.'),
        ('li', 'Live mode ({L}) is for live recordings: it puts one line per bar where the band speeds up or '
               'slows down. It turns on by itself when the title says "live".'),
        ('li', 'Buttons at the bottom: copy changes, copy TimingPoints, save JSON, normalize the map and '
               'reanalyze ({Ctrl+R}).'),
    ]),
    ('how', '⚙', 'How BPM is detected', [
        ('p', 'The analysis runs several passes, all on the audio:'),
        ('steps', [
            'It finds the attacks (hits, notes) and works out which periods repeat at each moment.',
            'It splits the song into stretches of steady tempo and picks the most consistent path through '
            'them.',
            'It follows the beats one by one and only replaces a stretch when its grid clearly fits the hits '
            'better.',
            'It refines each BPM and its offset to the millisecond, and applies the octave you chose.',
            'If the BPM is within 0.07 of a whole number (209.95) and the whole number fits the hits as well, '
            'it uses the whole number (210), like mappers do.',
            'It picks the phase by looking at lows, mids and highs separately: if the sub-bass is continuous '
            'and the mids mark the off-beat, the red line goes on the off-beat.',
            'At gradual tempo changes it tries a stepped accelerando (one line per beat) and keeps it only if '
            'it fits at least 20 % better than a sudden change.',
        ]),
        ('p', 'Checked against 650 ranked and loved osu!mania maps: on constant-BPM songs it gives the exact '
              'BPM of the map 85 % of the time and nearly all the rest is double or half, which depends on how '
              'the mapper timed it (use ½× / 2×). 88 % of the map beats land within ±25 ms. Songs with heavy '
              'rubato, like Bohemian Rhapsody, still need hand tweaking.'),
        ('tip', 'Settings → Sensitivity: "Low" if you see changes where the song is constant, "High" if real '
                'changes are missed. Then press {Ctrl+R}.'),
    ]),
    ('editor', '✎', 'mania editor', [
        ('p', 'Open a song in the Analyzer and go to the Editor ({Ctrl+E}). You will see that song\'s maps: '
              'click one to edit it, or create a new difficulty (keys, HP, OD and the detected timing or one '
              'copied from another difficulty).'),
        ('p', 'The screen looks like the osu! editor: the timeline on top (with {+} / {−} to zoom) and the beat snap '
              'divisor; tools and hitsounds on the left; at the bottom the time, the %, the song bar (kiai in orange, '
              'bookmarks in blue, red lines), ▶ ⏸ ■ and the playback rate.'),
        ('h', 'Mouse'),
        ('li', 'Tools: Select (only select and move), Note (click places a note, drag makes a long one) and Hold '
               '(every click makes a long note).'),
        ('li', 'Whistle / Finish / Clap: with notes selected it adds or removes that hitsound; with nothing selected, '
               'new notes get it.'),
        ('li', 'Click a column to place a note; drag upwards to make it a hold note.'),
        ('li', 'Right-click (or drag) erases. {Shift}+drag box-selects; drag the selection to move it.'),
        ('li', 'Wheel to move forward or back, {Ctrl}+wheel to zoom, {Shift}+wheel changes the snap.'),
        ('h', 'Keyboard'),
        ('li', 'Column keys ({1}…{0} or the osu! layout, like {D} {F} {J} {K}) place notes at the cursor. '
               'While the song plays they record live; holding a key makes a hold note.'),
        ('li', '{←} / {→} snap (1/1 … 1/16), {↑} / {↓} move one step, {PgUp} / {PgDn} one bar, '
               '{Shift}+arrows move the selection.'),
        ('li', '{Ctrl+Z} / {Ctrl+Y} undo and redo, {Ctrl+C} / {X} / {V} copy, cut and paste, {Ctrl+A} all, '
               '{Ctrl+H} mirror, {Delete} erase.'),
        ('li', '{F3} metronome, {F4} hitsound on every note, {Ctrl+S} save (the first time it writes a .bak). '
               '"Export" builds an .osz.'),
        ('h', 'View'),
        ('li', '"Map background" shows the difficulty background behind the columns, dimmed with its slider.'),
        ('li', 'Spacing "Notes" spreads the notes out in time so they do not look stuck together (same as {Ctrl}+wheel); '
               '"Columns" leaves a gap between columns, like column spacing in osu! skins.'),
        ('li', '"▦ Pattern" ({F6}) keeps a pattern from the guide open on the left while you map. Click any pattern '
               'in the Patterns page to open it here, or browse with ◀ ▶. "Insert at the cursor" puts it in your map '
               'with the current snap; "Copy" keeps it to paste with {Ctrl+V}.'),
        ('li', '"◫ Map beside" ({F7}) shows another difficulty of the song (or any .osu) next to yours, scrolling '
               'with the same times, to compare or borrow ideas.'),
        ('h', 'Map info and timing'),
        ('li', '"ⓘ Map info" ({F5}) is the Song Setup of osu!: artist and title (romanised and original), mapper, '
               'difficulty name, source, tags, HP, OD, the preview point ("Cursor" uses the current position), the '
               'audio lead-in and the sampleset. It warns about letters osu! does not accept in the romanised fields. '
               'It can copy artist, title, mapper, source and tags to the other difficulties of the set when saving.'),
        ('li', '"⏱ Timing" ({F8}) lists every red and green line. Pick one to edit its time, BPM, meter and "omit '
               'first bar line" (red) or its SV (green), plus sampleset, volume and kiai. There are buttons to add a '
               'red or green line at the cursor, delete, and "Move everything" to shift the whole map a few ms '
               '(lines, notes and bookmarks) when the offset is off.'),
        ('li', 'Everything can be undone with {Ctrl+Z}, also from the Timing window.'),
        ('tip', 'After saving, press {F5} in osu!\'s song select to reload the map.'),
    ]),
    ('timing', '⏱', 'Timing in the editor', [
        ('p', 'Red lines show as thick marks, in the accent colour, in the strip right of the columns, next to the small tick of '
              'every beat.'),
        ('li', 'Drag a thick mark to move the line; drag a beat tick to stretch or squeeze the BPM from that '
               'line.'),
        ('li', '{T} adds a red line at the cursor, {Ctrl+T} edits the current line, {Ctrl+Delete} deletes it.'),
        ('li', '{Ctrl+←} / {Ctrl+→} move the offset by 1 ms, {Ctrl+↑} / {Ctrl+↓} change the BPM; with '
               '{Shift} the step is bigger.'),
        ('li', '{Ctrl+G} finds the exact BPM of the section by listening to the audio.'),
        ('li', '{Ctrl+B} puts or removes a bookmark (blue line, as in the osu! editor) at the cursor; '
               '{Ctrl+Shift+B} removes the nearest one. They are saved in the .osu.'),
        ('li', 'Kiai like in osu!: put a bookmark where each chorus starts and another where it ends, then press '
               '"⇄ Kiai between bookmarks": it joins the bookmarks in pairs (1st→2nd, 3rd→4th…) and each pair becomes a kiai.'),
        ('li', '{Ctrl+I} kiai: between two bookmarks it turns kiai on or off from one to the other; with notes selected, '
               'on that range; otherwise it starts a kiai at the cursor (or ends it if you are inside one). It shows as an orange band.'),
        ('li', '"✕ Close" ({Ctrl+W}) closes the difficulty you are editing and asks to save changes.'),
        ('li', 'With "Notes follow the timing" on, the notes and green lines of that section move with the red '
               'line and keep their place in the bar.'),
    ]),
    ('tools', '⌖', 'Tools: manual BPM', [
        ('p', 'The Tools page ({Ctrl+5}) is for finding the BPM by hand and checking whether your timing (one or '
              'more red lines) fits the whole song.'),
        ('h', 'Tap tempo'),
        ('steps', [
            'Pick the song in the Analyzer and go to Tools.',
            'Play the song with {Space} and press {T} on every beat (or the Tap button). While the song plays the '
            'offset is measured too.',
            'After 8–16 taps press "Refine": it finds the exact BPM and offset near what you tapped.',
            '"Use →" copies the taps to the selected section. {Esc} clears the taps.',
        ]),
        ('li', 'Speed 25 % / 50 % / 75 % / 100 % (or {,} / {.}) slows the song down so you can tap more precisely. '
               'Taps are measured in song time, so the BPM is right at any speed.'),
        ('li', '"⟲ Clear all" clears the taps, the sections and the check to start again.'),
        ('h', 'Several BPMs (sections)'),
        ('li', 'Each row of "BPM sections" is a red line: start, BPM and meter. The first one is the offset.'),
        ('li', '"+ Add" (or {A}) creates a red line at the playhead, snapped to the beat. "− Remove" (or {Del}) deletes it.'),
        ('li', '"Paste .osu" reads red lines copied from [TimingPoints]; "From analysis" loads the ones the analyzer found.'),
        ('li', 'Pick a row to edit its BPM, start and meter on the right. ×2 and ÷2 change the octave. Wheel on the '
               'BPM: ±0.01 (Shift ±1); on the start: ±1 ms (Shift ±10).'),
        ('h', 'Check against the song'),
        ('steps', [
            'Press "Check against the audio" ({Enter}).',
            'The plot, with the waveform behind it, shows how far off every beat is: green on time, red off, yellow '
            'off-beat accents (usually fine). Dashed lines are your red lines.',
            'The table tells which section (#) and what happens: "Different BPM" (with the local BPM), "Drift" (the '
            'BPM is slightly wrong) or "Offset slip" (another red line is needed there). The Fit column gives the % per section.',
            'Double-click a row or click the plot to listen there.',
        ]),
        ('li', 'If a section fits better with another BPM or start, a suggestion appears; "Apply suggestion" copies it and checks again.'),
        ('li', '"Listen with this grid" puts the metronome on your timing. The sound can be click, drums (kick, snare '
               'and hi-hat following the bar) or kick; change it in the drop-down or with {Shift+M}.'),
        ('li', '"Copy timing (.osu)" copies your red lines plus one for every flagged section, ready for [TimingPoints].'),
        ('tip', 'The tolerance (15 ms by default) decides when a beat counts as off.'),
        ('h', 'Calculators'),
        ('li', 'Length of every snap (1/1 to 1/16) for the BPM of the selected section.'),
        ('li', 'SV for a reference BPM, ms per beat ↔ BPM, and a ms ↔ mm:ss:ms converter that says which section, '
               'bar and beat a moment falls on.'),
    ]),
    ('patterns', '▦', 'Pattern guide', [
        ('p', 'The Patterns page ({Ctrl+6}) draws an example of every osu!mania pattern (streams, jacks, trills, LNs, '
              '7K…) with a short explanation, plus mapping and SV terms.'),
        ('li', 'Names stay in English, the way the community uses them; the explanation is in your language.'),
        ('li', 'Click a pattern to open it in the Editor panel ({F6}) and keep it in view while you map.'),
        ('li', 'Type in the search box ({Ctrl+F}) to filter, for example "jack" or "LN".'),
        ('li', 'The "osu! wiki guide" button opens the official osu!mania pattern page in your browser.'),
    ]),
    ('normalizer', '≈', 'Normalizer (SV)', [
        ('p', 'In osu!mania note speed depends on the BPM. When a song changes BPM, the normalizer adds or '
              'adjusts green lines so everything scrolls at the same speed. Red lines are never changed.'),
        ('steps', [
            'Choose the .osu (or "Use the analyzer\'s song") and the difficulty.',
            'Choose the reference BPM: by default the one that lasts longest.',
            'Decide whether to keep the map\'s existing SV (it is multiplied) or replace it.',
            'Check the preview ({Ctrl+P}) and press Normalize ({Ctrl+Enter}).',
        ]),
        ('li', 'Output: new difficulty (recommended), overwrite with a .bak copy, or clipboard.'),
        ('li', 'An already normalized map is detected, so applying it twice does no harm.'),
        ('li', 'From the Analyzer, {Ctrl+Shift+N} builds the detected timing already normalized, ready to '
               'paste.'),
    ]),
    ('library', '◷', 'History and settings', [
        ('li', 'History: analyzed songs and normalizations done. Double-click to open a song.'),
        ('li', 'Settings: language, sensitivity, typical BPM (decides between double and half: 170 suits '
               'osu!), osu! Songs folder and the database.'),
        ('li', 'Everything is stored in %APPDATA%\\osu-BPM-Analizer\\library.db. "Clear cache" forces a '
               'reanalysis; your maps are not touched.'),
    ]),
    ('keys', '⌨', 'General shortcuts', [
        ('li', '{Ctrl+K} command palette: type what you want to do and press {Enter}.'),
        ('li', '{F1} this help, {F2} list of every shortcut.'),
        ('li', '{Ctrl+1} Analyzer, {Ctrl+E} Editor, {Ctrl+5} Tools, {Ctrl+6} Patterns, {Ctrl+2} Normalizer, {Ctrl+3} History, '
               '{Ctrl+4} Settings.'),
        ('li', '{Ctrl+L} switches language, {Ctrl+Shift+L} switches theme, {Ctrl+Q} quits.'),
        ('li', 'Settings → Appearance picks the theme (7), accent colour and text size.'),
        ('li', '{Tab} / {Shift+Tab} move the focus between buttons. Single-key shortcuts do nothing while you '
               'type in a text box.'),
    ]),
]

INLINE = re.compile(r'(\{[^}]+\})')


def content():
    return ES if i18n.get_lang() == 'es' else EN


class HelpPage:
    def __init__(self, app, page):
        self.app = app
        self.page = page
        self.marks = []
        self.toc = {}
        self.current = None
        self.pinned = None
        self.matches = []
        self.match_i = 0
        self._build()
        self._fill()

    def _build(self):
        head = ttk.Frame(self.page)
        head.pack(fill='x', pady=(0, 14))
        left = ttk.Frame(head)
        left.pack(side='left')
        ttk.Label(left, text=t('help.title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(left, text=t('help.subtitle'), style='Muted.TLabel').pack(anchor='w', pady=(2, 0))
        right = ttk.Frame(head)
        right.pack(side='right', anchor='s')
        ttk.Button(right, text='⌨  ' + t('help.all_keys'), command=self.app.show_shortcuts).pack(side='right')
        self.v_find = tk.StringVar()
        self.find = ttk.Entry(right, textvariable=self.v_find, width=26)
        self.find.pack(side='right', padx=(0, 10))
        self.app._placeholder(self.find, self.v_find, '⌕  ' + t('help.search'))
        self.v_find.trace_add('write', lambda *a: self._search())
        self.find.bind('<Return>', lambda e: self._next_match(1))
        self.find.bind('<Shift-Return>', lambda e: self._next_match(-1))
        self.find.bind('<Escape>', lambda e: (self.v_find.set(''), self.text.focus_set()))
        self.find_lbl = ttk.Label(right, text='', style='Faint.TLabel')
        self.find_lbl.pack(side='right', padx=(0, 8))

        body = ttk.Frame(self.page)
        body.pack(fill='both', expand=True)
        nav = card(body, padding=(8, 10))
        nav.pack(side='left', fill='y', padx=(0, 14))
        ttk.Label(nav, text=t('help.contents').upper(), style='Card.H3.TLabel').pack(anchor='w', padx=8,
                                                                                    pady=(0, 6))
        for key, icon, title, _ in content():
            b = ttk.Button(nav, text=f'{icon}   {title}', style='Toc.TButton', takefocus=False,
                           command=lambda k=key: self.goto(k))
            b.pack(fill='x', pady=1)
            self.toc[key] = b

        box = card(body, padding=0)
        box.pack(side='left', fill='both', expand=True)
        sb = ttk.Scrollbar(box, orient='vertical')
        sb.pack(side='right', fill='y')
        self.text = tk.Text(box, bg=W.CARD, fg=W.FG, relief='flat', bd=0, highlightthickness=0, wrap='word',
                            padx=34, pady=26, cursor='arrow', font=W.nf(W.FONT, W.sz(11)), spacing1=2, spacing3=2,
                            insertwidth=0, selectbackground=W.SEL, takefocus=True)
        self.text.pack(side='left', fill='both', expand=True)
        self.text.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self._scrolled()))
        sb.configure(command=self.text.yview)
        tx = self.text
        tx.tag_configure('h1', font=W.nf(W.FONT, W.sz(19), 'bold'), foreground=FG, spacing1=6, spacing3=10)
        tx.tag_configure('icon', font=W.nf(W.FONT, W.sz(17)), foreground=ACCENT)
        tx.tag_configure('h2', font=W.nf(W.FONT, W.sz(12), 'bold'), foreground=ACCENT_HI, spacing1=14, spacing3=4)
        tx.tag_configure('p', lmargin1=0, lmargin2=0, spacing3=8, foreground=W.TEXT2)
        tx.tag_configure('li', lmargin1=8, lmargin2=26, spacing3=5, foreground=W.TEXT2)
        tx.tag_configure('bullet', foreground=ACCENT)
        tx.tag_configure('step', lmargin1=10, lmargin2=34, tabs=(34,), spacing3=7, foreground=W.TEXT2)
        tx.tag_configure('num', foreground=ACCENT, font=W.nf(W.FONT, W.sz(12), 'bold'))
        tx.tag_configure('q', font=W.nf(W.FONT, W.sz(11), 'bold'), foreground=FG, spacing1=10, spacing3=2)
        tx.tag_configure('tip', lmargin1=14, lmargin2=14, rmargin=14, background=W.TIP_BG, foreground=W.TIP_FG,
                         spacing1=10, spacing3=10)
        tx.tag_configure('tiphead', foreground=WARN, font=W.nf(W.FONT, W.sz(10), 'bold'))
        tx.tag_configure('kbd', font=W.nf(W.MONO, W.sz(10), 'bold'), foreground=ACCENT_HI, background=CARD2)
        tx.tag_configure('sep', font=W.nf(W.FONT, W.sz(4)), spacing1=18, spacing3=18)
        tx.tag_configure('match', background=W.MATCH_BG, foreground=W.MATCH_FG)
        tx.tag_configure('match_cur', background=WARN, foreground=W.ON_ACCENT)
        tx.tag_raise('match')
        tx.tag_raise('match_cur')
        for seq in ('<Key>',):
            tx.bind(seq, self._text_key)
        tx.bind('<Button-1>', lambda e: tx.focus_set())

    def _text_key(self, e):
        nav = {'Up': ('scroll', -1, 'units'), 'Down': ('scroll', 1, 'units'),
               'Prior': ('scroll', -1, 'pages'), 'Next': ('scroll', 1, 'pages')}
        if e.keysym in nav:
            _, n, what = nav[e.keysym]
            self.text.yview_scroll(n * (3 if what == 'units' else 1), what)
            return 'break'
        if e.keysym == 'Home':
            self.text.yview_moveto(0)
            return 'break'
        if e.keysym == 'End':
            self.text.yview_moveto(1)
            return 'break'
        if e.state & 0x4 and e.keysym.lower() in ('c', 'a'):
            return None
        if e.state & 0x4 and e.keysym.lower() == 'f':
            self.focus_search()
            return 'break'
        return 'break' if len(e.char) == 1 and not (e.state & 0x4) else None

    def _inline(self, text, tags):
        tx = self.text
        for part in INLINE.split(text):
            if not part:
                continue
            if part.startswith('{') and part.endswith('}'):
                tx.insert('end', ' ' + part[1:-1] + ' ', tags + ('kbd',))
            else:
                tx.insert('end', part, tags)

    def _fill(self):
        tx = self.text
        tx.configure(state='normal')
        tx.delete('1.0', 'end')
        self.marks = []
        for k, (key, icon, title, blocks) in enumerate(content()):
            if k:
                tx.insert('end', '\n', ('sep',))
            tx.mark_set('sec_' + key, 'end-1c')
            tx.mark_gravity('sec_' + key, 'left')
            self.marks.append(key)
            tx.insert('end', icon + '  ', ('h1', 'icon'))
            tx.insert('end', title + '\n', ('h1',))
            for kind, val in blocks:
                if kind == 'h':
                    tx.insert('end', val + '\n', ('h2',))
                elif kind == 'p':
                    self._inline(val, ('p',))
                    tx.insert('end', '\n', ('p',))
                elif kind == 'q':
                    tx.insert('end', val + '\n', ('q',))
                elif kind == 'li':
                    tx.insert('end', '•  ', ('li', 'bullet'))
                    self._inline(val, ('li',))
                    tx.insert('end', '\n', ('li',))
                elif kind == 'steps':
                    for i, s in enumerate(val, 1):
                        tx.insert('end', f'{i}', ('step', 'num'))
                        tx.insert('end', '	', ('step',))
                        self._inline(s, ('step',))
                        tx.insert('end', '\n', ('step',))
                elif kind == 'tip':
                    tx.insert('end', '★ ' + t('help.tip') + '   ', ('tip', 'tiphead'))
                    self._inline(val, ('tip',))
                    tx.insert('end', '\n', ('tip',))
        tx.configure(state='disabled')
        self.goto(self.marks[0], scroll=False)

    def goto(self, key, scroll=True):
        if scroll:
            self.text.yview('sec_' + key)
            self.pinned = key
        self._highlight(key)

    def _highlight(self, key):
        if key == self.current:
            return
        self.current = key
        for k, b in self.toc.items():
            b.configure(style='TocSel.TButton' if k == key else 'Toc.TButton')

    def _scrolled(self):
        try:
            top = self.text.index('@0,0')
        except tk.TclError:
            return
        if self.pinned is not None:
            if self.text.bbox('sec_' + self.pinned) is not None:
                self._highlight(self.pinned)
                return
            self.pinned = None
        cur = self.marks[0] if self.marks else None
        for key in self.marks:
            if self.text.compare('sec_' + key, '<=', top + ' lineend'):
                cur = key
            else:
                break
        if self.text.yview()[1] >= 0.999 and self.marks:
            first_visible = self.text.index('@0,%d' % (self.text.winfo_height() // 3))
            for key in self.marks:
                if self.text.compare('sec_' + key, '<=', first_visible):
                    cur = key
        if cur:
            self._highlight(cur)

    def focus_search(self):
        self.find.focus_set()
        self.find.select_range(0, 'end')

    def _search(self):
        tx = self.text
        tx.tag_remove('match', '1.0', 'end')
        tx.tag_remove('match_cur', '1.0', 'end')
        self.matches = []
        q = self.v_find.get().strip()
        if len(q) < 2:
            self.find_lbl.configure(text='')
            return
        pos = '1.0'
        cnt = tk.IntVar()
        while True:
            pos = tx.search(q, pos, 'end', nocase=True, count=cnt)
            if not pos or not cnt.get():
                break
            end = f'{pos}+{cnt.get()}c'
            tx.tag_add('match', pos, end)
            self.matches.append((pos, end))
            pos = end
        self.match_i = -1
        if self.matches:
            self._next_match(1)
        else:
            self.find_lbl.configure(text=t('help.no_match'))

    def _next_match(self, d):
        if not self.matches:
            return 'break'
        self.match_i = (self.match_i + d) % len(self.matches)
        a, b = self.matches[self.match_i]
        self.text.tag_remove('match_cur', '1.0', 'end')
        self.text.tag_add('match_cur', a, b)
        self.text.see(a)
        self.find_lbl.configure(text=f'{self.match_i + 1}/{len(self.matches)}')
        return 'break'

    def on_show(self):
        self.text.focus_set()
