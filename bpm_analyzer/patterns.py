import tkinter as tk
import webbrowser
from tkinter import ttk

from . import i18n, theme
from . import widgets as W
from .i18n import t
from .widgets import tip

WIKI_URL = 'https://osu.ppy.sh/wiki/en/Beatmap/Pattern/osu%21mania'

CATS = [
    ('notes', 'red', [
        ('single', ['0000', '0100', '0000'],
         ('Single note', 'Nota simple', 'One tap in one column.', 'Un toque en una columna.')),
        ('ln', ['0000', '0H00', '0|00', '0|00', '0T00', '0000'],
         ('Long note (LN)', 'Nota larga (LN)', 'Press at the head and hold until the tail.',
          'Se pulsa en la cabeza y se mantiene hasta la cola.')),
        ('chord', ['0000', '1011', '0000'],
         ('Chord', 'Acorde', 'Several notes at the same moment.', 'Varias notas en el mismo instante.')),
    ]),
    ('density', 'green', [
        ('jump', ['0000', '1001', '0000'],
         ('Jump / double', 'Jump / doble', 'Two notes at once.', 'Dos notas a la vez.')),
        ('hand', ['0000', '1101', '0000'],
         ('Hand / triple', 'Hand / triple', 'Three notes at once.', 'Tres notas a la vez.')),
        ('quad', ['0000', '1111', '0000'],
         ('Quad', 'Quad', 'Every column at once (4K).', 'Todas las columnas a la vez (4K).')),
    ]),
    ('streams', 'warn', [
        ('sstream', '1000 0010 0100 0001 0010 1000 0001 0100 0010 1000 0100 0001',
         ('Single stream', 'Stream simple', 'Fast run of single notes with no repeats in a column.',
          'Serie rápida de notas sueltas sin repetir columna.')),
        ('ljs', '1001 0100 0010 1000 0101 0010 1000 0001 0110 1000 0010 0001',
         ('Light jumpstream', 'Jumpstream ligero', 'Stream with a jump now and then.',
          'Stream con algún jump de vez en cuando.')),
        ('djs', '1010 0101 1001 0110 1100 0011 1010 0101 1001 0110 0011 1100',
         ('Dense jumpstream', 'Jumpstream denso', 'Stream made almost only of jumps.',
          'Stream hecho casi solo de jumps.')),
        ('lhs', '1101 0010 0100 1000 0001 0110 1011 0100 0010 1000 0001 0100',
         ('Light handstream', 'Handstream ligero', 'Stream with some hands (3-note chords).',
          'Stream con algunos hands (acordes de 3).')),
        ('dhs', '1101 0010 1011 0100 1110 0001 0111 1000 1101 0010 1011 0100',
         ('Dense handstream', 'Handstream denso', 'Hands on almost every other note.',
          'Hands casi cada dos notas.')),
        ('qstream', '1111 0100 0010 1001 0100 1111 0010 1000 0101 1111 0010 0100',
         ('Quad stream', 'Quad stream', 'Stream with quads mixed in.', 'Stream con quads mezclados.')),
        ('broken', '1000 0010 0000 0100 0001 0000 0000 0010 1000 0000 0100 0001',
         ('Broken stream', 'Stream roto', 'Stream with gaps that follow the rhythm of the song.',
          'Stream con huecos que siguen el ritmo de la canción.')),
    ]),
    ('patterns', 'blue', [
        ('stair', '1000 0100 0010 0001 0010 0100 1000 0100 0010 0001 0010 0100',
         ('Staircase', 'Escalera', 'Notes climb column by column and come back.',
          'Las notas suben columna a columna y vuelven.')),
        ('roll', '1000 0100 0010 0001 1000 0100 0010 0001 1000 0100 0010 0001',
         ('Roll', 'Roll', 'The same climb repeated in one direction.', 'La misma subida repetida en un sentido.')),
        ('sroll', '1000 0100 0001 0010 1000 0100 0001 0010 1000 0100 0001 0010',
         ('Split roll', 'Split roll', 'A small roll on each hand, one after the other.',
          'Un roll pequeño en cada mano, uno tras otro.')),
        ('2trill', '0100 0010 0100 0010 0100 0010 0100 0010 0100 0010 0100 0010',
         ('Two-hand trill', 'Trino a dos manos', 'Two columns of different hands alternate.',
          'Alternan dos columnas de manos distintas.')),
        ('1trill', '1000 0100 1000 0100 1000 0100 1000 0100 1000 0100 1000 0100',
         ('One-hand trill', 'Trino a una mano', 'Two columns of the same hand alternate: tiring.',
          'Alternan dos columnas de la misma mano: cansa.')),
        ('jtrill', '1100 0011 1100 0011 1100 0011 1100 0011 1100 0011',
         ('Jumptrill', 'Jumptrill', 'Jumps that alternate between both hands.',
          'Jumps que alternan entre las dos manos.')),
        ('strill', '1010 0101 1010 0101 1010 0101 1010 0101 1010 0101',
         ('Split trill', 'Split trill', 'Jumps split across the hands, alternating.',
          'Jumps repartidos entre las manos, alternando.')),
        ('rman', '1000 0100 1000 0010 1000 0001 1000 0010 1000 0100 1000 0010',
         ('Running man', 'Running man', 'One column keeps a jack while a stream runs on the rest.',
          'Una columna mantiene un jack mientras el resto hace stream.')),
        ('gallop', '1000 0010 0000 0100 0001 0000 1000 0010 0000 0001 0100 0000',
         ('Gallop', 'Galope', 'Notes in pairs with a gap, like a horse gallop.',
          'Notas por parejas con un hueco, como un galope.')),
        ('ladder', '1100 0110 0011 0110 1100 0110 0011 0110 1100 0110',
         ('Ladder', 'Escalera de jumps', 'A staircase made of jumps.', 'Una escalera hecha de jumps.')),
        ('flam', '1000 0100 0000 0000 0010 0001 0000 0000 0100 1000 0000 0000',
         ('Flam / grace', 'Flam / grace', 'A chord split by a tiny gap: two notes almost together.',
          'Un acorde separado por un hueco mínimo: dos notas casi juntas.')),
        ('anchor', '0001 0100 0001 1000 0001 0010 0001 0100 0001 1000 0001 0010',
         ('Anchor', 'Anchor', 'One column gets far more notes than the others.',
          'Una columna recibe muchas más notas que las demás.')),
    ]),
    ('jacks', 'violet', [
        ('mjack', '0000 0100 0100 0000',
         ('Minijack', 'Minijack', 'Two notes in a row in the same column.', 'Dos notas seguidas en la misma columna.')),
        ('ljack', '0010 0010 0010 0010 0010 0010',
         ('Longjack', 'Longjack', 'Many notes in a row in one column.', 'Muchas notas seguidas en una columna.')),
        ('jjack', '0110 0110 1001 1001 0110 0110 1001 1001',
         ('Jumpjack', 'Jumpjack', 'The same jump repeated.', 'El mismo jump repetido.')),
        ('cjack', '1101 0111 1101 1110 0111 1011 1101 0111',
         ('Chordjack', 'Chordjack', 'Chords that repeat columns with each other.',
          'Acordes que repiten columnas entre sí.')),
    ]),
    ('lns', 'pink', [
        ('shield', ['0000', '0100', '0000', '0H00', '0|00', '0|00', '0T00', '0000'],
         ('Shield', 'Shield', 'A tap right before an LN in the same column.',
          'Un toque justo antes de una LN en la misma columna.')),
        ('rshield', ['0000', '0H00', '0|00', '0|00', '0T00', '0000', '0100', '0000'],
         ('Reverse shield', 'Shield inverso', 'A tap right after an LN ends in the same column.',
          'Un toque justo después de que acabe una LN en la misma columna.')),
        ('inverse', ['HH0H', '||H|', '|T||', 'THTT', 'H|H0', '|||H', '|TT|', 'TH0T', 'H|H0', '|||H', 'TTTT'],
         ('Inverse', 'Inverso', 'LNs fill the space and the gaps are where the notes would be.',
          'Las LN llenan el espacio y los huecos están donde irían las notas.')),
    ]),
    ('keys7', 'accent', [
        ('bracket', '1010000 0100000 0000101 0000010 1010000 0100000 0000101 0000010',
         ('Bracket', 'Bracket', 'Each hand alternates between an outer pair and the note between them.',
          'Cada mano alterna entre una pareja exterior y la nota del medio.')),
        ('dstair', '1000100 0100010 0010001 1000100 0100010 0010001 1000100 0100010',
         ('Double stair', 'Doble escalera', 'Two staircases at the same time.', 'Dos escaleras a la vez.')),
        ('cstream', '1101010 0010100 1010011 0101100 1001011 0110100 1101010 0010101',
         ('Chordstream', 'Chordstream', 'Stream of chords of different sizes.', 'Stream de acordes de varios tamaños.')),
        ('sym', '1000001 0100010 0010100 0001000 0010100 0100010 1000001 0101010',
         ('Symmetrical', 'Simétrico', 'Both hands mirror each other.', 'Las dos manos se reflejan.')),
        ('ctrill', '1110000 0001111 1110000 0001111 1110000 0001111',
         ('Chordtrill', 'Chordtrill', 'Big chords alternating between the hands.', 'Acordes grandes alternando entre manos.')),
        ('delay', '1000000 0100000 0010000 0000000 0000100 0000010 0000001 0000000 1000000 0100000',
         ('Delay', 'Delay', 'A chord rolled into notes a few ms apart.', 'Un acorde desgranado en notas separadas por pocos ms.')),
    ]),
]

