r"""Trees on the adventure's maps, placed in D'jinni with markers (2026-10-23).

In D'jinni (Edit Area of any area) put a WAYPOINT from the module's waypoint templates drz_*:
  drz_<species>   e.g. drz_sosna_07, drz_sosenka_03, drz_krzak_02, drz_brzoza17 ... -> a new tree of that species
                  standing there (the marker's facing = the tree's rotation)
  drz_usun / drz_usun5 / drz_usun10  -> every tree of the map within 2 / 5 / 10 m disappears
  (any waypoint with Tag 'drz:<spt name>' also works, for species without a template)
Save the module, Close Module, then 'Zastosuj drzewa' (desktop) = `python drzewa.py zastosuj`.

How (formats found 2026-10-23 on l08_mod / zw_l08):
  a SpeedTree tree = a 264-byte node (type 0x10001) under the model root: name at +32, parent +100,
  controller arrays at +116 / +128 pointing INTO the block (+204 keys, +228 data: time, x, y, z (model
  coordinates = world - (1500, 1500, 0)), time, quaternion x y z w), species (.spt name) at +164.
  New trees = copies of such a block appended to the model data + a longer root children array; the texture
  section moves behind them (its content is relative to its own start, so nothing else changes).
  Hidden trees = z 300 m down. Trees have no collision: what stops a character is a hole in the navigation under
  the trunk, so a new tree cuts one (nav_cut) and a removed tree's hole is closed (nav_close).
Every run starts from a remembered BASE model / navigation (_obszary\drzewa\<tileset>), so markers can be moved
or deleted and applied again; if the model was changed by something else meanwhile (Blender export), that becomes
the new base. Official tilesets get a zw_ copy (like the Blender add-on's export) before the first change.
usage: drzewa.py zastosuj [adv]      apply all markers (backup first; D'jinni must have no module open)
       drzewa.py szablony [adv]      only (re)install the marker templates
       drzewa.py gatunki             list the species
       drzewa.py katalog             (re)write _obszary\baza\drzewa.json: all 300 species for the Blender add-on"""
import hashlib, json, math, os, shutil, struct, subprocess, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gff, mdb, navmesh, nav_edit, w1res, wob as wobmod
from area_patch import _in_simple_poly
from sciezki import w_kopii
if hasattr(sys.stdout, 'reconfigure'):          # not inside Blender's captured console
    sys.stdout.reconfigure(encoding='utf-8')

from sciezki import GRA as GAME
ADV = __import__('sciezki').PRZYGODA
BACKUP = w_kopii('przygoda')
STATE = os.path.join(HERE, '_obszary', 'drzewa')
OFF = np.array([1500.0, 1500.0, 0.0])
T_ARE, T_GIT, T_MDB, T_WOB, T_UTW = 2012, 2023, 2070, 2107, 2058
REMOVE = {'drz_usun': 2.0, 'drz_usun5': 5.0, 'drz_usun10': 10.0}
# trees of other maps offered as templates too: (template resref, species prefix -> first species found)
EXTRA = [('drz_brzoza17', 'l17_brzoza_'), ('drz_brzoza24', 'l24_brzoza_'), ('drz_drzewo09', 'l09_drzewo_'),
         ('drz_drzewo17', 'l17_drzewo_'), ('drz_drzewo22', 'l22_drzewo_'), ('drz_drzewo24', 'l24_drzewo_'),
         ('drz_drzewo25', 'l25_drzewo_'), ('drz_grube25', 'l25_drz_grube_'), ('drz_drzewko17', 'l17_drzewko_'),
         ('drz_karlow22', 'l22_karlowate_'), ('drz_krzak09', 'l09_krzak_'), ('drz_krzak25', 'l25_krzak_'),
         ('drz_topola', 'pop_'), ('drz_gaj25', 'drz_l25_gaj_')]
_res = None


def res():
    global _res
    if _res is None:
        _res = w1res.ResIndex()
    return _res


def species():
    """[(template resref, spt name)]: the 36 species of the Kaer Morhen valley + one of each family above"""
    spt = sorted(n for (n, t) in res().idx if t == 2079)
    out = [('drz_' + n[4:], n) for n in spt if n.startswith(('l08_sosna_', 'l08_sosenka_', 'l08_krzak_', 'l08_zarosla_'))]
    for ref, pre in EXTRA:
        hit = next((n for n in spt if n.startswith(pre)), None)
        if hit:
            out.append((ref, hit))
    return out


