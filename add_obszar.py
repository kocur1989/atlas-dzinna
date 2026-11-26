r"""Add the NEW area built by nowa_mapa.py to an adventure: writes a NEW .adv.
  - area <AREA>.are cloned from kaer_morhen (lighting, fog, music, load screen) with Tileset <TILESET>, no map,
    no scripts; <AREA>.git with the l08 skybox, a few ambient sounds of the valley, arrival waypoint and a
    transition back to the valley
  - kaer_morhen: transition trigger on the meadow near the start + arrival waypoint with a map pin, own layer
  - module.ifo Mod_Area_list += <AREA>
  - the model (mdb, set, oct, wob) inside the .adv; oct/wob also loose in Data\Meshes (D'jinni drops them on
    save); lightmaps (dds, type 2033) inside the .adv like the official adventures' textures — loose files in
    Data\Textures were NOT picked up (terrain drawn black, no warning in the log)
Safe to re-run on its own output (everything of this script is replaced).
Several maps can live side by side: each has its own AREA/TILESET/objects (UniqueID suffix -<area>##).
usage: add_obszar.py <in.adv> <out.adv> [build dir] [--config <map>]   (mapy\<map>.json; default Pagórki)"""
import os, shutil, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gff, area_embed, limit_tilesetow
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import GRA as GAME
T_ARE, T_GIT, T_IFO, T_DDS = 2012, 2023, 2014, 2033
AREA, TILESET = 'pagorki', 'zt_pag'
NAME = 'Pagórki (test)'
VALLEY = 'kaer_morhen'
SUFFIX = f'-{AREA}##'                       # UniqueID suffix of objects made here
LAYER = 'Nowa mapa'
# valley side (world coords): trigger 4 x 4 m on the meadow ~15 m from the start, arrival next to it
V_TRIGGER, V_ARRIVE, V_FACE = (1528.0, 1625.0, 7.49), (1522.0, 1620.0, 7.49), (-0.6, -0.8)
# new area side: arrival on the flattened spot, trigger 3 m behind it at the south edge of the navigation
N_ARRIVE, N_FACE = (1500.0, 1458.0, 0.30), (0.0, 1.0)
N_TRIGGER = (1500.0, 1452.5, 0.30)
SKY = (1500.0, 1500.0, 2.0)
SOUNDS = [('amb_l08_012', 1480.0, 1500.0), ('amb_l08_012', 1525.0, 1480.0), ('amb_l08_022', 1510.0, 1525.0),
          ('amb_l08_003', 1490.0, 1470.0), ('amb_l08_008', 1500.0, 1500.0), ('m0_eagle', 1500.0, 1530.0)]


def L(pl):
    return {'strref': -1, 10: pl, 0: pl, 6: pl}


def uid(area):
    return f'{uuid.uuid4()}{SUFFIX}{area}'


def trigger(proto, area, pos, size, link, name, layer):
    t = proto.clone()
    t['LocalizedName'] = L(name)
    t['Tag'] = f'{AREA}_przejscie'
    t['UniqueID'] = uid(area)
    t['LayerId'] = layer
    t['XPosition'], t['YPosition'], t['ZPosition'] = pos
    t['LinkedTo'] = link
    t['TargetModule'] = ''
    pts = []
    sx, sy = size
    for x, y in ((-sx, sy), (-sx, -sy), (sx, -sy), (sx, sy)):
        p = t['Geometry'][0].clone()
        p['PointX'], p['PointY'], p['PointZ'] = x, y, 0.0
        pts.append(p)
    t['Geometry'] = pts
    return t


def waypoint(proto, area, tag, pos, face, layer, pin=None):
    w = proto.clone()
    w['Tag'] = tag
    w['LocalizedName'] = L(tag)
    w['UniqueID'] = uid(area)
    w['LayerId'] = layer
    w['XPosition'], w['YPosition'], w['ZPosition'] = pos
    w['XOrientation'], w['YOrientation'], w['ZOrientation'] = face[0], face[1], 0.0
    w['HasMapNote'] = w['MapNoteEnabled'] = 1 if pin else 0
    w['MapNoteType'] = 2 if pin else 0
    w['MapNote'] = L(pin or '')
    return w


def add_layer(a):
    for l in a['LayersList']:
        if l['LayerName'] == LAYER:
            return l['LayerId']
    lay = a['LayersList'][0].clone()
    lay['LayerName'] = LAYER
    lay['LayerId'] = a['LayerLastUsedId'] + 1
    a['LayersList'] = a['LayersList'] + [lay]
    a['LayerLastUsedId'] = lay['LayerId']
    return lay['LayerId']


