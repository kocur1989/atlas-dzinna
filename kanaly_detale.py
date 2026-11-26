# -*- coding: utf-8 -*-
r"""Kanały, krok 3: zestaw detali z modelu kanałów gry (gl04) — czytany z plików gry testera przy budowie
(nic z gry nie jest rozdawane razem z kreatorem; KANALY_PLAN.md).

Kawałki: spójne części węzłów gl04 o danej teksturze, w układzie świata gl04, każdy z ramką ściany, przy której wisi
(najbliższa pionowa ściana kolizji gl04 -> normalna do wnętrza kanału). Rodzaje:
  pajeczyny  arc_syfy_01..05, arc_syfciemny(_01) — zwisy pajęczyn i lin (TRSP, lista 15, lightmapa)
  rzygacz    arc_paszcza (głowa w ścianie) + struga woda_rzygacz(b) (shader dadd_al_mul_alp) + piana fx_piana
  okno       krata1 (krata w oknie pod sklepieniem) + jasne ściany okna L04_swietliki + smuga promyk_kanaly
  odblaski   caustic (shader caustic: odblaski wody na ścianach)
Wstawianie: kawałek przenoszony z ramki gl04 do ramki (punkt, normalna ściany) w naszym kanale, łączony z innymi
kawałkami tego samego materiału w jeden węzeł (szkielet modelu ma najwyżej 100 węzłów).
usage: kanaly_detale.py [--podglad katalog]   (lista kawałków + rzuty z boku)"""
import argparse, math, os, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')

T_MDB, T_WOB = 2070, 2107
SWIAT = np.array([1500.0, 1500.0, 0.0])          # przesunięcie świat - model gl04 (pomiar: walkmesh mdb vs .wob)
PAJECZYNY = ('arc_syfy_01', 'arc_syfy_02', 'arc_syfy_03', 'arc_syfy_04', 'arc_syfy_05', 'arc_syfciemny_01',
             'arc_syfciemny')
_CACHE = {}
# tolerancja sklejania części w jeden kawałek (m): głowa rzygacza z kilku brył, krata z prętów, smuga z kilku płatów
TOL = {'arc_paszcza': 0.3, 'promyk_kanaly': 0.3, 'krata1': 0.25, 'krata03': 0.25, 'woda_rzygacz': 0.2,
       'woda_rzygaczb': 0.2, 'caustic': 0.05, 'arc_murjasny_01': 0.1, 'L04_swietliki': 0.1}


def _quat_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def model():
    if 'm' not in _CACHE:
        import mdb
        from w1res import ResIndex
        r = ResIndex()
        d = r.get('gl04', T_MDB)
        _CACHE['m'] = mdb.Model(d)
        _CACHE['d'] = d
        _CACHE['wob'] = r.get('gl04', T_WOB)
    return _CACHE['m'], _CACHE['d']


def _swiat(n):
    """macierz 3x3 i przesunięcie węzła w układzie modelu (łańcuch rodziców)"""
    R, t = np.eye(3), np.zeros(3)
    ch = []
    while n is not None:
        ch.append(n)
        n = n.parent
    for q in reversed(ch):
        Rq = _quat_mat(q.rot)
        t = t + R @ np.asarray(q.pos, np.float64)
        R = R @ Rq
    return R, t


def _arr(d, off_cnt, k):
    off, cnt = off_cnt
    if not cnt:
        return np.zeros((0, k))
    return np.frombuffer(d, np.float32, cnt * k, off).reshape(cnt, k).astype(np.float64)


def _skladowe(F, nv):
    par = np.arange(nv)

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b, c in F:
        for u, v in ((a, b), (b, c)):
            ru, rv = f(u), f(v)
            if ru != rv:
                par[ru] = rv
    return np.array([f(i) for i in range(nv)])


