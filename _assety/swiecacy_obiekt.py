r"""Meshy model -> glowing placeable for the adventure (2026-10-28; first: the green crystal cluster).

Like the game's own glowing crystal (fx_krysztal01 = 'Render MDL' fx_gem_002 + 'Light 1' + sparks 'Iskry'):
  <name>.mdb      our mesh on the fx_gem_002 skeleton (obiekt_write.py), shader normalmap_selfil (as the cutscene
                  cards: tex + normalmap + selfIllumMap added on top, selfIllumStrength) so only the crystals glow
                  and the rock base stays lit by the scene,
  <name>.dds      diffuse (Meshy base colour), <name>_n.dds normal map (Meshy = OpenGL, green flipped for the game's
                  T = dP/du, B = dP/dv with v down), alpha = specular from (1 - roughness),
  <name>_s.dds    self-illumination = diffuse x crystal mask (green dominance of the base colour),
  <name>.wfx      copy of fx_krysztal01: ModelFile -> ours, sparks off (birth rate 0), light colour / radius ours,
                  light raised to the middle of the model, steady multiplier during 'Cast' (the placeable's phase),
  <name>.utp      the game's fx_lightslives01 template with EffectName = ours (as add_ognik.py).
Output folder: _assety\<name>\gra. Install with instaluj_obiekt.py.
Colour variants (WARIANTY): the same mesh as 'baza', its crystal (the base's glow mask) recoloured to 'kolor', own
light; files in <folder>\gra_<name>, so one Meshy model gives a crystal in any colour.
usage: swiecacy_obiekt.py [name ...]   (config in OBIEKTY; swieci=False -> plain normalmap shader, no _s, dark light)"""
import os, re, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import gff, bif_get
from add_ognik import get_wfx
from dds_zapis import dds_dxt5
from obiekt_write import build
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')
Image.MAX_IMAGE_PIXELS = None

