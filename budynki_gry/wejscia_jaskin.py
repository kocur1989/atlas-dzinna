# -*- coding: utf-8 -*-
r"""Wejścia do jaskiń z obszarów gry -> szablony obiektów zb_wjNNN, jak budynki z eksport.py (2026-11-23).

W grze wejście do jaskini nie jest obiektem: skalny łuk z otworem to fragment siatki terenu (węzły texpaint, np.
`wejscie_skaly` w gl09, `wejscie_02` + głazy `kloc_*` w gl12), a w otworze stoją niewidoczne drzwi tilesetu
(door_gl09_073: tylko kolizja i klik) z LinkedTo do waypointu w jaskini g31. Tu ten fragment staje się obiektem:
  - węzły texpaint -> zwykłe siatki: każdy trójkąt dostaje teksturę warstwy, która w nim przeważa (wagi wierzchołków
    wygładzone po sąsiadach, żeby granice nie szły w trójkąty); trójkąty bez żadnej warstwy (wnętrze otworu, w grze
    czarne) -> fx_czarna4x4; uv = uv tekstury terenu x UV_SKALA
  - tekstury warstw trn_* mają w alfie wagę mieszania (0-80): na zwykłej siatce byłyby prawie niewidoczne, więc
    obiekt dostaje własne nieprzezroczyste kopie zj_<nazwa>.dds (osadzane w module, katalog z_gry 'tekstury_wlasne')
  - węzły trimesh (korzenie, pajęczyny, kamienie) jak w eksport.czesci
  - punkt obiektu = próg drzwi (x, y, z drzwi), układ świata obszaru (bez obrotu), jak budynki
  - drzwi gry przypisane jak budynkom (eksport.przypisz_drzwi: obrys.json['drzwi']), nawigacja.drzwi stawia je przy
    obiekcie; obrys.json['jaskinia'] = model jaskini gry za drzwiami (g31), budowa modułu dokłada wtedy obszar jaskini
Wpisy trafiają do budynki_gry\katalog.json (rodzaj 'Wejście do jaskini') i _assety\z_gry\katalog.json, więc wejście
stawia się w kreatorze jak budynek. Krok zasobów 'jaskinie' (po 'eksport', bo katalog.py pisze katalog od nowa).
usage: wejscia_jaskin.py [id ...]"""
import io, json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for p in (EKS, os.path.join(EKS, '_assety'), HERE):
    sys.path.insert(0, p)
import area_patch
import eksport as E
import katalog as K
from obiekt_write import build_wiele
from swiecacy_obiekt import efekt, szablon
from dds_zapis import dds_dxt5
from budynki_z_gry import _obrysy
sys.stdout.reconfigure(encoding='utf-8')

# id -> obszar gry, model drzwi w otworze, promień wycinania wokół drzwi, węzły (regex nazw), opis
WEJSCIA = {
    # wj001 Podgrodzie (gl09 door_gl09_073, `wejscie_skaly`) odrzucone 2026-11-23: łuk jest wtopiony w zbocze — bez
    # terenu za nim wychodzą dziury, z terenem (pre_ter_zejscie_do_Grota) dochodzi pół wzgórza
    'wj002': dict(obszar='gl12', obszar_pl='Stary Dwór', drzwi='door_gl12_004', R=9.0, z=(-3.0, 12.0),
                  wezly=r'^(wejscie|kloc|korzenie|pajeczyny)', nazwa='Wejście do jaskini (skalna kopuła)'),
}
JASKINIA = 'g31'                    # model jaskini gry za drzwiami (wszystkie wejścia gry prowadzą do g31)
UV_SKALA = 2.0                      # uv terenu: jeden powtórzenie tekstury ~7 m -> ~3,5 m
ZIEMIA_NZ, ZIEMIA_DZ, ZIEMIA_R = 0.5, 0.6, 2.5   # płaski trójkąt niżej niż próg + ZIEMIA_DZ i dalej niż ZIEMIA_R od
                                    # drzwi = ziemia obszaru wokół skał: nasz teren ją zastępuje (wisiałaby / przebijała)
PUSTA_WAGA = 0.15                   # trójkąt z mniejszą sumą wag warstw = wnętrze otworu (czarne)
CZARNA = 'fx_czarna4x4'
POMIN_WARSTWY = {'', 'null', 'szablon'}
WERSJA = 1


