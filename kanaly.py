# -*- coding: utf-8 -*-
r"""Kanały jak w Wyzimie (gl04 / l04): przekrój tunelu wyciągnięty wzdłuż osi -> pliki obszaru (KANALY_PLAN.md).

Krok 1 planu: jeden prosty tunel o przekroju „szerokim” z gl04 do testu w grze (woda dirty_water_ref, chodniki,
brodzenie). Przekrój (pomiar 2026-11-23, kanaly\przekroj_gl04_szeroki.png), x od osi tunelu, z od dna:
  chodniki pdg_kanal na z = 0,8 od ściany (6,2) do 3,7; krawężnik arc_kanalbrzg 3,7..3,2 i skos do dna (2,9, z 0);
  dno trn_dno_02b; ściany pionowe 0,8..6,3 warstwami mur_kanal_02 (do 2,1), mur_kanal_01 (do 5,2), mur_kanal;
  gzyms (półka 6,2 -> 5,1 na 6,3, skos do 4,8 na 7,0) mur_kanal; sklepienie łukowe do 9,8 mur_stdw_02.
  Woda: jedna tafla na z = 0,244 (płaszczyzna węzłów kan_woda_* z gl04), shader dirty_water_ref z liniami gl04,
  fourCC TRUG, render list 14, nazwy tekstur ['_shader_', 'rzeka'], uv1 = xy / 2.
Zejście do wody: na odcinku chodnik po prawej opada pochylnią (13 st.) prawie do dna (z 0,1, pod wodą) i wraca —
tam Geralt wchodzi do kanału. Walkmesh: podłoga nad wodą 15 StoneFloor, pod wodą 6 Water(shallow) (chodliwe, jak
dno gl04), ściany i sklepienie 2 Obscuring. Końce tunelu zamknięte ścianą.
usage: kanaly.py --config <ts> [--podglad plik.png] [--modul]   (mapy\<ts>.json: TILESET, AREA, NAME, MODUL, KANAL)"""
import argparse, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')

WODA_Z = 0.244                       # tafla gl04: płaszczyzna (0, 0, 1, -0.2444)
CHODNIK_Z = 0.8
ZEJSCIE_Z = 0.1                      # chodnik w zejściu: pod wodą, ale nie na dnie (bez zdegenerowanych trójkątów)
POCHYLNIA = 3.0                      # m długości pochylni zejścia (0,7 m w dół = 13 st.)
KROK = 2.0                           # m: odstęp przekrojów wzdłuż tunelu
LM = (22, 25, 24)                    # stała lightmapa: środek jasnych miejsc lightmap L04_sciany* (gl04) to ~20-30
# skala tekstur (m na powtórzenie), zmierzona w gl04
SKALA = {'mur_kanal_01': 3.2, 'mur_kanal_02': 1.8, 'mur_kanal': 3.6, 'pdg_kanal': 2.3, 'arc_kanalbrzg': 1.8,
         'trn_dno_02b': 4.8, 'mur_stdw_02': 4.9, 'arc_kanalmost': 1.6, 'arc_krata': 1.0}
# pasy ścian (gl04, uv kan_scianyC): v rośnie z wysokością i jeden pas = dokładnie jedno powtórzenie w pionie,
# np. mur_kanal_01 v = 0,317 z - 0,638 -> od 2,1 do 5,2 m; tekstura: (dolna krawędź pasa m, wysokość pasa m)
PASY = {'mur_kanal_02': (0.0, 2.1), 'mur_kanal_01': (2.1, 3.1), 'mur_kanal': (5.2, 3.6)}
SHADER_WODY = ['shader dirty_water_ref', 'texture main_texture fx_wodaziel_02', 'texture bump_texture oceanBump2',
               'vector fresnel_params 1.0 5.0 0.1 0.0', 'float bump_density 40.0', 'float wave_amplitude 0.3',
               'vector subwave_speed 0.01 0.008 -0.008 -0.007', 'vector water_color 0.65 0.75 0.5 0.5']
