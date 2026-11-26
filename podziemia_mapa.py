# -*- coding: utf-8 -*-
r"""Podziemie (dowolna zamknięta siatka 3D z sufitem: jaskinia, kanały, krypta) -> pliki obszaru jak nowa_mapa.py.

Ogólna wersja warsztatowego jaskinia_mapa.py (jaskinia zt_jsk działa w grze, testy 2026-10-28) — wspólna dla
generatora jaskiń (jaskinia_gen.py) i kanałów (kanaly.py). Zostają ustawienia sprawdzone w grze:
  - wierzchołki wspólne w węźle (osobne na trójkąt = „szachownica” przy lampach, test 8)
  - stała ciemna lightmapa (jaskinie gry nie mają wypału, test 5); jedna mała tekstura pod !n/!r/!p/!w
  - podłoga nz >= PODLOGA_NZ -> materiał 4 Stone, reszta 2 Obscuring (kolizja + kamera, jak w g31)
  - nawigacja z podłogi nz >= NAV_NZ, największy spójny kawałek, pokoje = komórki ROOM m dzielone na spójne części
Nowe względem jaskinia_mapa.py: tekstura i materiał walkmesha na KAŻDY trójkąt, UV podane na róg trójkąta (albo rzut
jak w jaskini), dodatkowe węzły (np. woda z liniami shadera) i wejście podane przez wywołującego.

Wejście (współrzędne modelu, środek mapy ~ (0, 0); świat = model + nowa_mapa.OFFSET):
  V (n, 3), F (m, 3)  trójkąty z normalnymi DO WNĘTRZA (przeciwnie do ruchu wskazówek patrząc z wnętrza)
  tex                 m nazw tekstur (diffuse) — kawałek KAWAL x KAWAL m x tekstura = jeden węzeł modelu
  mat                 m materiałów walkmesha (surfacemat.2da) albo None (podłoga 4, reszta 2)
  uv                  (m, 3, 2) UV tekstury na rogach trójkątów (w powtórzeniach) albo None (rzut z wygładzonych
                      normalnych co TEX_REPEAT m, jak w jaskini)
  extra               lista mdb_write.Mesh dokładanych do modelu bez zmian (woda: .shader, .plane, .fourcc, ...)
Wyjście w out: <ts>.mdb/.set/.oct/.wob, <ts>_lm!*.dds, <ts>_wm!*.dds, <ts>_info.json (entry, face, half, step),
<ts>_wysokosci.npy (dla mapa_obszaru.py: podłoga z nawigacji, poza podziemiem skała 8 m wyżej)."""
import json, math, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nowa_mapa as nm
import mdb_transplant, wob as wobmod
from mdb_write import Mesh

KAWAL = 48.0                        # m: bok kawałka siatki (gl36 ma 49 węzłów-gospodarzy, gl39 100)
TEX_REPEAT = 4.0                    # m na powtórzenie tekstury przy rzucie (uv=None)
WYGLADZ_RZUT = 40                   # wygładzenie normalnych do wyboru osi rzutu (test 9: inaczej tekstura „w trójkąty”)
PODLOGA_NZ = 0.64                   # ~50 st.: walkmesh 4 Stone, reszta 2 Obscuring
NAV_NZ = 0.72                       # ~44 st.: nawigacja
ROOM = 16.0
STALA_LM = (5, 5, 8)                # jaskinia: test 7 (09:31) na prośbę użytkownika
LM_PX = 256                         # bok stałej lightmapy (jednolita, więc wystarczy mała)
MAT_STONE, MAT_OBSC = 4, 2
LIMIT_WALK = 131000                 # walkmesh: powyżej silnik się wysypuje (zt_gk1 / Ziarno prawdy)
OFFSET = nm.OFFSET


def wygladz(L, F, n):
    """uśrednia wartość wierzchołka z sąsiadami (po krawędziach trójkątów), n razy"""
    nv = len(L)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=nv).astype(np.float64)
    for _ in range(n):
        s = np.zeros_like(L)
        np.add.at(s, e[:, 0], L[e[:, 1]])
        L = 0.5 * L + 0.5 * s / np.maximum(deg, 1)[:, None]
    return L


