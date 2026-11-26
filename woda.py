r"""Water for the new maps: streams running down into a lake (2026-10-22, rebuilt after the shader analysis 2026-11-14).

Config key "WODA" in mapy\<tileset>.json (model coordinates, metres):
  "WODA": {"strumien": [[x, y], ...],      polyline from the spring down to the lake (last point inside the lake)
           "szerokosc": [2.5, 4.5],        water width at the spring / at the mouth
           "glebokosc": 0.45,              stream depth (shallow: walkable, material 6 Water(shallow))
           "spadek": 0.02,                 minimum fall of the stream surface (m per m)
           "brzeg": 2.0,                   optional: cut banks reach at most this far beyond the water (canyons)
           "brzeg_tekstura": "trn_dno_05", optional: gravel band along the shore (painted ground, soft edge); "" = off
           "jezioro": {"srodek": [x, y], "promien": 8.5, "glebokosc": 1.6, "poziom": null}   (level null = auto)
           "przejrzystosc": 0.6,           0..1 how clear the stream / lake water looks (CLEAR); 0 = the game's l08 river
           "nurt": "szybki",               stream / river: "szybki" (l08 Kaer Morhen) or "wolny" (gl09 / gl24 Odmęty)
           "kolor_wody": "rzeka",          "rzeka" (l08, gl21), "zielona" (gl17 Brzeg, gl43), "grobla" (gl20) or [r, g, b]
           "brod": 0.9,                    deepest wadable water (m): deeper the walkmesh is not walkable (game 1.1-1.3)
           "wyglad": {"fale": 20, "wielkosc": 1, "predkosc": 1, "blyski": 0.5, "ostrosc": 32, "odbicie": 0,
                      "znieksztalcenie": 1, "kolor": [r, g, b]}   look of the surface (WYGLAD; window woda_suwaki.py)
           (in "jezioro": "rodzaj": "jezioro" (gl17/gl20/gl21 standing ripples) or "staw" (gl23/gl24/gl26 almost still))
           -- a RIVER (HUB map, 2026-11-14; all optional, without them nothing changes):
           "koniec": "krawedz",            the course runs off the map: no lake, no pool at the last point
           "poczatek": "krawedz",          the course comes in over the map edge / a waterfall: full width and depth
                                           from the first point (default "zrodlo": the spring starts narrow)
           "szerokosci": [w, ...],         water width at every point of "strumien" (instead of "szerokosc")
           "tekstura": "wzdluz",           depth texture in RIVER space instead of one picture of the whole map (on a
                                           4 km map that is 4 m per texel): the straightened river cut into pieces
                                           laid in rows of one square texture, the same metres per texel along and
                                           across (the shader wobbles the depth sample by one uv amount); needs
                                           "koniec": "krawedz"; "tekstura_px": 1024
           "most": {"pkt": [x, y], "azymut": deg, "dlugosc": m, "szerokosc": m, "z": deck height or null}
                                           (or a list of them) a plank bridge across the river: abutments in the
                                           terrain, the road cut at the deck, deck in the walkmesh (wood) and in
                                           the navigation, a simple plank model; azimuth of the road, degrees from +x
           "wodospad": {"pkt": [x, y], "efekt": "fx_waterfall01", "dzwiek": "amb_waterfall_l"}
                                           (or a list) a waterfall where the course drops over a rock step near pkt:
                                           the water ribbon runs down the rock (cascade, foam), a foam pool at the
                                           foot, and objects() lists the game's waterfall effect placeables (4 m wide
                                           each, made for a ~6 m fall, origin at the lip) + the sound for the module
           "bagno": {"obrys": [[x, y], ...], "lustro": [[x, y], ...], "poziom": null, "glebokosc": 1.3}
                                           (or a list; may stand alone, without "strumien" / "jezioro") a SWAMP like
                                           the game's (shader swamp_rtref, measured on gl25 / gl39): see class Bagno
           -- WATER SYSTEMS (2026-11-23; all optional, an old config builds byte for byte as before):
           "rzeki": [{"id": "t1", "pkt": [[x, y], ...], "szerokosci" | "szerokosc", "glebokosc", "spadek", "nurt",
                      "most", "wodospad", "tekstura",
                      "do": "<id>",               flows INTO another water: a river / stream (a tributary: its end
                                                  takes the level of that river there) or a lake / pond / meadow;
                                                  the last point lies in it. Without "do": off the map when the last
                                                  point is at the map edge, else a small pool ("koniec" as above)
                      "z": "<id>"}],              starts FROM another water (a lake outflow, a branch of a river):
                                                  the first point lies in it, the surface starts at its level
                                                  (the old single course has the id "rzeka", or its own "id")
           "zbiorniki": [{"id": "j1", "obrys": [[x, y], ...], "rodzaj": "jezioro" | "staw" | "rozlewisko",
                          "glebokosc": m, "poziom": null, "gladki": true}]   lakes / ponds / flood meadows of any shape
                                                  (class Zbiornik); a rozlewisko is shallow standing water you wade
          }
  Every course and every lake is one water node (+ its depth texture); all of them share ONE reflection plane at the
  top of the highest water (the game draws the bed under the water only from below that plane).

How the game does water (System\Scripts\water_running.bfx disassembled + the official areas measured, 2026-11-14):
  * the water is its OWN flat trimesh over a modelled bed; the bed is ordinary terrain (walkmesh material 6
    Water(shallow) under the Kaer Morhen river) and the water mesh runs ~0.3-0.5 m INTO the banks: the shore line is
    where the terrain cuts through the water plane, not the edge of the mesh
  * shader water_running is drawn OPAQUE (alpha out = 1) but shows the scene behind it (refraction texture, distorted
    by the bumps), so the bed is seen through the water. depth_texture (sampled at uv0) steers everything:
      alpha A  1 = deep: colour = refraction x water_color, full bumps, full specular
               0 = shallow: 90 % clear refraction, bumps x A^2 = flat, specular x 0.2  -> A = 0 at the shore line
                   makes the edge disappear (the l08 river has A 0.3-0.5 at the banks, ~0.8 in the deepest channel)
      red      foam amount (riverfoam x riverfoam x R), painted along banks / rocks / rapids
  * all 4 bump layers scroll ALONG V only (texcoord = bump_density * v - frac(water_speed * time)): with positive
    speeds the water flows towards increasing v; the foam scrolls along v (y, w) and sideways (x, z)
  * bump_scales = (depth texture wobble in uv, bump strength, reflection distortion, refraction distortion)
  * every water node of an area shares ONE reflection plane (+668 of the node), as the 14 nodes of the l08 river
What this module does with that:
  terrain   carve(): channel / lake bowl cut into the height grid (min), low levees where the natural ground would
            lie below the water (max); bed = BED (gravel) / BED_DEEP (algae) on the terrain faces under water,
            SHORE band (painted ground decal, nowa_mapa) with a soft edge into the grass
            (2026-11-21: one base bed texture per face; the deep bottom and swamp mud are painted with soft masks,
            bed_layers; the mesh is WATER_DETAIL times finer along the water, detail)
  water     ONE stream node (no seams) + one lake node, shader water_running; uv1 v grows downstream (metres /
            UV_SCALE, stretched on steep parts so the cascade runs faster), the stream ends 3 cm under the lake
            inside it (no flicker), one plane at the lake level; depth texture <tileset>_woda: A 0 at the shore line
            rising inwards, low at the mouth (the seam between the two nodes lies in calm water), foam R along the
            shore, on the cascade and at the mouth
  walkmesh  faces under water: material 6; deeper than "brod" (NAV_DEPTH): material 2 (not walkable, the game has
            no floor there at all) and left out of the nav (W1 has no swimming)
usage: from woda import Woda"""
import struct
import numpy as np

BED = 'trn_dno_05'                  # opaque DXT1 gravel: stream bed and shallow lake bottom
BED_DEEP = 'trn_dno_02b'            # opaque DXT1 dark algae: deep lake bottom
DEEP_BED = 0.7                      # m: deeper bottom gets BED_DEEP
# Soft beds (2026-11-21, after the first game test: jagged banks): the terrain textures are per triangle, so a bed
# texture chosen per face drew the shore and the deep channel as zig-zags of whole triangles. Now every terrain face
# under water keeps ONE base texture (BED, mud in a swamp) and the darker deep bottom / the swamp mud are PAINTED
# (podloze decal, soft masks from the depth = bed_layers); the mesh is also kept fine along the water (detail)
DEEP_SOFT = 0.25                    # m of depth: the deep bottom fades in over DEEP_BED -+ this
DEEP_PAINT = False                  # paint the dark deep bottom (off: see bed_layers)
WATER_DETAIL = 8.0                  # terrain mesh this many times finer (MESH_ERR 0.2 -> 2.5 cm) along streams / lakes:
                                    # the shore line is where the terrain cuts the water plane, so its shape follows
                                    # the triangles (in closed zones, too: there the mesh was 1 m coarse)
DETAIL_REACH = 4.0                  # m beyond the shore line (levees, cut banks)
BED_BLUR = 0.35                     # m: gaussian softening of the painted bed masks
SHORE = 'trn_dno_05'                # painted-ground band along the shore (same gravel: the shore line disappears)
SHORE_W = 1.0                       # m: band width outside the water (+ 15 % of the stream half width)
SHORE_FULL = 1.0                    # m: the band is fully opaque this far out of the water (then fades over SHORE_W):
                                    # the game draws the bed seen through the water WITHOUT the painted decals, so every
                                    # face with a corner under water gets the bed texture itself (nowa_mapa) and those
                                    # faces reach up to ~1.4 m out of the water (1 m grid along the water line, FINE)
FINE = 1.5                          # m: finest terrain triangles (1 m grid) this far on both sides of the water line
MAT_WATER = 6                       # surfacemat.2da: Water(shallow) — walkable, splash
NAV_DEPTH = 0.9                     # m: deeper water is not walkable
UNDER = 0.03                        # m: face counts as under water
UV_SCALE = 29.0                     # m per water texture unit = the l08 river (was 16: 2x finer ripples, more glints)
BANK = 0.6                          # slope of the cut banks outside the water
OVERLAP = 0.8                       # m: water mesh reaches this far beyond the shore line (into the banks)
DIP = 0.03                          # m: the stream end lies this much under the lake surface
FLOW = 1.0                          # v = FLOW * stretched s / UV_SCALE; +1 = downstream (shader scrolls to +v)
FAST = 4.0                          # max speed-up of the flow on steep parts (texture stretched along the flow)
MAT_OBSC, MAT_WOOD = 2, 11          # surfacemat.2da: not walkable (the river bed under a deck) / WoodenBridge (the deck);
                                    # 2026-11-23: was 5 WoodenFloor — game outdoor bridges use 11 (gl25 304 faces, gl08/l08,
                                    # gl04, gl17, gl23), 5 is mostly interior floors (gl36 inn, gl34, gl45)
# ---- swamp (class Bagno): the game's material woda_bagno, written into the node as the game does
SWAMP_SHADER = ['shader swamp_rtref', 'texture leaves_texture fx_bagno', 'texture bump_texture oceanBump4',
                'texture lightmap Lightmap', 'vector fresnel_params 0.3 5.0 0.1 0.8', 'float bump_density 20.0',
                'float wave_amplitude 1.0', 'vector subwave_speed 0.04 0.008 -0.008 -0.007',
                'vector water_color 0.77 0.85 0.70 1.0']
SWAMP_TEXTURES = ('_shader_', 'woda_bagno')     # texture names of a swamp node (gl25 woda_w_mesch01)
SWAMP_UV = 3.4                      # m per unit of uv1 = the scum texture fx_bagno (gl25)
SWAMP_CELL = 5.0                    # m: cell of the flat water mesh
SWAMP_OVER = 3.0                    # m: the water mesh reaches this far beyond the outline (under the rim)
SWAMP_RIM = 0.3                     # m: the ground at the outline lies this much above the water
SWAMP_BED = 'trn_blotoc_01'         # mud on the wet ground of the swamp (terrain faces, drawn opaque)
SWAMP_WET = 0.12                    # m above the water: still mud
SWAMP_DETAIL = 4.0                  # the terrain mesh is this many times finer in a swamp (tussocks are 20-30 cm:
                                    # the usual 20 cm error of the adaptive mesh would flatten them)
