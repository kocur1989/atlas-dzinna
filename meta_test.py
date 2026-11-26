r"""Step 2 of the meta-module tests (2026-10-23): two micro modules + our own meta-module, nothing else touched.
Creates only NEW files (prefix zt_meta), removable with --usun:
  Data\Modules\!ZtMeta\zt_meta_a.mod   Kaer Morhen valley (campaign area l08, model gl08) without NPCs, spawns, action points,
                               triggers and scripts; start at the campaign start (Lambert's courtyard). A chest with
                               the prologue's food and potions next to the start; a walk-in transition covering the ground
                               behind the chest (braziers at its far corners), a same-module control trigger on the
                               other side of the start (throws back to the start), and the keep gate (both door wings) lead to module B
  Data\Modules\!ZtMeta\zt_meta_b.mod   Ice Plains (campaign area l40, model gl40), emptied the same way; a walk-in transition
                               back to A
  Data\Modules\!ZtMeta\zt_meta.mmd     meta-module: modules A + B, start A, player template 'wiedzmin' (Geralt of the
                               campaign), versions table mm_zt_meta
  Data\2DA\mm_zt_meta.2da      base module name -> module (one column 'Prolog', like mm_thewitcher.2da)
Cross-module links work like the campaign's doors: TargetModule = module, LinkedTo = waypoint tag in it.
usage: meta_test.py            build      meta_test.py --usun     remove the test files"""
import math, os, sys, uuid
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gff, w1res, wob as wobmod
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import GRA as GAME
FINAL = os.path.join(GAME, 'Data', 'Modules', '!Final')
OUT_MOD = os.path.join(GAME, 'Data', 'Modules', '!ZtMeta')     # meta-modules only load from a subfolder (like !Final)
OUT_2DA = os.path.join(GAME, 'Data', '2DA')
FILES = [os.path.join(OUT_MOD, 'zt_meta_a.mod'), os.path.join(OUT_MOD, 'zt_meta_b.mod'),
         os.path.join(OUT_MOD, 'zt_meta.mmd'), os.path.join(OUT_2DA, 'mm_zt_meta.2da')]
T_IFO, T_ARE, T_GIT = 2014, 2012, 2023
ADV = __import__('sciezki').PRZYGODA      # read only: trigger / waypoint patterns


def L(text):
    return {'strref': -1, 0: text, 2: text, 10: text, 6: text}


def ground(tileset, x, y, near_z):
    """height of the navigation of the official tileset at (x, y), the one closest to near_z"""
    w = wobmod.Wob(w1res.ResIndex().get(tileset, 2107))
    V = np.array(w.nav_v)
    best = None
    for f in w.nav_f:
        a, b, c = V[f[0]], V[f[1]], V[f[2]]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        if min(l1, l2, 1 - l1 - l2) >= -1e-6:
            z = l1 * a[2] + l2 * b[2] + (1 - l1 - l2) * c[2]
            if best is None or abs(z - near_z) < abs(best - near_z):
                best = z
    if best is None:
        raise SystemExit(f'{tileset}: brak nawigacji w ({x:.1f}, {y:.1f}) — przesuń punkt')
    return float(best)


def ground_or(tileset, x, y, near_z):
    """like ground(), but a marker may stand off the navigation (then at the start height)"""
    try:
        return ground(tileset, x, y, near_z)
    except SystemExit:
        return near_z


def patterns():
    _, r = gff.read_erf(ADV)
    git = next(gff.read(d)[2] for n, t, d in r if n == 'kaer_morhen' and t == T_GIT)
    trig = next(t for t in git['TriggerList'] if str(t['TemplateResRef']).lower().startswith('m0_tr') and str(t['LinkedTo']))
    wp = next(w for w in git['WaypointList'] if str(w['TemplateResRef']).lower() == 'm0_wp_standard')
    return trig, wp


def rect(axis_a, axis_b, half_a, half_b):
    """corners of a rectangle with half sizes along two unit axes, relative to its centre"""
    (ax, ay), (bx, by) = axis_a, axis_b
    return [(sa * half_a * ax + sb * half_b * bx, sa * half_a * ay + sb * half_b * by)
            for sa, sb in ((-1, 1), (-1, -1), (1, -1), (1, 1))]