def _sasiedzi(F, nv):
    from scipy.sparse import coo_matrix
    i = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    j = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    A = coo_matrix((np.ones(len(i)), (i, j)), shape=(nv, nv)).tocsr()
    A.data[:] = 1.0
    return A


def _gladkie_normalne(V, F):
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def tekstura_wlasna(tex, out):
    """trn_* (alfa = waga mieszania) -> nieprzezroczysta kopia zj_<reszta>.dds w folderze obiektu; -> nazwa"""
    import bif_get
    from PIL import Image
    from sciezki import GRA
    nazwa = ('zj_' + tex[4:] if tex.startswith('trn_') else 'zj_' + tex)[:16]
    p = os.path.join(out, nazwa + '.dds')
    if not os.path.exists(p):
        img = np.asarray(Image.open(io.BytesIO(bif_get.get(GRA, tex + '.dds'))).convert('RGBA'), np.float64).copy()
        img[..., 3] = 255
        open(p, 'wb').write(dds_dxt5(img))
    return nazwa


def czesci_wejscia(e, spec, D, out):
    """-> (części [{tekstura, shader_tex, verts, normals, uv, faces}] w świecie, trójkąty świata, tekstury własne)"""
    m = e.m
    rx = re.compile(spec['wezly'], re.IGNORECASE)
    grupy, tris, wlasne = {}, [], set()
    for i in e.mesh_nodes():
        n = m.nodes[i]
        if n.tname == 'aabb' or not rx.search(n.name):
            continue
        W, F = e.world(i), e.faces(i)
        if not len(F):
            continue
        c = W[F].mean(1)
        sel = (np.linalg.norm(c[:, :2] - D[:2], axis=1) <= spec['R']) & \
              (c[:, 2] >= D[2] + spec['z'][0]) & (c[:, 2] <= D[2] + spec['z'][1])
        if sel.mean() < 0.5:                                     # głaz / korzeń w większości poza promieniem: bez
            continue                                             # niego (pół głazu = poszarpane strzępy)
        sel[:] = True                                            # w większości w promieniu: cały węzeł
        T0 = W[F]
        fn = np.cross(T0[:, 1] - T0[:, 0], T0[:, 2] - T0[:, 0])
        nz = np.abs(fn[:, 2]) / np.maximum(np.linalg.norm(fn, axis=1), 1e-12)
        mid = D + np.array([np.cos(spec['_b']), np.sin(spec['_b']), 0.0]) * 1.25
        ziemia = (nz > ZIEMIA_NZ) & (c[:, 2] < D[2] + ZIEMIA_DZ) & (np.linalg.norm(c[:, :2] - mid[:2], axis=1) > ZIEMIA_R)
        sel &= ~ziemia
        if not sel.any():
            continue
        Fs = F[sel]
        N = E.normalne(e, i)
        if N is None:
            N = _gladkie_normalne(W, F)
        if n.mesh['kind'] == 'texpaint':
            uv = np.array(m.uvs(n, 1), np.float64).reshape(-1, 2) * UV_SKALA
            L = [(t.lower(), np.array(w, np.float64)) for t, w in m.texpaint_layers(n)]
            L = [(t, w) for t, w in L if t not in POMIN_WARSTWY]
            Wt = np.stack([w for _, w in L], 1) if L else np.zeros((len(W), 1))
            A = _sasiedzi(F, len(W))
            deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]
            for _ in range(2):                                    # granice warstw bez schodków po trójkątach
                Wt = 0.5 * Wt + 0.5 * (A @ Wt) / deg
            tw = Wt[Fs].sum(1)                                    # (k, warstwy)
            dom = tw.argmax(1)
            pusty = tw.sum(1) / 3 < PUSTA_WAGA
            for k, (t, _) in enumerate(L + [(CZARNA, None)]):
                if t == CZARNA:
                    f = Fs[pusty]
                    tex = CZARNA
                else:
                    f = Fs[(dom == k) & ~pusty]
                    if not len(f):
                        continue
                    tex = tekstura_wlasna(t, out)
                    wlasne.add(tex)
                if len(f):
                    grupy.setdefault(tex, []).append((W, f, uv, N))
        else:
            tex = (m.diffuse_name(n) or '').lower()
            if tex in ('', 'null'):
                continue
            uv = K.uv_tekstury(m, n, len(W))
            if uv is None:
                continue
            grupy.setdefault(tex, []).append((W, Fs, uv, N))
        tris.append(W[Fs])
    parts = []
    for tex, lst in sorted(grupy.items()):
        V, Nn, UV, FF, base = [], [], [], [], 0
        for W, F, uv, N in lst:
            used, inv = np.unique(F.reshape(-1), return_inverse=True)
            V.append(W[used]); Nn.append(N[used]); UV.append(uv[used]); FF.append(inv.reshape(-1, 3) + base)
            base += len(used)
        V, Nn, UV, FF = (np.concatenate(x) for x in (V, Nn, UV, FF))
        parts.append(dict(tekstura=tex, verts=V, normals=Nn, uv=UV, faces=FF))
    return parts, np.concatenate(tris), sorted(wlasne)