TERMS = {
    'en': [
        ('Dump', 'A map with notes for sounds that are not there, or extra notes for sounds that are (ghost notes).'),
        ('Rice', 'Patterns made only of normal notes.'),
        ('Noodles', 'Patterns made only of long notes.'),
        ('Hybrid', 'A mix of rice and noodles.'),
        ('PR', 'Pitch relevance: the column follows how high or low the sound is.'),
        ('O2Jam', 'Style focused on visuals with many long notes; hard to full combo.'),
        ('BMS', 'Style heavy on normal notes, friendly to controller players; the end is usually harder.'),
        ('Tech', 'Jacks, minijacks, anchors, bursts and grace notes mixed; not strictly defined.'),
        ('Polyrhythm', 'Two rhythms at once, for example 1/3 and 1/4 together.'),
        ('Vibro', 'Jacks too fast and long to hit one by one.'),
        ('n-note chord', 'Name for big chords in high key modes; n is how many notes it has.'),
        ('Gluts', 'Jumpjack patterns made only of minijacks.'),
        ('Index', 'Playable with two fingers: single notes and jumps, few long notes.'),
    ],
    'es': [
        ('Dump', 'Mapa con notas para sonidos que no existen, o notas de más para los que sí (ghost notes).'),
        ('Rice', 'Patrones solo con notas normales.'),
        ('Noodles', 'Patrones solo con notas largas.'),
        ('Hybrid', 'Mezcla de rice y noodles.'),
        ('PR', 'Pitch relevance: la columna sigue lo agudo o grave que es el sonido.'),
        ('O2Jam', 'Estilo centrado en lo visual con muchas LN; muy difícil de hacer full combo.'),
        ('BMS', 'Estilo cargado de notas normales, cómodo con mando; el final suele ser lo más difícil.'),
        ('Tech', 'Mezcla de jacks, minijacks, anchors, bursts y grace notes; sin definición estricta.'),
        ('Polyrhythm', 'Dos ritmos a la vez, por ejemplo 1/3 y 1/4 juntos.'),
        ('Vibro', 'Jacks tan rápidos y largos que no se pueden tocar uno a uno.'),
        ('n-note chord', 'Nombre para acordes grandes en modos de muchas teclas; n es el número de notas.'),
        ('Gluts', 'Patrones de jumpjack hechos solo de minijacks.'),
        ('Index', 'Se puede jugar con dos dedos: notas sueltas y jumps, pocas LN.'),
    ],
}