OBIEKTY = {
    'zw_krz_ziel01': dict(
        folder='krysztal_zielony', nazwa_pl='Kryształ zielony', nazwa_en='Green crystal',
        tekstura=2048, swiecenie=1024,
        moc=0.9,                              # selfIllumStrength
        maska=(0.06, 0.22),                   # green dominance G - max(R, B): 0 below the first, 1 above the second
        swiatlo=(0.25, 0.95, 0.45), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),   # of the model's height
    # kanaly: mask = mean of these channels - max of the others ('jasnosc' = luminance, for colourless quartz)
    'zw_krz_fiol01': dict(
        folder='krysztal_ametyst', nazwa_pl='Kryształ fioletowy', nazwa_en='Amethyst crystal',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rb', maska=(0.10, 0.30),
        swiatlo=(0.70, 0.35, 1.00), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_nieb01': dict(
        folder='krysztal_niebieski', nazwa_pl='Kryształ niebieski', nazwa_en='Blue crystal',
        tekstura=2048, swiecenie=1024, moc=1.2, kanaly='gb', maska=(0.10, 0.30),
        swiatlo=(0.30, 0.70, 1.00), zasieg=8.0, mnoznik=2.4, wysokosc_swiatla=0.55),
    'zw_krz_kwar01': dict(
        folder='krysztal_kwarc', nazwa_pl='Kryształ kwarcu', nazwa_en='Quartz crystal',
        tekstura=2048, swiecenie=1024, moc=0.8, kanaly='jasnosc', maska=(0.55, 0.85),
        swiatlo=(0.85, 0.90, 1.00), zasieg=7.0, mnoznik=1.6, wysokosc_swiatla=0.55),
    'zw_krz_zlot01': dict(
        folder='krysztal_zloty', nazwa_pl='Kryształ złoty', nazwa_en='Golden crystal',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rg', maska=(0.15, 0.35),
        swiatlo=(1.00, 0.70, 0.30), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    # 2026-10-31: 16 more of the user's Meshy crystals (made 2026-10-29), templates only, lights as strengthened 10-28
    'zw_krz_nieb02': dict(
        folder='krysztal_nieb_klaster', nazwa_pl='Kryształy niebieskie, gromada', nazwa_en='Blue crystal cluster',
        tekstura=2048, swiecenie=1024, moc=1.2, kanaly='gb', maska=(0.10, 0.30),
        swiatlo=(0.30, 0.70, 1.00), zasieg=8.0, mnoznik=2.4, wysokosc_swiatla=0.55),
    'zw_krz_nieb03': dict(
        folder='krysztal_nieb_r1', nazwa_pl='Kryształ niebieski 3', nazwa_en='Blue crystal 3',
        tekstura=2048, swiecenie=1024, moc=1.2, kanaly='gb', maska=(0.10, 0.30),
        swiatlo=(0.30, 0.70, 1.00), zasieg=8.0, mnoznik=2.4, wysokosc_swiatla=0.55),
    'zw_krz_nieb04': dict(
        folder='krysztal_nieb_skos', nazwa_pl='Kryształ niebieski skośny', nazwa_en='Blue crystal, angled',
        tekstura=2048, swiecenie=1024, moc=1.2, kanaly='gb', maska=(0.10, 0.30),
        swiatlo=(0.30, 0.70, 1.00), zasieg=8.0, mnoznik=2.4, wysokosc_swiatla=0.55),
    'zw_krz_nieb05': dict(
        folder='krysztal_nieb_slupy', nazwa_pl='Kryształ niebieski, słupy', nazwa_en='Blue crystal pillars',
        tekstura=2048, swiecenie=1024, moc=1.2, kanaly='gb', maska=(0.10, 0.30),
        swiatlo=(0.30, 0.70, 1.00), zasieg=8.0, mnoznik=2.4, wysokosc_swiatla=0.55),
    'zw_krz_burs01': dict(
        folder='krysztal_burs_r1', nazwa_pl='Kryształ bursztynowy', nazwa_en='Amber crystal',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rg', maska=(0.15, 0.35),
        swiatlo=(1.00, 0.55, 0.15), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_burs02': dict(
        folder='krysztal_burs_geoda', nazwa_pl='Geoda bursztynowa', nazwa_en='Amber geode',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rg', maska=(0.15, 0.35),
        swiatlo=(1.00, 0.55, 0.15), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_burs03': dict(
        folder='krysztal_burs_lotos', nazwa_pl='Kryształ bursztynowy, lotos', nazwa_en='Amber crystal lotus',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rg', maska=(0.15, 0.35),
        swiatlo=(1.00, 0.55, 0.15), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_burs04': dict(
        folder='krysztal_burs_plyta', nazwa_pl='Kryształ bursztynowy, płyta', nazwa_en='Amber crystal slab',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rg', maska=(0.15, 0.35),
        swiatlo=(1.00, 0.55, 0.15), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    # luk01 / kwar03: grey-white crystals darker than the 10-28 quartz (rock 0.13-0.30 luminance) -> lower mask
    'zw_krz_luk01': dict(
        folder='krysztal_luk', nazwa_pl='Łuk kryształowy', nazwa_en='Crystal arch',
        tekstura=2048, swiecenie=1024, moc=0.8, kanaly='jasnosc', maska=(0.36, 0.60),
        swiatlo=(0.85, 0.90, 1.00), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_ziel02': dict(
        folder='krysztal_ziel_r1', nazwa_pl='Kryształ zielony 2', nazwa_en='Green crystal 2',
        tekstura=2048, swiecenie=1024, moc=0.9, maska=(0.06, 0.22),
        swiatlo=(0.25, 0.95, 0.45), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_ziel03': dict(
        folder='krysztal_ziel_tarasy', nazwa_pl='Kryształ zielony, tarasy', nazwa_en='Green crystal, tiered',
        tekstura=2048, swiecenie=1024, moc=0.9, maska=(0.06, 0.22),
        swiatlo=(0.25, 0.95, 0.45), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_ziel04': dict(
        folder='krysztal_ziel_blizn', nazwa_pl='Kryształy zielone, bliźniaki', nazwa_en='Green crystal twins',
        tekstura=2048, swiecenie=1024, moc=0.9, maska=(0.06, 0.22),
        swiatlo=(0.25, 0.95, 0.45), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_fiol02': dict(
        folder='krysztal_fiol_r1', nazwa_pl='Kryształ fioletowy 2', nazwa_en='Amethyst crystal 2',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='rb', maska=(0.10, 0.30),
        swiatlo=(0.70, 0.35, 1.00), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    'zw_krz_kwar02': dict(
        folder='krysztal_kwar_r1', nazwa_pl='Kryształ kwarcu 2', nazwa_en='Quartz crystal 2',
        tekstura=2048, swiecenie=1024, moc=0.8, kanaly='jasnosc', maska=(0.55, 0.85),
        swiatlo=(0.85, 0.90, 1.00), zasieg=7.0, mnoznik=1.6, wysokosc_swiatla=0.55),
    'zw_krz_kwar03': dict(
        folder='krysztal_kwar_skos', nazwa_pl='Kryształ kwarcu skośny', nazwa_en='Quartz crystal, tilted',
        tekstura=2048, swiecenie=1024, moc=0.8, kanaly='jasnosc', maska=(0.36, 0.60),
        swiatlo=(0.85, 0.90, 1.00), zasieg=7.0, mnoznik=1.6, wysokosc_swiatla=0.55),
    'zw_krz_rub01': dict(
        folder='krysztal_rubin', nazwa_pl='Rubinowe bloki', nazwa_en='Ruby blocks',
        tekstura=2048, swiecenie=1024, moc=0.9, kanaly='r', maska=(0.12, 0.30),
        swiatlo=(1.00, 0.20, 0.20), zasieg=8.0, mnoznik=2.0, wysokosc_swiatla=0.55),
    # Ziarno prawdy: kamienny delfin na fontannę dworu Nivellena (Meshy użytkownika, 2026-10-30), bez świecenia
    'zn_delfin01': dict(
        folder='delfin_fontanna', nazwa_pl='Delfin fontanny', nazwa_en='Fountain dolphin',
        tekstura=2048, swieci=False,
        swiatlo=(0.0, 0.0, 0.0), zasieg=0.1, mnoznik=0.0, wysokosc_swiatla=0.5),
    # "Medieval Notice Board" by hannah1205 (Sketchfab, CC BY 4.0 - credit the author on release; LICENCJA.txt)
    # .dae with 14 materials, each its own 1024 texture set
    # (<mat>_albedo / _normal / _roughness) -> one atlas, grid 4 x 4 cells of 1024 in a 4096 texture
    'zw_tablica01': dict(
        folder='tablica_ogloszen', nazwa_pl='Tablica ogłoszeń', nazwa_en='Notice board',
        tekstura=4096, swieci=False, atlas=dict(katalog='zrodlo/model/textures', siatka=4),
        swiatlo=(0.0, 0.0, 0.0), zasieg=0.1, mnoznik=0.0, wysokosc_swiatla=0.5),
    # metal: no glow (plain normalmap shader, no _s texture) and a black, zero light in the effect
    'zw_krz_metal01': dict(
        folder='krysztal_metal', nazwa_pl='Kryształ metalowy', nazwa_en='Metal crystal',
        tekstura=2048, swieci=False,
        swiatlo=(0.0, 0.0, 0.0), zasieg=0.1, mnoznik=0.0, wysokosc_swiatla=0.55),
}

# colour variants: zw_krz_<shape>_<colour>, at most 14 chars (shape: klas, lot, slup, plyt, geo, luk, tar, bliz...;
# colour: nb niebieski, zi zielony, fi fioletowy, bu bursztyn, cz czerwony, bi biały, zl złoty). kolor = the crystal's new colour, swiatlo defaults to it (brightest channel 1)
WARIANTY = {
    'zw_krz_lot_nb': dict(baza='zw_krz_burs03', nazwa_pl='Kryształ niebieski, lotos', nazwa_en='Blue crystal lotus',
                            kolor=(0.25, 0.60, 0.95), moc=1.2, mnoznik=2.4),
    'zw_krz_lot_fi': dict(baza='zw_krz_burs03', nazwa_pl='Kryształ fioletowy, lotos',
                            nazwa_en='Amethyst crystal lotus', kolor=(0.55, 0.25, 0.85)),
    'zw_krz_slup_cz': dict(baza='zw_krz_nieb05', nazwa_pl='Kryształ czerwony, słupy', nazwa_en='Red crystal pillars',
                             kolor=(0.85, 0.12, 0.10), moc=0.9, mnoznik=2.0),
    'zw_krz_slup_zi': dict(baza='zw_krz_nieb05', nazwa_pl='Kryształ zielony, słupy', nazwa_en='Green crystal pillars',
                             kolor=(0.20, 0.80, 0.35), moc=0.9, mnoznik=2.0),
    'zw_krz_luk_fi': dict(baza='zw_krz_luk01', nazwa_pl='Łuk kryształowy fioletowy', nazwa_en='Amethyst crystal arch',
                            kolor=(0.55, 0.25, 0.85), mnoznik=2.0, zasieg=8.0),
    'zw_krz_geo_nb': dict(baza='zw_krz_burs02', nazwa_pl='Geoda niebieska', nazwa_en='Blue geode',
                            kolor=(0.25, 0.60, 0.95), moc=1.2, mnoznik=2.4),
}
for _n, _w in WARIANTY.items():
    assert len(_n) <= 14, _n                      # + '_n' / '_s' resources <= 16
    _k = np.array(_w['kolor'], float)
    OBIEKTY[_n] = {**OBIEKTY[_w['baza']], 'gra': f'gra_{_n}', 'swiatlo': tuple(_k / _k.max()), **_w}


def katalog_gry(name):
    r"""_assety\<folder>\gra (a colour variant: gra_<name> next to its base's)"""
    cfg = OBIEKTY[name]
    return __import__('sciezki').zasob('_assety', cfg['folder'], cfg.get('gra', 'gra'))


def maska_koloru(c, cfg):
    k = cfg.get('kanaly', 'g')
    if k == 'jasnosc':
        return c @ np.array([0.299, 0.587, 0.114])
    on = ['rgb'.index(x) for x in k]
    off = [i for i in range(3) if i not in on]
    return c[..., on].mean(-1) - c[..., off].max(-1)


def atlas(z, base, cfg):
    """Multi-material model -> one texture: material i goes to cell (i % n, i // n) of an n x n grid (from the top),
    its UVs (all inside 0..1) squeezed into that cell. Writes meshy*.png of the atlas into <folder>\atlas and returns
    (new uv in Blender convention, that folder) for tekstury()."""
    a = cfg['atlas']
    n, size = a['siatka'], cfg['tekstura']
    c = size // n
    mats = [str(m) for m in z['materials']]
    assert len(mats) <= n * n, f'{len(mats)} materiałów > {n * n} pól atlasu'
    vmat = np.zeros(len(z['uv']), np.int64)
    vmat[z['faces'].ravel()] = np.repeat(z['mat'], 3)
    uv = z['uv'].copy()
    assert uv.min() >= -1e-3 and uv.max() <= 1 + 1e-3, 'UV poza 0..1 - atlas by je uciął'
    col, row = vmat % n, vmat // n
    uv[:, 0] = (col + uv[:, 0]) / n
    uv[:, 1] = 1.0 - (row + 1) / n + uv[:, 1] / n
    out = os.path.join(base, 'atlas')
    os.makedirs(out, exist_ok=True)
    src = os.path.join(base, a['katalog'])
    for suf, plik, mode, tlo in (('', 'albedo', 'RGB', (128, 128, 128)), ('_normal', 'normal', 'RGB', (128, 128, 255)),
                                 ('_roughness', 'roughness', 'L', 200)):
        im = Image.new(mode, (size, size), tlo)
        for i, m in enumerate(mats):
            f = next(os.path.join(src, x) for x in os.listdir(src)
                     if x.lower().startswith(f'{m.lower()}_{plik}.'))
            im.paste(Image.open(f).convert(mode).resize((c, c), Image.LANCZOS), ((i % n) * c, (i // n) * c))
        im.save(os.path.join(out, f'meshy{suf}.png'))
    print(f'atlas {n}x{n} ({len(mats)} materiałów, pole {c} px):', out)
    return uv, out


def maska(c, cfg, blur=2):
    """0..1 crystal mask of a 0..1 colour image (base colour channels / thresholds of cfg), softened"""
    lo, hi = cfg['maska']
    m = np.clip((maska_koloru(c, cfg) - lo) / (hi - lo), 0, 1)
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(
        __import__('PIL.ImageFilter', fromlist=['x']).GaussianBlur(blur)), np.float64) / 255.0


def przebarw(c, m, kolor):
    """crystal (mask m) of a 0..1 colour image -> 'kolor', keeping its light / dark detail: colourise as in an
    image editor (hue and saturation of kolor, lightness of the original scaled so the crystal's mean = kolor's)"""
    t = np.array(kolor, float)
    tl = (t.max() + t.min()) / 2
    ts = 0.0 if t.max() == t.min() else (t.max() - t.min()) / (1 - abs(2 * tl - 1))
    p = np.array(__import__('colorsys').hls_to_rgb(__import__('colorsys').rgb_to_hls(*t)[0], 0.5, 1.0))
    L = (c.max(-1) + c.min(-1)) / 2
    w = m > 0.5
    L = np.clip(L * tl / max(float(L[w].mean() if w.any() else L.mean()), 1e-3), 0, 1)
    rgb = L[..., None] + ((1 - np.abs(2 * L - 1)) * ts)[..., None] * (p - 0.5)
    return c * (1 - m[..., None]) + np.clip(rgb, 0, 1) * m[..., None]


def obraz(path, size, mode='RGB'):
    im = Image.open(path).convert(mode)
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return np.asarray(im, np.float64)


def tekstury(src, cfg):
    s = cfg['tekstura']
    col = obraz(os.path.join(src, 'meshy.png'), s)
    if cfg.get('kolor'):
        col = przebarw(col / 255.0, maska(col / 255.0, cfg, 4), cfg['kolor']) * 255.0
    nrm = obraz(os.path.join(src, 'meshy_normal.png'), s)
    rough = obraz(os.path.join(src, 'meshy_roughness.png'), s, 'L')
    diffuse = np.dstack([col, np.full(col.shape[:2], 255.0)])
    nrm[..., 1] = 255.0 - nrm[..., 1]                  # OpenGL -> game (B points down the texture)
    spec = np.clip((1.0 - rough / 255.0) ** 2 * 200.0, 8, 200)
    normal = np.dstack([nrm, spec])
    if not cfg.get('swieci', True):
        return diffuse, normal, None, 0.0
    k = cfg['swiecenie']
    c = obraz(os.path.join(src, 'meshy.png'), k) / 255.0
    mask = maska(c, cfg)
    if cfg.get('kolor'):
        c = przebarw(c, mask, cfg['kolor'])
    selfil = np.dstack([c * 255.0 * mask[..., None], np.full(mask.shape, 255.0)])
    return diffuse, normal, selfil, float(mask.mean())


def efekt(name, cfg, height):
    x = get_wfx('fx_krysztal01')
    assert x.count('name="ModelFile" text="fx_gem_002"') == 1
    x = x.replace('name="ModelFile" text="fx_gem_002"', f'name="ModelFile" text="{name}"')
    i_light = x.index('<Component class_="a65f63856c3e5361"')
    i_model = x.index('<Component class_="b2eec48644fa4258"')
    sparks, light, rest = x[:i_light], x[i_light:i_model], x[i_model:]
    # sparks: every Birth Rate value (property and its envelope keys) = 0
    a = sparks.index('<Property name="Birth Rate"')
    b = sparks.index('<Property name="Life Exp"', a)
    sparks = sparks[:a] + re.sub(r'value="[^"]*"', 'value="0"', sparks[a:b]) + sparks[b:]
    r, g, bl = cfg['swiatlo']
    light, n = re.subn(r'(<Property name="Color" )x="[^"]*" y="[^"]*" z="[^"]*"',
                       rf'\1x="{r:.6f}" y="{g:.6f}" z="{bl:.6f}"', light)
    assert n == 1
    light, n = re.subn(r'(<Property name="Radius" value=")[^"]*', rf'\g<1>{cfg["zasieg"]:.6f}', light)
    assert n == 1
    light, n = re.subn(r'(<Property name="LocalPosition" x="0" y="0" z=")[^"]*',
                       rf'\g<1>{height * cfg["wysokosc_swiatla"]:.6f}', light)
    assert n == 1
    # multiplier: the Cast keys (phase ref 4) flash 6 -> 1.5; steady instead. FadeOut keys (ref 6) stay
    a = light.index('<Property name="Multiplier"')
    b = light.index('<Property name="Shadows"', a)
    mult = re.sub(r'(<Key time="[^"]*" value=")[^"]*("[^>]*>\s*<ValidOnPhase ref_="4">)',
                  rf'\g<1>{cfg["mnoznik"]:.6f}\2', light[a:b])
    light = light[:a] + mult + light[b:]
    return sparks + light + rest


def szablon(name, cfg):
    ft, ver, u = gff.read(bif_get.get(GRA, 'fx_lightslives01.utp'))
    u['Tag'] = name
    if 'TemplateResRef' in u:
        u['TemplateResRef'] = name
    u['EffectName'] = name
    pl, en = cfg['nazwa_pl'], cfg['nazwa_en']
    u['LocName'] = {'strref': -1, 0: pl, 10: pl, 6: en, 2: en}
    return gff.write(u, ft, ver)


def main(name):
    cfg = OBIEKTY[name]
    base = os.path.join(HERE, cfg['folder'])
    out = katalog_gry(name)
    os.makedirs(out, exist_ok=True)
    z = np.load(os.path.join(base, 'siatka.npz'))
    src = os.path.join(base, 'zrodlo')
    uv = z['uv']
    if cfg.get('atlas'):
        uv, src = atlas(z, base, cfg)
    uv = np.column_stack([uv[:, 0], 1.0 - uv[:, 1]])          # game convention
    if cfg.get('swieci', True):
        lines = ['shader normalmap_selfil', f'texture tex {name}', f'bumpmap normalmap {name}_n',
                 f'texture selfIllumMap {name}_s', f'float selfIllumStrength {cfg["moc"]}']
    else:
        lines = ['shader normalmap', f'texture tex {name}', f'bumpmap normalmap {name}_n']
    mdb_data, copies = build(name, dict(verts=z['verts'], normals=z['normals'], uv=uv, faces=z['faces'], shader=lines))
    open(os.path.join(out, f'{name}.mdb'), 'wb').write(mdb_data)
    diffuse, normal, selfil, frac = tekstury(src, cfg)
    for suf, img in (('', diffuse), ('_n', normal), ('_s', selfil)):
        if img is None:
            continue
        open(os.path.join(out, f'{name}{suf}.dds'), 'wb').write(dds_dxt5(img))
        Image.fromarray(img[..., :3].astype(np.uint8)).resize((512, 512)).save(os.path.join(out, f'podglad{suf}.png'))
    if selfil is not None:                                     # diffuse | glow side by side, to check the mask
        razem = Image.new('RGB', (1024, 512))
        for i, suf in enumerate(('', '_s')):
            razem.paste(Image.open(os.path.join(out, f'podglad{suf}.png')), (512 * i, 0))
        razem.save(os.path.join(out, 'podglad_razem.png'))
    height = float(z['verts'][:, 2].max())
    open(os.path.join(out, f'{name}.wfx'), 'wb').write(efekt(name, cfg, height).encode('latin1'))
    open(os.path.join(out, f'{name}.utp'), 'wb').write(szablon(name, cfg))
    print(f'{name}: {len(z["verts"])} wierzchołków, {len(z["faces"])} trójkątów, wysokość {height:.2f} m, '
          f'kopie węzła w animacjach wyprostowane: {copies}, świeci {frac:.0%} tekstury')
    print('zapisano:', out, sorted(os.listdir(out)))


if __name__ == '__main__':
    for a in sys.argv[1:] or ['zw_krz_ziel01']:
        main(a)