def normalne_wierzcholkow(V, F):
    """normalne wierzchołków ważone polem trójkątów"""
    cr = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], cr)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def dds_dxt1_bez_mip(img):
    """lightmapa bez mipmap (mipmapy atlasu jaskini mieszały sąsiednie komórki, test 2026-10-28)"""
    import struct
    h, w = img.shape[:2]
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0x81007, h, w, w * h // 2, 0, 0)
    head += struct.pack('<2I4s5I', 32, 4, b'DXT1', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return head + nm._dxt1_level(img.astype(np.float64))


def mapa_wysokosci(path, nav_v, nav_f, half):
    """<ts>_wysokosci.npy dla mapa_obszaru.py: podłoga z nawigacji na siatce 1 m (najwyższe piętro), poza podziemiem
    skała 8 m nad najwyższą podłogą (cieniowanie urwisk rysuje wtedy obrys)"""
    from PIL import Image, ImageDraw
    n = int(2 * half) + 1
    s = 2 * half / (n - 1)
    img = Image.new('F', (n, n), -1e9)
    dr = ImageDraw.Draw(img)
    for k in np.argsort(nav_v[nav_f].mean(1)[:, 2]):          # od dołu: wyższe piętro nadpisuje
        a, b, c = nav_f[k]
        z = float(nav_v[[a, b, c], 2].mean())
        dr.polygon([((nav_v[j, 0] + half) / s, (nav_v[j, 1] + half) / s) for j in (a, b, c)], fill=z)
    H = np.asarray(img, np.float64).copy()
    floor = H > -1e8
    H[~floor] = H[floor].max() + 8.0
    np.save(path, H)                                          # wiersz 0 = y -half, jak w nowa_mapa


def _wezly(V, N, F, tex, uv, ts, normalne_w_wezle=False, lm_rzut=None, lm_off=None):
    """siatka -> lista Mesh: klucz węzła = (kawałek XY, tekstura); wierzchołek rozdzielony tylko tam, gdzie stykają się
    trójkąty o różnym UV (uv podane) albo o różnym rzucie (uv=None); normalne_w_wezle: normalne liczone z trójkątów
    węzła (ostra krawędź na styku tekstur, np. ściana / chodnik w kanałach), inaczej z całej siatki"""
    FN = nm.face_normals(V, F)
    cen = V[F].mean(1)
    lo = cen[:, :2].min(0)
    kx = np.floor((cen[:, 0] - lo[0]) / KAWAL).astype(np.int64)
    ky = np.floor((cen[:, 1] - lo[1]) / KAWAL).astype(np.int64)
    nazwy, tid = np.unique(np.asarray(tex, dtype=object).astype(str), return_inverse=True)
    if uv is None:
        NS = wygladz(N.copy(), F, WYGLADZ_RZUT)
        FA = np.abs(NS[F].mean(1)).argmax(1)                  # oś rzutu tekstury na trójkąt
    key = (ky * 1000 + kx) * len(nazwy) + tid
    meshes = []
    for k in np.unique(key):
        fi = np.where(key == k)[0]
        if uv is None:
            vk = np.stack([F[fi].ravel(), np.repeat(FA[fi], 3)], -1).astype(np.float64)
        else:
            vk = np.concatenate([F[fi].ravel()[:, None].astype(np.float64),
                                 np.round(uv[fi].reshape(-1, 2), 4)], 1)
        if lm_off is not None and lm_rzut is not None:     # krypty: przesunięcie próbki lightmapy na trójkąt (xy)
            vk = np.concatenate([vk, np.repeat(np.round(np.asarray(lm_off, np.float64)[fi], 3), 3, axis=0)], 1)
        uk, first, inv = np.unique(vk, axis=0, return_index=True, return_inverse=True)
        inv = inv.ravel()
        vid = uk[:, 0].astype(np.int64)
        verts, norms = V[vid], N[vid]
        if normalne_w_wezle:
            norms = normalne_wierzcholkow(verts, inv.reshape(-1, 3))
        if uv is None:
            vax = uk[:, 1].astype(np.int64)
            pick = np.array([[1, 2], [0, 2], [0, 1]])[vax]
            uv1 = np.take_along_axis(verts, pick, 1) / TEX_REPEAT
        else:
            uv1 = uk[:, 1:3]
        lo2, span = verts[:, :2].min(0), max(1e-6, float(np.ptp(verts[:, :2], 0).max()))
        uv0 = 0.01 + 0.98 * (verts[:, :2] - lo2) / span       # stała lightmapa: rzut z góry na ramkę węzła
        if lm_rzut is not None:                               # lightmapa-obraz: rzut z góry na cały obszar
            if lm_off is not None:                            # ściana bierze światło sprzed siebie, nie zza siebie
                vo = verts.copy()
                vo[:, :2] += uk[:, -2:]
                uv0 = _rzut_lm(vo, *lm_rzut)
            else:
                uv0 = _rzut_lm(verts, *lm_rzut)
        meshes.append(Mesh(f'podziemie_{len(meshes):02d}', verts, norms, uv0, uv1, inv.reshape(-1, 3),
                           diffuse=nazwy[k % len(nazwy)], lightmap=f'{ts}_lm'))
    return meshes


def _rzut_lm(verts, half, px):
    return np.stack([nm.lm_uv(verts[:, 0], -half, 2 * half, px), nm.lm_uv(verts[:, 1], -half, 2 * half, px)], -1)


def zbuduj(out, ts, V, F, tex, mat=None, uv=None, N=None, extra=(), lm=STALA_LM, entry=None, face=(0.0, 1.0),
           info_extra=None, sprawdz_objetosc=True, normalne_w_wezle=False, wypisz=print, nav=None, room=ROOM,
           lm_off=None):
    """lm: stały kolor (r, g, b) albo obraz (k, k, 3) lightmapy całego obszaru (kanały, krok 3): wiersz 0 = y -half,
    rzut z góry na kwadrat [-half, half] (half jak niżej: pół boku w górę do wielokrotności 32 m); tym samym obrazem
    jest wtedy lightmapa walkmesha (oświetlenie postaci) i rzutem uv0 węzłów oraz dodatkowych węzłów z lightmapą
     '<ts>_lm'"""
    """buduje pliki obszaru podziemia w out (opis w nagłówku modułu) -> słownik info (to samo co <ts>_info.json)"""
    t0 = time.time()
    os.makedirs(out, exist_ok=True)
    nm.TILESET = ts                                           # make_set
    nm.TRAWA = None
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    assert len(tex) == len(F), f'tekstur {len(tex)} != trójkątów {len(F)}'
    assert len(F) <= LIMIT_WALK, f'walkmesh {len(F)} trójkątów > {LIMIT_WALK}'
    N = normalne_wierzcholkow(V, F) if N is None else np.asarray(N, np.float64)
    if uv is not None:
        uv = np.asarray(uv, np.float64).reshape(len(F), 3, 2)
    FN = nm.face_normals(V, F)
    if sprawdz_objetosc:
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        vol = float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6)
        assert vol < 0, f'objętość {vol:.0f} > 0: normalne na zewnątrz skorupy (mają patrzeć do wnętrza)'
    wmats = np.where(FN[:, 2] >= PODLOGA_NZ, MAT_STONE, MAT_OBSC) if mat is None else np.asarray(mat, np.int64)
    for fn in os.listdir(out):
        if fn.lower().endswith('.dds'):
            os.remove(os.path.join(out, fn))

    # ---- model
    obraz = np.ndim(lm) == 3
    half = float(math.ceil((np.abs(V[:, :2]).max() + 1.0) / 32.0) * 32.0)
    lm_img = np.asarray(lm, np.float64) if obraz else np.tile(np.array(lm, np.float64), (LM_PX, LM_PX, 1))
    px = lm_img.shape[0]
    rzut = (half, px) if obraz else None
    # lm_off (m, 2): przesunięcie xy próbki lightmapy-obrazu na trójkąt (krypty: ściany 0,6 m w głąb pomieszczenia —
    # przy cienkiej ścianie rzut z góry brał światło z sąsiedniego korytarza, test 2026-11-24); domyślnie bez zmian
    meshes = _wezly(V, N, F, tex, uv, ts, normalne_w_wezle, lm_rzut=rzut, lm_off=lm_off) + list(extra)
    if obraz:
        for m_ in extra:
            if getattr(m_, 'lightmap', '') == f'{ts}_lm':
                m_.uv0 = _rzut_lm(np.asarray(m_.verts, np.float64), half, px).astype(np.float32)
    files = {}
    d = dds_dxt1_bez_mip(lm_img)
    for t in 'nrpw':                                         # te same pod każdą porą (podziemie nie ma słońca)
        files[f'{ts}_lm!{t}.dds'] = d

    # ---- walkmesh = cała skorupa
    # pół boku w górę do wielokrotności 32 m: skala mapy obszaru wychodzi wtedy 0.07 * k (kalibracja mapa_obszaru)
    WUV0 = _rzut_lm(V, half, px)
    wd = nm.dds_rgb24(lm_img)
    for t in 'nrpw':
        files[f'{ts}_wm!{t}.dds'] = wd
    walk = Mesh('walkmesh', V, N, WUV0, None, F, wmats, lightmap=f'{ts}_wm')
    base = 'gl36' if len(meshes) <= 49 else 'gl39'          # gl36: 49 gospodarzy, gl39: 100 (większy plik)
    data, inf = mdb_transplant.transplant(ts, walk, meshes, base=base, day_night=nm.DAY_NIGHT)
    files[f'{ts}.mdb'] = data
    files[f'{ts}.set'] = nm.make_set()
    files[f'{ts}.oct'] = nm.make_oct(V, F)

    # ---- nawigacja z podłogi (albo gotowa z wywołującego: nav=(nav_v, nav_f) w układzie modelu — jaskinia_buduj.py
    # daje rzadką siatkę co 1 m jak w plenerze; z gęstej siatki jaskini pokoje miały do 1600 trójkątów i zębate
    # przejścia, Geralt stawał na granicy pokoju, test 2026-11-24; g31 gry: do 126 trójkątów na pokój)
    if nav is not None:
        nav_v, nav_f = np.asarray(nav[0], np.float64), np.asarray(nav[1], np.int64)
        dropped = 0
    else:
        nav_i = np.where(FN[:, 2] >= NAV_NZ)[0]
        nf = F[nav_i]
        comp = nm.components(nf)
        big = np.bincount(comp).argmax()
        dropped = int((comp != big).sum())
        nf = nf[comp == big]
        used = np.unique(nf)
        remap = -np.ones(len(V), np.int64)
        remap[used] = np.arange(len(used))
        nav_v, nav_f = V[used], remap[nf]
    c3 = nav_v[nav_f].mean(1)
    cell = (np.floor((c3[:, 0] + half) / room) * 1000 + np.floor((c3[:, 1] + half) / room)).astype(np.int64)
    room = np.zeros(len(nav_f), np.int64)
    rid = 0
    for cc in np.unique(cell):
        ii = np.where(cell == cc)[0]
        sub = nm.components(nav_f[ii])
        for s in np.unique(sub):
            room[ii[sub == s]] = rid
            rid += 1
    assert rid <= 1024, f'{rid} pokoi nawigacji > 1024'
    files[f'{ts}.wob'] = nm.make_wob(nav_v, nav_f, room, V, F, wmats)

    # ---- wejście: najbliższy środek trójkąta nawigacji
    p = np.zeros(3) if entry is None else np.asarray(entry, np.float64)
    arrive = c3[int(np.argmin(np.linalg.norm(c3 - p, axis=1)))]
    f2 = np.asarray(face, np.float64)[:2]
    f2 = f2 / max(1e-9, np.linalg.norm(f2))
    info = {'entry': (arrive + OFFSET).round(3).tolist(), 'face': f2.round(3).tolist(), 'tileset': ts,
            'half': half, 'step': 1.0}
    info.update(info_extra or {})
    with open(os.path.join(out, f'{ts}_info.json'), 'w') as fh:
        json.dump(info, fh)
    mapa_wysokosci(os.path.join(out, f'{ts}_wysokosci.npy'), nav_v, nav_f, half)
    for name, dd in files.items():
        with open(os.path.join(out, name), 'wb') as fh:
            fh.write(dd)
    w = wobmod.Wob(files[f'{ts}.wob'])
    mats, ile = np.unique(wmats, return_counts=True)
    wypisz(f'model {ts}: {len(meshes)} węzłów ({len(extra)} dodatkowych), szkielet {inf["base"]}, {len(F)} trójkątów, '
           f'mdb {len(data) / 2**20:.1f} MB, wymiary {np.ptp(V, 0).round(1).tolist()} m')
    wypisz('walkmesh: ' + ', '.join(f'mat {m_}: {n_}' for m_, n_ in zip(mats, ile)))
    wypisz(f'nawigacja: {len(w.nav_f)} trójkątów, {len(w.rooms)} pokoi, odrzucone wysepki {dropped} trójkątów; '
           f'przybycie {info["entry"]}; czas {time.time() - t0:.1f} s')
    return info
