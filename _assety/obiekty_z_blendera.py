r"""Placeables arranged in Blender -> an area of the adventure (2026-10-28; first: crystals in jaskinia.blend).

Every object in the SAVED .blend with the custom property 'w1_szablon' (template resref, e.g. zw_krz_ziel01 — Shift+D /
Alt+D copies keep it) becomes one placeable of that template: position = Blender + OFFSET (the cave model's own
offset, nowa_mapa.OFFSET), orientation = the object's rotation (OrientationW/X/Y/Z), ModelScale = mean scale.
The .blend is read by a background Blender (no need to close the user's Blender — only save it).
Sync: the area's placeables made here before (UniqueID '-blender##') and the instance-tool sample ('-<template>##')
are replaced; anything placed in D'jinni by hand stays. The templates must already be in the adventure
(instaluj_obiekt.py). Backup first, D'jinni must not have the module open.
Instance fields (scripts, description, animation state ...) come from the template (z_szablonu).
usage: obiekty_z_blendera.py [blend] [area] [adv]   (defaults: jaskinia\jaskinia.blend, jaskinia_proto, przygoda.adv)
       obiekty_z_blendera.py --napraw <in.adv> <out.adv>   fix placeables synced before z_szablonu (fireplace scripts)"""
import json, os, shutil, subprocess, sys, tempfile, time, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
from sciezki import w_kopii
sys.stdout.reconfigure(encoding='utf-8')
ADV = __import__('sciezki').PRZYGODA
BLEND = os.path.join(EKS, 'jaskinia', 'jaskinia.blend')
BLENDER = __import__('sciezki').BLENDER     # jaskinia.blend is a 4.2 file
OFFSET = (1500.0, 1500.0, 0.0)
T_GIT, T_UTP = 2023, 2044
ZNACZNIK = '-blender##'

ODCZYT = r'''
import bpy, json, sys
out = []
for o in bpy.data.objects:
    t = o.get('w1_szablon')
    if not t:
        continue
    m = o.matrix_world
    q = m.to_quaternion()
    s = m.to_scale()
    out.append(dict(nazwa=o.name, szablon=str(t).lower(), pos=list(m.translation), quat=[q.w, q.x, q.y, q.z],
                    skala=(s.x + s.y + s.z) / 3, ukryty=o.hide_get() or o.hide_viewport))
json.dump(out, open(sys.argv[sys.argv.index('--') + 1], 'w'))
'''


def czytaj_blend(blend):
    with tempfile.TemporaryDirectory() as tmp:
        js, py = os.path.join(tmp, 'obiekty.json'), os.path.join(tmp, 'odczyt.py')
        open(py, 'w').write(ODCZYT)
        r = subprocess.run([BLENDER, '-b', blend, '--factory-startup', '-P', py, '--', js],
                           capture_output=True, text=True, errors='replace')
        if not os.path.exists(js):
            raise SystemExit(f'Blender nie odczytał {blend}:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}')
        return json.load(open(js))


def z_szablonu(p, u):
    """every plain field of the template onto the instance, as D'jinni does when placing it. The instance struct is a
    clone of some placeable with an effect: on 2026-10-28 that was a fireplace, and its scripts came along
    (OnHeartbeat ob_firerain switches the 'fire' off when it rains outside -> the crystal's off state, the crystal
    vanished after leaving and re-entering the cave, game test 2026-10-29)"""
    for fl in u.fields:
        if fl.label in p and fl.label not in ('Tag', 'Comment') and not isinstance(fl.value, list):
            p[fl.label] = u[fl.label]


