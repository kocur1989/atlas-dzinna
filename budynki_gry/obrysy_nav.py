# -*- coding: utf-8 -*-
r"""Obrysy budynków z gry poprawione nawigacją oryginalnego obszaru (test w grze 2026-11-23: pod daszkiem przed
drzwiami Domu Wielebnego nie dało się wejść, w grze można).

eksport.py liczy obrys budynku z jego ścian (0,2–2,2 m nad terenem) jako wypukłą otoczkę, więc ganek pod piętrem,
wiata czy podcień przed drzwiami trafia do obrysu i nowa_mapa wycina tam nawigację. Tu dla każdego budynku:
  - siatka 0,25 m na obszarze otoczki,
  - ściany modelu (trójkąty 0,2–2,2 m, z zapasem 1 kratki) zostają zawsze zablokowane,
  - kratki otoczki, które w ORYGINALNYM obszarze leżą na nawigacji (twarze nawigacji na wysokości terenu budynku)
    i łączą się (przez takie kratki) z otoczeniem budynku -> otwarte,
  - wnętrza zamknięte ścianami zostają zablokowane, nawet jeśli oryginał ma tam nawigację (podłoga domu).
Oryginalna nawigacja tylko ODBLOKOWUJE — nigdy nie dokłada blokady (sąsiednie budynki, skarpy w oryginale).
Wynik: obrys.json 'obrysy' = prostokąty kratek (wiersze scalone), stara otoczka zostaje w 'obrysy_otoczka';
'podesty' = poziome trójkąty modelu (ganki, stopnie schodów), po których w oryginale się chodzi, w układzie budynku
(ponowne uruchomienie liczy od niej).
usage: obrysy_nav.py [id ...]          (bez argumentów: wszystkie budynki z katalog.json)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for p in (EKS, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
sys.stdout.reconfigure(encoding='utf-8')
import katalog as K

KR = 0.25                          # m: kratka
WYS = (0.2, 2.2)                   # m nad terenem: ściany blokujące


def _w_trojkatach(X, Y, T):
    """kratki (środki X, Y) pokryte rzutem którejś z twarzy T (n, 3, 3)"""
    m = np.zeros(X.shape, bool)
    for t in T:
        a, b, c = t[:, :2]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d
        l2 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
        m |= (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
    return m


def _sciany(V, F, lo, shape, poklad=None):
    """kratki, przez które przechodzi ściana modelu na wysokości WYS (bez poziomych podłóg i niskich stopni);
    poklad: (shape) wysokość podestu w kratce (-inf bez) - ściana poniżej podestu (fartuch ganku, policzek schodów)
    nie blokuje"""
    occ = np.zeros(shape, bool)
    T = V[F]
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nz = np.abs(nrm[:, 2]) / np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
    wys = T[..., 2].max(1) - T[..., 2].min(1)
    for t, nz_, h_ in zip(T, nz, wys):
        if t[:, 2].max() <= WYS[0] or t[:, 2].min() >= WYS[1]:
            continue
        if nz_ > 0.9 or (h_ < 0.35 and t[:, 2].max() < 1.6):   # podłoga ganku, stopnie (podstopnice): nie ściana
            continue
        n = int(max(np.linalg.norm(t[1] - t[0]), np.linalg.norm(t[2] - t[0]), np.linalg.norm(t[2] - t[1])) / (KR / 2)) + 2
        u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n))
        ok = u + v <= 1
        p = t[0] + u[ok, None] * (t[1] - t[0]) + v[ok, None] * (t[2] - t[0])
        p = p[(p[:, 2] > WYS[0]) & (p[:, 2] < WYS[1])]
        ij = np.floor((p[:, :2] - lo) / KR).astype(int)
        ok = (ij[:, 0] >= 0) & (ij[:, 1] >= 0) & (ij[:, 0] < shape[1]) & (ij[:, 1] < shape[0])
        if poklad is not None:
            ok[ok] &= p[ok, 2] > poklad[ij[ok, 1], ij[ok, 0]] + 0.08
        occ[ij[ok, 1], ij[ok, 0]] = True
    return occ


def _prostokaty(m, lo):
    """maska kratek -> prostokąty [[x, y] x 4]: odcinki w wierszach, te same odcinki w kolejnych wierszach scalone"""
    out, otwarte = [], {}
    for j in range(m.shape[0] + 1):
        biegi = set()
        if j < m.shape[0]:
            xs = np.nonzero(m[j])[0]
            for run in np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1) if len(xs) else []:
                biegi.add((int(run[0]), int(run[-1]) + 1))
        for b in list(otwarte):
            if b not in biegi:
                j0 = otwarte.pop(b)
                x0, x1 = lo[0] + b[0] * KR, lo[0] + b[1] * KR
                y0, y1 = lo[1] + j0 * KR, lo[1] + j * KR
                out.append([[round(x0, 2), round(y0, 2)], [round(x1, 2), round(y0, 2)],
                            [round(x1, 2), round(y1, 2)], [round(x0, 2), round(y1, 2)]])
        for b in biegi:
            otwarte.setdefault(b, j)
    return out


def popraw(bid, o, nav, V, F):
    """obrys.json budynku -> (nowe obrysy albo None bez zmian, liczba otwartych kratek)"""
    from scipy import ndimage
    import strefy
    polys = o.get('obrysy_otoczka', o['obrysy'])
    if not polys:
        return None, 0, []
    P = np.vstack([np.array(p, float) for p in polys])
    lo = np.floor((P.min(0) - 1.0) / KR) * KR
    hi = P.max(0) + 1.0
    nx, ny = int(np.ceil((hi[0] - lo[0]) / KR)), int(np.ceil((hi[1] - lo[1]) / KR))
    xs, ys = lo[0] + (np.arange(nx) + 0.5) * KR, lo[1] + (np.arange(ny) + 0.5) * KR
    X, Y = np.meshgrid(xs, ys)
    pelny = np.zeros(X.shape, bool)
    for p in polys:
        pelny |= strefy.in_poly(X, Y, p)
    nv, nf = nav
    pkt = np.array(o['punkt_w_obszarze'], float)
    T = nv[nf] - pkt
    c = T.mean(1)
    blisko = (c[:, 0] > lo[0] - 3) & (c[:, 0] < hi[0] + 3) & (c[:, 1] > lo[1] - 3) & (c[:, 1] < hi[1] + 3) \
        & (np.abs(c[:, 2]) < 1.0)                     # nawigacja na wysokości terenu budynku (nie piętro, nie dach)
    chodliwe = _w_trojkatach(X, Y, T[blisko])
    # pokłady: poziome ściany modelu 0,08-1,6 m, nad którymi oryginalna nawigacja biegnie na tej samej wysokości
    # (±0,2 m) - podłoga ganku, stopnie schodów; ławki i stoły odpadają
    MT = V[F]
    nrm = np.cross(MT[:, 1] - MT[:, 0], MT[:, 2] - MT[:, 0])
    pole = np.linalg.norm(nrm, axis=1) / 2
    nz_ = np.abs(nrm[:, 2]) / np.maximum(2 * pole, 1e-12)
    zc = MT[..., 2].mean(1)
    Tn = T[blisko]
    pokl = []
    poklad = np.full(X.shape, -np.inf)
    for fi in np.nonzero((nz_ > 0.95) & (zc > 0.08) & (zc < 1.6) & (pole > 0.005))[0]:
        cx_, cy_ = MT[fi, :, :2].mean(0)
        a_, b_, c_ = Tn[:, 0, :], Tn[:, 1, :], Tn[:, 2, :]
        d = (b_[:, 1] - c_[:, 1]) * (a_[:, 0] - c_[:, 0]) + (c_[:, 0] - b_[:, 0]) * (a_[:, 1] - c_[:, 1])
        dd = np.where(np.abs(d) > 1e-12, d, 1.0)
        l1 = ((b_[:, 1] - c_[:, 1]) * (cx_ - c_[:, 0]) + (c_[:, 0] - b_[:, 0]) * (cy_ - c_[:, 1])) / dd
        l2 = ((c_[:, 1] - a_[:, 1]) * (cx_ - c_[:, 0]) + (a_[:, 0] - c_[:, 0]) * (cy_ - c_[:, 1])) / dd
        w = (np.abs(d) > 1e-12) & (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
        if not w.any():
            continue
        zn = l1[w] * a_[w, 2] + l2[w] * b_[w, 2] + (1 - l1[w] - l2[w]) * c_[w, 2]
        if np.abs(zn - zc[fi]).min() < 0.2:
            pokl.append(fi)
            m_ = _w_trojkatach(X, Y, MT[fi][None])
            poklad[m_] = np.maximum(poklad[m_], zc[fi])
    # ściany bez zapasu (test 2026-11-23 (5): pas 0,75 m przy ścianach = kolizja „po bokach” pod gankiem)
    sciany = _sciany(V, F, lo, X.shape, poklad)
    # oryginał ma nawigację także na podłodze wnętrza, połączoną z dworem przez otwór drzwi (w grze zamyka go
    # obiekt drzwi): na czas sprawdzania łączności otwór drzwi jest zaporą (koło 0,9 m), potem jego zewnętrzna
    # połowa (od środka budynku) wraca jako otwarta
    zapora = np.zeros(X.shape, bool)
    zewn_pol = np.zeros(X.shape, bool)
    c0 = np.array(o.get('srodek', [0.0, 0.0]), float)
    for dd in o.get('drzwi', []):
        dp = np.array([dd['x'], dd['y']], float)
        k = np.hypot(X - dp[0], Y - dp[1]) < 0.9
        zapora |= k
        na_zewn = dp - c0
        zewn_pol |= k & (((X - dp[0]) * na_zewn[0] + (Y - dp[1]) * na_zewn[1]) > 0)
    kand = pelny & ~sciany & chodliwe
    pas = ndimage.binary_dilation(sciany)           # zapora łączności: ściana z zapasem 1 kratki (cienka ściana na
    lab, _ = ndimage.label((kand & ~zapora & ~pas) | ~pelny)   # skos nie przepuszcza wnętrza na zewnątrz), 4-sąsiedztwo
    zewn = set(np.unique(lab[~pelny])) - {0}
    otwarte = kand & ~zapora & ~pas & np.isin(lab, list(zewn))
    otwarte |= kand & pas & ndimage.binary_dilation(otwarte)  # zapas przy ścianie od strony dworu wraca (kolizja
                                                               # tuż przy ścianie, nie 0,5 m przed nią)
    otwarte |= kand & zewn_pol & ndimage.binary_dilation(otwarte | ~pelny, iterations=4)
    # podesty i schody: pokłady na otwartych kratkach (albo tuż za obrysem) -> nowa_mapa podnosi tam nawigację
    # i dokłada kolizję (test 2026-11-23 (5): Geralt wpadał w ganek)
    otw_d = ndimage.binary_dilation(otwarte | ~pelny, iterations=1)
    podesty = []
    for fi in pokl:
        cx_, cy_ = MT[fi, :, :2].mean(0)
        i, j = int((cx_ - lo[0]) / KR), int((cy_ - lo[1]) / KR)
        if 0 <= j < ny and 0 <= i < nx and otw_d[j, i]:
            podesty.append([[round(float(q), 3) for q in v] for v in MT[fi]])
    if otwarte.sum() < 4 and not podesty:              # mniej niż 0,25 m²: bez zmian
        return None, 0, []
    return _prostokaty(pelny & ~otwarte, lo), int(otwarte.sum()), podesty


def main(ids=None):
    import area_patch
    kat = json.load(open(K.KATALOG, encoding='utf-8'))
    po_obszarach = {}
    for bid in ids or kat:
        p = os.path.join(HERE, 'gra', bid, 'obrys.json')
        if bid in kat and os.path.isfile(p):
            po_obszarach.setdefault(kat[bid]['obszar'], []).append((bid, p))
    zmienione = razem = 0
    for obszar, lst in sorted(po_obszarach.items()):
        try:
            e = area_patch.open_area(obszar)
            nav = (np.array(e.wob.nav_v, float), np.array([f[:3] for f in e.wob.nav_f]))
        except Exception as ex:                        # obszar bez nawigacji: obrysy bez zmian
            print(f'{obszar}: bez nawigacji ({ex})')
            continue
        for bid, p in lst:
            o = json.load(open(p, encoding='utf-8'))
            razem += 1
            if not o.get('punkt_w_obszarze'):
                continue
            npz = os.path.join(K.CACHE, 'blender', bid + '.npz')
            if not os.path.isfile(npz):
                continue
            d = np.load(npz)
            nowe, n, podesty = popraw(bid, o, nav, d['v'].astype(float), d['f'])
            o.setdefault('obrysy_otoczka', o['obrysy'])
            o['obrysy'] = nowe if nowe is not None else o['obrysy_otoczka']
            o['podesty'] = podesty                     # trójkąty [[x, y, z] x 3] w układzie budynku (z nad terenem)
            json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            if nowe is not None:
                zmienione += 1
                print(f'{bid} {o["nazwa"]}: otwarte {n * KR * KR:.1f} m² (ganek / podcień / wiata)'
                      + (f', podesty {len(podesty)} trójkątów' if podesty else ''))
    print(f'gotowe: obrysy poprawione w {zmienione} z {razem} budynków')


if __name__ == '__main__':
    main(sys.argv[1:] or None)