SMIECI, SMIECI_SKALA = 'woda', 5.6       # warstwa śmieci na wodzie (None = bez)
MAT_PODLOGA, MAT_BROD, MAT_SCIANA = 15, 6, 2
SKLEPIENIE = [(4.8, 7.0), (4.0, 8.1), (2.9, 9.0), (1.4, 9.6), (0.0, 9.8)]


def przekroj(zl=CHODNIK_Z, zr=CHODNIK_Z):
    """przekrój „szeroki” jako zamknięta łamana (x, z) przeciwnie do wskazówek patrząc od -y (dno od lewej do prawej,
    prawa ściana w górę, sklepienie, lewa ściana w dół) -> (punkty (k, 2), tekstura odcinka i -> i+1 (k))"""
    P, T = [], []

    def dodaj(p, t):
        P.append(p)
        T.append(t)
    dodaj((-6.2, zl), 'pdg_kanal')
    dodaj((-3.7, zl), 'arc_kanalbrzg')
    dodaj((-3.2, zl), 'arc_kanalbrzg')
    dodaj((-2.9, 0.0), 'trn_dno_02b')
    dodaj((0.0, 0.0), 'trn_dno_02b')     # punkt na osi: granica komórek pokoi nawigacji (x = 0) nie tnie trójkątów
    dodaj((2.9, 0.0), 'arc_kanalbrzg')   # dna (bez niego każdy trójkąt dna był osobnym pokojem — zębata granica co 2 m)
    dodaj((3.2, zr), 'arc_kanalbrzg')
    dodaj((3.7, zr), 'pdg_kanal')
    dodaj((6.2, zr), 'mur_kanal_02')
    dodaj((6.2, 2.1), 'mur_kanal_01')
    dodaj((6.2, 5.2), 'mur_kanal')
    dodaj((6.2, 6.3), 'mur_kanal')
    dodaj((5.1, 6.3), 'mur_kanal')
    for x, z in SKLEPIENIE[:-1]:
        dodaj((x, z), 'mur_stdw_02')
    dodaj(SKLEPIENIE[-1], 'mur_stdw_02')
    for x, z in SKLEPIENIE[-2::-1]:
        dodaj((-x, z), 'mur_stdw_02' if x < 4.8 else 'mur_kanal')
    dodaj((-5.1, 6.3), 'mur_kanal')
    dodaj((-6.2, 6.3), 'mur_kanal')
    dodaj((-6.2, 5.2), 'mur_kanal_01')
    dodaj((-6.2, 2.1), 'mur_kanal_02')
    return np.array(P, np.float64), T


def _v_przekroju(P):
    """współrzędna v tekstury na punktach przekroju: na ścianach pionowych wysokość z (warstwy leżą poziomo
    w tej samej wysokości po obu stronach i w zejściu), gdzie indziej długość łamanej"""
    s = np.zeros(len(P))
    for i in range(1, len(P)):
        s[i] = s[i - 1] + np.linalg.norm(P[i] - P[i - 1])
    return s


ZEJSCIA = [('P', 6.0, 4.0), ('L', -16.0, 4.0)]