def trigger(proto, pos, module, waypoint, name, layer, half=3.0, corners=None, tag=None):
    t = proto.clone()
    t['LocalizedName'] = L(name)
    t['Tag'] = tag or f'zt_meta_do_{module}'
    t['UniqueID'] = f'{uuid.uuid4()}-zt_meta'
    t['LayerId'] = layer
    t['XPosition'], t['YPosition'], t['ZPosition'] = pos
    t['LinkedTo'] = waypoint
    t['TargetModule'] = module
    pts = []
    for x, y in corners or ((-half, half), (-half, -half), (half, -half), (half, half)):
        p = t['Geometry'][0].clone()
        p['PointX'], p['PointY'], p['PointZ'] = x, y, 0.0
        pts.append(p)
    t['Geometry'] = pts
    return t


def door_proto():
    """an ordinary unlocked house door of the campaign (Old Wyzima, 'Drzwi'); door models are standalone resources
    (mdb + dwk), so a copy can stand anywhere — the clickable, Alt-highlighted way between modules"""
    _, r = gff.read_erf(os.path.join(FINAL, 'wyzimrich_3.mod'))
    g = next(gff.read(d)[2] for n, t, d in r if n == 'l18' and t == T_GIT)
    return g, next(d for d in g['Door List'] if str(d['ModelName']).lower() == 'door_gl18_003')


def door(git, src_git, proto, pos, face, module, waypoint, name, layer):
    d = proto.clone()
    d['LocName'] = L(name)
    d['Tag'] = f'zt_meta_drzwi_{module}'
    d['UniqueID'] = f'{uuid.uuid4()}-zt_meta'
    d['LayerId'] = layer
    d['X'], d['Y'], d['Z'] = pos
    d['Bearing'] = math.atan2(face[1], face[0])
    d['Locked'] = 0
    d['DoorUsable'] = 1
    d['TargetModule'] = module
    d['LinkedTo'] = waypoint
    d['LoadScreenID'] = 0
    for f in d.fields:
        if f.label.startswith('On') and isinstance(f.value, str):
            f.value = ''
    if 'Door List' in git:
        git['Door List'] = git['Door List'] + [d]
    else:                                                      # l40 has no doors at all: add the list itself
        git.add('Door List', src_git.f('Door List').type, [d])


def marker(git, resref, pos, layer, source=None):
    """a visible copy of a placeable from this area (or from `source`, another campaign area's git — models are
    shared game resources) — marks the invisible transition"""
    m = next(p for p in (source or git)['Placeable List'] if str(p['TemplateResRef']).lower() == resref).clone()
    m['X'], m['Y'], m['Z'] = pos
    m['UniqueID'] = f'{uuid.uuid4()}-zt_meta'
    m['LayerId'] = layer
    m['Tag'] = 'zt_meta_znacznik'
    for f in m.fields:
        if f.label.startswith('On') and isinstance(f.value, str):
            f.value = ''
    git['Placeable List'] = git['Placeable List'] + [m]


def waypoint(proto, tag, pos, face, layer):
    w = proto.clone()
    w['Tag'] = tag
    w['LocalizedName'] = L(tag)
    w['UniqueID'] = f'{uuid.uuid4()}-zt_meta'
    w['LayerId'] = layer
    w['XPosition'], w['YPosition'], w['ZPosition'] = pos
    w['XOrientation'], w['YOrientation'], w['ZOrientation'] = face[0], face[1], 0.0
    w['HasMapNote'] = w['MapNoteEnabled'] = w['MapNoteType'] = 0
    return w


def micro_module(src_mod, area, name, title, extra):
    """campaign module -> one area, no NPCs / spawns / action points / triggers / scripts; extra(git, ifo, layer)"""
    hdr, res = gff.read_erf(os.path.join(FINAL, src_mod))
    keep = []
    for n, t, d in res:
        if t == T_IFO:
            ft, ver, ifo = gff.read(d)
            ifo['Mod_Name'] = L(name)
            ifo['Mod_Tag'] = name
            ifo['Description'] = L(title)
            ifo['Mod_Area_list'] = [x for x in ifo['Mod_Area_list'] if str(x['Area_Name']).lower() == area]
            for k in ('Quest_list', 'StoryNPC_list', 'MonsterNPC_list', 'Mod_CacheNSSList'):
                if k in ifo:
                    ifo[k] = []
            for f in ifo.fields:
                if f.label.startswith('Mod_On'):
                    f.value = ''
            ifo_rec = (ft, ver, ifo)
        elif n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            for k in ('OnEnter', 'OnExit', 'OnHeartbeat', 'OnUserdefined', 'OnBattleBegin', 'CamHelpersScript'):
                if k in are:
                    are[k] = ''
            are['Name'] = L(title)
            layer = are['LayersList'][0]['LayerId']
            keep.append((n, t, gff.write(are, ft, ver)))
        elif n.lower() == area and t == T_GIT:
            git_rec = gff.read(d)
    ft, ver, git = git_rec
    for k in ('ActPtList', 'SpawnpointList', 'TriggerList', 'CameraSphereList'):
        if k in git:
            git[k] = []
    extra(git, ifo_rec[2], layer)
    keep.append((area, T_GIT, gff.write(git, ft, ver)))
    keep.insert(0, ('module', T_IFO, gff.write(ifo_rec[2], ifo_rec[0], ifo_rec[1])))
    return hdr, keep