# every SpeedTree species of the game (300 .spt), by family; Polish name, crown shape for the Blender stand-in
RODZINY = [  # (name prefix, Polish name, shape: iglaste | lisciaste | krzak)
    ('l08_sosenka', 'młoda sosna (Kaer Morhen)', 'iglaste'), ('l08_sosna', 'sosna (Kaer Morhen)', 'iglaste'),
    ('l08_krzak', 'krzak (Kaer Morhen)', 'krzak'), ('l08_zarosla', 'zarośla (Kaer Morhen)', 'krzak'),
    ('l08_trawy', 'kępa traw (SpeedTree)', 'krzak'), ('l08_trawa', 'kępa trawy (SpeedTree)', 'krzak'),
    ('l09_drzewo', 'drzewo liściaste (09)', 'lisciaste'), ('l09_krzak', 'krzak (09)', 'krzak'),
    ('l17_brzoza_m', 'brzoza młoda (17)', 'lisciaste'), ('l17_brzozziel', 'brzoza zielona (17)', 'lisciaste'),
    ('l17_brzoza', 'brzoza (17)', 'lisciaste'), ('l17_drzewko', 'drzewko (17)', 'lisciaste'),
    ('l17_drzewo', 'drzewo liściaste (17)', 'lisciaste'), ('l17_krzak', 'krzak (17)', 'krzak'),
    ('l22_drzewo', 'drzewo (22)', 'lisciaste'), ('l22_karlowate', 'drzewo karłowate (22)', 'lisciaste'),
    ('l24_brzoza_m', 'brzoza młoda (24)', 'lisciaste'), ('l24_brzozziel', 'brzoza zielona (24)', 'lisciaste'),
    ('l24_brzoza', 'brzoza (24)', 'lisciaste'), ('l24_drzewko', 'drzewko (24)', 'lisciaste'),
    ('l24_drzewo', 'drzewo liściaste (24)', 'lisciaste'), ('l24_krzak', 'krzak (24)', 'krzak'),
    ('l25_drz_grube', 'grube drzewo (bagna, 25)', 'lisciaste'), ('l25_drzewko', 'drzewko (bagna, 25)', 'lisciaste'),
    ('l25_drzewo', 'drzewo (bagna, 25)', 'lisciaste'), ('l25_krzakiblok', 'blok krzaków (25)', 'krzak'),
    ('l25_krzak', 'krzak (bagna, 25)', 'krzak'), ('drz_l25_gaj', 'gaj (25)', 'lisciaste'),
    ('ob_bush', 'krzak z kwiatami (ob_bush)', 'krzak'), ('kwiaty', 'kwiaty (SpeedTree)', 'krzak'),
    ('sosna', 'sosna (jodła Douglasa)', 'iglaste'), ('df', 'jodła Douglasa', 'iglaste'), ('es', 'wiąz', 'lisciaste'),
    ('po', 'wiąz (po)', 'lisciaste'), ('pop', 'drzewo „pop” (wiąz)', 'lisciaste'), ('gr', 'topola szara', 'lisciaste'),
    ('rb', 'dzika jabłoń', 'lisciaste')]
CATALOG = os.path.join(HERE, '_obszary', 'baza', 'drzewa.json')


def family(spt):
    s = spt.lower()
    return next(((p, n, k) for p, n, k in RODZINY if s.startswith(p + '_') or s.startswith(p) and s[len(p):].isdigit()),
                ('inne', 'inne', 'lisciaste'))


def spt_size(data):
    """overall size of the tree (token 2001 after the bark texture; game units are cm there) -> metres"""
    o = data.find(struct.pack('<I', 2001))
    return round(struct.unpack_from('<f', data, o + 4)[0] / 100.0, 2) if o > 0 else 5.0


MODELS_INDEX = os.path.join(HERE, '_obszary', 'baza', 'drzewa_modele', 'indeks.json')


def katalog():
    """size = real height and crown radius of the tree computed by the game's SpeedTree (drzewa_speedtree\\zrzut.py,
    2026-11-01); without that dump the old guess from the .spt token 2001 (wrong, often several times too small)"""
    models = {}
    if os.path.exists(MODELS_INDEX):
        with open(MODELS_INDEX, encoding='utf-8') as fh:
            models = json.load(fh)['drzewa']
    out = []
    for n in sorted(n for (n, t) in res().idx if t == 2079):
        p, name, shape = family(n)
        t = {'spt': n, 'rodzina': p, 'nazwa': name, 'ksztalt': shape}
        if n in models:
            t.update(rozmiar=models[n]['wysokosc'], promien=models[n]['promien'])
        else:
            t['rozmiar'] = spt_size(res().get(n, 2079))
        out.append(t)
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    with open(CATALOG, 'w', encoding='utf-8') as fh:
        json.dump({'_opis': 'Gatunki SpeedTree z gry (drzewa.py katalog): rodzina, kształt zastępczy w Blenderze, '
                            'rozmiar = wysokość i promien = promień korony prawdziwego modelu (m, z zrzutu SpeedTree '
                            'gry, drzewa_speedtree\\zrzut.py)', 'drzewa': out}, fh, ensure_ascii=False, indent=1)
    return out


