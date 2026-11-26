"""Blender add-on body: edit the geometry of a Witcher 1 area model (sidebar tab 'Wiedźmin' in the 3D view).

Loaded by the small loader w1_obszar.py in Blender's add-ons folder, which only puts this folder on sys.path, so
changes here need just a Blender restart.

Import: every mesh node of the official model (Data\\*.bif) becomes an object; mesh coordinates are model space and
the object sits at (1500, 1500, 0), so Blender's global coordinates = D'jinni world coordinates. Vertices are welded
by position; every face corner keeps the file vertex index in the INT corner attribute 'w1_v' (index + 1).
Export: always starts from the official files and applies the scene's current vertex positions (area_patch.py):
topology must not change (new corners have w1_v == 0 -> refused). Walkmesh, far LOD and navigation follow
the edited visible terrain unless they were edited directly.
Navigation is an ordinary editable mesh (faces may be deleted, drawn, moved; rooms/links are rebuilt by
nav_edit.nav_from_mesh); collision type = material slot of the walkmesh object (surfacemat id in 'w1_mat').
'Dalej od ostatniego zapisu' imports positions, deletions, collision types and navigation of _obszary\\zw_<map>."""
import os, sys, time, math, struct, shutil, subprocess
import numpy as np
import bpy
from bpy.props import StringProperty, BoolProperty, FloatProperty
import mdb, area_patch, w1res, wob as wobmod, gff
from sciezki import w_kopii

TOOLS = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(TOOLS, '_cache', 'tekstury')
OUTDIR = os.path.join(TOOLS, '_obszary')
BACKUP = w_kopii('przygoda')
OFFSET = area_patch.AREA_OFFSET
LIGHTMAP_TIME = '!p'          # day version of the lightmaps (!r morning, !w evening, !n night)
_res = None


def res():
    global _res
    if _res is None:
        _res = w1res.ResIndex()
    return _res


# ---------------------------------------------------------------------------------------------------------------
# import

def _image(name):
    """Blender image for a game texture (extracted to the cache once), or None."""
    if not name:
        return None
    key = name.lower()
    img = bpy.data.images.get(key)
    if img:
        return img
    r = res()
    if not r.has(key, w1res.T_DDS):
        return None
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, key.replace('!', '_') + '.dds')
    if not os.path.exists(path):
        open(path, 'wb').write(r.get(key, w1res.T_DDS))
    try:
        img = bpy.data.images.load(path)
    except RuntimeError:
        return None
    img.name = key
    return img


def _lightmap(name):
    for suf in (LIGHTMAP_TIME, '!r', '!w', '!n', ''):
        if name and res().has(name + suf, w1res.T_DDS):
            return _image(name + suf)
    return None


def _tex_node(nt, img, uv_name, x, y):
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = img
    t.location = (x, y)
    u = nt.nodes.new('ShaderNodeUVMap')
    u.uv_map = uv_name
    u.location = (x - 220, y)
    nt.links.new(u.outputs['UV'], t.inputs['Vector'])
    return t


def _material(key, diffuse, lightmap, layers=None, color=None):
    """layers: [texture name] painted over each other with FLOAT corner attributes w1_waga<k> as opacity (texpaint):
    colour = tex0, then colour = mix(colour, tex_k, w_k) for k >= 1."""
    mat = bpy.data.materials.get(key)
    if mat:
        return mat
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Roughness'].default_value = 0.9
    col = None
    if layers:
        acc = None
        for k, lname in enumerate(layers):
            img = _image(lname)
            if not img:
                continue
            t = _tex_node(nt, img, 'UV_tekstura', -900, 300 - 260 * k)
            if acc is None:
                acc = t.outputs['Color']
                continue
            a = nt.nodes.new('ShaderNodeAttribute')
            a.attribute_name = f'w1_waga{k}'
            a.location = (-640, 300 - 260 * k)
            mix = nt.nodes.new('ShaderNodeMix')
            mix.data_type = 'RGBA'
            mix.blend_type = 'MIX'
            mix.location = (-420, 300 - 260 * k)
            nt.links.new(a.outputs['Fac'], mix.inputs['Factor'])
            nt.links.new(acc, mix.inputs[6])
            nt.links.new(t.outputs['Color'], mix.inputs[7])
            acc = mix.outputs[2]
        col = acc
    elif diffuse:
        img = _image(diffuse)
        if img:
            col = _tex_node(nt, img, 'UV_tekstura', -600, 300).outputs['Color']
    lm = _lightmap(lightmap) if lightmap else None
    if lm:
        t = _tex_node(nt, lm, 'UV_swiatlo', -600, -200)
        mul = nt.nodes.new('ShaderNodeMix')
        mul.data_type = 'RGBA'
        mul.blend_type = 'MULTIPLY'
        mul.inputs['Factor'].default_value = 1.0
        mul.location = (-100, 0)
        if col is None:
            mul.inputs[6].default_value = (0.8, 0.8, 0.8, 1)
        else:
            nt.links.new(col, mul.inputs[6])
        nt.links.new(t.outputs['Color'], mul.inputs[7])
        col = mul.outputs[2]
    if col is not None:
        nt.links.new(col, bsdf.inputs['Base Color'])
    elif color:
        bsdf.inputs['Base Color'].default_value = color
    if color:
        mat.diffuse_color = color
    return mat


def _collection(name, parent):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