def tunel(dlugosc=48.0, zejscia=ZEJSCIA):
    """prosty tunel wzdłuż y od -dlugosc/2 do +dlugosc/2; zejscia = lista (strona 'L'/'P', początek y od środka,
    długość płaskiego dna) -> (V, F, tex, uv, mat, woda Mesh, punkt przybycia, kierunek). Bez zejścia po danej
    stronie chodnik jest wyspą w nawigacji (odcina go 0,8 m krawężnika) — dlatego domyślnie po jednym z każdej"""
    from mdb_write import Mesh
    y0, y1 = -dlugosc / 2, dlugosc / 2
    ys = set(np.linspace(y0, y1, int(math.ceil(dlugosc / KROK)) + 1).round(4))
    lamane = {'L': [], 'P': []}
    for strona, a, dno in zejscia or []:
        lam = [a, a + POCHYLNIA, a + POCHYLNIA + dno, a + 2 * POCHYLNIA + dno]
        assert y0 < lam[0] and lam[-1] < y1, f'zejście {strona} {a} poza tunelem'
        lamane[strona].append(lam)
        ys |= set(np.round(lam, 4))
    ys = np.array(sorted(ys))

    def z_od(strona, y):
        z = CHODNIK_Z
        for lam in lamane[strona]:
            z = min(z, float(np.interp(y, lam, [CHODNIK_Z, ZEJSCIE_Z, ZEJSCIE_Z, CHODNIK_Z])))
        return z
    P0, T = przekroj()
    k = len(P0)
    S0 = _v_przekroju(P0)                 # v z przekroju wzorcowego: w zejściu tekstury nie „pływają”
    V, rings = [], []
    for y in ys:
        P, _ = przekroj(zl=z_od('L', y), zr=z_od('P', y))
        rings.append(len(V) + np.arange(k))
        V += [(x, y, z) for x, z in P]
    V = np.array(V)
    Sx = np.append(S0, S0[-1] + np.linalg.norm(P0[-1] - P0[0]))   # punkt 0 na końcu łamanej (zamknięcie)
    F, tex, uv = [], [], []
    for j in range(len(ys) - 1):
        r0, r1 = rings[j], rings[j + 1]
        for i in range(k):
            i2 = (i + 1) % k
            a, b, c, d = r0[i], r0[i2], r1[i2], r1[i]
            t = T[i]
            sk = SKALA[t]
            if abs(P0[i, 0] - P0[i2, 0]) < 1e-6:                 # ściana pionowa: v = wysokość w pasie
                z0, hp = PASY.get(t, (0.0, sk))
                va, vb, vc, vd = (V[[a, b, c, d], 2] - z0) / hp
            else:
                va = vd = Sx[i] / sk
                vb = vc = Sx[i + 1] / sk
            u0, u1 = V[a, 1] / sk, V[c, 1] / sk
            F += [(a, b, c), (a, c, d)]
            tex += [t, t]
            uv += [[(u0, va), (u0, vb), (u1, vc)], [(u0, va), (u1, vc), (u1, vd)]]
    # końce: wachlarz ze środka przekroju, ściana mur_kanal_01 (uv = x, z)
    for r, start in ((rings[0], True), (rings[-1], False)):
        y = V[r[0], 1]
        c = len(V)
        V = np.vstack([V, [(0.0, y, 4.0)]])
        sk = SKALA['mur_kanal_01']
        z0, hp = PASY['mur_kanal_01']
        for i in range(k):
            i2 = (i + 1) % k
            tri = (c, r[i2], r[i]) if start else (c, r[i], r[i2])
            F.append(tri)
            tex.append('mur_kanal_01')
            uv.append([(V[q, 0] / sk, (V[q, 2] - z0) / hp) for q in tri])
    F = np.array(F, np.int64)
    uv = np.array(uv, np.float64)
    # materiał: podłoga nad wodą 15, pod wodą 6 (brodzenie), reszta 2
    import nowa_mapa as nm
    FN = nm.face_normals(V, F)
    cz = V[F].mean(1)[:, 2]
    podloga = FN[:, 2] >= 0.64
    mat = np.where(podloga, np.where(cz < WODA_Z, MAT_BROD, MAT_PODLOGA), MAT_SCIANA)
    # woda: siatka 2 m na całą szerokość (pod chodnikami schowana), y po długości tunelu
    xs = np.linspace(-6.2, 6.2, 7)
    yw = np.linspace(y0, y1, int(math.ceil(dlugosc / KROK)) + 1)
    GX, GY = np.meshgrid(xs, yw)
    WV = np.stack([GX.ravel(), GY.ravel(), np.full(GX.size, WODA_Z)], -1)
    nx = len(xs)
    WF = []
    for j in range(len(yw) - 1):
        for i in range(nx - 1):
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i
            WF += [(a, b, c), (a, c, d)]
    lo, hi = WV[:, :2].min(0), WV[:, :2].max(0)
    woda = Mesh('kan_woda', WV, np.tile([0, 0, 1.0], (len(WV), 1)), 0.01 + 0.98 * (WV[:, :2] - lo) / (hi - lo).max(),
                WV[:, :2] / 2.0, np.array(WF))
    woda.shader = SHADER_WODY
    woda.shader_textures = ('_shader_', 'rzeka')
    woda.lightmap = ''
    woda.plane = (0.0, 0.0, 1.0, -WODA_Z)
    woda.fourcc = b'TRUG'
    woda.render_list = 14
    # śmieci na wodzie (gl04 kan_woda_syfki): zwykła tekstura 'woda' z alfą (liście, gałązki) 3 mm nad taflą, TRUG,
    # lista 14, podpowiedź przezroczystości 1; uv obrócone ~45 st., ~5,6 m na powtórzenie; lightmapa = stała obszaru
    q = math.radians(45.0)
    suv = np.stack([WV[:, 0] * math.cos(q) - WV[:, 1] * math.sin(q),
                    WV[:, 0] * math.sin(q) + WV[:, 1] * math.cos(q)], -1) / SMIECI_SKALA
    sv = WV + np.array([0.0, 0.0, 0.003])
    smieci = Mesh('kan_smieci', sv, np.tile([0, 0, 1.0], (len(sv), 1)), woda.uv0, suv, np.array(WF), diffuse=SMIECI)
    smieci.fourcc = b'TRUG'
    smieci.render_list = 14
    smieci.transparency_hint = 1
    przybycie = np.array([4.9, y0 + 4.0, CHODNIK_Z])
    return V, F, tex, uv, mat, [woda, smieci], przybycie, (0.0, 1.0)