SV_TERMS = {
    'en': [
        ('Bumps', 'A speed-up followed by a slow-down: a short spike in scroll speed.'),
        ('Slowjam', 'SV kept below 1.0x.'),
        ('Fastjam', 'SV kept above 1.0x.'),
        ('Teleports', 'A very short, very fast SV that makes notes appear or vanish at once.'),
        ('Stops', 'SV at 0.0x: the notes freeze.'),
        ('BPM normalization', 'Green lines on BPM changes so the scroll speed stays the same (Normalizer page).'),
        ('Negative', 'SV below 0.0x: notes move backwards (not possible in osu!stable).'),
    ],
    'es': [
        ('Bumps', 'Una aceleración seguida de un frenazo: un pico corto de velocidad.'),
        ('Slowjam', 'SV mantenido por debajo de 1.0x.'),
        ('Fastjam', 'SV mantenido por encima de 1.0x.'),
        ('Teleports', 'SV muy corto y muy rápido que hace aparecer o desaparecer notas de golpe.'),
        ('Stops', 'SV a 0.0x: las notas se congelan.'),
        ('BPM normalization', 'Líneas verdes en los cambios de BPM para que la velocidad no cambie (página Normalizador).'),
        ('Negative', 'SV por debajo de 0.0x: las notas van hacia atrás (no se puede en osu!stable).'),
    ],
}