SWAMP_LM = 256                      # px of the swamp's own lightmap (gl25: 512 for ~330 m, gl39: 256)
MAT_SWAMP = 12                      # surfacemat.2da: Swamp (most of the game's swamp floor), deeper: MAT_WATER
# ---- swamp FROM A MASK (2026-11-24, BAGNA_PLAN.md, type 'bagna' of the kreator): the generator already made the terrain
# (islands, tussocks, the 0.36 m shelf and the channels of gl25), the config gives the water mask and the level; nothing
# is carved. Measured on gl25 (bagna_gry.py): the whole surface carries a walkmesh layer 17 WaterSurface (not walkable:
# splash, camera; the water grass grows on it), almost all water is walkable (floor 12 / 6 down to 1.3 m), low plank
# footbridges join the islands (11 WoodenBridge). Old swamps (obrys / lustro) build exactly as before.
MAT_SURFACE = 17                    # surfacemat.2da: WaterSurface (Walk 0, Grass 1, IsWater 1)
SWAMP_LM_MASKA = 512                # px of the own lightmap of a mask swamp (gl25: 512 for ~330 m)
SWAMP_DETAIL_MASKA = 2.0            # finer terrain in a mask swamp (the whole map is swamp: 4x would blow the walkmesh)
KLADKA_NAD = 0.35                   # m: footbridge deck at least this much above the swamp water (gl25 planks: low)
FALL_SLOPE = 0.3                    # m/m: the surface is 'falling' where it is steeper than this
FALL_REACH = 15.0                   # m: the fall is looked for this far from the configured point
FALL_FX_W = 4.0                     # m: width of one fx_waterfall emitter (X Size 400 in the effect)
BRIDGE_TEX = 'pdg_deskbraz_01'      # opaque brown planks (floor texture of the game)
BRIDGE_BANK = 2.0                   # slope of the abutment walls under the deck ends (the ordinary banks: BANK)
BRIDGE_CLEAR = 2.4                  # m: deck above the water when "z" is not given
ATLAS_MPP = (0.125, 0.25, 0.5, 1.0, 2.0)    # m per texel of the river-space depth texture: the finest that fits
ATLAS_GAP = 1.0                     # m of land (A = 0) between the rows of the river-space texture, on each side
ATLAS_PAD = 4.0                     # m: every piece is drawn this far beyond its ends (wobble / mipmaps stay inside)
WATER_COLOR = '0.25 0.37 0.3 1.0'   # as the l08 river / gl21 lake
# "przejrzystosc" 0..1 (config WODA, 2026-11-21, game test: "woda wygląda jak tafla lustra"): water_running is drawn
# opaque, its 'transparency' is the refraction of the bed: colour = refr x (water_color + 0.9 (1 - A) (1 - water_color)),
# + sun glints pow(n.h, 32) x (0.8 A + 0.2) x specular_params.w on normals bumped x bump_scales.y x A^2, + foam x R;
# the reflection (fresnel (1 - cos)^5) is ~0 unless at grazing angles. 0 = the game's l08 river values (dark, glittery);
# higher: lower A (clearer, flatter), lighter tint, weaker bumps, glints and foam
CLEAR = 0.6                         # default for every map without the key
STREAM_SPEED = (0.05, 0.08, 0.17, 0.11)     # l08 river: 4 bump layers, all along v
STREAM_FOAM = (0.04, 0.15, 0.03, 0.12)
LAKE_SPEED = (-0.02, 0.06, -0.03, 0.05)     # gl21 lake: layers against each other = still water
LAKE_FOAM = (-0.01, 0.01, -0.01, 0.01)
# KINDS OF WATER as the game sets them (2026-11-23: every water node of every official area measured, see
# woda_jak_w_grze.md). All outdoor water is the one shader water_running; flowing or standing is only the speeds:
# all four bump layers the same way = flow along +v, layers against each other = standing ripples.
# (water_speed, foam_speed, bump_density)
NURT = {'szybki': (STREAM_SPEED, STREAM_FOAM, '0.9 2.4'),                          # l08 Kaer Morhen river
        'wolny': ((0.02, 0.04, 0.03, 0.05), (0.02, 0.04, 0.02, 0.05), '0.9 2.4')}  # gl09 Outskirts, gl24 Odmęty river
TAFLA = {'jezioro': (LAKE_SPEED, LAKE_FOAM, '0.9 4.4'),       # gl17 Lakeside, gl20 Embankment, gl21, gl22, gl43 sea
         'staw': ((-0.01, -0.01, -0.01, -0.01), (-0.02, -0.04, -0.02, -0.05), '0.9 2.4')}   # gl23 / gl24 / gl26 ponds
KOLORY = {'rzeka': '0.25 0.37 0.3', 'zielona': '0.35 0.67 0.1', 'grobla': '0.3 0.6 0.3'}  # l08/gl21; gl17+gl43; gl20


def _clear_params(p, color=None):
    """przejrzystosc 0..1 -> (A factor, foam factor, water_color line, bump strength, glint strength)"""
    p = float(np.clip(p, 0.0, 1.0))
    wc = [float(v) for v in (color or WATER_COLOR).split()]
    col = ' '.join(f'{c + (1 - c) * 0.55 * p:.3f}' for c in wc[:3]) + ' 1.0'
    return 1 - 0.6 * p, 1 - 0.5 * p, col, 20.0 * (1 - 0.6 * p), 0.5 * (1 - 0.7 * p)


# APPEARANCE of the water surface ("wyglad" in WODA, 2026-11-23, user: "zbyt gładko"; the window woda_suwaki.py edits
# it and writes it straight into a built module): (key, min, max, what it drives in water_running)
WYGLAD = [('fale', 0.0, 60.0, 'bump_scales.y: strength of the waves (game 20)'),
          ('wielkosc', 0.3, 3.0, 'size of the ripples: bump_density / this (game 1)'),
          ('predkosc', 0.0, 3.0, 'speed of the waves and the foam: water_speed / foam_speed x this (game 1)'),
          ('blyski', 0.0, 2.0, 'specular_params.w: sun glints (game 0.5)'),
          ('ostrosc', 4.0, 128.0, 'specular_params.x: small sharp glints (high) or broad sheen (low) (game 32)'),
          ('odbicie', 0.0, 1.0, 'fresnel_params.z: sky / trees reflected also when looking down (game 0, gl26 cave 0.4)'),
          ('znieksztalcenie', 0.0, 3.0, 'bump_scales.z / .w x this: how much the waves bend the reflection / the bed')]


def look_of(cfg):
    """effective appearance of the stream / lake water of a WODA config -> dict (WYGLAD keys + 'kolor' [r, g, b]):
    the "wyglad" values, else what "przejrzystosc" and "kolor_wody" give"""
    p = float(np.clip(float(cfg.get('przejrzystosc', CLEAR)), 0.0, 1.0))
    kol = cfg.get('kolor_wody', 'rzeka')
    base = [float(v) for v in (KOLORY[kol] if isinstance(kol, str) else ' '.join(map(str, kol[:3]))).split()[:3]]
    out = {'fale': 20.0 * (1 - 0.6 * p), 'wielkosc': 1.0, 'predkosc': 1.0, 'blyski': 0.5 * (1 - 0.7 * p),
           'ostrosc': 32.0, 'odbicie': 0.0, 'znieksztalcenie': 1.0,
           'kolor': [c + (1 - c) * 0.55 * p for c in base]}
    for k, v in (cfg.get('wyglad') or {}).items():
        if k in out:
            out[k] = [float(c) for c in v[:3]] if k == 'kolor' else float(v)
    for k, lo, hi, _ in WYGLAD:
        out[k] = float(np.clip(out[k], lo, hi))
    out['kolor'] = [float(np.clip(c, 0.0, 1.0)) for c in out['kolor']]
    return out