def _sklej(V, F, comp, tol):
    """łączy części, których prostokąty otaczające (powiększone o tol) zachodzą na siebie"""
    ids = np.unique(comp[F[:, 0]])
    lo = {c: V[np.unique(F[comp[F[:, 0]] == c])].min(0) - tol for c in ids}
    hi = {c: V[np.unique(F[comp[F[:, 0]] == c])].max(0) + tol for c in ids}
    par = {c: c for c in ids}

    def f(a):
        while par[a] != a:
            a = par[a]
        return a
    L = np.array([lo[c] for c in ids])
    H = np.array([hi[c] for c in ids])
    for i, c in enumerate(ids):
        nak = np.where((L[:, 0] <= H[i, 0]) & (H[:, 0] >= L[i, 0]) & (L[:, 1] <= H[i, 1]) & (H[:, 1] >= L[i, 1]) &
                       (L[:, 2] <= H[i, 2]) & (H[:, 2] >= L[i, 2]))[0]
        for j in nak:
            ra, rb = f(c), f(ids[j])
            if ra != rb:
                par[ra] = rb
    m = {c: f(c) for c in ids}
    return np.array([m.get(c, c) for c in comp])


def _sciany_gl04():
    """pionowe trójkąty kolizji gl04 (środki, normalne) — do ramki kawałków wiszących na ścianie"""
    if 'sc' not in _CACHE:
        import wob
        model()
        w = wob.Wob(_CACHE['wob'])
        V = np.array(w.col_v, np.float64) - SWIAT          # .wob jest w układzie świata, model w swoim
        F = np.array([f[:3] for f in w.col_f], np.int64)
        P = V[F]
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        L = np.linalg.norm(n, axis=1)
        ok = L > 1e-6
        n = n[ok] / L[ok, None]
        c = P[ok].mean(1)
        pion = np.abs(n[:, 2]) < 0.3
        _CACHE['sc'] = (c[pion], n[pion])
    return _CACHE['sc']


def kawalki(tekstury=None, wezly=None, tol=None):
    """-> lista kawałków {'tex', 'wezel', 'V', 'N', 'UV1', 'UV0', 'F', 'shader', 'tekstury', 'fourcc', 'lista',
    'srodek', 'bbox'} w układzie świata modelu gl04"""
    m, d = model()
    out = []
    for n in m.nodes:
        if not (n.mesh and n.mesh.get('kind') == 'trimesh' and n.mesh['verts'][1]):
            continue
        t = m.diffuse_name(n)
        uv_z0 = False
        if not t and n.mesh['textures'][0] and not n.mesh['textures'][1] and not m.tex_strings(n):
            t, uv_z0 = n.mesh['textures'][0], True       # węzeł bez lightmapy (krata1): tekstura w slocie 0 na uv0
        if tekstury and t not in tekstury and not (wezly and n.name in wezly):
            continue
        if not tekstury and wezly and n.name not in wezly:
            continue
        R, tr = _swiat(n)
        V = _arr(d, n.mesh['verts'], 3) @ R.T + tr
        N = None                                         # normalne liczone z trójkątów (część węzłów gl04 ma je
                                                         # zapisane inaczej niż float3)
        UV0 = _arr(d, n.mesh['uv0'], 2)
        UV1 = _arr(d, n.mesh['uv1'], 2)
        F = np.array(m.faces(n), np.int64)
        if not len(F):
            continue
        b = n.off + 164
        rec = {'tex': t, 'wezel': n.name, 'shader': [s for s in m.tex_strings(n)],
               'tekstury': list(n.mesh['textures']), 'fourcc': bytes(d[b + 424:b + 428]),
               'lista': struct.unpack_from('<I', d, b + 416)[0], 'lightmap': m.lightmap_name(n)}
        V = np.nan_to_num(V)
        cr = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        N = np.zeros_like(V)
        for kk in range(3):
            np.add.at(N, F[:, kk], cr)
        dl = np.linalg.norm(N, axis=1, keepdims=True)
        N = np.where(dl > 1e-12, N / np.maximum(dl, 1e-12), np.array([0.0, 0.0, 1.0]))
        _, wid = np.unique(np.round(V * 100).astype(np.int64), axis=0, return_inverse=True)
        wid = wid.ravel()
        cw = _skladowe(wid[F], wid.max() + 1)          # spójność po położeniu (szwy UV rozdzielają wierzchołki)
        comp = cw[wid]
        comp = _sklej(V, F, comp, tol.get(t, tol.get(n.name, 0.05)) if tol else 0.05)
        for c in np.unique(comp[F[:, 0]]):
            fi = F[comp[F[:, 0]] == c]
            used = np.unique(fi)
            remap = -np.ones(len(V), np.int64)
            remap[used] = np.arange(len(used))
            k = dict(rec)
            k.update(V=V[used], N=N[used] if len(N) == len(V) else np.tile([0, 0, 1.0], (len(used), 1)),
                     UV0=UV0[used] if len(UV0) == len(V) else np.zeros((len(used), 2)),
                     UV1=UV1[used] if len(UV1) == len(V) else np.zeros((len(used), 2)), F=remap[fi])
            if uv_z0:
                k['UV1'] = k['UV0']
            k['srodek'] = k['V'].mean(0)
            k['bbox'] = np.ptp(k['V'], 0)
            out.append(k)
    return out


