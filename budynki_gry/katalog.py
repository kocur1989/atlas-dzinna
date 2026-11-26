# -*- coding: utf-8 -*-
r"""Katalog budynków z oficjalnych obszarów zewnętrznych Wiedźmina 1 EE (2026-10-31).

Węzły obszaru są zbiorcze (jeden węzeł = wszystkie kawałki z jedną teksturą w kawałku mapy), więc budynek =
skupisko WYSP trójkątów (spójne kawałki siatki, jak budynki_gry\budynki_z_gry.py): bez terenu (texpaint), kolizji
(aabb), dalekiego LOD (min_lod >= 3, tekstury *lod*), odbić w wodzie (węzły *ODB*), wody, tła, liści, trn_*;
wyspy łączone, gdy ich prostokąty xy nachodzą na siebie (i zakresy z); skupisko = budynek, gdy ma ściany / dach
(tekstury architektury), wysokość >= 3 m, rozmiar 4-60 m. Nazwy: drzwi z modułu gry w obrysie budynku
(„Drzwi do domu Abigail” -> „Dom Abigail”), inaczej rodzaj z tekstur / rozmiaru + obszar.
Wynik: budynki_gry\katalog.json (id -> obszar, wyspy (węzeł, numer wyspy), prostokąt, nazwa...) +
budynki_gry\arkusze\<obszar>.png (miniatury z kolorami tekstur) + arkusze\wszystkie.html.
usage: katalog.py [obszar ...]   (bez argumentów: wszystkie z OBSZARY)"""
import io, json, os, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import area_patch, bif_get
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')

KATALOG = os.path.join(HERE, 'katalog.json')
ARKUSZE = os.path.join(HERE, 'arkusze')
CACHE = os.path.join(HERE, 'cache')
# obszar -> (skrót do id, nazwa po polsku)
OBSZARY = {
    'gl08': ('km', 'Kaer Morhen'), 'gl09': ('pg', 'Podgrodzie'), 'gl12': ('cb', 'Cmentarz na bagnach'),
    'gl17': ('br', 'Brzeg jeziora'), 'gl18': ('wh', 'Wyzima Handlowa'), 'gl19': ('wk', 'Wyzima Klasztorna'),
    'gl20': ('gr', 'Grobla'), 'gl21': ('sw', 'Stara Wyzima'), 'gl22': ('sd', 'Stare Dworzyszcze'),
    'gl23': ('po', 'Pola'), 'gl24': ('wi', 'Wioska Odmęty'), 'gl25': ('lb', 'Las na bagnach'),
    'gl39': ('cw', 'Cmentarz Wyzimski'), 'gl43': ('wr', 'Wyspa Rybitw'),
}
MAX_TROJKAT = 150.0           # m²: większe trójkąty to płaszczyzny tła
MAX_WYSPA = 60.0              # m: dłuższa wyspa to tło / teren / mur miejski
MAKIETA = 0.5                 # trójkątów / m² powierzchni: mniej = uproszczona makieta z tła
POMIN_WEZEL = re.compile(r'odb|lod|przezr|oslona|parawan|kamufl|aura|mgly|river|woda|wode|fale|falka|czarne|teren'
                         r'|gory|lastlo|tlo|caustic|znikaj|woz|lodz|lodk|kamien|kloda|korzen|pajecz|lodka', re.I)
POMIN_TEKST = re.compile(r'^(fx_|trn_|li_|drz_|lisc|woda|water|czarn|sky|niebo|pdg_trawa|obj_kamlot|kamlot)|lod|caustic|kurz|mgla', re.I)
ARCHITEKTURA = re.compile(r'^(arc_|mur_|bud|dach|pdg_|now_|l\d\d|zam_|gr_|kam_mur|okn|drzwi|dom|cegl|tynk|gont|strzech|'
                          r'sloma|deski|desk|belk|wyz)', re.I)


def wyspy(W, F):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    key = np.round(W / 0.02).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    Fw = inv.reshape(-1)[F]
    nf, nv = len(Fw), inv.max() + 1
    A = coo_matrix((np.ones(nf * 3), (np.repeat(np.arange(nf), 3), Fw.reshape(-1) + nf)), shape=(nf + nv, nf + nv))
    return connected_components(A, directed=False)[1][:nf]


