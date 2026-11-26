# -*- coding: utf-8 -*-
r"""Detale bagien z gl25 „Las na Bagnach” (BAGNA_PLAN.md, krok 3) -> szablony zb_* jak budynki z gry.

W modelu gl25 konary, kłody i martwe drzewa nie są przedmiotami, tylko kawałkami zbiorczych węzłów (jak detale
kanałów gl04): konar_wodny* (tekstura pien_woda: wywrócone pnie z korzeniami w wodzie), obj_pien_zgn (zbutwiałe
kłody, wielkie martwe drzewa drzew_duze*), drz_pien_str / drz_pien_str2 (martwe stojące pnie), pien_bagn1/2 (kłody,
pniaki). Ten sam kształt powtarza się wiele razy (kopie), więc każdy kształt (tekstura, liczba trójkątów, wymiary)
wychodzi raz, jako osobny szablon:
  bkNNN  zb_bkNNN.mdb/.wfx/.utp + obrys.json (budynki_gry\gra\bkNNN), wpis w _assety\z_gry\katalog.json,
         cache\blender\bkNNN.npz; obrys.json['detal_bagna'] = rodzaj ('konar' w wodzie, 'kloda', 'pien', 'drzewo'),
         'dlugosc', 'wysokosc', 'w_wodzie': punkt obiektu na LUSTRZE wody gl25 (konar stawia się na lustrze mapy),
         inaczej na terenie pod nim
Czytane z plików gry testera przy przygotowaniu zasobów (krok 'bagna' w zasoby_gry.py); nic z gry nie jest
rozdawane. usage: detale_bagien.py"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
ASSETY = os.path.join(EKS, '_assety')
for p in (EKS, ASSETY, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OBSZAR, LUSTRO = 'gl25', 0.557          # lustro bagna gl25 (bagna_gry.py: węzły swamp_rtref, mediana)
# tekstura -> rodzaj detalu
RODZAJ = {'pien_woda': 'konar', 'obj_pien_zgn': 'kloda', 'drz_pien_str': 'pien', 'drz_pien_str2': 'pien',
          'pien_bagn1': 'kloda', 'pien_bagn2': 'kloda'}
NAZWY = {'konar': ('Konar z korzeniami w wodzie', 'Fallen tree with roots in water'),
         'kloda': ('Zbutwiała kłoda', 'Rotten log'), 'pniak': ('Pniak z korzeniami', 'Stump with roots'),
         'pien': ('Martwy pień', 'Dead trunk')}
MIN_TROJKATOW, MIN_DLUGOSC = 40, 1.5


def kawalki():
    """[(rodzaj, węzeł, wyspa, trójkąty, wymiary, z spodu)] — po jednym na kształt"""
    import area_patch
    import katalog as K
    e = area_patch.open_area(OBSZAR)
    m = e.m
    out, znane = [], set()
    for i, n in enumerate(m.nodes):
        if not getattr(n, 'mesh', None) or n.mesh.get('kind') != 'trimesh' or not n.mesh['verts'][1]:
            continue
        tex = (m.diffuse_name(n) or '').lower()
        if tex not in RODZAJ:
            continue
        W, F = e.world(i), e.faces(i)
        lab = K.wyspy(W, F)
        for l in np.unique(lab):
            sel = lab == l
            P = W[F[sel]].reshape(-1, 3)
            ext = P.max(0) - P.min(0)
            dl = float(max(ext[:2]))
            rodzaj, nt = RODZAJ[tex], int(sel.sum())
            if int(sel.sum()) < MIN_TROJKATOW or max(dl, float(ext[2])) < MIN_DLUGOSC:
                continue
            # wybór po obejrzeniu arkusza (2026-11-24): ułamki konarów, bryły ze stosów i gołe tyczki
            # drzew_duze* (korony są w innych węzłach) odpadają
            if ext[2] > 12.0:
                continue
            if rodzaj == 'konar' and (dl < 4.5 or nt < 140):
                continue
            if tex == 'pien_bagn2':
                if nt < 500:
                    continue
                rodzaj = 'pniak'
            if tex == 'obj_pien_zgn' and nt < 200:
                continue
            klucz = (tex, int(sel.sum()))                 # obrócona kopia ma inne wymiary xy, tę samą siatkę
            if klucz in znane:
                continue
            znane.add(klucz)
            out.append(dict(rodzaj=rodzaj, wezel=i, wyspa=int(l), tekstura=tex, trojkaty=int(sel.sum()),
                            dlugosc=round(dl, 2), wysokosc=round(float(ext[2]), 2), spod=round(float(P[:, 2].min()), 2)))
    return e, out


def _otoczka(T, rodzaj):
    """jeden wielokąt podstawy: otoczka wypukła punktów 0,1-2,0 m nad punktem obiektu (konar: nad lustrem), lekko
    zmniejszona (gałęzie i korzenie na skraju nie blokują) -> [[[x, y], ...]] albo []"""
    from scipy.spatial import ConvexHull
    P = T.reshape(-1, 3)
    P = P[(P[:, 2] > 0.1) & (P[:, 2] < 2.0), :2]
    if len(P) < 3:
        return []
    try:
        h = P[ConvexHull(P).vertices]
    except Exception:
        return []
    c = h.mean(0)
    h = c + (h - c) * 0.8
    return [np.round(h, 3).tolist()]


def zapisz(bid, e, k):
    import eksport as X
    from obiekt_write import build_wiele
    from swiecacy_obiekt import efekt, szablon
    from budynki_z_gry import _obrysy
    import katalog as K
    b = {'obszar': OBSZAR, 'wyspy': [[k['wezel'], k['wyspa']]], 'nazwa': NAZWY[k['rodzaj']][0], 'obszar_pl': 'Las na bagnach'}
    parts, T = X.czesci(e, b)
    w_wodzie = k['rodzaj'] == 'konar'
    if w_wodzie:                                         # punkt na lustrze wody: konar stawia się na lustrze mapy
        lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
        o = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, LUSTRO])
    else:
        o = X.punkt(e, b, T)
    name = X.nazwa_szablonu(bid)
    mparts = [dict(verts=p['verts'] - o, normals=p['normals'], uv=p['uv'], faces=p['faces'],
                   shader=X.linie_shadera(p['tekstura'])) for p in parts]
    data = build_wiele(name, mparts)
    out = os.path.join(X.GRA_DIR, bid)
    os.makedirs(out, exist_ok=True)
    pl, en = NAZWY[k['rodzaj']]
    cfg = dict(X.BEZ_SWIATLA, nazwa_pl=f'Bagno: {pl}', nazwa_en=f'Swamp: {en}')
    wys = float(max(p['verts'][:, 2].max() for p in mparts))
    open(os.path.join(out, name + '.mdb'), 'wb').write(data)
    open(os.path.join(out, name + '.wfx'), 'wb').write(efekt(name, cfg, wys).encode('latin1'))
    open(os.path.join(out, name + '.utp'), 'wb').write(szablon(name, cfg))
    ob = _obrysy([(T - o).reshape(-1, 3)])
    ob['obrysy'] = _otoczka(T - o, k['rodzaj'])           # jeden obrys (korzenie dawały do 40 dziurek w nawigacji)
    info = dict(id=bid, szablon=name, nazwa=pl, obszar=OBSZAR, punkt_w_obszarze=o.round(3).tolist(), czesci=len(mparts),
                trojkaty=int(sum(len(p['faces']) for p in mparts)), wierzcholki=int(sum(len(p['verts']) for p in mparts)),
                wysokosc=round(wys, 2), tekstury=sorted({p['tekstura'] for p in parts}), drzwi=[],
                detal_bagna=k['rodzaj'], dlugosc=k['dlugosc'], w_wodzie=w_wodzie,
                spod_wzgl_punktu=round(float(T.reshape(-1, 3)[:, 2].min() - o[2]), 2), **ob)
    json.dump(info, open(os.path.join(out, 'obrys.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat = json.load(open(X.KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(X.KATALOG_Z_GRY) else {}
    kat[name] = {'slug': f'bagno_{bid}', 'folder': os.path.relpath(out, ASSETY), 'tekstura': info['tekstury'][0],
                 'normalna': os.path.relpath(os.path.join(X.Z_GRY, X.PLASKI + '.dds'), ASSETY),
                 'obrysy': os.path.relpath(os.path.join(out, 'obrys.json'), ASSETY)}
    json.dump(kat, open(X.KATALOG_Z_GRY, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(K.CACHE, 'blender'), exist_ok=True)
    V = np.concatenate([p['verts'] for p in mparts]).astype(np.float32)
    base = np.cumsum([0] + [len(p['verts']) for p in mparts])[:-1]
    np.savez_compressed(os.path.join(K.CACHE, 'blender', bid + '.npz'), v=V,
                        f=np.concatenate([np.asarray(p['faces']) + b_ for p, b_ in zip(mparts, base)]),
                        uv=np.concatenate([p['uv'] for p in mparts]).astype(np.float32),
                        m=np.concatenate([np.full(len(p['faces']), i) for i, p in enumerate(mparts)]),
                        tex=np.array([p['tekstura'] for p in parts]))
    print(f'{bid} {name}: {pl}, {k["dlugosc"]:.1f} x {wys:.1f} m, {info["trojkaty"]} trójkątów, obrysów '
          f'{len(ob["obrysy"])}', flush=True)
    return info


def lista():
    """wszystkie detale bagien na dysku -> [obrys.json]"""
    import eksport as X
    out = []
    if not os.path.isdir(X.GRA_DIR):
        return out
    for d in sorted(os.listdir(X.GRA_DIR)):
        p = os.path.join(X.GRA_DIR, d, 'obrys.json')
        if d.startswith('bk') and os.path.isfile(p):
            out.append(json.load(open(p, encoding='utf-8')))
    return out


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    e, ks = kawalki()
    ks.sort(key=lambda k: (list(NAZWY).index(k['rodzaj']), -k['trojkaty']))
    import eksport as X                                  # poprzednie detale (inna lista) od nowa
    import shutil
    if os.path.isdir(X.GRA_DIR):
        for d in os.listdir(X.GRA_DIR):
            if d.startswith('bk') and d[2:].isdigit():
                shutil.rmtree(os.path.join(X.GRA_DIR, d), ignore_errors=True)
    if os.path.exists(X.KATALOG_Z_GRY):
        kat = json.load(open(X.KATALOG_Z_GRY, encoding='utf-8'))
        json.dump({a: b for a, b in kat.items() if not a.startswith('zb_bk')}, open(X.KATALOG_Z_GRY, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    for i, k in enumerate(ks):
        zapisz(f'bk{i + 1:03d}', e, k)
    print(f'gotowe: {len(ks)} detali bagien z {OBSZAR}')


if __name__ == '__main__':
    main()