CONFIG_KEYS = {'AREA', 'TILESET', 'NAME', 'VALLEY', 'V_TRIGGER', 'V_ARRIVE', 'V_FACE', 'SOUNDS'}


def load_config(name_or_path):
    """per-map settings from _eksperyment\\mapy\\<tileset>.json (same file as nowa_mapa.py uses)"""
    import json
    p = name_or_path if name_or_path.lower().endswith('.json') else \
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mapy', name_or_path + '.json')
    with open(p, encoding='utf-8-sig') as fh:
        cfg = json.load(fh)
    g = globals()
    for k, v in cfg.items():
        if k in CONFIG_KEYS:
            g[k] = [tuple(x) for x in v] if k == 'SOUNDS' else (tuple(v) if isinstance(v, list) else v)
    g['SUFFIX'] = f'-{g["AREA"]}##'
    g['V_AUTO'] = p if 'V_TRIGGER' not in cfg else None     # no valley spot given: find one (and remember it)
    return cfg


V_AUTO = None


def valley_spot(res, near=(1530.0, 1630.0), box=(1490.0, 1595.0, 1595.0, 1695.0), keep_away=10.0):
    """free flat spot on the valley's navigation for a new transition: 3 x 3 m around the trigger and the arrival
    5 m away all on nav, height spread under 0.6 m, keep_away m from every trigger / waypoint of the valley.
    -> (trigger xyz, arrival xyz, facing)"""
    import numpy as np, wob as wobmod, w1res
    from area_patch import _Grid
    are = next(gff.read(d)[2] for n, t, d in res if n.lower() == VALLEY and t == T_ARE)
    git = next(gff.read(d)[2] for n, t, d in res if n.lower() == VALLEY and t == T_GIT)
    ts = str(are['Tileset']).lower()
    loose = os.path.join(GAME, 'Data', 'Meshes', ts + '.wob')
    raw = open(loose, 'rb').read() if os.path.exists(loose) else w1res.ResIndex().get(ts, 2107)
    w = wobmod.Wob(raw)
    nv = np.array(w.nav_v)
    tri = nv[np.array([f[:3] for f in w.nav_f])]
    g = _Grid(tri, 4.0)
    used = [(t['XPosition'], t['YPosition']) for t in git['TriggerList'] if SUFFIX not in t['UniqueID']]
    used += [(x['XPosition'], x['YPosition']) for x in git['WaypointList'] if SUFFIX not in x['UniqueID']]
    used = np.array(used) if used else np.zeros((0, 2))

    def z_at(x, y):
        for a, b, c in tri[g.near(np.array([x, y, 0.0]))]:
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-12:
                continue
            l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
            l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
            if min(l1, l2, 1 - l1 - l2) >= -1e-6:
                return float(l1 * a[2] + l2 * b[2] + (1 - l1 - l2) * c[2])
        return None

    def flat(x, y):
        zs = [z_at(x + dx, y + dy) for dx in (-1.5, 0, 1.5) for dy in (-1.5, 0, 1.5)]
        return None if None in zs or max(zs) - min(zs) > 0.6 else zs[4]
    cands = sorted((np.hypot(x - near[0], y - near[1]), x, y) for x in np.arange(box[0], box[1], 1.0)
                   for y in np.arange(box[2], box[3], 1.0))
    for _, x, y in cands:
        if len(used) and np.min(np.hypot(used[:, 0] - x, used[:, 1] - y)) < keep_away:
            continue
        zt = flat(x, y)
        if zt is None:
            continue
        for fx, fy in ((0.6, 0.8), (-0.6, -0.8), (0.8, -0.6), (-0.8, 0.6)):
            ax, ay = x + 6.4 * fx, y + 6.4 * fy
            if len(used) and np.min(np.hypot(used[:, 0] - ax, used[:, 1] - ay)) < keep_away * 0.5:
                continue
            za = flat(ax, ay)
            if za is not None:
                return (round(float(x), 1), round(float(y), 1), round(zt, 2)), \
                       (round(float(ax), 1), round(float(ay), 1), round(za, 2)), (fx, fy)
    raise SystemExit('nie znaleziono wolnego miejsca na przejście w dolinie — wpisz V_TRIGGER / V_ARRIVE w konfiguracji')