def ramka(k, zasieg=4.0):
    """ramka kawałka przy ścianie gl04: (punkt na ścianie pod środkiem kawałka, normalna ściany do wnętrza)"""
    c, n = _sciany_gl04()
    s = k['srodek']
    dd = np.linalg.norm((c - s)[:, :2], axis=1) + 0.3 * np.abs(c[:, 2] - s[2])
    i = int(np.argmin(dd))
    nn = n[i].copy()
    nn[2] = 0
    nn /= max(np.linalg.norm(nn), 1e-9)
    if (s - c[i])[:2] @ nn[:2] < 0:                  # normalna w stronę kawałka (do wnętrza kanału)
        nn = -nn
    odl = float((s - c[i]) @ nn)
    p = s - odl * nn                                  # rzut środka na płaszczyznę ściany
    return p, nn, odl


def przenies(k, p0, n0, p1, n1, dz=0.0):
    """kawałek z ramki (p0, n0) do ramki (p1, n1) (obrót wokół pionu + przesunięcie; z bez zmian + dz)"""
    a0 = math.atan2(n0[1], n0[0])
    a1 = math.atan2(n1[1], n1[0])
    a = a1 - a0
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])
    V = (k['V'] - p0) @ R.T + np.array([p1[0], p1[1], p0[2] + dz])
    N = k['N'] @ R.T
    return V, N


def _nav_gl04():
    if 'nav' not in _CACHE:
        import wob
        model()
        _CACHE['nav'] = np.array(wob.Wob(_CACHE['wob']).nav_v, np.float64) - SWIAT
    return _CACHE['nav']


def _ramka_plaska(k):
    """ramka płaskiego kawałka (okno): normalna = oś najmniejszej rozpiętości w poziomie, zwrot ku stronie z podłogą
    nawigacji; punkt = środek przedniej krawędzi (od strony wnętrza) na wysokości dołu kawałka"""
    V = k['V']
    xy = V[:, :2] - V[:, :2].mean(0)
    w, vec = np.linalg.eigh(xy.T @ xy)
    n = np.array([vec[0, 0], vec[1, 0], 0.0])
    nav = _nav_gl04()
    c = V.mean(0)
    blisko = nav[np.linalg.norm(nav[:, :2] - c[:2], axis=1) < 7.0]
    if len(blisko) and ((blisko[:, :2] - c[:2]) @ n[:2]).mean() < 0:
        n = -n
    przod = float(((V - c) @ n).max())
    p = c + przod * n
    p[2] = V[:, 2].min()
    return p, n