def uv_tekstury(m, n, nv):
    for k in (1, 0):                       # uv1 = tekstura (uv0 = lightmapa); bez lightmapy tekstura w uv0
        u = np.array(m.uvs(n, k), dtype=np.float64).reshape(-1, 2)
        if len(u) == nv:
            return u
    return None


def wyspy_obszaru(e):
    """-> lista wysp: dict(w=węzeł, l=numer wyspy, tex, T (k,3,3) świat, sel (k,) indeksy ścian, uv (k,3,2), lo, hi)"""
    m = e.m
    out = []
    for i in e.mesh_nodes():
        n = m.nodes[i]
        if n.tname == 'aabb' or n.mesh['kind'] == 'texpaint' or n.min_lod >= 3 or POMIN_WEZEL.search(n.name):
            continue
        tex = (m.diffuse_name(n) or '').lower()
        if not tex or POMIN_TEKST.search(tex):
            continue
        W, F = e.world(i), e.faces(i)
        if not len(F):
            continue
        uv = uv_tekstury(m, n, len(W))
        if uv is None:
            continue
        lab = wyspy(W, F)
        T = W[F]
        a = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        for L in np.unique(lab):
            sel = np.nonzero((lab == L) & (a < MAX_TROJKAT))[0]
            if not len(sel):
                continue
            P = T[sel].reshape(-1, 3)
            lo, hi = P.min(0), P.max(0)
            if np.hypot(*(hi - lo)[:2]) > MAX_WYSPA:
                continue
            r = np.sort((hi - lo)[:2])
            out.append(dict(w=int(i), l=int(L), wezel=n.name, tex=tex, T=T[sel], sel=sel, uv=uv[F[sel]], lo=lo, hi=hi,
                            pole=float(a[sel].sum()), liniowa=bool(r[1] > 8.0 and r[0] < 1.6)))
    return out


KRATKA = 0.5


def komorki(T):
    """kratki 0.5 m rzutu trójkątów T (k,3,3) -> set int"""
    out = []
    for t in T:
        n = int(max(np.ptp(t[:, 0]), np.ptp(t[:, 1])) / KRATKA) + 2
        u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n))
        ok = u + v <= 1
        p = t[0, :2] + u[ok, None] * (t[1, :2] - t[0, :2]) + v[ok, None] * (t[2, :2] - t[0, :2])
        out.append(np.floor(p / KRATKA).astype(np.int64))
    q = np.concatenate(out)
    return set((q[:, 0] * 100000 + q[:, 1]).tolist())


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def f(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)

    def grupy(self):
        g = {}
        for k in range(len(self.p)):
            g.setdefault(self.f(k), []).append(k)
        return list(g.values())