CAT_NAMES = {
    'notes': ('Note types', 'Tipos de nota'), 'density': ('Density', 'Densidad'), 'streams': ('Streams', 'Streams'),
    'patterns': ('Patterns', 'Patrones'), 'jacks': ('Jacks', 'Jacks'), 'lns': ('Long notes', 'Notas largas'),
    'keys7': ('Other keys (7K)', 'Otras teclas (7K)'), 'terms': ('Common terms', 'Términos comunes'),
    'sv': ('Speed variations (SV)', 'Variaciones de velocidad (SV)'),
}

HUES = {'red': '#e0605e', 'green': '#8fbf5a', 'warn': '#d9b54a', 'blue': '#4f8fd6', 'violet': '#9b6fd6',
        'pink': '#c76fd6', 'accent': '#d6608f'}


def _rows(spec):
    return spec.split() if isinstance(spec, str) else list(spec)


PATTERNS = {key: (cat, hue, _rows(rows), names) for cat, hue, items in CATS for key, rows, names in items}


def pattern_keys():
    return list(PATTERNS)


def pattern_desc(key):
    names = PATTERNS[key][3]
    return names[3] if i18n.get_lang() == 'es' else names[2]


def pattern_notes(key, keys, step_ms):
    rows = PATTERNS[key][2]
    pk = len(rows[0])
    shift = max(0, (keys - pk) // 2)
    out, heads = [], {}
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            col = c + shift
            if col >= keys:
                continue
            dt = int(round(r * step_ms))
            if ch == '1':
                out.append((dt, col, 0))
            elif ch == 'H':
                heads[col] = dt
            elif ch == 'T' and col in heads:
                a = heads.pop(col)
                out.append((a, col, dt - a))
    return sorted(out), pk > keys


def note_colour(c, keys):
    white, blue, gold = '#eef0f6', '#4fc3f7', '#ffd166'
    if keys % 2 and c == keys // 2:
        return gold
    if keys == 4:
        return white if c in (0, 3) else blue
    return blue if c % 2 else white


def draw_field(cv, fx0, fy0, fw, fh, rows, tags=(), min_rows=6, max_nh=7.0):
    keys = len(rows[0])
    cv.create_rectangle(fx0, fy0, fx0 + fw, fy0 + fh, fill=W.FIELD, outline='', tags=tags)
    cw = fw / keys
    for c in range(keys):
        if c % 2:
            cv.create_rectangle(fx0 + c * cw, fy0, fx0 + (c + 1) * cw, fy0 + fh, fill=W.COL_B, outline='', tags=tags)
    n = max(len(rows), min_rows)
    rh = (fh - 10) / n
    base = fy0 + fh - 6 - (n - len(rows)) * rh / 2
    nh = max(3.0, min(rh * 0.55, max_nh * W.SCALE))
    for c in range(keys):
        colour = note_colour(c, keys)
        head = None
        for r, line in enumerate(rows):
            ch = line[c]
            yc = base - r * rh - rh / 2
            if ch == '1':
                cv.create_rectangle(fx0 + c * cw + 2, yc - nh / 2, fx0 + (c + 1) * cw - 2, yc + nh / 2,
                                    fill=colour, outline='', tags=tags)
            elif ch == 'H':
                head = yc
            elif ch == 'T' and head is not None:
                cv.create_rectangle(fx0 + c * cw + 5, yc, fx0 + (c + 1) * cw - 5, head,
                                    fill=theme.blend(W.FIELD, colour, 0.6), outline='', tags=tags)
                for yy in (head, yc):
                    cv.create_rectangle(fx0 + c * cw + 2, yy - nh / 2, fx0 + (c + 1) * cw - 2, yy + nh / 2,
                                        fill=colour, outline='', tags=tags)
                head = None


class PatternsPage:
    def __init__(self, app, page):
        self.app = app
        self.page = page
        self.v_find = tk.StringVar()
        self._job = None
        head = ttk.Frame(page)
        head.pack(fill='x')
        ttk.Label(head, text=t('pt.title'), style='H1.TLabel').pack(side='left')
        b = ttk.Button(head, text='↗  ' + t('pt.wiki'), style='Accent.TButton', command=self.open_wiki)
        b.pack(side='right')
        tip(b, WIKI_URL)
        e = ttk.Entry(head, textvariable=self.v_find, width=24)
        e.pack(side='right', padx=10)
        tip(e, t('pt.search'))
        self.find_entry = e
        ttk.Label(head, text='⌕', style='Muted.TLabel').pack(side='right')
        ttk.Label(page, text=t('pt.subtitle'), style='Faint.TLabel').pack(anchor='w', pady=(2, 10))
        wrap = ttk.Frame(page)
        wrap.pack(fill='both', expand=True)
        self.cv = tk.Canvas(wrap, bg=W.BG, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.cv.bind('<Configure>', lambda e: self._schedule())
        self.cv.bind('<MouseWheel>', self._wheel)
        self.cv.bind('<Button-4>', lambda e: self.cv.yview_scroll(-3, 'units'))
        self.cv.bind('<Button-5>', lambda e: self.cv.yview_scroll(3, 'units'))
        self.v_find.trace_add('write', lambda *a: self._schedule())
        self._w = 0

    def open_wiki(self):
        try:
            webbrowser.open(WIKI_URL)
            self.app.notify(t('pt.opened'), 'info')
        except Exception as ex:
            self.app.notify(f'{t("error")}: {ex}', 'error')

    def on_show(self):
        self.cv.focus_set()
        self._schedule()

    def focus_search(self):
        self.find_entry.focus_set()
        self.find_entry.select_range(0, 'end')

    def _wheel(self, e):
        self.cv.yview_scroll(-3 if e.delta > 0 else 3, 'units')

    def _schedule(self):
        if self._job is not None:
            try:
                self.app.after_cancel(self._job)
            except tk.TclError:
                pass
        self._job = self.app.after(40, self.draw)

    def _match(self, *texts):
        q = self.v_find.get().strip().lower()
        return not q or any(q in s.lower() for s in texts)

    def draw(self):
        self._job = None
        cv = self.cv
        try:
            if not cv.winfo_exists():
                return
        except tk.TclError:
            return
        cv.delete('all')
        cv.configure(bg=W.BG)
        width = max(400, cv.winfo_width() - 4)
        es = i18n.get_lang() == 'es'
        card_w = int(156 * W.SCALE)
        gap = 12
        cols = max(1, (width + gap) // (card_w + gap))
        y = 4
        f_head = (W.FONT, W.sz(12), 'bold')
        f_name = (W.FONT, W.sz(9), 'bold')
        f_desc = (W.FONT, W.sz(8))
        shown = 0
        for cat, hue, items in CATS:
            vis = [(key, rows, names) for key, rows, names in items
                   if self._match(names[0], names[1], names[2], names[3], CAT_NAMES[cat][0], CAT_NAMES[cat][1])]
            if not vis:
                continue
            col = HUES[hue]
            y = self._header(CAT_NAMES[cat][1 if es else 0], col, y, width, f_head)
            x = 0
            row_h = 0
            for k, (key, rows, names) in enumerate(vis):
                if k and k % cols == 0:
                    y += row_h + gap
                    x = 0
                    row_h = 0
                h = self._card(key, x, y, card_w, rows, names[0], names[3 if es else 2], col, f_name, f_desc)
                row_h = max(row_h, h)
                x += card_w + gap
                shown += 1
            y += row_h + 22
        for key, data in (('terms', TERMS), ('sv', SV_TERMS)):
            entries = [(a, b) for a, b in data['es' if es else 'en'] if self._match(a, b, CAT_NAMES[key][0], CAT_NAMES[key][1])]
            if not entries:
                continue
            y = self._header(CAT_NAMES[key][1 if es else 0], W.MUTED, y, width, f_head)
            ncol = 2 if width > 760 else 1
            cw = (width - gap * (ncol - 1)) // ncol
            ys = [y] * ncol
            for i, (term, desc) in enumerate(entries):
                c = min(range(ncol), key=lambda j: ys[j])
                x0 = c * (cw + gap)
                cv.create_text(x0 + 4, ys[c], text=term, anchor='nw', fill=W.FG, font=f_name)
                tid = cv.create_text(x0 + 4, ys[c] + 18, text=desc, anchor='nw', fill=W.MUTED,
                                     font=W.nf(W.FONT, W.sz(9)), width=cw - 12)
                bb = cv.bbox(tid)
                ys[c] = bb[3] + 12
                shown += 1
            y = max(ys) + 18
        if not shown:
            cv.create_text(width / 2, 60, text=t('pt.none'), fill=W.FAINT, font=W.nf(W.FONT, W.sz(10)))
            y = 120
        cv.create_text(4, y, text=t('pt.credit'), anchor='nw', fill=W.FAINT, font=f_desc, width=width - 8)
        cv.configure(scrollregion=(0, 0, width, y + 40))

    def _header(self, text, col, y, width, font):
        cv = self.cv
        cv.create_rectangle(0, y, 4, y + 22, fill=col, outline='')
        cv.create_text(12, y + 11, text=text.upper(), anchor='w', fill=W.FG, font=font)
        cv.create_line(12, y + 28, width, y + 28, fill=W.BORDER)
        return y + 40

    def _card(self, key, x, y, w, spec, name, desc, col, f_name, f_desc):
        cv = self.cv
        rows = _rows(spec)
        fh = int(118 * W.SCALE)
        pad = 8
        tag = 'card_' + key
        bg = theme.blend(W.CARD, col, 0.10)
        rect = cv.create_rectangle(x, y, x + w, y, fill=bg, outline=theme.blend(W.CARD, col, 0.35),
                                   tags=(tag, 'card'))
        draw_field(cv, x + pad, y + pad, w - 2 * pad, fh, rows, tags=(tag,))
        cv.create_text(x + pad, y + pad + fh + 8, text=name, anchor='nw', fill=W.FG, font=f_name, width=w - 2 * pad,
                       tags=(tag,))
        tid = cv.create_text(x + pad, y + pad + fh + 26, text=desc, anchor='nw', fill=W.MUTED, font=f_desc,
                             width=w - 2 * pad, tags=(tag,))
        bottom = cv.bbox(tid)[3] + pad
        cv.coords(rect, x, y, x + w, bottom)
        cv.tag_bind(tag, '<Button-1>', lambda e, k=key: self.app.show_pattern(k))
        cv.tag_bind(tag, '<Enter>', lambda e, r=rect, c=col: (cv.configure(cursor='hand2'),
                                                              cv.itemconfigure(r, outline=c, width=2)))
        cv.tag_bind(tag, '<Leave>', lambda e, r=rect, c=col: (cv.configure(cursor=''),
                                                              cv.itemconfigure(r, outline=theme.blend(W.CARD, c, 0.35),
                                                                               width=1)))
        return bottom - y