BODY = 0.3          # Geralt's half-width: the nav hole = real trunk + this, so he does not walk into the bark
SINK = 0.08         # m below the lowest ground under the trunk (Blender's grid vs the game's simplified terrain)
_MODELS = None


def models():
    """species -> {wysokosc, promien, pien, podstawa ...} of the real SpeedTree models (drzewa_speedtree\\zrzut.py)"""
    global _MODELS
    if _MODELS is None:
        _MODELS = {}
        if os.path.exists(MODELS_INDEX):
            with open(MODELS_INDEX, encoding='utf-8') as fh:
                _MODELS = json.load(fh)['drzewa']
    return _MODELS


def footprint(spt):
    """radius of the circle the tree stands on (m): the trunk, or how far its lowest branches spread (bushes), at most
    1 m (some species have branches lying 6 m away; burying the whole tree for them would hide it)"""
    t = models().get(spt.lower())
    if t is None:
        return 0.5
    return float(np.clip(max(t.get('pien', 0.0), t.get('podstawa', 0.0)), 0.25, 1.0))


def ground_z_many(zf, X, Y, spts, ring=8):
    """height to stand trees at: the lowest ground under their footprint circle - SINK, so on a slope the downhill
    side of the trunk does not hang in the air. zf(xs, ys) -> heights (arrays; nan = off the terrain)"""
    X, Y = np.asarray(X, float), np.asarray(Y, float)
    if not len(X):
        return np.zeros(0)
    a = np.linspace(0, 2 * np.pi, ring, endpoint=False)
    r = np.array([footprint(s) for s in spts])
    xs = np.concatenate([X[:, None], X[:, None] + r[:, None] * np.cos(a)], 1)
    ys = np.concatenate([Y[:, None], Y[:, None] + r[:, None] * np.sin(a)], 1)
    z = np.asarray(zf(xs.ravel(), ys.ravel()), float).reshape(xs.shape)
    with np.errstate(all='ignore'):
        low = np.nanmin(np.where(np.isfinite(z), z, np.nan), 1)
    return low - SINK


def trunk_radius(spt):
    """half-width of the hole cut into the navigation under a new tree (m): the real trunk + BODY; 0 = no hole
    (SpeedTree grass and flowers have no branches: Geralt walks through them). Without the model library the old
    guess by name"""
    t = models().get(spt.lower())
    if t is not None:
        return round(t['pien'] + BODY, 2) if t.get('pien', 0) > 0.02 else 0.0
    s = spt.lower()
    if 'krzak' in s or 'zarosla' in s or 'trawa' in s or 'kwiaty' in s:
        return 0.35
    if 'sosenka' in s or 'drzewko' in s or 'karlow' in s:
        return 0.45
    if 'grube' in s:
        return 1.0
    return 0.7


def L(text):
    return {'strref': -1, 0: text, 2: text, 10: text, 6: text}


# ------------------------------------------------------------------ marker templates
def templates():
    """UTW resources (bytes) of all marker templates"""
    ft, ver, base = gff.read(res().get('m0_wp_standard', T_UTW))
    out = []
    items = [(r, None, f'Drzewo: usuń drzewa w promieniu {rad:g} m') for r, rad in REMOVE.items()]
    items += [(r, s, f'Drzewo: {s}') for r, s in species()]
    for ref, spt, name in items:
        u = base.clone()
        u['LocalizedName'] = L(name)
        u['Tag'] = f'drz:{spt}' if spt else ref
        u['Comment'] = ('Znacznik drzewa (drzewa.py): po zapisaniu i zamknięciu modułu „Zastosuj drzewa” '
                        + ('usuwa drzewa wokół' if not spt else f'stawia tu {spt}'))
        out.append((ref, T_UTW, gff.write(u, ft, ver)))
    return out


def install_templates(resl):
    keep = [(n, t, d) for n, t, d in resl if not (t == T_UTW and n.lower().startswith('drz_'))]
    return keep + templates()


