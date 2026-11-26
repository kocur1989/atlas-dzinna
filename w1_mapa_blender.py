r"""Blender add-on part 5 (panel 'Wiedźmin 1 — drogi, trawa, drzewa'): what grows and runs on our new maps.

Works on the map loaded with section 4 'Wczytaj mapę' (scene field 'Mapa' = config mapy\<tileset>.json; the terrain
object sits at (1500, 1500, 0), so Blender coordinates = D'jinni world coordinates).

Roads   curve objects in collection 'W1 <ts> drogi' (property w1_typ droga|sciezka, w1_szer metres); only their XY
        counts, the ribbon preview lies on the terrain (geometry nodes 'W1 droga (podgląd)').      -> config DROGI
Grass   one grey mask image per grass set of the game (trawa_setXX, also rye fields), painted in Texture Paint
        on the planar UV 'UV_mapa' (white = full density); masks saved as _obszary\<ts>\trawa\<set>.png; optional
        3D preview with the real grass models (geometry nodes on the terrain).                     -> config TRAWA
Trees   objects with property w1_drzewo = .spt species name (the real SpeedTree model computed by the game's code,
        library _obszary\baza\drzewa_modele from drzewa_speedtree\zrzut.py; without it a stand-in cone / crown);
        placed at the 3D cursor or scattered as a forest; Shift+D copies keep the species.         -> config DRZEWA
Ground  brush-painted ground (roads, paths, mud, cobbles ... = the game's trn_* textures): one grey mask per
        texture like the grass ('UV_mapa', 2048 px), _obszary\<ts>\podloze\<texture>.png; the terrain preview
        shows the real textures; road curves can be turned into painted ground.                    -> config PODLOZE
Zones   open / closed parts of the map (strefy.py): 'only along roads' + band width, closed / open outlines drawn
        from points like the roads (mesh objects with w1_strefa in 'W1 <ts> strefy'); closed = hatched red on
        the terrain, counter of the walkmesh against the game's limit.                              -> config STREFY
Base    scene 'W1 baza': every grass set (real models) and every tree species (real models) with labels.
'Zapisz do pliku mapy' (also done by 'Przebuduj mapę') writes the three keys into the config and the masks to PNG;
the build (nowa_mapa.py) turns them into road ribbons, the .set grass sections + .vgm grass map, SpeedTree nodes."""
import json, math, os, random
import numpy as np
import bpy
from bpy.props import StringProperty, FloatProperty, IntProperty, EnumProperty, BoolProperty
import w1_blender as wb
import mdb, trawa, drzewa, podloze, strefy

HERE = wb.TOOLS
BAZA_SCENE = 'W1 baza'
ROAD_GN = 'W1 droga (podgląd)'
GRASS_MOD = 'W1 trawa (podgląd)'
TYP_SZER = {'droga': 5.0, 'sciezka': 3.0}
# mask colours in the terrain preview: grasses greens / others, grain always gold
COLORS = [(0.25, 0.75, 0.15), (0.1, 0.45, 0.1), (0.95, 0.4, 0.9), (1.0, 0.5, 0.1), (0.6, 1.0, 0.3), (0.2, 0.8, 0.6),
          (1.0, 0.2, 0.2), (0.9, 0.9, 0.9), (0.5, 0.3, 0.1), (0.4, 0.5, 1.0)]
GRAIN = (1.0, 0.78, 0.15)


# ---------------------------------------------------------------------------------------------------------------
# map, terrain, config

def _ctx(context):
    """-> (config name, tileset, config path, build dir, terrain object or None)"""
    name, nm, cfg, ts, out, heights = wb._map(context)
    return name, ts, os.path.join(nm.MAPY, name + '.json'), out, wb._newmap_object(context, ts), nm.HALF


def _read_cfg(path):
    with open(path, encoding='utf-8-sig') as fh:
        return json.load(fh)


def _write_cfg(path, cfg):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)


def _coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def _map_coll(ts, what):
    root = bpy.data.collections.get(f'W1 {ts}') or _coll(f'W1 {ts}')
    return _coll(f'W1 {ts} {what}', root)


