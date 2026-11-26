"""Blender part for Witcher 1 characters (sidebar tab 'Wiedźmin', panel 'Wiedźmin 1 — postacie').

Import: the skeleton of cm_<x> becomes an armature (one bone per node except the root and the skin nodes; bone
rest matrix = node world @ C, C turns the node's X axis into the bone's Y axis), every mesh node an object parented
to it with an Armature modifier: skins with their vertex groups (bind pose = rest pose), rigid trimeshes (eyes,
teeth, shadow proxies) with one group = their own node. Model space = Blender space (armature at the origin).
Objects carry 'w1_part' (node name) and 'w1_kind'; texture names are in 'w1_tex' / 'w1_normalmap'.
Export (npc_write.py) takes every mesh object parented to the armature, so shapes, UVs, weights and topology
may change and new objects may be added."""
import os, re, sys, math
import numpy as np
import bpy
from bpy.props import StringProperty, BoolProperty, IntProperty
from mathutils import Matrix
import npc, w1res
import w1_blender as wb

C_AXES = np.array([[0.0, 1.0, 0.0, 0.0], [-1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
TRANSPARENT = ('transparency', 'hair', 'trans')


def _variant(name, body, head):
    """cr_x_c1 -> cr_x_c<body>, cr_x_g1 -> cr_x_g<head> when that texture exists"""
    if not name:
        return name
    alt = re.sub(r'_([cg])1(?=(_[a-z])?$)', lambda mt: f'_{mt.group(1)}{body if mt.group(1) == "c" else head}', name)
    return alt if alt != name and wb.res().has(alt, w1res.T_DDS) else name


def _image(name):
    """game texture (BIF / cache) or one of our own exported characters (_postacie\\*\\tekstury\\<name>.npy)"""
    img = wb._image(name)
    if img or not name:
        return img
    import glob
    for p in glob.glob(os.path.join(wb.TOOLS, '_postacie', '*', 'tekstury', f'{name.lower()}.npy')):
        a = np.load(p).astype(np.float32) / 255.0
        h, w = a.shape[:2]
        img = bpy.data.images.new(name.lower(), w, h, alpha=True)
        img.pixels.foreach_set(np.flipud(a).ravel())           # stored top-down, Blender rows go bottom-up
        img.pack()
        return img
    return None


def _char_material(key, diffuse, normalmap, shader):
    mat = bpy.data.materials.get(key)
    if mat:
        return mat
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Roughness'].default_value = 0.7
    img = _image(diffuse)
    if img:
        t = wb._tex_node(nt, img, 'UV_tekstura', -500, 300)
        t.label = 'tex'
        nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
        if any(s in shader for s in TRANSPARENT):
            nt.links.new(t.outputs['Alpha'], bsdf.inputs['Alpha'])
            if hasattr(mat, 'blend_method'):
                mat.blend_method = 'CLIP' if bpy.app.version < (4, 2, 0) else 'HASHED'
            if hasattr(mat, 'surface_render_method'):
                mat.surface_render_method = 'DITHERED'
    nimg = _image(normalmap)
    if nimg:
        nimg.colorspace_settings.name = 'Non-Color'
        t = wb._tex_node(nt, nimg, 'UV_tekstura', -500, -50)
        t.label = 'normalmap'          # kept for reference; not linked (packing of the game's normal maps unknown)
    mat['w1_tex'] = diffuse or ''
    mat['w1_normalmap'] = normalmap or ''
    return mat


def _bone_length(c, b):
    kids = [k for k in c.bones if k.parent is b]
    best = 0.0
    x = b.world[:3, 0]
    for k in kids:
        dv = k.world[:3, 3] - b.world[:3, 3]
        best = max(best, float(dv @ x))
    return min(max(best, 0.03), 0.4)


def import_character(context, name, body=1, head=1, textures=True, shadows=False):
    r = wb.res()
    cr = name.strip().lower()
    cm, sets, text = npc.composite(r, cr) if r.has(cr, w1res.T_MDB) else (cr, [], '')
    c = npc.load(r, cm)
    root_name = f'W1 {c.name}'
    assert root_name not in bpy.data.collections, f'kolekcja {root_name} już jest — usuń ją albo otwórz nową scenę'
    coll = wb._collection(root_name, context.scene.collection)
    coll['w1_cm'], coll['w1_cr'] = c.name, cr if cr != c.name else ''
    coll['w1_body'], coll['w1_head'] = int(body), int(head)
    shadow_coll = wb._collection(f'cienie {c.name}', coll)

    skins = {p.number for p in c.parts if p.kind == 'skin'}
    arm = bpy.data.armatures.new(f'szkielet {c.name}')
    arm.display_type = 'STICK'
    aob = bpy.data.objects.new(f'szkielet {c.name}', arm)
    coll.objects.link(aob)
    aob['w1_cm'] = c.name
    aob.show_in_front = True
    context.view_layer.objects.active = aob
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = {}
    for b in c.bones[1:]:
        if b.number in skins:
            continue
        eb = arm.edit_bones.new(b.name)
        eb.head = (0, 0, 0)
        eb.tail = (0, _bone_length(c, b), 0)
        eb.matrix = Matrix((b.world @ C_AXES).tolist())
        ebs[b.name] = eb
    for b in c.bones[1:]:
        if b.name in ebs and b.parent is not None and b.parent.name in ebs:
            ebs[b.name].parent = ebs[b.parent.name]
    bpy.ops.object.mode_set(mode='OBJECT')

    report = []
    for p in c.parts:
        v, nrm = c.rest_vertices(p)
        is_shadow = p.kind == 'trimesh' and (not c.texture(p) or p.name.lower().startswith('shadowbone'))
        uvs = {}
        corner = p.faces.reshape(-1)
        # one uv set: the texture's; two: uv1 = texture (tangents follow it), uv0 = second map (AO), as uv0 is the
        # lightmap set of area meshes
        for k, uv in enumerate(p.uvs[:2]):
            uname = 'UV_tekstura' if k == len(p.uvs[:2]) - 1 else 'UV_ao'
            uvs[uname] = np.column_stack([uv[corner, 0], 1.0 - uv[corner, 1]])
        ob = wb._mesh_object(p.name, v, p.faces, shadow_coll if is_shadow else coll, uvs=uvs)
        ob.location = (0, 0, 0)
        me = ob.data
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        if nrm is not None:
            if hasattr(me, 'use_auto_smooth'):                       # Blender < 4.1
                me.use_auto_smooth = True
            me.normals_split_custom_set_from_vertices(nrm.tolist())
        ob['w1_part'], ob['w1_kind'], ob['w1_cm'] = p.name, p.kind, c.name
        ob.parent = aob
        for bname, (ids, ws) in c.vertex_groups(p).items():
            if bname not in arm.bones:
                continue
            g = ob.vertex_groups.new(name=bname)
            for i, w in zip(ids.tolist(), ws.tolist()):
                g.add([i], w, 'ADD')
        mod = ob.modifiers.new('szkielet', 'ARMATURE')
        mod.object = aob
        diffuse = _variant(c.texture(p, 'tex'), body, head)
        normalmap = _variant(c.texture(p, 'normalmap'), body, head)
        shader = next((l.split()[1] for l in p.shader if l.startswith('shader ')), '')
        ob['w1_tex'], ob['w1_normalmap'], ob['w1_shader'] = diffuse, normalmap, shader
        # names as in the model (_c1 / _g1: the engine swaps in the appearance row's BODY/HEAD_VERSION)
        ob['w1_tex_model'], ob['w1_normalmap_model'] = c.texture(p, 'tex'), c.texture(p, 'normalmap')
        if textures and not is_shadow:
            me.materials.append(_char_material(f'w1 {diffuse or p.name}', diffuse, normalmap, shader))
        if is_shadow:
            ob.display_type = 'WIRE'
            ob.hide_render = True
        report.append(f'{p.name}: {len(p.verts)} w., {len(p.faces)} tr.')
    if not shadows:
        lc = wb._find_layer_collection(context.view_layer.layer_collection, shadow_coll.name)
        if lc:
            lc.exclude = True
    return [f'{c.name}: {len(arm.bones)} kości, {len(c.parts)} siatek'], []


# ---------------------------------------------------------------------------------------------------------------
# export

OUTDIR = os.path.join(wb.TOOLS, '_postacie')
NAME_RE = re.compile(r'^[a-z][a-z0-9_]{1,9}$')


def _char_collection(context):
    cols = [c for c in bpy.data.collections if c.get('w1_cm')]
    ob = context.object
    if ob is not None:
        for c in cols:
            if ob.name in c.all_objects:
                return c
    if len(cols) == 1:
        return cols[0]
    raise ValueError('zaznacz obiekt postaci (w scenie jest kilka postaci albo żadnej)' if cols else
                     'najpierw wczytaj postać')


def _armature(coll):
    arms = [o for o in coll.all_objects if o.type == 'ARMATURE']
    assert arms, f'brak szkieletu w kolekcji {coll.name}'
    return arms[0]


def _part_objects(coll, arm):
    return [o for o in coll.all_objects if o.type == 'MESH' and o.parent is arm]


class _Evaluated:
    """with _Evaluated(context, ob) as me: mesh with the object's modifiers except Armature (rest shape),
    triangulated; valid only inside the block"""
    def __init__(self, context, ob):
        self.context, self.ob = context, ob

    def __enter__(self):
        ob = self.ob
        self.mods = [m for m in ob.modifiers if m.type == 'ARMATURE' and m.show_viewport]
        for m in self.mods:
            m.show_viewport = False
        self.tri = ob.modifiers.new('_w1_trojkaty', 'TRIANGULATE')
        if hasattr(self.tri, 'keep_custom_normals'):
            self.tri.keep_custom_normals = True
        self.context.view_layer.update()
        self.ev = ob.evaluated_get(self.context.evaluated_depsgraph_get())
        return self.ev.to_mesh()

    def __exit__(self, *exc):
        self.ev.to_mesh_clear()
        self.ob.modifiers.remove(self.tri)
        for m in self.mods:
            m.show_viewport = True
        self.context.view_layer.update()


def _image_of(ob, slot):
    mat = ob.active_material
    if not mat or not mat.use_nodes:
        return None
    nodes = [n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image]
    for n in nodes:
        if n.label == slot:
            return n.image
    if slot == 'tex':
        for n in nodes:
            if any(l.to_socket.name == 'Base Color' for l in n.outputs['Color'].links):
                return n.image
    return None


def _is_game_image(img):
    p = bpy.path.abspath(img.filepath or '')
    return (not img.is_dirty and not img.packed_file and p and
            os.path.normcase(os.path.dirname(os.path.abspath(p))) == os.path.normcase(os.path.abspath(wb.CACHE)))


def _texture(ob, slot, new_textures, prefix, replace):
    """texture name for the model's shader line, or None = keep; edited / own images -> new name + pixels"""
    img = _image_of(ob, slot)
    if img is None:
        return None
    key = 'w1_tex' if slot == 'tex' else 'w1_normalmap'
    if _is_game_image(img):
        if img.name.lower() == str(ob.get(key, '')).lower():
            # unchanged. Replacing the original: keep the model's _c1/_g1 name (the official appearance rows swap in
            # their variant). New look: the variant's own name — the engine builds the swapped name from RACE
            # ('%s_c%d'), and cr_<new>_c<k> does not exist (2026-10-23 test: c1 shown instead of c2)
            return (ob.get(key + '_model') if replace else ob.get(key)) or None
        return img.name.lower()
    if img.name in new_textures:
        return new_textures[img.name][0]
    tname = f'{prefix}_t{len(new_textures) + 1}' + ('n' if slot == 'normalmap' else '')
    w, h = img.size
    assert w and h, f'obraz {img.name} jest pusty'
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = np.flipud(px.reshape(h, w, 4))                       # Blender rows go bottom-up
    new_textures[img.name] = (tname, np.clip(np.round(px * 255), 0, 255).astype(np.uint8))
    return tname


def _mesh_data(context, ob, arm, bone_index):
    with _Evaluated(context, ob) as me:
        nv, nl = len(me.vertices), len(me.loops)
        assert nl, f'{ob.name}: pusta siatka'
        co = np.empty(nv * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3).astype(float)
        lv = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', lv)
        ln = np.empty(nl * 3, np.float32)
        if hasattr(me, 'corner_normals'):
            me.corner_normals.foreach_get('vector', ln)
        else:
            me.calc_normals_split()
            me.loops.foreach_get('normal', ln)
        ln = ln.reshape(-1, 3).astype(float)
        uvl = me.uv_layers.get('UV_tekstura') or me.uv_layers.active
        problems = []
        uv = np.zeros((nl, 2))
        tan = sign = None
        ao = me.uv_layers.get('UV_ao')
        uv_ao = None
        if ao is not None and ao != uvl:
            u = np.empty(nl * 2, np.float32); ao.data.foreach_get('uv', u); uv_ao = u.reshape(-1, 2).astype(float)
        if uvl is not None:
            u = np.empty(nl * 2, np.float32); uvl.data.foreach_get('uv', u); uv = u.reshape(-1, 2).astype(float)
            try:
                me.calc_tangents(uvmap=uvl.name)
                t = np.empty(nl * 3, np.float32); me.loops.foreach_get('tangent', t)
                s = np.empty(nl, np.float32); me.loops.foreach_get('bitangent_sign', s)
                tan, sign = t.reshape(-1, 3).astype(float), s.astype(float)
            except RuntimeError as ex:
                problems.append(f'{ob.name}: styczne nie policzone ({ex})')
        else:
            problems.append(f'{ob.name}: brak mapy UV')
        ls = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_start', ls)
        tris = ls[:, None] + np.arange(3)[None, :]
        # weights: 4 strongest deform bones per vertex
        gname = {g.index: g.name for g in ob.vertex_groups}
        slots = np.full((nv, 4), -1, np.int64)
        weights = np.zeros((nv, 4))
        for v in me.vertices:
            ws = sorted(((g.weight, bone_index[gname[g.group]]) for g in v.groups
                         if g.weight > 1e-4 and gname.get(g.group) in bone_index), reverse=True)[:4]
            for j, (w, b) in enumerate(ws):
                slots[v.index, j], weights[v.index, j] = b, w
    M = np.array(arm.matrix_world.inverted() @ ob.matrix_world)
    R = M[:3, :3]
    Rn = np.linalg.inv(R).T
    co = co @ R.T + M[:3, 3]
    ln = ln @ Rn.T
    ln /= np.maximum(np.linalg.norm(ln, axis=1), 1e-9)[:, None]
    if tan is not None:
        tan = tan @ R.T
        tan -= ln * (tan * ln).sum(1)[:, None]
        tan /= np.maximum(np.linalg.norm(tan, axis=1), 1e-9)[:, None]
        # game: T = dP/du, B = dP/dv in the game's uv; Blender's bitangent follows its flipped v
        bin_ = -sign[:, None] * np.cross(ln, tan)
    # split vertices by (position, normal, uv); normals compared to ~0.6 degrees (Blender stores them compressed)
    cols = [lv, np.round(ln * 100), np.round(uv * 1e5)] + ([] if uv_ao is None else [np.round(uv_ao * 1e5)])
    key = np.column_stack(cols).astype(np.int64)
    uniq, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    src = lv[first]
    game_uv = lambda a: np.column_stack([a[first, 0], 1.0 - a[first, 1]])
    uvs = [game_uv(uv)] if uv_ao is None else [game_uv(uv_ao), game_uv(uv)]
    part = dict(verts=co[src], normals=ln[first], uvs=uvs,
                faces=inv[tris], slots=slots[src], weights=weights[src],
                tangents=None if tan is None else tan[first], binormals=None if tan is None else bin_[first])
    return part, problems


def export_character(context, new_name, replace=False):
    coll = _char_collection(context)
    base_cm, base_cr = coll['w1_cm'], coll.get('w1_cr', '')
    arm = _armature(coll)
    if replace:
        cm, cr, prefix = base_cm, base_cr, base_cm
    else:
        new_name = new_name.strip().lower()
        if not NAME_RE.match(new_name) or re.search(r'_[cg]\d', new_name):
            return [], ['nazwa: 2–10 znaków a-z 0-9 _, bez „_c1”/„_g1” (np. zw_straz)']
        if not base_cr:
            return [], ['nowy wygląd wymaga modelu wczytanego jako cr_<x> (z animacjami)']
        cm, cr, prefix = f'cm_{new_name}', f'cr_{new_name}', new_name
    bones = [b.name for b in arm.data.bones]
    bone_index = {b: i for i, b in enumerate(bones)}
    parts, problems, new_textures = [], [], {}
    for ob in sorted(_part_objects(coll, arm), key=lambda o: o.name):
        kind = ob.get('w1_kind', 'skin')
        name = ob.get('w1_part') or re.sub(r'[^A-Za-z0-9_]', '_', ob.name)[:60]
        part, probs = _mesh_data(context, ob, arm, bone_index)
        problems += probs
        part.update(name=name, kind=kind, bones=bones)
        if kind == 'skin' and (part['weights'].sum(1) <= 0).any():
            n0 = int((part['weights'].sum(1) <= 0).sum())
            problems.append(f'{ob.name}: {n0} wierzchołków bez wag kości — „Wagi z oryginału” albo Ctrl+P → '
                            'With Automatic Weights')
            continue
        part['tex'] = _texture(ob, 'tex', new_textures, prefix, replace)
        part['normalmap'] = _texture(ob, 'normalmap', new_textures, prefix, replace)
        if ob.get('w1_shader') == 'stara_tekstura' and part['tex']:
            # the old material: diffuse in the texture slot, no shader lines (Triss's hair part; npc_write.py)
            part['legacy_tex'] = part['tex']
            part['shader'] = ['shader skin_n', f'texture tex {part["tex"]}']   # replaced by the empty record
        elif ob.get('w1_shader') == 'transparency_2ps' and not ob.get('w1_part') and part['tex']:
            # alpha-tested parts (hair cards, lashes) of new meshes: the game's skin transparency shader
            part['shader'] = ['shader transparency_2ps', f'texture texture0 {part["tex"]}']
        elif ob.get('w1_shader') == 'skin_n_rim_ao' and not ob.get('w1_part') and part['tex']:
            # the official characters' skin shader: rim light on the silhouette + ambient occlusion map. With plain
            # skin_n an imported character looked flat and blue-grey next to Eskel in dim light (2026-10-23 test).
            # The AO map: Eskel's own (cr_eskel1_c1_a) is missing from the game files too — the engine uses its default
            from npc_write import FLAT_NORMAL
            part['shader'] = ['shader skin_n_rim_ao', f'texture tex {part["tex"]}',
                              f'bumpmap normalmap {part.get("normalmap") or FLAT_NORMAL}',
                              f'float rim_power {float(ob.get("w1_rim_power", 1.0)):.1f}',
                              f'float rim_intensity {float(ob.get("w1_rim_intensity", 1.0)):.1f}',
                              f'texture ambOcclMap {ob.get("w1_ao", "cr_eskel1_c1_a")}']
        elif ob.get('w1_shader') == 'skin_nrimaoenv' and not ob.get('w1_part') and part['tex']:
            # eyes: Geralt's eye settings (rim 3, AO am_oko_1, cube_eye_1, reflection 2.5) on the SKINNED variant of
            # the env shader. His own 'norm_env_rim_ao' is for rigid nodes (his eyes are separate bone-attached
            # meshes): on a skin it ignored the weights and drew Fia's eyes floating beside her head (v20 test)
            from npc_write import FLAT_NORMAL
            part['shader'] = ['shader skin_nrimaoenv', f'texture tex {part["tex"]}',
                              f'bumpmap normalmap {part.get("normalmap") or FLAT_NORMAL}',
                              f'float rim_power {float(ob.get("w1_rim_power", 3.0)):.1f}',
                              f'float rim_intensity {float(ob.get("w1_rim_intensity", 1.0)):.1f}',
                              f'texture ambOcclMap {ob.get("w1_ao", "am_oko_1")}',
                              f'texture envmap {ob.get("w1_env", "cube_eye_1")}',
                              f'float reflectionStrength {float(ob.get("w1_reflection", 2.5)):.1f}']
        parts.append(part)
    if problems:
        return [], problems
    import npc_write
    r = wb.res()
    base = r.get(base_cm, w1res.T_MDB)
    known = {p.name for p in npc.Character(base, base_cm).parts}
    for part in parts:
        if part['name'] not in known and not part['normalmap']:
            part['normalmap'] = npc_write.FLAT_NORMAL
            new_textures['__plaski__'] = (npc_write.FLAT_NORMAL, npc_write.flat_normal())
    try:
        data, rep = npc_write.build(base, cm, parts, base_cm)
    except (AssertionError, ValueError) as ex:
        return [], [str(ex)]
    out = os.path.join(OUTDIR, prefix)
    os.makedirs(os.path.join(out, 'tekstury'), exist_ok=True)
    for f in os.listdir(os.path.join(out, 'tekstury')):
        os.remove(os.path.join(out, 'tekstury', f))
    open(os.path.join(out, f'{cm}.mdb'), 'wb').write(data)
    if not replace:
        _, _, text = npc.composite(r, base_cr)
        text = re.sub(rf'\b{re.escape(base_cm)}\b', cm, text)
        text = re.sub(rf'\b{re.escape(base_cr)}\b', cr, text)
        open(os.path.join(out, f'{cr}.mdb'), 'wb').write(text.encode('latin1'))
    for img_name, (tname, px) in new_textures.items():
        np.save(os.path.join(out, 'tekstury', f'{tname}.npy'), px)
    import json
    json.dump(dict(mode='podmiana' if replace else 'nowy', base_cm=base_cm, base_cr=base_cr, cm=cm, cr=cr,
                   label=prefix if prefix.startswith('zw_') else f'zw_{prefix}', body=int(coll.get('w1_body', 1)), head=int(coll.get('w1_head', 1)),
                   textures=sorted(t for t, _ in new_textures.values())),
              open(os.path.join(out, 'postac.json'), 'w', encoding='utf-8'), indent=1)
    return [f'zapisano {out}: {cm} ({len(data)} B), {len(new_textures)} nowych tekstur'] + rep, []


def install_character(context, adv, name, replace, utc):
    """npc_install.py (system Python: DDS + .adv) on the adventure; backup first; D'jinni closed"""
    import subprocess, shutil, time
    coll = _char_collection(context)
    prefix = coll['w1_cm'] if replace else name.strip().lower()
    folder = os.path.join(OUTDIR, prefix)
    if not os.path.exists(os.path.join(folder, 'postac.json')):
        return [], [f'brak zapisu w {folder} — najpierw „Zapisz postać”']
    title = wb.djinni_title()
    if title is not None and 'no module' not in title.lower():
        return [], [f'D\'jinni ma otwarty moduł ("{title}") — najpierw Close Module']
    if not wb.PYTHON:
        return [], ['nie znaleziono systemowego Pythona (python.exe w PATH)']
    os.makedirs(wb.BACKUP, exist_ok=True)
    bak = os.path.join(wb.BACKUP, os.path.splitext(os.path.basename(adv))[0] + time.strftime(f'_przed_{prefix}_%H%M%S.adv'))
    shutil.copyfile(adv, bak)
    tmp = adv + '.tmp'
    args = [wb.PYTHON, os.path.join(wb.TOOLS, 'npc_install.py'), adv, tmp, folder] + (['--utc', utc] if utc.strip() else [])
    p = subprocess.run(args, capture_output=True, text=True, cwd=wb.TOOLS, creationflags=0x08000000, timeout=600)
    if p.returncode != 0 or not os.path.exists(tmp):
        return [], ['wstawianie nie powiodło się: ' + (p.stderr.strip().splitlines() or ['?'])[-1]]
    os.replace(tmp, adv)
    return [l for l in p.stdout.splitlines() if l.strip()] + [f'kopia: {bak}'], []


def weights_from_original(context):
    """selected meshes (new clothes etc.): parent to the character's armature, Armature modifier, every vertex
    takes the weights of the nearest vertex of the character's skins"""
    from mathutils.kdtree import KDTree
    coll = _char_collection(context)
    arm = _armature(coll)
    src = [o for o in _part_objects(coll, arm) if o.get('w1_kind') == 'skin' and o.get('w1_part')]
    targets = [o for o in context.selected_objects if o.type == 'MESH' and o not in src]
    if not targets:
        return [], ['zaznacz nowe siatki (nie oryginalne skóry)']
    pts, wts = [], []
    for o in src:
        mw = o.matrix_world
        names = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            pts.append(mw @ v.co)
            wts.append([(names[g.group], g.weight) for g in v.groups if g.weight > 0])
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    for o in targets:
        mw = o.matrix_world.copy()
        if o.parent is not arm:
            o.parent = arm
            o.matrix_world = mw
        for g in list(o.vertex_groups):
            if g.name in arm.data.bones:
                o.vertex_groups.remove(g)
        groups = {}
        for v in o.data.vertices:
            _, i, _ = kd.find(mw @ v.co)
            for bname, w in wts[i]:
                g = groups.get(bname) or groups.setdefault(bname, o.vertex_groups.new(name=bname))
                g.add([v.index], w, 'REPLACE')
        if not any(m.type == 'ARMATURE' for m in o.modifiers):
            o.modifiers.new('szkielet', 'ARMATURE').object = arm
        o['w1_kind'] = 'skin'
        if o.name not in coll.all_objects:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
    return [f'{len(targets)} siatek: wagi z {len(src)} skór postaci'], []


# ---------------------------------------------------------------------------------------------------------------
# UI

class W1_OT_npc_import(bpy.types.Operator):
    bl_idname = 'w1.npc_import'
    bl_label = 'Wczytaj postać'
    bl_description = 'Wczytuje szkielet, siatki z wagami i tekstury modelu postaci (cr_* z appearance.2da albo cm_*)'

    def execute(self, context):
        s = context.scene
        return wb._run(self, context, import_character, s.w1_npc_name, s.w1_npc_body, s.w1_npc_head,
                       s.w1_textures, s.w1_npc_shadows)


class W1_OT_npc_weights(bpy.types.Operator):
    bl_idname = 'w1.npc_weights'
    bl_label = 'Wagi z oryginału dla zaznaczonych'
    bl_description = ('Nowe siatki (ubranie, broń, włosy): podpina pod szkielet postaci, każdy wierzchołek bierze wagi '
                      'najbliższego wierzchołka oryginalnych skór')

    def execute(self, context):
        return wb._run(self, context, weights_from_original)


class W1_OT_npc_export(bpy.types.Operator):
    bl_idname = 'w1.npc_export'
    bl_label = 'Zapisz postać'
    bl_description = ('Zapisuje wszystkie siatki podpięte pod szkielet (kształt, UV, wagi, nowe siatki, zmienione '
                      'tekstury) do _eksperyment\\_postacie\\<nazwa>')

    def execute(self, context):
        s = context.scene
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        return wb._run(self, context, export_character, s.w1_npc_new, s.w1_npc_replace)


class W1_OT_npc_install(bpy.types.Operator):
    bl_idname = 'w1.npc_install'
    bl_label = 'Wstaw postać do przygody'
    bl_description = ('Model, tekstury (DDS) i wiersz appearance.2da do pliku przygody (kopia zapasowa w backup); '
                      'opcjonalnie ustawia wygląd szablonu .utc')

    def execute(self, context):
        s = context.scene
        return wb._run(self, context, install_character, s.w1_adv, s.w1_npc_new, s.w1_npc_replace, s.w1_npc_utc)


class W1_PT_npc(bpy.types.Panel):
    bl_label = 'Wiedźmin 1 — postacie'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        s = context.scene
        col = self.layout.column()
        col.label(text='1. Wczytanie')
        col.prop(s, 'w1_npc_name')
        row = col.row()
        row.prop(s, 'w1_npc_body')
        row.prop(s, 'w1_npc_head')
        col.prop(s, 'w1_npc_shadows')
        col.operator('w1.npc_import', icon='ARMATURE_DATA')
        col.separator()
        col.label(text='Nowe siatki')
        col.operator('w1.npc_weights', icon='MOD_VERTEX_WEIGHT')
        col.separator()
        col.label(text='2. Zapis')
        col.prop(s, 'w1_npc_replace')
        if not s.w1_npc_replace:
            col.prop(s, 'w1_npc_new')
        col.operator('w1.npc_export', icon='EXPORT')
        col.separator()
        col.label(text='3. Przygoda (zamknij moduł w D\'jinni)')
        col.prop(s, 'w1_adv')
        col.prop(s, 'w1_npc_utc')
        col.operator('w1.npc_install', icon='FILE_REFRESH')
        if s.w1_last_report:
            box = col.box()
            for part in s.w1_last_report.split(' | ')[:12]:
                box.label(text=part)


PROPS = {
    'w1_npc_name': StringProperty(name='Model', default='cr_guard1',
                                  description='cr_<x> (kolumna RACE w appearance.2da) albo cm_<x>'),
    'w1_npc_body': IntProperty(name='Ciało', default=1, min=1, max=9, description='BODY_VERSION: tekstury _c<k>'),
    'w1_npc_head': IntProperty(name='Głowa', default=1, min=1, max=9, description='HEAD_VERSION: tekstury _g<k>'),
    'w1_npc_shadows': BoolProperty(name='Bryły cienia (shadowbone)', default=False),
    'w1_npc_new': StringProperty(name='Nowa nazwa', default='zw_postac',
                                 description='2–10 znaków: powstaną cm_<nazwa>, cr_<nazwa> i wiersz zw_<nazwa> w '
                                             'appearance.2da'),
    'w1_npc_replace': BoolProperty(name='Podmień oryginał w przygodzie', default=False,
                                   description='Zapis pod nazwą oryginału (cm_<x>): w tej przygodzie zmieni się każda '
                                               'postać z tym modelem; bez nowego wiersza appearance.2da'),
    'w1_npc_utc': StringProperty(name='Szablon .utc', default='',
                                 description='Opcjonalnie: szablon postaci w przygodzie (np. nasz_milen), który '
                                             'dostanie nowy wygląd'),
}
CLASSES = (W1_OT_npc_import, W1_OT_npc_weights, W1_OT_npc_export, W1_OT_npc_install, W1_PT_npc)


def register():
    for k, p in PROPS.items():
        setattr(bpy.types.Scene, k, p)
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    for k in PROPS:
        delattr(bpy.types.Scene, k)