# ------------------------------------------------------------------ markers
def markers(git):
    """-> [{'kind': 'usun'|'dodaj', 'r' | 'spt', 'p': world xyz, 'yaw'}]"""
    sp = dict(species())
    out = []
    for w in (git['WaypointList'] if 'WaypointList' in git else []):
        ref = str(w['TemplateResRef']).lower()
        tag = str(w['Tag'])
        p = np.array([w['XPosition'], w['YPosition'], w['ZPosition']], dtype=np.float64)
        yaw = math.atan2(w['YOrientation'], w['XOrientation']) if 'XOrientation' in w else 0.0
        if ref in REMOVE:
            out.append({'kind': 'usun', 'r': REMOVE[ref], 'p': p})
        elif ref in sp:
            out.append({'kind': 'dodaj', 'spt': sp[ref], 'p': p, 'yaw': yaw})
        elif tag.lower().startswith('drz:') and len(tag) > 4:
            out.append({'kind': 'dodaj', 'spt': tag[4:].strip().lower(), 'p': p, 'yaw': yaw})
    return out


def add_markers(resl, area, items, layer_name='Drzewa'):
    """place marker waypoints from outside D'jinni (tests, migrating trees placed by hand):
    items [(template resref, world xyz, yaw)] -> new resource list. They land on their own layer."""
    import uuid
    k_are = next(k for k, (n, t, d) in enumerate(resl) if n.lower() == area and t == T_ARE)
    k_git = next(k for k, (n, t, d) in enumerate(resl) if n.lower() == area and t == T_GIT)
    fa, va, are = gff.read(resl[k_are][2])
    fg, vg, git = gff.read(resl[k_git][2])
    lay = next((l['LayerId'] for l in are['LayersList'] if l['LayerName'] == layer_name), None)
    if lay is None:
        l = are['LayersList'][0].clone()
        l['LayerName'] = layer_name
        l['LayerId'] = lay = are['LayerLastUsedId'] + 1
        are['LayersList'] = are['LayersList'] + [l]
        are['LayerLastUsedId'] = lay
    proto = next(w for w in git['WaypointList'] if str(w['TemplateResRef']).lower() == 'm0_wp_standard')
    sp = dict(species())
    new = []
    for ref, p, yaw in items:
        w = proto.clone()
        spt = sp.get(ref)
        w['TemplateResRef'] = ref
        w['Tag'] = f'drz:{spt}' if spt else ref
        w['LocalizedName'] = L(f'Drzewo: {spt}' if spt else f'Drzewo: usuń ({REMOVE.get(ref, 2):g} m)')
        w['UniqueID'] = f'{uuid.uuid4()}-drzewo'
        w['LayerId'] = lay
        w['XPosition'], w['YPosition'], w['ZPosition'] = (float(v) for v in p)
        w['XOrientation'], w['YOrientation'], w['ZOrientation'] = math.cos(yaw), math.sin(yaw), 0.0
        w['HasMapNote'] = w['MapNoteEnabled'] = w['MapNoteType'] = 0
        new.append(w)
    git['WaypointList'] = git['WaypointList'] + new
    resl = list(resl)
    resl[k_are] = (resl[k_are][0], T_ARE, gff.write(are, fa, va))
    resl[k_git] = (resl[k_git][0], T_GIT, gff.write(git, fg, vg))
    return resl


# ------------------------------------------------------------------ model
def pos_offset(m, n):
    """file offset of x of the node's position controller (type 84)"""
    koff, kcnt = n.ctrl_keys
    doff, _ = n.ctrl_data
    for i in range(kcnt):
        ctype, rows, tidx, didx, cols = struct.unpack_from('<IHHHB', m.d, koff + 12 * i)
        if ctype == 84 and cols == 3 and rows != 0xFFFF:
            return doff + 4 * didx
    raise ValueError(f'{n.name}: brak kontrolera pozycji')


def tree_nodes(m):
    return [(n, mdb.cstr(m.d[n.off + 164:n.off + 196])) for n in m.nodes if n.tname == 'speedtree']