def zestaw():
    """kawałki gl04 pogrupowane w zestawy: okna (ramka + kraty + smugi), rzygacze (głowa + strugi + piana),
    pajęczyny (pojedynczo); każdy z ramką (p0, n0) do przeniesienia na naszą ścianę"""
    if 'zestaw' in _CACHE:
        return _CACHE['zestaw']
    ks = kawalki(tekstury=set(PAJECZYNY) | {'arc_paszcza', 'woda_rzygacz', 'woda_rzygaczb', 'fx_piana',
                                           'promyk_kanaly', 'arc_murjasny_01'},
                 wezly={'krata1', 'krata03'}, tol=TOL)
    po = {}
    for k in ks:
        klucz = k['tex'] or k['wezel']
        if k['wezel'] in ('krata1', 'krata03'):
            klucz = 'krata'
        po.setdefault(klucz, []).append(k)
    okna = []
    for k in po.get('arc_murjasny_01', []):
        if k['V'][:, 2].min() < 4.0:
            continue
        p, n = _ramka_plaska(k)
        okna.append({'p0': p, 'n0': n, 'kraty': [], 'promyki': []})
    for k in po.get('krata', []):
        c = k['V'].mean(0)
        o = min(okna, key=lambda q: np.linalg.norm(q['p0'][:2] - c[:2]), default=None)
        if o is not None and np.linalg.norm(o['p0'][:2] - c[:2]) < 2.5:
            o['kraty'].append(k)
    for k in po.get('promyk_kanaly', []):
        V = k['V']
        gora = V[V[:, 2] >= V[:, 2].max() - 1.0].mean(0)
        o = min(okna, key=lambda q: np.linalg.norm(q['p0'] - gora), default=None)
        if o is not None and np.linalg.norm(o['p0'][:2] - gora[:2]) < 5.0:
            o['promyki'].append(k)
    rzyg = []
    for k in po.get('arc_paszcza', []):
        c = k['srodek']
        if any(np.linalg.norm(r['glowa'][0]['srodek'] - c) < 1.0 for r in rzyg):
            next(r for r in rzyg if np.linalg.norm(r['glowa'][0]['srodek'] - c) < 1.0)['glowa'].append(k)
            continue
        p, n, _ = ramka(k)
        p = p.copy()
        p[2] = 0.0
        rzyg.append({'p0': p, 'n0': n, 'glowa': [k], 'woda': []})
    for t in ('woda_rzygacz', 'woda_rzygaczb', 'fx_piana'):
        for k in po.get(t, []):
            c = k['srodek']
            r = min(rzyg, key=lambda q: np.linalg.norm(q['p0'][:2] - c[:2]), default=None)
            if r is not None and np.linalg.norm(r['p0'][:2] - c[:2]) < 6.0:
                r['woda'].append(k)
    paj = []
    nav = _nav_gl04()
    for t in PAJECZYNY:
        for k in po.get(t, []):
            p, n, odl = ramka(k)
            if odl > 3.0:
                continue
            p = p.copy()
            p[2] = 0.0
            dol = k['V'][:, 2].min() < 2.5
            dz = 0.0
            if dol:                                      # dolne: wysokość od podłogi gl04 pod nimi (chodnik ~1,0)
                q = p[:2] + n[:2] * 0.8
                bl = nav[np.linalg.norm(nav[:, :2] - q, axis=1) < 1.0]
                if not len(bl) or not (0.6 < np.median(bl[:, 2]) < 1.3):
                    continue
                dz = 0.8 - float(np.median(bl[:, 2]))
            paj.append({'p0': p, 'n0': n, 'k': k, 'dol': dol, 'dz': dz})
    # kraty i smugi z własną ramką (test 2026-11-24: ramka okna liczona po nawigacji gl04 bywała odwrócona, bo za
    # ścianą okna jest inny korytarz -> krata i smuga lądowały w skale, widać je było tylko w odbiciu wody)
    kraty = []
    for k in po.get('krata', []):
        V = k['V']
        xy = V[:, :2] - V[:, :2].mean(0)
        w, vec = np.linalg.eigh(xy.T @ xy)
        n = np.array([vec[0, 0], vec[1, 0], 0.0])
        c = V.mean(0)
        kraty.append({'k': k, 'p0': np.array([c[0], c[1], V[:, 2].min()]), 'n0': n})
    smugi = []
    for k in po.get('promyk_kanaly', []):
        V = k['V']
        gora = V[V[:, 2] >= V[:, 2].max() - 1.0].mean(0)
        dol = V[V[:, 2] <= V[:, 2].min() + 1.0].mean(0)
        d = (dol - gora)[:2]
        if np.linalg.norm(d) < 0.5:
            continue
        smugi.append({'k': k, 'p0': gora, 'n0': np.array([d[0], d[1], 0.0]) / np.linalg.norm(d)})
    _CACHE['zestaw'] = {'okna': okna, 'rzygacze': rzyg, 'pajeczyny': paj, 'kraty': kraty, 'smugi': smugi}
    return _CACHE['zestaw']