def _mesh_object(name, verts, faces, coll, loop_attrs=None, face_attrs=None, uvs=None):
    """verts (n,3) model space, faces (m,3) indices into verts. loop_attrs {name: (type, (m*3,) array)}."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces.tolist())
    for uname, arr in (uvs or {}).items():
        lay = me.uv_layers.new(name=uname)
        lay.data.foreach_set('uv', np.ascontiguousarray(arr, dtype=np.float32).ravel())
    for aname, (atype, arr) in (loop_attrs or {}).items():
        a = me.attributes.new(aname, atype, 'CORNER')
        a.data.foreach_set('value', np.ascontiguousarray(arr, dtype=np.int32 if atype == 'INT' else np.float32))
    for aname, (atype, arr) in (face_attrs or {}).items():
        a = me.attributes.new(aname, atype, 'FACE')
        a.data.foreach_set('value', np.ascontiguousarray(arr, dtype=np.int32 if atype == 'INT' else np.float32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = OFFSET
    coll.objects.link(ob)
    return ob


def _weld(world, faces):
    """Weld by position; drop faces that become degenerate. -> (verts, welded faces, kept face ids)"""
    q = np.round(world, 4)
    uniq, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    wf = inv[faces]
    keep = np.where((wf[:, 0] != wf[:, 1]) & (wf[:, 1] != wf[:, 2]) & (wf[:, 0] != wf[:, 2]))[0]
    # positions: exact (not rounded) coordinates of one file vertex per welded vertex
    first = np.zeros(len(uniq), dtype=np.int64)
    first[inv[::-1]] = np.arange(len(inv))[::-1]
    return world[first], wf[keep], keep


_SURF = None


def _surfacemats():
    """{id: (label, walk check, walk)} from surfacemat.2da"""
    global _SURF
    if _SURF is not None:
        return _SURF
    out = {}
    for line in res().get('surfacemat', 2017).decode('latin1').splitlines()[3:]:
        p = line.split()
        if len(p) >= 4 and p[0].isdigit():
            out[int(p[0])] = (p[1], p[2] == '1', p[3] == '1')
    _SURF = out
    return out


COLLISION_COMMON = (0, 1, 2, 3, 4, 5, 15, 20)     # always offered as material slots on the collision object


def _collision_material(mid):
    """Blender material standing for surfacemat row mid; its colour says what it does to a walking character."""
    label, check, walk = _surfacemats().get(mid, (f'mat{mid}', True, True))
    key = f'w1 kolizja {mid:02d} {label}'
    mat = bpy.data.materials.get(key)
    if mat:
        return mat
    mat = bpy.data.materials.new(key)
    if not check:
        col = (0.55, 0.55, 0.6, 0.35)                 # no collision at all (NotDefined, camera only)
    elif not walk:
        col = (0.9, 0.15, 0.1, 1.0)                   # blocks walking (Obscuring = invisible / building walls)
    else:
        col = (0.25, 0.7, 0.25, 1.0)                  # walkable ground
    mat.diffuse_color = col
    mat['w1_mat'] = mid
    return mat


def _slots_for(ob, mids):
    """material slots of the collision object for these ids -> {id: slot index}"""
    have = {int(s.material['w1_mat']): k for k, s in enumerate(ob.material_slots) if s.material and 'w1_mat' in s.material}
    for mid in sorted(set(int(x) for x in mids) - set(have)):
        ob.data.materials.append(_collision_material(mid))
        have[mid] = len(ob.data.materials) - 1
    return have


def _write_nav_object(ob, V_world, faces, room, flag1, flag2):
    """Replace the mesh of the navigation object (world coordinates in, object sits at OFFSET)."""
    V = np.asarray(V_world, dtype=np.float64) - np.array(OFFSET)
    me = bpy.data.meshes.new(ob.data.name)
    me.from_pydata(V.tolist(), [], [list(map(int, f)) for f in faces])
    for aname, arr in (('w1_pokoj1', np.asarray(room) + 1), ('w1_flaga', flag1), ('w1_flaga2', flag2)):
        a = me.attributes.new(aname, 'INT', 'FACE')
        a.data.foreach_set('value', np.ascontiguousarray(arr, dtype=np.int32))
    me.update()
    old = ob.data
    ob.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)


def _read_nav_object(ob):
    """-> (world verts (n,3), triangles (m,3), room hint per triangle (-1 = new), flag, flag2, polygon per triangle)"""
    me = ob.data
    co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    mw = np.array(ob.matrix_world, dtype=np.float64)
    V = co.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    tv = np.zeros(nt * 3, dtype=np.int32)
    me.loop_triangles.foreach_get('vertices', tv)
    tp = np.zeros(nt, dtype=np.int32)
    me.loop_triangles.foreach_get('polygon_index', tp)
    npoly = len(me.polygons)

    def face_attr(name, default):
        a = me.attributes.get(name)
        if a is None or a.domain != 'FACE':
            return np.full(npoly, default, dtype=np.int64)
        v = np.zeros(npoly, dtype=np.int32)
        a.data.foreach_get('value', v)
        return v.astype(np.int64)
    if me.attributes.get('w1_pokoj1') is not None:
        room = face_attr('w1_pokoj1', 0) - 1
    else:
        room = face_attr('w1_pokoj', -1)            # scenes imported before rooms were stored as id + 1
    return V, tv.reshape(-1, 3), room[tp], face_attr('w1_flaga', 1)[tp], face_attr('w1_flaga2', 1)[tp], tp


def _nav_sig(ob):
    import nav_edit
    V, T, room, f1, f2, tp = _read_nav_object(ob)
    return nav_edit.signature(V, T, room)


def _nav_object(context, name):
    return next((o for o in context.scene.objects if o.get('w1_area') == name and o.get('w1_nav') and o.type == 'MESH'), None)


def _walk_object(context, name):
    return next((o for o in context.scene.objects if o.get('w1_area') == name and o.get('w1_kind') == 'aabb'
                 and o.type == 'MESH'), None)


def last_save_dir(name):
    """_obszary\\zw_<map> of the last 'Zapisz teren do gry' of this map, if it exists"""
    new = default_new_name(name)
    d = os.path.join(OUTDIR, new)
    return d if all(os.path.exists(os.path.join(d, f'{new}.{x}')) for x in ('mdb', 'oct', 'wob', 'set')) else None


def default_new_name(name):
    return ('zw_' + name.replace('_mod', ''))[:15]


def import_area(context, name, textures=True, far_lod=True, walkmesh=True, nav=True, trees=True, from_last=False):
    t0 = time.time()
    e = area_patch.open_area(name)
    m = e.m
    # geometry (positions, deletions, collision materials, navigation) from the last save, so editing goes on
    # where it stopped; export still starts from the official files and repeats every change
    src = e
    src_dir = last_save_dir(name) if from_last else None
    if src_dir:
        new = os.path.basename(src_dir)
        src = area_patch.AreaEdit(*(open(os.path.join(src_dir, f'{new}.{x}'), 'rb').read() for x in ('mdb', 'oct', 'wob')),
                                  open(os.path.join(src_dir, f'{new}.set'), 'rb').read().decode('latin1'))
    scene = context.scene
    root = _collection(f'W1 {name}', scene.collection)
    root['w1_area'] = name
    cols = {k: _collection(f'{name} {k}', root) for k in ('teren', 'obiekty', 'LOD daleki', 'kolizja', 'nawigacja', 'drzewa')}
    stats = {'obiekty': 0, 'wierzcholki': 0}
    for i in e.mesh_nodes():
        n = m.nodes[i]
        kind = n.mesh['kind']
        if n.tname == 'aabb':
            group = 'kolizja'
            if not walkmesh:
                continue
        elif n.min_lod >= 4:
            group = 'LOD daleki'
            if not far_lod:
                continue
        else:
            group = 'teren' if kind == 'texpaint' else 'obiekty'
        world = src.world(i) - np.array(OFFSET)
        faces = src.faces(i)                         # faces deleted in the last save are collapsed -> dropped
        verts, wf, keep = _weld(world, faces)
        corner_v = faces[keep].reshape(-1)                      # file vertex per face corner
        loop_attrs = {'w1_v': ('INT', corner_v + 1)}
        uvs = {}
        for k, uname in ((0, 'UV_swiatlo'), (1, 'UV_tekstura')):
            uv = np.array(m.uvs(n, k), dtype=np.float64).reshape(-1, 2)
            if len(uv) == len(world):
                uvs[uname] = np.column_stack([uv[corner_v, 0], 1.0 - uv[corner_v, 1]])
        mat = None
        if kind == 'texpaint':
            layers = m.texpaint_layers(n)
            for k, (lname, w) in enumerate(layers):
                loop_attrs[f'w1_waga{k}'] = ('FLOAT', np.array(w, dtype=np.float64)[corner_v])
            if textures:
                lm = m.lightmap_name(n)
                mat = _material(f'w1 teren {"+".join(l for l, _ in layers)} {lm}', None, lm, [l for l, _ in layers])
        elif n.tname == 'aabb':
            face_attrs = None
        elif textures:
            diff, lm = m.diffuse_name(n), m.lightmap_name(n)
            mat = _material(f'w1 {diff or "-"} {lm or "-"}', diff, lm, color=(0.6, 0.6, 0.6, 1))
        face_attrs = None
        if n.tname == 'aabb':
            mats = src.walk_materials()
            face_attrs = {'w1_material': ('INT', mats[keep])}
        ob = _mesh_object(f'{i:04d} {n.name}', verts, wf, cols[group], loop_attrs, face_attrs, uvs)
        ob['w1_area'], ob['w1_node'], ob['w1_kind'] = name, i, n.tname
        if mat:
            ob.data.materials.append(mat)
        if n.tname == 'aabb':
            # collision type = material slot (green walk, red wall, grey no collision); export writes it back
            slot = _slots_for(ob, set(mats[keep].tolist()) | set(COLLISION_COMMON))
            ob.data.polygons.foreach_set('material_index', np.array([slot[int(x)] for x in mats[keep]], dtype=np.int32))
            ob.data.update()
            ob.display_type = 'SOLID'
        stats['obiekty'] += 1
        stats['wierzcholki'] += len(verts)
    if nav:
        w = src.wob
        nv = np.array(w.nav_v) - np.array(OFFSET)
        nf = np.array([f[:3] for f in w.nav_f])
        ob = _mesh_object(f'nawigacja {name}', nv, nf, cols['nawigacja'],
                          face_attrs={'w1_pokoj1': ('INT', np.array([f[3] for f in w.nav_f]) + 1),
                                      'w1_flaga': ('INT', np.array([f[4] for f in w.nav_f])),
                                      'w1_flaga2': ('INT', np.array(list(w.flags)))})
        ob['w1_area'], ob['w1_nav'] = name, 1
        # unchanged navigation is left as the game has it; from the last save it always counts as edited
        ob['w1_sig'] = '' if src is not e else _nav_sig(ob)
        ob.display_type = 'WIRE'
        ob.show_in_front = True
        ob.color = (0.0, 0.9, 1.0, 1)
    if trees:
        pts = []
        for n in m.nodes:
            if n.tname == 'speedtree':
                q, t = area_patch.world_transform(n)
                pts.append(t)
        if pts:
            p = np.array(pts)
            v = np.concatenate([p, p + (0, 0, 8.0)])
            me = bpy.data.meshes.new(f'drzewa {name}')
            me.from_pydata(v.tolist(), [(k, k + len(p)) for k in range(len(p))], [])
            ob = bpy.data.objects.new(f'drzewa {name} (tylko podgląd, {len(p)})', me)
            ob.location = OFFSET
            ob['w1_area'], ob['w1_readonly'] = name, 1
            cols['drzewa'].objects.link(ob)
    # hide the helper layers by default
    for k in ('LOD daleki', 'kolizja', 'nawigacja'):
        lc = _find_layer_collection(context.view_layer.layer_collection, cols[k].name)
        if lc:
            lc.hide_viewport = True
    stats['zrodlo'] = f'ostatni zapis {os.path.basename(src_dir)}' if src_dir else 'oryginał z gry'
    return stats, time.time() - t0


def setup_views(context, name):
    """The area lies ~1500 m from the origin and is over 1 km wide: Blender's default view range (clip end
    1000 m) cuts it into shards. Every 3D view gets 0.1 m .. 20 km and looks at the whole area from above."""
    import mathutils
    pts = []
    for ob in context.scene.objects:
        if ob.get('w1_area') == name and ob.type == 'MESH' and ob.get('w1_kind') in ('texpaint', 'trimesh'):
            pts += [ob.matrix_world @ mathutils.Vector(c) for c in ob.bound_box]
    if not pts:
        return False
    lo = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center, size = (lo + hi) / 2, (hi - lo).length
    for scr in bpy.data.screens:              # every workspace (Layout, Sculpting ...) has its own 3D view
        for area in scr.areas:
            if area.type != 'VIEW_3D':
                continue
            sp = area.spaces.active
            sp.clip_start, sp.clip_end = 0.1, 20000.0
            r = sp.region_3d
            r.view_perspective = 'PERSP'
            r.view_location = center
            r.view_distance = size * 0.8
            r.view_rotation = mathutils.Euler((math.radians(50), 0, math.radians(20))).to_quaternion()
    return True


_WS = {}                                      # window -> workspace it showed last (_sync_workspace_view)
_WS_OWNER = object()


def _main_view(screen):
    vs = [a for a in screen.areas if a.type == 'VIEW_3D']
    return max(vs, key=lambda a: a.width * a.height).spaces.active if vs else None


def _sync_workspace_view(*_):
    """switching workspace (Layout -> Sculpting ...) keeps the camera: each workspace has its own 3D view, which
    still looked at the origin with 1000 m range, beside the map at (1500, 1500) (user 2026-11-03)"""
    for win in bpy.context.window_manager.windows:
        new, old = win.workspace.name, _WS.get(win.as_pointer())
        _WS[win.as_pointer()] = new
        ws = bpy.data.workspaces.get(old or '')
        if ws is None or old == new or not ws.screens:
            continue
        src, dst = _main_view(ws.screens[0]), _main_view(win.screen)
        if src is None or dst is None or src.region_3d.view_location.length < 500:
            continue                          # not looking at a Witcher map: leave Blender as it is
        a, b = src.region_3d, dst.region_3d
        b.view_perspective = a.view_perspective
        b.view_location, b.view_rotation, b.view_distance = a.view_location, a.view_rotation, a.view_distance
        dst.clip_start, dst.clip_end = src.clip_start, max(dst.clip_end, src.clip_end)


def _subscribe_workspace(*_):
    bpy.msgbus.clear_by_owner(_WS_OWNER)
    bpy.msgbus.subscribe_rna(key=(bpy.types.Window, 'workspace'), owner=_WS_OWNER, args=(),
                             notify=_sync_workspace_view)
    for win in bpy.context.window_manager.windows:
        _WS[win.as_pointer()] = win.workspace.name


@bpy.app.handlers.persistent
def _on_load_workspace(*_):
    _subscribe_workspace()


def _find_layer_collection(lc, name):
    if lc.collection.name == name:
        return lc
    for c in lc.children:
        r = _find_layer_collection(c, name)
        if r:
            return r
    return None


# ---------------------------------------------------------------------------------------------------------------
# export

def _group(n):
    if n.tname == 'aabb':
        return 'kolizja'
    if n.min_lod >= 4:
        return 'LOD daleki'
    return 'teren' if n.mesh['kind'] == 'texpaint' else 'obiekty'


def _imported_faces(e, i):
    """File faces that import created (welding drops faces that collapse), as {sorted vertex triple: [face ids]}."""
    f = e.faces(i)
    world = e.world(i) - np.array(OFFSET)          # same coordinates (and rounding) as import_area
    _, _, keep = _weld(world, f)
    out = {}
    for j in keep:
        out.setdefault(tuple(sorted(f[j].tolist())), []).append(int(j))
    return out


def collect_edits(context, name, e, tol):
    """-> ({node: {file vertex: new world position}}, {node: [deleted file faces]}, problems, notes).
    A node may exist in several objects (double import): a face is deleted only when no copy has it any more,
    a vertex takes the position of the copy in which it was moved."""
    context.view_layer.update()          # matrix_world must include the (1500, 1500, 0) object offset
    edits, problems, notes = {}, [], []
    present = {}
    copies = {}
    for ob in context.scene.objects:
        if ob.get('w1_area') != name or 'w1_node' not in ob or ob.type != 'MESH':
            continue
        i = int(ob['w1_node'])
        copies[i] = copies.get(i, 0) + 1
        me = ob.data
        if 'w1_v' not in me.attributes:
            problems.append(f'{ob.name}: brak atrybutu w1_v')
            continue
        nl = len(me.loops)
        lv = np.zeros(nl, dtype=np.int32)
        me.loops.foreach_get('vertex_index', lv)
        fv = np.zeros(nl, dtype=np.int32)
        me.attributes['w1_v'].data.foreach_get('value', fv)
        if (fv == 0).any():
            problems.append(f'{ob.name}: nowe wierzchołki/ściany ({int((fv == 0).sum())} narożników) — '
                            'można tylko przesuwać istniejące')
            continue
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3).astype(np.float64)
        mw = np.array(ob.matrix_world, dtype=np.float64)
        world = co @ mw[:3, :3].T + mw[:3, 3]
        orig = e.world(i)
        fidx = fv - 1
        pos = world[lv]
        moved = np.where(np.abs(pos - orig[fidx]).max(axis=1) > tol)[0]
        if len(moved):
            ch = edits.setdefault(i, {})
            for c in moved:
                ch[int(fidx[c])] = pos[c]
        pr = present.setdefault(i, set())
        ls = np.zeros(len(me.polygons), dtype=np.int32)
        lt = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get('loop_start', ls)
        me.polygons.foreach_get('loop_total', lt)
        for s, t in zip(ls, lt):
            pr.add(tuple(sorted(fidx[s:s + t].tolist())))
    deleted = {}
    groups_present = {_group(e.m.nodes[i]) for i in present}
    for i in e.mesh_nodes():
        n = e.m.nodes[i]
        if i not in present and _group(n) not in groups_present:
            continue                                  # that layer was not imported at all
        if n.tname == 'speedtree':
            continue
        imp = _imported_faces(e, i)
        pr = present.get(i, set())
        gone = [j for key, js in imp.items() if key not in pr for j in js]
        if gone:
            deleted[i] = gone
    if any(c > 1 for c in copies.values()):
        notes.append(f'obszar jest wczytany {max(copies.values())} razy — liczy się to, co widać (suma kopii)')
    return edits, deleted, problems, notes


def _walk_poly_faces(ob, e):
    """file walkmesh faces of every polygon of the collision object (by the w1_v corner ids) -> list of lists"""
    me = ob.data
    nl = len(me.loops)
    fv = np.zeros(nl, dtype=np.int32)
    me.attributes['w1_v'].data.foreach_get('value', fv)
    ls = np.zeros(len(me.polygons), dtype=np.int32)
    lt = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get('loop_start', ls)
    me.polygons.foreach_get('loop_total', lt)
    imp = _imported_faces(e, e.walkmesh)
    return [imp.get(tuple(sorted((fv[s:s + t] - 1).tolist())), []) for s, t in zip(ls, lt)]


def _poly_materials(ob):
    """surfacemat id of every polygon: material slot ('w1_mat'), else the w1_material face attribute"""
    me = ob.data
    n = len(me.polygons)
    slots = [int(s.material['w1_mat']) if s.material and 'w1_mat' in s.material else None for s in ob.material_slots]
    if slots and all(x is not None for x in slots):
        mi = np.zeros(n, dtype=np.int32)
        me.polygons.foreach_get('material_index', mi)
        return np.array([slots[min(k, len(slots) - 1)] for k in mi])
    a = me.attributes.get('w1_material')
    if a is None:
        return None
    v = np.zeros(n, dtype=np.int32)
    a.data.foreach_get('value', v)
    return v


def _apply_walk_materials(context, name, e):
    """collision types changed in Blender -> e (mdb + wob copy). -> number of walkmesh faces changed"""
    ob = _walk_object(context, name)
    if ob is None or 'w1_v' not in ob.data.attributes:
        return 0
    mats = _poly_materials(ob)
    if mats is None:
        return 0
    cur = e.walk_materials()
    by_mat = {}
    for fl, mid in zip(_walk_poly_faces(ob, e), mats):
        for j in fl:
            if cur[j] != mid:
                by_mat.setdefault(int(mid), []).append(j)
    for mid, fl in by_mat.items():
        e.set_walk_material(fl, mid)
    return sum(len(f) for f in by_mat.values())


def prepare_edit(context, name, follow_terrain=True, auto_collision=True, nav_from_blender='edited', tol=1e-3):
    """Official model + everything changed in the scene: moved vertices, deleted faces, collision types,
    navigation (from the Blender object when it was edited, or always with nav_from_blender='always').
    -> (AreaEdit, report lines, problems, changed?)"""
    import nav_edit
    e = area_patch.open_area(name)
    edits, deleted, problems, notes = collect_edits(context, name, e, tol)
    if problems:
        return None, [], problems, False
    total = sum(len(c) for c in edits.values())
    if len(edits) > 20 and total > 50000:
        return None, [], [f'przesunięte {total} wierzchołków w {len(edits)} obiektach — wygląda na przesunięcie '
                          'całych obiektów (np. zmienione położenie obiektu), przerwano'], False
    for i, ch in edits.items():
        e.set_world(i, ch)
    m = e.m
    edited = set(edits)
    visual_sources = [i for i in edited if m.nodes[i].tname != 'aabb']
    report = list(notes)
    if edits:
        report.append(f'przesunięte: {len(edited)} obiektów, {total} wierzchołków')
    nmat = _apply_walk_materials(context, name, e)
    if nmat:
        report.append(f'kolizja: zmieniony rodzaj {nmat} ścian')
    nob = _nav_object(context, name)
    use_nav = nob is not None and (nav_from_blender == 'always' or _nav_sig(nob) != nob.get('w1_sig'))
    if deleted:
        vis = {i: f for i, f in deleted.items() if m.nodes[i].tname != 'aabb'}
        for i, f in deleted.items():
            e.delete_faces(i, f)
        if vis:
            report.append('usunięte: ' + ', '.join(f'{m.nodes[i].name} ({len(f)})' for i, f in sorted(vis.items())))
        if e.walk_off:
            report.append(f'kolizja wyłączona: {len(e.walk_off)} ścian')
        if auto_collision and vis:
            auto = e.collision_of_deleted()
            e.disable_walk(auto)
            report.append(f'kolizja pod usuniętymi obiektami: {len(auto)} ścian wyłączonych')
            if not use_nav:
                added = e.fill_nav_gaps()
                if added:
                    report.append('nawigacja dobudowana: ' + ', '.join(f'pokój {r} ({n} trójkątów)' for r, n in added))
                else:
                    report.append('nawigacja: nic do dobudowania')
    if visual_sources:
        followers = [i for i in e.mesh_nodes() if i not in edited and (
            m.nodes[i].tname == 'aabb' or m.nodes[i].min_lod >= 4 or (follow_terrain and m.nodes[i].mesh['kind'] == 'texpaint'))]
        e.follow(visual_sources, followers)
        moved_f = {m.nodes[i].name: len(e.moved[i]) for i in followers if e.moved.get(i)}
        report.append('poszły za terenem: ' + (', '.join(f'{k} ({v})' for k, v in moved_f.items()) or 'nic'))
        if not use_nav:
            report.append(f'nawigacja: {e.follow_nav(visual_sources)} wierzchołków poszło za terenem')
    if use_nav:
        V, T, room, f1, f2, _ = _read_nav_object(nob)
        nav_v, nav_f, adj, flags, table, rooms, nnotes = nav_edit.nav_from_mesh(V, T, room, f1, f2, e.wob.rooms)
        e.set_nav(nav_v, nav_f, adj, flags, table, rooms)
        report.append(f'nawigacja z Blendera: {len(nav_f)} trójkątów, {len(rooms)} pokojów' +
                      (' (' + '; '.join(nnotes) + ')' if nnotes else ''))
    return e, report, [], bool(edits or deleted or nmat or use_nav)


def export_area(context, name, new_name, install=True, follow_terrain=True, auto_collision=True, tol=1e-3):
    t0 = time.time()
    try:
        e, report, problems, changed = prepare_edit(context, name, follow_terrain, auto_collision, 'edited', tol)
    except ValueError as ex:
        return None, [str(ex)]
    if problems:
        return None, problems
    if not changed:
        return None, ['nic nie zostało zmienione — nie ma czego zapisać']
    files, hits = e.build(new_name)
    out = os.path.join(OUTDIR, new_name)
    os.makedirs(out, exist_ok=True)
    for ext, data in files.items():
        open(os.path.join(out, f'{new_name}.{ext}'), 'wb').write(data)
    report.append(f'zapisano {out} (nazwa w modelu: {hits} miejsc)')
    if install:
        dst = os.path.join(res().game, 'Data', 'Meshes', 'Locations', new_name.upper())
        os.makedirs(dst, exist_ok=True)
        for ext in files:
            shutil.copyfile(os.path.join(out, f'{new_name}.{ext}'), os.path.join(dst, f'{new_name}.{ext}'))
        report.append(f'zainstalowano w {dst}')
    report.append(f'czas {time.time() - t0:.1f} s')
    return report, []


# ---------------------------------------------------------------------------------------------------------------
# navigation and collision tools (section 5 of the panel)

def _show_object(context, ob):
    """make the object visible, the only selected one and active (its layer may be hidden by import)"""
    for c in ob.users_collection:
        lc = _find_layer_collection(context.view_layer.layer_collection, c.name)
        if lc:
            lc.hide_viewport = False
            lc.exclude = False
    ob.hide_set(False)
    ob.hide_viewport = False
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob


def _nav_to_blender(ob, e):
    w = e.wob
    _write_nav_object(ob, np.array(w.nav_v), [f[:3] for f in w.nav_f], [f[3] for f in w.nav_f],
                      [f[4] for f in w.nav_f], list(w.flags))


def _walk_to_blender(context, name, e):
    """collision types of e -> material slots of the collision object; -> polygons changed"""
    ob = _walk_object(context, name)
    if ob is None:
        return 0
    mats = e.walk_materials()
    polyfaces = _walk_poly_faces(ob, e)
    want = [int(mats[fl[0]]) if fl else None for fl in polyfaces]
    slot = _slots_for(ob, {x for x in want if x is not None})
    me = ob.data
    mi = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get('material_index', mi)
    cur = _poly_materials(ob)
    n = 0
    for k, x in enumerate(want):
        if x is not None and (cur is None or cur[k] != x):
            mi[k] = slot[x]
            n += 1
    me.polygons.foreach_set('material_index', mi)
    a = me.attributes.get('w1_material')
    if a is not None:
        a.data.foreach_set('value', np.array([x if x is not None else 0 for x in want], dtype=np.int32))
    me.update()
    return n


def nav_check(context, name):
    """select what makes characters stop: seams, edges with more than two faces, separate pieces"""
    import nav_edit
    ob = _nav_object(context, name)
    if ob is None:
        return None, ['brak obiektu nawigacji — wczytaj obszar z zaznaczoną „Nawigacja”']
    if ob.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    V, T, room, f1, f2, tp = _read_nav_object(ob)
    pr = nav_edit.problems(V, T)
    me = ob.data
    ek = {tuple(sorted(e.vertices)): e.index for e in me.edges}
    esel = np.zeros(len(me.edges), dtype=bool)
    for a, b in pr['seams'] + pr['nonmanifold']:
        k = ek.get((min(a, b), max(a, b)))
        if k is not None:
            esel[k] = True
    psel = np.zeros(len(me.polygons), dtype=bool)
    for part in pr['islands']:
        psel[np.unique(tp[part])] = True
    vsel = np.zeros(len(me.vertices), dtype=bool)
    ev = np.zeros(len(me.edges) * 2, dtype=np.int32)
    me.edges.foreach_get('vertices', ev)
    vsel[ev.reshape(-1, 2)[esel].ravel()] = True
    me.polygons.foreach_set('select', psel)
    pv = [v for p in me.polygons if psel[p.index] for v in p.vertices]
    vsel[pv] = True
    me.vertices.foreach_set('select', vsel)
    me.edges.foreach_set('select', esel | np.array([vsel[a] and vsel[b] for a, b in ev.reshape(-1, 2)]) if len(ev) else esel)
    me.update()
    _show_object(context, ob)
    bpy.ops.object.mode_set(mode='EDIT')
    context.tool_settings.mesh_select_mode = (False, True, False)
    nisl = sum(len(p) for p in pr['islands'])
    return [f'szwy (niewidzialne ściany): {len(pr["seams"])} krawędzi',
            f'krawędzie z więcej niż 2 trójkątami: {len(pr["nonmanifold"])}',
            f'osobne kawałki poza głównym: {pr["pieces"] - 1} ({nisl} trójkątów; postać na nie nie wejdzie)',
            f'małe dziury: {len(pr["holes"])} (część to celowe wycięcia: studnie, posągi)',
            'zaznaczone w trybie edycji; „Napraw nawigację” łączy szwy i łata dziury'], []


def nav_fix(context, name):
    """weld seams + split T-junctions (navmesh.stitch) on the Blender navigation, close small holes that have
    nothing standing in them and were not cut out in the original navigation"""
    import nav_edit, navmesh
    ob = _nav_object(context, name)
    if ob is None:
        return None, ['brak obiektu nawigacji']
    if ob.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    V, T, room, f1, f2, tp = _read_nav_object(ob)
    # weld / split only around the seams the check reports, and keep a round only if it leaves fewer seams
    faces, room, f1, f2 = T.tolist(), list(room), list(f1), list(f2)
    st = {'welded': 0, 'split': 0}
    seams0 = len(nav_edit.problems(V, faces)['seams'])
    seams = seams0
    for _ in range(3):
        if not seams:
            break
        pr = nav_edit.problems(V, faces)
        mids = np.array([(V[a] + V[b]) / 2 for a, b in pr['seams']])
        near = np.zeros(len(V), dtype=bool)
        for c in mids:
            near |= (np.hypot(V[:, 0] - c[0], V[:, 1] - c[1]) < 1.0) & (np.abs(V[:, 2] - c[2]) < 1.0)
        nf, origin, s2 = navmesh.stitch(V, faces, 0, 0, restrict=set(np.where(near)[0].tolist()))
        n2 = len(nav_edit.problems(V, nf)['seams'])
        if n2 >= seams:
            break
        faces = [tuple(f) for f in nf]
        room, f1, f2 = [[a[o] for o in origin] for a in (room, f1, f2)]
        st['welded'] += s2['welded']
        st['split'] += s2['split']
        seams = n2
    e = area_patch.open_area(name)
    _apply_walk_materials(context, name, e)
    ov = np.array(e.wob.nav_v)
    orig_holes = [(ov[loop], ov[loop][:, 2].mean()) for loop, a, _ in
                  navmesh.holes(e.wob.nav_v, [f[:3] for f in e.wob.nav_f]) if a < 50]

    def allow(loop):
        c = V[loop].mean(axis=0)
        return not any(abs(c[2] - hz) < 1.5 and area_patch._in_simple_poly(c, P) for P, hz in orig_holes)
    got = nav_edit.fill_holes(V, faces, e.wall_tris(), e.visible_steep_tris(), allow)
    for tris, owner in got:
        for t in tris:
            faces.append(tuple(t))
            room.append(room[owner])
            f1.append(1)
            f2.append(1)
    _write_nav_object(ob, V, faces, room, f1, f2)
    return [f'szwy: {seams0} -> {seams}; złączone wierzchołki: {st["welded"]}, podzielone krawędzie: {st["split"]}, '
            f'załatane dziury: {len(got)}',
            'pozostałe szwy (zachodzące na siebie trójkąty) popraw ręcznie: „Sprawdź nawigację”, usuń zachodzące '
            'trójkąty i dorysuj nowe (zaznacz krawędzie, F)'], []


def nav_generate(context, name, selected=True):
    """navigation over walkable collision ground that has none: the selected collision faces, or (selected=False)
    the whole map like open_hatched.py (also switches off invisible barriers)"""
    nob = _nav_object(context, name)
    wob_ = _walk_object(context, name)
    if nob is None or wob_ is None:
        return None, ['potrzebne są obiekty kolizji i nawigacji — wczytaj obszar z zaznaczoną „Kolizja” i „Nawigacja”']
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    e, report, problems, _ = prepare_edit(context, name, context.scene.w1_follow_terrain,
                                          context.scene.w1_auto_collision, 'always')
    if problems:
        return None, problems
    before = len(e.wob.nav_f)
    out = []
    if selected:
        sel = np.zeros(len(wob_.data.polygons), dtype=bool)
        wob_.data.polygons.foreach_get('select', sel)
        polyfaces = _walk_poly_faces(wob_, e)
        faces = sorted({j for k in np.where(sel)[0] for j in polyfaces[k]})
        if not faces:
            return None, ['zaznacz w trybie edycji ściany kolizji (ziemię), na których ma powstać nawigacja']
        rep = e.open_unwalkable(faces=faces, only_connected=False, min_zone=0.5, keep_hole_area=0.0)
        out.append(f'zaznaczone ściany kolizji: {len(faces)}')
    else:
        bar = e.remove_invisible_barriers()
        out.append(f'niewidzialne bariery wyłączone: {len(bar)}')
        rep = e.open_unwalkable()
        out.append(f'zmienione rodzaje kolizji w Blenderze: {_walk_to_blender(context, name, e)} ścian')
    st = getattr(e, 'stitch_stats', {})
    added = len(e.wob.nav_f) - before
    if added <= 0:
        if st.get('dropped'):
            return out + [f'nic nie dobudowano: powstały kawałek ({st["dropped"]} trójkątów) nie styka się z istniejącą '
                          'nawigacją — zaznacz ziemię aż do jej krawędzi'], []
        return out + ['nic nie dobudowano: zaznaczona ziemia ma już nawigację albo nie jest do chodzenia '
                      '(rodzaj kolizji: czerwony / szary — zmień na „Ziemia”)'], []
    _nav_to_blender(nob, e)
    out.append(f'dobudowano {added} trójkątów nawigacji (razem {len(e.wob.nav_f)}, {len(e.wob.rooms)} pokojów)')
    if st.get('dropped'):
        out.append(f'pominięte kawałki niepołączone z resztą: {st["dropped"]} trójkątów')
    return out, []


# ---------------------------------------------------------------------------------------------------------------
# switching the area of the adventure

def djinni_title():
    """title of the D'jinni main window ('[no module loaded] - ...' when no module is open), None if not running.
    D'jinni can show an extra untitled window that Windows reports as the main one: look at all its windows."""
    try:
        import drzewa
        titles = [t for t in drzewa.djinni_titles() if "d'jinni" in t.lower()]
        if titles:
            return titles[0]
    except Exception:
        pass
    try:
        # tasklist prints in the console code page (Polish letters in other windows' titles): never decode as UTF-8
        out = subprocess.run(['tasklist', '/v', '/fo', 'csv', '/fi', 'imagename eq djinni!.exe'], capture_output=True,
                             creationflags=0x08000000).stdout.decode('mbcs', errors='replace')
    except OSError:
        return None
    rows = [r for r in out.splitlines() if r.lower().startswith('"djinni')]
    return rows[0].split('","')[-1].strip('"') if rows else None