def apply_model(data, hide_r, adds):
    """data: base mdb bytes; hide_r: [(world xyz, r)]; adds: [(spt, world xyz, yaw)] -> (new bytes, hidden, added)"""
    d = bytearray(data)
    m = mdb.Model(bytes(d))
    trees = tree_nodes(m)
    P = np.array([n.pos for n, _ in trees]) + OFF if trees else np.zeros((0, 3))
    hidden = set()
    for p, r in hide_r:
        for i in np.where((np.hypot(P[:, 0] - p[0], P[:, 1] - p[1]) <= r) & (np.abs(P[:, 2] - p[2]) < 6))[0]:
            n = trees[i][0]
            struct.pack_into('<f', d, pos_offset(m, n) + 8, n.pos[2] - 300.0)
            hidden.add(int(i))
    if not adds:
        return bytes(d), [P[i] for i in sorted(hidden)], []
    B = mdb.BASE
    if trees:
        tmpl_block = bytes(d[trees[0][0].off:trees[0][0].off + 264])
    else:
        # a map without SpeedTree trees (our new maps, towns): the node pattern from the valley model of the game;
        # every field that points somewhere is rewritten below, the rest is the same for every tree
        vm = mdb.Model(res().get('l08_mod', T_MDB))
        t0 = next(n for n in vm.nodes if n.tname == 'speedtree')
        tmpl_block = bytes(vm.d[t0.off:t0.off + 264])
    root = m.root
    tex = bytes(d[m.off_tex:m.off_tex + m.tex_size])
    out = bytearray(d[:m.off_tex])
    num = max(n.number for n in m.nodes) + 1
    rels = []
    for k, (spt, p, yaw) in enumerate(adds):
        blk = bytearray(tmpl_block)
        r = len(out) - B
        struct.pack_into('<I', blk, 28, num + k)
        name = f'drzewo_dodane_{k:04d}'.encode()
        blk[32:96] = name + b'\0' + b'\xdc' * (63 - len(name))       # NUL, then the 0xdc filler like the game
        struct.pack_into('<I', blk, 100, root.off - B)
        struct.pack_into('<3I', blk, 104, r + 204, 0, 0)
        struct.pack_into('<3I', blk, 116, r + 204, 2, 2)
        struct.pack_into('<3I', blk, 128, r + 228, 9, 9)
        sb = spt.encode('latin1')[:31]
        blk[164:196] = sb + b'\0' + b'\xdc' * (31 - len(sb))
        q = (0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2))
        x, y, z = p - OFF
        struct.pack_into('<9f', blk, 228, 0.0, x, y, z, 0.0, *q)
        out += blk
        rels.append(r)
    coff, ccnt = m.arr(root.off + 104)
    children = bytes(d[coff:coff + 4 * ccnt]) + b''.join(struct.pack('<I', r) for r in rels)
    arr_rel = len(out) - B
    out += children
    struct.pack_into('<3I', out, root.off + 104, arr_rel, ccnt + len(rels), ccnt + len(rels))
    tex_rel = len(out) - B
    out += tex
    struct.pack_into('<I', out, 16, tex_rel + len(tex) + 12)
    struct.pack_into('<2I', out, 24, tex_rel, len(tex))
    chk = mdb.Model(bytes(out))                     # must read back with the new trees where we put them
    got = [n for n, s in tree_nodes(chk) if n.name.startswith('drzewo_dodane_')]
    assert len(got) == len(adds), 'nowe drzewa nie odczytały się z modelu'
    return bytes(out), [P[i] for i in sorted(hidden)], [p for _, p, _ in adds]


# ------------------------------------------------------------------ navigation
def nav_close(V, F, room, f1, f2, pts, max_area=20.0):
    """close the small nav holes containing the given points (where removed trees stood)"""
    closed = 0
    for loop, area, owner in navmesh.holes(V.tolist(), F):
        if area > max_area:
            continue
        P = V[loop]
        if not any(abs(P[:, 2].mean() - p[2]) < 2.5 and _in_simple_poly(p, P) for p in pts):
            continue
        poly = loop[::-1]
        tris = navmesh.ear_clip([V[v][:2] for v in poly])
        if not tris:
            continue
        for t in tris:
            F.append((poly[t[0]], poly[t[1]], poly[t[2]]))
            room.append(room[owner]); f1.append(1); f2.append(1)
        closed += 1
    return closed


