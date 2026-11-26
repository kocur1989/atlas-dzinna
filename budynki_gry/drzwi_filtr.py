# -*- coding: utf-8 -*-
r"""Drzwi budynków bez ściany przy sobie -> wyrzucone z obrys.json (uwagi testerów 2026-11-23: przy niektórych domach
stały drzwi w powietrzu).

eksport.przypisz_drzwi bierze drzwi z modułu gry stojące do DRZWI_ZASIEG od obrysu ścian budynku. Obok domu stoi
czasem mniejsza konstrukcja z własnymi drzwiami (wychodek, szopa), której nie ma w bryle budynku — jej drzwi wisiały
wtedy w powietrzu (np. pg055 „Opuszczony dom”: „Zamknięte drzwi” 1,6 m od ściany). Tu: środek skrzydła (zawias +
0,6 m, 1 m nad progiem) musi mieć geometrię budynku bliżej niż PROG (drzwi w otworze ściany: 0,5–0,7 m).
Przy okazji usuwa powtórzone drzwi (ten sam uid z dwóch nazw).
usage: drzwi_filtr.py [id ...]   (bez argumentów: wszystkie budynki z katalog.json)"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
PROG = 0.9


def _trojkaty(bid):
    import mdb
    m = mdb.Model(open(os.path.join(HERE, 'gra', bid, f'zb_{bid}.mdb'), 'rb').read())
    T = []
    for n in m.nodes:
        if n.tname == 'trimesh' and n.mesh['verts'][1]:
            v = np.array(m.vertices(n), float).reshape(-1, 3)
            T.append(v[np.array(m.faces(n), int).reshape(-1, 3)])
    return np.concatenate(T) if T else np.zeros((0, 3, 3))


def _probki(T, krok=0.15):
    out = []
    for a, b, c in T:
        n = int(min(40, max(1, math.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / krok))))
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        m = (i + j) <= n
        u, v = (i[m] / n)[:, None], (j[m] / n)[:, None]
        out.append(a + u * (b - a) + v * (c - a))
    return np.concatenate(out) if out else np.zeros((0, 3))


def filtruj(bid):
    """-> (zostało, wyrzucone [(nazwa, odległość)])"""
    from scipy.spatial import cKDTree
    p_ob = os.path.join(HERE, 'gra', bid, 'obrys.json')
    o = json.load(open(p_ob, encoding='utf-8'))
    drzwi = o.get('drzwi') or []
    if not drzwi:
        return 0, []
    T = _trojkaty(bid)
    if not len(T):
        return len(drzwi), []
    tree = cKDTree(_probki(T))
    zostaw, wyrzuc, uidy = [], [], set()
    for d in drzwi:
        if d.get('uid') in uidy:
            wyrzuc.append((d['nazwa'] + ' (powtórzone)', 0.0))
            continue
        c, s = math.cos(d['obrot']), math.sin(d['obrot'])
        dist = float(tree.query([d['x'] + 0.6 * c, d['y'] + 0.6 * s, d['z'] + 1.0])[0])
        if dist > PROG:
            wyrzuc.append((d['nazwa'], round(dist, 2)))
            continue
        uidy.add(d.get('uid'))
        zostaw.append(d)
    if wyrzuc:
        o['drzwi'] = zostaw
        json.dump(o, open(p_ob, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return len(zostaw), wyrzuc


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    kat = json.load(open(os.path.join(HERE, 'katalog.json'), encoding='utf-8'))
    ids = sys.argv[1:] or list(kat)
    razem = 0
    for bid in ids:
        if not os.path.isfile(os.path.join(HERE, 'gra', bid, 'obrys.json')):
            continue
        n, w = filtruj(bid)
        if w:
            razem += len(w)
            print(f'{bid} {kat.get(bid, {}).get("nazwa", "")}: wyrzucone ' + ', '.join(f'{a} ({b} m)' for a, b in w))
    print(f'drzwi bez ściany wyrzucone: {razem}')