def build():
    trig, wp = patterns()
    # ---- A: valley, start = campaign start
    ha, _ = gff.read_erf(os.path.join(FINAL, 'kaer_morhen.mod'))

    def extra_a(git, ifo, layer):
        ex, ey, ez = ifo['Mod_Entry_X'], ifo['Mod_Entry_Y'], ifo['Mod_Entry_Z']
        dx, dy = ifo['Mod_Entry_Dir_X'], ifo['Mod_Entry_Dir_Y']
        rx, ry = dy, -dx                                       # right of the entry direction
        back = (ex - 2.5 * dx, ey - 2.5 * dy)
        wpa = waypoint(wp, 'zt_meta_wp_a', (back[0], back[1], ground('gl08', *back, ez)), (dx, dy), layer)
        # the transition: everything BEHIND the chest (seen from the start) — a 14 x 6.5 m band from 1.5 m behind it;
        # the start (3 m in front of the chest) stays outside. The chest is the landmark, no need to guess a direction.
        tpos = (ex + 7.75 * rx, ey + 7.75 * ry)
        tr = trigger(trig, (tpos[0], tpos[1], ground('gl08', *tpos, ez)), 'zt_meta_b', 'zt_meta_wp_b',
                     'Przejście do modułu B (Lodowe Pustkowie)', layer, corners=rect((rx, ry), (dx, dy), 3.25, 7.0))
        git['WaypointList'] = git['WaypointList'] + [wpa]
        git['TriggerList'] = [tr]
        # burning braziers (ob_barrel01) at the far corners of the band
        # (q1001_fire looked like a campfire but is an invisible blocker, ob_collision01)
        for s in (-7.5, 7.5):
            mpos = (ex + 11.5 * rx + s * dx, ey + 11.5 * ry + s * dy)
            marker(git, 'ob_barrel01', (mpos[0], mpos[1], ground_or('gl08', *mpos, ez)), layer)
        # a door 5 m in front of the start: click it (Alt highlights it) -> module B
        dg, dp = door_proto()
        dpos = (ex + 5 * dx, ey + 5 * dy)
        door(git, dg, dp, (dpos[0], dpos[1], ground('gl08', *dpos, ez)), (-dx, -dy), 'zt_meta_b', 'zt_meta_wp_b',
             'Drzwi do modułu B (Lodowe Pustkowie)', layer)
        # the keep gate: both wings lead to module B too, unlocked (in the campaign it's locked + story scripts)
        for dr in git['Door List'][:-1]:
            dr['TargetModule'] = 'zt_meta_b'
            dr['LinkedTo'] = 'zt_meta_wp_b'
            dr['Locked'] = 0
            for f in dr.fields:
                if f.label.startswith('On') and isinstance(f.value, str):
                    f.value = ''
        # chest with the prologue's food and potions (from the campaign's keep, l02) beside the start
        _, rk = gff.read_erf(os.path.join(FINAL, 'kaer_morhen.mod'))
        g02 = next(gff.read(d)[2] for n, t, d in rk if n == 'l02' and t == T_GIT)
        chest = next(p for p in g02['Placeable List'] if str(p['TemplateResRef']).lower() == 'ob_chestcro01a').clone()
        cpos = (ex + 3 * rx, ey + 3 * ry)
        chest['X'], chest['Y'], chest['Z'] = cpos[0], cpos[1], ground('gl08', *cpos, ez)
        chest['UniqueID'] = f'{uuid.uuid4()}-zt_meta'
        chest['LayerId'] = layer
        chest['Tag'] = 'zt_meta_skrzynia'
        git['Placeable List'] = git['Placeable List'] + [chest]
        print(f'A: start ({ex:.1f}, {ey:.1f}), przejście do B za skrzynią ({tpos[0]:.1f}, {tpos[1]:.1f}), '
              f'drzwi do B ({dpos[0]:.1f}, {dpos[1]:.1f}), skrzynia ({cpos[0]:.1f}, {cpos[1]:.1f}) '
              f'z {len(chest["ItemList"])} przedmiotami, brama twierdzy -> B')

    def extra_b(git, ifo, layer):
        ex, ey, ez = ifo['Mod_Entry_X'], ifo['Mod_Entry_Y'], ifo['Mod_Entry_Z']
        dx, dy = ifo['Mod_Entry_Dir_X'], ifo['Mod_Entry_Dir_Y']
        wpb = waypoint(wp, 'zt_meta_wp_b', (ex, ey, ground('gl40', ex, ey, ez)), (dx, dy), layer)
        rx, ry = dy, -dx
        # same layout as in A: a burning brazier (from l08 — this dark area has nothing that stands out) 3 m beside
        # the arrival point, the way back = a 10 x 3.5 m band behind it (the walkable part of the ground there)
        _, rk = gff.read_erf(os.path.join(FINAL, 'kaer_morhen.mod'))
        g08 = next(gff.read(d)[2] for n, t, d in rk if n == 'l08' and t == T_GIT)
        bpos = (ex + 3 * rx, ey + 3 * ry)
        marker(git, 'ob_barrel01', (bpos[0], bpos[1], ground_or('gl40', *bpos, ez)), layer, source=g08)
        tpos = (ex + 6.25 * rx, ey + 6.25 * ry)
        tr = trigger(trig, (tpos[0], tpos[1], ground('gl40', *tpos, ez)), 'zt_meta_a', 'zt_meta_wp_a',
                     'Przejście do modułu A (dolina Kaer Morhen)', layer, corners=rect((rx, ry), (dx, dy), 1.75, 5.0))
        git['WaypointList'] = git['WaypointList'] + [wpb]
        git['TriggerList'] = [tr]
        # a door 5 m in front of the arrival point: click it -> back to A
        dg, dp = door_proto()
        dpos = (ex + 5 * dx, ey + 5 * dy)
        door(git, dg, dp, (dpos[0], dpos[1], ground('gl40', *dpos, ez)), (-dx, -dy), 'zt_meta_a', 'zt_meta_wp_a',
             'Drzwi do modułu A (dolina Kaer Morhen)', layer)
        print(f'B: start/przybycie ({ex:.1f}, {ey:.1f}), koksownik ({bpos[0]:.1f}, {bpos[1]:.1f}), '
              f'powrót do A za nim ({tpos[0]:.1f}, {tpos[1]:.1f}), drzwi do A ({dpos[0]:.1f}, {dpos[1]:.1f})')

    os.makedirs(OUT_MOD, exist_ok=True)
    ha, ra = micro_module('kaer_morhen.mod', 'l08', 'zt_meta_a', 'Test meta-modułu: A (dolina)', extra_a)
    hb, rb = micro_module('ice_plains.mod', 'l40', 'zt_meta_b', 'Test meta-modułu: B (Lodowe Pustkowie)', extra_b)
    gff.write_erf(FILES[0], ha, ra)
    gff.write_erf(FILES[1], hb, rb)
    # ---- meta-module, cloned from thewitcher.mmd
    ft, ver, mm = gff.read(open(os.path.join(FINAL, 'thewitcher.mmd'), 'rb').read())
    mm['Meta_Name'] = L('zt_meta')
    mm['Meta_Desc'] = L('Test meta-modułu: dwa moduły A i B')
    mm['QuestBase_list'] = []
    one = mm['Meta_Mod_list'][0]
    mods = []
    for n in ('zt_meta_a', 'zt_meta_b'):
        e = one.clone()
        e['Mod_Name'] = n
        mods.append(e)
    mm['Meta_Mod_list'] = mods
    mm['StartingMod'] = 'zt_meta_a'
    mm['ModVariant'] = 'mm_zt_meta'
    open(FILES[2], 'wb').write(gff.write(mm, ft, ver))
    os.makedirs(OUT_2DA, exist_ok=True)
    with open(FILES[3], 'w', encoding='latin1', newline='\r\n') as fh:
        fh.write('2DA V2.0\n\n\tModuleResRef\tProlog\n0\tzt_meta_a\tzt_meta_a\n1\tzt_meta_b\tzt_meta_b\n')
    for f in FILES:
        print('zapisano', f, os.path.getsize(f), 'B')


if __name__ == '__main__':
    if '--usun' in sys.argv:
        for f in FILES:
            if os.path.exists(f):
                os.remove(f)
                print('usunięto', f)
        if os.path.isdir(OUT_MOD) and not os.listdir(OUT_MOD):
            os.rmdir(OUT_MOD)
    else:
        build()