def shader(tex, wlasne):
    if tex in wlasne or tex == CZARNA:
        return ['shader normalmap', f'texture tex {tex}', f'bumpmap normalmap {E.PLASKI}']
    return E.linie_shadera(tex)


def miniatura(parts, path, px=256):
    """mała miniatura z przodu (kolory = średni kolor tekstury), do listy budynków w oknie kreatora"""
    import bif_get
    from PIL import Image
    from sciezki import GRA
    kol = {}
    T, C = [], []
    for p in parts:
        t = p['tekstura']
        if t not in kol:
            try:
                b = bif_get.get(GRA, (('trn_' + t[3:]) if t.startswith('zj_') else t) + '.dds')
                kol[t] = np.asarray(Image.open(io.BytesIO(b)).convert('RGB').resize((8, 8)), np.float64).reshape(-1, 3).mean(0)
            except (Exception, SystemExit):
                kol[t] = np.array([110, 105, 95.0])
        T.append(p['verts'][p['faces']]); C.append(np.repeat(kol[t][None], len(p['faces']), 0))
    T, C = np.concatenate(T), np.concatenate(C)
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    # widok z ukosa: x' = x - 0.5 y, y' = z + 0.35 y
    X = T[..., 0] - 0.5 * T[..., 1]; Y = T[..., 2] + 0.35 * T[..., 1]; Z = T[..., 1]
    x0, x1, y0, y1 = X.min(), X.max(), Y.min(), Y.max()
    s = (px - 8) / max(x1 - x0, y1 - y0)
    sx = (X - x0) * s + 4; sy = px - 4 - (Y - y0) * s
    nn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
    lam = 0.35 + 0.65 * np.abs(nn @ np.array([0.3, -0.5, 0.8]))
    img = np.full((px, px, 3), 40.0); zb = np.full((px, px), 1e9)
    for k in range(len(T)):
        xs, ys = sx[k], sy[k]
        a0, a1, b0, b1 = int(max(0, xs.min())), int(min(px - 1, xs.max())), int(max(0, ys.min())), int(min(px - 1, ys.max()))
        if a1 < a0 or b1 < b0:
            continue
        gx, gy = np.meshgrid(np.arange(a0, a1 + 1), np.arange(b0, b1 + 1))
        d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(d) < 1e-9:
            continue
        u = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
        v = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
        w = 1 - u - v
        msk = (u >= 0) & (v >= 0) & (w >= 0)
        zz = u * Z[k, 0] + v * Z[k, 1] + w * Z[k, 2]
        sub = zb[b0:b1 + 1, a0:a1 + 1]
        msk &= zz < sub
        sub[msk] = zz[msk]
        img[b0:b1 + 1, a0:a1 + 1][msk] = C[k] * lam[k]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path)