def nav_cut(V, F, room, f1, f2, p, rad, sides=8):
    """cut an octagonal hole of radius rad around world point p: the faces near it are re-triangulated (Delaunay,
    their outline and the octagon forced in) without the triangles inside the octagon. -> (V, F...) changed"""
    T = V[np.array(F)]
    reach = rad + 1.5
    lo, hi = T[:, :, :2].min(axis=1), T[:, :, :2].max(axis=1)
    near = np.where((lo[:, 0] - reach <= p[0]) & (hi[:, 0] + reach >= p[0]) & (lo[:, 1] - reach <= p[1])
                    & (hi[:, 1] + reach >= p[1]) & (np.abs(T[:, :, 2].mean(axis=1) - p[2]) < 6.0))[0]
    if not len(near):
        return V, False

    def dist2d(t):
        """XY distance from p to triangle t (0 inside); works for big faces too (coarse nav of new maps)"""
        if nav_edit._covers(np.array([p[0], p[1], 0.0]), np.array([[[*v[:2], 0.0] for v in t]]), 1.0):
            return 0.0
        best = 1e9
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ab = b[:2] - a[:2]
            s = np.clip(np.dot(p[:2] - a[:2], ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
            best = min(best, float(np.hypot(*(a[:2] + s * ab - p[:2]))))
        return best
    # faces touching the disc rad + 1.5 around the trunk
    reg = [int(i) for i in near if dist2d(T[i]) < reach]
    if not reg:
        return V, False
    regT = T[reg]
    ring = []
    for a in np.linspace(0, 2 * np.pi, sides, endpoint=False):
        q = np.array([p[0] + rad * math.cos(a), p[1] + rad * math.sin(a), p[2]])
        hit = [k for k in range(len(regT)) if nav_edit._covers(q, regT[[k]], 3.0)]
        if not hit:
            return V, False                       # the octagon would stick out of the region: leave it
        a_, b_, c_ = regT[hit[0]]
        den = (b_[1] - c_[1]) * (a_[0] - c_[0]) + (c_[0] - b_[0]) * (a_[1] - c_[1])
        l1 = ((b_[1] - c_[1]) * (q[0] - c_[0]) + (c_[0] - b_[0]) * (q[1] - c_[1])) / den
        l2 = ((c_[1] - a_[1]) * (q[0] - c_[0]) + (a_[0] - c_[0]) * (q[1] - c_[1])) / den
        q[2] = l1 * a_[2] + l2 * b_[2] + (1 - l1 - l2) * c_[2]
        ring.append(q)
    rv = sorted({v for i in reg for v in F[i]})
    edges = {}
    for i in reg:
        f = F[i]
        for k in range(3):
            e = (min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3]))
            edges[e] = edges.get(e, 0) + 1
    outline = [e for e, cnt in edges.items() if cnt == 1]
    pts = [V[v] for v in rv] + ring
    idx = {v: k for k, v in enumerate(rv)}
    n0 = len(rv)
    cons = [(idx[a], idx[b]) for a, b in outline] + [(n0 + k, n0 + (k + 1) % sides) for k in range(sides)]
    tris, _ = navmesh.constrain([q[:2] for q in pts], navmesh.delaunay_np(pts), cons)
    oct_poly = np.array(ring)
    new = []
    for t in tris:
        cc = np.mean([pts[k] for k in t], axis=0)
        if _in_simple_poly(cc, oct_poly):
            continue
        hit = [k for k in range(len(regT)) if nav_edit._covers(np.array([cc[0], cc[1], p[2]]), regT[[k]], 3.0)]
        if not hit:
            continue                              # outside the old faces (Delaunay hull)
        new.append((t, reg[hit[0]]))
    if not new:
        return V, False
    base = len(V)
    V = np.vstack([V, np.array(ring)])
    gl = lambda k: rv[k] if k < n0 else base + k - n0
    keep = sorted(set(range(len(F))) - set(reg))
    oldF, oldR, old1, old2 = F[:], room[:], f1[:], f2[:]
    F[:] = [oldF[i] for i in keep]
    room[:] = [oldR[i] for i in keep]
    f1[:] = [old1[i] for i in keep]
    f2[:] = [old2[i] for i in keep]
    for t, src in new:
        F.append((gl(t[0]), gl(t[1]), gl(t[2])))
        room.append(oldR[src]); f1.append(old1[src]); f2.append(old2[src])
    return V, True


def apply_nav(wob_bytes, removed, added, polys=()):
    """removed: world points of hidden trees, added: [(world point, radius[, sides])], polys: [(template, world
    polygon (k,2), z)] = footprints of buildings from the game (budynki_gry/nawigacja.py) -> (new wob bytes, notes)"""
    w = wobmod.Wob(wob_bytes)
    V = np.array(w.nav_v, dtype=np.float64)
    F = [tuple(f[:3]) for f in w.nav_f]
    room, f1, f2 = [f[3] for f in w.nav_f], [f[4] for f in w.nav_f], list(w.flags)
    closed = nav_close(V, F, room, f1, f2, removed) if removed else 0
    cut = 0
    for p, rad, *sides in added:                  # (point, radius[, sides]): round placeables use 32 sides
        V, ok = nav_cut(V, F, room, f1, f2, p, rad, *sides)
        cut += ok
    pcut = 0
    if polys:
        from budynki_gry.nav_obrys import nav_cut_poly
        for _, P, z in polys:
            V, ok = nav_cut_poly(V, F, room, f1, f2, P, z)
            pcut += ok
    nav_v, nav_f, adj, flags, table, rooms, notes = nav_edit.nav_from_mesh(V, F, room, f1, f2, w.rooms,
                                                                           keep_steep=True)
    w.nav_v, w.nav_f, w.adj, w.flags, w.table, w.rooms = nav_v, nav_f, adj, flags, table, rooms
    w.write_navtail()
    return w.write(), [f'nawigacja: załatane dziury po usuniętych drzewach {closed}, wycięte pod nowymi {cut} / '
                       f'{len(added)}'] + ([f'obrysy budynków wycięte {pcut} / {len(polys)}'] if polys else []) + notes