def shader_lines(depth_tex, preset, wobble, look):
    """water_running material lines. Every number has a FIXED width for its range (signs come from the preset and do
    not change), so woda_suwaki.py can rewrite the lines inside a built module in place"""
    speed, foam, density = preset
    k = look['predkosc']
    d = [float(v) / look['wielkosc'] for v in density.split()]
    z = look['znieksztalcenie']
    return ['shader water_running', 'texture bump_texture riverbump', 'texture foam_texture riverfoam',
            f'texture depth_texture {depth_tex}',
            'vector water_speed ' + ' '.join(f'{v * k:.3f}' for v in speed),
            'vector water_color ' + ' '.join(f'{c:.3f}' for c in look['kolor']) + ' 1.0',
            f'vector bump_density {d[0]:05.2f} {d[1]:05.2f} 0.0 0.0',
            'vector foam_speed ' + ' '.join(f'{v * k:.3f}' for v in foam),
            'vector foam_density 6.0 6.0 0.0 0.0', 'float bump_rotspeed 0.5',
            f'vector fresnel_params 1.0 5.0 {look["odbicie"]:.3f} 0.0',
            f'vector bump_scales {wobble:.4f} {look["fale"]:04.1f} {1.4 * z:.3f} {0.15 * z:.3f}',
            f'vector specular_params {look["ostrosc"]:05.1f} 0.8 0.2 {look["blyski"]:.3f}']


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _catmull(pts, step):
    """smooth polyline through pts, resampled every `step` m -> (k, 2)"""
    p = np.asarray(pts, np.float64)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        k = max(2, int(np.ceil(np.linalg.norm(c - b) / (step / 4))))
        t = np.linspace(0, 1, k, endpoint=False)[:, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(p[-2][None])
    q = np.vstack(out)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    si = np.arange(0, s[-1], step)
    return np.stack([np.interp(si, s, q[:, 0]), np.interp(si, s, q[:, 1])], -1)


class Bagno:
    """A swamp as the game builds it (shader swamp_rtref; gl25 / gl39 measured with bagno_pomiar.py):
      * the water is ONE FLAT mesh; its shape is made by the TERRAIN: bumpy ground around the water level, so the
        plane cuts it into pools and tussocks (in the game the median ground lies 6-20 cm ABOVE the water, the
        deepest spots ~1.3 m under it), open water only inside "lustro"
      * true alpha blending, no refraction and no depth texture; scum texture fx_bagno on uv1 (3.4 m per unit),
        the swamp's own small lightmap on uv0 (0..1 over the node's box), waves in world coordinates
      * walkmesh: 12 Swamp under shallow water, 6 Water(shallow) deeper
    obrys = the reach of the swamp (model coordinates), lustro = open water inside it (optional)."""
    RES = 0.5                        # m: grid of the distance fields and of the bumps

    def __init__(self, cfg, tileset, hsample, idx=0):
        from PIL import Image, ImageDraw
        from scipy import ndimage
        self.name = f'{tileset}_bagno' + (str(idx) if idx else '')
        self.bridges = []
        self.maska = cfg.get('maska')
        if self.maska:
            self.suffix = 'b' + (str(idx) if idx else '')     # node names of the footbridges: mostb_<k>
            self._z_maski(cfg, hsample)
            return
        ob = np.asarray(cfg['obrys'], np.float64)
        lu = np.asarray(cfg['lustro'], np.float64) if cfg.get('lustro') else None
        pad = 45.0
        self.x0, self.y0 = ob.min(0) - pad
        w, h = (np.ceil((ob.max(0) + pad - (self.x0, self.y0)) / self.RES).astype(int) + 1).tolist()

        def sdf(poly):                                   # signed distance to the polygon: > 0 inside (m)
            im = Image.new('1', (w, h), 0)
            ImageDraw.Draw(im).polygon([((x - self.x0) / self.RES, (y - self.y0) / self.RES) for x, y in poly], fill=1)
            m = np.asarray(im, bool)
            return (ndimage.distance_transform_edt(m) - ndimage.distance_transform_edt(~m)) * self.RES
        self.eo = sdf(ob)
        self.el = sdf(lu) if lu is not None else np.full((h, w), -1e3)
        rng = np.random.default_rng(int(cfg.get('ziarno', 7)) + idx)

        def noise(sigma):
            a = ndimage.gaussian_filter(rng.standard_normal((h, w)), sigma / self.RES)
            return a / a.std()
        self.n1, self.n2 = noise(2.5), noise(8.0)         # tussocks / pools, broader swells
        self.depth = float(cfg.get('glebokosc', 1.3))
        # water level: the lower ground along the outline, so the swamp is mostly cut in, not built up
        self.L = float(cfg['poziom']) if cfg.get('poziom') is not None else \
            float(np.percentile(hsample(ob[:, 0], ob[:, 1]), 30))
        lo, hi = ob.min(0) - SWAMP_OVER - SWAMP_CELL, ob.max(0) + SWAMP_OVER + SWAMP_CELL
        self.box = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
        self.area = float(np.sum(self.eo > 0) * self.RES ** 2)
        self.info = ''

    def _z_maski(self, cfg, hsample):
        """swamp from a mask: 'maska' = PNG (white = water, row 0 = north) over the whole map ('pol' = half the
        map side, m), 'poziom' = water level; 'kladki' = footbridges [{pkt, azymut, dlugosc, szerokosc}]"""
        from PIL import Image
        from scipy import ndimage
        import os
        p = self.maska if os.path.isabs(self.maska) else os.path.join(os.path.dirname(os.path.abspath(__file__)), self.maska)
        m = np.asarray(Image.open(p).convert('L'), np.uint8)[::-1] > 127          # row 0 = y min (south)
        half = float(cfg['pol'])
        self.RES = 2 * half / m.shape[1]
        self.x0 = self.y0 = -half
        self.eo = ((ndimage.distance_transform_edt(m) - ndimage.distance_transform_edt(~m)) * self.RES).astype(np.float32)
        self.el = None
        self.hs = hsample
        self.L = float(cfg['poziom'])
        self.depth = float(cfg.get('glebokosc', 1.3))
        self.bed_tex = cfg.get('dno', SWAMP_BED)
        self.area = float(m.sum() * self.RES ** 2)
        ii, jj = np.nonzero(m)
        lo = np.array([jj.min(), ii.min()]) * self.RES - half
        hi = np.array([jj.max() + 1, ii.max() + 1]) * self.RES - half
        lo, hi = lo - SWAMP_OVER - SWAMP_CELL, hi + SWAMP_OVER + SWAMP_CELL
        self.box = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
        self.info = f'{self.area / 1e4:.1f} ha z maski, poziom {self.L:.2f} m'
        for b in cfg.get('kladki') or []:
            az = np.radians(float(b['azymut']))
            self.bridges.append({'B': np.array(b['pkt'], np.float64), 'a': np.array([np.cos(az), np.sin(az)]),
                                 'n': np.array([-np.sin(az), np.cos(az)]), 'L': float(b['dlugosc']),
                                 'W': float(b['szerokosc']), 'z': None, 'z0': None, 'z1': None})

    def fit_bridges(self, hsample):
        """footbridge ends on the ground, at least KLADKA_NAD over the water (a pier: its water end too)"""
        for br in self.bridges:
            e0, e1 = br['B'] - br['a'] * br['L'] / 2, br['B'] + br['a'] * br['L'] / 2
            br['z0'] = max(float(hsample(e0[0], e0[1])), self.L + KLADKA_NAD)
            br['z1'] = max(float(hsample(e1[0], e1[1])), self.L + KLADKA_NAD)

    def surface_walk(self):
        """walkmesh layer 17 WaterSurface on the mirror (mask swamps; the game: over the whole surface) ->
        (V (k, 3), F (m, 3)): the cells of the water mesh whose terrain lies under the water"""
        if not self.maska:
            return None
        x0, y0, x1, y1 = self.box
        G = SWAMP_CELL / 2
        nx, ny = int(np.ceil((x1 - x0) / G)), int(np.ceil((y1 - y0) / G))
        cx, cy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * G, y0 + (np.arange(ny) + 0.5) * G)
        d = G / 2 * 0.9
        pod = np.zeros(cx.shape, bool)
        for dx, dy in ((0, 0), (-d, -d), (d, -d), (d, d), (-d, d)):
            pod |= self.hs(cx + dx, cy + dy) < self.L - 0.02
        pod &= self.wet(cx, cy)
        idx, V, F = {}, [], []

        def vid(i, j):
            if (i, j) not in idx:
                idx[(i, j)] = len(V)
                V.append([x0 + i * G, y0 + j * G, self.L])
            return idx[(i, j)]
        for j, i in zip(*np.nonzero(pod)):
            a, b, c, e = vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)
            F += [[a, b, c], [a, c, e]]
        return np.array(V, np.float64).reshape(-1, 3), np.array(F, np.int64).reshape(-1, 3)

    def _at(self, grid, x, y):
        from scipy import ndimage
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        return ndimage.map_coordinates(grid, [(y.ravel() - self.y0) / self.RES, (x.ravel() - self.x0) / self.RES],
                                       order=1, mode='nearest').reshape(x.shape)

    def carve(self, X, Y, H):
        if self.maska:                                    # the terrain comes from the generator as it is
            return H
        eo, el = self._at(self.eo, X, Y), self._at(self.el, X, Y)
        a, b = self._at(self.n1, X, Y), self._at(self.n2, X, Y)
        L = self.L
        marsh = L + 0.08 + 0.22 * a + 0.12 * b            # tussocks and pools around the water level
        openw = L - np.minimum(self.depth, 0.15 + 0.12 * np.maximum(el, 0)) + 0.05 * a     # open water, deeper inwards
        t = _smooth(-1.0, 1.5, el)
        inside = marsh * (1 - t) + openw * t
        rim = L + SWAMP_RIM + 0.08 * a                    # the ground at the outline: just above the water
        t_in = _smooth(0.0, 4.0, eo)
        w_out = _smooth(0.0, 25.0, -eo)                   # back to the natural ground 25 m outside
        outside = rim * (1 - w_out) + H * w_out
        outside = np.where(-eo < 8.0, np.maximum(outside, L + SWAMP_RIM * 0.8), outside)   # the mesh edge stays buried
        new = np.where(eo > 0, rim * (1 - t_in) + inside * t_in, outside)
        ins = eo > 4.0
        if ins.any():
            dep = L - new[ins]
            self.info = (f'{self.area / 1e4:.1f} ha, poziom {L:.2f} m, pod wodą {100 * float((dep > UNDER).mean()):.0f}% '
                         f'wnętrza (mediana gruntu {-float(np.median(dep)):+.2f} m względem lustra, najgłębiej '
                         f'{float(dep.max()):.2f} m)')
        return new

    def detail(self, x, y):
        """factor for rtin.rtin_errors(H, scale): finer terrain inside the swamp"""
        return np.where(self._at(self.eo, x, y) > -4.0, SWAMP_DETAIL_MASKA if self.maska else SWAMP_DETAIL, 1.0)

    def mud(self, x, y, z):
        """painted mud mask 0..1 (soft): the swamp floor under the water and up to SWAMP_WET above it"""
        z = np.asarray(z, np.float64)
        if self.maska:                                    # only a narrow band at the water line (softens the face edge)
            return (1 - _smooth(self.L + 0.05, self.L + 0.25, z)) * _smooth(self.L - 0.45, self.L - 0.15, z) * \
                (self._at(self.eo, x, y) > -3.0)
        return (1 - _smooth(self.L + SWAMP_WET - 0.05, self.L + SWAMP_WET + 0.2, z)) * \
            _smooth(-3.5, -1.0, self._at(self.eo, x, y))

    def wet(self, x, y):
        """where the flat water mesh lies (the outline + SWAMP_OVER)"""
        return self._at(self.eo, x, y) > -SWAMP_OVER

    def ground(self, x, y, z):
        """terrain points of the swamp floor that are mud: under the water or just above it"""
        return (self._at(self.eo, x, y) > -2.0) & (np.asarray(z) < self.L + SWAMP_WET)

    def materials(self, x, y, z, mats):
        ins, dep = self.wet(x, y), self.L - np.asarray(z)
        mats = np.where(ins & (dep > UNDER), MAT_SWAMP, mats)
        return np.where(ins & (dep > 0.45), MAT_WATER, mats)

    def mesh(self, Mesh):
        x0, y0, x1, y1 = self.box
        G = SWAMP_CELL
        nx, ny = int(np.ceil((x1 - x0) / G)), int(np.ceil((y1 - y0) / G))
        cx, cy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * G, y0 + (np.arange(ny) + 0.5) * G)
        keep = self.wet(cx, cy)
        idx, V, F = {}, [], []

        def vid(i, j):
            if (i, j) not in idx:
                idx[(i, j)] = len(V)
                V.append([x0 + i * G, y0 + j * G, self.L])
            return idx[(i, j)]
        for j, i in zip(*np.nonzero(keep)):
            a, b, c, d = vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)
            F += [[a, b, c], [a, c, d]]                   # counter-clockwise from above
        V = np.array(V)
        uv0 = np.clip(np.stack([(V[:, 0] - x0) / (nx * G), (V[:, 1] - y0) / (ny * G)], -1), 0.002, 0.998)
        m = Mesh(self.name, V, np.tile([0, 0, 1.0], (len(V), 1)), uv0, V[:, :2] / SWAMP_UV, np.array(F),
                 lightmap=self.name)
        m.shader = SWAMP_SHADER
        m.shader_textures = SWAMP_TEXTURES
        m.plane = (0.0, 0.0, 1.0, -self.L)
        self.lm_box = (x0, y0, x0 + nx * G, y0 + ny * G)
        return m

    def lightmap(self, img, coords):
        """the swamp's own lightmap (SWAMP_LM px, row 0 = y min) cut from the map's bake img given on coords x coords"""
        from scipy import ndimage
        x0, y0, x1, y1 = self.lm_box
        n = SWAMP_LM_MASKA if self.maska else SWAMP_LM
        gx = x0 + (np.arange(n) + 0.5) / n * (x1 - x0)
        gy = y0 + (np.arange(n) + 0.5) / n * (y1 - y0)
        step = coords[1] - coords[0]
        cx, cy = np.meshgrid((gx - coords[0]) / step, (gy - coords[0]) / step)
        return np.stack([ndimage.map_coordinates(img[..., k].astype(np.float64), [cy, cx], order=1, mode='nearest')
                         for k in range(img.shape[-1])], -1)