def _pary(boxes, zapas):
    """pary indeksów, których prostokąty xy (lo, hi) nachodzą z zapasem"""
    buck = {}
    for k, (lo, hi) in enumerate(boxes):
        for gx in range(int((lo[0] - zapas) // 8), int((hi[0] + zapas) // 8) + 1):
            for gy in range(int((lo[1] - zapas) // 8), int((hi[1] + zapas) // 8) + 1):
                buck.setdefault((gx, gy), []).append(k)
    out = set()
    for ks in buck.values():
        for x in range(len(ks)):
            for y in range(x + 1, len(ks)):
                a, b = ks[x], ks[y]
                (la, ha), (lb, hb) = boxes[a], boxes[b]
                if (la[0] - zapas < hb[0] and lb[0] - zapas < ha[0] and la[1] - zapas < hb[1] and lb[1] - zapas < ha[1]
                        and la[2] - 0.5 < hb[2] and lb[2] - 0.5 < ha[2]):
                    out.add((min(a, b), max(a, b)))
    return out


def skupiska(isl, prog=0.5):
    """1) wyspy z tego samego węzła (instancja prefabu pre_*, budynek miasta l18budNN), których prostokąty się
    stykają; 2) grupy z różnych węzłów, gdy ich rzuty na ziemię (kratki 0.5 m) pokrywają się w >= prog mniejszej
    (komin / okno z innego węzła w obrysie domu tak, płot dotykający domu nie) -> lista list indeksów wysp"""
    uf = _UF(len(isl))
    for a, b in _pary([(i['lo'], i['hi']) for i in isl], 0.3):
        # tylko instancje prefabów: węzły miast (l18budNN, Bud_Dom05) są zbiorcze po teksturze na pół mapy
        if (isl[a]['wezel'] == isl[b]['wezel'] and isl[a]['wezel'].lower().startswith('pre_')
                and isl[a]['liniowa'] == isl[b]['liniowa']):
            uf.u(a, b)
    gr = uf.grupy()
    cells = [set().union(*(isl[k].setdefault('kom', komorki(isl[k]['T'])) for k in g)) for g in gr]
    boxes = [(np.min([isl[k]['lo'] for k in g], 0), np.max([isl[k]['hi'] for k in g], 0)) for g in gr]
    uf2 = _UF(len(gr))
    for a, b in _pary(boxes, 0.0):
        w = len(cells[a] & cells[b])
        if w and w >= prog * min(len(cells[a]), len(cells[b])):
            uf2.u(a, b)
    return [[k for gi in g2 for k in gr[gi]] for g2 in uf2.grupy()]


# ---------------------------------------------------------------- kolory tekstur (miniatury)
_kolory = {}


def tekstura_mala(tex):
    if tex not in _kolory:
        img = None
        for ext in ('.dds', '.tga'):
            try:
                img = Image.open(io.BytesIO(bif_get.get(GRA, tex + ext))).convert('RGB').resize((32, 32), Image.BILINEAR)
                break
            except (Exception, SystemExit):        # bif_get kończy SystemExit, gdy tekstury nie ma
                continue
        _kolory[tex] = np.asarray(img, np.float64) if img is not None else np.full((32, 32, 3), 150.0)
    return _kolory[tex]


def kolory_scian(tex, uv):
    """kolor ściany = tekstura w środku uv trójkąta (zawijanie)"""
    t = tekstura_mala(tex)
    c = uv.mean(1) % 1.0
    return t[(c[:, 1] * 31.99).astype(int), (c[:, 0] * 31.99).astype(int)]


def miniatura(T, C, size=256, kat=-40.0, napis=None):
    """rzut izometryczny trójkątów T (k,3,3) z kolorami C (k,3) -> obraz PIL"""
    img = Image.new('RGB', (size, size), (32, 34, 38))
    dr = ImageDraw.Draw(img)
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1)[:, None] + 1e-12
    L = np.array([0.45, -0.55, 0.75])
    L /= np.linalg.norm(L)
    sh = 0.45 + 0.55 * np.abs(nrm @ L)
    P = T - (T.reshape(-1, 3).min(0) + T.reshape(-1, 3).max(0)) / 2
    ca, sa = np.cos(np.radians(kat)), np.sin(np.radians(kat))
    x = P[..., 0] * ca - P[..., 1] * sa
    y = P[..., 0] * sa + P[..., 1] * ca
    z = P[..., 2]
    ct, st = np.cos(np.radians(55)), np.sin(np.radians(55))
    sx, sy, depth = x, -(z * st + y * ct), y * st - z * ct
    span = max(sx.max() - sx.min(), sy.max() - sy.min()) + 1e-6
    s = (size - 24) / span
    ox = size / 2 - (sx.max() + sx.min()) / 2 * s
    oy = size / 2 + 6 - (sy.max() + sy.min()) / 2 * s
    col = np.clip(C * sh[:, None] * 1.15, 0, 255).astype(int)
    for t in np.argsort(-depth.mean(1)):
        dr.polygon([(ox + sx[t, j] * s, oy + sy[t, j] * s) for j in range(3)], fill=tuple(col[t]))
    return img


# ---------------------------------------------------------------- nazwy
def nazwa_z_drzwi(n):
    n = n.strip()
    rep = [(r'^Drzwi do domu (.+)$', r'Dom \1'), (r'^Drzwi do chatki (.+)$', r'Chatka \1'),
           (r'^Drzwi do Domu Nocy$', 'Dom Nocy'), (r'^(?:Drzwi wejściowe do|Drzwi do|Wejście do) karczmy$', 'Karczma'),
           (r'^Wejście do młyna$', 'Młyn'), (r'^Drzwi do kaplicy$', 'Kaplica'), (r'^Drzwi do kuźni$', 'Kuźnia'),
           (r'^Drzwi do starej kuźni$', 'Stara kuźnia'), (r'^Drzwi do banku$', 'Bank'),
           (r'^Drzwi do szpitala$', 'Szpital'), (r'^Drzwi do strażnicy$', 'Strażnica'),
           (r'^Drzwi do posterunku$', 'Posterunek straży'), (r'^Drzwi do magazynu$', 'Magazyn'),
           (r'^Drzwi do manufaktury$', 'Manufaktura'), (r'^Drzwi do loszku$', 'Budynek z loszkiem'),
           (r'^Drzwi do wieży kata$', 'Wieża kata'), (r'^Drzwi do wieży$', 'Wieża'),
           (r'^Drzwi do opuszczonego domu$', 'Opuszczony dom'), (r'^Drzwi do kryjówki (.+)$', r'Kryjówka \1'),
           (r'^Drzwi do laboratorium (.+)$', r'Laboratorium \1'),
           (r'^Drzwi do polowego centrum dowodzenia Zakonu$', 'Polowe centrum dowodzenia Zakonu'),
           (r'^Wejście do krypty$', 'Krypta'), (r'^Wejście do twierdzy$', 'Twierdza')]
    for a, b in rep:
        if re.match(a, n):
            return re.sub(a, b, n)
    return None


DACH = re.compile(r'dach|strzech|slom|sloma|sianko|gont|dachow', re.I)
DREWNO = re.compile(r'desk|dech|belk|bal|drewn|palis', re.I)
MUR = re.compile(r'mur|cegl|kam|tynk', re.I)


def rodzaj(tex, roz, wys, wypelnienie):
    """rodzaj budynku z tekstur, rozmiaru i wypełnienia prostokąta przez rzut (płot: kilka % prostokąta)"""
    dach = any(DACH.search(t) for t in tex)
    dl, kr = max(roz), min(roz)
    if not dach and (wypelnienie < 0.3 or (kr < 3.0 and dl > 8)):
        if any(MUR.search(t) for t in tex) and not all(DREWNO.search(t) for t in tex):
            return 'Mur'
        return 'Palisada' if any('pal' in t for t in tex) else 'Płot'
    if not dach and dl < 8 and wys > 7:
        return 'Wieża'
    if dach and dl < 6.5 and wys < 5:
        return 'Szopa'
    if dl > 25:
        return 'Duży budynek'
    if all(DREWNO.search(t) or DACH.search(t) for t in tex):
        return 'Chałupa' if dach else 'Drewniana zabudowa'
    return 'Dom' if dach else 'Zabudowa'


OGRODZENIA = ('Płot', 'Palisada', 'Mur')


# ---------------------------------------------------------------- główne
def katalog_obszaru(nm, drzwi, kat, sheet_dir, sygn):
    """sygn: {podpis prefabu: id} wspólny dla wszystkich obszarów (te same domy wiejskie stoją w wielu miejscach)"""
    skrot, obszar_pl = OBSZARY[nm]
    e = area_patch.open_area(nm)
    isl = wyspy_obszaru(e)
    cls = skupiska(isl)
    wynik = []
    for c in cls:
        I = [isl[k] for k in c]
        lo = np.min([i['lo'] for i in I], 0)
        hi = np.max([i['hi'] for i in I], 0)
        roz = hi - lo
        ntri = sum(len(i['sel']) for i in I)
        tex = sorted({i['tex'] for i in I})
        arch = sum(len(i['sel']) for i in I if ARCHITEKTURA.match(i['tex']) or DACH.search(i['tex']))
        if roz[2] < 3.0 or max(roz[:2]) < 4.0 or max(roz[:2]) > 60.0 or ntri < 120 or arch < 0.3 * ntri:
            continue
        kom = set().union(*(i['kom'] for i in I))
        q = np.array(sorted(kom))
        xy = (np.stack([q // 100000, q % 100000 - (q % 100000 > 50000) * 100000], 1) + 0.5) * KRATKA
        wyp = len(kom) * KRATKA ** 2 / max(roz[0] * roz[1], 1.0)
        # gęstość: makiety z tła (miasto za murami) mają kilka trójkątów na ścianę
        gest = ntri / max(sum(i['pole'] for i in I), 1.0)
        rz = rodzaj(tex, roz[:2].tolist(), roz[2], wyp)
        wynik.append(dict(lo=lo, hi=hi, I=I, tex=tex, ntri=ntri, xy=xy, wyp=wyp, gest=gest, rodzaj=rz, nazwy=[]))
    # drzwi z nazwą -> najbliższy budynek (nie ogrodzenie), do 2.5 m od jego rzutu
    for d in drzwi.get(nm, []):
        n = nazwa_z_drzwi(d['nazwa'])
        if not n:
            continue
        best = None
        for w in wynik:
            if w['rodzaj'] in OGRODZENIA or not (w['lo'][2] - 2 <= d['z'] <= w['hi'][2]):
                continue
            if not (w['lo'][0] - 3 <= d['x'] <= w['hi'][0] + 3 and w['lo'][1] - 3 <= d['y'] <= w['hi'][1] + 3):
                continue
            dist = float(np.hypot(*(w['xy'] - [d['x'], d['y']]).T).min())
            if dist <= 2.5 and (best is None or dist < best[0]):
                best = (dist, w)
        if best and n not in best[1]['nazwy']:
            best[1]['nazwy'].append(n)
    wynik.sort(key=lambda w: (-round(w['lo'][1] / 60), w['lo'][0]))     # rzędami z północy na południe
    pozycje = []
    for w in wynik:
        lo, hi, I, tex, ntri = w['lo'], w['hi'], w['I'], w['tex'], w['ntri']
        roz = (hi - lo).tolist()
        makieta = w['gest'] < MAKIETA
        nazwa = w['nazwy'][0] if w['nazwy'] else w['rodzaj'] + (' (makieta z tła)' if makieta else '')
        miejsce = dict(obszar=nm, lo=[round(float(v), 1) for v in lo], nazwa=nazwa if w['nazwy'] else '')
        podpis = f'{ntri}|{",".join(tex)}|' + ','.join(f'{v:.0f}' for v in sorted(np.round(np.array(roz[:2]) * 2) / 2))             + f'|{roz[2]:.0f}'
        if podpis in sygn:                       # ten sam prefab co wcześniejszy: tylko dopisz miejsce
            b = kat[sygn[podpis]]
            b['kopie'].append(miejsce)
            if w['nazwy'] and not b['z_drzwi']:
                b['nazwa'], b['z_drzwi'] = w['nazwy'][0], True
            continue
        bid = f'{skrot}{len(pozycje) + 1:03d}'
        sygn[podpis] = bid
        T = np.concatenate([i['T'] for i in I])
        C = np.concatenate([kolory_scian(i['tex'], i['uv']) for i in I])
        miniatura(T, C).save(os.path.join(sheet_dir, bid + '.png'))
        pozycje.append(bid)
        kat[bid] = dict(obszar=nm, obszar_pl=obszar_pl, nazwa=nazwa, z_drzwi=bool(w['nazwy']), rodzaj=w['rodzaj'],
                        lo=[round(float(v), 2) for v in lo], hi=[round(float(v), 2) for v in hi],
                        rozmiar=[round(float(v), 1) for v in roz], trojkaty=int(ntri), tekstury=tex,
                        makieta=bool(makieta), gestosc=round(float(w['gest']), 3), wypelnienie=round(float(w['wyp']), 2),
                        kopie=[], wyspy=[[i['w'], i['l']] for i in I])
    print(f'{nm} {obszar_pl}: wysp {len(isl)}, skupisk {len(cls)}, budynków {len(wynik)}, '
          f'różnych {len(pozycje)}', flush=True)
    return pozycje


def arkusz(nm, ids, kat, sheet_dir, cols=8, tw=256):
    rows = (len(ids) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * tw, max(rows, 1) * (tw + 34)), (20, 20, 22))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('arial.ttf', 15)
        font2 = ImageFont.truetype('arial.ttf', 12)
    except OSError:
        font = font2 = ImageFont.load_default()
    for k, bid in enumerate(ids):
        b = kat[bid]
        x, y = k % cols * tw, k // cols * (tw + 34)
        sheet.paste(Image.open(os.path.join(sheet_dir, bid + '.png')), (x, y))
        dr.text((x + 5, y + 4), bid, fill=(255, 220, 80), font=font)
        dr.text((x + 5, y + tw + 2), b['nazwa'][:32], fill=(255, 255, 255), font=font)
        r = b['rozmiar']
        kop = f', x{len(b["kopie"]) + 1} w grze' if b['kopie'] else ''
        dr.text((x + 5, y + tw + 19), f'{r[0]:.0f} x {r[1]:.0f} m, wys. {r[2]:.0f} m, {b["trojkaty"]} tr.{kop}',
                fill=(170, 170, 170), font=font2)
    sheet.save(os.path.join(ARKUSZE, f'{nm}_{OBSZARY[nm][0]}.png'))


def html(kat):
    obs = {}
    for bid, b in kat.items():
        obs.setdefault(b['obszar'], []).append(bid)
    h = ['<!doctype html><meta charset="utf-8"><title>Budynki z gry</title><style>body{background:#16171a;color:#ddd;'
         'font:14px Segoe UI,sans-serif;margin:16px}h2{color:#fc6;margin-top:28px}.g{display:flex;flex-wrap:wrap;gap:8px}'
         '.b{width:200px;background:#222;border-radius:6px;padding:4px}.b img{width:200px;height:200px}.id{color:#fc6;'
         'font-weight:bold}.n{color:#fff}.r{color:#999;font-size:12px}</style>',
         f'<h1>Budynki z obszarów gry: {len(kat)}</h1><p>Id (np. pg012) wpisz przy wyborze. Nazwy z drzwi w grze są '
         'pogrubione na zielono; pozostałe to rodzaj odgadnięty z tekstur i rozmiaru. „Makieta z tła” = uproszczony '
         'budynek widziany tylko z daleka (zza murów).</p>']
    for nm in OBSZARY:
        if nm not in obs:
            continue
        h.append(f'<h2>{OBSZARY[nm][1]} ({nm}): {len(obs[nm])}</h2><div class="g">')
        for bid in obs[nm]:
            b = kat[bid]
            r = b['rozmiar']
            st = ' style="color:#7e7;font-weight:bold"' if b['z_drzwi'] else ''
            g = os.path.join(HERE, 'gra', bid)
            kb = sum(os.path.getsize(os.path.join(g, f)) for f in os.listdir(g)) // 1024 if os.path.isdir(g) else 0
            h.append(f'<div class="b"><img src="{nm}/{bid}.png"><div><span class="id">{bid}</span> '
                     f'<span class="n"{st}>{b["nazwa"]}</span></div><div class="r">{r[0]:.0f} x {r[1]:.0f} m, wys. '
                     f'{r[2]:.0f} m, {b["trojkaty"]} trójkątów'
                     + (f', stoi w grze {len(b["kopie"]) + 1} razy' if b['kopie'] else '')
                     + (f', {kb} KB' if kb else '') + '</div></div>')
        h.append('</div>')
    open(os.path.join(ARKUSZE, 'wszystkie.html'), 'w', encoding='utf-8').write('\n'.join(h))


def main(obszary):
    drzwi = json.load(open(os.path.join(CACHE, 'drzwi.json'), encoding='utf-8'))['drzwi']
    kat = json.load(open(KATALOG, encoding='utf-8')) if os.path.exists(KATALOG) and obszary else {}
    sygn = {}
    for nm in obszary or OBSZARY:
        for k in [k for k, v in kat.items() if v['obszar'] == nm]:
            del kat[k]
        sheet_dir = os.path.join(ARKUSZE, nm)
        os.makedirs(sheet_dir, exist_ok=True)
        for f in os.listdir(sheet_dir):
            os.remove(os.path.join(sheet_dir, f))
        ids = katalog_obszaru(nm, drzwi, kat, sheet_dir, sygn)
        arkusz(nm, ids, kat, sheet_dir)
    kat = dict(sorted(kat.items(), key=lambda kv: (list(OBSZARY).index(kv[1]['obszar']), kv[0])))
    json.dump(kat, open(KATALOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    html(kat)
    print(f'razem {len(kat)} budynków -> {KATALOG}')


if __name__ == '__main__':
    main(sys.argv[1:])