# ------------------------------------------------------------------ adventure
def djinni_titles():
    """titles of all visible top-level windows of running D'jinni processes (it can have an extra untitled
    window that Windows reports as the main one, so the process' 'main window title' is not enough)"""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    titles = []

    def proc_name(pid):
        h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ''
        buf = ctypes.create_unicode_buffer(520)
        n = wintypes.DWORD(520)
        ok = k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        k.CloseHandle(h)
        return os.path.basename(buf.value).lower() if ok else ''

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if proc_name(pid.value).startswith('djinni'):
                buf = ctypes.create_unicode_buffer(512)
                u.GetWindowTextW(hwnd, buf, 512)
                titles.append(buf.value)
        return True
    u.EnumWindows(cb, 0)
    return titles


def djinni_busy():
    """title of the D'jinni window if a module is open, else None"""
    for t in djinni_titles():
        if "d'jinni" in t.lower() and 'no module' not in t.lower():
            return t
    return None


def sha(b):
    return hashlib.sha1(b).hexdigest()


def zastosuj(adv=ADV):
    busy = djinni_busy()
    if busy:
        raise SystemExit(f'D\'jinni ma otwarty moduł („{busy}”): zapisz go, zamknij (Close Module) i uruchom jeszcze raz')
    hdr, resl = gff.read_erf(adv)
    rmap = {(n.lower(), t): k for k, (n, t, d) in enumerate(resl)}
    resl = install_templates(resl)
    rmap = {(n.lower(), t): k for k, (n, t, d) in enumerate(resl)}
    report = [f'szablony znaczników: {len(REMOVE) + len(species())} (drz_*)']
    os.makedirs(STATE, exist_ok=True)
    areas = [n for n, t, d in resl if t == T_GIT]
    for area in areas:
        git_ft, git_ver, git = gff.read(resl[rmap[(area.lower(), T_GIT)]][2])
        mk = markers(git)
        from budynki_gry.nawigacja import budynki, drzwi
        bud = budynki(git)                        # budynki z gry (szablony zb_*): obrysy podstaw -> dziury w nav
        dd = drzwi(git, area)                     # ... i ich drzwi z gry na liście drzwi (jak w grze)
        if any(dd):
            k = rmap[(area.lower(), T_GIT)]
            resl[k] = (resl[k][0], T_GIT, gff.write(git, git_ft, git_ver))
            report.append(f'{area}: drzwi budynków z gry: dodane {dd[0]}, przesunięte {dd[1]}, usunięte {dd[2]}')
        if (area.lower(), T_ARE) not in rmap:
            continue
        are_ft, are_ver, are = gff.read(resl[rmap[(area.lower(), T_ARE)]][2])
        ts = str(are['Tileset']).lower()
        sdir = os.path.join(STATE, ts)
        state_f = os.path.join(sdir, 'stan.json')
        if not mk and not bud and not os.path.exists(state_f):
            continue
        if (ts, T_MDB) not in rmap:
            if not mk and not bud:
                continue
            ts, resl = make_copy(adv, hdr, resl, area, ts, report)
            rmap = {(n.lower(), t): k for k, (n, t, d) in enumerate(resl)}
            sdir = os.path.join(STATE, ts)
            state_f = os.path.join(sdir, 'stan.json')
        os.makedirs(sdir, exist_ok=True)
        st = json.load(open(state_f)) if os.path.exists(state_f) else {}
        cur_mdb = resl[rmap[(ts, T_MDB)]][2]
        loose_wob = os.path.join(GAME, 'Data', 'Meshes', ts + '.wob')
        cur_wob = open(loose_wob, 'rb').read() if os.path.exists(loose_wob) else resl[rmap[(ts, T_WOB)]][2]
        for kind, cur in (('mdb', cur_mdb), ('wob', cur_wob)):
            bf = os.path.join(sdir, f'baza.{kind}')
            if not os.path.exists(bf) or st.get(kind) != sha(cur):
                open(bf, 'wb').write(cur)         # changed by something else (or first run): new base
                report.append(f'{area}: nowa baza {kind} (model zmieniony poza narzędziem albo pierwszy raz)')
        base_mdb = open(os.path.join(sdir, 'baza.mdb'), 'rb').read()
        base_wob = open(os.path.join(sdir, 'baza.wob'), 'rb').read()
        hide = [(m_['p'], m_['r']) for m_ in mk if m_['kind'] == 'usun']
        adds = [(m_['spt'], m_['p'], m_['yaw']) for m_ in mk if m_['kind'] == 'dodaj']
        unknown = sorted({s for s, _, _ in adds if not res().has(s, 2079)})
        if unknown:
            report.append(f'{area}: nieznane gatunki pominięte: {", ".join(unknown)}')
            adds = [a for a in adds if a[0] not in unknown]
        try:                                      # one map failing must not stop the others
            new_mdb, hidden, added = apply_model(base_mdb, hide, adds)
            new_wob, notes = apply_nav(base_wob, hidden, [(p, trunk_radius(s)) for s, p, _ in adds
                                                          if trunk_radius(s) > 0], bud)
        except (Exception, SystemExit) as ex:
            report.append(f'{area} ({ts}): BŁĄD, mapa bez zmian: {ex}')
            continue
        resl[rmap[(ts, T_MDB)]] = (resl[rmap[(ts, T_MDB)]][0], T_MDB, new_mdb)
        if (ts, T_WOB) in rmap:
            resl[rmap[(ts, T_WOB)]] = (resl[rmap[(ts, T_WOB)]][0], T_WOB, new_wob)
        open(loose_wob, 'wb').write(new_wob)
        json.dump({'mdb': sha(new_mdb), 'wob': sha(new_wob), 'area': area}, open(state_f, 'w'))
        report.append(f'{area} ({ts}): budynków z gry {len({(r, round(z, 2)) for r, _, z in bud})}, znaczników {len(mk)} -> nowe drzewa {len(added)}, schowane {len(hidden)}; '
                      + '; '.join(notes))
    os.makedirs(BACKUP, exist_ok=True)
    pre = os.path.splitext(os.path.basename(adv))[0] + '_drzewa_kopia_'
    bak = os.path.join(BACKUP, pre + time.strftime('%Y%m%d_%H%M%S.adv'))
    shutil.copyfile(adv, bak)
    # the adventure is ~400 MB: keep only the 3 newest backups made by this tool (other backups are not touched)
    old = sorted((f for f in os.listdir(BACKUP) if f.startswith(pre) and f.endswith('.adv')),
                 key=lambda f: os.path.getmtime(os.path.join(BACKUP, f)))
    for f in old[:-3]:
        os.remove(os.path.join(BACKUP, f))
    gff.write_erf(adv + '.tmp', hdr, resl)
    os.replace(adv + '.tmp', adv)
    report.append(f'zapisano {adv} (kopia {bak})')
    return report