class Ciek:
    """ONE stream / river: the old WODA format (course + optional round lake of its own) or one entry of "rzeki" ending
    in another water `cel` (a Zbiornik or another Ciek: a tributary) or off the map; starting at another water
    (start_level: a branch / a lake outflow). The container Woda is made of these."""
    def __init__(self, cfg, tileset, half, hsample, tex=None, cel=None, start_level=None, suffix=''):
        self.tex = tex or f'{tileset}_woda'
        self.suffix = suffix
        self.cel = cel
        self.raised = 0.0
        self.clear = float(cfg.get('przejrzystosc', CLEAR))
        self.look = look_of(cfg)
        # kind of water (game presets): "nurt" of the stream / river, "rodzaj" of the lake, "kolor_wody" (name or
        # [r, g, b]); "brod": deepest water Geralt may wade (game: 1.1-1.3 m; deeper there is no walkable floor)
        self.nurt = NURT[cfg.get('nurt', 'szybki')]
        self.tafla = TAFLA[(cfg.get('jezioro') or {}).get('rodzaj', 'jezioro')]
        kol = cfg.get('kolor_wody', 'rzeka')
        self.color = KOLORY[kol] if isinstance(kol, str) else ' '.join(f'{float(c):.3f}' for c in kol[:3])
        self.walk_depth = float(cfg.get('brod', NAV_DEPTH))
        self.half = half
        # "brzeg": the cut banks reach at most this far beyond the water (m); None = unlimited (gentle terrain).
        # In a canyon the unlimited 0.6 bank cone would slice the walls tens of metres away.
        self.bank_max = cfg.get('brzeg')
        self.shore_tex = cfg.get('brzeg_tekstura', SHORE) or None
        self.depth = float(cfg.get('glebokosc', 0.45))
        w0, w1 = cfg.get('szerokosc', [2.5, 4.5])
        # "koniec": "krawedz" = a river running off the map: the whole course is stream, there is no lake
        self.lake = cfg.get('koniec', 'jezioro') != 'krawedz' and cel is None     # a round lake of its own
        self.ujscie = self.lake or cel is not None      # the course ends in still / other water (a mouth)
        if self.lake:
            # a lake alone (no stream: a stub inside the lake, no stream meshes) or a stream alone (small pool at its end)
            j = cfg.get('jezioro') or {'srodek': cfg['strumien'][-1], 'promien': 2.5, 'glebokosc': 0.8}
            self.C = np.array(j['srodek'], np.float64)
            self.R = float(j['promien'])
            self.LD = float(j.get('glebokosc', 1.6))
            route = cfg.get('strumien') or [[self.C[0] + 0.5 * self.R, self.C[1]], [self.C[0], self.C[1]]]
        else:
            route = cfg['strumien']
            self.C, self.R, self.LD = np.array(route[-1], np.float64), 0.0, 0.0
        self.P = _catmull(route, 0.5)
        seg = np.linalg.norm(np.diff(self.P, axis=0), axis=1)
        self.s = np.concatenate([[0], np.cumsum(seg)])
        if self.ujscie:
            em = self._em(self.P[:, 0], self.P[:, 1])
            inside = np.where(em >= -OVERLAP)[0]
            assert len(inside), ('strumień nie dochodzi do jeziora (ostatni punkt ma leżeć w jeziorze)' if self.lake else
                                 'rzeka nie dochodzi do wody, do której ma wpadać ("do": ostatni punkt ma leżeć w niej)')
            self.k_mouth = int(inside[0])                   # first sample over the lake water
            self.s_mouth = self.s[self.k_mouth]
            shore = np.where(em >= 0)[0]
            self.k_shore = int(shore[0]) if len(shore) else len(self.P) - 1     # where the course crosses the shore
            # lake level: lowest 20 % of the natural ground around the shore, unless given
            if not self.lake:                               # the level of the water it flows into
                self.L = float(cel.level_at(self.P[self.k_shore]))
            elif j.get('poziom') is not None:
                self.L = float(j['poziom'])
            else:
                a = np.linspace(0, 2 * np.pi, 96, endpoint=False)
                ring = hsample(self.C[0] + (self.R + 1.5) * np.cos(a), self.C[1] + (self.R + 1.5) * np.sin(a))
                self.L = float(np.percentile(ring, 20) - 0.1)
        else:
            self.k_mouth = self.k_shore = len(self.P)       # no mouth: every sample is stream
            self.s_mouth = self.s[-1]
            self.L = -np.inf                                # set to the level at the end of the course below
        # stream surface: never above the natural ground along the course (minus a margin), falling at least
        # `spadek` m per m from every point upstream (so the flat part flows too), not below the lake, = L at the
        # mouth; smoothed (a moving average of a non-increasing sequence stays non-increasing)
        hs = hsample(self.P[:, 0], self.P[:, 1])
        G = float(cfg.get('spadek', 0.02))
        surf = hs - self.depth * 0.5
        if start_level is not None:                     # a branch / outflow: starts at the level of its source
            surf[0] = min(surf[0], float(start_level))
        for k in range(1, len(surf)):
            surf[k] = min(surf[k], surf[k - 1] - G * (self.s[k] - self.s[k - 1]))
        surf = np.maximum(surf, self.L)
        surf[self.k_mouth:] = self.L
        k = 9
        pad = np.concatenate([np.full(k, surf[0]), surf, np.full(k, self.L if self.ujscie else surf[-1])])
        raw = surf
        # not above the raw profile (the average lifts the top of the cascade over the ground); min of two
        # non-increasing sequences is non-increasing
        surf = np.minimum(np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), 'same')[k:-k], raw)
        surf[self.k_mouth:] = self.L
        self.surf = np.maximum(surf, self.L)
        if not self.ujscie:
            self.L = float(self.surf[-1])
        # one reflection plane for all water of the area: the lake level, for a river the middle of its fall
        # AT THE TOP of the water (2026-11-21, game test: "tafla lustra" although the bed was there): the game
        # draws the refraction (= the bed seen through the water) only from what lies UNDER this plane, and every
        # official water is flat with the plane at its highest level (l08 river 6.87..7.49 m, plane 7.30; gl41 =
        # its top). With the plane in the middle of a falling river the upper half lost its bed and showed the sky.
        # The reflection is about the same plane, but fresnel (1 - cos)^5 keeps it ~0 except at grazing angles.
        self.plane_z = float(max(np.max(self.surf), self.L)) + 0.02
        f = np.clip(self.s / max(self.s_mouth, 1e-6), 0, 1)
        # the spring starts narrow and shallow; a river coming in over the map edge / a waterfall does not
        taper = np.clip(self.s / 3.0, 0.25, 1) if cfg.get('poczatek', 'zrodlo') == 'zrodlo' else np.ones(len(self.s))
        if cfg.get('szerokosci'):                       # width given at every route point
            rp = np.asarray(route, np.float64)
            rs = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rp, axis=0), axis=1))])
            width = np.interp(self.s / self.s[-1], rs / rs[-1], np.asarray(cfg['szerokosci'], np.float64))
        else:
            width = w0 + (w1 - w0) * f
        self.hw = width / 2 * taper
        self.dep = self.depth * taper
        self.slope = -np.gradient(self.surf, self.s)
        # waterfalls: the steep stretch of the surface near the configured point: lip = where it starts, foot = where
        # it ends. slope_tex = the slope the depth texture is painted from: a foam pool is added at each foot
        self.falls = []
        self.slope_tex = self.slope
        wod = cfg.get('wodospad') or []
        for f in [wod] if isinstance(wod, dict) else wod:
            near = np.where((np.linalg.norm(self.P - np.asarray(f['pkt'], np.float64), axis=1) < FALL_REACH)
                            & (self.slope > FALL_SLOPE))[0]
            if not len(near):
                continue
            k0, k1 = int(near[0]), int(near[-1])
            self.falls.append({'k0': k0, 'k1': k1, 'efekt': f.get('efekt', 'fx_waterfall01'),
                               'dzwiek': f.get('dzwiek', 'amb_waterfall_l')})
            pool = 0.22 * np.exp(-((self.s - self.s[k1] - 3.0) / 5.0) ** 2) * (self.s >= self.s[k1] - 1.0)
            self.slope_tex = np.maximum(self.slope_tex, pool)
        mosty = cfg.get('most') or []
        self.bridges = []
        for b in [mosty] if isinstance(mosty, dict) else mosty:
            az = np.radians(float(b['azymut']))
            self.bridges.append({'B': np.array(b['pkt'], np.float64), 'a': np.array([np.cos(az), np.sin(az)]),
                                 'n': np.array([-np.sin(az), np.cos(az)]), 'L': float(b['dlugosc']),
                                 'W': float(b['szerokosc']), 'z': b.get('z'), 'z0': None, 'z1': None})
        self.atlas = None
        if cfg.get('tekstura') == 'wzdluz':
            assert not self.lake, '"tekstura": "wzdluz" tylko dla rzeki bez jeziora ("koniec": "krawedz")'
            px = int(cfg.get('tekstura_px', 1024))
            band = 2 * (float(self.hw.max()) + OVERLAP + ATLAS_GAP)      # height of one row, metres
            for mpp in ATLAS_MPP:
                size = px * mpp
                rows, piece = int(size // band), size - 2 * ATLAS_PAD
                if rows * piece >= self.s[-1] + 2 * OVERLAP:
                    break
            else:
                raise AssertionError(f'rzeka {self.s[-1]:.0f} m nie mieści się w teksturze {px} px')
            self.atlas = {'px': px, 'mpp': mpp, 'size': size, 'band': band, 'piece': piece, 'rows': rows}
        # flow coordinate: metres along the course, stretched where it is steep -> the bumps (constant speed in
        # texture units) run up to FAST times faster on the cascade, in ONE node without seams
        stretch = np.clip(1.0 + 4.0 * self.slope, 1.0, FAST)
        self.v = FLOW * np.concatenate([[0], np.cumsum(seg / (UV_SCALE * 0.5 * (stretch[1:] + stretch[:-1])))])

    # -------------------------------------------------------------- distance fields
    def _nearest(self, x, y):
        """nearest point of the course: distance d, sample index (float) -> interpolated surf, hw, depth, slope"""
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        sh = x.shape
        q = np.stack([x.ravel(), y.ravel()], -1)
        a, b = self.P[:-1], self.P[1:]
        ab = b - a
        L2 = np.maximum((ab ** 2).sum(1), 1e-12)
        best_d = np.full(len(q), np.inf)
        best_t = np.zeros(len(q))
        try:                                           # nearest sample (KD tree), then its two segments
            from scipy.spatial import cKDTree
            _, ki = cKDTree(self.P).query(q)
            for j in (np.clip(ki - 1, 0, len(a) - 1), np.clip(ki, 0, len(a) - 1)):
                t = np.clip(((q - a[j]) * ab[j]).sum(-1) / L2[j], 0, 1)
                dd = np.linalg.norm(q - (a[j] + t[:, None] * ab[j]), axis=-1)
                better = dd < best_d
                best_d[better], best_t[better] = dd[better], (j + t)[better]
            ki = np.arange(len(self.P))
            g = lambda arr: np.interp(best_t, ki, arr).reshape(sh)
            return best_d.reshape(sh), best_t.reshape(sh), g
        except ImportError:
            pass
        for i0 in range(0, len(q), 4096):
            qq = q[i0:i0 + 4096]
            t = np.clip(((qq[:, None, :] - a[None]) * ab[None]).sum(-1) / L2[None], 0, 1)
            pr = a[None] + t[..., None] * ab[None]
            dd = np.linalg.norm(qq[:, None, :] - pr, axis=-1)
            j = dd.argmin(1)
            best_d[i0:i0 + 4096] = dd[np.arange(len(qq)), j]
            best_t[i0:i0 + 4096] = j + t[np.arange(len(qq)), j]
        ki = np.arange(len(self.P))
        g = lambda arr: np.interp(best_t, ki, arr).reshape(sh)
        return best_d.reshape(sh), best_t.reshape(sh), g

    def fields(self, x, y):
        """-> d, t, surf, hw, dep, slope (stream) and r (lake) at the points"""
        d, t, g = self._nearest(x, y)
        r = np.hypot(np.asarray(x) - self.C[0], np.asarray(y) - self.C[1])
        return d, t, g(self.surf), g(self.hw), g(self.dep), g(self.slope_tex), r

    def _em(self, x, y):
        """signed distance into the water the course ends in (> 0 inside): its own round lake or the target"""
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        if self.lake:
            return self.R - np.hypot(x - self.C[0], y - self.C[1])
        if self.cel is not None:
            return self.cel.sdf(x, y)
        return np.full(np.shape(x), -np.inf)

    # as the target of another course (a tributary flows into this one)
    def sdf(self, x, y):
        """> 0 inside the stream water (distance to its bank), -inf beyond its mouth"""
        d, t, surf, hw, dep, slope, r = self.fields(x, y)
        return np.where(t < self.k_mouth + 1, hw - d, -np.inf)

    def level_at(self, p):
        d, t, surf, hw, dep, slope, r = self.fields(np.array([p[0]]), np.array([p[1]]))
        return float(surf[0]) if t[0] < self.k_mouth + 1 else float(self.L)

    @property
    def top(self):
        return float(max(np.max(self.surf), self.L))

    @property
    def has_stream(self):
        return self.k_mouth >= 2

    def _atlas_uv(self, s, c, i):
        """river coordinates (s along from the first point, c across from the axis, piece i) -> uv0"""
        a = self.atlas
        return np.stack([(ATLAS_PAD + s - i * a['piece']) / a['size'], ((i + 0.5) * a['band'] + c) / a['size']], -1)

    def _atlas_piece(self, s):
        a = self.atlas
        return np.clip(np.floor(np.asarray(s) / a['piece']), 0, a['rows'] - 1).astype(int)

    # -------------------------------------------------------------- terrain
    def carve(self, X, Y, H, inny=None):
        """the height grid with the river bed / lake bowl / bridge abutments cut in; inny = grid mask of OTHER water
        already cut (the levees of this course are not raised there)"""
        return self._carve_course(X, Y, H, inny)

    def _carve_course(self, X, Y, H, inny=None):
        d, t, surf, hw, dep, _, r = self.fields(X, Y)
        Hc = H.copy()
        # 1. stream channel (also inside the lake: the lake bowl is deeper anyway)
        ch = np.where(d < hw, surf - dep * (1 - (d / np.maximum(hw, 1e-6)) ** 2), surf + BANK * (d - hw))
        if self.bank_max is not None:
            ch = np.where(d - hw > self.bank_max, np.inf, ch)
        Hc = np.minimum(Hc, ch)
        # 2. lake bowl
        if self.lake:
            bowl = np.where(r < self.R, self.L - self.LD * (1 - (r / self.R) ** 2), self.L + BANK * (r - self.R))
            if self.bank_max is not None:
                bowl = np.where(r - self.R > self.bank_max, np.inf, bowl)
            Hc = np.minimum(Hc, bowl)
        raised = np.zeros_like(H)
        # 3. stream levees (not at the mouth / inside the lake): the banks just outside the water stay above it
        e = d - hw
        lev = surf + np.minimum(BANK * e, 0.3) - np.maximum(0, e - 1.0) * BANK
        m = (e > 0) & (t < self.k_mouth) & (self._em(X, Y) < -OVERLAP) if self.ujscie else e > 0
        if inny is not None:
            m &= ~inny
        new = np.where(m, np.maximum(Hc, lev), Hc)
        raised = np.maximum(raised, new - Hc)
        Hc = new
        # 4. lake levee, except where the stream comes in
        if self.lake:
            e = r - self.R
            lev = self.L + np.minimum(BANK * e, 0.3) - np.maximum(0, e - 1.0) * BANK
            m = (e > 0) & (d > hw + 1.0)
            if inny is not None:
                m &= ~inny
            new = np.where(m, np.maximum(Hc, lev), Hc)
            raised = np.maximum(raised, new - Hc)
        self.raised = float(raised.max())
        for br in self.bridges:
            # abutments: beside the water under the deck (and a little around it) the ground rises steeply from
            # the water line to the deck height and stays level there, so both deck ends lie on the ground
            la, lb = self._bridge_local(br, X, Y)
            if br['z'] is None:
                k = int(np.argmin(np.linalg.norm(self.P - br['B'], axis=1)))
                br['z'] = float(self.surf[k] + BRIDGE_CLEAR)
            e = d - hw
            zt = np.minimum(br['z'], surf + BRIDGE_BANK * np.maximum(e, 0))
            w = ((1 - _smooth(br['W'] / 2 + 0.5, br['W'] / 2 + 2.5, np.abs(lb)))
                 * (1 - _smooth(br['L'] / 2 + 2.0, br['L'] / 2 + 6.0, np.abs(la))) * (e > 0))
            new = new * (1 - w) + zt * w
        return new

    # -------------------------------------------------------------- objects for the module
    def objects(self):
        """what the module needs beside the model (model coordinates): effect placeables and sounds of the
        waterfalls -> {'placeables': [{'szablon', 'pos', 'yaw' (deg), 'skala'}], 'sounds': [{'wav', 'pos', 'min', 'max'}]}"""
        out = {'placeables': [], 'sounds': []}
        if not self.falls:
            return out
        T = np.gradient(self.P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        for f in self.falls:
            k0, k1 = f['k0'], f['k1']
            t, w = T[k0], 2 * float(self.hw[k0])
            n = max(1, int(round(w / FALL_FX_W)))
            # the effect's own -y is where the water falls to: placeable yaw so that local -y = downstream
            yaw = float(np.degrees(np.arctan2(t[0], -t[1])))
            for i in range(n):
                c = (i + 0.5) / n * w - w / 2
                p = self.P[k0] + np.array([-t[1], t[0]]) * c
                out['placeables'].append({'szablon': f['efekt'], 'pos': [round(float(p[0]), 2), round(float(p[1]), 2),
                                                                         round(float(self.surf[k0]) + 0.05, 2)],
                                          'yaw': round(yaw, 1), 'skala': 1.0})
            out['sounds'].append({'wav': f['dzwiek'], 'pos': [round(float(self.P[k1, 0]), 2), round(float(self.P[k1, 1]), 2),
                                                               round(float(self.surf[k1]) + 1.0, 2)],
                                  'min': 10.0, 'max': 70.0})
            f['opis'] = (f'lustro {self.surf[k0]:.2f} -> {self.surf[k1]:.2f} m na {self.s[k1] - self.s[k0]:.1f} m biegu, '
                         f'szerokość {w:.1f} m, {n} x {f["efekt"]}, dźwięk {f["dzwiek"]}')
        return out

    # -------------------------------------------------------------- bridges
    @staticmethod
    def _bridge_local(br, x, y):
        """-> (along the deck, across the deck) in metres from the bridge point"""
        dx, dy = np.asarray(x, np.float64) - br['B'][0], np.asarray(y, np.float64) - br['B'][1]
        return dx * br['a'][0] + dy * br['a'][1], dx * br['n'][0] + dy * br['n'][1]

    @staticmethod
    def _deck_z(br, la):
        return br['z0'] + (br['z1'] - br['z0']) * np.clip((np.asarray(la) + br['L'] / 2) / br['L'], 0, 1)

    def fit_bridges(self, hsample):
        """deck ends at the height of the finished ground there (after the roads were cut in); the deck is a
        straight line between them"""
        for br in self.bridges:
            e0, e1 = br['B'] - br['a'] * br['L'] / 2, br['B'] + br['a'] * br['L'] / 2
            br['z0'], br['z1'] = float(hsample(e0[0], e0[1])), float(hsample(e1[0], e1[1]))

    def split_roads(self, drogi):
        """config DROGI (list of roads) without the stretches lying on a deck: the road ends 0.3 m under each deck
        end. Roads that touch no bridge are returned untouched (the same objects)."""
        if not self.bridges or not isinstance(drogi, (list, tuple)):
            return drogi
        out = []
        for r in drogi:
            P = np.asarray(r['pkt'], np.float64)
            seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
            s = np.concatenate([[0], np.cumsum(seg)])
            t = np.unique(np.concatenate([s, np.arange(0, s[-1], 0.25)]))
            Q = np.stack([np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])], -1)
            on = np.zeros(len(Q), bool)
            for br in self.bridges:
                la, lb = self._bridge_local(br, Q[:, 0], Q[:, 1])
                on |= (np.abs(la) < br['L'] / 2 - 0.3) & (np.abs(lb) < br['W'] / 2 + 1.0)
            if not on.any():
                out.append(r)
                continue
            orig = np.isin(t, s)                       # keep the road's own points + the two ends at the deck
            i = 0
            while i < len(Q):
                if on[i]:
                    i += 1
                    continue
                j = i
                while j + 1 < len(Q) and not on[j + 1]:
                    j += 1
                keep = [k for k in range(i, j + 1) if orig[k] or k in (i, j)]
                if len(keep) >= 2 and t[j] - t[i] > 1.0:
                    out.append(dict(r, pkt=[[round(float(Q[k, 0]), 2), round(float(Q[k, 1]), 2)] for k in keep]))
                i = j + 1
        return out

    def bridge_nav(self, x, y):
        """grid points carried by a deck (also 0.6 m onto the ground at both ends) -> (mask, deck z there): the
        navigation is built as if the deck were ground"""
        m, z = np.zeros(np.shape(x), bool), np.zeros(np.shape(x))
        for br in self.bridges:
            la, lb = self._bridge_local(br, x, y)
            on = (np.abs(la) <= br['L'] / 2 + 0.6) & (np.abs(lb) <= br['W'] / 2 - 0.4)
            m |= on
            z = np.where(on, self._deck_z(br, la), z)
        return m, z

    def under_bridge(self, x, y, z):
        """points of the terrain under a deck (the river bed and banks there must not be walkable)"""
        m = np.zeros(np.shape(x), bool)
        for br in self.bridges:
            la, lb = self._bridge_local(br, x, y)
            m |= (np.abs(la) < br['L'] / 2) & (np.abs(lb) < br['W'] / 2) & (z < self._deck_z(br, la) - 0.3)
        return m

    def bridge_walk(self):
        """walkable decks -> [(V (k, 3), F (m, 3))], triangles counter-clockwise from above"""
        out = []
        for br in self.bridges:
            na = max(2, int(np.ceil(br['L'] / 2.0)) + 1)
            la = np.linspace(-br['L'] / 2, br['L'] / 2, na)
            lb = np.array([-br['W'] / 2, 0.0, br['W'] / 2])
            A, Bq = np.meshgrid(la, lb, indexing='ij')
            xy = br['B'] + A[..., None] * br['a'] + Bq[..., None] * br['n']
            V = np.concatenate([xy.reshape(-1, 2), self._deck_z(br, A).reshape(-1, 1)], 1)
            F = []
            for i in range(na - 1):
                for j in range(2):
                    v00, v01, v10, v11 = i * 3 + j, i * 3 + j + 1, (i + 1) * 3 + j, (i + 1) * 3 + j + 1
                    F += [[v00, v10, v11], [v00, v11, v01]]
            out.append((V, np.array(F)))
        return out

    def bridge_meshes(self, Mesh, lm_at):
        """simple plank bridges: deck slab, two beams under it, posts and a rail on each side.
        lm_at(x, y) -> (lightmap name, function xy (n, 2) -> uv0) of the lightmap tile there"""
        out = []
        for bi, br in enumerate(self.bridges):
            V, N, UV, F = [], [], [], []

            def box(a0, a1, b0, b1, z0, z1, follow=True):
                """box in deck coordinates (along a, across b, z relative to the deck line when follow)"""
                faces = [  # (4 corners counter-clockwise seen from outside, normal in (a, b, z))
                    ([(a0, b0, z1), (a1, b0, z1), (a1, b1, z1), (a0, b1, z1)], (0, 0, 1)),
                    ([(a0, b1, z0), (a1, b1, z0), (a1, b0, z0), (a0, b0, z0)], (0, 0, -1)),
                    ([(a0, b0, z0), (a1, b0, z0), (a1, b0, z1), (a0, b0, z1)], (0, -1, 0)),
                    ([(a1, b1, z0), (a0, b1, z0), (a0, b1, z1), (a1, b1, z1)], (0, 1, 0)),
                    ([(a1, b0, z0), (a1, b1, z0), (a1, b1, z1), (a1, b0, z1)], (1, 0, 0)),
                    ([(a0, b1, z0), (a0, b0, z0), (a0, b0, z1), (a0, b1, z1)], (-1, 0, 0))]
                for quad, nn in faces:
                    o = len(V)
                    for a, b, z in quad:
                        xy = br['B'] + a * br['a'] + b * br['n']
                        zz = z + (float(self._deck_z(br, a)) if follow else 0.0)
                        V.append([xy[0], xy[1], zz])
                        n3 = nn[0] * np.append(br['a'], 0) + nn[1] * np.append(br['n'], 0) + np.array([0, 0, nn[2]])
                        N.append(n3)
                        # planks run across the deck: texture u along the deck, v across / up
                        # texture: u along the deck (ends: across), v across the deck (sides and ends: up)
                        UV.append([a / 1.5, b / 1.5] if nn[2] else [(a if nn[1] else b) / 1.5, z / 1.5])
                    F.extend([[o, o + 1, o + 2], [o, o + 2, o + 3]])
            L, W = br['L'], br['W']
            box(-L / 2, L / 2, -W / 2, W / 2, -0.22, 0.0)                    # deck slab (top = walkable deck line)
            for b in (-W / 2 + 0.6, W / 2 - 0.6):                            # beams under the deck
                box(-L / 2, L / 2, b - 0.15, b + 0.15, -0.55, -0.22)
            for side in (-1, 1):                                             # railings
                b = side * (W / 2 - 0.08)
                npost = max(2, int(round(L / 2.5)) + 1)
                for a in np.linspace(-L / 2 + 0.15, L / 2 - 0.15, npost):
                    box(a - 0.07, a + 0.07, b - 0.07, b + 0.07, 0.0, 1.05)
                box(-L / 2, L / 2, b - 0.05, b + 0.05, 0.95, 1.05)
                box(-L / 2, L / 2, b - 0.04, b + 0.04, 0.5, 0.58)
            V = np.array(V)
            lm, uvf = lm_at(br['B'][0], br['B'][1])
            m = Mesh(f'most{self.suffix}_{bi}', V, np.array(N), uvf(V[:, :2]), np.array(UV), np.array(F), diffuse=BRIDGE_TEX,
                     lightmap=lm)
            out.append(m)
        return out

    def _course_level(self, x, y):
        """surface of the stream / river / lake only (no swamps), NaN elsewhere"""
        d, t, surf, hw, dep, slope, r = self.fields(x, y)
        W = np.full(np.shape(d), np.nan)
        st = (d < hw + OVERLAP) & (t < self.k_mouth + 1)
        W[st] = surf[st]
        if self.lake:
            lk = r < self.R + OVERLAP
            W[lk] = self.L
        return W

    def level(self, x, y):
        """water surface z at the points (extended a little beyond the shore), NaN where there is no water"""
        return self._course_level(x, y)

    def shore(self, x, y):
        """-> (inside distance to the shore line in m: > 0 in the water, < 0 on land; mouth distance)"""
        d, t, surf, hw, dep, slope, r = self.fields(x, y)
        e_l = self.R - r if self.lake else np.full(np.shape(d), -np.inf)
        e_s = np.where(t < self.k_shore + 1, hw - d, -np.inf) if self.has_stream else np.full(np.shape(d), -np.inf)
        km = min(self.k_shore, len(self.P) - 1)
        dm = np.hypot(np.asarray(x) - self.P[km, 0], np.asarray(y) - self.P[km, 1])
        return np.maximum(e_s, e_l), e_s, e_l, dm, slope, hw

    def shore_mask(self, n):
        """painted-ground mask (n x n, row 0 = north) of the shore band: 1 in the water and at the shore line, soft
        edge SHORE_W (+ 15 % of the stream half width) out into the grass"""
        c = (np.arange(n) + 0.5) / n * 2 * self.half - self.half
        X, Y = np.meshgrid(c, c[::-1])
        e, e_s, e_l, dm, slope, hw = self.shore(X, Y)
        width = SHORE_W + 0.15 * (hw if self.has_stream else 0)
        return np.clip(1 - _smooth(SHORE_FULL, SHORE_FULL + width, -e), 0, 1)

    def fine(self, x, y, h=None):
        """grid points where the terrain must be the finest (rtin force): FINE m around the shore line (on a plain
        bank slope the adaptive mesh kept triangles of several metres there)"""
        return np.abs(self.shore(x, y)[0]) < FINE

    def detail(self, x, y):
        """factor for rtin.rtin_errors(H, scale): WATER_DETAIL in the water and DETAIL_REACH m around it"""
        return np.where(self.shore(x, y)[0] > -DETAIL_REACH, WATER_DETAIL, 1.0)

    def meshes(self, Mesh):
        """-> list of Mesh with .shader (lines) and .plane (n, d) for mdb_transplant"""
        return self._course_meshes(Mesh)

    def _course_meshes(self, Mesh):
        out = []
        half = self.half
        b0, side = self._uvbox()
        mapuv = lambda v: (v[:, :2] - b0) / side
        plane = (0.0, 0.0, 1.0, -self.plane_z)           # one plane for all water of the area (as the l08 river)
        wobble = 0.5 / (self.atlas['size'] if self.atlas else side)   # depth texture wobble ~0.5 m (l08: 0.01 of ~270 m)
        if self.has_stream:
            # ONE ribbon from the spring into the lake: it runs on 1.5 m inside the lake, 3 cm under its surface
            # (the lake is drawn over it there; seam in the calm, clear water of the mouth)
            if self.ujscie:
                inner = np.where(self._em(self.P[:, 0], self.P[:, 1]) >= 1.5)[0]
                k_end = int(inner[0]) if len(inner) else len(self.P) - 1
                k_end = max(k_end, self.k_mouth + 1)
            else:
                k_end = len(self.P) - 1                  # a river: to the last point (and OVERLAP beyond, below)
            T = np.gradient(self.P, axis=0)
            T /= np.linalg.norm(T, axis=1, keepdims=True)
            Nn = np.stack([-T[:, 1], T[:, 0]], -1)
            across = np.linspace(-1, 1, 7)
            # rows: one OVERLAP m behind the spring (the upstream edge goes into the slope too), then every sample
            # (point, normal across, half width of the mesh, z, flow v, s along the course)
            rows = [(self.P[0] - T[0] * OVERLAP, Nn[0], self.hw[0] + OVERLAP, self.surf[0],
                     self.v[0] - OVERLAP / UV_SCALE, -OVERLAP)]
            for k in range(k_end + 1):
                rows.append((self.P[k], Nn[k], self.hw[min(k, self.k_mouth)] + OVERLAP,
                             self.surf[k] if k < self.k_mouth else self.L - DIP, self.v[k], self.s[k]))
            if not self.ujscie:                          # the downstream edge runs on beyond the last point too
                rows.append((self.P[-1] + T[-1] * OVERLAP, Nn[-1], self.hw[-1] + OVERLAP, self.surf[-1],
                             self.v[-1] + OVERLAP / UV_SCALE, self.s[-1] + OVERLAP))
            if self.atlas:
                # river-space depth texture: at every piece border the row is doubled (same place, uv0 of both
                # pieces) and no face joins the two copies
                piece = self._atlas_piece([r[5] for r in rows])
                doubled, cut = [], []
                for i, r in enumerate(rows):
                    if i and piece[i] != piece[i - 1]:
                        doubled.append(r + (piece[i - 1],))
                        cut.append(len(doubled) - 1)     # no faces between this row and the next
                    doubled.append(r + (piece[i],))
                rows, cut = doubled, set(cut)
            else:
                cut = set()
            V, UV1, UV0 = [], [], []
            for row in rows:
                p0, nn, w, z, vv, ss = row[:6]
                for c in across:
                    p = p0 + nn * c * w
                    V.append([p[0], p[1], z])
                    UV1.append([c * w / UV_SCALE, vv])
                    if self.atlas:
                        UV0.append(self._atlas_uv(ss, c * w, row[6]))
            V, UV1 = np.array(V), np.array(UV1)
            nc, nr = len(across), len(rows)
            F = []
            for i in range(nr - 1):
                if i in cut:
                    continue
                for j in range(nc - 1):
                    v00, v01 = i * nc + j, i * nc + j + 1
                    v10, v11 = v00 + nc, v01 + nc
                    F += [[v00, v11, v10], [v00, v01, v11]]
            F = np.array(F)
            cr = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            flip = cr[:, 2] < 0                          # counter-clockwise from above (normals up)
            F[flip] = F[flip][:, [0, 2, 1]]
            m = Mesh('woda_s' + self.suffix, V, np.tile([0, 0, 1.0], (len(V), 1)), np.array(UV0) if self.atlas else mapuv(V), UV1, F)
            m.shader = shader_lines(self.tex, self.nurt, wobble, self.look)
            m.plane = plane
            out.append(m)
        if not self.lake:
            return out
        # lake disc: rings every metre, 64 segments, into the banks
        rings = np.concatenate([np.arange(0, self.R + OVERLAP, 1.0)[1:], [self.R + OVERLAP]])
        seg = 64
        ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
        V = [[self.C[0], self.C[1], self.L]]
        for rr in rings:
            V += [[self.C[0] + rr * np.cos(q), self.C[1] + rr * np.sin(q), self.L] for q in ang]
        V = np.array(V)
        F = [[0, 1 + j, 1 + (j + 1) % seg] for j in range(seg)]
        for i in range(len(rings) - 1):
            o0, o1 = 1 + i * seg, 1 + (i + 1) * seg
            for j in range(seg):
                j1 = (j + 1) % seg
                F += [[o0 + j, o1 + j, o1 + j1], [o0 + j, o1 + j1, o0 + j1]]
        F = np.array(F)
        m = Mesh('woda_j' + self.suffix, V, np.tile([0, 0, 1.0], (len(V), 1)), mapuv(V), V[:, :2] / UV_SCALE, F)
        m.shader = shader_lines(self.tex, self.tafla, wobble, self.look)
        m.plane = plane
        out.append(m)
        return out

    # -------------------------------------------------------------- depth texture
    def _uvbox(self):
        """(corner, side) of the square the map-space depth texture covers: the whole map for the old single course
        (byte-identical builds), only the course itself for the courses of "rzeki" (a 1024 px texture of the whole
        map for a 100 m tributary was 5 MB)"""
        if not self.suffix:
            return np.array([-self.half, -self.half]), 2 * self.half
        r = float(self.hw.max()) + OVERLAP + 4.0
        lo, hi = self.P.min(0) - r, self.P.max(0) + r
        side = float(max(hi - lo))
        return (lo + hi) / 2 - side / 2, side

    def depth_px(self):
        if self.atlas:
            return self.atlas['px']
        side = self._uvbox()[1]
        p = 256 if self.suffix else 512
        while p < min(1024, 4 * side):
            p *= 2
        return p

    def depth_rgba(self, px=None):
        """(px, px, 4) R G B A 0..255, row 0 = y -half (uv0 v = 0): A = 'depth' (0 at the shore line), R = foam"""
        px = px or self.depth_px()
        fa, fr = _clear_params(self.clear)[:2]
        if self.atlas:
            return self._soften(self._atlas_rgba(px) * [fr, fr, fr, fa])
        b0, side = self._uvbox()
        c = (np.arange(px) + 0.5) / px * side
        X, Y = np.meshgrid(b0[0] + c, b0[1] + c)
        e, e_s, e_l, dm, slope, hw = self.shore(X, Y)
        if self.lake:
            # lake: clear at the shore, darker / bumpier towards the deep middle
            q = np.clip(1 - (np.hypot(X - self.C[0], Y - self.C[1]) / self.R) ** 2, 0, 1)
            A_l = _smooth(0.0, min(3.0, 0.4 * self.R), e_l) * (0.45 + 0.4 * q)
            A = np.where(e_l > 0, A_l, 0.0)
            R = 40 * np.exp(-((e_l - 0.6) / 0.5) ** 2) * (e_l > -0.2)
        else:
            A, R = np.zeros(X.shape), np.zeros(X.shape)
        if self.has_stream:
            st = np.isfinite(e_s) & (e_s > 0) & (e_l <= 0)
            A_s, R_s = self._stream_ar(e_s, slope, hw)
            A = np.where(st, A_s, A)
            R = np.where(st, np.maximum(R, R_s), R)
            if self.ujscie:
                # mouth: calm, clear riffle where the stream node meets the lake node (seam invisible: flat normals)
                hwm = float(self.hw[min(self.k_mouth, len(self.hw) - 1)])
                calm = _smooth(hwm + 0.3, hwm + 3.0, dm)
                A = A * (0.2 + 0.8 * calm)
                R = np.maximum(R, 90 * (1 - calm) * (e > -0.2))
        img = np.stack([R * fr, R * fr, R * fr, A * 255 * fa], -1)
        return self._soften(img)

    @staticmethod
    def _soften(img):
        """soften one texel (the shore line runs between texels)"""
        k = np.array([1, 2, 1], float) / 4
        for ax in (0, 1):
            img = np.apply_along_axis(lambda a: np.convolve(np.pad(a, 1, mode='edge'), k, 'valid'), ax, img)
        return np.clip(img, 0, 255)

    def _stream_ar(self, e_s, slope, hw):
        """stream water: A ('depth': 0 at the shore line, more on steep parts) and foam R from the distance to the
        shore inside the water e_s (m), the slope of the surface and the half width"""
        steep = np.clip(slope / 0.25, 0, 1)
        A = (0.5 + 0.35 * steep) * _smooth(0.0, 0.6 + 0.2 * hw, e_s)
        R = 70 * np.exp(-((e_s - 0.45) / 0.35) ** 2) + 220 * np.clip((slope - 0.08) / 0.25, 0, 1)
        return A, R

    def _atlas_rgba(self, px):
        """river-space depth texture: texel -> (row = piece, s along, c across) -> the same A / R as in map space"""
        a = self.atlas
        t = (np.arange(px) + 0.5) * a['mpp']
        Xm, Ym = np.meshgrid(t, t)                       # metres along u, along v; row 0 = v 0
        row = np.floor(Ym / a['band']).astype(int)
        c = Ym - (row + 0.5) * a['band']
        ss = np.clip(row * a['piece'] + Xm - ATLAS_PAD, 0, self.s[-1])
        used = row * a['piece'] < self.s[-1] + ATLAS_PAD
        ki = ss / (self.s[1] - self.s[0])                # samples are evenly spaced
        idx = np.arange(len(self.s))
        hw = np.interp(ki, idx, self.hw)
        slope = np.interp(ki, idx, self.slope_tex)
        e_s = hw - np.abs(c)
        A, R = self._stream_ar(e_s, slope, hw)
        st = used & (e_s > 0)
        A, R = np.where(st, A, 0.0), np.where(st, R, 0.0)
        return np.stack([R, R, R, A * 255], -1)

    def depth_dds(self, hsample=None, head=None, px=None):
        """<tileset>_woda: 32-bit A8R8G8B8 like the game's river_alpha (alpha = depth, red = foam), mipmaps down to 1x1;
        head: the game's river_alpha DDS header (128 B) — its size fields are rewritten for px"""
        return _depth_dds(self.depth_rgba(px), head)

    def depth_files(self, head=None):
        return {f'{self.tex}.dds': self.depth_dds(None, head)}

    @property
    def opis(self):
        return (f'rzeka {getattr(self, "id", "")}: {self.s_mouth:.0f} m ({"1 węzeł" if self.has_stream else "brak"}), spadek '
                f'{self.surf[0] - self.L:.1f} m (źródło z {self.surf[0]:.2f})'
                + (f', jezioro r {self.R} m' if self.lake else '')
                + (f', wpada do {getattr(self.cel, "id", "?")}' if self.cel is not None else '')
                + f', poziom ujścia {self.L:.2f}, wały do {self.raised:.2f} m, tekstura głębokości {self.tex} '
                f'{self.depth_px()} px'
                + (f' w układzie rzeki ({self.atlas["mpp"] * 100:.1f} cm na teksel)' if self.atlas else ''))