def _uruchom(args):
    import subprocess, uruchom
    p = subprocess.run(uruchom.polecenie(*args), cwd=HERE, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=uruchom.srodowisko(), creationflags=uruchom.BEZ_OKNA)
    print(p.stdout[-3000:])
    if p.returncode != 0:
        print(p.stderr[-3000:])
        raise SystemExit(f'{os.path.basename(args[0])} nie powiódł się')


def buduj(ts, podglad=None, modul=False):
    import podziemia_mapa as pm
    cfg = json.load(open(os.path.join(HERE, 'mapy', ts + '.json'), encoding='utf-8-sig'))
    k = cfg.get('KANAL', {})
    if 'ziarno' in k:                               # krok 2: sieć kanałów (kanaly_siec.py)
        import kanaly_siec
        kanaly_siec.buduj(ts, cfg, podglad)
        if modul:
            zbuduj_modul(ts, cfg)
        return
    zej = k.get('zejscia', ZEJSCIA)                     # [[strona L/P, początek y od środka, długość dna], ...]
    V, F, tex, uv, mat, woda, przyb, kier = tunel(k.get('dlugosc', 48.0), [tuple(z) for z in zej])
    out = os.path.join(HERE, '_obszary', ts)
    os_tunelu = [float(pm.OFFSET[0]), float(V[:, 1].min() + pm.OFFSET[1]), float(V[:, 1].max() + pm.OFFSET[1])]
    for m_ in woda:
        if not getattr(m_, 'shader', None):
            m_.lightmap = f'{ts}_lm'                 # śmieci: stała lightmapa obszaru
    if not SMIECI:
        woda = woda[:1]
    pm.zbuduj(out, ts, V, F, tex, mat=mat, uv=uv, extra=woda, lm=LM, entry=przyb, face=kier,
              normalne_w_wezle=True, info_extra={'os_tunelu': os_tunelu})
    import mapa_obszaru
    mapa_obszaru.build(ts)
    if podglad:
        render(V, F, tex, uv, podglad, woda=woda)
    print(f'kanał {ts}: tunel {k.get("dlugosc", 48.0)} m, {len(F)} trójkątów; zapisano w {out}')
    if modul:
        zbuduj_modul(ts, cfg)