def skaluj_wzdluz(k, p0, n0, s):
    """kawałek rozciągnięty / skrócony wzdłuż poziomej normalnej n0 od p0 (smuga do szerokości korytarza)"""
    k2 = dict(k)
    a = (k['V'] - p0)[:, :2] @ n0[:2]
    k2['V'] = k['V'] + ((s - 1.0) * a)[:, None] * np.array([n0[0], n0[1], 0.0])[None, :]
    return k2


def klucz_materialu(k):
    return (k['tex'], k['wezel'] if k['wezel'] in ('krata1', 'krata03') else '', tuple(k['shader']), k['fourcc'],
            k['lista'])


class Zbior:
    """kawałki tego samego materiału zebrane w jeden węzeł (Mesh)"""
    def __init__(s, wzor):
        s.wzor = wzor
        s.V, s.N, s.UV1, s.F = [], [], [], []
        s.n = 0

    def dodaj(s, V, N, k):
        s.V.append(V)
        s.N.append(N)
        s.UV1.append(k['UV1'])
        s.F.append(k['F'] + s.n)
        s.n += len(V)

    def mesh(s, nazwa, ts):
        from mdb_write import Mesh
        k = s.wzor
        V = np.concatenate(s.V)
        N = np.concatenate(s.N)
        F = np.concatenate(s.F)
        lo, hi = V[:, :2].min(0), V[:, :2].max(0)
        uv0 = 0.01 + 0.98 * (V[:, :2] - lo) / max(1e-6, float((hi - lo).max()))
        m = Mesh(nazwa, V, N, uv0, np.concatenate(s.UV1), F, diffuse=k['tex'], lightmap=f'{ts}_lm')
        sh = [x for x in k['shader'] if x]
        if sh:                                         # węzeł z shaderem (smuga, struga, odblaski)
            m.shader = sh
            m.shader_textures = tuple(t for t in k['tekstury'] if t) or ('_shader_', k['tex'])
            m.lightmap = ''
            m.plane = (0.0, 0.0, -1.0, 0.0)
            m.plane_flag = 0
            m.fourcc = k['fourcc']
            m.render_list = k['lista']
        else:
            m.fourcc = k['fourcc']
            m.render_list = k['lista']
            m.transparency_hint = 0
        return m


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--podglad')
    a = ap.parse_args()
    import collections
    ks = kawalki(tekstury=set(PAJECZYNY) | {'arc_paszcza', 'woda_rzygacz', 'woda_rzygaczb', 'fx_piana',
                                           'promyk_kanaly', 'caustic', 'arc_murjasny_01'},
                 wezly={'krata1', 'krata03', 'L04_swietliki'}, tol=TOL)
    c = collections.Counter((k['tex'] or k['wezel']) for k in ks)
    print(c)
    for t in c:
        l = [k for k in ks if (k['tex'] or k['wezel']) == t]
        sz = np.array([k['bbox'] for k in l])
        print(f'{t:18s} {len(l):4d} kawałków, rozmiar med {np.median(sz, 0).round(2).tolist()}, '
              f'z środka {np.quantile([k["srodek"][2] for k in l], [0, .5, 1]).round(1).tolist()}, '
              f'wierzch. {[len(k["V"]) for k in l[:6]]}')