def main(src, out, build):
    global N_ARRIVE, N_TRIGGER, V_TRIGGER, V_ARRIVE, V_FACE
    assert os.path.abspath(src) != os.path.abspath(out), 'nie nadpisuję źródła'
    if V_AUTO:
        import json
        V_TRIGGER, V_ARRIVE, V_FACE = valley_spot(gff.read_erf(src)[1])
        with open(V_AUTO, encoding='utf-8-sig') as fh:
            cfg = json.load(fh)
        cfg.update(V_TRIGGER=list(V_TRIGGER), V_ARRIVE=list(V_ARRIVE), V_FACE=list(V_FACE))
        with open(V_AUTO, 'w', encoding='utf-8') as fh:              # the spot stays the same on the next build
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        print(f'- dolina: wolne miejsce znalezione automatycznie i zapisane w {os.path.basename(V_AUTO)}')
    info = os.path.join(build, f'{TILESET}_info.json')
    if os.path.exists(info):                      # arrival height follows the (edited) terrain
        import json
        ex, ey, ez = json.load(open(info))['entry']
        N_ARRIVE = (ex, ey, ez)
        N_TRIGGER = (ex, ey - 5.5, ez)
    hdr, res = gff.read_erf(src)
    # tree markers (drzewa.py, waypoints drz_*) placed on this map in D'jinni survive re-installing the map
    old_git = next((gff.read(d)[2] for n, t, d in res if n.lower() == AREA and t == T_GIT), None)
    keep_wp = [w for w in (old_git['WaypointList'] if old_git is not None and 'WaypointList' in old_git else [])
               if str(w['TemplateResRef']).lower().startswith('drz_') or str(w['Tag']).lower().startswith('drz')]
    res = [(n, t, d) for n, t, d in res if not (n.lower() == AREA and t in (T_ARE, T_GIT))]
    get = lambda name, typ: next(gff.read(d) for n, t, d in res if n.lower() == name and t == typ)
    ft_a, ver_a, are = get(VALLEY, T_ARE)
    ft_g, ver_g, git = get(VALLEY, T_GIT)
    trig_proto = [t for t in git['TriggerList'] if t['LinkedTo']][0]
    wp_proto = [w for w in git['WaypointList'] if w['TemplateResRef'].lower() == 'm0_wp_standard'][0]
    is_sky = lambda p: p['TemplateResRef'].lower() == 'm0_skybox_l08'
    sky = next((p for p in git['Placeable List'] if is_sky(p)), None)
    if sky is None:                   # the valley's sky was removed in D'jinni: any area of the adventure that has one
        sky = next((p for n, t, d in res if t == T_GIT for p in gff.read(d)[2]['Placeable List'] if is_sky(p)), None)
    if sky is None:
        raise SystemExit('brak wzoru nieba m0_skybox_l08 w żadnym obszarze przygody')

    # ---- valley: trigger + arrival (with map pin) on its own layer
    layer = add_layer(are)
    for lst in ('TriggerList', 'WaypointList'):
        git[lst] = [x for x in git[lst] if SUFFIX not in x['UniqueID']]
    git['TriggerList'] = git['TriggerList'] + [trigger(trig_proto, VALLEY, V_TRIGGER, (2.0, 2.0), f'{AREA}_wejscie', NAME, layer)]
    git['WaypointList'] = git['WaypointList'] + [waypoint(wp_proto, VALLEY, f'{AREA}_powrot', V_ARRIVE, V_FACE, layer, NAME)]

    # ---- new area
    ft_n, ver_n, new_are = get(VALLEY, T_ARE)
    new_are['Name'] = L(NAME)
    new_are['Tag'] = AREA
    new_are['Tileset'] = TILESET
    new_are['RegMapOverride'] = new_are['Reg2daOverride'] = ''
    for k in ('OnEnter', 'OnExit', 'OnHeartbeat', 'OnUserdefined', 'OnBattleBegin', 'CamHelpersScript'):
        new_are[k] = ''
    new_are['LayersList'] = [new_are['LayersList'][0]]
    lay0 = new_are['LayersList'][0]['LayerId']
    _, _, new_git = get(VALLEY, T_GIT)
    for lst in ('ActPtList', 'Door List', 'Placeable List', 'SoundList', 'SpawnpointList', 'TriggerList', 'WaypointList'):
        new_git[lst] = []
    s = sky.clone()
    s['UniqueID'], s['LayerId'] = uid(AREA), lay0
    s['X'], s['Y'], s['Z'] = SKY
    new_git['Placeable List'] = [s]
    snd = []
    for tpl, x, y in SOUNDS:
        o = [x for x in git['SoundList'] if x['TemplateResRef'].lower() == tpl][0].clone()
        o['UniqueID'], o['LayerId'] = uid(AREA), lay0
        o['XPosition'], o['YPosition'] = x, y
        o['ZPosition'] = 3.0
        snd.append(o)
    new_git['SoundList'] = snd
    new_git['TriggerList'] = [trigger(trig_proto, AREA, N_TRIGGER, (3.0, 1.5), f'{AREA}_powrot', 'Dolina Kaer Morhen', lay0)]
    new_git['WaypointList'] = [waypoint(wp_proto, AREA, f'{AREA}_wejscie', N_ARRIVE, N_FACE, lay0)]
    if keep_wp:                                   # layer ids differ in the fresh .are: put them on the first layer
        for w in keep_wp:
            w['LayerId'] = lay0
        new_git['WaypointList'] = new_git['WaypointList'] + keep_wp
        print(f'- zachowane znaczniki drzew: {len(keep_wp)} (po wstawieniu kliknij „Zastosuj drzewa”)')

    new = []
    for n, t, d in res:
        if n.lower() == VALLEY and t == T_ARE:
            d = gff.write(are, ft_a, ver_a)
        elif n.lower() == VALLEY and t == T_GIT:
            d = gff.write(git, ft_g, ver_g)
        elif t == T_IFO:
            ft, ver, ifo = gff.read(d)
            if AREA not in [a['Area_Name'].lower() for a in ifo['Mod_Area_list']]:
                e = ifo['Mod_Area_list'][0].clone()
                e['Area_Name'] = AREA
                ifo['Mod_Area_list'] = ifo['Mod_Area_list'] + [e]
            d = gff.write(ifo, ft, ver)
        new.append((n, t, d))
    new += [(AREA, T_ARE, gff.write(new_are, ft_n, ver_n)), (AREA, T_GIT, gff.write(new_git, ft_g, ver_g))]
    dds = {fn[:-4]: open(os.path.join(build, fn), 'rb').read() for fn in sorted(os.listdir(build))
           if fn.lower().endswith('.dds')}
    # drop every earlier texture of this tileset (also stale test variants), then add the current ones
    new = [(n, t, d) for n, t, d in new if not (t == T_DDS and n.lower().startswith(TILESET.lower() + '_'))]
    new += [(n, T_DDS, d) for n, d in dds.items()]
    tmp = out + '.tmp'
    gff.write_erf(tmp, hdr, new)
    files = {ext: open(os.path.join(build, f'{TILESET}.{ext}'), 'rb').read() for ext in ('mdb', 'set', 'oct', 'wob', 'vgm')
             if ext != 'vgm' or os.path.exists(os.path.join(build, f'{TILESET}.vgm'))}
    msg = area_embed.embed(tmp, out, files, TILESET)
    os.remove(tmp)
    import mapa_obszaru                           # area map / minimap / player marker (mapa_obszaru.py)
    built = mapa_obszaru.load_built(build, TILESET)
    if built:
        h2, r2 = gff.read_erf(out)
        gff.write_erf(out, h2, mapa_obszaru.apply(r2, {'TILESET': TILESET, 'AREA': AREA}, *built))
        msg.append(f'mapa obszaru: {len(built[0])} zasobów, wp_special_near/far, RegMapOverride {TILESET}')
    else:
        msg.append(f'UWAGA: brak mapy obszaru w {build}\\mapa — znacznik gracza nie pojawi się (mapa_obszaru.py)')
    ts = limit_tilesetow.tilesets(out)
    if len(ts) > limit_tilesetow.LIMIT:           # the module would not start (Error id: 3)
        os.remove(out)
        print('\n'.join(limit_tilesetow.report(ts)))
        sys.exit(f'za dużo różnych tilesetów w module: {len(ts)} > {limit_tilesetow.LIMIT} — moduł by się nie '
                 f'uruchomił (Error id: 3); usuń inną mapę (usun_obszar.py) albo obszar z listy. Nic nie zapisano.')
    msg.append(f'tilesety modułu: {len(ts)} / {limit_tilesetow.LIMIT}')
    msg += [f'w przygodzie: {n}.dds ({len(d)} B)' for n, d in dds.items()]
    tex = os.path.join(GAME, 'Data', 'Textures')
    for n in dds:                       # stale loose copies from the first attempt
        p = os.path.join(tex, n + '.dds')
        if os.path.exists(p):
            os.remove(p)
            msg.append(f'usunięto luźną kopię {p}')
    print(f'- dolina: przejście "{NAME}" {V_TRIGGER}, przybycie {AREA}_powrot {V_ARRIVE} (pinezka na mapie)')
    print(f'- nowy obszar {AREA} (Tileset {TILESET}): przybycie {AREA}_wejscie {N_ARRIVE}, powrót do doliny {N_TRIGGER}')
    print('\n'.join(msg))
    print('zapisano:', out)


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    args = sys.argv[1:]
    if '--config' in args:                        # add_obszar.py <in> <out> [dir] --config zt_isl
        k = args.index('--config')
        load_config(args[k + 1])
        del args[k:k + 2]
    main(args[0], args[1], args[2] if len(args) > 2 else os.path.join(here, '_obszary', TILESET))
