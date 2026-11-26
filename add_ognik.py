"""One big floating 'will-o'-the-wisp' (single blue light) as an effect of its own; writes a NEW file.

The game's 'floating lights' mist (fx_lightslives01) is two emitters (red sprite fx_lightning7, blue sprite
fx_lightning4), 7 particles/s, life 40 s, spread over a 20 x 25 m sheet. The new effect zw_ognik is a copy where
the red emitter is practically off and the blue one makes ~1 big particle (size 0.9, 10 s life, ~0.8 m box).
Like the official adventures (upiory.adv: fx_dym_blue ...) the effect (.wfx, type 2081) and a placeable template
(.utp with EffectName) are EMBEDDED in the .adv, and one instance is placed in an area.
usage: add_ognik.py <in.adv> <out.adv> [area x y z]    (default: grobla next to the start point)
"""
import os, sys, re, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gff, bif_get
from bif_types import key_entries, bif_table
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import GRA as GAME
DATA = os.path.join(GAME, 'Data')
NAME = 'zw_ognik'
T_GIT, T_UTP, T_WFX = 2023, 2044, 2081
BIG = {      # blue emitter: one slow big light
    'Size Start': '0.900000', 'Size Mid': '0.900000', 'Size End': '0.900000',
    'Birth Rate': '0.100000', 'Life Exp': '10.000000', 'Velocity': '0.100000',
    'X Size': '80.000000', 'Y Size': '80.000000', 'Z Size': '60.000000',
}
OFF = {'Birth Rate': '0.001000'}      # red emitter: (almost) no particles

def get_wfx(name):
    idx = {(n, t): (b, i) for b, i, n, t in key_entries()}
    b, i = idx[(name, T_WFX)]
    rid, fl, off, size, bt = bif_table(os.path.join(DATA, b))[i]
    with open(os.path.join(DATA, b), 'rb') as f:
        f.seek(off)
        return f.read(size).decode('latin1')

def set_props(block, values):
    for k, v in values.items():
        block, n = re.subn(r'(<Property name="%s" value=")[^"]*(")' % re.escape(k), r'\g<1>%s\g<2>' % v, block)
        assert n >= 1, f'brak właściwości {k}'
    return block

def make_effect():
    xml = get_wfx('fx_lightslives01')
    parts = re.split(r'(?=<Component class_=)', xml)
    assert len(parts) == 3, len(parts)           # header, emitter 'szary', emitter 'szary (copy)'
    head, red, blue = parts
    assert 'fx_lightning7' in red and 'fx_lightning4' in blue
    blue_head, blue_tail = blue.split('<Component ref_="2">', 1) if False else (blue, '')
    return head + set_props(red, OFF) + set_props(blue, BIG)

def main(src, out, area, x, y, z):
    hdr, res = gff.read_erf(src)
    by = {(n.lower(), t): d for n, t, d in res}
    effect = make_effect().encode('latin1')
    # placeable template: the game's fx_lightslives01 template pointing at the new effect
    ft, ver, u = gff.read(bif_get.get(GAME, 'fx_lightslives01.utp'))
    for k in ('TemplateResRef', 'Tag'):
        if k in u:
            u[k] = NAME
    u['EffectName'] = NAME
    utp = gff.write(u, ft, ver)
    new, placed = [], False
    for n, t, d in res:
        if (n.lower(), t) in ((NAME, T_WFX), (NAME, T_UTP)):
            continue
        if t == T_GIT and n.lower() == area:
            ft2, ver2, g = gff.read(d)
            g['Placeable List'] = [p for p in g['Placeable List'] if p['Tag'] != NAME]    # rebuild-safe
            proto = [p for p in g['Placeable List'] if 'EffectName' in p and p['EffectName']][0].clone()
            proto['TemplateResRef'] = NAME
            proto['EffectName'] = NAME
            proto['Tag'] = NAME
            proto['UniqueID'] = f'{uuid.uuid4()}-ognik##{area}'
            proto['X'], proto['Y'], proto['Z'] = x, y, z
            g['Placeable List'] = g['Placeable List'] + [proto]
            d = gff.write(g, ft2, ver2)
            placed = True
        new.append((n, t, d))
    assert placed, f'nie znaleziono lokacji {area}'
    new += [(NAME, T_WFX, effect), (NAME, T_UTP, utp)]
    gff.write_erf(out, hdr, new)
    print(f'efekt {NAME}.wfx ({len(effect)} B) + szablon {NAME}.utp, ognik w {area} ({x}, {y}, {z})')
    print('zapisano:', out)

if __name__ == '__main__':
    src, out = sys.argv[1:3]
    assert os.path.abspath(src) != os.path.abspath(out), 'nie nadpisuję źródła'
    if len(sys.argv) >= 7:
        a, x, y, z = sys.argv[3], *map(float, sys.argv[4:7])
    else:
        a, x, y, z = 'grobla', 1507.5, 1502.0, 64.0
    main(src, out, a, x, y, z)