def _ground(ob):
    """terrain object -> function (x, y world) -> z, bilinear on the regular grid"""
    n = int(ob['w1_n'])
    co = np.zeros(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get('co', co)
    co = co.reshape(n, n, 3)
    x0, y0 = co[0, 0, 0] + ob.location.x, co[0, 0, 1] + ob.location.y
    step = float(co[0, 1, 0] - co[0, 0, 0])
    Z = co[:, :, 2] + ob.location.z

    def z(x, y):                                       # numbers -> float, arrays -> array
        gx = np.clip((np.asarray(x, float) - x0) / step, 0, n - 1.001)
        gy = np.clip((np.asarray(y, float) - y0) / step, 0, n - 1.001)
        ix, iy = gx.astype(int), gy.astype(int)
        fx, fy = gx - ix, gy - iy
        r = (Z[iy, ix] * (1 - fx) * (1 - fy) + Z[iy, ix + 1] * fx * (1 - fy)
             + Z[iy + 1, ix] * (1 - fx) * fy + Z[iy + 1, ix + 1] * fx * fy)
        return float(r) if np.ndim(r) == 0 else r
    return z


def _uv_mapa(ob, half):
    """planar UV of the whole map (u, v 0..1 = west..east, south..north) = the game's grass map UV"""
    me = ob.data
    lay = me.uv_layers.get('UV_mapa')
    if lay is None:
        lay = me.uv_layers.new(name='UV_mapa')
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', co)
        lv = np.zeros(len(me.loops), np.int64)
        me.loops.foreach_get('vertex_index', lv)
        uv = (co.reshape(-1, 3)[lv, :2] + half) / (2 * half)
        lay.data.foreach_set('uv', uv.astype(np.float32).ravel())
    return lay


# ---------------------------------------------------------------------------------------------------------------
# roads

def _road_group():
    ng = bpy.data.node_groups.get(ROAD_GN)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(ROAD_GN, 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Szerokość', in_out='INPUT', socket_type='NodeSocketFloat').default_value = 5.0
    ng.interface.new_socket('Teren', in_out='INPUT', socket_type='NodeSocketObject')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = ng.nodes, ng.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    rs = N.new('GeometryNodeResampleCurve')
    if hasattr(rs, 'mode'):
        rs.mode = 'LENGTH'
    else:                                       # Blender 5.0: tryb jest wejściem-menu węzła
        rs.inputs['Mode'].default_value = 'Length'
    rs.inputs['Length'].default_value = 1.0
    oi = N.new('GeometryNodeObjectInfo')
    oi.transform_space = 'RELATIVE'
    pos = N.new('GeometryNodeInputPosition')
    up = N.new('ShaderNodeVectorMath')
    up.operation = 'ADD'
    up.inputs[1].default_value = (0, 0, 500)
    rc = N.new('GeometryNodeRaycast')
    rc.inputs['Ray Direction'].default_value = (0, 0, -1)
    rc.inputs['Ray Length'].default_value = 2000
    lift = N.new('ShaderNodeVectorMath')
    lift.operation = 'ADD'
    lift.inputs[1].default_value = (0, 0, 0.12)
    sp = N.new('GeometryNodeSetPosition')
    half = N.new('ShaderNodeMath')
    half.operation = 'MULTIPLY'
    half.inputs[1].default_value = 0.5
    neg = N.new('ShaderNodeMath')
    neg.operation = 'MULTIPLY'
    neg.inputs[1].default_value = -1.0
    a, b = N.new('ShaderNodeCombineXYZ'), N.new('ShaderNodeCombineXYZ')
    line = N.new('GeometryNodeCurvePrimitiveLine')
    c2m = N.new('GeometryNodeCurveToMesh')
    sm = N.new('GeometryNodeSetMaterial')
    sm.inputs['Material'].default_value = _flat_mat('W1 droga podgląd', (0.55, 0.38, 0.2, 1))
    L.new(gi.outputs[0], rs.inputs['Curve'])
    L.new(gi.outputs[2], oi.inputs['Object'])
    L.new(pos.outputs[0], up.inputs[0])
    L.new(oi.outputs['Geometry'], rc.inputs['Target Geometry'])
    L.new(up.outputs[0], rc.inputs['Source Position'])
    L.new(rc.outputs['Hit Position'], lift.inputs[0])
    L.new(rs.outputs[0], sp.inputs['Geometry'])
    L.new(rc.outputs['Is Hit'], sp.inputs['Selection'])
    L.new(lift.outputs[0], sp.inputs['Position'])
    L.new(gi.outputs[1], half.inputs[0])
    L.new(half.outputs[0], neg.inputs[0])
    L.new(neg.outputs[0], a.inputs['X'])
    L.new(half.outputs[0], b.inputs['X'])
    L.new(a.outputs[0], line.inputs['Start'])
    L.new(b.outputs[0], line.inputs['End'])
    L.new(sp.outputs[0], c2m.inputs['Curve'])
    L.new(line.outputs[0], c2m.inputs['Profile Curve'])
    L.new(c2m.outputs[0], sm.inputs['Geometry'])
    L.new(sm.outputs[0], go.inputs[0])
    for i, nd in enumerate((gi, rs, sp, c2m, sm, go)):
        nd.location = (i * 220, 0)
    for i, nd in enumerate((pos, up, oi, rc, lift)):
        nd.location = (i * 200 - 200, -300)
    for i, nd in enumerate((half, neg, a, b, line)):
        nd.location = (i * 180 + 100, 300)
    return ng


def _flat_mat(name, color):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        m.diffuse_color = color
        m.use_nodes = True
        m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = color
    return m


def _centre_origin(ob):
    """curve points are written in world coordinates; move the object origin to their centre, so the move /
    rotate / scale handle sits on the road and not at the world origin 2 km away"""
    import mathutils
    pts = [ob.matrix_world @ p.co.to_3d() for sp in ob.data.splines
           for p in (sp.bezier_points if sp.type == 'BEZIER' else sp.points)]
    if not pts:
        return
    c = sum(pts, mathutils.Vector()) / len(pts)
    inv = (ob.matrix_world.inverted() @ mathutils.Matrix.Translation(c)).to_translation()
    for sp in ob.data.splines:
        if sp.type == 'BEZIER':
            for p in sp.bezier_points:
                p.co -= inv
                p.handle_left -= inv
                p.handle_right -= inv
        else:
            for p in sp.points:
                p.co = (p.co.x - inv.x, p.co.y - inv.y, p.co.z - inv.z, p.co.w)
    ob.location = ob.matrix_world @ inv


def _road_setup(ob, terrain):
    if ob.location.length < 1.0:                   # still at the world origin
        _centre_origin(ob)
    mod = ob.modifiers.get('W1 droga') or ob.modifiers.new('W1 droga', 'NODES')
    mod.node_group = _road_group()
    ids = {it.name: it.identifier for it in mod.node_group.interface.items_tree if it.item_type == 'SOCKET'
           and it.in_out == 'INPUT'}
    mod[ids['Szerokość']] = float(ob.get('w1_szer', 5.0))
    mod[ids['Teren']] = terrain
    ob.update_tag()


def new_road(context, typ):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    c = context.scene.cursor.location
    z = _ground(terrain)(c.x, c.y)
    cu = bpy.data.curves.new('Droga' if typ == 'droga' else 'Ścieżka', 'CURVE')
    cu.dimensions = '3D'
    sp = cu.splines.new('POLY')
    sp.points.add(2)
    for i, dx in enumerate((-15.0, 0.0, 15.0)):
        sp.points[i].co = (c.x + dx, c.y, z + 0.5, 1)
    ob = bpy.data.objects.new(cu.name, cu)
    ob['w1_typ'], ob['w1_szer'] = typ, TYP_SZER[typ]
    _map_coll(ts, 'drogi').objects.link(ob)
    _road_setup(ob, terrain)
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    return [f'{cu.name}: 3 punkty przy kursorze. Tab = edycja, E = przedłuż od końca, G = przesuń punkt '
            '(najlepiej z góry, numeryczne 7)'], []


def _roads_selected(context):
    return [o for o in context.selected_objects if o.type == 'CURVE' and o.get('w1_typ')]


def join_roads(context):
    """selected road curves -> ONE object (its splines = one element: the build lays them as one road, no flicker
    where they overlap). Type / width of the active road (or the widest)."""
    obs = _roads_selected(context)
    if len(obs) < 2:
        return None, ['zaznacz co najmniej dwie drogi (Shift + klik), aktywna = główna']
    main = context.active_object if context.active_object in obs else max(obs, key=lambda o: o.get('w1_szer', 0))
    for o in context.selected_objects:
        o.select_set(o in obs)
    context.view_layer.objects.active = main
    with context.temp_override(active_object=main, selected_editable_objects=obs, selected_objects=obs):
        bpy.ops.object.join()
    main['w1_polaczona'] = True
    return [f'połączono {len(obs)} drogi w „{main.name}” ({main["w1_typ"]}, {main["w1_szer"]} m); '
            f'„Rozłącz drogę” cofa'], []


def split_road(context):
    """a joined road -> one object per spline (the type / width of the joined one)"""
    obs = [o for o in _roads_selected(context) if len(o.data.splines) > 1]
    if not obs:
        return None, ['zaznacz połączoną drogę (więcej niż jedna linia w obiekcie)']
    k = 0
    for ob in obs:
        n = len(ob.data.splines)
        for i in range(1, n):
            cu = ob.data.copy()
            for j in reversed(range(n)):
                if j != i:
                    cu.splines.remove(cu.splines[j])
            nob = ob.copy()
            nob.data = cu
            nob.pop('w1_polaczona', None)
            for c in ob.users_collection:
                c.objects.link(nob)
            k += 1
        for j in reversed(range(1, n)):
            ob.data.splines.remove(ob.data.splines[j])
        ob.pop('w1_polaczona', None)
    return [f'rozłączono: {k} nowych dróg (osobne obiekty)'], []


def roads_from_config(context):
    import drogi
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    cfg = _read_cfg(cpath)
    if not cfg.get('DROGI'):
        return None, ['w pliku mapy nie ma dróg']
    coll = _map_coll(ts, 'drogi')
    if any(o.get('w1_typ') or o.get('w1_droga') for o in coll.objects):
        return None, [f'drogi są już w scenie (kolekcja „{coll.name}”)']
    gz = _ground(terrain)
    groups = {}
    for r in drogi.load(cfg['DROGI'], half):
        groups.setdefault(r.get('nazwa') or f'Droga {len(groups) + 1}', []).append(r)
    for nazwa, rs in groups.items():
        chains = [[(x + wb.OFFSET[0], y + wb.OFFSET[1]) for x, y in r['pkt']] for r in rs]
        styl = rs[0].get('styl') or ('lesna' if rs[0]['typ'] == 'sciezka' else 'wiejska')
        x, y = chains[0][0]
        ob = _road_mesh(nazwa, coll, styl, rs[0]['szer'], chains, gz, (x, y, gz(x, y)))
        if rs[0].get('nowa'):
            ob['w1_brzeg'], ob['w1_srodek'] = rs[0].get('brzeg') or '', rs[0].get('srodek') or ''
        _road_pts_setup(ob, terrain)
    return [f'wczytano {len(groups)} dróg z pliku mapy (drogi z punktów)'], []


# ---------------------------------------------------------------------------------------------------------------
# roads drawn from points (mesh objects): Ctrl + right click adds a point joined to the selected one; a point
# with three or more edges is a junction. One style (texture set, drogi.STYLE) and width per object; a stretch
# in another style = its own object (Edit Mode: select the stretch, P > Selection, then 'Ustaw styl').

ROAD_PTS_GN = 'W1 droga z punktów (podgląd)'
_STYLE_ITEMS = []


def _style_items(self, context):
    import drogi
    if not _STYLE_ITEMS:
        _STYLE_ITEMS.extend((k, f'{v[0]}', f'{v[0]}: domyślnie {v[1]:.0f} m') for k, v in drogi.STYLE.items())
    return _STYLE_ITEMS


def _style_width(self, context):
    import drogi
    st = drogi.STYLE.get(self.w1m_droga_styl)
    if st:
        self.w1m_droga_szer = st[1]


def _road_tex(road):
    """(edge, middle) of a road object: '' = none"""
    import drogi
    st = drogi.STYLE.get(road.get('w1_droga'), drogi.STYLE['wiejska'])
    brzeg = road.get('w1_brzeg', st[2] or '')
    srodek = road.get('w1_srodek', st[3] or '')
    return brzeg or None, srodek or None


def _tex_label(t):
    return {'droga': 'pas drogi (trawa na brzegach)', 'sciezka': 'pas ścieżki (trawa na brzegach)'}.get(
        t, _ground_name(t) if t else 'brak')


def _road_mat(brzeg, srodek, szer):
    """preview material = drogi.road_profile: attribute w1_d = signed distance to the centre line (m), w1_s = length
    along the road (m); the game's strip from its two halves (trn_droga_02 | trn_droga_01) or trn_sciezka_01 rows,
    ground textures tiled in object space every 'skala' m; alpha blended over the terrain"""
    import drogi
    key = f'W1 droga {brzeg or "-"} {srodek or "-"} {szer:.2f}'
    m = bpy.data.materials.get(key)
    if m is not None:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    for attr, val in (('surface_render_method', 'BLENDED'), ('blend_method', 'BLEND')):
        try:
            setattr(m, attr, val)
        except Exception:
            pass
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = N['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 1.0
    hw = szer / 2
    reach = drogi.road_reach(szer, brzeg)

    def node(t, x, y, **kw):
        n = N.new(t)
        n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def attr(name, y):
        a = node('ShaderNodeAttribute', -1900, y)
        a.attribute_name = name
        return a.outputs['Fac']

    def math(op, a, b, x, y):
        n = node('ShaderNodeMath', x, y, operation=op)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def smooth_down(x_in, e0, e1, x, y):
        """1 below e0, 0 above e1, smooth between"""
        r = node('ShaderNodeMapRange', x, y, interpolation_type='SMOOTHSTEP')
        L.new(x_in, r.inputs['Value'])
        r.inputs['From Min'].default_value, r.inputs['From Max'].default_value = e0, e1
        r.inputs['To Min'].default_value, r.inputs['To Max'].default_value = 1.0, 0.0
        return r.outputs['Result']

    def tiled(tex, x, y):
        img = wb._image(tex)
        if img is None:
            c = node('ShaderNodeRGB', x, y)
            col = podloze.catalog().get(tex, {}).get('kolor', [120, 100, 80])
            c.outputs[0].default_value = tuple(v / 255 for v in col) + (1,)
            return c.outputs[0]
        img.alpha_mode = 'NONE'
        tc = node('ShaderNodeTexCoord', x - 500, y)
        mp = node('ShaderNodeMapping', x - 300, y)
        k = 1.0 / float(podloze.catalog().get(tex, {}).get('skala', 4.0))
        mp.inputs['Scale'].default_value = (k, k, k)
        ti = node('ShaderNodeTexImage', x, y)
        ti.image = img
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        L.new(mp.outputs['Vector'], ti.inputs['Vector'])
        return ti.outputs['Color']

    d = attr('w1_d', 0)
    sl = attr('w1_s', -200)
    ad = math('ABSOLUTE', d, 0.0, -1700, 0)
    col, alpha = None, None
    if brzeg in drogi.PASY:
        a = math('MULTIPLY_ADD', d, 0.5 / reach, -1700, 300)              # across 0..1
        node_ma = a.node
        node_ma.inputs[2].default_value = 0.5
        b = math('DIVIDE', sl, drogi.REPEAT[brzeg], -1700, 450)            # along, in repeats
        e0, e1 = (0.06, 0.24) if brzeg == 'droga' else (0.14, 0.34)
        f1 = node('ShaderNodeMapRange', -1450, 300, interpolation_type='SMOOTHSTEP')
        L.new(a, f1.inputs['Value'])
        f1.inputs['From Min'].default_value, f1.inputs['From Max'].default_value = e0, e1
        one_minus = math('SUBTRACT', 1.0, a, -1450, 150)
        f2 = node('ShaderNodeMapRange', -1300, 150, interpolation_type='SMOOTHSTEP')
        L.new(one_minus, f2.inputs['Value'])
        f2.inputs['From Min'].default_value, f2.inputs['From Max'].default_value = e0, e1
        alpha = math('MINIMUM', f1.outputs['Result'], f2.outputs['Result'], -1100, 250)
        if brzeg == 'droga':                       # trn_droga_02 on the left half, trn_droga_01 on the right
            u2 = math('MULTIPLY', a, 2.0, -1450, 600)
            u1 = math('SUBTRACT', u2, 1.0, -1300, 650)
            cols = []
            for i, (tex, u) in enumerate((('trn_droga_02', u2), ('trn_droga_01', u1))):
                img = wb._image(tex)
                if img:
                    img.alpha_mode = 'NONE'
                cv = node('ShaderNodeCombineXYZ', -1150, 600 + 150 * i)
                L.new(u, cv.inputs['X'])
                L.new(b, cv.inputs['Y'])
                ti = node('ShaderNodeTexImage', -950, 600 + 250 * i)
                ti.image = img
                ti.extension = 'REPEAT'
                L.new(cv.outputs[0], ti.inputs['Vector'])
                cols.append(ti.outputs['Color'])
            half_r = math('GREATER_THAN', a, 0.5, -1150, 950)
            mx = node('ShaderNodeMix', -700, 650, data_type='RGBA')
            L.new(half_r, mx.inputs['Factor'])
            L.new(cols[0], mx.inputs[6])
            L.new(cols[1], mx.inputs[7])
            col = mx.outputs[2]
        else:                                      # path: texture rows across
            img = wb._image('trn_sciezka_01')
            if img:
                img.alpha_mode = 'NONE'
            cv = node('ShaderNodeCombineXYZ', -1150, 600)
            L.new(b, cv.inputs['X'])
            L.new(a, cv.inputs['Y'])
            ti = node('ShaderNodeTexImage', -950, 600)
            ti.image = img
            L.new(cv.outputs[0], ti.inputs['Vector'])
            col = ti.outputs['Color']
    elif brzeg:
        col = tiled(brzeg, -1000, 600)
        alpha = smooth_down(ad, hw * 0.95, reach, -1300, 300)
    if srodek:
        mid = tiled(srodek, -1000, -400)
        c = smooth_down(ad, *((hw * 0.7, hw * 0.95) if brzeg else (hw * 0.85, hw * 1.1)), -1300, -200)
        if col is None:
            col, alpha = mid, c
        else:
            mx = node('ShaderNodeMix', -500, 200, data_type='RGBA')
            L.new(c, mx.inputs['Factor'])
            L.new(col, mx.inputs[6])
            L.new(mid, mx.inputs[7])
            col = mx.outputs[2]
            inv = math('SUBTRACT', 1.0, c, -700, -100)
            alpha = math('MULTIPLY_ADD', alpha, inv, -500, -100)
            L.new(c, alpha.node.inputs[2])
    if col is None:
        bsdf.inputs['Alpha'].default_value = 0.0
    else:
        L.new(col, bsdf.inputs['Base Color'])
        L.new(alpha, bsdf.inputs['Alpha'])
    return m


ROAD_V2_GN = 'W1 droga z punktów (podgląd jak w grze)'


def _road_pts_group():
    """mesh points -> curve -> resampled, laid on the terrain (raycast) -> ribbon as wide as the road paints, with
    attributes w1_d (signed distance across, m) and w1_s (length along, m) for the material"""
    ng = bpy.data.node_groups.get(ROAD_V2_GN)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(ROAD_V2_GN, 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Zasięg', in_out='INPUT', socket_type='NodeSocketFloat').default_value = 3.4
    ng.interface.new_socket('Teren', in_out='INPUT', socket_type='NodeSocketObject')
    ng.interface.new_socket('Materiał', in_out='INPUT', socket_type='NodeSocketMaterial')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = ng.nodes, ng.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    m2c = N.new('GeometryNodeMeshToCurve')
    rs = N.new('GeometryNodeResampleCurve')
    if hasattr(rs, 'mode'):
        rs.mode = 'LENGTH'
    else:
        rs.inputs['Mode'].default_value = 'Length'
    rs.inputs['Length'].default_value = 0.5
    oi = N.new('GeometryNodeObjectInfo')
    oi.transform_space = 'RELATIVE'
    pos = N.new('GeometryNodeInputPosition')
    up = N.new('ShaderNodeVectorMath')
    up.operation = 'ADD'
    up.inputs[1].default_value = (0, 0, 500)
    rc = N.new('GeometryNodeRaycast')
    rc.inputs['Ray Direction'].default_value = (0, 0, -1)
    rc.inputs['Ray Length'].default_value = 2000
    lift = N.new('ShaderNodeVectorMath')
    lift.operation = 'ADD'
    lift.inputs[1].default_value = (0, 0, 0.08)
    sp = N.new('GeometryNodeSetPosition')
    spar = N.new('GeometryNodeSplineParameter')
    cap1 = N.new('GeometryNodeCaptureAttribute')
    neg = N.new('ShaderNodeMath')
    neg.operation = 'MULTIPLY'
    neg.inputs[1].default_value = -1.0
    a, b = N.new('ShaderNodeCombineXYZ'), N.new('ShaderNodeCombineXYZ')
    line = N.new('GeometryNodeCurvePrimitiveLine')
    prs = N.new('GeometryNodeResampleCurve')
    if hasattr(prs, 'mode'):
        prs.mode = 'COUNT'
    else:
        prs.inputs['Mode'].default_value = 'Count'
    prs.inputs['Count'].default_value = 9
    ppos = N.new('GeometryNodeInputPosition')
    psep = N.new('ShaderNodeSeparateXYZ')
    cap2 = N.new('GeometryNodeCaptureAttribute')
    for cap in (cap1, cap2):
        if hasattr(cap, 'capture_items'):
            cap.capture_items.new('FLOAT', 'Wartość')
        else:
            cap.data_type = 'FLOAT'
    c2m = N.new('GeometryNodeCurveToMesh')
    st1 = N.new('GeometryNodeStoreNamedAttribute')
    st2 = N.new('GeometryNodeStoreNamedAttribute')
    for stn, nm in ((st1, 'w1_d'), (st2, 'w1_s')):
        stn.data_type = 'FLOAT'
        stn.domain = 'POINT'
        stn.inputs['Name'].default_value = nm
    sm = N.new('GeometryNodeSetMaterial')
    join = N.new('GeometryNodeJoinGeometry')
    L.new(gi.outputs[0], m2c.inputs['Mesh'])
    L.new(m2c.outputs[0], rs.inputs['Curve'])
    L.new(gi.outputs[2], oi.inputs['Object'])
    L.new(pos.outputs[0], up.inputs[0])
    L.new(oi.outputs['Geometry'], rc.inputs['Target Geometry'])
    L.new(up.outputs[0], rc.inputs['Source Position'])
    L.new(rc.outputs['Hit Position'], lift.inputs[0])
    L.new(rs.outputs[0], sp.inputs['Geometry'])
    L.new(rc.outputs['Is Hit'], sp.inputs['Selection'])
    L.new(lift.outputs[0], sp.inputs['Position'])
    L.new(sp.outputs[0], cap1.inputs[0])
    L.new(spar.outputs['Length'], cap1.inputs[1])
    L.new(gi.outputs[1], neg.inputs[0])
    L.new(neg.outputs[0], a.inputs['X'])
    L.new(gi.outputs[1], b.inputs['X'])
    L.new(a.outputs[0], line.inputs['Start'])
    L.new(b.outputs[0], line.inputs['End'])
    L.new(line.outputs[0], prs.inputs['Curve'])
    L.new(ppos.outputs[0], psep.inputs[0])
    L.new(prs.outputs[0], cap2.inputs[0])
    L.new(psep.outputs['X'], cap2.inputs[1])
    L.new(cap1.outputs[0], c2m.inputs['Curve'])
    L.new(cap2.outputs[0], c2m.inputs['Profile Curve'])
    L.new(c2m.outputs[0], st1.inputs['Geometry'])
    L.new(cap2.outputs[1], st1.inputs['Value'])
    L.new(st1.outputs[0], st2.inputs['Geometry'])
    L.new(cap1.outputs[1], st2.inputs['Value'])
    L.new(st2.outputs[0], sm.inputs['Geometry'])
    L.new(gi.outputs[3], sm.inputs['Material'])
    L.new(sm.outputs[0], join.inputs[0])
    L.new(gi.outputs[0], join.inputs[0])               # the points and their edges stay visible / editable
    L.new(join.outputs[0], go.inputs[0])
    for i, nd in enumerate((gi, m2c, rs, sp, cap1, c2m, st1, st2, sm, join, go)):
        nd.location = (i * 200, 0)
    for i, nd in enumerate((pos, up, oi, rc, lift, spar)):
        nd.location = (400 + i * 180, -300)
    for i, nd in enumerate((neg, a, b, line, prs, ppos, psep, cap2)):
        nd.location = (400 + i * 180, 300)
    return ng


def _road_pts_setup(ob, terrain):
    import drogi
    brzeg, srodek = _road_tex(ob)
    szer = float(ob.get('w1_szer', 5.0))
    mod = ob.modifiers.get('W1 droga') or ob.modifiers.new('W1 droga', 'NODES')
    mod.node_group = _road_pts_group()
    mod.show_in_editmode = True
    mod.show_on_cage = False
    ids = {it.name: it.identifier for it in mod.node_group.interface.items_tree if it.item_type == 'SOCKET'
           and it.in_out == 'INPUT'}
    mod[ids['Zasięg']] = float(drogi.road_reach(szer, brzeg))
    mod[ids['Teren']] = terrain
    mod[ids['Materiał']] = _road_mat(brzeg, srodek, szer)
    ob.update_tag()


def set_road_texture(context, part, tex):
    """middle / edge of the active road: a ground texture, 'droga' / 'sciezka' (edge strips) or '' (none)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    ob = context.object
    if ob is None or not _is_point_road(ob):
        return None, ['zaznacz drogę (kliknij jej linię)']
    ob['w1_' + part] = tex
    _road_pts_setup(ob, terrain)
    return [f'{ob.name}: {"środek" if part == "srodek" else "brzeg"} = {_tex_label(tex)}'], []


def _road_mesh(name, coll, styl, szer, chains, gz, origin):
    """chains = lists of (x, y) world points; equal points (5 cm) become one vertex -> junctions"""
    import mathutils
    verts, edges, key = [], [], {}
    for ch in chains:
        prev = None
        for x, y in ch:
            k = (round(x / 0.05), round(y / 0.05))
            if k not in key:
                key[k] = len(verts)
                verts.append((x - origin[0], y - origin[1], gz(x, y) + 0.3 - origin[2]))
            i = key[k]
            if prev is not None and prev != i:
                edges.append((prev, i))
            prev = i
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, edges, [])
    ob = bpy.data.objects.new(name, me)
    ob.location = mathutils.Vector(origin)
    import drogi
    st = drogi.STYLE.get(styl, drogi.STYLE['wiejska'])
    ob['w1_droga'], ob['w1_szer'] = styl, float(szer)
    ob['w1_brzeg'], ob['w1_srodek'] = st[2] or '', st[3] or ''
    coll.objects.link(ob)
    return ob


def new_point_road(context):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    import drogi
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    styl = context.scene.w1m_droga_styl
    c = context.scene.cursor.location
    inside = lambda p: abs(p[0] - wb.OFFSET[0]) < half - 2 and abs(p[1] - wb.OFFSET[1]) < half - 2
    where = 'przy kursorze'
    if not inside(c):                     # cursor never placed (0, 0): the middle of the view, else of the map
        rv = getattr(context, 'region_data', None)
        p = rv.view_location if rv is not None and inside(rv.view_location) else wb.OFFSET
        context.scene.cursor.location = (p[0], p[1], 0.0)
        c = context.scene.cursor.location
        where = 'na środku widoku (kursor 3D był poza mapą)'
    gz = _ground(terrain)
    ob = _road_mesh(drogi.STYLE[styl][0], _map_coll(ts, 'drogi'), styl, context.scene.w1m_droga_szer,
                    [[(c.x, c.y)]], gz, (c.x, c.y, gz(c.x, c.y)))
    _road_pts_setup(ob, terrain)
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    bpy.ops.mesh.select_all(action='SELECT')
    return [f'{ob.name}: pierwszy punkt {where}. Ctrl + prawy klik = następny punkt (najlepiej z góry, '
            'klawisz 7); Tab = koniec'], []


def _is_point_road(ob):
    return ob.type == 'MESH' and ob.get('w1_droga')


def set_road_style(context):
    name, ts, cpath, out, terrain, half = _ctx(context)
    obs = [o for o in context.selected_objects if _is_point_road(o)]
    if context.object and _is_point_road(context.object) and context.object not in obs:
        obs.append(context.object)
    if not obs:
        return None, ['zaznacz drogę (kliknij jej linię)']
    import drogi
    st = drogi.STYLE[context.scene.w1m_droga_styl]
    for ob in obs:
        ob['w1_droga'] = context.scene.w1m_droga_styl
        ob['w1_szer'] = context.scene.w1m_droga_szer
        ob['w1_brzeg'], ob['w1_srodek'] = st[2] or '', st[3] or ''
        _road_pts_setup(ob, terrain)
    import drogi
    return [f'{len(obs)} dróg: {drogi.STYLE[context.scene.w1m_droga_styl][0]}, {context.scene.w1m_droga_szer:.1f} m'], []


def _chains(ob):
    """road mesh -> point chains (world xy) between junctions / ends"""
    mw = ob.matrix_world
    P = [(mw @ v.co) for v in ob.data.vertices]
    adj = {}
    for e in ob.data.edges:
        a, b = e.vertices
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    seen, out = set(), []

    def walk(a, b):
        path = [a, b]
        seen.add(frozenset((a, b)))
        while len(adj[b]) == 2:
            n = adj[b][0] if adj[b][0] != path[-2] else adj[b][1]
            if frozenset((b, n)) in seen:
                break
            seen.add(frozenset((b, n)))
            path.append(n)
            b = n
        return path
    for v, nb in adj.items():
        if len(nb) != 2:
            for w in nb:
                if frozenset((v, w)) not in seen:
                    out.append(walk(v, w))
    for v, nb in adj.items():                          # loops without an end
        for w in nb:
            if frozenset((v, w)) not in seen:
                out.append(walk(v, w))
    return [[(P[i].x, P[i].y) for i in ch] for ch in out]


def curves_to_point_roads(context):
    """old road curves -> roads from points (style from the type: droga = wiejska, ścieżka = leśna)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    coll = bpy.data.collections.get(f'W1 {ts} drogi')
    curves = [o for o in (coll.all_objects if coll else []) if o.type == 'CURVE' and o.get('w1_typ')]
    if not curves:
        return None, ['w scenie nie ma starych dróg z krzywych']
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    gz = _ground(terrain)
    k = 0
    for cu in curves:
        mw = cu.matrix_world
        chains = [[((mw @ p.co.to_3d()).x, (mw @ p.co.to_3d()).y)
                   for p in (sp.bezier_points if sp.type == 'BEZIER' else sp.points)] for sp in cu.data.splines]
        chains = [c for c in chains if len(c) >= 2]
        if not chains:
            continue
        x, y = chains[0][0]
        styl = 'lesna' if cu['w1_typ'] == 'sciezka' else 'wiejska'
        nazwa, szer = cu.name, cu.get('w1_szer', 5.0)
        bpy.data.objects.remove(cu)                        # first, so the road keeps the curve's name
        ob = _road_mesh(nazwa, coll, styl, szer, chains, gz, (x, y, gz(x, y)))
        _road_pts_setup(ob, terrain)
        k += 1
    return [f'zamieniono {k} dróg z krzywych na drogi z punktów (droga = wiejska, ścieżka = leśna)'], []


def _roads_scene(ts):
    import drogi
    coll = bpy.data.collections.get(f'W1 {ts} drogi')
    if coll is None:
        return None
    out = []
    for ob in coll.all_objects:
        if _is_point_road(ob):
            styl = ob['w1_droga'] if ob['w1_droga'] in drogi.STYLE else 'wiejska'
            brzeg, srodek = _road_tex(ob)
            for ch in _chains(ob):
                pts = [[round(x - wb.OFFSET[0], 2), round(y - wb.OFFSET[1], 2)] for x, y in ch]
                if len(pts) >= 2:
                    out.append({'nazwa': ob.name, 'typ': brzeg if brzeg in drogi.PASY else 'droga', 'styl': styl,
                                'brzeg': brzeg, 'srodek': srodek,
                                'szer': round(float(ob.get('w1_szer', 5.0)), 2), 'pkt': pts})
            continue
        if ob.type != 'CURVE' or not ob.get('w1_typ'):
            continue
        mw = ob.matrix_world
        for sp in ob.data.splines:
            pts = [mw @ p.co.to_3d() for p in (sp.bezier_points if sp.type == 'BEZIER' else sp.points)]
            pts = [[round(p.x - wb.OFFSET[0], 2), round(p.y - wb.OFFSET[1], 2)] for p in pts]
            if len(pts) >= 2:
                d = {'nazwa': ob.name, 'typ': ob['w1_typ'], 'szer': round(float(ob['w1_szer']), 2), 'pkt': pts}
                if not ob.get('w1_pas', True):
                    d['pas'] = False                   # surface painted as ground: the curve only levels the terrain
                out.append(d)
    return out



# ---------------------------------------------------------------------------------------------------------------
# zones: open / closed parts of the map (strefy.py)

ZONE_KIND = {'zamknieta': ('Strefa zamknięta', (0.9, 0.12, 0.1, 1.0)), 'otwarta': ('Strefa otwarta', (0.1, 0.75, 0.2, 1.0))}
_ZCACHE = {}                                           # strefy.estimate: face counts of the current relief
_ZPENDING = [False]


def _is_zone(ob):
    return ob is not None and ob.type == 'MESH' and ob.get('w1_strefa') in ZONE_KIND


def _zone_points(ob):
    """outline of a zone object (world xy) in drawing order; live from the edit mesh while it is being drawn"""
    mw = ob.matrix_world if ob.parent else ob.matrix_basis      # basis: right also before the depsgraph ran
    if ob.mode == 'EDIT':
        import bmesh
        bm = bmesh.from_edit_mesh(ob.data)
        P = [mw @ v.co for v in bm.verts]
        E = [(e.verts[0].index, e.verts[1].index) for e in bm.edges]
    else:
        P = [mw @ v.co for v in ob.data.vertices]
        E = [tuple(e.vertices) for e in ob.data.edges]
    adj = {i: [] for i in range(len(P))}
    for a, b in E:
        adj[a].append(b)
        adj[b].append(a)
    if not P:
        return []
    start = next((i for i in adj if len(adj[i]) == 1), 0)
    path, seen = [start], {start}
    while True:
        nxt = next((j for j in adj[path[-1]] if j not in seen), None)
        if nxt is None:
            break
        path.append(nxt)
        seen.add(nxt)
    return [(P[i].x, P[i].y) for i in path]


def _zones_coll(ts, create=True):
    name = f'W1 {ts} strefy'
    return bpy.data.collections.get(name) or (_map_coll(ts, 'strefy') if create else None)


def _zone_object(name, coll, kind, chain, gz):
    """mesh of points + edges, drawn on top of the terrain (like a road from points)"""
    import mathutils
    x0, y0 = chain[0]
    z0 = gz(x0, y0)
    verts = [(x - x0, y - y0, gz(x, y) + 0.3 - z0) for x, y in chain]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [(i, i + 1) for i in range(len(verts) - 1)], [])
    ob = bpy.data.objects.new(name, me)
    ob.location = mathutils.Vector((x0, y0, z0))
    ob['w1_strefa'] = kind
    ob.color = ZONE_KIND[kind][1]
    ob.show_in_front = True
    ob.show_wire = True
    coll.objects.link(ob)
    return ob


def zones_ensure(context):
    """the zones collection; the first time on this map: zones of the config (STREFY) as objects + settings"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    coll = bpy.data.collections.get(f'W1 {ts} strefy')
    if coll is not None:
        return coll
    coll = _zones_coll(ts)
    st = strefy.on(_read_cfg(cpath))
    if st and terrain is not None:
        gz = _ground(terrain)
        sc = context.scene
        # Blender 5.0 keeps bpy.props values apart from ID properties (sc['...'] no longer sets them): set the
        # properties themselves, with the update callback silenced (the zones are being loaded right here)
        global _ZONES_LOADING
        _ZONES_LOADING = True
        try:
            sc.w1m_strefy_drogi = bool(st.get('tylko_drogi'))
            sc.w1m_strefy_pas = float(st.get('pas', 15.0))
            sc.w1m_strefy_blad = float(st.get('blad', 1.0))
        finally:
            _ZONES_LOADING = False
        for kind, key in (('zamknieta', 'zamkniete'), ('otwarta', 'otwarte')):
            for i, poly in enumerate(st.get(key) or []):
                if len(poly) >= 3:
                    pts = [(x + wb.OFFSET[0], y + wb.OFFSET[1]) for x, y in poly]
                    _zone_object(f'{ZONE_KIND[kind][0]} {i + 1}', coll, kind, pts, gz)
    return coll


def _zones_scene(ts, context=None):
    """config STREFY from the scene, or None when zones were never set up in Blender for this map"""
    coll = bpy.data.collections.get(f'W1 {ts} strefy')
    if coll is None:
        return None
    sc = (context or bpy.context).scene
    out = {'tylko_drogi': bool(sc.w1m_strefy_drogi), 'pas': round(float(sc.w1m_strefy_pas), 1),
           'blad': round(float(sc.w1m_strefy_blad), 2), 'zamkniete': [], 'otwarte': []}
    for ob in coll.all_objects:
        if not _is_zone(ob):
            continue
        pts = [[round(x - wb.OFFSET[0], 2), round(y - wb.OFFSET[1], 2)] for x, y in _zone_points(ob)]
        if len(pts) >= 3:
            out['zamkniete' if ob['w1_strefa'] == 'zamknieta' else 'otwarte'].append(pts)
    return out


def _zone_image(ts, half, create=True):
    """grey mask on UV_mapa: 1 = closed (hatched red in the terrain preview)"""
    name = f'W1 {ts} strefy (maska)'
    img = bpy.data.images.get(name)
    size = int(round(2 * half))
    if img is None and create:
        img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False, is_data=True)
    return img


def zones_refresh(context, rebuild_material=False):
    """mask image + walkmesh counter from the zones and roads of the scene (no files written)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    import nowa_mapa as nm
    cfg = nm.load_config(name)
    spec = _zones_scene(ts, context)
    st = strefy.on(spec) if spec else None
    roads = _roads_scene(ts)
    if roads is None:
        roads = cfg.get('DROGI')
    n = int(terrain['w1_n'])
    co = np.zeros(len(terrain.data.vertices) * 3, np.float32)
    terrain.data.vertices.foreach_get('co', co)
    H = co.reshape(n, n, 3)[:, :, 2].astype(np.float64) + terrain.location.z
    step = 2 * half / (n - 1)
    entry = tuple(cfg.get('ENTRY', (0.0, 0.0)))
    img = _zone_image(ts, half, create=bool(st))
    if img is not None:                                # no zones any more: the mask is cleared, no hatching
        k = img.size[0]
        m = strefy.open_mask(st, half, step, roads if isinstance(roads, list) else None, entry) if st else \
            np.ones((k, k), bool)
        closed = (~m[:k, :k]).astype(np.float32)
        px = np.repeat(closed.ravel(), 4)
        px[3::4] = 1.0
        img.pixels.foreach_set(px)
        img.update()
    est = strefy.estimate(H, half, step, nm.MESH_ERR, st, roads if isinstance(roads, list) else None, entry,
                          cache=_ZCACHE, tile_cells=int(round(nm.TILE / step)))
    context.scene.w1m_strefy_licznik = json.dumps(est)
    if rebuild_material:
        _uv_mapa(terrain, half)
        _overlay(terrain, ts)
    z = est['zasieg']
    return [f'walkmesh ok. {est["walkmesh"]} trójkątów (limit gry 131 000), otwarte {100 * est["otwarte"]:.0f}% mapy'
            + (f', trawa za płotem do ok. {z:.0f} m' if z else '')], []


def _zones_timer():
    _ZPENDING[0] = False
    try:
        zones_refresh(bpy.context)
    except Exception as ex:
        bpy.context.scene.w1m_raport = f'strefy: {ex}'
    for win in bpy.context.window_manager.windows:      # the counter in the panel
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    return None


@bpy.app.handlers.persistent
def _zones_depsgraph(scene, depsgraph):
    """a zone or a road changed (points added, moved): refresh mask + counter a moment later"""
    if _ZPENDING[0]:
        return
    for u in depsgraph.updates:
        ob = u.id.original if isinstance(u.id, bpy.types.Object) else None
        if ob is None or not u.is_updated_geometry or not (_is_zone(ob) or _is_point_road(ob)):
            continue
        if any(c.name.startswith('W1 ') and c.name.endswith(' strefy') for c in bpy.data.collections):
            _ZPENDING[0] = True
            bpy.app.timers.register(_zones_timer, first_interval=0.5)
        return


def new_zone(context, kind):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    coll = zones_ensure(context)
    c = context.scene.cursor.location
    inside = lambda p: abs(p[0] - wb.OFFSET[0]) < half - 2 and abs(p[1] - wb.OFFSET[1]) < half - 2
    where = 'przy kursorze'
    if not inside(c):
        rv = getattr(context, 'region_data', None)
        p = rv.view_location if rv is not None and inside(rv.view_location) else wb.OFFSET
        context.scene.cursor.location = (p[0], p[1], 0.0)
        c = context.scene.cursor.location
        where = 'na środku widoku (kursor 3D był poza mapą)'
    k = 1 + sum(1 for o in coll.all_objects if o.get('w1_strefa') == kind)
    ob = _zone_object(f'{ZONE_KIND[kind][0]} {k}', coll, kind, [(c.x, c.y)], _ground(terrain))
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    zones_refresh(context, rebuild_material=True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    bpy.ops.mesh.select_all(action='SELECT')
    return [f'{ob.name}: pierwszy punkt {where}. Ctrl + prawy klik = następny punkt obwodu (z góry, klawisz 7); '
            'obwód sam się domyka; Tab = koniec'], []


_ZONES_LOADING = False


def _zones_prop(self, context):
    if _ZONES_LOADING:
        return
    try:
        zones_ensure(context)
        zones_refresh(context, rebuild_material=True)
    except Exception as ex:
        context.scene.w1m_raport = f'strefy: {ex}'


def _zone_hatch(nt, acc, ts, half):
    """terrain material: closed zones lightly hatched red (diagonal stripes every 3 m)"""
    img = _zone_image(ts, half, create=False)
    if img is None:
        return acc
    N, L = nt.nodes, nt.links
    t = wb._tex_node(nt, img, 'UV_mapa', -1100, -900)
    t.interpolation = 'Closest'
    u = N.new('ShaderNodeUVMap')
    u.uv_map = 'UV_mapa'
    u.location = (-1300, -1150)
    sep = N.new('ShaderNodeSeparateXYZ')
    sep.location = (-1100, -1150)
    L.new(u.outputs['UV'], sep.inputs[0])
    add = N.new('ShaderNodeMath')
    add.operation = 'ADD'
    add.location = (-900, -1150)
    L.new(sep.outputs['X'], add.inputs[0])
    L.new(sep.outputs['Y'], add.inputs[1])
    mul = N.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    mul.inputs[1].default_value = 2 * half / 3.0
    mul.location = (-750, -1150)
    L.new(add.outputs[0], mul.inputs[0])
    fr = N.new('ShaderNodeMath')
    fr.operation = 'FRACT'
    fr.location = (-600, -1150)
    L.new(mul.outputs[0], fr.inputs[0])
    lt = N.new('ShaderNodeMath')
    lt.operation = 'LESS_THAN'
    lt.inputs[1].default_value = 0.3
    lt.location = (-450, -1150)
    L.new(fr.outputs[0], lt.inputs[0])
    w = N.new('ShaderNodeMath')                        # stripe 0.45, between the stripes a light tint 0.08
    w.operation = 'MULTIPLY_ADD'
    w.inputs[1].default_value = 0.37
    w.inputs[2].default_value = 0.08
    w.location = (-300, -1150)
    L.new(lt.outputs[0], w.inputs[0])
    f = N.new('ShaderNodeMath')
    f.operation = 'MULTIPLY'
    f.location = (-300, -900)
    L.new(t.outputs['Color'], f.inputs[0])
    L.new(w.outputs[0], f.inputs[1])
    mix = N.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.location = (-150, -900)
    L.new(f.outputs[0], mix.inputs['Factor'])
    if acc is None:
        mix.inputs[6].default_value = (0.35, 0.45, 0.25, 1)
    else:
        L.new(acc, mix.inputs[6])
    mix.inputs[7].default_value = (0.95, 0.08, 0.05, 1)
    return mix.outputs[2]

# ---------------------------------------------------------------------------------------------------------------
# base scene: grass and tree models

def _baza_scene():
    sc = bpy.data.scenes.get(BAZA_SCENE)
    if sc is None:
        sc = bpy.data.scenes.new(BAZA_SCENE)
    return sc


def _grass_mat(tex):
    key = f'W1 trawa {tex}'
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    img = wb._image(tex)
    if img:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = img
        t.location = (-400, 200)
        nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
        nt.links.new(t.outputs['Alpha'], bsdf.inputs['Alpha'])
    for attr, val in (('blend_method', 'CLIP'), ('surface_render_method', 'DITHERED')):
        if hasattr(m, attr):
            try:
                setattr(m, attr, val)
            except TypeError:
                pass
    m.diffuse_color = (0.4, 0.6, 0.25, 1)
    return m


def _bez_odbicia(me):
    """drop the water reflection: swamp grass (trawa_set05) has under every blade a copy hanging down to -2.7 m with
    the texture upside down; in the game it is under the ground (or the water), in Blender it hung under the map"""
    if me.get('w1_bez_odbicia'):
        return
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    pod = [f for f in bm.faces if max(v.co.z for v in f.verts) < 0.05 and min(v.co.z for v in f.verts) < -0.5]
    if pod:
        bmesh.ops.delete(bm, geom=pod, context='FACES')
        bm.to_mesh(me)
    bm.free()
    me['w1_bez_odbicia'] = True
    me.update()


def grass_collection(zestaw):
    """collection 'W1 trawa <set>' in the base scene: one object per clump variant (grass_geomNN) at the origin"""
    name = f'W1 trawa {zestaw}'
    c = bpy.data.collections.get(name)
    if c and len(c.objects):
        for ob in c.objects:                               # collections imported before the fix
            if ob.type == 'MESH':
                _bez_odbicia(ob.data)
        return c
    sc = _baza_scene()
    if c is None:
        c = bpy.data.collections.new(name)
        _coll('W1 baza traw (modele)', sc.collection).children.link(c)
    m = mdb.Model(wb.res().get(zestaw, 2070))
    for n in m.nodes:
        if not (n.mesh and n.name.startswith('grass_geom')):
            continue
        V = np.array(m.vertices(n), np.float64)
        F = np.array(m.faces(n), np.int64)
        uv = np.array(m.uvs(n, 1) or m.uvs(n, 0), np.float64)
        me = bpy.data.meshes.new(f'{zestaw} {n.name}')
        me.from_pydata(V.tolist(), [], F.tolist())
        if len(uv) == len(V):
            lay = me.uv_layers.new(name='UV')
            lu = uv[F.reshape(-1)]
            lay.data.foreach_set('uv', np.column_stack([lu[:, 0], 1.0 - lu[:, 1]]).astype(np.float32).ravel())
        me.materials.append(_grass_mat(n.mesh['textures'][0]))
        me.update()
        _bez_odbicia(me)
        ob = bpy.data.objects.new(me.name, me)
        c.objects.link(ob)
    return c


_TREES = None


def tree_catalog():
    global _TREES
    if _TREES is None:
        if not os.path.exists(drzewa.CATALOG):
            drzewa.katalog()
        with open(drzewa.CATALOG, encoding='utf-8') as fh:
            _TREES = {t['spt']: t for t in json.load(fh)['drzewa']}
    return _TREES


TREE_MODELS = __import__('sciezki').zasob('_obszary', 'baza', 'drzewa_modele')
TREE_MODEL_VER = 1                                     # bump to rebuild meshes made by an older version


def _tree_mat(tex, leaves):
    """bark (tiling, opaque) or the species' composite texture (fronds + leaf cards, alpha cut-out)"""
    key = f'W1 drzewo {"liście" if leaves else "kora"} {tex}'
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.9
    img = wb._image(tex)
    if img:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = img
        t.location = (-400, 200)
        nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
        if leaves:
            nt.links.new(t.outputs['Alpha'], bsdf.inputs['Alpha'])
    else:
        bsdf.inputs['Base Color'].default_value = (0.2, 0.4, 0.12, 1) if leaves else (0.3, 0.2, 0.12, 1)
    if leaves:
        for attr, val in (('blend_method', 'CLIP'), ('surface_render_method', 'DITHERED')):
            if hasattr(m, attr):
                try:
                    setattr(m, attr, val)
                except TypeError:
                    pass
    m.diffuse_color = (0.2, 0.4, 0.12, 1) if leaves else (0.3, 0.2, 0.12, 1)
    return m


def tree_model_data(spt):
    """the species' geometry computed by the game's SpeedTreeRT (drzewa_speedtree\\zrzut.py), or None"""
    p = os.path.join(TREE_MODELS, spt + '.npz')
    if not os.path.exists(p):
        return None
    with np.load(p) as z:
        return {k: z[k] for k in z.files}


def _fill_tree_mesh(me, spt, d):
    """branches + fronds + leaf cards of LOD 0 into one mesh. In the game the leaf cards turn to the camera
    (SpeedTree billboards); here they stand still, vertical, each turned by its own random angle"""
    import zlib
    V, F, UV, mat, smooth = [], [], [], [], []
    n0 = 0
    for part, m in (('gal', 0), ('fr', 1)):
        v, f, uv = d[part + '_V'], d[part + '_F'], d[part + '_UV']
        if not len(f):
            continue
        V.append(v)
        F.append(f + n0)
        UV.append(uv[f.reshape(-1)])
        mat.append(np.full(len(f), m))
        smooth.append(np.full(len(f), part == 'gal'))
        n0 += len(v)
    C, P, LUV = d['li_C'], d['li_P'], d['li_UV']
    if len(C):
        rng = np.random.default_rng(zlib.crc32(spt.encode()))
        a = rng.uniform(0, 2 * np.pi, len(C))
        right = np.column_stack([-np.sin(a), np.cos(a), np.zeros(len(C))])
        corners = C[:, None, :] + P[:, :, :1] * right[:, None, :] + P[:, :, 1:2] * np.array([0.0, 0.0, 1.0])
        V.append(corners.reshape(-1, 3))
        q = n0 + 4 * np.arange(len(C))[:, None]
        f = np.concatenate([q + [0, 1, 2], q + [0, 2, 3]])
        F.append(f)
        UV.append(LUV.reshape(-1, 2)[(f - n0).reshape(-1)])
        mat.append(np.full(len(f), 1))
        smooth.append(np.zeros(len(f), bool))
    V = np.concatenate(V) if V else np.zeros((0, 3))
    F = np.concatenate(F) if F else np.zeros((0, 3), int)
    me.clear_geometry()
    me.materials.clear()
    me.from_pydata(V.astype(np.float64).tolist(), [], F.tolist())
    if len(F):
        lay = me.uv_layers.new(name='UV')
        lay.data.foreach_set('uv', np.concatenate(UV).astype(np.float32).ravel())
        me.polygons.foreach_set('material_index', np.concatenate(mat).astype(np.int32))
        me.polygons.foreach_set('use_smooth', np.concatenate(smooth))
    me.materials.append(_tree_mat(str(d['tex_kora']), False))
    me.materials.append(_tree_mat(str(d['tex_zbiorcza']), True))
    me['w1_drzewo'] = spt
    me['w1_drzewo_model'] = TREE_MODEL_VER
    me.update()


def tree_mesh(spt):
    """mesh of a species: the real SpeedTree model of the game when the library drzewa_modele has it, else a
    stand-in (trunk + cone / ball). Meshes from before the library are rebuilt in place (objects keep them)"""
    key = f'W1 drzewo {spt}'
    me = bpy.data.meshes.get(key)
    if me and me.get('w1_drzewo_model') == TREE_MODEL_VER:
        return me
    d = tree_model_data(spt)
    if d is not None:
        _fill_tree_mesh(me or bpy.data.meshes.new(key), spt, d)
        return bpy.data.meshes[key]
    if me:
        return me
    return _standin_mesh(spt, key)


@bpy.app.handlers.persistent
def _upgrade_tree_meshes(*_):
    """stand-in meshes in files made before the model library (or by an older TREE_MODEL_VER) -> real models;
    on opening a .blend and once after the add-on loads"""
    for me in list(bpy.data.meshes):
        spt = me.get('w1_drzewo')
        if spt and me.name == f'W1 drzewo {spt}' and me.get('w1_drzewo_model') != TREE_MODEL_VER:
            tree_mesh(spt)


def _standin_mesh(spt, key):
    """stand-in: trunk + crown (cone for conifers, ball for broadleaves, low ball for bushes)"""
    import bmesh
    t = tree_catalog().get(spt, {'ksztalt': 'lisciaste', 'rozmiar': 8.0})
    h = max(float(t['rozmiar']), 0.8)
    bm = bmesh.new()
    shape = t['ksztalt']
    if shape == 'krzak':
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=h * 0.35)
        bmesh.ops.scale(bm, vec=(1, 1, 0.7), verts=ret['verts'])
        bmesh.ops.translate(bm, vec=(0, 0, h * 0.25), verts=ret['verts'])
        crown_col = (0.25, 0.45, 0.15, 1)
    else:
        trunk = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=h * 0.03, radius2=h * 0.02,
                                      depth=h * 0.45)
        bmesh.ops.translate(bm, vec=(0, 0, h * 0.225), verts=trunk['verts'])
        if shape == 'iglaste':
            cr = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=h * 0.22, radius2=0.0, depth=h * 0.8)
            bmesh.ops.translate(bm, vec=(0, 0, h * 0.6), verts=cr['verts'])
            crown_col = (0.08, 0.3, 0.12, 1)
        else:
            cr = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=h * 0.3)
            bmesh.ops.translate(bm, vec=(0, 0, h * 0.68), verts=cr['verts'])
            crown_col = (0.3, 0.55, 0.15, 1)
        for f in bm.faces:
            f.material_index = 1 if any(v in set(cr['verts']) for v in f.verts) else 0
    me = bpy.data.meshes.new(key)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(_flat_mat('W1 pień', (0.3, 0.2, 0.12, 1)))
    me.materials.append(_flat_mat(f'W1 korona {shape}', crown_col))
    if shape == 'krzak':
        for p in me.polygons:
            p.material_index = 1
    me['w1_drzewo'] = spt
    return me