def switch_tileset(adv, area, tileset, original):
    """tileset != original: put the last export (OUTDIR\\<tileset>) INTO the .adv and point the area at it
    (the game reads .set/.oct/.wob only from BIF or the module, see area_embed.py).
    tileset == original: point the area back and drop the embedded model."""
    import area_embed
    title = djinni_title()
    if title is not None and 'no module' not in title.lower():
        return [f'D\'jinni ma otwarty moduł ("{title}") — najpierw Close Module']
    hdr, resl = gff.read_erf(adv)
    if not any(t == 2012 and n.lower() == area.lower() for n, t, d in resl):
        return [f'brak obszaru {area} w {adv}']
    os.makedirs(BACKUP, exist_ok=True)
    bak = os.path.join(BACKUP, os.path.splitext(os.path.basename(adv))[0] + time.strftime('_przed_terenem_%H%M%S.adv'))
    shutil.copyfile(adv, bak)
    tmp = adv + '.tmp'
    if tileset == original:
        cur = next(gff.read(d)[2]['Tileset'] for n, t, d in resl if t == 2012 and n.lower() == area.lower())
        new = []                       # repoint, then drop the embedded copy of the edited model
        for n, t, d in resl:
            if t == 2012 and n.lower() == area.lower():
                ft, ver, a = gff.read(d)
                a['Tileset'] = original
                d = gff.write(a, ft, ver)
            if n.lower() == cur.lower() and cur.lower() != original.lower() and t in area_embed.TYPES.values():
                continue
            new.append((n, t, d))
        gff.write_erf(tmp, hdr, new)
        msg = [f'{area}.are Tileset: {cur} -> {original}', f'usunięto z przygody model {cur}']
    else:
        folder = os.path.join(OUTDIR, tileset)
        try:
            files = {ext: open(os.path.join(folder, f'{tileset}.{ext}'), 'rb').read() for ext in area_embed.TYPES
                     if ext not in area_embed.OPTIONAL or os.path.exists(os.path.join(folder, f'{tileset}.{ext}'))}
        except OSError:
            return [f'brak zapisanego terenu w {folder} — najpierw „Zapisz teren do gry”']
        msg = area_embed.embed(adv, tmp, files, tileset, area)
    os.replace(tmp, adv)
    return msg + [f'kopia: {bak}']


