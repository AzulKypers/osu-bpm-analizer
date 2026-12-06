import sys

THEMES = {
    'sakura': dict(bg='#15161d', sidebar='#1b1c25', card='#21222d', card2='#2a2b39', border='#363849',
                   fg='#ececf4', muted='#9093a8', faint='#5d6076', accent='#ff66aa',
                   blue='#66ccff', green='#7ee0a1', red='#ff7a7a', warn='#ffcc66', dark=True),
    'midnight': dict(bg='#0f131b', sidebar='#141a24', card='#19202c', card2='#212a38', border='#2e3a4b',
                     fg='#e6edf6', muted='#8b98ab', faint='#566275', accent='#4fc3f7',
                     blue='#82aaff', green='#7ee0a1', red='#ff7a85', warn='#ffcc66', dark=True),
    'forest': dict(bg='#111612', sidebar='#151c16', card='#1a221b', card2='#222c23', border='#2f3b30',
                   fg='#e7efe5', muted='#8ea08e', faint='#5a6a5b', accent='#7bd88f',
                   blue='#6cc6e0', green='#a6e3a1', red='#ff8a7a', warn='#f2cd6b', dark=True),
    'ember': dict(bg='#16120e', sidebar='#1c1712', card='#221c16', card2='#2c251d', border='#3b3127',
                  fg='#f3ece4', muted='#a89a8a', faint='#6e6254', accent='#ff9f43',
                  blue='#7cc4e8', green='#9ad983', red='#ff7a6a', warn='#ffd166', dark=True),
    'violet': dict(bg='#141220', sidebar='#191628', card='#1f1b30', card2='#28233c', border='#37304f',
                   fg='#ece8f8', muted='#9a92b5', faint='#625a80', accent='#b388ff',
                   blue='#7fd1ff', green='#8ee6b0', red='#ff8095', warn='#ffd27f', dark=True),
    'contrast': dict(bg='#000000', sidebar='#0b0b0b', card='#121212', card2='#242424', border='#8a8a8a',
                     fg='#ffffff', muted='#dcdcdc', faint='#a8a8a8', accent='#ffd400',
                     blue='#5cc8ff', green='#5cff8f', red='#ff5c5c', warn='#ffd400', dark=True),
    'light': dict(bg='#eceef4', sidebar='#e1e4ec', card='#ffffff', card2='#e6e9f1', border='#c6cbd8',
                  fg='#1c1e26', muted='#555b6b', faint='#868c9c', accent='#d6337a',
                  blue='#1677c0', green='#1e8f55', red='#cf3434', warn='#a86f00', dark=False),
}
ORDER = ('sakura', 'midnight', 'forest', 'ember', 'violet', 'contrast', 'light')
DEFAULT = 'sakura'
ACCENTS = ('#ff66aa', '#ff5f6d', '#ff9f43', '#ffd166', '#7bd88f', '#4fc3f7', '#5f8dff', '#b388ff')
SCALES = (0.9, 1.0, 1.15, 1.3)

current = {'name': DEFAULT, 'accent': None, 'scale': 1.0}


def _rgb(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(v)))) for v in (r, g, b))


def blend(a, b, f):
    ra, rb = _rgb(a), _rgb(b)
    return _hex(*(x + (y - x) * f for x, y in zip(ra, rb)))


def luminance(c):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def valid_color(c):
    try:
        return isinstance(c, str) and c.startswith('#') and len(c) == 7 and len(_rgb(c)) == 3
    except ValueError:
        return False


def palette(name=None, accent=None):
    base = dict(THEMES.get(name or current['name'], THEMES[DEFAULT]))
    if accent and valid_color(accent):
        base['accent'] = accent
    dark = base['dark']
    bg, card, card2, fg, acc = base['bg'], base['card'], base['card2'], base['fg'], base['accent']
    white, black = '#ffffff', '#000000'
    on_accent = '#16101c' if luminance(acc) > 0.28 else '#ffffff'
    if dark:
        field = blend(bg, black, 0.15)
    else:
        field = '#20212b'
    p = {
        'BG': bg, 'SIDEBAR': base['sidebar'], 'CARD': card, 'CARD2': card2, 'BORDER': base['border'],
        'FG': fg, 'MUTED': base['muted'], 'FAINT': base['faint'], 'ACCENT': acc,
        'ACCENT_HI': blend(acc, white, 0.25) if dark else blend(acc, black, 0.18),
        'ACCENT_DOWN': blend(acc, black, 0.15),
        'ON_ACCENT': on_accent,
        'BLUE': base['blue'], 'GREEN': base['green'], 'RED': base['red'], 'WARN': base['warn'],
        'SEL': blend(card, acc, 0.26 if dark else 0.2),
        'HOVER': blend(card2, fg, 0.07),
        'TEXT2': blend(fg, card, 0.12),
        'WAVE': blend(card, fg, 0.1 if dark else 0.12),
        'WAVE_ZOOM': blend(card, fg, 0.15 if dark else 0.2),
        'FILL': blend(card, acc, 0.16),
        'SEL_RANGE': blend(card, base['blue'], 0.2),
        'BEAT': blend(card, fg, 0.22),
        'BEAT_DOWN': blend(card, acc, 0.45),
        'PLAYHEAD': fg,
        'TIP_BG': blend(card, acc, 0.12),
        'TIP_FG': fg,
        'MATCH_BG': blend(card, base['warn'], 0.35),
        'MATCH_FG': fg,
        'FIELD': field,
        'COL_A': blend(field, white, 0.03),
        'COL_B': blend(field, white, 0.05),
        'COL_LINE': blend(field, white, 0.1),
        'FIELD_TICK': blend(field, white, 0.35),
        'FIELD_HINT': blend(field, white, 0.5),
        'FIELD_FG': blend(field, white, 0.9),
        'FIELD_WAVE': blend(field, white, 0.12),
        'DARK': dark,
    }
    return p


def apply(name=None, accent=None, scale=None):
    if name is not None:
        current['name'] = name if name in THEMES else DEFAULT
    if accent is not None:
        current['accent'] = accent or None
    if scale is not None:
        current['scale'] = scale
    p = palette(current['name'], current['accent'])
    p['SCALE'] = current['scale']
    for modname, mod in list(sys.modules.items()):
        if mod is None or not modname.startswith(__package__ + '.'):
            continue
        if modname.endswith('.theme'):
            continue
        for k, v in p.items():
            if k in mod.__dict__ or modname.endswith('.widgets'):
                setattr(mod, k, v)
    return p