def napraw(src, out):
    """placeables made by this tool before z_szablonu existed: fields from their templates, positions untouched"""
    hdr, res = gff.read_erf(src)
    utps = {n.lower(): gff.read(d)[2] for n, t, d in res if t == T_UTP}
    new = []
    for n, t, d in res:
        if t == T_GIT:
            ft, ver, g = gff.read(d)
            pl = g['Placeable List'] if 'Placeable List' in g else []
            hit = [p for p in pl if ZNACZNIK in str(p['UniqueID']) and p['TemplateResRef'].lower() in utps]
            for p in hit:
                old = {f.label: p[f.label] for f in p.fields if not isinstance(p[f.label], list)}
                z_szablonu(p, utps[p['TemplateResRef'].lower()])
                zm = [k for k, v in old.items() if p[k] != v]
                print(f'{n}: {p["TemplateResRef"]} ({p["X"]:.1f}, {p["Y"]:.1f}): {", ".join(zm) or "bez zmian"}')
            if hit:
                d = gff.write(g, ft, ver)
        new.append((n, t, d))
    gff.write_erf(out, hdr, new)
    print('zapisano:', out)


def main(blend, area, adv):
    obs = [o for o in czytaj_blend(blend) if not o['ukryty']]
    hdr, res = gff.read_erf(adv)
    have = {n.lower() for n, t, d in res if t == T_UTP}
    brak = sorted({o['szablon'] for o in obs} - have)
    assert not brak, f'szablony nie są w przygodzie (najpierw instaluj_obiekt.py): {brak}'
    templates = {o['szablon'] for o in obs}
    new, found, removed = [], False, 0
    for n, t, d in res:
        if t == T_GIT and n.lower() == area:
            found = True
            ft, ver, g = gff.read(d)
            pl = g['Placeable List']
            ours = lambda p: ZNACZNIK in str(p['UniqueID']) or any(f'-{tp}##' in str(p['UniqueID']) for tp in templates)
            proto = next((p for p in pl if ours(p)), None) or next(p for p in pl if p['EffectName'])
            proto = proto.clone()
            keep = [p for p in pl if not ours(p)]
            removed = len(pl) - len(keep)
            utps = {n2.lower(): gff.read(d2)[2] for n2, t2, d2 in res if t2 == T_UTP and n2.lower() in templates}
            added = []
            for o in obs:
                u = utps[o['szablon']]
                p = proto.clone()
                for k in ('TemplateResRef', 'Tag'):
                    p[k] = o['szablon']
                z_szablonu(p, u)
                p['UniqueID'] = f'{uuid.uuid4()}{ZNACZNIK}{area}'
                p['X'], p['Y'], p['Z'] = (float(a + b) for a, b in zip(o['pos'], OFFSET))
                p['OrientationW'], p['OrientationX'], p['OrientationY'], p['OrientationZ'] = map(float, o['quat'])
                p['ModelScale'] = float(o['skala'])
                added.append(p)
            g['Placeable List'] = keep + added
            d = gff.write(g, ft, ver)
        new.append((n, t, d))
    assert found, f'brak lokacji {area}'
    bk_dir = w_kopii('przygoda')
    os.makedirs(bk_dir, exist_ok=True)
    bk = os.path.join(bk_dir, f'przygoda_przed_obiekty_{area}_{time.strftime("%H%M%S")}.adv')
    shutil.copy2(adv, bk)
    gff.write_erf(adv + '.nowy', hdr, new)
    os.replace(adv + '.nowy', adv)
    print(f'kopia: {bk}')
    print(f'{area}: usunięto {removed} poprzednich, dodano {len(obs)} z {os.path.basename(blend)}')
    for o in obs:
        print(f'  {o["nazwa"]:16} {o["szablon"]:14} ({o["pos"][0] + OFFSET[0]:.2f}, {o["pos"][1] + OFFSET[1]:.2f}, '
              f'{o["pos"][2]:.2f}) skala {o["skala"]:.2f}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--napraw':
        assert len(a) == 3 and os.path.abspath(a[1]) != os.path.abspath(a[2]), 'usage: --napraw <in.adv> <out.adv>'
        sys.exit(napraw(a[1], a[2]))
    main(a[0] if a else BLEND, a[1] if len(a) > 1 else 'jaskinia_proto', a[2] if len(a) > 2 else ADV)