# ---------------------------------------------------------------------------------------------------------------
# new maps (nowa_mapa.py): a height grid edited in Blender, everything else rebuilt from it. Each map has its own
# config _eksperyment\mapy\<name>.json (tileset, size, rim, entry, area, transition in the valley).

PYTHON = shutil.which('python')      # the system Python (numpy); Blender's own one is not used for the build
os.environ['PYTHONIOENCODING'] = 'utf-8'   # its messages (Polish letters) come back readable, not cp1250
PAKIETY = (('numpy', 'numpy'), ('scipy', 'scipy'), ('PIL', 'pillow'))   # (import, pip name) the build needs


def _err(p):
    """last line of a failed script's error; a missing Python package -> say which button installs it"""
    last = ((p.stderr or '').strip().splitlines() or ['?'])[-1]
    if 'ModuleNotFoundError' in last:
        last += ' — brakuje dodatku Pythona: kliknij „Sprawdź dodatki Pythona” (sekcja 4)'
    return last


def python_check(install):
    """the system Python the build runs on: numpy / scipy / Pillow there? install=True: pip install --user the missing.
    Run from the user's own Blender, so the packages land where the user's programs see them"""
    if not PYTHON:
        return ['nie znaleziono Pythona (python.exe w PATH) — zainstaluj Pythona 3 z python.org, zaznacz „Add to PATH”']
    code = ('import importlib' + chr(10) + f'for m in {[m for m, _ in PAKIETY]!r}:' + chr(10)
            + '    try: importlib.import_module(m)' + chr(10) + '    except ImportError: print(m)')
    p = subprocess.run([PYTHON, '-c', code], capture_output=True, text=True, encoding='utf-8', errors='replace',
                       creationflags=0x08000000, timeout=120)
    brak = [m for m in p.stdout.split() if m]
    if not brak:
        return [f'Python {PYTHON}: wszystkie dodatki są (numpy, scipy, Pillow) — narzędzia map zadziałają']
    names = [pip for m, pip in PAKIETY if m in brak]
    if not install:
        return [f'brakuje: {", ".join(names)}']
    p = subprocess.run([PYTHON, '-m', 'pip', 'install', '--user'] + names, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', creationflags=0x08000000, timeout=900)
    if p.returncode != 0:
        return ['instalacja nie powiodła się: ' + _err(p)]
    return [f'zainstalowano: {", ".join(names)}'] + python_check(False)


def _map(context):
    """-> (config name, nowa_mapa module set up for it, tileset, output dir, heights file)"""
    import nowa_mapa as nm
    name = context.scene.w1_mapa.strip().lower()
    cfg = nm.load_config(name)
    ts = nm.TILESET
    out = os.path.join(OUTDIR, ts)
    return name, nm, cfg, ts, out, os.path.join(out, f'{ts}_wysokosci.npy')


def _newmap_object(context, ts):
    return next((o for o in context.scene.objects if o.get('w1_newmap') and o.get('w1_area') == ts
                 and o.type == 'MESH'), None)


def import_newmap(context):
    try:
        name, nm, cfg, NEWMAP, NEWMAP_DIR, HEIGHTS = _map(context)
    except OSError as ex:
        return None, [f'brak konfiguracji mapy: {ex}']
    if bpy.data.collections.get(f'W1 {NEWMAP}'):
        return None, [f'mapa {NEWMAP} jest już wczytana (kolekcja „W1 {NEWMAP}”) — usuń ją, jeśli chcesz od nowa']
    if not os.path.exists(HEIGHTS) and cfg.get('SOURCE'):
        p = subprocess.run([PYTHON, os.path.join(TOOLS, 'teren_import.py'), name], capture_output=True, text=True, encoding='utf-8', errors='replace',
                           cwd=TOOLS, creationflags=0x08000000, timeout=900)
        if p.returncode != 0:
            return None, ['import terenu nie powiódł się: ' + _err(p)]
    if os.path.exists(HEIGHTS):
        H = np.load(HEIGHTS)
        src = HEIGHTS
    else:
        _, _, _, H = nm.grid(nm.STEP)
        src = 'wzór z nowa_mapa.py (plik wysokości jeszcze nie istnieje)'
    n = H.shape[0]
    c = np.linspace(-nm.HALF, nm.HALF, n)
    X, Y = np.meshgrid(c, c)
    V = np.stack([X.ravel(), Y.ravel(), H.ravel()], -1)
    F = nm.grid_faces(n)
    uv = (V[:, :2] / nm.TEX_REPEAT)[F.reshape(-1)]
    root = _collection(f'W1 {NEWMAP}', context.scene.collection)
    root['w1_area'] = NEWMAP
    ob = _mesh_object(f'{NEWMAP} teren ({cfg.get("AREA", name)}, {n}x{n})', V, F, root,
                      uvs={'UV_tekstura': np.column_stack([uv[:, 0], 1.0 - uv[:, 1]])})
    ob['w1_area'], ob['w1_kind'], ob['w1_newmap'], ob['w1_n'] = NEWMAP, 'trimesh', 1, n
    mat = _material(f'w1 {nm.GRASS} -', nm.GRASS, None, color=(0.4, 0.6, 0.3, 1))
    ob.data.materials.append(mat)
    notes = []
    context.scene.cursor.location = OFFSET[:3]          # 3D cursor on the map (roads / trees start at it)
    if str(cfg.get('SOURCE', '')).lower().endswith('.npz') and os.path.exists(cfg['SOURCE']):
        with np.load(cfg['SOURCE']) as d:                # the mesh the map was built from: hidden, the map is edited
            srcob = context.scene.objects.get(str(d['name']))
        if srcob is not None and srcob is not ob:
            srcob.hide_set(True)
            notes.append(f'teren źródłowy „{srcob.name}” schowany (dalej edytujesz „{ob.name}”)')
    return [f'wczytano {n}x{n} wierzchołków ({src})'] + notes + ['edytuj tylko wysokość (Z); nie dodawaj ani nie '
                                                                 'usuwaj wierzchołków'], []


def rebuild_newmap(context, tol=0.01):
    """Blender grid -> heights .npy -> nowa_mapa.py --config --heights (system Python) -> OUTDIR\\<tileset>\\*"""
    name, nm, cfg, NEWMAP, NEWMAP_DIR, HEIGHTS = _map(context)
    ob = _newmap_object(context, NEWMAP)
    if ob is None:
        return None, [f'najpierw „Wczytaj mapę” ({name})']
    import w1_mapa_blender
    if w1_mapa_blender.terrain_moved(ob):           # masks follow the object, roads do not -> grass off the roads
        return None, ['teren jest przesunięty / przeskalowany — najpierw „Przywróć teren na miejsce” '
                      '(panel „drogi, trawa, drzewa”)']
    n = int(ob['w1_n'])
    me = ob.data
    if len(me.vertices) != n * n:
        return None, [f'siatka ma {len(me.vertices)} wierzchołków zamiast {n * n} — wierzchołków nie wolno dodawać '
                      'ani usuwać']
    co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3).astype(np.float64)
    c = np.linspace(-nm.HALF, nm.HALF, n)
    X, Y = np.meshgrid(c, c)
    notes = []
    dxy = np.abs(co[:, :2] - np.stack([X.ravel(), Y.ravel()], -1)).max()
    if dxy > tol:
        notes.append(f'wierzchołki przesunięte w poziomie do {dxy:.2f} m — liczy się tylko wysokość (Z)')
    H = co[:, 2].reshape(n, n)
    if not PYTHON:
        return None, ['nie znaleziono systemowego Pythona (python.exe w PATH)']
    os.makedirs(NEWMAP_DIR, exist_ok=True)
    np.save(HEIGHTS, H)
    import w1_mapa_blender                # roads / grass masks / trees of the scene -> the map config first
    notes += w1_mapa_blender.save_to_config(context)
    t0 = time.time()
    p = subprocess.run([PYTHON, os.path.join(TOOLS, 'nowa_mapa.py'), NEWMAP_DIR, '--config', name, '--heights', HEIGHTS],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=TOOLS, creationflags=0x08000000, timeout=900)
    if p.returncode != 0:
        return None, ['budowa nie powiodła się: ' + _err(p)]
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    return notes + lines + [f'wysokość {H.min():.1f}..{H.max():.1f} m, czas {time.time() - t0:.0f} s'], []