def _depth_dds(img, head=None):
    """(px, px, 4) RGBA 0..255 -> 32-bit A8R8G8B8 DDS with mipmaps down to 1x1 (head: a 128 B header to reuse)"""
    px = img.shape[0]
    levels = [img]
    while levels[-1].shape[0] > 1:
        l = levels[-1]
        n = l.shape[0] // 2
        levels.append(l.reshape(n, 2, n, 2, 4).mean((1, 3)))
    if head is None:                           # flags 0xA1007: +20 is the linear size of the top level
        head = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, px, px, px * px * 4, 0, len(levels))
        head += struct.pack('<8I', 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
        head += struct.pack('<5I', 0x401008, 0, 0, 0, 0)
    head = bytearray(head)
    assert len(head) == 128
    struct.pack_into('<3I', head, 12, px, px, px * px * 4)
    struct.pack_into('<I', head, 28, len(levels))
    body = b''.join(np.clip(np.round(l[..., [2, 1, 0, 3]]), 0, 255).astype(np.uint8).tobytes() for l in levels)
    return bytes(head) + body


def _catmull_zamkniety(pts, step):
    """closed smooth curve (Catmull-Rom) through the outline points, resampled every ~step m -> (k, 2)"""
    p = np.asarray(pts, np.float64)
    n = len(p)
    out = []
    for i in range(n):
        a, b, c, d = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
        k = max(2, int(np.ceil(np.linalg.norm(c - b) / step)))
        t = np.linspace(0, 1, k, endpoint=False)[:, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.vstack(out)


def _sdf_pole(poly, x0, y0, w, h, res):
    """signed distance to a polygon on a grid (h, w) of res m from (x0, y0): > 0 inside (m)"""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    im = Image.new('1', (w, h), 0)
    ImageDraw.Draw(im).polygon([((x - x0) / res, (y - y0) / res) for x, y in poly], fill=1)
    m = np.asarray(im, bool)
    return (ndimage.distance_transform_edt(m) - ndimage.distance_transform_edt(~m)) * res


ZB_GLEBOKOSC = {'jezioro': 1.6, 'staw': 0.9, 'rozlewisko': 0.35}     # default depth (m) of each kind
ZB_TAFLA = {'jezioro': 'jezioro', 'staw': 'staw', 'rozlewisko': 'staw'}


# footbridges of a mask swamp: the plank bridges of the courses (deck, nav, walkmesh, meshes) - the same code
for _n in ('_bridge_local', '_deck_z', 'split_roads', 'bridge_nav', 'under_bridge', 'bridge_walk', 'bridge_meshes'):
    setattr(Bagno, _n, Ciek.__dict__[_n])
del _n


class Zbiornik:
    """A lake / pond / flood meadow of ANY shape (WODA "zbiorniki", 2026-11-23):
        {"id": "j1", "obrys": [[x, y], ...], "rodzaj": "jezioro" | "staw" | "rozlewisko", "glebokosc": m,
         "poziom": null (auto: low ground around the outline), "gladki": true (a smooth curve through the points)}
    terrain: a bowl from the outline (full depth `glebokosc` some metres in from the shore, flat beyond), cut banks
    outside, a low lip where the ground lies below the water; water: ONE flat node water_running (standing ripples of
    the game's lakes / ponds), the mesh border pulled onto the line OVERLAP m out of the outline; own depth texture
    <tileset>_jez<i> on uv0 over a square box (A 0 at the shore, foam band along it). A rozlewisko is a shallow pond
    you wade through."""
    RES = 0.5

    def __init__(self, z, cfg, tileset, half, hsample, idx):
        self.id = str(z.get('id', f'z{idx}'))
        self.rodzaj = z.get('rodzaj', 'jezioro')
        assert self.rodzaj in ZB_GLEBOKOSC, f'zbiornik {self.id}: rodzaj {self.rodzaj!r} (jezioro / staw / rozlewisko)'
        self.depth = float(z.get('glebokosc', ZB_GLEBOKOSC[self.rodzaj]))
        self.tex = f'{tileset}_jez{idx}'
        self.name = f'woda_z{idx}'
        self.half = half
        self.bank_max = cfg.get('brzeg')
        self.clear = float(cfg.get('przejrzystosc', CLEAR))
        self.look = look_of(cfg)
        self.tafla = TAFLA[ZB_TAFLA[self.rodzaj]]
        ob = np.asarray(z['obrys'], np.float64)
        assert len(ob) >= 3, f'zbiornik {self.id}: obrys ma mniej niż 3 punkty'
        if z.get('gladki', True):                             # a smooth shore through the points, not a polygon
            ob = _catmull_zamkniety(ob, 0.5)
        pad = 16.0
        self.x0, self.y0 = ob.min(0) - pad
        w, h = (np.ceil((ob.max(0) + pad - (self.x0, self.y0)) / self.RES).astype(int) + 1).tolist()
        self.e = _sdf_pole(ob, self.x0, self.y0, w, h, self.RES)
        self.E = float(max(self.e.max(), self.RES))          # the widest distance from the shore inside
        self.Er = float(np.clip(min(0.8 * self.E, 3.0 + 6.0 * self.depth), 1.0, None))   # full depth this far in
        if z.get('poziom') is not None:
            self.L = float(z['poziom'])
        else:                                                 # low ground just outside the outline
            yy, xx = np.nonzero((self.e > -2.0) & (self.e < -1.0))
            ring = hsample(self.x0 + xx * self.RES, self.y0 + yy * self.RES)
            self.L = float(np.percentile(ring, 20) - 0.1)
        lo, hi = ob.min(0) - OVERLAP - 2.0, ob.max(0) + OVERLAP + 2.0
        self.side = float(max(hi - lo))
        self.box0 = (lo + hi) / 2 - self.side / 2
        self.plane_z = self.L + 0.02
        self.raised = 0.0
        self.bridges, self.falls = [], []
        self.area = float((self.e > 0).sum() * self.RES ** 2)

    def _at(self, x, y):
        from scipy import ndimage
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        return ndimage.map_coordinates(self.e, [(y.ravel() - self.y0) / self.RES, (x.ravel() - self.x0) / self.RES],
                                       order=1, mode='constant', cval=-1e3).reshape(x.shape)

    def sdf(self, x, y):
        return self._at(x, y)

    def level_at(self, p):
        return self.L

    @property
    def top(self):
        return self.L

    def carve(self, X, Y, H, inny=None):
        e = self._at(X, Y)
        q = 1 - np.clip(e / self.Er, 0, 1)
        bowl = np.where(e > 0, self.L - self.depth * (1 - q * q), self.L + BANK * (-e))
        if self.bank_max is not None:
            bowl = np.where(-e > self.bank_max, np.inf, bowl)
        Hc = np.minimum(H, bowl)
        o = -e                                                # a low lip where the ground lies below the water
        lev = self.L + np.minimum(BANK * o, 0.3) - np.maximum(0, o - 1.0) * BANK
        m = o > 0
        if inny is not None:
            m &= ~inny
        new = np.where(m, np.maximum(Hc, lev), Hc)
        self.raised = float((new - Hc).max())
        return new

    def level(self, x, y):
        return np.where(self._at(x, y) > -OVERLAP, self.L, np.nan)

    def shore_e(self, x, y):
        return self._at(x, y)

    def shore_mask_part(self, x, y):
        return np.clip(1 - _smooth(SHORE_FULL, SHORE_FULL + SHORE_W, -self._at(x, y)), 0, 1)

    def fine(self, x, y, h=None):
        return np.abs(self._at(x, y)) < FINE

    def detail(self, x, y):
        return np.where(self._at(x, y) > -DETAIL_REACH, WATER_DETAIL, 1.0)

    def objects(self):
        return {'placeables': [], 'sounds': []}

    def meshes(self, Mesh):
        """one flat node: grid cells over the outline + OVERLAP, the border vertices pulled onto that line"""
        cell = float(np.clip(self.side / 150.0, 1.0, 4.0))
        while (self.side / cell + 2) ** 2 > 60000:           # 16-bit indices: <= 65535 vertices per node
            cell *= 1.25
        n = int(np.ceil(self.side / cell)) + 1
        gx = self.box0[0] + np.arange(n) * cell
        gy = self.box0[1] + np.arange(n) * cell
        GX, GY = np.meshgrid(gx, gy)
        E = self._at(GX, GY)
        keep = np.zeros((n - 1, n - 1), bool)
        for a in (E[:-1, :-1], E[1:, :-1], E[:-1, 1:], E[1:, 1:]):
            keep |= a > -OVERLAP
        used = np.zeros((n, n), bool)
        jj, ii = np.nonzero(keep)
        for dj in (0, 1):
            for di in (0, 1):
                used[jj + dj, ii + di] = True
        idx = -np.ones((n, n), int)
        idx[used] = np.arange(int(used.sum()))
        V = np.stack([GX[used], GY[used]], -1)
        ev = E[used]
        out = ev < -OVERLAP                                   # pull the outer corners in along the gradient
        if out.any():
            hstep = 0.25
            p = V[out]
            g = np.stack([self._at(p[:, 0] + hstep, p[:, 1]) - self._at(p[:, 0] - hstep, p[:, 1]),
                          self._at(p[:, 0], p[:, 1] + hstep) - self._at(p[:, 0], p[:, 1] - hstep)], -1)
            g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
            V[out] = p + g * (-OVERLAP - ev[out])[:, None]
        F = []
        for j, i in zip(jj, ii):
            a, b, c, d = idx[j, i], idx[j, i + 1], idx[j + 1, i + 1], idx[j + 1, i]
            F += [[a, b, c], [a, c, d]]
        F = np.array(F)
        V3 = np.column_stack([V, np.full(len(V), self.L)])
        cr = np.cross(V3[F[:, 1]] - V3[F[:, 0]], V3[F[:, 2]] - V3[F[:, 0]])
        F = F[np.abs(cr[:, 2]) > 1e-6]                        # degenerate after the pull
        cr = np.cross(V3[F[:, 1]] - V3[F[:, 0]], V3[F[:, 2]] - V3[F[:, 0]])
        flip = cr[:, 2] < 0
        F[flip] = F[flip][:, [0, 2, 1]]
        uv0 = np.clip((V - self.box0) / self.side, 0.001, 0.999)
        m = Mesh(self.name, V3, np.tile([0, 0, 1.0], (len(V3), 1)), uv0, V / UV_SCALE, F)
        m.shader = shader_lines(self.tex, self.tafla, 0.5 / self.side, self.look)
        m.plane = (0.0, 0.0, 1.0, -self.plane_z)
        return [m]

    def depth_px(self):
        return 1024 if self.side > 200 else 512

    def depth_files(self, head=None):
        px = self.depth_px()
        c = (np.arange(px) + 0.5) / px * self.side
        X, Y = np.meshgrid(self.box0[0] + c, self.box0[1] + c)        # row 0 = y min (uv0 v = 0)
        e = self._at(X, Y)
        q = np.clip(e / self.E, 0, 1)
        A = np.where(e > 0, _smooth(0.0, min(3.0, 0.4 * self.Er), e) * (0.45 + 0.4 * q), 0.0)
        if self.rodzaj == 'rozlewisko':                        # shallow: clear, flat, little foam
            A = A * 0.5
        R = (25 if self.rodzaj == 'rozlewisko' else 40) * np.exp(-((e - 0.6) / 0.5) ** 2) * (e > -0.2)
        fa, fr = _clear_params(self.clear)[:2]
        img = Ciek._soften(np.stack([R * fr, R * fr, R * fr, A * 255 * fa], -1))
        return {f'{self.tex}.dds': _depth_dds(img, head)}

    @property
    def opis(self):
        return (f'{self.rodzaj} {self.id}: {self.area:.0f} m², poziom {self.L:.2f} m, głębokość {self.depth:.2f} m, '
                f'wał do {self.raised:.2f} m, tekstura głębokości {self.tex} {self.depth_px()} px')


# keys of WODA that every course of "rzeki" takes over (unless it has its own)
WSPOLNE = ('przejrzystosc', 'kolor_wody', 'wyglad', 'brod', 'brzeg', 'brzeg_tekstura', 'nurt', 'spadek', 'glebokosc')
RZEKA_KLUCZE = ('szerokosc', 'szerokosci', 'glebokosc', 'spadek', 'poczatek', 'koniec', 'nurt', 'most', 'wodospad',
                'tekstura', 'tekstura_px', 'brzeg')


class Woda:
    """All water of a map (config WODA): the old single course (+ round lake), "rzeki" (more streams / rivers, each
    may flow "do" (into) another water and start "z" (from) another water), "zbiorniki" (lakes / ponds / flood
    meadows of any shape) and "bagno" (swamps). Shared: one reflection plane at the top of all running / still water,
    the shore band, the look of the surface. Old configs build exactly as before."""

    def __init__(self, cfg, tileset, half, hsample):
        self.half = half
        self.clear = float(cfg.get('przejrzystosc', CLEAR))
        self.look = look_of(cfg)
        kol = cfg.get('kolor_wody', 'rzeka')
        self.color = KOLORY[kol] if isinstance(kol, str) else ' '.join(f'{float(c):.3f}' for c in kol[:3])
        self.walk_depth = float(cfg.get('brod', NAV_DEPTH))
        self.shore_tex = cfg.get('brzeg_tekstura', SHORE) or None
        bagna = cfg.get('bagno') or []
        self.swamps = [Bagno(b, tileset, hsample, i) for i, b in enumerate([bagna] if isinstance(bagna, dict) else bagna)]
        self.zbiorniki = [Zbiornik(z, cfg, tileset, half, hsample, i) for i, z in enumerate(cfg.get('zbiorniki') or [])]
        ids = {zb.id: zb for zb in self.zbiorniki}
        self.cieki = []
        if cfg.get('strumien') or cfg.get('jezioro'):         # the old format: one course, its own round lake
            c = Ciek(cfg, tileset, half, hsample)
            c.id = str(cfg.get('id', 'rzeka'))
            self.cieki.append(c)
            ids[c.id] = c
        rzeki = list(enumerate(cfg.get('rzeki') or []))
        while rzeki:                                          # sources / targets first
            zostaly = []
            for i, r in rzeki:
                rid = str(r.get('id', f'r{i}'))
                do, z = r.get('do'), r.get('z')
                if (do and do not in ids) or (z and z not in ids):
                    zostaly.append((i, r))
                    continue
                rc = {k: cfg[k] for k in WSPOLNE if k in cfg}
                rc.update({k: r[k] for k in RZEKA_KLUCZE if k in r})
                rc['strumien'] = r['pkt']
                if z:
                    rc.setdefault('poczatek', 'krawedz')      # full width from the first point
                if not do and 'koniec' not in r:              # at the map edge: runs off it; inside: a small pool
                    last = np.abs(np.asarray(r['pkt'][-1], np.float64))
                    rc['koniec'] = 'krawedz' if last.max() >= half - 2.0 else 'jezioro'
                start = ids[z].level_at(r['pkt'][0]) - DIP if z else None
                c = Ciek(rc, tileset, half, hsample, tex=f'{tileset}_woda{len(self.cieki)}', cel=ids.get(do),
                         start_level=start, suffix=str(len(self.cieki)))
                c.id = rid
                self.cieki.append(c)
                ids[rid] = c
            if len(zostaly) == len(rzeki):
                raise ValueError('WODA rzeki: nieznane albo zapętlone "do" / "z": '
                                 + ', '.join(str(r.get('id', i)) for i, r in zostaly))
            rzeki = zostaly
        self.units = self.cieki + self.zbiorniki
        self.empty = not self.units
        if self.empty:                                        # swamps alone: no shore band (as before)
            self.shore_tex = None
        if self.units:                                        # ONE plane at the top of all running / still water
            top = max(u.top for u in self.units) + 0.02
            for u in self.units:
                u.plane_z = top

    # ---------------------------------------------------------------- terrain
    def carve(self, X, Y, H):
        new = H
        inny = np.zeros(np.shape(X), bool)
        for u in self.units:
            new = u.carve(X, Y, new, inny if inny.any() else None)
            inny |= u.level(X, Y) == u.level(X, Y)            # its water (not NaN), for the levees of the next ones
            inny |= u.shore_e(X, Y) > -1.0 if isinstance(u, Zbiornik) else u.shore(X, Y)[0] > -1.0
        for sw in self.swamps:
            new = sw.carve(X, Y, new)
        return new

    @property
    def raised(self):
        return max([u.raised for u in self.units] or [0.0])

    # ---------------------------------------------------------------- bridges (of the courses)
    @property
    def _mosty(self):
        return self.cieki + [sw for sw in self.swamps if sw.bridges]     # swamps: footbridges (mask swamps only)

    @property
    def bridges(self):
        return [b for c in self._mosty for b in c.bridges]

    @property
    def falls(self):
        return [f for c in self.cieki for f in c.falls]

    def fit_bridges(self, hsample):
        for c in self._mosty:
            c.fit_bridges(hsample)

    def split_roads(self, drogi):
        for c in self._mosty:
            drogi = c.split_roads(drogi)
        return drogi

    def bridge_nav(self, x, y):
        m, z = np.zeros(np.shape(x), bool), np.zeros(np.shape(x))
        for c in self._mosty:
            mc, zc = c.bridge_nav(x, y)
            z = np.where(mc, zc, z)
            m |= mc
        return m, z

    def under_bridge(self, x, y, z):
        m = np.zeros(np.shape(x), bool)
        for c in self._mosty:
            m |= c.under_bridge(x, y, z)
        return m

    def bridge_walk(self):
        return [w for c in self._mosty for w in c.bridge_walk()]

    def bridge_meshes(self, Mesh, lm_at):
        return [m for c in self._mosty for m in c.bridge_meshes(Mesh, lm_at)]

    def surface_walk(self):
        """walkmesh layer 17 on the mirror of the mask swamps -> [(V, F)]"""
        return [w for w in (sw.surface_walk() for sw in self.swamps) if w is not None and len(w[1])]

    @property
    def swamp_bed(self):
        """base texture of the swamp floor faces (a mask swamp may give its own 'dno', gl25: trn_dno_01)"""
        return next((sw.bed_tex for sw in self.swamps if sw.maska), SWAMP_BED)

    def objects(self):
        out = {'placeables': [], 'sounds': []}
        for c in self.cieki:
            o = c.objects()
            out['placeables'] += o['placeables']
            out['sounds'] += o['sounds']
        return out

    # ---------------------------------------------------------------- water level, shores
    def _course_level(self, x, y):
        W = np.full(np.shape(x), np.nan)
        for u in self.units:
            Wu = u.level(x, y)
            W = np.where(np.isnan(W), Wu, np.where(np.isnan(Wu), W, np.maximum(W, Wu)))
        return W

    def level(self, x, y):
        """water surface z at the points (extended a little beyond the shore), NaN where there is no water"""
        W = self._course_level(x, y)
        for sw in self.swamps:
            W = np.where(np.isnan(W) & sw.wet(x, y), sw.L, W)
        return W

    def depth_at(self, x, y, h):
        W = self.level(x, y)
        return np.where(np.isnan(W), 0.0, np.maximum(W - h, 0.0))

    def shore_e(self, x, y):
        """inside distance to the nearest shore line of streams / lakes (> 0 in the water)"""
        e = np.full(np.shape(x), -np.inf)
        for u in self.units:
            e = np.maximum(e, u.shore_e(x, y) if isinstance(u, Zbiornik) else u.shore(x, y)[0])
        return e

    def shore_mask(self, n):
        m = np.zeros((n, n))
        c = (np.arange(n) + 0.5) / n * 2 * self.half - self.half
        X, Y = np.meshgrid(c, c[::-1])
        for u in self.units:
            m = np.maximum(m, u.shore_mask(n) if isinstance(u, Ciek) else u.shore_mask_part(X, Y))
        return m

    def fine(self, x, y, h=None):
        m = np.zeros(np.shape(x), bool)
        for u in self.units:
            m |= u.fine(x, y, h)
        if h is not None and np.ndim(h) == 2:
            for sw in self.swamps:                            # where the ground crosses a swamp's level
                s = h > sw.L
                cross = np.zeros_like(s)
                cross[:-1] |= s[:-1] != s[1:]
                cross[1:] |= s[1:] != s[:-1]
                cross[:, :-1] |= s[:, :-1] != s[:, 1:]
                cross[:, 1:] |= s[:, 1:] != s[:, :-1]
                zone = sw._at(sw.eo, x, y) > -(SWAMP_OVER + 2 * SWAMP_CELL)
                m |= zone & (cross | (np.abs(h - sw.L) < 0.03))
        return m

    def detail(self, x, y):
        sc = np.ones(np.shape(x))
        for u in self.units:
            sc = np.maximum(sc, u.detail(x, y))
        for sw in self.swamps:
            sc = np.maximum(sc, sw.detail(x, y))
        return sc

    def bed_layers(self, n, hsample):
        """painted beds (podloze layers, laid over the shore band): [(texture, mask (n, n) 0..1, row 0 = north)]
        - SWAMP_BED on the swamp floor (and BED_DEEP in deep water when DEEP_PAINT); from the finished heights"""
        from scipy import ndimage
        c = (np.arange(n) + 0.5) / n * 2 * self.half - self.half
        X, Y = np.meshgrid(c, c[::-1])
        z = hsample(X, Y)
        sig = BED_BLUR / (2 * self.half / n)
        out = []
        # NO dark deep bottom any more (2026-11-23, game test): the game showed the decals under the water in some
        # decal chunks and not in others (a hard line across the river at a chunk border, "dark green" on one side,
        # plain gravel on the other) -> under streams / lakes only what the base bed texture shows itself
        if DEEP_PAINT and not self.empty:
            W = self._course_level(X, Y)
            dep = np.where(np.isnan(W), 0.0, W - z)
            m = ndimage.gaussian_filter(_smooth(DEEP_BED - DEEP_SOFT, DEEP_BED + DEEP_SOFT, dep), sig)
            if m.max() > 0.01:
                out.append((BED_DEEP, np.clip(m, 0, 1)))
        if self.swamps:
            m = np.zeros(X.shape)
            for sw in self.swamps:
                m = np.maximum(m, sw.mud(X, Y, z))
            m = ndimage.gaussian_filter(m, sig)
            if m.max() > 0.01:
                out.append((self.swamp_bed, np.clip(m, 0, 1)))
        return out

    # ---------------------------------------------------------------- meshes, textures
    def meshes(self, Mesh):
        """-> list of Mesh with .shader (lines) and .plane (n, d) for mdb_transplant (swamps: also
        .shader_textures and a lightmap)"""
        return [m for u in self.units for m in u.meshes(Mesh)] + [sw.mesh(Mesh) for sw in self.swamps]

    def depth_files(self, head=None):
        out = {}
        for u in self.units:
            out.update(u.depth_files(head))
        return out

    # swamps as seen by nowa_mapa
    def swamp_ground(self, x, y, z):
        m = np.zeros(np.shape(x), bool)
        for sw in self.swamps:
            m |= sw.ground(x, y, z)
        return m

    def swamp_detail(self, x, y):
        sc = np.ones(np.shape(x))
        for sw in self.swamps:
            sc = np.maximum(sc, sw.detail(x, y))
        return sc

    def swamp_materials(self, x, y, z, mats):
        for sw in self.swamps:
            mats = sw.materials(x, y, z, mats)
        return mats

    def swamp_lightmaps(self, key, img, coords, dds):
        return {f'{sw.name}!{key}.dds': dds(sw.lightmap(img, coords)) for sw in self.swamps}

    def raport(self):
        """lines for the build report"""
        return [u.opis for u in self.units]
