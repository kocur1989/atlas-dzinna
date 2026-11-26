# -*- coding: utf-8 -*-
r"""Mury miejskie: własne bryły z teksturami gry (MIASTA_PLAN.md, krok 5) -> szablony zb_* jak budynki z gry.

Gra nie ma prostego, wolnostojącego muru miejskiego (mury Kaer Morhen i Wyzimy są jednostronne, wtopione w obszar),
a palisada robi z miasta wioskę (test 2026-11-24). Tu powstają proste bryły z kamieniem z gry:
  mmNNN  odcinek muru długości NNN/10 m (6,0-12,0 m co 0,5): lico z blankami od zewnątrz (-y), chodnik na koronie,
         niski przedpiersień od miasta (+y), fundament 3 m pod ziemię; punkt obiektu = początek odcinka (x = 0)
  mb01   baszta okrągła (r 3,6 m, 11 m, hełm stożkowy z dachówki)
  mb02   baszta kwadratowa (7 x 7 m, 12 m, dach namiotowy)
  mg01   brama: budynek 12 x 9 m z przejazdem 4,6 m pod łukiem, dach czterospadowy; przejazd wzdłuż osi y
Tekstury: mur_strazn2 (lico, blanki), mur_zameksol (baszty, przejazd), mur_strazn (korona), arc_wyzdach_01 (dachy).
Wynik jak ogrodzenia.py: gra\<id>\zb_<id>.mdb/.wfx/.utp + obrys.json, wpis w _assety\z_gry\katalog.json i
cache\blender\<id>.npz. Uruchamiane jako krok 'mury' zasobów (zasoby_gry.py).
usage: mury_miejskie.py [mb01 mg01 ...]   (bez argumentów: wszystko)"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
ASSETY = os.path.join(EKS, '_assety')
for p in (EKS, ASSETY, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

S_TEX = 3.0                         # m na powtórzenie tekstury muru
H_MUR, T_MUR, FUND = 7.5, 2.2, 3.0  # korona muru, grubość, fundament pod ziemią
DLUGOSCI = tuple(round(6.0 + 0.5 * i, 1) for i in range(13))       # 6,0 .. 12,0 m
LICO, KORONA, BASZTA, DACH = 'mur_strazn2', 'mur_strazn', 'mur_zameksol', 'arc_wyzdach_01'
NAZWY = {'mb01': 'Baszta okrągła', 'mb02': 'Baszta kwadratowa', 'mg01': 'Brama miejska'}


def id_odcinka(L):
    return f'mm{int(round(L * 10)):03d}'


class Siatka:
    """trójkąty per tekstura, wierzchołki osobno dla każdej ściany (płaskie cieniowanie), UV od położenia w świecie
    (sąsiednie ściany i odcinki ciągną wzór dalej)"""

    def __init__(self):
        self.cz = {}

    def wielokat(self, tex, P, skala=S_TEX):
        """wypukły wielokąt (k, 3) w kolejności przeciwnej do wskazówek patrząc z zewnątrz"""
        P = np.asarray(P, float)
        n = np.cross(P[1] - P[0], P[2] - P[0])
        if np.linalg.norm(n) < 1e-9 and len(P) > 3:
            n = np.cross(P[2] - P[0], P[3] - P[0])
        n = n / (np.linalg.norm(n) or 1)
        if abs(n[2]) > 0.7:
            uv = P[:, :2] / skala
        else:
            t = np.array([-n[1], n[0], 0.0])
            t /= np.linalg.norm(t) or 1
            uv = np.column_stack([P @ t, P[:, 2]]) / skala
        c = self.cz.setdefault(tex, {'v': [], 'n': [], 'uv': [], 'f': []})
        b = len(c['v'])
        c['v'] += list(P)
        c['n'] += [n] * len(P)
        c['uv'] += list(uv)
        c['f'] += [(b, b + k, b + k + 1) for k in range(1, len(P) - 1)]

    def quad(self, tex, a, b, c, d, skala=S_TEX):
        self.wielokat(tex, [a, b, c, d], skala)

    def skrzynia(self, tex, x0, x1, y0, y1, z0, z1, gora=True):
        """prostopadłościan bez spodu"""
        p = lambda x, y, z: (x, y, z)
        self.quad(tex, p(x0, y0, z0), p(x1, y0, z0), p(x1, y0, z1), p(x0, y0, z1))     # -y
        self.quad(tex, p(x1, y1, z0), p(x0, y1, z0), p(x0, y1, z1), p(x1, y1, z1))     # +y
        self.quad(tex, p(x0, y1, z0), p(x0, y0, z0), p(x0, y0, z1), p(x0, y1, z1))     # -x
        self.quad(tex, p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1), p(x1, y0, z1))     # +x
        if gora:
            self.quad(tex, p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1))

    def czesci(self):
        out = []
        for tex, c in self.cz.items():
            out.append(dict(tekstura=tex, verts=np.array(c['v']), normals=np.array(c['n']),
                            uv=np.array(c['uv']), faces=np.array(c['f'], np.int64)))
        return out


# ------------------------------------------------------------------ bryły
def odcinek(L):
    s = Siatka()
    y0, y1 = -T_MUR / 2, T_MUR / 2
    zp, zb = H_MUR + 1.0, H_MUR + 1.9                       # przedpiersie, blanki
    s.quad(LICO, (0, y0, -FUND), (L, y0, -FUND), (L, y0, zp), (0, y0, zp))          # lico zewnętrzne
    s.quad(LICO, (L, y1, -FUND), (0, y1, -FUND), (0, y1, H_MUR + 0.6), (L, y1, H_MUR + 0.6))   # od miasta
    yp, yw = y0 + 0.6, y1 - 0.5                             # przedpiersie zewn. / wewn. grubość
    s.quad(KORONA, (0, yp, H_MUR), (L, yp, H_MUR), (L, yw, H_MUR), (0, yw, H_MUR))  # chodnik
    s.quad(LICO, (L, yp, H_MUR), (0, yp, H_MUR), (0, yp, zp), (L, yp, zp))          # przedpiersie od chodnika
    s.quad(KORONA, (0, y0, zp), (L, y0, zp), (L, yp, zp), (0, yp, zp))
    s.quad(LICO, (0, yw, H_MUR), (L, yw, H_MUR), (L, yw, H_MUR + 0.6), (0, yw, H_MUR + 0.6))
    s.quad(KORONA, (0, yw, H_MUR + 0.6), (L, yw, H_MUR + 0.6), (L, y1, H_MUR + 0.6), (0, y1, H_MUR + 0.6))
    for x in (0.0, L):                                      # przekrój na końcach (zwykle schowany w basztach)
        s.quad(LICO, (x, y0, -FUND), (x, y1, -FUND), (x, y1, H_MUR), (x, y0, H_MUR))
        s.quad(LICO, (x, y0, H_MUR), (x, yp, H_MUR), (x, yp, zp), (x, y0, zp))
        s.quad(LICO, (x, yw, H_MUR), (x, y1, H_MUR), (x, y1, H_MUR + 0.6), (x, yw, H_MUR + 0.6))
    # blanki co 1,8 m (od x = 0,45), szerokość 0,9 m, na przedpiersiu
    x = 0.45
    while x + 0.9 <= L - 0.2:
        s.skrzynia(LICO, x, x + 0.9, y0, yp, zp, zb)
        x += 1.8
    return s


def baszta_okragla(r=3.6, h=11.0, n=16):
    s = Siatka()
    a = np.linspace(0, 2 * np.pi, n + 1)
    for k in range(n):
        p0 = (r * math.cos(a[k]), r * math.sin(a[k]))
        p1 = (r * math.cos(a[k + 1]), r * math.sin(a[k + 1]))
        s.quad(BASZTA, (*p0, -FUND), (*p1, -FUND), (*p1, h), (*p0, h))
        # gzyms (0,35 m wysunięty) i hełm
        ro = r + 0.35
        q0 = (ro * math.cos(a[k]), ro * math.sin(a[k]))
        q1 = (ro * math.cos(a[k + 1]), ro * math.sin(a[k + 1]))
        s.quad(KORONA, (*p0, h), (*p1, h), (*q1, h), (*q0, h))
        s.quad(KORONA, (*q0, h - 0.5), (*q1, h - 0.5), (*q1, h), (*q0, h))
        s.wielokat(DACH, [(*q0, h), (*q1, h), (0, 0, h + r * 1.5)])
    return s


def baszta_kwadratowa(b=3.5, h=12.0):
    s = Siatka()
    s.skrzynia(BASZTA, -b, b, -b, b, -FUND, h, gora=False)
    o = b + 0.4
    P = [(-o, -o, h), (o, -o, h), (o, o, h), (-o, o, h)]
    for k in range(4):
        s.wielokat(DACH, [P[k], P[(k + 1) % 4], (0, 0, h + 5.0)])
        s.quad(KORONA, (*P[k][:2], h - 0.4), (*P[(k + 1) % 4][:2], h - 0.4), P[(k + 1) % 4], P[k])
    s.quad(KORONA, (-b, -b, h), (-o, -o, h), (o, -o, h), (b, -b, h))                  # spód okapu (szkic)
    return s


def brama(W=12.0, D=9.0, H=12.0, w=4.6, hs=4.2, n=12):
    """przejazd wzdłuż y (od -D/2 = na zewnątrz do +D/2 = miasto), łuk półkolisty nad hs"""
    s = Siatka()
    x0, x1, y0, y1, r = -W / 2, W / 2, -D / 2, D / 2, w / 2
    luk = [(r * math.cos(t), hs + r * math.sin(t)) for t in np.linspace(np.pi, 0, n + 1)]   # od lewej do prawej
    for y, zn in ((y0, -1), (y1, 1)):
        # filary obok przejazdu
        if zn < 0:
            s.quad(LICO, (x0, y, -FUND), (-r, y, -FUND), (-r, y, H), (x0, y, H))
            s.quad(LICO, (r, y, -FUND), (x1, y, -FUND), (x1, y, H), (r, y, H))
            for k in range(n):                               # nad łukiem do korony
                (xa, za), (xb, zb) = luk[k], luk[k + 1]
                s.quad(LICO, (xa, y, za), (xb, y, zb), (xb, y, H), (xa, y, H))
        else:
            s.quad(LICO, (-r, y, -FUND), (x0, y, -FUND), (x0, y, H), (-r, y, H))
            s.quad(LICO, (x1, y, -FUND), (r, y, -FUND), (r, y, H), (x1, y, H))
            for k in range(n):
                (xa, za), (xb, zb) = luk[k], luk[k + 1]
                s.quad(LICO, (xb, y, zb), (xa, y, za), (xa, y, H), (xb, y, H))
    s.quad(LICO, (x0, y1, -FUND), (x0, y0, -FUND), (x0, y0, H), (x0, y1, H))           # boki
    s.quad(LICO, (x1, y0, -FUND), (x1, y1, -FUND), (x1, y1, H), (x1, y0, H))
    # przejazd: ściany i sklepienie kolebkowe
    s.quad(BASZTA, (-r, y0, -0.5), (-r, y1, -0.5), (-r, y1, hs), (-r, y0, hs))
    s.quad(BASZTA, (r, y1, -0.5), (r, y0, -0.5), (r, y0, hs), (r, y1, hs))
    for k in range(n):
        (xa, za), (xb, zb) = luk[k], luk[k + 1]
        s.quad(BASZTA, (xa, y1, za), (xb, y1, zb), (xb, y0, zb), (xa, y0, za))
    # gzyms i dach czterospadowy
    o = 0.45
    P = [(x0 - o, y0 - o, H), (x1 + o, y0 - o, H), (x1 + o, y1 + o, H), (x0 - o, y1 + o, H)]
    hk = 5.0
    gk = [(x0 + 3.0, 0.0, H + hk), (x1 - 3.0, 0.0, H + hk)]
    s.wielokat(DACH, [P[0], P[1], gk[1], gk[0]])
    s.wielokat(DACH, [P[2], P[3], gk[0], gk[1]])
    s.wielokat(DACH, [P[1], P[2], gk[1]])
    s.wielokat(DACH, [P[3], P[0], gk[0]])
    for k in range(4):
        a, b = P[k], P[(k + 1) % 4]
        s.quad(KORONA, (a[0], a[1], H - 0.4), (b[0], b[1], H - 0.4), b, a)
    return s


# ------------------------------------------------------------------ zapis jak ogrodzenia.py
def zapisz(mid, siatka, nazwa, extra=None):
    from obiekt_write import build_wiele
    from swiecacy_obiekt import efekt, szablon
    from budynki_z_gry import _obrysy
    import katalog as K
    from eksport import GRA_DIR, Z_GRY, KATALOG_Z_GRY, PLASKI, BEZ_SWIATLA, nazwa_szablonu, linie_shadera
    parts = siatka.czesci()
    name = nazwa_szablonu(mid)
    mparts = [dict(verts=p['verts'], normals=p['normals'], uv=np.column_stack([p['uv'][:, 0], 1.0 - p['uv'][:, 1]]),
                   faces=p['faces'], shader=linie_shadera(p['tekstura'])) for p in parts]
    data = build_wiele(name, mparts)
    out = os.path.join(GRA_DIR, mid)
    os.makedirs(out, exist_ok=True)
    cfg = dict(BEZ_SWIATLA, nazwa_pl=nazwa, nazwa_en={'Baszta okrągła': 'Round tower', 'Baszta kwadratowa':
               'Square tower', 'Brama miejska': 'Town gate'}.get(nazwa, nazwa.replace('Mur miejski', 'Town wall')))
    wys = float(max(p['verts'][:, 2].max() for p in mparts))
    open(os.path.join(out, name + '.mdb'), 'wb').write(data)
    open(os.path.join(out, name + '.wfx'), 'wb').write(efekt(name, cfg, wys).encode('latin1'))
    open(os.path.join(out, name + '.utp'), 'wb').write(szablon(name, cfg))
    T = np.concatenate([p['verts'][p['faces']] for p in parts])
    ob = _obrysy([T.reshape(-1, 3)])
    info = dict(id=mid, szablon=name, nazwa=nazwa, obszar=None, punkt_w_obszarze=None, czesci=len(mparts),
                trojkaty=int(sum(len(p['faces']) for p in mparts)),
                wierzcholki=int(sum(len(p['verts']) for p in mparts)), wysokosc=round(wys, 2),
                tekstury=sorted({p['tekstura'] for p in parts}), drzwi=[], mur_miejski=True, **ob, **(extra or {}))
    json.dump(info, open(os.path.join(out, 'obrys.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat = json.load(open(KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(KATALOG_Z_GRY) else {}
    kat[name] = {'slug': f'mur_miejski_{mid}', 'folder': os.path.relpath(out, ASSETY), 'tekstura': info['tekstury'][0],
                 'normalna': os.path.relpath(os.path.join(Z_GRY, PLASKI + '.dds'), ASSETY),
                 'obrysy': os.path.relpath(os.path.join(out, 'obrys.json'), ASSETY)}
    json.dump(kat, open(KATALOG_Z_GRY, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    V = np.concatenate([p['verts'] for p in parts]).astype(np.float32)
    base = np.cumsum([0] + [len(p['verts']) for p in parts])[:-1]
    np.savez_compressed(os.path.join(K.CACHE, 'blender', mid + '.npz'), v=V,
                        f=np.concatenate([p['faces'] + b for p, b in zip(parts, base)]),
                        uv=np.concatenate([p['uv'] for p in parts]).astype(np.float32),
                        m=np.concatenate([np.full(len(p['faces']), i) for i, p in enumerate(parts)]),
                        tex=np.array([p['tekstura'] for p in parts]))
    print(f'{mid} {name}: {nazwa}, wys. {wys:.1f} m, {info["trojkaty"]} trójkątów, obrysów {len(ob["obrysy"])}')
    return info


def wszystkie_id():
    return [id_odcinka(L) for L in DLUGOSCI] + ['mb01', 'mb02', 'mg01']


def zbuduj(mid):
    if mid.startswith('mm'):
        L = int(mid[2:]) / 10
        return zapisz(mid, odcinek(L), f'Mur miejski ({L:.1f} m)', dict(dlugosc=L))
    if mid == 'mb01':
        return zapisz(mid, baszta_okragla(), NAZWY[mid], dict(promien=3.95))
    if mid == 'mb02':
        return zapisz(mid, baszta_kwadratowa(), NAZWY[mid], dict(promien=3.9))
    if mid == 'mg01':
        return zapisz(mid, brama(), NAZWY[mid], dict(szerokosc=12.0, glebokosc=9.0, przejazd=4.6))
    raise SystemExit(f'nieznany element muru: {mid}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for mid in sys.argv[1:] or wszystkie_id():
        zbuduj(mid)