def _slug(text):
    import unicodedata, re
    t = unicodedata.normalize('NFKD', text.replace('ł', 'l').replace('Ł', 'L')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '_', t.lower()).strip('_') or 'mapa'


def _scene_objects(prefixes):
    return [o for o in bpy.context.scene.objects
            if any(_slug(o.name).startswith(p) for p in prefixes) and o.type in ('MESH', 'CURVE', 'EMPTY')]


def _object_points(ob):
    """world points of a curve / mesh in their order (curves evaluated to a polyline)"""
    import mathutils
    if ob.type == 'EMPTY':
        return [ob.matrix_world.translation.copy()]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    pts = [ob.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return pts


def _terrain_npz(ob, path):
    """the selected terrain like bl_teren_do_npy.py: world vertices, per-vertex uv, colour map pixels"""
    me = ob.data
    co = np.zeros(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get('co', co)
    mw = np.array(ob.matrix_world)
    world = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    uv = np.zeros((len(me.vertices), 2))
    if me.uv_layers.active:
        lu = np.zeros(len(me.loops) * 2, np.float64)
        me.uv_layers.active.data.foreach_get('uv', lu)
        lv = np.zeros(len(me.loops), np.int64)
        me.loops.foreach_get('vertex_index', lv)
        cnt = np.bincount(lv, minlength=len(me.vertices)).astype(float)
        for k in range(2):
            uv[:, k] = np.bincount(lv, lu.reshape(-1, 2)[:, k], minlength=len(me.vertices)) / np.maximum(cnt, 1)
    pix = np.zeros((0, 0, 3), np.float32)
    for m in me.materials:
        nodes = m.node_tree.nodes if m and m.node_tree else []
        img = next((n.image for n in nodes if n.type == 'TEX_IMAGE' and n.image and n.image.size[0] > 0), None)
        if img:
            im = img.copy()
            if max(im.size) > 2048:
                im.scale(2048, 2048)
            wd, ht = im.size
            a = np.zeros(wd * ht * 4, np.float32)
            im.pixels.foreach_get(a)
            pix = a.reshape(ht, wd, 4)[::-1, :, :3] * 255.0
            bpy.data.images.remove(im)
            break
    np.savez(path, world=world, uv=uv, image=np.array(''), name=np.array(ob.name), pixels=pix)
    return world


def build_map_from_object(context, title):
    """One button: the selected terrain mesh (a regular height grid, real size in metres) -> map config
    mapy\\<tileset>.json (size, mountains around, navigation limits, water and entrance from scene objects,
    a free transition spot in the valley at install) -> teren_import.py -> nowa_mapa.py. Then 'Wstaw mapę'.
    Scene objects read (names, any case, with or without Polish letters):
      Strumień...  curve or mesh: the stream from the spring to the mouth (vertex order)
      Jezioro...   any object: lake = its bounding box (centre, radius = half the longer side, level = its height)
      Wejście...   empty or any object: arrival point (otherwise the flattest spot near the middle)"""
    import json
    ob = context.active_object
    if ob is None or ob.type != 'MESH' or len(ob.data.vertices) < 100:
        return None, ['zaznacz obiekt terenu (siatka mapy wysokości)']
    if not title.strip():
        return None, ['wpisz nazwę mapy']
    if not PYTHON:
        return None, ['nie znaleziono systemowego Pythona (python.exe w PATH)']
    area = _slug(title)[:16]
    # tileset: reuse the config of this area, otherwise a free 'zt_xxx'
    mapy = os.path.join(TOOLS, 'mapy')
    old = None
    taken = set()
    for fn in os.listdir(mapy):
        if fn.endswith('.json'):
            with open(os.path.join(mapy, fn), encoding='utf-8-sig') as fh:
                c = json.load(fh)
            taken.add(c.get('TILESET', fn[:-5]))
            if c.get('AREA') == area:
                old = c
    if old:
        ts = old['TILESET']
    else:
        a = (area.replace('_', '') + 'xxx')[:3]
        ts = next(t for t in [f'zt_{a}'] + [f'zt_{a[:2]}{k}' for k in range(10)] if t not in taken)
    out = os.path.join(OUTDIR, ts)
    os.makedirs(out, exist_ok=True)
    src = os.path.join(out, f'{ts}_zrodlo.npz')
    world = _terrain_npz(ob, src)
    lo, hi = world.min(axis=0), world.max(axis=0)
    c = (lo + hi) / 2
    hx, hy = (hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2
    zmin = float(lo[2])
    gory_w = 18.0
    need = max(hx, hy) + gory_w + 6
    half = next((h for h in (64.0, 128.0, 256.0) if h >= need), None)
    if half is None:
        return None, [f'teren za duży: {2 * hx:.0f} x {2 * hy:.0f} m (mapa do 512 m, z górami dookoła ok. 460 m terenu)']
    to_model = lambda p: [round(float(p[0] - c[0]), 1), round(float(p[1] - c[1]), 1)]
    notes = [f'teren {2 * hx:.0f} x {2 * hy:.0f} m, wysokość {lo[2]:.1f}..{hi[2]:.1f} m -> mapa {2 * half:.0f} m, '
             f'model {ts}, obszar {area}']
    # entrance
    ent_obs = _scene_objects(('wejscie',))
    if ent_obs:
        entry = to_model(ent_obs[0].matrix_world.translation)
        notes.append(f'wejście z obiektu „{ent_obs[0].name}”')
    else:
        # flattest spot (height spread within 6 m) in the middle third of the terrain
        n = len(world)
        k = np.random.RandomState(1).choice(n, min(n, 4000), replace=False)
        best = None
        for p in world[k]:
            if abs(p[0] - c[0]) > hx * 0.6 or abs(p[1] - c[1]) > hy * 0.6:
                continue
            d = np.hypot(world[:, 0] - p[0], world[:, 1] - p[1]) < 6
            s = float(world[d, 2].std())
            if best is None or s < best[0]:
                best = (s, p)
        entry = to_model(best[1] if best else c)
        notes.append(f'wejście: najbardziej płaskie miejsce koło środka {entry} (obiekt „Wejście” to zmieni)')
    cfg = dict(old or {})
    cfg.update({
        '_opis': f'{title}: zbudowana przyciskiem „Zbuduj mapę z zaznaczonego terenu” z obiektu {ob.name} '
                 f'({bpy.data.filepath or "niezapisany .blend"})',
        'TILESET': ts, 'HALF': half, 'TILE': half / 2, 'ROOM': 16.0 if half <= 64 else 32.0, 'LM_DENSITY': 4,
        'SMOOTH': 0.8, 'MESH_ERR': 0.2, 'NAV_ERR': 0.4, 'RIM_START': half - 14, 'RIM_END': half - 2, 'RIM_H': 0.0,
        'NAV_RADIUS': half - 8, 'MAX_SLOPE_NZ': 0.72, 'NAV_RECT': [round(hx + 2, 1), round(hy + 2, 1)],
        'ENTRY': entry, 'SOURCE': src, 'SOURCE_SKALA': 1.0, 'GORY': {'wysokosc': 22.0, 'szerokosc': gory_w},
        'GRASS': cfg.get('GRASS', 'pdg_trawa_01'), 'ROCK': cfg.get('ROCK', 'mg_rock01'),
        'TEX_REPEAT': cfg.get('TEX_REPEAT', 6.0), 'AREA': area, 'NAME': title.strip(),
        'MODUL': cfg.get('MODUL') or f'mapa_{area}'})     # own module (mapa_ prefix: never an existing adventure)
    # water from scene objects
    st_obs, lk_obs = _scene_objects(('strumien',)), _scene_objects(('jezioro',))
    cfg.pop('WODA', None)
    if st_obs or lk_obs:
        woda = {'szerokosc': [3.0, 5.0], 'glebokosc': 0.45, 'spadek': 0.01, 'brzeg': 2.0}
        if st_obs:
            pts = [to_model(p) for p in _object_points(st_obs[0])]
            woda['strumien'] = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
            notes.append(f'strumień z „{st_obs[0].name}”: {len(woda["strumien"])} punktów')
        if lk_obs:
            o = lk_obs[0]
            bb = np.array([o.matrix_world @ __import__('mathutils').Vector(v) for v in o.bound_box])
            lc = (bb.min(0) + bb.max(0)) / 2
            r = float(max(np.ptp(bb[:, 0]), np.ptp(bb[:, 1])) / 2)
            woda['jezioro'] = {'srodek': to_model(lc), 'promien': round(max(r, 2.0), 1), 'glebokosc': 1.4,
                               'poziom': round(float(lc[2] - zmin), 2)}
            notes.append(f'jezioro z „{o.name}”: promień {r:.1f} m, poziom {lc[2]:.2f} m')
        if 'strumien' in woda and 'jezioro' in woda:
            woda['strumien'].append(woda['jezioro']['srodek'])     # the stream must end inside the lake
        cfg['WODA'] = woda
    with open(os.path.join(mapy, f'{ts}.json'), 'w', encoding='utf-8') as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    t0 = time.time()
    for args in ([os.path.join(TOOLS, 'teren_import.py'), ts],
                 [os.path.join(TOOLS, 'nowa_mapa.py'), out, '--config', ts, '--heights',
                  os.path.join(out, f'{ts}_wysokosci.npy')]):
        p = subprocess.run([PYTHON] + args, capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=TOOLS, creationflags=0x08000000,
                           timeout=1200)
        if p.returncode != 0:
            return None, notes + ['budowa nie powiodła się: ' + _err(p)]
        notes += [l for l in p.stdout.splitlines() if l.strip() and not l.startswith('mapa koloru')]
    context.scene.w1_mapa = ts
    notes.append(f'gotowe w {time.time() - t0:.0f} s; teraz „Wczytaj mapę” (teren do dróg, trawy i drzew), '
                 f'potem „Zbuduj moduł {cfg["MODUL"]}.adv”')
    return notes, []


def install_newmap(context, adv):
    """add_obszar.py on the adventure (area, transitions, model, lightmaps); backup first; D'jinni closed"""
    name, nm, cfg, NEWMAP, NEWMAP_DIR, HEIGHTS = _map(context)
    title = djinni_title()
    if title is not None and 'no module' not in title.lower():
        return [f'D\'jinni ma otwarty moduł ("{title}") — najpierw Close Module']
    if not os.path.exists(os.path.join(NEWMAP_DIR, f'{NEWMAP}.mdb')):
        return [f'brak zbudowanej mapy {NEWMAP} — najpierw „Przebuduj mapę”']
    os.makedirs(BACKUP, exist_ok=True)
    bak = os.path.join(BACKUP, os.path.splitext(os.path.basename(adv))[0] + time.strftime(f'_przed_{name}_%H%M%S.adv'))
    shutil.copyfile(adv, bak)
    tmp = adv + '.tmp'
    p = subprocess.run([PYTHON, os.path.join(TOOLS, 'add_obszar.py'), adv, tmp, NEWMAP_DIR, '--config', name],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=TOOLS, creationflags=0x08000000, timeout=600)
    if p.returncode != 0 or not os.path.exists(tmp):
        return ['wstawianie nie powiodło się: ' + _err(p)]
    os.replace(tmp, adv)
    return [l for l in p.stdout.splitlines() if l.strip()] + [f'kopia: {bak}']


# ---------------------------------------------------------------------------------------------------------------
# UI

class W1_OT_import(bpy.types.Operator):
    bl_idname = 'w1.import_area'
    bl_label = 'Wczytaj obszar'
    bl_description = 'Wczytuje oficjalny model obszaru z plików gry'

    def execute(self, context):
        s = context.scene
        if bpy.data.collections.get(f'W1 {s.w1_area.strip().lower()}'):
            self.report({'ERROR'}, f'Obszar {s.w1_area} jest już wczytany (kolekcja „W1 {s.w1_area}”) — '
                                   'usuń ją, jeśli chcesz wczytać od nowa')
            return {'CANCELLED'}
        try:
            stats, dt = import_area(context, s.w1_area.strip().lower(), s.w1_textures, s.w1_far_lod,
                                    s.w1_walkmesh, s.w1_nav, s.w1_trees, s.w1_from_last)
        except KeyError as ex:
            self.report({'ERROR'}, f'Nie ma takiego modelu w grze: {ex}')
            return {'CANCELLED'}
        context.view_layer.update()
        setup_views(context, s.w1_area.strip().lower())
        # the save name follows the loaded map, so saving cannot overwrite another map's edit by accident
        s.w1_new_name = default_new_name(s.w1_area.strip().lower())
        self.report({'INFO'}, f'Wczytano {stats["obiekty"]} obiektów, {stats["wierzcholki"]} wierzchołków ({dt:.1f} s); '
                              f'źródło: {stats["zrodlo"]}; nazwa zapisu: {s.w1_new_name}')
        s.w1_last_report = f'wczytano: {stats["zrodlo"]}'
        return {'FINISHED'}


class W1_OT_view(bpy.types.Operator):
    bl_idname = 'w1.setup_view'
    bl_label = 'Wróć do widoku mapy'
    bl_description = ('Widok z góry na całą wczytaną mapę i zasięg kamery 0,1 m – 20 km. „Wczytaj obszar” robi to sam; '
                      'przydaje się, gdy zgubisz się w widoku albo mapa wygląda na pociętą')

    def execute(self, context):
        if not setup_views(context, context.scene.w1_area.strip().lower()):
            self.report({'ERROR'}, 'Najpierw wczytaj obszar')
            return {'CANCELLED'}
        return {'FINISHED'}


class W1_OT_export(bpy.types.Operator):
    bl_idname = 'w1.export_area'
    bl_label = 'Zapisz teren do gry'
    bl_description = 'Zapisuje przesunięte wierzchołki jako nowy model (z kolizją i nawigacją)'

    def execute(self, context):
        s = context.scene
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            report, problems = export_area(context, s.w1_area.strip().lower(), s.w1_new_name.strip().lower(),
                                           s.w1_install, s.w1_follow_terrain, s.w1_auto_collision)
        except AssertionError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        if problems:
            for p in problems[:10]:
                self.report({'ERROR'}, p)
            return {'CANCELLED'}
        for line in report:
            self.report({'INFO'}, line)
        s.w1_last_report = ' | '.join(report)
        return {'FINISHED'}


class W1_OT_switch(bpy.types.Operator):
    bl_idname = 'w1.switch_tileset'
    bl_label = 'Wstaw teren do przygody'
    bl_description = ('Wkłada ostatnio zapisany teren do pliku .adv i ustawia go obszarowi; robi kopię zapasową. '
                      'D\'jinni nie może mieć otwartego modułu')
    restore: BoolProperty(default=False)

    def execute(self, context):
        s = context.scene
        original = s.w1_area.strip().lower()
        tileset = original if self.restore else s.w1_new_name.strip().lower()
        msg = switch_tileset(s.w1_adv, s.w1_adv_area.strip(), tileset, original)
        level = {'ERROR'} if len(msg) == 1 else {'INFO'}
        for line in msg:
            self.report(level, line)
        return {'FINISHED'} if level == {'INFO'} else {'CANCELLED'}


class W1_OT_newmap_import(bpy.types.Operator):
    bl_idname = 'w1.newmap_import'
    bl_label = 'Wczytaj mapę'
    bl_description = 'Siatka wysokości wybranej nowej mapy jako obiekt do edycji (pierwszy raz: import terenu źródłowego)'

    def execute(self, context):
        report, problems = import_newmap(context)
        for p in problems:
            self.report({'ERROR'}, p)
        if problems:
            return {'CANCELLED'}
        context.view_layer.update()
        setup_views(context, _map(context)[3])
        for line in report:
            self.report({'INFO'}, line)
        return {'FINISHED'}


class W1_OT_newmap_from_object(bpy.types.Operator):
    bl_idname = 'w1.newmap_from_object'
    bl_label = 'Zbuduj mapę z zaznaczonego terenu'
    bl_description = ('Zaznaczony teren (siatka mapy wysokości w metrach) -> cała mapa: model, kolizja, nawigacja, '
                      'lightmapy, mapa, góry dookoła; woda z obiektów „Strumień…” / „Jezioro…”, start z „Wejście…”. '
                      'Potem „Wstaw mapę do przygody”')

    def execute(self, context):
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        return _run(self, context, build_map_from_object, context.scene.w1_newmap_title)


class W1_OT_newmap_rebuild(bpy.types.Operator):
    bl_idname = 'w1.newmap_rebuild'
    bl_label = 'Przebuduj mapę'
    bl_description = 'Z wysokości siatki buduje model, kolizję, nawigację i lightmapy (ok. 2 min)'

    def execute(self, context):
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            report, problems = rebuild_newmap(context)
        except (AssertionError, subprocess.TimeoutExpired) as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        for p in problems:
            self.report({'ERROR'}, p)
        if problems:
            return {'CANCELLED'}
        for line in report:
            self.report({'INFO'}, line)
        context.scene.w1_last_report = ' | '.join(report)
        return {'FINISHED'}


def build_module(context):
    """the built map -> its OWN module (C:\\Users\\Public\\Documents\\The Witcher\\<MODUL>.adv, one area, start at the
    map's entry): modul\\budowa_modulu.py, then the config's PO_MODULE scripts (e.g. placeables of the map)"""
    name, nm, cfg, NEWMAP, NEWMAP_DIR, HEIGHTS = _map(context)
    modul = (cfg.get('MODUL') or '').strip()
    if not modul:
        return [f'w mapy\\{name}.json brak klucza "MODUL" (nazwa pliku modułu, np. "ziarno_prawdy")']
    if not os.path.exists(os.path.join(NEWMAP_DIR, f'{NEWMAP}.mdb')):
        return [f'brak zbudowanej mapy {NEWMAP} — najpierw „Przebuduj mapę”']
    title = djinni_title()
    if title is not None and modul.lower() in title.lower():
        return [f'D\'jinni ma otwarty moduł {modul} — najpierw Close Module']
    out = []
    for args in [[os.path.join(TOOLS, 'modul', 'budowa_modulu.py'), '--config', name, '--nazwa', modul]] + \
                [[os.path.join(TOOLS, s), '--config', name] for s in cfg.get('PO_MODULE', [])]:
        p = subprocess.run([PYTHON] + args, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           cwd=TOOLS, creationflags=0x08000000, timeout=900)
        if p.returncode != 0:
            return [f'{os.path.basename(args[0])}: ' + _err(p)]
        out += [l for l in p.stdout.splitlines() if l.strip()][-1:]
    tmp = os.path.join(__import__('sciezki').MODULY, f'{modul}.adv.obszar')
    if os.path.exists(tmp):
        os.remove(tmp)
    return out + [f'gotowe: moduł {modul}.adv (uruchom w grze)']


class W1_OT_module_build(bpy.types.Operator):
    bl_idname = 'w1.module_build'
    bl_label = 'Zbuduj moduł tej mapy'
    bl_description = ('Zbudowana mapa -> jej WŁASNY moduł (plik .adv z kluczem MODUL w pliku mapy), z obiektami; '
                      'najpierw „Przebuduj mapę”')

    def execute(self, context):
        msg = build_module(context)
        level = {'ERROR'} if len(msg) == 1 else {'INFO'}
        for line in msg:
            self.report(level, line)
        return {'FINISHED'} if level == {'INFO'} else {'CANCELLED'}


class W1_OT_newmap_install(bpy.types.Operator):
    bl_idname = 'w1.newmap_install'
    bl_label = 'Wstaw mapę do przygody'
    bl_description = 'Obszar, przejścia, model i lightmapy do pliku .adv (kopia zapasowa); D\'jinni bez otwartego modułu'

    def execute(self, context):
        msg = install_newmap(context, context.scene.w1_adv)
        level = {'ERROR'} if len(msg) == 1 else {'INFO'}
        for line in msg:
            self.report(level, line)
        return {'FINISHED'} if level == {'INFO'} else {'CANCELLED'}


def _run(op, context, fn, *args):
    try:
        report, problems = fn(context, *args)
    except (AssertionError, ValueError) as ex:
        op.report({'ERROR'}, str(ex))
        return {'CANCELLED'}
    for p in problems:
        op.report({'ERROR'}, p)
    if problems:
        return {'CANCELLED'}
    for line in report:
        op.report({'INFO'}, line)
    context.scene.w1_last_report = ' | '.join(report)
    return {'FINISHED'}


class W1_OT_python_check(bpy.types.Operator):
    bl_idname = 'w1.python_check'
    bl_label = 'Sprawdź dodatki Pythona'
    bl_description = ('Budowa map działa w osobnym Pythonie (python.exe) i potrzebuje dodatków numpy, scipy, Pillow: '
                      'sprawdza je i instaluje brakujące (raz na komputer, potrzebny internet)')

    def execute(self, context):
        msg = python_check(install=True)
        bad = msg[0].startswith(('nie znaleziono', 'instalacja nie'))
        for line in msg:
            self.report({'ERROR'} if bad else {'INFO'}, line)
        return {'CANCELLED'} if bad else {'FINISHED'}


class W1_OT_nav_check(bpy.types.Operator):
    bl_idname = 'w1.nav_check'
    bl_label = 'Sprawdź nawigację'
    bl_description = ('Zaznacza w trybie edycji miejsca, gdzie postać stanie jak przed ścianą: szwy (trójkąty stykają się '
                      'bez wspólnej krawędzi), krawędzie z 3+ trójkątami i odcięte kawałki')

    def execute(self, context):
        return _run(self, context, nav_check, context.scene.w1_area.strip().lower())


class W1_OT_nav_fix(bpy.types.Operator):
    bl_idname = 'w1.nav_fix'
    bl_label = 'Napraw nawigację'
    bl_description = ('Łączy wierzchołki leżące obok siebie, dzieli krawędzie w punktach styku i łata małe dziury, '
                      'w których nic nie stoi (dziur z oryginału — studnie, posągi — nie rusza)')

    def execute(self, context):
        return _run(self, context, nav_fix, context.scene.w1_area.strip().lower())


class W1_OT_nav_generate(bpy.types.Operator):
    bl_idname = 'w1.nav_generate'
    bl_label = 'Dobuduj nawigację na zaznaczonej ziemi'
    bl_description = ('Zaznacz w obiekcie kolizji (tryb edycji) ściany ziemi; powstanie na nich nawigacja połączona '
                      'z istniejącą. Ziemia musi mieć rodzaj „do chodzenia” (zielony)')
    whole: BoolProperty(default=False)

    def execute(self, context):
        return _run(self, context, nav_generate, context.scene.w1_area.strip().lower(), not self.whole)


class W1_OT_collision_set(bpy.types.Operator):
    bl_idname = 'w1.collision_set'
    bl_label = 'Rodzaj kolizji'
    bl_description = 'Ustawia rodzaj kolizji zaznaczonym ścianom obiektu kolizji (tryb edycji)'
    mat: bpy.props.IntProperty(default=0)

    def execute(self, context):
        import bmesh
        ob = context.object
        if ob is None or ob.get('w1_kind') != 'aabb' or ob.mode != 'EDIT':
            self.report({'ERROR'}, 'wejdź w tryb edycji obiektu kolizji (walkmesh) i zaznacz ściany')
            return {'CANCELLED'}
        slot = _slots_for(ob, [self.mat])[self.mat]
        bm = bmesh.from_edit_mesh(ob.data)
        n = 0
        for f in bm.faces:
            if f.select:
                f.material_index = slot
                n += 1
        bmesh.update_edit_mesh(ob.data)
        label = _surfacemats().get(self.mat, ('?',))[0]
        self.report({'INFO'}, f'{n} ścian -> {self.mat} {label}')
        return {'FINISHED'}


class W1_PT_panel(bpy.types.Panel):
    bl_label = 'Wiedźmin 1 — teren'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'

    def draw(self, context):
        s = context.scene
        col = self.layout.column()
        col.label(text='1. Wczytanie')
        col.prop(s, 'w1_area')
        row = col.row()
        row.prop(s, 'w1_textures')
        row.prop(s, 'w1_far_lod')
        row = col.row()
        row.prop(s, 'w1_walkmesh')
        row.prop(s, 'w1_nav')
        col.prop(s, 'w1_trees')
        col.prop(s, 'w1_from_last')
        col.operator('w1.import_area', icon='IMPORT')
        col.operator('w1.setup_view', icon='VIEW_CAMERA')
        col.operator('w1m.obiekt_z_gry', icon='DUPLICATE')
        col.separator()
        col.label(text='Nawigacja i kolizja')
        col.operator('w1.nav_check', icon='VIEWZOOM')
        col.operator('w1.nav_fix', icon='AUTOMERGE_ON')
        col.operator('w1.nav_generate', icon='MOD_TRIANGULATE').whole = False
        col.operator('w1.nav_generate', text='Otwórz całą mapę (zakreskowane)', icon='WORLD').whole = True
        col.label(text='Rodzaj kolizji zaznaczonych ścian:')
        row = col.row(align=True)
        row.operator('w1.collision_set', text='Ziemia').mat = 1
        row.operator('w1.collision_set', text='Ściana').mat = 2
        row.operator('w1.collision_set', text='Brak').mat = 0
        col.separator()
        col.label(text='2. Zapis (przesuwanie i usuwanie, bez dodawania)')
        col.prop(s, 'w1_new_name')
        col.prop(s, 'w1_follow_terrain')
        col.prop(s, 'w1_auto_collision')
        col.prop(s, 'w1_install')
        col.operator('w1.export_area', icon='EXPORT')
        if s.w1_last_report:
            box = col.box()
            for part in s.w1_last_report.split(' | '):
                box.label(text=part)
        col.separator()
        col.label(text='3. Przygoda (zamknij moduł w D\'jinni)')
        col.prop(s, 'w1_adv')
        col.prop(s, 'w1_adv_area')
        col.operator('w1.switch_tileset', icon='FILE_REFRESH').restore = False
        col.operator('w1.switch_tileset', text='Przywróć oryginalny model', icon='LOOP_BACK').restore = True
        col.separator()
        col.label(text='4. Własna mapa (nie z gry)')
        col.operator('w1.python_check', icon='CHECKMARK')
        col.prop(s, 'w1_newmap_title')
        col.operator('w1.newmap_from_object', icon='MESH_GRID')
        col.label(text='albo mapa już zrobiona (mapy\\<nazwa>.json):')
        col.prop(s, 'w1_mapa')
        col.operator('w1.newmap_import', icon='IMPORT')
        col.operator('w1.newmap_rebuild', icon='MOD_BUILD')
        try:
            modul = (_map(context)[2].get('MODUL') or '').strip()
        except Exception:
            modul = ''
        box = col.box()
        if modul:
            box.label(text=f'Moduł tej mapy: {modul}.adv', icon='FILE_BLEND')
            box.operator('w1.module_build', text=f'Zbuduj moduł {modul}.adv', icon='EXPORT')
        else:
            box.label(text='Ta mapa nie ma własnego modułu (MODUL)', icon='INFO')
        adv = os.path.basename(s.w1_adv) or 'przygody'
        box.operator('w1.newmap_install', text=f'Dodaj jako obszar do {adv}', icon='FILE_REFRESH')


PROPS = {
    'w1_area': StringProperty(name='Model', default='l08_mod', description='Oficjalny model obszaru (Tileset w .are)'),
    'w1_textures': BoolProperty(name='Tekstury', default=True),
    'w1_far_lod': BoolProperty(name='LOD daleki', default=True),
    'w1_walkmesh': BoolProperty(name='Kolizja', default=True),
    'w1_nav': BoolProperty(name='Nawigacja', default=True),
    'w1_trees': BoolProperty(name='Drzewa (podgląd)', default=True),
    'w1_from_last': BoolProperty(name='Dalej od ostatniego zapisu', default=True,
                                 description='Jeśli mapa była już zapisana (_obszary\\zw_<mapa>), wczytuje jej stan: '
                                             'przesunięcia, usunięcia, kolizję i nawigację'),
    'w1_new_name': StringProperty(name='Nowa nazwa', default='zw_l08', description='Nazwa nowego modelu (do 15 znaków)'),
    'w1_follow_terrain': BoolProperty(name='Sąsiednie kawałki terenu idą za zmianą', default=True),
    'w1_auto_collision': BoolProperty(name='Usuń kolizję usuniętych obiektów', default=True,
                                      description='Wyłącza ściany walkmesha leżące na usuniętych kawałkach'),
    'w1_install': BoolProperty(name='Kopia modelu w Data\\Meshes', default=False,
                               description='Niepotrzebne do gry (teren idzie do .adv); tylko kopia .mdb do podglądu'),
    'w1_adv': StringProperty(name='Przygoda', subtype='FILE_PATH',
                             default=__import__('sciezki').PRZYGODA),
    'w1_adv_area': StringProperty(name='Obszar', default='kaer_morhen'),
    'w1_last_report': StringProperty(default=''),
    'w1_newmap_title': StringProperty(name='Nazwa mapy', default='',
                                      description='Nazwa obszaru w grze, np. „Górska przełęcz”; ta sama nazwa = '
                                                  'przebudowa tej samej mapy'),
    'w1_mapa': StringProperty(name='Mapa', default='zt_isl',
                              description='Nazwa konfiguracji z _eksperyment\\mapy (zt_pag = Pagórki, zt_isl = Islandia)'),
}
CLASSES = (W1_OT_import, W1_OT_view, W1_OT_export, W1_OT_switch, W1_OT_newmap_from_object, W1_OT_newmap_import,
           W1_OT_newmap_rebuild,
           W1_OT_newmap_install, W1_OT_module_build, W1_OT_python_check, W1_OT_nav_check, W1_OT_nav_fix, W1_OT_nav_generate, W1_OT_collision_set, W1_PT_panel)


def register():
    for k, p in PROPS.items():
        setattr(bpy.types.Scene, k, p)
    for c in CLASSES:
        bpy.utils.register_class(c)
    import w1_npc_blender                 # characters panel (imports this module, so not at the top)
    w1_npc_blender.register()
    import w1_mapa_blender                # section 5: roads, grass, trees of our new maps
    w1_mapa_blender.register()
    import w1_pozy_blender                # character poses set by hand on the map -> the game
    w1_pozy_blender.register()
    import w1_oczy_blender                # Sims-like eye sliders on a character work file
    w1_oczy_blender.register()
    import w1_dom_blender                 # 'Dom niemożliwy': room sizes / textures of the impossible house, rebuild, install
    w1_dom_blender.register()
    if _on_load_workspace not in bpy.app.handlers.load_post:     # msgbus is cleared when a file opens
        bpy.app.handlers.load_post.append(_on_load_workspace)
    bpy.app.timers.register(_subscribe_workspace, first_interval=0.5)


def register_kreator():
    """samodzielny kreator: tylko właściwości sceny + sekcja map (drogi, drzewa, strefy, zapis); bez paneli warsztatu
    (postacie, pozy, oczy, dom, budowa modułu systemowym Pythonem)"""
    for k, p in PROPS.items():
        if not hasattr(bpy.types.Scene, k):
            setattr(bpy.types.Scene, k, p)
    import w1_mapa_blender
    w1_mapa_blender.register()


def unregister_kreator():
    import w1_mapa_blender
    w1_mapa_blender.unregister()
    for k in PROPS:
        if hasattr(bpy.types.Scene, k):
            delattr(bpy.types.Scene, k)


def unregister():
    bpy.msgbus.clear_by_owner(_WS_OWNER)
    if _on_load_workspace in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_workspace)
    import w1_dom_blender
    w1_dom_blender.unregister()
    import w1_oczy_blender
    w1_oczy_blender.unregister()
    import w1_pozy_blender
    w1_pozy_blender.unregister()
    import w1_mapa_blender
    w1_mapa_blender.unregister()
    import w1_npc_blender
    w1_npc_blender.unregister()
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    for k in PROPS:
        delattr(bpy.types.Scene, k)