def zbuduj_modul(ts, cfg):
    """osobny moduł <MODUL>.adv z samym kanałem (start w kanale)"""
    _uruchom([os.path.join(HERE, 'modul', 'budowa_modulu.py'), '--config', ts, '--nazwa', cfg['MODUL']])
    _uruchom([os.path.join(HERE, 'modul', 'kanaly_obszar.py'), '--config', ts])
    sys.path.insert(0, os.path.join(HERE, 'kreator_obszarow'))
    import napraw_modul                             # oct/wob muszą być w module (czysta gra nie czyta ich luzem)
    from sciezki import MODULY
    napraw_modul.napraw(os.path.join(MODULY, cfg['MODUL'] + '.adv'), kopia=False)


# ---------------------------------------------------------------- podgląd (software, z teksturami gry)
_TEX = {}


def _tekstura(name):
    if name not in _TEX:
        img = None
        try:
            import io
            from PIL import Image
            from w1res import ResIndex
            d = ResIndex().get(name, 2033)
            if d:
                img = np.asarray(Image.open(io.BytesIO(d)).convert('RGBA').resize((256, 256)), np.float64)
        except Exception:
            img = None
        _TEX[name] = img if img is not None else np.full((2, 2, 4), 128.0)
    return _TEX[name]


def render(V, F, tex, uv, path, woda=None, kamera=None, cel=None, w=960, h=600, fov=70.0):
    """podgląd z wnętrza: z-bufor, tekstury gry z perspektywą, światło latarki od kamery; woda półprzezroczysta"""
    from PIL import Image
    from mdb_write import Mesh as Mesh_
    kamera = np.array(kamera if kamera is not None else (3.6, V[:, 1].min() + 0.6, 2.4))
    cel = np.array(cel if cel is not None else (-0.5, V[:, 1].max(), 2.0))
    fwd = cel - kamera
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f = 0.5 * w / math.tan(math.radians(fov) / 2)
    img = np.zeros((h, w, 3))
    zb = np.full((h, w), np.inf)
    xx, yy = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)

    def rysuj(Vt, Ft, UVt, texs, alfa=None):
        C = (Vt - kamera) @ np.stack([right, up, fwd], 1)       # kamera: x w prawo, y w górę, z w głąb
        FN = np.cross(Vt[Ft[:, 1]] - Vt[Ft[:, 0]], Vt[Ft[:, 2]] - Vt[Ft[:, 0]])
        FN /= np.maximum(np.linalg.norm(FN, axis=1, keepdims=True), 1e-12)

        def trojkat(c, uvt, n):
            sx = w / 2 + f * c[:, 0] / c[:, 2]
            sy = h / 2 - f * c[:, 1] / c[:, 2]
            x0, x1 = int(max(0, sx.min())), int(min(w, sx.max() + 1))
            y0, y1 = int(max(0, sy.min())), int(min(h, sy.max() + 1))
            if x0 >= x1 or y0 >= y1:
                return
            px, py = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]
            den = (sy[1] - sy[2]) * (sx[0] - sx[2]) + (sx[2] - sx[1]) * (sy[0] - sy[2])
            if abs(den) < 1e-9:
                return
            l0 = ((sy[1] - sy[2]) * (px - sx[2]) + (sx[2] - sx[1]) * (py - sy[2])) / den
            l1 = ((sy[2] - sy[0]) * (px - sx[2]) + (sx[0] - sx[2]) * (py - sy[2])) / den
            l2 = 1 - l0 - l1
            m = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            if not m.any():
                return
            iz = l0 / c[0, 2] + l1 / c[1, 2] + l2 / c[2, 2]          # perspektywa: 1/z liniowo na ekranie
            z = 1 / iz
            m &= z < zb[y0:y1, x0:x1]
            if not m.any():
                return
            u = (l0 * uvt[0, 0] / c[0, 2] + l1 * uvt[1, 0] / c[1, 2] + l2 * uvt[2, 0] / c[2, 2]) * z
            v = (l0 * uvt[0, 1] / c[0, 2] + l1 * uvt[1, 1] / c[1, 2] + l2 * uvt[2, 1] / c[2, 2]) * z
            t = _tekstura(texs[n])
            th, tw = t.shape[:2]
            # jak Direct3D: v = 0 -> pierwszy wiersz pliku DDS (pliki gry są zapisane od dołu obrazka)
            col = t[((v % 1) * th).astype(int) % th, ((u % 1) * tw).astype(int) % tw]
            a_tex = col[..., 3] / 255.0 if col.shape[-1] > 3 else None
            col = col[..., :3]
            swiatlo = (0.25 + 0.75 * abs(float(FN[n] @ fwd))) * np.clip(9.0 / (z + 3.0), 0.12, 1.6)
            col = col * swiatlo[..., None]
            if alfa is None:
                img[y0:y1, x0:x1][m] = col[m]
                zb[y0:y1, x0:x1][m] = z[m]
            else:                                               # alfa 'tex' = kanał alfa tekstury
                al = (a_tex if alfa == 'tex' else np.full(z.shape, alfa))[m][:, None]
                img[y0:y1, x0:x1][m] = img[y0:y1, x0:x1][m] * (1 - al) + col[m] * al

        for n, tri in enumerate(Ft):
            c = C[tri]
            uvt = np.asarray(UVt[n], np.float64)
            za = c[:, 2] < 0.05
            if za.all():
                continue
            if not za.any():
                trojkat(c, uvt, n)
                continue
            # przycięcie płaszczyzną z = 0,05 przed kamerą (długie ściany zaczynają się za kamerą)
            poly = []
            for a in range(3):
                b = (a + 1) % 3
                if not za[a]:
                    poly.append((c[a], uvt[a]))
                if za[a] != za[b]:
                    t_ = (0.05 - c[a, 2]) / (c[b, 2] - c[a, 2])
                    poly.append((c[a] + t_ * (c[b] - c[a]), uvt[a] + t_ * (uvt[b] - uvt[a])))
            for q in range(1, len(poly) - 1):
                trojkat(np.array([poly[0][0], poly[q][0], poly[q + 1][0]]),
                        np.array([poly[0][1], poly[q][1], poly[q + 1][1]]), n)
    rysuj(V, F, uv, tex)
    lista = [woda] if isinstance(woda, Mesh_) else list(woda or [])
    # kolejność: nieprzezroczyste detale (kraty, rzygacze), tafla wody, przezroczyste (śmieci, pajęczyny);
    # węzły z innym shaderem (smugi, strugi, odblaski) podgląd pomija
    def rodzaj(wm):
        sh = getattr(wm, 'shader', None)
        if sh:
            return 1 if any('water' in s for s in sh) else None
        if getattr(wm, 'fourcc', b'') in (b'TRSP', b'TRUG') or getattr(wm, 'transparent', False):
            return 2
        return 0
    for kol in (0, 1, 2):
        for wm in lista:
            if rodzaj(wm) != kol:
                continue
            wuv = wm.uv1[wm.faces].astype(np.float64)
            Vw = wm.verts.astype(np.float64)
            if kol == 1:                                        # tafla: kolor water_color, półprzezroczysta
                _TEX['_woda'] = np.full((2, 2, 3), (0.65 * 255 * 0.55, 0.75 * 255 * 0.55, 0.5 * 255 * 0.55))
                rysuj(Vw, wm.faces, wuv, ['_woda'] * len(wm.faces), alfa=0.55)
            elif kol == 2:                                      # śmieci, pajęczyny: tekstura z alfą
                rysuj(Vw, wm.faces, wuv, [wm.diffuse] * len(wm.faces), alfa='tex')
            else:
                rysuj(Vw, wm.faces, wuv, [wm.diffuse or 'arc_krata'] * len(wm.faces))
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path)
    return path


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Kanały: tunel z przekroju gl04 -> pliki obszaru')
    ap.add_argument('--config', help='mapy\\<ts>.json')
    ap.add_argument('--podglad', help='zapisz podgląd z wnętrza (png)')
    ap.add_argument('--modul', action='store_true', help='zbuduj też moduł <MODUL>.adv z samym kanałem')
    a = ap.parse_args()
    if a.config:
        buduj(a.config, a.podglad, a.modul)
    elif a.podglad:
        V, F, tex, uv, mat, woda, _, _ = tunel()
        render(V, F, tex, uv, a.podglad, woda=woda)
        print('podgląd:', a.podglad)
