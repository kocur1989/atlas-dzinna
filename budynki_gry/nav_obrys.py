# -*- coding: utf-8 -*-
r"""Dziura w nawigacji (.wob) w kształcie WIELOKĄTA: obrys podstawy budynku postawionego jako placeable (2026-10-31).

Jak drzewa.nav_cut (ośmiokąt pod pniem), tylko dowolny prosty wielokąt i bez przebudowy całego regionu:
każdy trójkąt nawigacji, który obrys przecina, jest triangulowany SAM (Delaunay + wymuszone krawędzie, navmesh),
z punktami: 3 rogi, przecięcia krawędzi obrysu z jego krawędziami, wierzchołki obrysu w środku; zostają kawałki,
których środek leży poza obrysem. Punkty na krawędzi trójkąta są wspólne z sąsiadem (słownik po parze
wierzchołków), więc siatka zostaje spójna (bez T-złączy). Sąsiad, którego krawędź dostała punkt, choć sam obrysu
nie dotyka, też jest dzielony (bez wycinania). Gdy któryś trójkąt nie da się poprawnie podzielić (suma pól), cała
dziura jest pomijana i siatka zostaje bez zmian.
usage: from nav_obrys import nav_cut_poly"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import navmesh

EPS = 1e-7


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _w_wielokacie(p, P):
    x, y = p
    ins = False
    n = len(P)
    for k in range(n):
        (x1, y1), (x2, y2) = P[k], P[(k + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def _bary(p, a, b, c):
    d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(d) < 1e-14:
        return None
    l1 = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / d
    l2 = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / d
    return l1, l2, 1 - l1 - l2


def _przeciecie(p, q, a, b):
    """odcinki p-q (nawigacja) i a-b (obrys) -> (s na p-q, r na a-b) albo None (równoległe / rozłączne)"""
    d1, d2 = q - p, b - a
    den = _cross(d1, d2)
    if abs(den) < 1e-12:
        return None
    w = a - p
    s = _cross(w, d2) / den
    r = _cross(w, d1) / den
    if EPS < s < 1 - EPS and -1e-9 <= r <= 1 + 1e-9:
        return s, r
    return None


def _dotyka(T, P):
    """trójkąt T (3,2) i wielokąt P mają wspólne WNĘTRZE (nie tylko styk)"""
    c = T.mean(0)
    if _w_wielokacie(c, P):
        return True
    for v in T:
        if _w_wielokacie(v, P):
            # wierzchołek w środku (ale nie na samym brzegu): przesunięty lekko do środka trójkąta też w środku
            if _w_wielokacie(v + (c - v) * 1e-4, P):
                return True
    for v in P:
        l = _bary(v, *T)
        if l is not None and min(l) > 1e-9:
            return True
    for k in range(3):
        for j in range(len(P)):
            h = _przeciecie(T[k], T[(k + 1) % 3], P[j], P[(j + 1) % len(P)])
            if h is not None and 1e-9 < h[1] < 1 - 1e-9:
                return True
    return False


def _delaunay(xy):
    """Delaunay z Qhull (scipy): navmesh.delaunay_np (Bowyer-Watson) gubił trójkąt przy brzegu otoczki, gdy obrys
    leżał cały w środku trójkąta nawigacji (słupek płotu, 2026-11-03) -> [(i, j, k)] przeciwnie do zegara"""
    try:
        from scipy.spatial import Delaunay
    except ImportError:
        return navmesh.delaunay_np([tuple(q) for q in xy])
    out = []
    for a, b, c in Delaunay(np.asarray(xy, np.float64)).simplices.tolist():
        out.append((a, b, c) if _cross(xy[b] - xy[a], xy[c] - xy[a]) > 0 else (a, c, b))
    return out


def nav_cut_poly(V, F, room, f1, f2, P, zref, dz=(-3.0, 4.0)):
    """wytnij wielokąt P (k,2) świata (ziemia na wysokości zref) z nawigacji V (n,3) / F [(a,b,c)] (+ room, f1, f2
    na ścianę, zmieniane w miejscu) -> (V, ok)"""
    P = np.asarray(P, np.float64)
    if len(P) < 3:
        return V, False
    a2 = 0.5 * sum(_cross(P[k], P[(k + 1) % len(P)]) for k in range(len(P)))
    if abs(a2) < 1e-4:
        return V, False
    if a2 < 0:
        P = P[::-1].copy()
    Fa = np.array(F, np.int64)
    T3 = V[Fa]
    lo, hi = P.min(0), P.max(0)
    zm = T3[:, :, 2].mean(1)
    w_pros = ((T3[:, :, 0].max(1) >= lo[0]) & (T3[:, :, 0].min(1) <= hi[0]) & (T3[:, :, 1].max(1) >= lo[1])
              & (T3[:, :, 1].min(1) <= hi[1]))
    kand = np.nonzero(w_pros & (zm > zref + dz[0]) & (zm < zref + dz[1]))[0]
    sasiedzi = np.nonzero(w_pros)[0]               # bez okna wysokości: długi obrys na zboczu (2026-11-03)
    region = [int(i) for i in kand if _dotyka(T3[i, :, :2], P)]
    if not region:
        return V, False
    nowe = []                                       # nowe wierzchołki (xyz)
    base = len(V)
    krawedz = {}                                    # (u, v) u<v -> [(s od u, indeks globalny, xy)]

    def punkty_krawedzi(u, v):
        k = (min(u, v), max(u, v))
        if k not in krawedz:
            p, q = V[k[0]], V[k[1]]
            lst = []
            for j in range(len(P)):
                h = _przeciecie(p[:2], q[:2], P[j], P[(j + 1) % len(P)])
                if h is None or any(abs(h[0] - s) < 1e-6 for s, _, _ in lst):
                    continue
                xyz = p + h[0] * (q - p)
                lst.append((h[0], base + len(nowe), xyz[:2]))
                nowe.append(xyz)
            krawedz[k] = sorted(lst, key=lambda t: t[0])
        lst = krawedz[k]
        return lst if u == k[0] else [(1 - s, g, xy) for s, g, xy in reversed(lst)]

    for i in region:
        for k in range(3):
            punkty_krawedzi(F[i][k], F[i][(k + 1) % 3])
    # sąsiedzi, których krawędź dostała punkt: też do podziału (bez wycinania)
    # aż do skutku: dzielony sąsiad liczy punkty na swoich pozostałych krawędziach, więc i jego sąsiedzi
    kraw_sc = {}
    for i in sasiedzi:
        f = F[i]
        for k in range(3):
            kraw_sc.setdefault((min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3])), []).append(int(i))
    reg = set(region)
    while True:
        nowi = {j for k, lst in krawedz.items() if lst for j in kraw_sc.get(k, [])} - reg
        if not nowi:
            break
        reg |= nowi
        for i in nowi:
            for k in range(3):
                punkty_krawedzi(F[i][k], F[i][(k + 1) % 3])
    wynik = {}
    for i in sorted(reg):
        f = F[i]
        A = V[list(f)]
        pts = [(f[0], A[0]), (f[1], A[1]), (f[2], A[2])]
        brzeg = []
        loc = {}
        wypchniecie = {}                            # punkt na krawędzi -> (krawędź, s): do triangulacji lekko na zewnątrz

        def dodaj(g, xyz):
            if g not in loc:
                loc[g] = len(pts) if g not in (f[0], f[1], f[2]) else [f[0], f[1], f[2]].index(g)
                if loc[g] >= 3:
                    pts.append((g, xyz))
            return loc[g]
        for k in range(3):
            dodaj(f[k], A[k])
        for k in range(3):
            u, v = f[k], f[(k + 1) % 3]
            pk = punkty_krawedzi(u, v)
            seq = [loc[u]] + [dodaj(g, np.array([xy[0], xy[1], 0.0])) for s, g, xy in pk] + [loc[v]]
            for (s_, g, _), li in zip(pk, seq[1:-1]):
                wypchniecie[li] = (k, s_)
            brzeg += list(zip(seq[:-1], seq[1:]))
        for j, pv in enumerate(P):                  # wierzchołki obrysu wewnątrz trójkąta
            l = _bary(pv, A[0][:2], A[1][:2], A[2][:2])
            if l is not None and min(l) > 1e-7:
                g = base + len(nowe)
                nowe.append(np.array([pv[0], pv[1], l[0] * A[0][2] + l[1] * A[1][2] + l[2] * A[2][2]]))
                dodaj(g, nowe[-1])
        xy = np.array([p[1][:2] for p in pts])
        cons = list(brzeg)
        for j in range(len(P)):                     # odcinki obrysu w trójkącie
            a, b = P[j], P[(j + 1) % len(P)]
            d = b - a
            L2 = float(d @ d)
            na = []
            for li, q in enumerate(xy):
                r = float((q - a) @ d) / L2
                if -1e-9 <= r <= 1 + 1e-9 and abs(_cross(d, q - a)) / np.sqrt(L2) < 1e-5:
                    na.append((r, li))
            na.sort()
            for (r1, p1), (r2, p2) in zip(na[:-1], na[1:]):
                mid = (xy[p1] + xy[p2]) / 2
                l = _bary(mid, A[0][:2], A[1][:2], A[2][:2])
                if l is not None and min(l) > 1e-9 and p1 != p2:
                    cons.append((p1, p2))
        if len(pts) == 3:
            wynik[i] = None if not _w_wielokacie(xy.mean(0), P) else []
            continue
        # punkty w jednej linii na krawędzi trójkąta: Bowyer-Watson gubił przy nich kawałek otoczki (pole się nie
        # zgadzało, 5 / 155 obrysów Wilczych Dołów, 2026-11-03) -> triangulacja na punktach wypchniętych o włos na
        # zewnątrz (otoczka ściśle wypukła), trójkąty liczone potem na prawdziwych współrzędnych
        xb = xy.copy()
        cen = A[:, :2].mean(0)
        for li, (k, s_) in wypchniecie.items():
            a_, b_ = A[k][:2], A[(k + 1) % 3][:2]
            n_ = np.array([b_[1] - a_[1], a_[0] - b_[0]])
            n_ /= np.linalg.norm(n_) or 1.0
            if n_ @ (xy[li] - cen) < 0:
                n_ = -n_
            xb[li] = xy[li] + n_ * 1e-3 * np.linalg.norm(b_ - a_) * s_ * (1 - s_)
        tris, _ = navmesh.constrain([tuple(q) for q in xb], _delaunay(xb), cons)
        pole = 0.0
        keep = []
        for t in tris:
            c = xy[list(t)]
            ar = 0.5 * abs(_cross(c[1] - c[0], c[2] - c[0]))
            pole += ar
            if ar > 1e-10 and not _w_wielokacie(c.mean(0), P):
                keep.append(tuple(pts[q][0] for q in t))
        cel = 0.5 * abs(_cross(A[1][:2] - A[0][:2], A[2][:2] - A[0][:2]))
        if abs(pole - cel) > 1e-4 * max(cel, 1.0):
            return V, False                         # nie dało się poprawnie podzielić: bez zmian
        wynik[i] = keep
    V = np.vstack([V, np.array(nowe)]) if nowe else V
    stare = (list(F), list(room), list(f1), list(f2))
    F[:], room[:], f1[:], f2[:] = [], [], [], []
    for i in range(len(stare[0])):
        if i in wynik and wynik[i] is not None:
            for t in wynik[i]:
                F.append(t)
                room.append(stare[1][i]); f1.append(stare[2][i]); f2.append(stare[3][i])
        else:
            F.append(stare[0][i])
            room.append(stare[1][i]); f1.append(stare[2][i]); f2.append(stare[3][i])
    return V, True