def eksportuj(bid, spec, dz):
    e = area_patch.open_area(spec['obszar'])
    d = next(x for x in dz.get(spec['obszar'], []) if x['model'] == spec['drzwi'])
    D = np.array([d['x'], d['y'], d['z']])
    spec = dict(spec, _b=float(d['obrot']))
    name = E.nazwa_szablonu(bid)
    out = os.path.join(E.GRA_DIR, bid)
    os.makedirs(out, exist_ok=True)
    parts, T, wlasne = czesci_wejscia(e, spec, D, out)
    o = D.copy()
    mparts = [dict(verts=p['verts'] - o, normals=p['normals'], uv=p['uv'], faces=p['faces'],
                   shader=shader(p['tekstura'], wlasne)) for p in parts]
    data = build_wiele(name, mparts)
    flat = os.path.join(E.Z_GRY, E.PLASKI + '.dds')
    os.makedirs(E.Z_GRY, exist_ok=True)
    if not os.path.exists(flat):
        img = np.zeros((8, 8, 4)); img[...] = (128, 128, 255, 24)
        open(flat, 'wb').write(dds_dxt5(img))
    opis = f'{spec["nazwa"]} ({spec["obszar_pl"]})'
    cfg = dict(E.BEZ_SWIATLA, nazwa_pl=opis, nazwa_en=f'Cave entrance ({spec["obszar_pl"]})')
    wys = float(max(p['verts'][:, 2].max() for p in mparts))
    open(os.path.join(out, name + '.mdb'), 'wb').write(data)
    open(os.path.join(out, name + '.wfx'), 'wb').write(efekt(name, cfg, wys).encode('latin1'))
    open(os.path.join(out, name + '.utp'), 'wb').write(szablon(name, cfg))
    ob = _obrysy([(T - o).reshape(-1, 3)])
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    info = dict(id=bid, szablon=name, nazwa=spec['nazwa'], obszar=spec['obszar'], punkt_w_obszarze=o.round(3).tolist(),
                czesci=len(mparts), trojkaty=int(sum(len(p['faces']) for p in mparts)),
                wierzcholki=int(sum(len(p['verts']) for p in mparts)), wysokosc=round(wys, 2),
                tekstury=sorted({p['tekstura'] for p in parts}), jaskinia=JASKINIA, wersja=WERSJA, **ob)
    info['drzwi'] = E.przypisz_drzwi(info, [d])
    info['obrysy'] = E.wytnij_wejscia(info['obrysy'], info['drzwi'])
    json.dump(info, open(os.path.join(out, 'obrys.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat_zg = json.load(open(E.KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(E.KATALOG_Z_GRY) else {}
    kat_zg[name] = {'slug': f'jaskinia_{bid}', 'folder': os.path.relpath(out, E.ASSETY), 'tekstura': info['tekstury'][0],
                    'normalna': os.path.relpath(flat, E.ASSETY),
                    'obrysy': os.path.relpath(os.path.join(out, 'obrys.json'), E.ASSETY),
                    'tekstury_wlasne': [w + '.dds' for w in wlasne]}
    json.dump(kat_zg, open(E.KATALOG_Z_GRY, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat = json.load(open(K.KATALOG, encoding='utf-8')) if os.path.exists(K.KATALOG) else {}
    kat[bid] = dict(obszar=spec['obszar'], obszar_pl=spec['obszar_pl'], nazwa=spec['nazwa'], z_drzwi=True,
                    rodzaj='Wejście do jaskini', lo=lo.round(2).tolist(), hi=hi.round(2).tolist(),
                    rozmiar=(hi - lo).round(1).tolist(), trojkaty=info['trojkaty'], tekstury=info['tekstury'],
                    makieta=False, jaskinia=JASKINIA)
    json.dump(kat, open(K.KATALOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    miniatura([dict(p, verts=p['verts'] - o) for p in parts], os.path.join(HERE, 'arkusze', spec['obszar'], f'{bid}.png'))
    print(f'{bid} {name}: {opis}, {len(mparts)} siatek ({", ".join(sorted({p["tekstura"] for p in parts}))}), '
          f'{info["trojkaty"]} trójkątów, {len(data) // 1024} KB, drzwi {len(info["drzwi"])}, obrysów {len(info["obrysy"])}',
          flush=True)
    return info


def main(ids):
    dz = json.load(open(os.path.join(K.CACHE, 'drzwi.json'), encoding='utf-8'))['drzwi']
    bledy = []
    for bid in ids or list(WEJSCIA):
        try:
            eksportuj(bid, WEJSCIA[bid], dz)
        except Exception as ex:
            import traceback
            traceback.print_exc()
            bledy.append(f'{bid}: {ex!r}')
    print(f'gotowe: {len(ids or WEJSCIA) - len(bledy)} / {len(ids or WEJSCIA)}' + ''.join('\n  ' + b for b in bledy))
    return not bledy


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1:]) else 1)