def make_copy(adv, hdr, resl, area, ts, report):
    """official tileset -> zw_ copy embedded in the adventure and set on the area (like the Blender add-on)"""
    import area_patch, area_embed
    new = ('zw_' + ts.replace('_mod', ''))[:15]
    e = area_patch.open_area(ts)
    files, _ = e.build(new)
    tmp_in, tmp_out = adv + '.kopia_in', adv + '.kopia_out'
    gff.write_erf(tmp_in, hdr, resl)
    area_embed.embed(tmp_in, tmp_out, files, new, area)
    _, resl = gff.read_erf(tmp_out)
    os.remove(tmp_in)
    os.remove(tmp_out)
    report.append(f'{area}: model {ts} z gry -> kopia {new} w przygodzie')
    return new, resl


if __name__ == '__main__':
    a = sys.argv[1:] or ['zastosuj']
    try:
        if a[0] == 'zastosuj':
            print('\n'.join(zastosuj(a[1] if len(a) > 1 else ADV)))
        elif a[0] == 'szablony':
            adv = a[1] if len(a) > 1 else ADV
            if djinni_busy():
                raise SystemExit('D\'jinni ma otwarty moduł — zamknij go (Close Module)')
            h, r = gff.read_erf(adv)
            gff.write_erf(adv + '.tmp', h, install_templates(r))
            os.replace(adv + '.tmp', adv)
            print('szablony znaczników zainstalowane')
        elif a[0] == 'gatunki':
            for ref, s in species():
                print(f'{ref:16} {s}')
        elif a[0] == 'katalog':
            import collections
            kat = katalog()
            for (p, n), c in collections.Counter((t['rodzina'], t['nazwa']) for t in kat).items():
                print(f'{p:14} {n:32} {c}')
            print(f'razem {len(kat)} gatunków -> {CATALOG}')
    except SystemExit as ex:
        print('BŁĄD:', ex)
        sys.exit(1)