def build_base(context):
    """scene 'W1 baza': rows of grass sets and tree species (real models) with names"""
    sc = _baza_scene()
    old = bpy.data.collections.get('W1 baza (galeria)')
    if old:
        for o in list(old.all_objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(old)
    gal = _coll('W1 baza (galeria)', sc.collection)

    def label(text, x, y, size=0.6):
        cu = bpy.data.curves.new('napis', 'FONT')
        cu.body = text
        cu.size = size
        ob = bpy.data.objects.new('napis ' + text[:30], cu)
        ob.location = (x, y, 0)
        gal.objects.link(ob)

    cat = trawa.catalog()
    label('TRAWA (zestawy z gry; malowanie w panelu: sekcja Trawa)', 0, 6, 1.5)
    for i, (z, t) in enumerate(sorted(cat.items())):
        x = (i % 5) * 14
        y = -(i // 5) * 14
        c = grass_collection(z)
        for k, ob in enumerate(c.objects):                  # the variants side by side
            e = bpy.data.objects.new(f'{z} {k}', ob.data)
            e.location = (x + (k % 4) * 2.5, y + (k // 4) * 2.5 + 2, 0)
            gal.objects.link(e)
        label(f'{z}: {t["opis"]} ({t["wysokosc"]} m)' + (' — ZBOŻE' if t.get('zboze') else ''), x, y - 1.5, 0.45)
    y0 = -(len(cat) // 5 + 2) * 14
    label('DRZEWA (gatunki SpeedTree z gry: modele policzone kodem gry; liście w grze obracają się do kamery)',
          0, y0 + 8, 1.5)
    fams = {}
    for spt, t in tree_catalog().items():
        fams.setdefault((t['rodzina'], t['nazwa']), []).append(spt)
    y = y0
    for (fam, nazwa), spts in sorted(fams.items()):
        r = max(tree_catalog()[s].get('promien', 5.0) for s in spts)
        step = max(2 * r + 3, 8.0)                          # the widest crown of the family decides the gaps
        y -= step / 2 + 6
        label(f'{nazwa}  [{fam}, {len(spts)}]', -30, y, 1.0)
        for k, spt in enumerate(sorted(spts)):
            ob = bpy.data.objects.new(spt, tree_mesh(spt))
            ob['w1_drzewo_wzor'] = spt
            ob.location = (k * step, y, 0)
            gal.objects.link(ob)
            label(spt, k * step - 3, y - r - 2, 0.6)
        y -= step / 2
    return [f'scena „{BAZA_SCENE}”: {len(cat)} zestawów trawy, {len(tree_catalog())} gatunków drzew '
            f'({len(fams)} rodzin) — przełącz scenę u góry okna'], []


# ---------------------------------------------------------------------------------------------------------------
# grass layers

def _layers(terrain):
    return json.loads(terrain.get('w1_trawa', '[]'))


def _set_layers(terrain, layers):
    terrain['w1_trawa'] = json.dumps(layers, ensure_ascii=False)


def _mask_path(ts, zestaw, rodzaj='trawa'):
    return os.path.join(wb.OUTDIR, ts, rodzaj, f'{zestaw}.png')


def _mask_image(ts, zestaw, size=512, fill=1.0, rodzaj='trawa'):
    key = f'{ts} {rodzaj} {zestaw}'
    img = bpy.data.images.get(key)
    if img:
        return img
    path = _mask_path(ts, zestaw, rodzaj)
    if os.path.exists(path):
        img = bpy.data.images.load(path)
        img.name = key
        return img
    img = bpy.data.images.new(key, size, size, alpha=False)
    img.generated_color = (fill, fill, fill, 1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.source = 'FILE'
    return img


def add_layer(context, zestaw, fill, paint=True):
    """add a grass set to the map (empty mask unless `fill`) and start painting it; a set already on the map is
    simply picked for painting"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    ls = _layers(terrain)
    opis = trawa.catalog().get(zestaw, {}).get('opis', zestaw)
    if any(l['zestaw'] == zestaw for l in ls):
        return paint_layer(context, zestaw) if paint else ([f'{opis}: już jest na mapie'], [])
    if len(ls) >= 10:
        return None, ['gra przyjmuje najwyżej 10 zestawów trawy na mapę — usuń któryś (krzyżyk)']
    _uv_mapa(terrain, half)
    _mask_image(ts, zestaw, fill=1.0 if fill else 0.0)
    g = (trawa.catalog().get(zestaw, {}).get('ustawienia_gry') or {}).get('Density', '1.0')
    ls.append({'zestaw': zestaw, 'gestosc': round(float(g), 3)})
    _set_layers(terrain, ls)
    _overlay(terrain, ts)
    _grass_preview(context, terrain, ts, half)
    if paint:
        r, err = paint_layer(context, zestaw)
        return [f'dodano: {opis}'] + (r or err), []
    return [f'dodano: {opis}'], []


def layers_from_game(context, setname):
    """the grass sets of an official map (its .set file), all painted everywhere"""
    sec = trawa.parse_set(wb.res().get(setname, 2013).decode('latin1'))
    notes = []
    for g in trawa.grass_sections(sec):
        z = g.get('Texture', '').lower()
        r, err = add_layer(context, z, True, paint=False)
        notes += r or err
    return notes, []


def remove_layer(context, zestaw):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if painting(context) == zestaw:
        bpy.ops.object.mode_set(mode='OBJECT')
    ls = [l for l in _layers(terrain) if l['zestaw'] != zestaw]
    _set_layers(terrain, ls)
    _overlay(terrain, ts)
    _grass_preview(context, terrain, ts, half)
    return [f'usunięto {zestaw} z mapy (maska PNG zostaje w _obszary\\{ts}\\trawa)'], []


def paint_layer(context, zestaw):
    name, ts, cpath, out, terrain, half = _ctx(context)
    img = _mask_image(ts, zestaw)
    lay = _uv_mapa(terrain, half)
    terrain.data.uv_layers.active = lay
    for o in context.selected_objects:
        o.select_set(False)
    terrain.select_set(True)
    context.view_layer.objects.active = terrain
    if terrain.mode != 'TEXTURE_PAINT':
        bpy.ops.object.mode_set(mode='TEXTURE_PAINT')
    ip = context.tool_settings.image_paint
    ip.mode = 'IMAGE'
    ip.canvas = img
    br = ip.brush
    if br:
        br.color = (1, 1, 1)
        br.secondary_color = (0, 0, 0)
    ups = _ups(context)
    ups.color = (1, 1, 1)
    ups.secondary_color = (0, 0, 0)
    return [f'malujesz: {trawa.catalog().get(zestaw, {}).get("opis", zestaw)} — lewy przycisk myszy maluje, '
            'F = rozmiar pędzla; skończone: „Zakończ malowanie”'], []


def _ups(context):
    """unified paint settings: Blender 5.0 keeps them per paint mode (image_paint), older on tool_settings"""
    ts = context.tool_settings
    return getattr(ts, 'unified_paint_settings', None) or ts.image_paint.unified_paint_settings


def painting(context):
    """-> grass set whose mask is being painted now, or None"""
    try:
        name, ts, cpath, out, terrain, half = _ctx(context)
    except Exception:
        return None
    ob = context.object
    if terrain is None or ob is not terrain or ob.mode != 'TEXTURE_PAINT':
        return None
    cv = context.tool_settings.image_paint.canvas
    pre = f'{ts} trawa '
    return cv.name[len(pre):] if cv and cv.name.startswith(pre) else None


def paint_color(context, white):
    """brush adds (white) or removes (black) grass"""
    c = (1.0, 1.0, 1.0) if white else (0.0, 0.0, 0.0)
    o = (0.0, 0.0, 0.0) if white else (1.0, 1.0, 1.0)
    ups = _ups(context)
    ups.color, ups.secondary_color = c, o
    br = context.tool_settings.image_paint.brush
    if br:
        br.color, br.secondary_color = c, o
    return ['pędzel ' + ('DODAJE trawę (biały)' if white else 'USUWA trawę (czarny)')], []


def fill_mask(context, value):
    z = painting(context) or painting_trees(context) or painting_ground(context)
    if z is None:
        return None, ['najpierw wybierz zestaw do malowania (ikona pędzla przy zestawie)']
    img = context.tool_settings.image_paint.canvas
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    px.reshape(-1, 4)[:] = (value, value, value, 1.0)
    img.pixels.foreach_set(px)
    img.update()
    nazwa = (trawa.catalog().get(z, {}).get('opis') or podloze.catalog().get(z, {}).get('nazwa')
             or _tree_layer_name(z))
    return [f'{nazwa}: ' + ('cała mapa wypełniona' if value else 'maska wyczyszczona')], []


def stop_paint(context):
    """back to object mode, masks saved to PNG, 3D preview refreshed"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    saved = 0
    for l in _layers(terrain):
        img = _mask_image(ts, l['zestaw'])
        if img.is_dirty:
            img.filepath_raw = _mask_path(ts, l['zestaw'])
            img.file_format = 'PNG'
            img.save()
            saved += 1
    for l in _tree_layers(terrain):
        img = _mask_image(ts, _tree_file(l['id']), rodzaj='drzewa')
        if img.is_dirty:
            img.filepath_raw = _mask_path(ts, _tree_file(l['id']), 'drzewa')
            img.file_format = 'PNG'
            img.save()
            saved += 1
    for l in _ground_layers(terrain):
        img = _mask_image(ts, l['tekstura'], size=GROUND_RES, fill=0.0, rodzaj='podloze')
        if img.is_dirty:
            img.filepath_raw = _mask_path(ts, l['tekstura'], 'podloze')
            img.file_format = 'PNG'
            img.save()
            saved += 1
    _grass_preview(context, terrain, ts, half)
    _tree_preview(context, terrain, ts, half)
    return [f'koniec malowania, zapisane maski: {saved}'], []


def toggle_layer(context, zestaw):
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _layers(terrain)
    for l in ls:
        if l['zestaw'] == zestaw:
            l['pokaz'] = not l.get('pokaz', True)
    _set_layers(terrain, ls)
    _grass_preview(context, terrain, ts, half)
    return ['podgląd 3D: przełączono widoczność zestawu (w grze nic się nie zmienia)'], []


# ---------------------------------------------------------------------------------------------------------------
# painted ground (podloze.py)

GROUND_RES = 2048
_PREVIEWS = None


def _ground_layers(terrain):
    return json.loads(terrain.get('w1_podloze', '[]'))


def _set_ground_layers(terrain, layers):
    terrain['w1_podloze'] = json.dumps(layers, ensure_ascii=False)


def _ground_name(tex):
    return podloze.catalog().get(tex, {}).get('nazwa', tex)


def ground_icon(tex):
    """icon_value of the texture miniature (_obszary\\baza\\podloze\\<tex>.png)"""
    global _PREVIEWS
    if _PREVIEWS is None:
        import bpy.utils.previews as previews
        _PREVIEWS = previews.new()
    if tex not in _PREVIEWS:
        p = os.path.join(podloze.MINI, f'{tex}.png')
        if not os.path.exists(p):
            return 0
        _PREVIEWS.load(tex, p, 'IMAGE')
    return _PREVIEWS[tex].icon_id


def add_ground(context, tex, paint=True):
    """add a ground texture to the map (empty mask) and start painting it; one already on the map is picked"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    ls = _ground_layers(terrain)
    if any(l['tekstura'] == tex for l in ls):
        return paint_ground(context, tex) if paint else ([f'{_ground_name(tex)}: już jest na mapie'], [])
    if len(ls) >= 12:
        return None, ['najwyżej 12 rodzajów podłoża na mapę — usuń któryś (krzyżyk)']
    _uv_mapa(terrain, half)
    _mask_image(ts, tex, size=GROUND_RES, fill=0.0, rodzaj='podloze')
    ls.append({'tekstura': tex, 'skala': podloze.catalog().get(tex, {}).get('skala', 4.0)})
    _set_ground_layers(terrain, ls)
    _overlay(terrain, ts)
    if paint:
        r, err = paint_ground(context, tex)
        return [f'dodano: {_ground_name(tex)}'] + (r or err), []
    return [f'dodano: {_ground_name(tex)}'], []


def paint_ground(context, tex):
    name, ts, cpath, out, terrain, half = _ctx(context)
    img = _mask_image(ts, tex, size=GROUND_RES, fill=0.0, rodzaj='podloze')
    lay = _uv_mapa(terrain, half)
    terrain.data.uv_layers.active = lay
    for o in context.selected_objects:
        o.select_set(False)
    terrain.select_set(True)
    context.view_layer.objects.active = terrain
    if terrain.mode != 'TEXTURE_PAINT':
        bpy.ops.object.mode_set(mode='TEXTURE_PAINT')
    ip = context.tool_settings.image_paint
    ip.mode = 'IMAGE'
    ip.canvas = img
    paint_color(context, True)
    for ar in context.screen.areas:                     # Solid shows one texture only: the layering needs Material Preview
        if ar.type == 'VIEW_3D':
            ar.spaces[0].shading.type = 'MATERIAL'
    return [f'malujesz: {_ground_name(tex)} — lewy przycisk myszy maluje, F = rozmiar pędzla, Shift+F = siła '
            '(słabszy pędzel = miękka krawędź); skończone: „Zakończ malowanie”'], []


def painting_ground(context):
    """-> ground texture whose mask is being painted now, or None"""
    try:
        name, ts, cpath, out, terrain, half = _ctx(context)
    except Exception:
        return None
    ob = context.object
    if terrain is None or ob is not terrain or ob.mode != 'TEXTURE_PAINT':
        return None
    cv = context.tool_settings.image_paint.canvas
    pre = f'{ts} podloze '
    return cv.name[len(pre):] if cv and cv.name.startswith(pre) else None


def remove_ground(context, tex):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if painting_ground(context) == tex:
        bpy.ops.object.mode_set(mode='OBJECT')
    _set_ground_layers(terrain, [l for l in _ground_layers(terrain) if l['tekstura'] != tex])
    _overlay(terrain, ts)
    return [f'usunięto {_ground_name(tex)} z mapy (maska PNG zostaje w _obszary\\{ts}\\podloze)'], []


def replace_ground(context, old, new):
    """the painted shape stays, only the texture changes (the mask file is renamed)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _ground_layers(terrain)
    if any(l['tekstura'] == new for l in ls):
        return None, [f'{_ground_name(new)} już jest na mapie — wybierz inną albo usuń tamtą warstwę']
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    img = _mask_image(ts, old, size=GROUND_RES, fill=0.0, rodzaj='podloze')
    path = _mask_path(ts, new, 'podloze')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.name = f'{ts} podloze {new}'
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    for l in ls:
        if l['tekstura'] == old:
            l['tekstura'] = new
            l['skala'] = podloze.catalog().get(new, {}).get('skala', l.get('skala', 4.0))
    _set_ground_layers(terrain, ls)
    _overlay(terrain, ts)
    r, err = paint_ground(context, new)
    return [f'{_ground_name(old)} -> {_ground_name(new)} (namalowany kształt został)'] + (r or err), []


def move_ground(context, tex, step):
    """layer order = what lies on top in the game (later = higher)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _ground_layers(terrain)
    i = next(k for k, l in enumerate(ls) if l['tekstura'] == tex)
    j = max(0, min(len(ls) - 1, i + step))
    ls.insert(j, ls.pop(i))
    _set_ground_layers(terrain, ls)
    _overlay(terrain, ts)
    return [f'{_ground_name(tex)}: ' + ('wyżej (przykrywa niższe)' if step > 0 else 'niżej')], []


def toggle_ground(context, tex):
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _ground_layers(terrain)
    for l in ls:
        if l['tekstura'] == tex:
            l['pokaz'] = not l.get('pokaz', True)
    _set_ground_layers(terrain, ls)
    _overlay(terrain, ts)
    return ['podgląd: przełączono widoczność podłoża (w grze nic się nie zmienia)'], []


def scale_ground(context, tex, skala):
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _ground_layers(terrain)
    for l in ls:
        if l['tekstura'] == tex:
            l['skala'] = round(float(skala), 2)
    _set_ground_layers(terrain, ls)
    _overlay(terrain, ts)
    return [f'{_ground_name(tex)}: tekstura powtarza się co {skala:.1f} m'], []


def roads_to_ground(context, tex_droga, tex_sciezka):
    """road curves -> painted ground (soft masks merged into the layers); the curves only level the terrain now"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    roads = _roads_scene(ts)
    if not roads:
        return None, ['na mapie nie ma krzywych dróg']
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    notes = []
    for typ, tex in (('droga', tex_droga), ('sciezka', tex_sciezka)):
        rs = [r for r in roads if r['typ'] == typ]
        if not rs:
            continue
        m = podloze.maska_z_drog(rs, half, GROUND_RES)
        add_ground(context, tex, paint=False)
        img = _mask_image(ts, tex, size=GROUND_RES, fill=0.0, rodzaj='podloze')
        if tuple(img.size) != (GROUND_RES, GROUND_RES):
            img.scale(GROUND_RES, GROUND_RES)
        px = np.empty(GROUND_RES * GROUND_RES * 4, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(GROUND_RES, GROUND_RES, 4)
        mm = m[::-1]                                         # mask row 0 = north, Blender pixel row 0 = south
        px[..., 0] = px[..., 1] = px[..., 2] = np.maximum(px[..., 0], mm)
        px[..., 3] = 1.0
        img.pixels.foreach_set(px.ravel())
        img.update()
        img.filepath_raw = _mask_path(ts, tex, 'podloze')
        img.file_format = 'PNG'
        img.save()
        notes.append(f'{len(rs)} x {typ} -> {_ground_name(tex)}')
    coll = bpy.data.collections.get(f'W1 {ts} drogi')
    for ob in (coll.all_objects if coll else []):
        if ob.type == 'CURVE' and ob.get('w1_typ'):
            ob['w1_pas'] = False
    _overlay(terrain, ts)
    return notes + ['krzywe zostają i dalej wyrównują teren pod drogą (bez pasów tekstury); '
                    'popraw pędzlem i „Przebuduj mapę”'], []


def _ground_scene(terrain, ts):
    """config PODLOZE from the terrain, or None when the map has no ground set up in Blender"""
    if terrain is None or 'w1_podloze' not in terrain:
        return None
    ws = []
    for l in _ground_layers(terrain):
        img = _mask_image(ts, l['tekstura'], size=GROUND_RES, fill=0.0, rodzaj='podloze')
        path = _mask_path(ts, l['tekstura'], 'podloze')
        if img.is_dirty or not os.path.exists(path):
            img.filepath_raw = path
            img.file_format = 'PNG'
            img.save()
        ws.append({'tekstura': l['tekstura'], 'skala': round(float(l.get('skala', 4.0)), 2),
                   'maska': os.path.relpath(path, HERE).replace('\\', '/')})
    return {'px_na_m': int(bpy.context.scene.w1m_podloze_jakosc), 'warstwy': ws}


def _overlay(terrain, ts):
    """terrain material = its ground texture with each grass mask laid over in the layer's colour"""
    ls = _layers(terrain)
    base = next((m for m in terrain.data.materials if m and not m.name.startswith('W1 teren z trawą')), None)
    if base is not None:
        terrain['w1_mat_bazowy'] = base.name
    base = bpy.data.materials.get(terrain.get('w1_mat_bazowy', '')) or base
    key = f'W1 teren z trawą {ts}'
    old = bpy.data.materials.get(key)
    if old:
        bpy.data.materials.remove(old)
    tl = _tree_layers(terrain)
    gl = [l for l in _ground_layers(terrain) if l.get('pokaz', True)]
    zon = bpy.data.collections.get(f'W1 {ts} strefy') is not None and _zone_image(ts, 1, create=False) is not None
    if not ls and not tl and not gl and not zon:
        terrain.data.materials.clear()
        if base:
            terrain.data.materials.append(base)
        return
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.9
    acc = None
    tex = next((n.image for n in (base.node_tree.nodes if base and base.node_tree else []) if n.type == 'TEX_IMAGE'),
               None)
    if tex:
        acc = wb._tex_node(nt, tex, 'UV_tekstura', -1400, 400).outputs['Color']
    half = _ctx(bpy.context)[5]
    for i, l in enumerate(ls):
        img = _mask_image(ts, l['zestaw'])
        t = wb._tex_node(nt, img, 'UV_mapa', -1100, 200 - 260 * i)
        f = nt.nodes.new('ShaderNodeMath')
        f.operation = 'MULTIPLY'
        f.inputs[1].default_value = 0.5
        f.location = (-800, 200 - 260 * i)
        nt.links.new(t.outputs['Color'], f.inputs[0])
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-600, 200 - 260 * i)
        nt.links.new(f.outputs[0], mix.inputs['Factor'])
        if acc is None:
            mix.inputs[6].default_value = (0.35, 0.45, 0.25, 1)
        else:
            nt.links.new(acc, mix.inputs[6])
        mix.inputs[7].default_value = (GRAIN if l['zestaw'] in trawa.ZBOZA else COLORS[i % len(COLORS)]) + (1,)
        acc = mix.outputs[2]
    for i, l in enumerate(tl):                             # tree layers: dark tones, stronger
        j = len(ls) + i
        img = _mask_image(ts, _tree_file(l['id']), rodzaj='drzewa')
        t = wb._tex_node(nt, img, 'UV_mapa', -1100, 200 - 260 * j)
        f = nt.nodes.new('ShaderNodeMath')
        f.operation = 'MULTIPLY'
        f.inputs[1].default_value = 0.7
        f.location = (-800, 200 - 260 * j)
        nt.links.new(t.outputs['Color'], f.inputs[0])
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-600, 200 - 260 * j)
        nt.links.new(f.outputs[0], mix.inputs['Factor'])
        if acc is None:
            mix.inputs[6].default_value = (0.35, 0.45, 0.25, 1)
        else:
            nt.links.new(acc, mix.inputs[6])
        mix.inputs[7].default_value = TREE_COLORS[i % len(TREE_COLORS)] + (1,)
        acc = mix.outputs[2]
    for i, l in enumerate(gl):                             # painted ground on top of the grass tints (as in the game)
        y = 900 + 300 * i
        gimg = wb._image(l['tekstura'])
        if gimg:
            gimg.alpha_mode = 'NONE'                  # trn_* alpha = texpaint weights (0): show the colour only
        mimg = _mask_image(ts, l['tekstura'], size=GROUND_RES, fill=0.0, rodzaj='podloze')
        u = nt.nodes.new('ShaderNodeUVMap')
        u.uv_map = 'UV_mapa'
        u.location = (-1900, y)
        mp = nt.nodes.new('ShaderNodeMapping')
        k = 2 * half / max(0.5, float(l.get('skala', 4.0)))
        mp.inputs['Scale'].default_value = (k, k, 1)
        mp.location = (-1700, y)
        nt.links.new(u.outputs['UV'], mp.inputs['Vector'])
        gt = nt.nodes.new('ShaderNodeTexImage')
        gt.image = gimg
        gt.location = (-1450, y)
        nt.links.new(mp.outputs['Vector'], gt.inputs['Vector'])
        mt = wb._tex_node(nt, mimg, 'UV_mapa', -1450, y - 150)
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-1150, y)
        nt.links.new(mt.outputs['Color'], mix.inputs['Factor'])
        if acc is None:
            mix.inputs[6].default_value = (0.35, 0.45, 0.25, 1)
        else:
            nt.links.new(acc, mix.inputs[6])
        if gimg:
            nt.links.new(gt.outputs['Color'], mix.inputs[7])
        else:
            c = podloze.catalog().get(l['tekstura'], {}).get('kolor', [120, 100, 80])
            mix.inputs[7].default_value = tuple(x / 255 for x in c) + (1,)
        acc = mix.outputs[2]
    if zon:
        acc = _zone_hatch(nt, acc, ts, half)
    nt.links.new(acc, bsdf.inputs['Base Color'])
    terrain.data.materials.clear()
    terrain.data.materials.append(m)


def _preview_object(ts, terrain, create):
    """the 3D grass preview lives on its own object: it cannot be clicked (so clicks reach the terrain) and hiding
    the terrain does not hide it"""
    name = f'W1 {ts} trawa (podgląd 3D)'
    ob = bpy.data.objects.get(name)
    if ob is None and create:
        ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        _map_coll(ts, 'trawa').objects.link(ob)
    if ob is not None:
        ob.hide_select = True
    return ob


def _grass_preview(context, terrain, ts, half):
    """geometry nodes on a separate unclickable object: the real grass models scattered by the masks (thinned out by
    the preview factor); off unless the 'Podgląd 3D' switch is on; layers with 'pokaz' False are left out"""
    old = terrain.modifiers.get(GRASS_MOD)                 # earlier version: modifier on the terrain itself
    if old:
        terrain.modifiers.remove(old)
    ls = [l for l in _layers(terrain) if l.get('pokaz', True)]
    if not context.scene.w1m_trawa_3d or not ls:
        ob = _preview_object(ts, terrain, False)
        if ob:
            bpy.data.objects.remove(ob)
        return
    pv = _preview_object(ts, terrain, True)
    gname = f'W1 trawa {ts} (podgląd)'
    ng = bpy.data.node_groups.get(gname)
    if ng:
        bpy.data.node_groups.remove(ng)
    ng = bpy.data.node_groups.new(gname, 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = ng.nodes, ng.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    join = N.new('GeometryNodeJoinGeometry')
    oi = N.new('GeometryNodeObjectInfo')
    oi.transform_space = 'RELATIVE'
    oi.inputs['Object'].default_value = terrain
    uvn = N.new('GeometryNodeInputNamedAttribute')
    uvn.data_type = 'FLOAT_VECTOR'
    uvn.inputs['Name'].default_value = 'UV_mapa'
    k = context.scene.w1m_trawa_gestosc
    for i, l in enumerate(ls):
        y = -300 * i
        it = N.new('GeometryNodeImageTexture')
        it.inputs['Image'].default_value = _mask_image(ts, l['zestaw'])
        L.new(uvn.outputs['Attribute'], it.inputs['Vector'])
        dm = N.new('ShaderNodeMath')
        dm.operation = 'MULTIPLY'
        dm.inputs[1].default_value = float(l.get('gestosc', 1.0)) * k
        L.new(it.outputs['Color'], dm.inputs[0])
        dist = N.new('GeometryNodeDistributePointsOnFaces')
        dist.inputs['Seed'].default_value = i
        L.new(oi.outputs['Geometry'], dist.inputs['Mesh'])
        L.new(dm.outputs[0], dist.inputs['Density'])
        ci = N.new('GeometryNodeCollectionInfo')
        ci.inputs['Collection'].default_value = grass_collection(l['zestaw'])
        ci.inputs['Separate Children'].default_value = True
        ci.inputs['Reset Children'].default_value = True
        rnd_i = N.new('FunctionNodeRandomValue')
        rnd_i.data_type = 'INT'
        rnd_i.inputs['Max'].default_value = 100
        rnd_r = N.new('FunctionNodeRandomValue')
        rnd_r.data_type = 'FLOAT_VECTOR'
        rnd_r.inputs['Max'].default_value = (0, 0, 6.283)
        rnd_s = N.new('FunctionNodeRandomValue')
        rnd_s.data_type = 'FLOAT'
        rnd_s.inputs[2].default_value = 0.8
        rnd_s.inputs[3].default_value = 1.1
        iop = N.new('GeometryNodeInstanceOnPoints')
        iop.inputs['Pick Instance'].default_value = True
        L.new(dist.outputs['Points'], iop.inputs['Points'])
        L.new(ci.outputs[0], iop.inputs['Instance'])
        L.new(rnd_i.outputs[2], iop.inputs['Instance Index'])
        L.new(rnd_r.outputs[0], iop.inputs['Rotation'])
        L.new(rnd_s.outputs[1], iop.inputs['Scale'])
        L.new(iop.outputs[0], join.inputs[0])
        for j, nd in enumerate((it, dm, dist, ci, rnd_i, rnd_r, rnd_s, iop)):
            nd.location = (j * 200 - 200, y)
    L.new(join.outputs[0], go.inputs[0])
    gi.location, oi.location, uvn.location = (-700, 300), (-500, 300), (-500, -100)
    join.location, go.location = (1500, 0), (1700, 0)
    mod = pv.modifiers.get(GRASS_MOD) or pv.modifiers.new(GRASS_MOD, 'NODES')
    mod.node_group = ng


def _grass_scene(terrain, ts):
    """save the painted masks -> config TRAWA value (None = never set up in Blender)"""
    if terrain is None or 'w1_trawa' not in terrain:
        return None
    out = []
    for l in _layers(terrain):
        img = _mask_image(ts, l['zestaw'])
        path = _mask_path(ts, l['zestaw'])
        if img.is_dirty or not os.path.exists(path):
            img.filepath_raw = path
            img.file_format = 'PNG'
            img.save()
        rel = os.path.relpath(path, HERE).replace('\\', '/')
        out.append({'zestaw': l['zestaw'], 'gestosc': l.get('gestosc', 1.0), 'maska': rel})
    return {'rozdzielczosc': 512, 'warstwy': out} if out else {}


# ---------------------------------------------------------------------------------------------------------------
# trees

# ---------------------------------------------------------------------------------------------------------------
# painted tree layers (like grass): a grey mask per layer (a whole family at random, or one species) painted on
# 'UV_mapa'; the trees are sampled from the mask (jittered grid, `odstep` m apart, probability = mask) - the same
# deterministic sample is the 3D preview and the config DRZEWA_MALOWANE, so what you see is what the game gets

TREE_SHAPES = [('Iglaste', 'OUTLINER_OB_CURVES', 'iglaste'), ('Liściaste', 'OUTLINER_OB_FORCE_FIELD', 'lisciaste'),
               ('Krzaki', 'MOD_PARTICLES', 'krzak')]
TREE_COLORS = [(0.05, 0.30, 0.10), (0.35, 0.22, 0.05), (0.10, 0.45, 0.35), (0.45, 0.40, 0.05), (0.20, 0.15, 0.40)]


def _tree_layers(terrain):
    return json.loads(terrain.get('w1_drzewa', '[]')) if terrain is not None else []


def _set_tree_layers(terrain, layers):
    terrain['w1_drzewa'] = json.dumps(layers, ensure_ascii=False)


def _tree_pool(lid):
    """layer id 'rodzina:<prefix>' -> every species of the family, else the one species"""
    cat = tree_catalog()
    if lid.startswith('rodzina:'):
        fam = lid[8:]
        return sorted(s for s, t in cat.items() if t['rodzina'] == fam)
    return [lid]


def _tree_layer_name(lid):
    cat = tree_catalog()
    if lid.startswith('rodzina:'):
        fam = lid[8:]
        t = next((t for t in cat.values() if t['rodzina'] == fam), {})
        return f'{t.get("nazwa", fam)} (cała rodzina)'
    t = cat.get(lid, {})
    return f'{lid} ({t.get("nazwa", "")})'


def _tree_file(lid):
    return lid.replace(':', '_')


def painting_trees(context):
    """-> tree layer id whose mask is being painted now, or None"""
    try:
        name, ts, cpath, out, terrain, half = _ctx(context)
    except Exception:
        return None
    ob = context.object
    if terrain is None or ob is not terrain or ob.mode != 'TEXTURE_PAINT':
        return None
    cv = context.tool_settings.image_paint.canvas
    pre = f'{ts} drzewa '
    if not (cv and cv.name.startswith(pre)):
        return None
    f = cv.name[len(pre):]
    return next((l['id'] for l in _tree_layers(terrain) if _tree_file(l['id']) == f), f)


def add_tree_layer(context, lid, fill, paint=True):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    ls = _tree_layers(terrain)
    if any(l['id'] == lid for l in ls):
        return paint_tree_layer(context, lid) if paint else ([f'{_tree_layer_name(lid)}: już jest'], [])
    if not _tree_pool(lid):
        return None, [f'nieznany gatunek {lid}']
    _uv_mapa(terrain, half)
    _mask_image(ts, _tree_file(lid), fill=1.0 if fill else 0.0, rodzaj='drzewa')
    t = tree_catalog().get(_tree_pool(lid)[0], {})
    crown = t.get('promien', max(t.get('rozmiar', 4.0), 2.0) * 0.4)     # crown radius of the real model
    ls.append({'id': lid, 'odstep': round(min(max(crown * 1.5, 3.0), 14.0), 1)})
    _set_tree_layers(terrain, ls)
    _overlay(terrain, ts)
    _tree_preview(context, terrain, ts, half)
    if paint:
        r, err = paint_tree_layer(context, lid)
        return [f'dodano: {_tree_layer_name(lid)}'] + (r or err), []
    return [f'dodano: {_tree_layer_name(lid)}'], []


def paint_tree_layer(context, lid):
    name, ts, cpath, out, terrain, half = _ctx(context)
    img = _mask_image(ts, _tree_file(lid), rodzaj='drzewa')
    lay = _uv_mapa(terrain, half)
    terrain.data.uv_layers.active = lay
    for o in context.selected_objects:
        o.select_set(False)
    terrain.select_set(True)
    context.view_layer.objects.active = terrain
    if terrain.mode != 'TEXTURE_PAINT':
        bpy.ops.object.mode_set(mode='TEXTURE_PAINT')
    ip = context.tool_settings.image_paint
    ip.mode = 'IMAGE'
    ip.canvas = img
    paint_color(context, True)
    return [f'malujesz drzewa: {_tree_layer_name(lid)} — lewy przycisk myszy maluje, F = rozmiar pędzla; '
            'skończone: „Zakończ malowanie”'], []


def remove_tree_layer(context, lid):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if painting_trees(context) == lid:
        bpy.ops.object.mode_set(mode='OBJECT')
    _set_tree_layers(terrain, [l for l in _tree_layers(terrain) if l['id'] != lid])
    _overlay(terrain, ts)
    _tree_preview(context, terrain, ts, half)
    return [f'usunięto {_tree_layer_name(lid)} (maska PNG zostaje w _obszary\\{ts}\\drzewa)'], []


def toggle_tree_layer(context, lid):
    name, ts, cpath, out, terrain, half = _ctx(context)
    ls = _tree_layers(terrain)
    for l in ls:
        if l['id'] == lid:
            l['pokaz'] = not l.get('pokaz', True)
    _set_tree_layers(terrain, ls)
    _tree_preview(context, terrain, ts, half)
    return ['podgląd 3D: przełączono widoczność warstwy drzew (w grze nic się nie zmienia)'], []


def _mask_array(img):
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(h, w, 4)[..., 0]                 # row 0 = v 0 = south (UV_mapa)


def sample_tree_layer(ts, half, l, roads):
    """-> [[spt, x, y, yaw degrees]] in model coordinates for one painted layer (deterministic)"""
    import zlib
    m = _mask_array(_mask_image(ts, _tree_file(l['id']), rodzaj='drzewa'))
    h, w = m.shape
    sp = float(l.get('odstep', 6.0))
    pool = _tree_pool(l['id'])
    rng = np.random.default_rng(zlib.crc32(l['id'].encode()))
    c = np.arange(-half + sp / 2, half, sp)
    X, Y = np.meshgrid(c, c)
    X = X.ravel() + rng.uniform(-0.4, 0.4, X.size) * sp
    Y = Y.ravel() + rng.uniform(-0.4, 0.4, Y.size) * sp
    keep = (np.abs(X) < half - 2) & (np.abs(Y) < half - 2)
    u = np.clip(((X + half) / (2 * half) * w).astype(int), 0, w - 1)
    v = np.clip(((Y + half) / (2 * half) * h).astype(int), 0, h - 1)
    keep &= rng.random(X.size) < m[v, u]
    for r in roads or []:                              # not on roads (half width + 2 m)
        P = np.asarray(r['pkt'], float)
        for a, b in zip(P[:-1], P[1:]):
            ab = b - a
            t = np.clip(((X - a[0]) * ab[0] + (Y - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
            d = np.hypot(X - a[0] - t * ab[0], Y - a[1] - t * ab[1])
            keep &= d > r['szer'] / 2 + 2.0
    k = rng.integers(0, len(pool), X.size)
    yaw = rng.uniform(-180, 180, X.size)
    return [[pool[k[i]], round(float(X[i]), 2), round(float(Y[i]), 2), round(float(yaw[i]), 1)]
            for i in np.nonzero(keep)[0]]


def painted_trees(terrain, ts, half, only_shown=False):
    roads = _roads_scene(ts) or []
    out = []
    for l in _tree_layers(terrain):
        if only_shown and not l.get('pokaz', True):
            continue
        out += sample_tree_layer(ts, half, l, roads)
    return out


TREE_PREVIEW_MAX = 8000          # real trees (up to ~2000 triangles): 6000 instances draw like an empty map,
                                 # 20000 already halve the frame rate (Wilcze Doły, 2026-11-01)


def _tree_preview(context, terrain, ts, half):
    """unclickable object: one vertex per painted tree, geometry nodes put the species model on it; over
    TREE_PREVIEW_MAX trees only every n-th one is shown (the game gets all of them)"""
    pname = f'W1 {ts} drzewa malowane (podgląd 3D)'
    ob = bpy.data.objects.get(pname)
    if not context.scene.w1m_drzewa_3d or not _tree_layers(terrain):
        if ob:
            bpy.data.objects.remove(ob)
        return
    trees = painted_trees(terrain, ts, half, only_shown=True)
    total = len(trees)
    if total > TREE_PREVIEW_MAX:
        trees = trees[::math.ceil(total / TREE_PREVIEW_MAX)]
    species = sorted({t[0] for t in trees})
    lib = bpy.data.collections.get(f'W1 {ts} gatunki (podgląd)') or bpy.data.collections.new(f'W1 {ts} gatunki (podgląd)')
    for o in list(lib.objects):
        bpy.data.objects.remove(o)
    for s in species:
        o = bpy.data.objects.new(f'wzór {s}', tree_mesh(s))
        lib.objects.link(o)
    gz = _ground(terrain)
    me = bpy.data.meshes.new(pname)
    X = np.array([t[1] for t in trees]) + wb.OFFSET[0]
    Y = np.array([t[2] for t in trees]) + wb.OFFSET[1]
    Z = drzewa.ground_z_many(gz, X, Y, [t[0] for t in trees])
    me.from_pydata(np.column_stack([X, Y, Z]).tolist() if len(trees) else [], [], [])
    a = me.attributes.new('gatunek', 'INT', 'POINT')
    a.data.foreach_set('value', [species.index(t[0]) for t in trees])
    b = me.attributes.new('obrot', 'FLOAT', 'POINT')
    b.data.foreach_set('value', [math.radians(t[3]) for t in trees])
    if ob is None:
        ob = bpy.data.objects.new(pname, me)
        _map_coll(ts, 'drzewa malowane').objects.link(ob)
    else:
        old = ob.data
        ob.data = me
        bpy.data.meshes.remove(old)
    ob.hide_select = True
    ob['w1_pokazane'] = [len(trees), total]
    ob['w1_gatunki'] = json.dumps(species)              # for putting the points on the ground again (_snap_preview)
    gname = f'W1 drzewa {ts} (podgląd)'
    ng = bpy.data.node_groups.get(gname)
    if ng is None:
        ng = bpy.data.node_groups.new(gname, 'GeometryNodeTree')
        ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
        ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        N, L = ng.nodes, ng.links
        gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
        ci = N.new('GeometryNodeCollectionInfo')
        ci.inputs['Collection'].default_value = lib
        ci.inputs['Separate Children'].default_value = True
        ci.inputs['Reset Children'].default_value = True
        gs = N.new('GeometryNodeInputNamedAttribute')
        gs.data_type = 'INT'
        gs.inputs['Name'].default_value = 'gatunek'
        rt = N.new('GeometryNodeInputNamedAttribute')
        rt.data_type = 'FLOAT'
        rt.inputs['Name'].default_value = 'obrot'
        cv = N.new('ShaderNodeCombineXYZ')
        L.new(rt.outputs['Attribute'], cv.inputs['Z'])
        iop = N.new('GeometryNodeInstanceOnPoints')
        iop.inputs['Pick Instance'].default_value = True
        L.new(gi.outputs[0], iop.inputs['Points'])
        L.new(ci.outputs[0], iop.inputs['Instance'])
        L.new(gs.outputs['Attribute'], iop.inputs['Instance Index'])
        L.new(cv.outputs[0], iop.inputs['Rotation'])
        L.new(iop.outputs[0], go.inputs[0])
        for j, nd in enumerate((gi, ci, gs, rt, cv, iop, go)):
            nd.location = (j * 200 - 600, -60 * (j % 2))
    mod = ob.modifiers.get('W1 drzewa (podgląd)') or ob.modifiers.new('W1 drzewa (podgląd)', 'NODES')
    mod.node_group = ng
    lib.hide_viewport = True
    lc = context.view_layer.layer_collection.children.get(lib.name)
    if lc is None and lib.name not in context.scene.collection.children:
        context.scene.collection.children.link(lib)
        lc = context.view_layer.layer_collection.children.get(lib.name)
    if lc:
        lc.exclude = False
        lc.hide_viewport = True


def _objects_scene():
    """objects with the property w1_szablon (a placeable template from _assety, e.g. zn_delfin01) or w1_szablony
    (several, one per texture: a building made from game pieces) -> config OBIEKTY: model coordinates, rotation
    quaternion (w, x, y, z), mean scale; the module build places them in the area"""
    out = []
    for ob in bpy.context.scene.objects:
        tpls = [t for t in str(ob.get('w1_szablony') or ob.get('w1_szablon') or '').split(',') if t]
        if not tpls or ob.hide_get():
            continue
        loc, rot, sc = ob.matrix_world.decompose()
        for tpl in tpls:
            o = {'szablon': tpl, 'nazwa': ob.name,
                 'pos': [round(loc.x - wb.OFFSET[0], 3), round(loc.y - wb.OFFSET[1], 3), round(loc.z, 3)],
                 'quat': [round(v, 5) for v in rot], 'skala': round(sum(sc) / 3, 3)}
            if ob.get('w1_kreator'):                   # obiekt z Kreatora obszarów: dom / odcinek płotu / skała
                o['kreator'] = str(ob['w1_kreator'])
            out.append(o)
    return out


def _slug(text):
    import unicodedata, re
    t = unicodedata.normalize('NFKD', text.replace('ł', 'l').replace('Ł', 'L')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '', t.lower())[:8] or 'obiekt'


def _map_scene():
    """the scene with a loaded new map (collection 'W1 <map>')"""
    for s in bpy.data.scenes:
        m = getattr(s, 'w1_mapa', '').strip().lower()
        c = bpy.data.collections.get(f'W1 {m}') if m else None
        if c and c in s.collection.children_recursive:
            return s, m
    return None, None


def game_object(context, nazwa):
    """selected pieces of an official area (section 1 'Wczytaj obszar') -> placeable templates with the game's
    textures (one per texture, _assety\\obiekt_z_gry.py) + one object in the map scene at its 3D cursor that carries
    them (w1_szablony): move / turn it there, 'Przebuduj mapę' + 'Zbuduj moduł' put it in the game"""
    import subprocess
    obs = [o for o in context.selected_objects if o.type == 'MESH' and len(o.data.polygons)]
    if not obs:
        return None, ['zaznacz części budynku (meshe wczytanego obszaru gry)']
    msc, mapa = _map_scene()
    if msc is None:
        return None, ['nie ma sceny z wczytaną mapą (sekcja 4 „Wczytaj mapę”)']
    slug = _slug(nazwa)
    parts = {}                                        # texture -> [(tri verts world (3,3), normal, uv (3,2))]
    lo = np.full(3, 1e9)
    hi = np.full(3, -1e9)
    for o in obs:
        me = o.data
        mw = o.matrix_world
        uvl = me.uv_layers.get('UV_tekstura') or me.uv_layers.active
        me.calc_loop_triangles()
        for lt in me.loop_triangles:
            m = me.materials[lt.material_index] if me.materials else None
            tex = next((n.image.name for n in (m.node_tree.nodes if m and m.node_tree else [])
                        if n.type == 'TEX_IMAGE' and n.image and '!' not in n.image.name), None)
            if not tex:
                continue
            tex = os.path.splitext(tex)[0].lower()
            P = np.array([mw @ me.vertices[v].co for v in lt.vertices])
            nrm = (mw.to_3x3() @ lt.normal).normalized()
            uv = np.array([uvl.data[l].uv[:] for l in lt.loops]) if uvl else np.zeros((3, 2))
            parts.setdefault(tex, []).append((P, np.array(nrm[:]), uv))
            lo, hi = np.minimum(lo, P.min(0)), np.maximum(hi, P.max(0))
    if not parts:
        return None, ['zaznaczone części nie mają tekstur z gry']
    origin = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    src = os.path.join(HERE, '_assety', 'z_gry', slug)
    os.makedirs(src, exist_ok=True)
    arrays, meta = {}, {'nazwa': nazwa, 'czesci': []}
    for k, (tex, tris) in enumerate(sorted(parts.items())):
        V = np.concatenate([t[0] for t in tris]) - origin
        N = np.repeat(np.array([t[1] for t in tris]), 3, axis=0)
        UV = np.concatenate([t[2] for t in tris])
        UV[:, 1] = 1.0 - UV[:, 1]                                   # game convention: v down
        F = np.arange(len(V)).reshape(-1, 3)
        arrays.update({f'{k}_v': V, f'{k}_n': N, f'{k}_uv': UV, f'{k}_f': F})
        meta['czesci'].append({'szablon': f'zg_{slug}_{k:02d}'[:16], 'tekstura': tex, 'trojkaty': len(F)})
    np.savez(os.path.join(src, 'czesci.npz'), **arrays)
    json.dump(meta, open(os.path.join(src, 'czesci.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    p = subprocess.run([wb.PYTHON, os.path.join(HERE, '_assety', 'obiekt_z_gry.py'), slug], capture_output=True,
                       text=True, encoding='utf-8', errors='replace', cwd=HERE, creationflags=0x08000000, timeout=600)
    if p.returncode != 0:
        return None, ['obiekt_z_gry.py: ' + (p.stderr.strip().splitlines() or ['?'])[-1]]
    # the object in the map scene: a copy of the pieces, point = bottom centre, at the map scene's 3D cursor
    me = bpy.data.meshes.new(f'Budynek {nazwa}')
    verts, faces, mats, uvs = [], [], [], []
    for k, (tex, tris) in enumerate(sorted(parts.items())):
        for P, nrm, uv in tris:
            b = len(verts)
            verts += (P - origin).tolist()
            faces.append((b, b + 1, b + 2))
            mats.append(k)
            uvs += uv.tolist()
    me.from_pydata(verts, [], faces)
    lay = me.uv_layers.new(name='UV_tekstura')
    lay.data.foreach_set('uv', np.array(uvs, np.float32).ravel())
    for tex in sorted(parts):
        mat = bpy.data.materials.get(f'zg {tex}')
        if mat is None:
            mat = bpy.data.materials.new(f'zg {tex}')
            mat.use_nodes = True
            img = bpy.data.images.get(tex) or next((m_.image for m_ in bpy.data.images if False), None)
            if img:
                t = mat.node_tree.nodes.new('ShaderNodeTexImage')
                t.image = img
                mat.node_tree.links.new(t.outputs['Color'], mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
        me.materials.append(mat)
    me.polygons.foreach_set('material_index', mats)
    ob = bpy.data.objects.new(f'Budynek {nazwa}', me)
    ob['w1_szablony'] = ','.join(c['szablon'] for c in meta['czesci'])
    coll = bpy.data.collections.get(f'W1 {mapa} obiekty') or bpy.data.collections.new(f'W1 {mapa} obiekty')
    if coll not in msc.collection.children_recursive:
        msc.collection.children.link(coll)
    coll.objects.link(ob)
    cur = msc.cursor.location
    t = bpy.data.objects.get(next((o.name for o in msc.objects if o.get('w1_newmap')), ''), None)
    ob.location = (cur.x, cur.y, _ground(t)(cur.x, cur.y) if t else cur.z)
    return [f'{nazwa}: {len(meta["czesci"])} części ({", ".join(sorted(parts))}), '
            f'{sum(c["trojkaty"] for c in meta["czesci"])} trójkątów — stoi w scenie „{msc.name}” przy kursorze 3D '
            f'(kolekcja „{coll.name}”); G przesuwa, R Z obraca'], []


def terrain_moved(terrain):
    """the build reads the grid and the masks in the terrain's OWN coordinates and the roads / trees in world
    coordinates: a moved / scaled / turned terrain object shifts the grass against the roads in the game
    (zt_niv 2026-10-30: Y -21.7 m, scale 1.085) -> True if its transform is not the plain (1500, 1500, 0)"""
    from mathutils import Matrix, Vector
    ok = Matrix.Translation(Vector(wb.OFFSET[:3]))
    return any(abs(a - b) > 1e-3 for ra, rb in zip(terrain.matrix_world, ok) for a, b in zip(ra, rb))


def fix_terrain(context):
    """terrain back to (1500, 1500, 0), scale 1, no turn; grass and tree masks resampled so the painting stays
    where it was painted (relative to the roads)"""
    from mathutils import Matrix, Vector
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    if not terrain_moved(terrain):
        return ['teren jest na swoim miejscu — nic do poprawy'], []
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    inv = np.array(terrain.matrix_world.inverted())
    imgs = [_mask_image(ts, l['zestaw']) for l in _layers(terrain)] + \
           [_mask_image(ts, _tree_file(l['id']), rodzaj='drzewa') for l in _tree_layers(terrain)]
    for img in imgs:
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)
        u = (np.arange(w) + 0.5) / w
        v = (np.arange(h) + 0.5) / h
        U, V = np.meshgrid(u, v)
        P = np.stack([U * 2 * half - half + wb.OFFSET[0], V * 2 * half - half + wb.OFFSET[1],
                      np.zeros_like(U), np.ones_like(U)], -1) @ inv.T     # world point -> old local
        ou = np.clip(((P[..., 0] + half) / (2 * half) * w).astype(int), 0, w - 1)
        ov = np.clip(((P[..., 1] + half) / (2 * half) * h).astype(int), 0, h - 1)
        inside = (P[..., 0] >= -half) & (P[..., 0] <= half) & (P[..., 1] >= -half) & (P[..., 1] <= half)
        new = px[ov, ou].copy()
        new[~inside, :3] = 0.0
        img.pixels.foreach_set(new.ravel())
        img.update()
        img.save()
    old = [round(v, 2) for v in terrain.location], [round(v, 3) for v in terrain.scale]
    terrain.matrix_world = Matrix.Translation(Vector(wb.OFFSET[:3]))
    _overlay(terrain, ts)
    _grass_preview(context, terrain, ts, half)
    _tree_preview(context, terrain, ts, half)
    return [f'teren wrócił na (1500, 1500, 0), skala 1 (był: położenie {old[0]}, skala {old[1]}); '
            f'przeniesione maski: {len(imgs)} — trawa i drzewa zostały przy drogach'], []


def _tree_z(gz, spt, x, y):
    """z for a tree: the lowest ground under its trunk / foot - a bit (drzewa.ground_z_many, the same as the build)"""
    return float(drzewa.ground_z_many(gz, [x], [y], [spt])[0])


def _tree_obj(coll, spt, x, y, gz, yaw):
    ob = bpy.data.objects.new(f'Drzewo {spt}', tree_mesh(spt))
    ob['w1_drzewo'] = spt
    ob.location = (x, y, _tree_z(gz, spt, x, y))
    ob.rotation_euler = (0, 0, yaw)
    coll.objects.link(ob)
    return ob


def trees_from_config(context):
    """config DRZEWA -> tree objects (maps whose trees were generated outside Blender, e.g. ziarno\\nivellen_mapa)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    trees = _read_cfg(cpath).get('DRZEWA')
    if not trees:
        return None, ['w pliku mapy nie ma drzew']
    coll = _map_coll(ts, 'drzewa')
    if any(o.get('w1_drzewo') for o in coll.objects):
        return None, [f'drzewa są już w scenie (kolekcja „{coll.name}”)']
    gz = _ground(terrain)
    for spt, x, y, yaw in trees:
        X, Y = x + wb.OFFSET[0], y + wb.OFFSET[1]
        _tree_obj(coll, spt, X, Y, gz, math.radians(yaw))
    return [f'wczytano {len(trees)} drzew z pliku mapy do kolekcji „{coll.name}” — od teraz liczą się drzewa '
            f'w Blenderze'], []


def place_tree(context, spt):
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    c = context.scene.cursor.location
    ob = _tree_obj(_map_coll(ts, 'drzewa'), spt, c.x, c.y, _ground(terrain), random.uniform(0, 6.283))
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    t = tree_catalog().get(spt, {})
    return [f'{spt}: {t.get("nazwa", "")}, ok. {t.get("rozmiar", "?")} m — G przesuwa, R Z obraca, Shift+D kopiuje'], []


def scatter(context, spt, family, count, radius, spacing):
    """a forest: `count` trees in a circle around the 3D cursor, not on roads, not closer than `spacing`"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    if terrain is None:
        return None, ['najpierw „Wczytaj mapę” (sekcja 4)']
    pool = [s for s, t in tree_catalog().items() if t['rodzina'] == family] if family else [spt]
    gz = _ground(terrain)
    c = context.scene.cursor.location
    roads = _roads_scene(ts) or []
    segs = []
    for r in roads:
        P = np.array(r['pkt']) + wb.OFFSET[:2]
        for a, b in zip(P[:-1], P[1:]):
            segs.append((a, b, r['szer'] / 2 + 2.0))
    coll = _map_coll(ts, 'drzewa')
    have = [(o.location.x, o.location.y) for o in coll.objects if o.get('w1_drzewo')]
    lim = wb.OFFSET[0] + half - 3, wb.OFFSET[0] - half + 3
    made, tries = 0, 0
    rng = random.Random()
    while made < count and tries < count * 60:
        tries += 1
        ang, d = rng.uniform(0, 6.283), radius * math.sqrt(rng.random())
        x, y = c.x + d * math.cos(ang), c.y + d * math.sin(ang)
        if not (lim[1] < x < lim[0] and lim[1] < y < lim[0]):
            continue
        if any((x - hx) ** 2 + (y - hy) ** 2 < spacing ** 2 for hx, hy in have):
            continue
        p = np.array([x, y])
        if any(np.linalg.norm(p - (a + np.clip(np.dot(p - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1) * (b - a)))
               < w for a, b, w in segs):
            continue
        _tree_obj(coll, rng.choice(pool), x, y, gz, rng.uniform(0, 6.283))
        have.append((x, y))
        made += 1
    return [f'posadzono {made} drzew ({family or spt}) w promieniu {radius:.0f} m od kursora'
            + ('' if made == count else f' — zabrakło miejsca na {count - made}')], []


def _trees_scene(ts):
    coll = bpy.data.collections.get(f'W1 {ts} drzewa')
    if coll is None:
        return None
    out = []
    for ob in bpy.context.scene.objects:
        spt = ob.get('w1_drzewo')
        if not spt or ob.type != 'MESH':
            continue
        p = ob.matrix_world.translation
        yaw = math.degrees(ob.matrix_world.to_euler().z)
        out.append([spt, round(p.x - wb.OFFSET[0], 2), round(p.y - wb.OFFSET[1], 2), round(yaw, 1)])
    return out


def _snap(objs, gz):
    """tree objects -> on the ground (only the ones that are off by more than 5 mm); -> how many moved"""
    objs = [o for o in objs if o.get('w1_drzewo') and o.type == 'MESH' and o.parent is None]
    if not objs:
        return 0
    Z = drzewa.ground_z_many(gz, [o.location.x for o in objs], [o.location.y for o in objs],
                             [str(o['w1_drzewo']) for o in objs])
    k = 0
    for o, z in zip(objs, Z):
        if np.isfinite(z) and abs(o.location.z - z) > 0.005:
            o.location.z = float(z)
            k += 1
    return k


def _snap_preview(terrain, ts, gz):
    """points of the painted-tree preview -> on the ground again (after sculpting; no new sampling of the masks)"""
    ob = bpy.data.objects.get(f'W1 {ts} drzewa malowane (podgląd 3D)')
    species = json.loads(ob.get('w1_gatunki', '[]')) if ob else []
    if ob is None or not species or not len(ob.data.vertices):
        return
    me = ob.data
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    g = np.zeros(len(me.vertices), np.int32)
    me.attributes['gatunek'].data.foreach_get('value', g)
    z = drzewa.ground_z_many(gz, co[:, 0], co[:, 1], [species[i] for i in g])
    if np.nanmax(np.abs(co[:, 2] - z)) > 0.005:
        co[:, 2] = z
        me.vertices.foreach_set('co', co.ravel())
        me.update()


def snap_trees(context):
    name, ts, cpath, out, terrain, half = _ctx(context)
    gz = _ground(terrain)
    k = _snap(context.scene.objects, gz)
    _snap_preview(terrain, ts, gz)
    return [f'{k} drzew poprawionych — wszystkie stoją na ziemi (najniższy punkt pod pniem)'], []


# trees follow the ground by themselves: the terrain changed (sculpting, Przebuduj) or trees were moved / copied ->
# a moment after the last change they are put on the ground again (also the painted-tree preview)
_SNAP = {'teren': False, 'obiekty': set(), 'czeka': False}


def _snap_timer():
    _SNAP['czeka'] = False
    ctx = bpy.context
    names, whole = _SNAP['obiekty'], _SNAP['teren']
    _SNAP['obiekty'], _SNAP['teren'] = set(), False
    try:
        name, ts, cpath, out, terrain, half = _ctx(ctx)
    except Exception:
        return None
    if terrain is None:
        return None
    gz = _ground(terrain)                              # (while sculpting too: each pause re-checks; leaving the
                                                       # mode is a geometry update as well)
    if whole:
        _snap(ctx.scene.objects, gz)
        _snap_preview(terrain, ts, gz)
    else:
        _snap([bpy.data.objects[n] for n in names if n in bpy.data.objects], gz)
    return None


def _snap_wait(delay):
    if not _SNAP['czeka']:
        _SNAP['czeka'] = True
        bpy.app.timers.register(_snap_timer, first_interval=delay)


@bpy.app.handlers.persistent
def _trees_depsgraph(scene, depsgraph):
    for u in depsgraph.updates:
        if not isinstance(u.id, bpy.types.Object):
            continue
        ob = u.id.original
        if ob.get('w1_drzewo') and u.is_updated_transform:
            _SNAP['obiekty'].add(ob.name)
            _snap_wait(0.3)
        elif u.is_updated_geometry and ob.type == 'MESH' and ob.get('w1_n') is not None:
            _SNAP['teren'] = True
            _snap_wait(0.5)


# ---------------------------------------------------------------------------------------------------------------
# config

def save_to_config(context):
    """roads, grass masks and trees of the scene -> mapy\\<ts>.json (only what was set up in Blender)"""
    name, ts, cpath, out, terrain, half = _ctx(context)
    cfg = _read_cfg(cpath)
    notes = []
    roads = _roads_scene(ts)
    if roads is not None:
        if roads:
            cfg['DROGI'] = roads
        else:
            cfg.pop('DROGI', None)
        notes.append(f'drogi: {len(roads)}')
    grass = _grass_scene(terrain, ts)
    if grass is not None:
        if grass:
            cfg['TRAWA'] = grass
        else:
            cfg.pop('TRAWA', None)
        notes.append(f'trawa: {len(grass.get("warstwy", [])) if grass else 0} zestawów')
    ground = _ground_scene(terrain, ts)
    if ground is not None:
        if ground:
            cfg['PODLOZE'] = ground
        else:
            cfg.pop('PODLOZE', None)
        notes.append(f'podłoże: {len(ground.get("warstwy", [])) if ground else 0} rodzajów')
    trees = _trees_scene(ts)
    if trees is not None:
        if trees:
            cfg['DRZEWA'] = trees
        else:
            cfg.pop('DRZEWA', None)
        notes.append(f'drzewa: {len(trees)}')
    zones = _zones_scene(ts, context)
    if zones is not None:
        if strefy.on(zones):
            cfg['STREFY'] = zones
        else:
            cfg.pop('STREFY', None)
        notes.append(f'strefy: zamknięte {len(zones["zamkniete"])}, otwarte {len(zones["otwarte"])}'
                     + (', tylko przy drogach' if zones['tylko_drogi'] else ''))
    obj = _objects_scene()                             # placeables (Meshy objects ...) placed in Blender
    if not bpy.data.collections.get(f'W1 {ts} obiekty kreatora'):
        # obiekty Kreatora obszarów nie wczytane do tej sceny: zostają w pliku mapy (inaczej zapis by je skasował)
        obj += [o for o in cfg.get('OBIEKTY', []) if o.get('kreator')]
    if obj or 'OBIEKTY' in cfg:
        if obj:
            cfg['OBIEKTY'] = obj
        else:
            cfg.pop('OBIEKTY', None)
        notes.append(f'obiekty: {len(obj)}')
    if terrain is not None and 'w1_drzewa' in terrain:   # painted tree layers (masks saved like grass)
        for l in _tree_layers(terrain):
            img = _mask_image(ts, _tree_file(l['id']), rodzaj='drzewa')
            if img.is_dirty or not os.path.exists(_mask_path(ts, _tree_file(l['id']), 'drzewa')):
                img.filepath_raw = _mask_path(ts, _tree_file(l['id']), 'drzewa')
                img.file_format = 'PNG'
                img.save()
        mal = painted_trees(terrain, ts, half)
        cfg['DRZEWA_WARSTWY'] = _tree_layers(terrain)
        if mal:
            cfg['DRZEWA_MALOWANE'] = mal
        else:
            cfg.pop('DRZEWA_MALOWANE', None)
        notes.append(f'drzewa malowane: {len(mal)} ({len(_tree_layers(terrain))} warstw)')
    _write_cfg(cpath, cfg)
    return ['zapisano do ' + os.path.basename(cpath) + ': ' + (', '.join(notes) or 'nic (brak dróg, trawy i drzew '
                                                                                   'z Blendera)')]


# ---------------------------------------------------------------------------------------------------------------
# UI

# dynamic enum items must stay referenced from Python, otherwise Blender shows garbage text
_GAME_ITEMS = []
GROUPS = [('Trawy', 'OUTLINER_OB_CURVES', ('trawa_set03', 'trawa_set06', 'trawa_set05', 'trawa_set07', 'trawa_set01',
                                           'trawa_set02', 'trawa_set04', 'trawa_set11')),
          ('Zboża', 'SEQ_HISTOGRAM', ('trawa_set08', 'trawa_set09', 'trawa_set13')),
          ('Inne', 'MOD_PARTICLES', ('trawa_set10', 'trawa_set14', 'trawa_galonz', 'trawa_lilia'))]


def _game_set_items(self, context):
    if not _GAME_ITEMS:
        names = sorted({s for t in trawa.catalog().values() for s in t['uzyte_w']})
        _GAME_ITEMS.extend((s, s, f'zestawy trawy z pliku {s}.set') for s in names)
    return _GAME_ITEMS


_FAM_ITEMS = None


def _family_items(self, context):
    global _FAM_ITEMS
    if _FAM_ITEMS is None:
        fams = {}
        for t in tree_catalog().values():
            fams.setdefault(t['rodzina'], [t['nazwa'], 0])[1] += 1
        _FAM_ITEMS = [(f, f'{n} ({c})', f'rodzina {f}: {c} gatunków') for f, (n, c) in sorted(fams.items())]
    return _FAM_ITEMS


_SPT_CACHE = {}


def _species_items(self, context):
    fam = context.scene.w1m_rodzina
    if fam not in _SPT_CACHE:
        _SPT_CACHE[fam] = [(s, f'{s} (ok. {t["rozmiar"]} m)', t['nazwa']) for s, t in sorted(tree_catalog().items())
                           if t['rodzina'] == fam]
    return _SPT_CACHE[fam] or [('', '—', '')]


class _Op(bpy.types.Operator):
    bl_options = {'REGISTER', 'UNDO'}

    def report_run(self, context, fn, *a):
        try:
            res, err = fn(context, *a)
        except Exception as ex:                       # surface the reason in the panel instead of a stack trace
            res, err = None, [f'{type(ex).__name__}: {ex}']
        lines = res or err
        context.scene.w1m_raport = ' | '.join(lines)[:1000]
        self.report({'ERROR' if err else 'INFO'}, '; '.join(lines)[:400])
        return {'CANCELLED'} if err else {'FINISHED'}


class W1M_OT_road_points(_Op):
    bl_idname = 'w1m.droga_punkty'
    bl_label = 'Nowa droga'
    bl_description = ('Droga z punktów w wybranym stylu: pierwszy punkt przy kursorze 3D, '
                      'Ctrl + prawy klik dodaje następne, z zaznaczonego punktu wychodzi rozwidlenie')

    def execute(self, context):
        return self.report_run(context, new_point_road)


class W1M_OT_zone(_Op):
    bl_idname = 'w1m.strefa_nowa'
    bl_label = 'Nowa strefa'
    bl_description = ('Obwód strefy z punktów: pierwszy przy kursorze 3D, Ctrl + prawy klik dodaje następne, '
                      'Tab kończy. Zamknięta = bez nawigacji (Geralt tam nie wejdzie), teren uproszczony; '
                      'otwarta = wycina miejsce do chodzenia w zamkniętej')
    rodzaj: StringProperty(default='zamknieta')

    def execute(self, context):
        return self.report_run(context, new_zone, self.rodzaj)


class W1M_OT_zones_count(_Op):
    bl_idname = 'w1m.strefy_przelicz'
    bl_label = 'Przelicz'
    bl_description = 'Licznik walkmesha i podgląd stref od nowa (np. po rzeźbieniu terenu)'

    def execute(self, context):
        def fn(ctx):
            zones_ensure(ctx)
            return zones_refresh(ctx, rebuild_material=True)
        return self.report_run(context, fn)


class W1M_OT_road_style(_Op):
    bl_idname = 'w1m.droga_styl'
    bl_label = 'Ustaw styl i szerokość zaznaczonej'
    bl_description = 'Zaznaczona droga dostaje styl i szerokość wybrane wyżej'

    def execute(self, context):
        return self.report_run(context, set_road_style)


class W1M_OT_road_tex(_Op):
    bl_idname = 'w1m.droga_tekstura'
    bl_label = 'Tekstura drogi'
    bl_description = 'Środek albo brzeg zaznaczonej drogi'
    czesc: StringProperty(default='srodek')
    tekstura: StringProperty(default='')
    menu: BoolProperty(default=False)

    def execute(self, context):
        if self.menu:                              # pick a ground texture from the menu with miniatures
            context.scene.w1m_droga_cel = self.czesc
            bpy.ops.wm.call_menu(name='W1M_MT_podloze_dodaj')
            return {'FINISHED'}
        return self.report_run(context, set_road_texture, self.czesc, self.tekstura)


class W1M_OT_curves_to_points(_Op):
    bl_idname = 'w1m.krzywe_na_punkty'
    bl_label = 'Zamień stare krzywe na drogi z punktów'

    def execute(self, context):
        return self.report_run(context, curves_to_point_roads)


class W1M_OT_road(_Op):
    bl_idname = 'w1m.droga_nowa'
    bl_label = 'Nowa droga'
    bl_description = 'Krzywa drogi przy kursorze 3D (3 punkty); edytuj punkty z góry, E przedłuża'
    typ: StringProperty(default='droga')

    def execute(self, context):
        return self.report_run(context, new_road, self.typ)


class W1M_OT_roads_load(_Op):
    bl_idname = 'w1m.drogi_wczytaj'
    bl_label = 'Wczytaj drogi z pliku mapy'
    bl_description = 'Zamienia drogi zapisane w pliku mapy (DROGI) na krzywe do edycji'

    def execute(self, context):
        return self.report_run(context, roads_from_config)


class W1M_OT_roads_join(_Op):
    bl_idname = 'w1m.drogi_polacz'
    bl_label = 'Połącz drogi'
    bl_description = ('Zaznaczone drogi stają się jednym elementem (bez migania na skrzyżowaniu); '
                      'aktywna droga = główna (jej rodzaj i szerokość)')

    def execute(self, context):
        return self.report_run(context, join_roads)


class W1M_OT_road_split(_Op):
    bl_idname = 'w1m.droga_rozlacz'
    bl_label = 'Rozłącz drogę'
    bl_description = 'Połączona droga z powrotem na osobne drogi (każda linia osobno)'

    def execute(self, context):
        return self.report_run(context, split_road)


class W1M_OT_road_width(_Op):
    bl_idname = 'w1m.droga_szer'
    bl_label = 'Ustaw szerokość'

    def execute(self, context):
        def fn(ctx):
            name, ts, cpath, out, terrain, half = _ctx(ctx)
            k = 0
            for ob in ctx.selected_objects:
                if ob.get('w1_typ'):
                    ob['w1_typ'] = ctx.scene.w1m_droga_typ
                    ob['w1_szer'] = ctx.scene.w1m_droga_szer
                    _road_setup(ob, terrain)
                    k += 1
            return ([f'{k} dróg: {ctx.scene.w1m_droga_typ}, {ctx.scene.w1m_droga_szer:g} m'], []) if k else \
                (None, ['zaznacz krzywą drogi'])
        return self.report_run(context, fn)


class W1M_OT_base(_Op):
    bl_idname = 'w1m.baza'
    bl_label = 'Zbuduj scenę „W1 baza”'
    bl_description = 'Osobna scena z wszystkimi zestawami trawy (prawdziwe modele) i gatunkami drzew z gry'

    def execute(self, context):
        return self.report_run(context, build_base)


class W1M_OT_grass_add(_Op):
    bl_idname = 'w1m.trawa_dodaj'
    bl_label = 'Dodaj albo maluj zestaw'
    bl_description = 'Nowy zestaw: dodaje go do mapy i od razu włącza malowanie. Zestaw, który już jest: włącza jego malowanie'
    zestaw: StringProperty()

    def execute(self, context):
        return self.report_run(context, add_layer, self.zestaw, context.scene.w1m_nowa_wszedzie)


class W1M_MT_grass_add(bpy.types.Menu):
    bl_idname = 'W1M_MT_trawa_dodaj'
    bl_label = 'Dodaj trawę lub zboże'

    def draw(self, context):
        cat = trawa.catalog()
        try:
            have = {l['zestaw'] for l in _layers(_ctx(context)[4])}
        except Exception:
            have = set()
        row = self.layout.row()
        for title, icon, sets in GROUPS:
            col = row.column()
            col.label(text=title, icon=icon)
            col.separator()
            for z in sets:
                t = cat.get(z)
                if not t:
                    continue
                txt = f'{t["opis"]} ({t["wysokosc"]:.1f} m)' + ('  — jest, maluj' if z in have else '')
                col.operator('w1m.trawa_dodaj', text=txt, icon='CHECKMARK' if z in have else 'ADD').zestaw = z


class W1M_OT_grass_game(_Op):
    bl_idname = 'w1m.trawa_z_gry'
    bl_label = 'Dodaj trawy jak w mapie gry'
    bl_description = 'Wszystkie zestawy trawy wybranej oficjalnej mapy, każdy na całym terenie'

    def execute(self, context):
        return self.report_run(context, layers_from_game, context.scene.w1m_trawa_gra)


class W1M_OT_grass_paint(_Op):
    bl_idname = 'w1m.trawa_maluj'
    bl_label = 'Maluj'
    zestaw: StringProperty()

    def execute(self, context):
        return self.report_run(context, paint_layer, self.zestaw)


class W1M_OT_grass_remove(_Op):
    bl_idname = 'w1m.trawa_usun'
    bl_label = 'Usunąć ten zestaw z mapy?'
    bl_description = 'Usuń ten zestaw z mapy (maska zostaje na dysku — dodany ponownie wróci z malowaniem)'
    zestaw: StringProperty()

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        return self.report_run(context, remove_layer, self.zestaw)


class W1M_OT_grass_density(_Op):
    bl_idname = 'w1m.trawa_gestosc'
    bl_label = 'Gęstość'
    zestaw: StringProperty()
    gestosc: FloatProperty(name='Gęstość (kępy na m²)', min=0.0, max=8.0, default=1.0)

    def invoke(self, context, event):
        name, ts, cpath, out, terrain, half = _ctx(context)
        self.gestosc = next((l['gestosc'] for l in _layers(terrain) if l['zestaw'] == self.zestaw), 1.0)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        def fn(ctx):
            name, ts, cpath, out, terrain, half = _ctx(ctx)
            ls = _layers(terrain)
            for l in ls:
                if l['zestaw'] == self.zestaw:
                    l['gestosc'] = round(self.gestosc, 3)
            _set_layers(terrain, ls)
            _grass_preview(ctx, terrain, ts, half)
            return [f'{self.zestaw}: gęstość {self.gestosc:.2f}'], []
        return self.report_run(context, fn)


class W1M_OT_grass_3d(_Op):
    bl_idname = 'w1m.trawa_3d'
    bl_label = 'Odśwież podgląd 3D trawy'

    def execute(self, context):
        def fn(ctx):
            name, ts, cpath, out, terrain, half = _ctx(ctx)
            if ctx.object and ctx.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            _grass_preview(ctx, terrain, ts, half)
            return ['podgląd 3D ' + ('włączony' if ctx.scene.w1m_trawa_3d else 'wyłączony')], []
        return self.report_run(context, fn)


class W1M_OT_grass_color(_Op):
    bl_idname = 'w1m.trawa_kolor'
    bl_label = 'Pędzel'
    bialy: BoolProperty(default=True)

    def execute(self, context):
        return self.report_run(context, lambda c: paint_color(c, self.bialy))


class W1M_OT_grass_fill(_Op):
    bl_idname = 'w1m.trawa_wypelnij'
    bl_label = 'Wypełnić całą maskę?'
    wartosc: FloatProperty(default=1.0)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        return self.report_run(context, fill_mask, self.wartosc)


class W1M_OT_grass_stop(_Op):
    bl_idname = 'w1m.trawa_koniec'
    bl_label = 'Zakończ malowanie'
    bl_description = 'Wraca do trybu obiektu, zapisuje maski i odświeża podgląd 3D'

    def execute(self, context):
        return self.report_run(context, stop_paint)


class W1M_OT_grass_eye(_Op):
    bl_idname = 'w1m.trawa_pokaz'
    bl_label = ''
    bl_description = 'Pokaż / schowaj ten zestaw w podglądzie 3D (w grze nic się nie zmienia)'
    zestaw: StringProperty()

    def execute(self, context):
        return self.report_run(context, toggle_layer, self.zestaw)


class W1M_OT_ground_add(_Op):
    bl_idname = 'w1m.podloze_dodaj'
    bl_label = 'Dodaj albo maluj podłoże'
    bl_description = 'Nowe podłoże: dodaje je do mapy i od razu włącza malowanie. Podłoże, które już jest: włącza jego malowanie'
    tekstura: StringProperty()

    def execute(self, context):
        cel = context.scene.w1m_droga_cel
        if cel:
            context.scene.w1m_droga_cel = ''
            return self.report_run(context, set_road_texture, cel, self.tekstura)
        old = context.scene.w1m_podloze_zamien
        if old:
            context.scene.w1m_podloze_zamien = ''
            return self.report_run(context, replace_ground, old, self.tekstura)
        return self.report_run(context, add_ground, self.tekstura)


class W1M_OT_ground_replace(_Op):
    bl_idname = 'w1m.podloze_zamien'
    bl_label = 'Zmień teksturę'
    bl_description = 'Wybierz inną teksturę dla tej warstwy — namalowany kształt zostaje'
    tekstura: StringProperty()

    def execute(self, context):
        context.scene.w1m_podloze_zamien = self.tekstura
        bpy.ops.wm.call_menu(name='W1M_MT_podloze_dodaj')
        return {'FINISHED'}


def _ground_group_draw(self, context):
    try:
        have = {l['tekstura'] for l in _ground_layers(_ctx(context)[4])}
    except Exception:
        have = set()
    flow = self.layout.grid_flow(columns=4, even_columns=True)
    cat = podloze.catalog()
    order = [k for k in podloze.POLECANE if k in cat] + [k for k in cat if k not in podloze.POLECANE]
    order.sort(key=lambda k: bool(cat[k].get('paski')))
    for k in order:
        v = cat[k]
        if v['grupa'] != self.grupa:
            continue
        b = flow.column(align=True)
        b.template_icon(icon_value=ground_icon(k), scale=4.0)
        b.operator('w1m.podloze_dodaj', text=v['nazwa'] + ('  (jest)' if k in have else ''),
                   depress=k in have).tekstura = k


# one submenu per group (thumbnails + names)
GROUND_MENUS = [type(f'W1M_MT_podloze_{g[0]}', (bpy.types.Menu,),
                     {'bl_idname': f'W1M_MT_podloze_{g[0]}', 'bl_label': g[1], 'grupa': g[0], 'draw': _ground_group_draw})
                for g in podloze.GRUPY]


class W1M_MT_ground_add(bpy.types.Menu):
    bl_idname = 'W1M_MT_podloze_dodaj'
    bl_label = 'Dodaj podłoże'

    def draw(self, context):
        col = self.layout.column()
        zam = context.scene.w1m_podloze_zamien
        cel = context.scene.w1m_droga_cel
        if cel:
            col.label(text=('Środek' if cel == 'srodek' else 'Brzeg') + ' drogi: wybierz teksturę', icon='CURVE_PATH')
        elif zam:
            col.label(text=f'Zamiana: {_ground_name(zam)} -> wybierz nową teksturę', icon='FILE_REFRESH')
        else:
            col.label(text='Polecane do dróg: klepisko, ziemia (bez wzoru)', icon='INFO')
        for g in podloze.GRUPY:
            col.menu(f'W1M_MT_podloze_{g[0]}', text=g[1], icon=g[2])


class W1M_OT_ground_paint(_Op):
    bl_idname = 'w1m.podloze_maluj'
    bl_label = 'Maluj'
    tekstura: StringProperty()

    def execute(self, context):
        return self.report_run(context, paint_ground, self.tekstura)


class W1M_OT_ground_remove(_Op):
    bl_idname = 'w1m.podloze_usun'
    bl_label = 'Usunąć to podłoże z mapy?'
    bl_description = 'Usuń to podłoże z mapy (maska zostaje na dysku — dodane ponownie wróci z malowaniem)'
    tekstura: StringProperty()

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        return self.report_run(context, remove_ground, self.tekstura)


class W1M_OT_ground_move(_Op):
    bl_idname = 'w1m.podloze_przesun'
    bl_label = ''
    bl_description = 'Wyżej = przykrywa podłoża niżej na liście'
    tekstura: StringProperty()
    krok: IntProperty(default=1)

    def execute(self, context):
        return self.report_run(context, move_ground, self.tekstura, self.krok)


class W1M_OT_ground_eye(_Op):
    bl_idname = 'w1m.podloze_pokaz'
    bl_label = ''
    bl_description = 'Pokaż / schowaj to podłoże w podglądzie (w grze nic się nie zmienia)'
    tekstura: StringProperty()

    def execute(self, context):
        return self.report_run(context, toggle_ground, self.tekstura)


class W1M_OT_ground_scale(_Op):
    bl_idname = 'w1m.podloze_skala'
    bl_label = 'Skala tekstury'
    bl_description = 'Co ile metrów powtarza się tekstura (większa = większe kamienie / grudy)'
    tekstura: StringProperty()
    skala: FloatProperty(name='Powtórzenie co (m)', min=0.5, max=30.0, default=4.0)

    def invoke(self, context, event):
        name, ts, cpath, out, terrain, half = _ctx(context)
        self.skala = next((l.get('skala', 4.0) for l in _ground_layers(terrain) if l['tekstura'] == self.tekstura), 4.0)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        return self.report_run(context, scale_ground, self.tekstura, self.skala)


class W1M_OT_roads_to_ground(_Op):
    bl_idname = 'w1m.drogi_na_podloze'
    bl_label = 'Zamienić krzywe dróg na malowane podłoże?'
    bl_description = ('Drogi z krzywych stają się namalowanym podłożem (droga: klepisko, ścieżka: ziemia), '
                      'które dalej poprawiasz pędzlem. Krzywe zostają i dalej wyrównują teren pod drogą')

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        return self.report_run(context, roads_to_ground, 'trn_klepisko_02', 'trn_ziemia_02')


class W1M_OT_tree_layer_add(_Op):
    bl_idname = 'w1m.drzewa_dodaj'
    bl_label = 'Dodaj albo maluj warstwę drzew'
    bl_description = 'Nowa warstwa: dodaje ją do mapy i od razu włącza malowanie. Warstwa, która już jest: włącza malowanie'
    warstwa: StringProperty()

    def execute(self, context):
        lid = self.warstwa or context.scene.w1m_gatunek
        return self.report_run(context, add_tree_layer, lid, context.scene.w1m_nowa_wszedzie)


class W1M_MT_tree_add(bpy.types.Menu):
    bl_idname = 'W1M_MT_drzewa_dodaj'
    bl_label = 'Dodaj drzewa'

    def draw(self, context):
        cat = tree_catalog()
        try:
            have = {l['id'] for l in _tree_layers(_ctx(context)[4])}
        except Exception:
            have = set()
        fams = {}
        for t in cat.values():
            fams.setdefault(t['rodzina'], t)
        row = self.layout.row()
        for title, icon, shape in TREE_SHAPES:
            col = row.column()
            col.label(text=title, icon=icon)
            col.separator()
            for fam, t in sorted(fams.items()):
                if t['ksztalt'] != shape:
                    continue
                lid = f'rodzina:{fam}'
                n = sum(1 for x in cat.values() if x['rodzina'] == fam)
                txt = f'{t["nazwa"]} ({n} gat., ok. {t["rozmiar"]:.0f} m)' + ('  — jest, maluj' if lid in have else '')
                col.operator('w1m.drzewa_dodaj', text=txt, icon='CHECKMARK' if lid in have else 'ADD').warstwa = lid


class W1M_OT_tree_layer_paint(_Op):
    bl_idname = 'w1m.drzewa_maluj'
    bl_label = 'Maluj'
    warstwa: StringProperty()

    def execute(self, context):
        return self.report_run(context, paint_tree_layer, self.warstwa)


class W1M_OT_tree_layer_remove(_Op):
    bl_idname = 'w1m.drzewa_usun'
    bl_label = 'Usunąć tę warstwę drzew z mapy?'
    bl_description = 'Usuń warstwę (maska zostaje na dysku — dodana ponownie wróci z malowaniem)'
    warstwa: StringProperty()

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        return self.report_run(context, remove_tree_layer, self.warstwa)


class W1M_OT_tree_layer_spacing(_Op):
    bl_idname = 'w1m.drzewa_odstep'
    bl_label = 'Odstęp'
    warstwa: StringProperty()
    odstep: FloatProperty(name='Odstęp między drzewami (m)', min=1.0, max=40.0, default=6.0)

    def invoke(self, context, event):
        name, ts, cpath, out, terrain, half = _ctx(context)
        self.odstep = next((l['odstep'] for l in _tree_layers(terrain) if l['id'] == self.warstwa), 6.0)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        def fn(ctx):
            name, ts, cpath, out, terrain, half = _ctx(ctx)
            ls = _tree_layers(terrain)
            for l in ls:
                if l['id'] == self.warstwa:
                    l['odstep'] = round(self.odstep, 1)
            _set_tree_layers(terrain, ls)
            _tree_preview(ctx, terrain, ts, half)
            return [f'{_tree_layer_name(self.warstwa)}: odstęp {self.odstep:.1f} m'], []
        return self.report_run(context, fn)


class W1M_OT_tree_layer_eye(_Op):
    bl_idname = 'w1m.drzewa_pokaz'
    bl_label = ''
    bl_description = 'Pokaż / schowaj tę warstwę w podglądzie 3D (w grze nic się nie zmienia)'
    warstwa: StringProperty()

    def execute(self, context):
        return self.report_run(context, toggle_tree_layer, self.warstwa)


class W1M_OT_tree_3d(_Op):
    bl_idname = 'w1m.drzewa_3d'
    bl_label = 'Odśwież podgląd 3D drzew'

    def execute(self, context):
        def fn(ctx):
            name, ts, cpath, out, terrain, half = _ctx(ctx)
            if ctx.object and ctx.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            _tree_preview(ctx, terrain, ts, half)
            n = len(painted_trees(terrain, ts, half, only_shown=True)) if ctx.scene.w1m_drzewa_3d else 0
            return ['podgląd 3D drzew ' + (f'włączony: {n} drzew' if ctx.scene.w1m_drzewa_3d else 'wyłączony')], []
        return self.report_run(context, fn)


class W1M_OT_game_object(_Op):
    bl_idname = 'w1m.obiekt_z_gry'
    bl_label = 'Zrób obiekt gry z zaznaczonego'
    bl_description = ('Zaznaczone części wczytanego obszaru gry (np. budynek) -> obiekt do postawienia na naszej mapie, '
                      'z teksturami z gry; pojawia się w scenie mapy przy kursorze 3D')
    nazwa: StringProperty(name='Nazwa obiektu', default='budynek')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        return self.report_run(context, game_object, self.nazwa)


class W1M_OT_terrain_fix(_Op):
    bl_idname = 'w1m.teren_na_miejsce'
    bl_label = 'Przywróć teren na miejsce'
    bl_description = ('Teren przesunięty / przeskalowany w Blenderze: wraca na (1500, 1500, 0), skala 1; maski trawy '
                      'i drzew przeniesione tak, żeby malowanie zostało przy drogach')

    def execute(self, context):
        return self.report_run(context, fix_terrain)


class W1M_OT_tree(_Op):
    bl_idname = 'w1m.drzewo'
    bl_label = 'Postaw przy kursorze'

    def execute(self, context):
        return self.report_run(context, place_tree, context.scene.w1m_gatunek)


# ---- single trees with the mouse: planting by clicks, moving over the terrain ----------------------------------
_TREE_MODE = ['']                  # what the panel shows while one of the two mouse modes runs


def _view_ray(context, event):
    """mouse -> (origin, direction) in the 3D view's main region, or None when the mouse is over the sidebar,
    toolbar, header or outside (then the click belongs to Blender, e.g. the panel's buttons)"""
    from bpy_extras import view3d_utils
    area = context.area
    win = next((r for r in area.regions if r.type == 'WINDOW'), None)
    if win is None:
        return None
    mx, my = event.mouse_x, event.mouse_y
    if not (win.x <= mx < win.x + win.width and win.y <= my < win.y + win.height):
        return None
    for r in area.regions:                             # sidebar / toolbar drawn over the view
        if r.type in ('UI', 'TOOLS', 'HEADER', 'TOOL_HEADER') and r.width > 1 and r.height > 1 \
                and r.x <= mx < r.x + r.width and r.y <= my < r.y + r.height:
            return None
    rv3d = area.spaces.active.region_3d
    co = (mx - win.x, my - win.y)
    return view3d_utils.region_2d_to_origin_3d(win, rv3d, co), view3d_utils.region_2d_to_vector_3d(win, rv3d, co)


def _terrain_box(terrain):
    co = np.zeros(len(terrain.data.vertices) * 3, np.float32)
    terrain.data.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) + np.array(terrain.location)
    return co.min(0) - 1.0, co.max(0) + 1.0


def _ray_ground(ray, gz, box):
    """first point where the mouse ray meets the terrain (the same bilinear ground the trees stand on) or None"""
    o, d = np.array(ray[0], float), np.array(ray[1], float)
    t0, t1 = 0.0, 1e7
    for i in range(3):
        if abs(d[i]) < 1e-12:
            if not box[0][i] <= o[i] <= box[1][i]:
                return None
            continue
        a, b = (box[0][i] - o[i]) / d[i], (box[1][i] - o[i]) / d[i]
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    if t0 > t1:
        return None
    n = int(np.clip(np.hypot(d[0], d[1]) * (t1 - t0) / 0.25, 2, 40000))
    t = np.linspace(t0, t1, n)
    P = o + t[:, None] * d
    below = np.flatnonzero(P[:, 2] - gz(P[:, 0], P[:, 1]) <= 0)
    if not len(below):
        return None
    k = below[0]
    if k == 0:
        return P[0]
    lo, hi = t[k - 1], t[k]
    for _ in range(25):
        mid = (lo + hi) / 2
        p = o + mid * d
        lo, hi = (lo, mid) if p[2] - gz(p[0], p[1]) <= 0 else (mid, hi)
    return o + hi * d


def _drzew(k):
    """1 drzewo, 2 drzewa, 5 drzew"""
    if k == 1:
        return '1 drzewo'
    return f'{k} drzewa' if k % 10 in (2, 3, 4) and k % 100 not in (12, 13, 14) else f'{k} drzew'


def _nearest_tree(context, x, y, reach=3.0):
    best, bd = None, reach
    for ob in context.scene.objects:
        if ob.get('w1_drzewo') and ob.type == 'MESH' and ob.visible_get():
            dd = math.hypot(ob.location.x - x, ob.location.y - y)
            if dd < bd:
                best, bd = ob, dd
    return best


class _TreeMouse(bpy.types.Operator):
    """common part of the two mouse modes: terrain, ray to the ground, header text, ending with Esc / right click"""
    bl_options = {'REGISTER'}
    _header = ''

    def _start(self, context):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'ERROR'}, 'kliknij przycisk w panelu Wiedźmin w widoku 3D')
            return False
        name, self.ts, cpath, out, self.terrain, half = _ctx(context)
        if self.terrain is None:
            self.report({'ERROR'}, 'najpierw „Wczytaj mapę” (sekcja 4)')
            return False
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        self.gz = _ground(self.terrain)
        self.box = _terrain_box(self.terrain)
        context.window_manager.modal_handler_add(self)
        return True

    def _ground_at(self, context, event):
        ray = _view_ray(context, event)
        return None if ray is None else _ray_ground(ray, self.gz, self.box)

    def _header_set(self, context, text):
        _TREE_MODE[0] = text
        context.area.header_text_set(text)
        for a in context.screen.areas:
            if a.type == 'VIEW_3D':
                for r in a.regions:
                    if r.type == 'UI':
                        r.tag_redraw()

    def _end(self, context):
        _TREE_MODE[0] = ''
        context.area.header_text_set(None)
        for a in context.screen.areas:
            a.tag_redraw()
        return {'FINISHED'}


class W1M_OT_tree_plant(_TreeMouse):
    bl_idname = 'w1m.drzewa_sadz'
    bl_label = 'Sadź drzewa kliknięciem'
    bl_description = ('Każdy lewy klik na terenie sadzi tam drzewo wybranego gatunku (albo losowe z rodziny, gdy '
                      'zaznaczone „losowo z całej rodziny”); Ctrl + lewy klik usuwa drzewo najbliżej kliknięcia; '
                      'Esc albo prawy klik kończy')

    def invoke(self, context, event):
        if not self._start(context):
            return {'CANCELLED'}
        s = context.scene
        self.pool = ([t for t, c in tree_catalog().items() if c['rodzina'] == s.w1m_rodzina]
                     if s.w1m_las_rodzina else [s.w1m_gatunek])
        self.made = 0
        what = f'losowo z rodziny {s.w1m_rodzina}' if s.w1m_las_rodzina else s.w1m_gatunek
        self._header_set(context, f'SADZENIE ({what}): lewy klik na terenie = drzewo, Ctrl + lewy klik = usuń '
                                  f'najbliższe, Esc / prawy klik = koniec')
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self.report({'INFO'}, f'posadzono: {_drzew(self.made)}')
            context.scene.w1m_raport = f'sadzenie: posadzono {_drzew(self.made)} (G albo „Przesuń drzewo” przesuwa)'
            return self._end(context)
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            p = self._ground_at(context, event)
            if p is None:
                return {'PASS_THROUGH'}                # a button of the panel, the toolbar...
            if event.ctrl:
                ob = _nearest_tree(context, p[0], p[1])
                if ob is not None:
                    bpy.data.objects.remove(ob)
                    bpy.ops.ed.undo_push(message='Usuń drzewo')
                return {'RUNNING_MODAL'}
            spt = random.choice(self.pool)
            ob = _tree_obj(_map_coll(self.ts, 'drzewa'), spt, float(p[0]), float(p[1]), self.gz,
                           random.uniform(0, 6.283))
            for o in context.selected_objects:
                o.select_set(False)
            ob.select_set(True)
            context.view_layer.objects.active = ob
            self.made += 1
            bpy.ops.ed.undo_push(message='Posadź drzewo')
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}                        # orbiting, zooming, panning, other keys: as usual


class W1M_OT_tree_move(_TreeMouse):
    bl_idname = 'w1m.drzewo_przesun'
    bl_label = 'Przesuń drzewo'
    bl_description = ('Kliknij drzewo (pień, koronę albo ziemię tuż przy nim) — jedzie za myszką po terenie i samo '
                      'staje na ziemi; lewy klik odstawia, Ctrl + kółko myszy obraca, Delete usuwa, Esc / prawy '
                      'klik cofa przesuwanie albo kończy')

    def invoke(self, context, event):
        if not self._start(context):
            return {'CANCELLED'}
        self.tree, self.moved = None, 0
        ob = context.object
        if ob is not None and ob.get('w1_drzewo') and ob.select_get():
            self._pick(context, ob, None)              # a tree already selected: it moves straight away
        else:
            self._header_set(context, 'PRZESUWANIE: kliknij drzewo do przesunięcia, Esc / prawy klik = koniec')
        return {'RUNNING_MODAL'}

    def _pick(self, context, ob, p):
        self.tree = ob
        self.orig = (tuple(ob.location), ob.rotation_euler.z)
        near = p is not None and math.hypot(ob.location.x - p[0], ob.location.y - p[1]) < 3.0
        self.offset = (ob.location.x - p[0], ob.location.y - p[1]) if near else None   # crown hit: the tree jumps
                                                                                        # under the mouse
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        self._header_set(context, f'PRZESUWANIE {ob["w1_drzewo"]}: rusz myszką, lewy klik = odstaw, Ctrl + kółko = '
                                  f'obrót, Delete = usuń, Esc / prawy klik = zostaw na starym miejscu')

    def _which(self, context, event):
        """the tree under the mouse: hit by the ray, else the nearest one to the ground point (3 m)"""
        ray = _view_ray(context, event)
        if ray is None:
            return None, None, False
        hit, loc, nrm, idx, ob, mat = context.scene.ray_cast(context.evaluated_depsgraph_get(), ray[0], ray[1])
        p = _ray_ground(ray, self.gz, self.box)
        ob = ob.original if hit and ob is not None else None
        if ob is not None and ob.get('w1_drzewo'):
            return ob, p, True
        painted = ob is not None and ob.name.endswith('drzewa malowane (podgląd 3D)')
        return (_nearest_tree(context, p[0], p[1]) if p is not None else None), p, painted

    def modal(self, context, event):
        t = self.tree
        if t is not None and event.type == 'Z' and event.ctrl:
            return {'RUNNING_MODAL'}                   # no undo while a tree is held (it would vanish under us)
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            if t is not None:                          # cancel this move, keep the mode
                t.location = self.orig[0]
                t.rotation_euler.z = self.orig[1]
                self.tree = None
                self._header_set(context, 'PRZESUWANIE: kliknij drzewo do przesunięcia, Esc / prawy klik = koniec')
                return {'RUNNING_MODAL'}
            context.scene.w1m_raport = f'przesuwanie: przesunięto {_drzew(self.moved)}'
            return self._end(context)
        if t is None:
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                ob, p, painted = self._which(context, event)
                if ob is None and p is None:
                    return {'PASS_THROUGH'}
                if ob is None:
                    self.report({'WARNING'}, 'to drzewo z malowanej warstwy — tę zmieniasz pędzlem (Maluj / Usuwaj); '
                                'pojedynczo przesuwa się drzewa posadzone kliknięciem, przy kursorze albo „Rozsiej”'
                                if painted else 'tu nie ma drzewa — kliknij pień albo koronę')
                    return {'RUNNING_MODAL'}
                self._pick(context, ob, p)
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            p = self._ground_at(context, event)
            if p is not None:
                if self.offset is None:                # picked from the selection: grab it where the mouse is
                    self.offset = (0.0, 0.0)
                x, y = float(p[0] + self.offset[0]), float(p[1] + self.offset[1])
                t.location = (x, y, _tree_z(self.gz, str(t['w1_drzewo']), x, y))
            return {'RUNNING_MODAL'}
        if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'} and event.ctrl:
            t.rotation_euler.z += math.radians(10 if event.type == 'WHEELUPMOUSE' else -10)
            return {'RUNNING_MODAL'}
        if event.type in {'DEL', 'X'} and event.value == 'PRESS':
            bpy.data.objects.remove(t)
            self.tree = None
            bpy.ops.ed.undo_push(message='Usuń drzewo')
            self._header_set(context, 'PRZESUWANIE: kliknij drzewo do przesunięcia, Esc / prawy klik = koniec')
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            if _view_ray(context, event) is None:
                return {'PASS_THROUGH'}
            self.tree = None
            self.moved += 1
            bpy.ops.ed.undo_push(message='Przesuń drzewo')
            self._header_set(context, 'PRZESUWANIE: odstawione. Kliknij następne drzewo, Esc / prawy klik = koniec')
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


class W1M_OT_forest(_Op):
    bl_idname = 'w1m.las'
    bl_label = 'Rozsiej wokół kursora'
    bl_description = 'Drzewa w kole wokół kursora 3D, nie na drogach; cała rodzina albo tylko wybrany gatunek'

    def execute(self, context):
        s = context.scene
        return self.report_run(context, scatter, s.w1m_gatunek, s.w1m_rodzina if s.w1m_las_rodzina else None,
                               s.w1m_las_ile, s.w1m_las_promien, s.w1m_las_odstep)


class W1M_OT_trees_load(_Op):
    bl_idname = 'w1m.drzewa_wczytaj'
    bl_label = 'Wczytaj drzewa z pliku mapy'
    bl_description = 'Zamienia drzewa zapisane w pliku mapy (DRZEWA) na drzewa w scenie do edycji'

    def execute(self, context):
        return self.report_run(context, trees_from_config)


class W1M_OT_snap(_Op):
    bl_idname = 'w1m.drzewa_na_ziemie'
    bl_label = 'Postaw drzewa na ziemi'

    def execute(self, context):
        return self.report_run(context, snap_trees)


class W1M_OT_save(_Op):
    bl_idname = 'w1m.zapisz'
    bl_label = 'Zapisz do pliku mapy'
    bl_description = 'Drogi, maski trawy (PNG) i drzewa -> mapy\\<mapa>.json; potem „Przebuduj mapę” i „Wstaw mapę”'

    def execute(self, context):
        return self.report_run(context, lambda c: (save_to_config(c), []))


class W1M_PT_panel(bpy.types.Panel):
    bl_label = 'Wiedźmin 1 — drogi, trawa, drzewa'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'

    def draw(self, context):
        s = context.scene
        col = self.layout.column()
        col.label(text=f'Mapa: {s.w1_mapa} (pole „Mapa” w sekcji 4)')
        try:
            _t = _ctx(context)[4]
        except Exception:
            _t = None
        if _t is not None and terrain_moved(_t):
            wb_ = col.box()
            wb_.alert = True
            wb_.label(text='Teren jest przesunięty / przeskalowany!', icon='ERROR')
            wb_.label(text='W grze trawa i drzewa rozjadą się z drogami.')
            wb_.operator('w1m.teren_na_miejsce', icon='ORIENTATION_GLOBAL')
        col.operator('w1m.baza', icon='ASSET_MANAGER')
        box = col.box()
        box.label(text='Drogi', icon='CURVE_PATH')
        row = box.row(align=True)
        row.prop(s, 'w1m_droga_styl', text='')
        row.prop(s, 'w1m_droga_szer', text='m')
        r = box.row()
        r.scale_y = 1.3
        r.operator('w1m.droga_punkty', icon='ADD')
        ob = context.object
        if ob is not None and _is_point_road(ob):
            brzeg, srodek = _road_tex(ob)
            tb = box.box()
            tb.label(text=f'Zaznaczona: {ob.name}', icon='CURVE_PATH')
            r = tb.row(align=True)
            r.label(text='Środek:', icon_value=ground_icon(srodek) if srodek else 0)
            op = r.operator('w1m.droga_tekstura', text=_tex_label(srodek))
            op.czesc, op.menu = 'srodek', True
            op = r.operator('w1m.droga_tekstura', text='', icon='X')
            op.czesc, op.tekstura = 'srodek', ''
            tb.label(text=f'Brzeg: {_tex_label(brzeg)}', icon_value=ground_icon(brzeg) if brzeg and brzeg not in ('droga', 'sciezka') else 0)
            r = tb.row(align=True)
            for t, lab in (('droga', 'Pas drogi'), ('sciezka', 'Pas ścieżki')):
                op = r.operator('w1m.droga_tekstura', text=lab, depress=brzeg == t)
                op.czesc, op.tekstura = 'brzeg', t
            op = r.operator('w1m.droga_tekstura', text='Tekstura…')
            op.czesc, op.menu = 'brzeg', True
            op = r.operator('w1m.droga_tekstura', text='Brak', depress=not brzeg)
            op.czesc, op.tekstura = 'brzeg', ''
        if ob is not None and _is_point_road(ob) and ob.mode == 'EDIT':
            hb = box.box()
            hb.label(text=f'Rysujesz: {ob.name}', icon='GREASEPENCIL')
            hb.label(text='Ctrl + prawy klik: następny punkt')
            hb.label(text='Rozwidlenie: zaznacz punkt, Ctrl + prawy klik')
            hb.label(text='G przesuń, X usuń, 7 = widok z góry')
            hb.label(text='Tab: koniec rysowania')
        box.operator('w1m.droga_styl', icon='BRUSH_DATA')
        box.operator('w1m.drogi_wczytaj', icon='IMPORT')
        try:
            _c = bpy.data.collections.get(f'W1 {_ctx(context)[1]} drogi')
            stare = any(o.type == 'CURVE' and o.get('w1_typ') for o in (_c.all_objects if _c else []))
        except Exception:
            stare = False
        if stare:
            box.operator('w1m.krzywe_na_punkty', icon='FILE_REFRESH')
        box = col.box()
        box.label(text='Strefy: gdzie można chodzić', icon='MOD_MASK')
        r = box.row(align=True)
        r.prop(s, 'w1m_strefy_drogi', text='Otwórz tylko przy drogach', toggle=True, icon='CURVE_PATH')
        r = box.row(align=True)
        r.active = s.w1m_strefy_drogi
        r.prop(s, 'w1m_strefy_pas', text='pas z każdej strony', slider=True)
        r = box.row(align=True)
        r.scale_y = 1.3
        r.operator('w1m.strefa_nowa', text='Nowa zamknięta', icon='COLORSET_01_VEC').rodzaj = 'zamknieta'
        r.operator('w1m.strefa_nowa', text='Nowa otwarta', icon='COLORSET_03_VEC').rodzaj = 'otwarta'
        if _is_zone(ob) and ob.mode == 'EDIT':
            hb = box.box()
            hb.label(text=f'Rysujesz: {ob.name}', icon='GREASEPENCIL')
            hb.label(text='Ctrl + prawy klik: następny punkt obwodu')
            hb.label(text='obwód sam się domyka (ostatni z pierwszym)')
            hb.label(text='G przesuń, X usuń, 7 = widok z góry')
            hb.label(text='Tab: koniec rysowania')
        box.prop(s, 'w1m_strefy_blad', text='Uproszczenie terenu za płotem', slider=True)
        try:
            est = json.loads(s.w1m_strefy_licznik) if s.w1m_strefy_licznik else None
        except ValueError:
            est = None
        r = box.row(align=True)
        if est:
            za_duzo = est['walkmesh'] > strefy.WALK_MAX
            lb = r.row()
            lb.alert = za_duzo
            lb.label(text=f'Walkmesh: ok. {est["walkmesh"]:,} / 131 000'.replace(',', ' '),
                     icon='COLORSET_01_VEC' if za_duzo else 'COLORSET_03_VEC')
        else:
            r.label(text='Walkmesh: nie policzony')
        r.operator('w1m.strefy_przelicz', text='', icon='FILE_REFRESH')
        if est:
            box.label(text=f'otwarte {100 * est["otwarte"]:.0f}% mapy'
                      + (f', trawa za płotem do ok. {est["zasieg"]:.0f} m' if est.get('zasieg') else ''))
            if est['walkmesh'] > strefy.WALK_MAX:
                box.label(text='Za dużo: zamknij więcej mapy (gra bez łatki się wywróci)', icon='ERROR')
        box = col.box()
        box.label(text='Podłoże: drogi, błoto, bruk… (pędzlem)', icon='BRUSH_DATA')
        row = box.row(align=True)
        row.scale_y = 1.3
        row.menu('W1M_MT_podloze_dodaj', text='Dodaj podłoże…', icon='ADD')
        try:
            _gt = _ctx(context)[4]
        except Exception:
            _gt = None
        now_g = painting_ground(context)
        if _gt is not None:
            gls = _ground_layers(_gt)
            if not gls:
                box.label(text='Na mapie nie ma jeszcze malowanego podłoża.', icon='INFO')
            for i, l in enumerate(reversed(gls)):          # top of the list = on top in the game
                t = l['tekstura']
                lb = box.column(align=True)
                lb.alert = t == now_g
                r = lb.row(align=True)
                r.label(text=_ground_name(t), icon_value=ground_icon(t))
                r.operator('w1m.podloze_przesun', text='', icon='TRIA_UP').tekstura = t
                op = r.operator('w1m.podloze_przesun', text='', icon='TRIA_DOWN')
                op.tekstura, op.krok = t, -1
                r = lb.row(align=True)
                r.operator('w1m.podloze_maluj', text='Maluj', icon='BRUSH_DATA', depress=t == now_g).tekstura = t
                r.operator('w1m.podloze_zamien', text='', icon='FILE_REFRESH').tekstura = t
                r.operator('w1m.podloze_skala', text=f'co {l.get("skala", 4):.1f} m').tekstura = t
                r.operator('w1m.podloze_pokaz', text='', icon='HIDE_OFF' if l.get('pokaz', True) else 'HIDE_ON').tekstura = t
                r.operator('w1m.podloze_usun', text='', icon='X').tekstura = t
        if now_g:
            pb = box.box()
            pb.label(text=f'Malujesz: {_ground_name(now_g)}', icon_value=ground_icon(now_g))
            ups = _ups(context)
            white = sum(ups.color) > 1.5
            r = pb.row(align=True)
            r.operator('w1m.trawa_kolor', text='Dodawaj', icon='ADD', depress=white).bialy = True
            r.operator('w1m.trawa_kolor', text='Usuwaj', icon='REMOVE', depress=not white).bialy = False
            r = pb.row(align=True)
            r.operator('w1m.trawa_wypelnij', text='Wypełnij całą').wartosc = 1.0
            r.operator('w1m.trawa_wypelnij', text='Wyczyść całą').wartosc = 0.0
            pb.label(text='F rozmiar pędzla, Shift+F siła (miękka krawędź)')
            r = pb.row()
            r.scale_y = 1.3
            r.operator('w1m.trawa_koniec', icon='CHECKMARK')
        box.prop(s, 'w1m_podloze_jakosc', text='Ostrość w grze')
        box = col.box()
        box.label(text='Trawa i zboża', icon='OUTLINER_OB_CURVES')
        row = box.row(align=True)
        row.scale_y = 1.3
        row.menu('W1M_MT_trawa_dodaj', text='Dodaj trawę lub zboże…', icon='ADD')
        box.prop(s, 'w1m_nowa_wszedzie', text='nowy zestaw od razu na całej mapie')
        try:
            name, ts, cpath, out, terrain, half = _ctx(context)
        except Exception:
            terrain = None
        now = painting(context)
        if terrain is not None:
            cat = trawa.catalog()
            ls = _layers(terrain)
            if not ls:
                box.label(text='Na mapie nie ma jeszcze trawy.', icon='INFO')
            for l in ls:
                z = l['zestaw']
                t = cat.get(z, {})
                lb = box.column(align=True)
                lb.alert = z == now
                lb.label(text=t.get('opis', z), icon='SEQ_HISTOGRAM' if z in trawa.ZBOZA else 'OUTLINER_OB_CURVES')
                r = lb.row(align=True)
                r.operator('w1m.trawa_maluj', text='Maluj', icon='BRUSH_DATA', depress=z == now).zestaw = z
                r.operator('w1m.trawa_gestosc', text=f'{l.get("gestosc", 1):.1f}/m²').zestaw = z
                r.operator('w1m.trawa_pokaz', text='', icon='HIDE_OFF' if l.get('pokaz', True) else 'HIDE_ON').zestaw = z
                r.operator('w1m.trawa_usun', text='', icon='X').zestaw = z
        if now:
            pb = box.box()
            pb.label(text=f'Malujesz: {trawa.catalog().get(now, {}).get("opis", now)}', icon='BRUSH_DATA')
            ups = _ups(context)
            white = sum(ups.color) > 1.5
            r = pb.row(align=True)
            r.operator('w1m.trawa_kolor', text='Dodawaj', icon='ADD', depress=white).bialy = True
            r.operator('w1m.trawa_kolor', text='Usuwaj', icon='REMOVE', depress=not white).bialy = False
            r = pb.row(align=True)
            r.operator('w1m.trawa_wypelnij', text='Wypełnij całą').wartosc = 1.0
            r.operator('w1m.trawa_wypelnij', text='Wyczyść całą').wartosc = 0.0
            pb.label(text='F rozmiar pędzla, Shift+F siła')
            r = pb.row()
            r.scale_y = 1.3
            r.operator('w1m.trawa_koniec', icon='CHECKMARK')
        row = box.row(align=True)
        row.prop(s, 'w1m_trawa_3d', text='Podgląd 3D')
        row.prop(s, 'w1m_trawa_gestosc', text='gęstość')
        if s.w1m_trawa_3d:
            box.operator('w1m.trawa_3d', icon='FILE_REFRESH')
        row = box.row(align=True)
        row.prop(s, 'w1m_trawa_gra', text='')
        row.operator('w1m.trawa_z_gry', text='Trawy jak w tej mapie gry')
        box = col.box()
        box.label(text='Drzewa', icon='OUTLINER_OB_FORCE_FIELD')
        row = box.row(align=True)
        row.scale_y = 1.3
        row.menu('W1M_MT_drzewa_dodaj', text='Dodaj drzewa (cała rodzina)…', icon='ADD')
        box.prop(s, 'w1m_nowa_wszedzie', text='nowa warstwa od razu na całej mapie')
        now_t = painting_trees(context)
        if terrain is not None:
            tl = _tree_layers(terrain)
            if not tl:
                box.label(text='Na mapie nie ma jeszcze malowanych drzew.', icon='INFO')
            for l in tl:
                lid = l['id']
                lb = box.column(align=True)
                lb.alert = lid == now_t
                lb.label(text=_tree_layer_name(lid), icon='OUTLINER_OB_FORCE_FIELD')
                r = lb.row(align=True)
                r.operator('w1m.drzewa_maluj', text='Maluj', icon='BRUSH_DATA', depress=lid == now_t).warstwa = lid
                r.operator('w1m.drzewa_odstep', text=f'co {l.get("odstep", 6):.0f} m').warstwa = lid
                r.operator('w1m.drzewa_pokaz', text='', icon='HIDE_OFF' if l.get('pokaz', True) else 'HIDE_ON').warstwa = lid
                r.operator('w1m.drzewa_usun', text='', icon='X').warstwa = lid
        if now_t:
            pb = box.box()
            pb.label(text=f'Malujesz: {_tree_layer_name(now_t)}', icon='BRUSH_DATA')
            ups = _ups(context)
            white = sum(ups.color) > 1.5
            r = pb.row(align=True)
            r.operator('w1m.trawa_kolor', text='Dodawaj', icon='ADD', depress=white).bialy = True
            r.operator('w1m.trawa_kolor', text='Usuwaj', icon='REMOVE', depress=not white).bialy = False
            r = pb.row(align=True)
            r.operator('w1m.trawa_wypelnij', text='Wypełnij całą').wartosc = 1.0
            r.operator('w1m.trawa_wypelnij', text='Wyczyść całą').wartosc = 0.0
            pb.label(text='F rozmiar pędzla, Shift+F siła')
            r = pb.row()
            r.scale_y = 1.3
            r.operator('w1m.trawa_koniec', icon='CHECKMARK')
        row = box.row(align=True)
        row.prop(s, 'w1m_drzewa_3d', text='Podgląd 3D')
        if s.w1m_drzewa_3d:
            row.operator('w1m.drzewa_3d', text='Odśwież', icon='FILE_REFRESH')
            pv = bpy.data.objects.get(f'W1 {ts} drzewa malowane (podgląd 3D)') if terrain is not None else None
            shown = list(pv.get('w1_pokazane', [])) if pv else []
            if len(shown) == 2 and shown[0] < shown[1]:
                box.label(text=f'podgląd: {shown[0]} z {shown[1]} drzew (gra dostanie wszystkie)', icon='INFO')
        box.separator()
        box.label(text='Wybrany gatunek / pojedyncze drzewa:')
        box.prop(s, 'w1m_rodzina', text='Rodzina')
        box.prop(s, 'w1m_gatunek', text='Gatunek')
        box.prop(s, 'w1m_las_rodzina', text='losowo z całej rodziny')
        if _TREE_MODE[0]:
            mb = box.box()
            mb.alert = True
            for part in _TREE_MODE[0].split(': ', 1)[-1].split(', '):
                mb.label(text=part, icon='MOUSE_LMB' if 'lewy' in part else 'DOT')
        row = box.row(align=True)
        row.scale_y = 1.4
        row.operator('w1m.drzewa_sadz', text='Sadź kliknięciem', icon='OUTLINER_OB_FORCE_FIELD')
        row.operator('w1m.drzewo_przesun', text='Przesuń drzewo', icon='VIEW_PAN')
        box.operator('w1m.drzewa_dodaj', text='Maluj tylko ten gatunek', icon='BRUSH_DATA').warstwa = ''
        box.operator('w1m.drzewo', icon='CURSOR')
        row = box.row(align=True)
        row.prop(s, 'w1m_las_ile', text='ile')
        row.prop(s, 'w1m_las_promien', text='promień')
        row.prop(s, 'w1m_las_odstep', text='odstęp')
        box.operator('w1m.las', icon='OUTLINER_COLLECTION')
        box.operator('w1m.drzewa_wczytaj', icon='IMPORT')
        box.operator('w1m.drzewa_na_ziemie', icon='SNAP_FACE')
        col.separator()
        col.operator('w1m.zapisz', icon='FILE_TICK')
        col.label(text='(„Przebuduj mapę” w sekcji 4 też zapisuje)')
        if s.w1m_raport:
            b = col.box()
            for part in s.w1m_raport.split(' | '):
                b.label(text=part)


def _grass_toggle(self, context):
    try:
        name, ts, cpath, out, terrain, half = _ctx(context)
        if terrain is not None:
            _grass_preview(context, terrain, ts, half)
    except Exception as ex:
        context.scene.w1m_raport = f'podgląd trawy: {ex}'


def _tree_toggle(self, context):
    try:
        name, ts, cpath, out, terrain, half = _ctx(context)
        if terrain is not None:
            _tree_preview(context, terrain, ts, half)
    except Exception as ex:
        context.scene.w1m_raport = f'podgląd drzew: {ex}'


PROPS = {
    'w1m_raport': StringProperty(default=''),
    'w1m_droga_typ': EnumProperty(name='Rodzaj', items=[('droga', 'droga (tekstura drogi)', ''),
                                                        ('sciezka', 'ścieżka (tekstura ścieżki)', '')]),
    'w1m_droga_szer': FloatProperty(name='Szerokość', default=5.0, min=1.0, max=20.0),
    'w1m_droga_styl': EnumProperty(name='Styl drogi', items=_style_items, update=_style_width,
                                   description='Zestaw tekstur drogi: środek i brzegi'),
    'w1m_nowa_wszedzie': BoolProperty(name='Nowy zestaw wszędzie', default=False,
                                      description='Włączone: nowy zestaw pokrywa całą mapę (potem usuwasz tam, gdzie '
                                                  'ma go nie być). Wyłączone: mapa pusta, malujesz tylko tam, gdzie ma rosnąć'),
    'w1m_trawa_gra': EnumProperty(name='Mapa gry', items=_game_set_items),
    'w1m_trawa_3d': BoolProperty(name='Podgląd 3D trawy', default=False, update=_grass_toggle,
                                 description='Prawdziwe modele trawy rozsiane wg masek (rzadziej niż w grze)'),
    'w1m_trawa_gestosc': FloatProperty(name='Gęstość podglądu', default=0.15, min=0.01, max=1.0,
                                       description='Jaka część trawy z gry jest pokazywana w Blenderze (mniej = '
                                                   'szybciej); na grę nie wpływa', update=_grass_toggle),
    'w1m_rodzina': EnumProperty(name='Rodzina', items=_family_items),
    'w1m_gatunek': EnumProperty(name='Gatunek', items=_species_items),
    'w1m_las_ile': IntProperty(default=20, min=1, max=500),
    'w1m_las_promien': FloatProperty(default=20.0, min=2.0, max=200.0),
    'w1m_las_odstep': FloatProperty(default=4.0, min=0.5, max=30.0),
    'w1m_las_rodzina': BoolProperty(default=True),
    'w1m_podloze_zamien': StringProperty(default=''),
    'w1m_droga_cel': StringProperty(default=''),
    'w1m_podloze_jakosc': EnumProperty(name='Ostrość dróg i podłoża w grze', default='32',
                                       items=[('32', '3 cm na piksel (ostro)', 'kawałki po 64 m, 5,6 MB każdy'),
                                              ('16', '6 cm na piksel (mniejszy plik)', 'kawałki po 128 m')]),
    'w1m_strefy_drogi': BoolProperty(name='Otwórz tylko przy drogach', default=False, update=_zones_prop,
                                     description='Chodzić można tylko w pasie wzdłuż dróg (i w strefach otwartych); '
                                                 'reszta mapy zamknięta jak za płotem'),
    'w1m_strefy_pas': FloatProperty(name='Pas przy drodze', default=15.0, min=3.0, max=60.0, subtype='DISTANCE',
                                    update=_zones_prop, description='Ile metrów od brzegu drogi (z każdej strony) '
                                                                    'można chodzić'),
    'w1m_strefy_blad': FloatProperty(name='Uproszczenie za płotem', default=1.0, min=0.2, max=3.0, subtype='DISTANCE',
                                     update=_zones_prop, description='W strefie zamkniętej teren w grze może odbiegać '
                                     'od rzeźby o tyle metrów (mniej trójkątów); przy płocie zawsze dokładny'),
    'w1m_strefy_licznik': StringProperty(default=''),
    'w1m_drzewa_3d': BoolProperty(name='Podgląd 3D drzew', default=False, update=_tree_toggle,
                                  description='Drzewa dokładnie tam, gdzie postawi je gra (z masek warstw)'),
}
CLASSES = (W1M_OT_road_points, W1M_OT_zone, W1M_OT_zones_count, W1M_OT_road_style, W1M_OT_road_tex, W1M_OT_curves_to_points, W1M_OT_road, W1M_OT_roads_load, W1M_OT_roads_join, W1M_OT_road_split, W1M_OT_road_width, W1M_OT_base, W1M_OT_grass_add, W1M_MT_grass_add,
           W1M_OT_grass_game, W1M_OT_grass_paint, W1M_OT_grass_remove, W1M_OT_grass_density, W1M_OT_grass_3d,
           W1M_OT_grass_color, W1M_OT_grass_fill, W1M_OT_grass_stop, W1M_OT_grass_eye, W1M_OT_ground_add,
           *GROUND_MENUS, W1M_MT_ground_add, W1M_OT_ground_paint, W1M_OT_ground_remove, W1M_OT_ground_move,
           W1M_OT_ground_eye, W1M_OT_ground_scale, W1M_OT_ground_replace, W1M_OT_roads_to_ground, W1M_OT_tree_layer_add,
           W1M_MT_tree_add, W1M_OT_tree_layer_paint, W1M_OT_tree_layer_remove, W1M_OT_tree_layer_spacing,
           W1M_OT_tree_layer_eye, W1M_OT_tree_3d, W1M_OT_game_object, W1M_OT_terrain_fix, W1M_OT_tree, W1M_OT_tree_plant, W1M_OT_tree_move, W1M_OT_forest,
           W1M_OT_trees_load, W1M_OT_snap, W1M_OT_save, W1M_PT_panel)


def register():
    for k, p in PROPS.items():
        setattr(bpy.types.Scene, k, p)
    for c in CLASSES:
        bpy.utils.register_class(c)
    if _zones_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_zones_depsgraph)
    if _upgrade_tree_meshes not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_upgrade_tree_meshes)
    if _trees_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_trees_depsgraph)
    bpy.app.timers.register(lambda: _upgrade_tree_meshes(), first_interval=1.0)


def unregister():
    global _PREVIEWS
    if _PREVIEWS is not None:
        import bpy.utils.previews as previews
        previews.remove(_PREVIEWS)
        _PREVIEWS = None
    if _zones_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_zones_depsgraph)
    if _upgrade_tree_meshes in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_upgrade_tree_meshes)
    if _trees_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_trees_depsgraph)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    for k in PROPS:
        delattr(bpy.types.Scene, k)
