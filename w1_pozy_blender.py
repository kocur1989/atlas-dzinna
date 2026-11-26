r"""Blender panel 'Wiedźmin 1 — pozy postaci' (2026-11-17, first: Vereena sitting on the dolphin of Nivellen's
fountain). The user sets a pose by eye on the map, Claude / poza_instaluj.py puts it into the game exactly.
  1. Postaw postać na mapie   the character (its work .blend from _postacie\pozy.json: armature with the game's
                              bones + textured body) appended into this scene where it stands in the module
  2. by hand                  G / R on the armature (Object Mode) = where it is; Pose Mode: bend the bones
  3. Zapisz pozę              world matrices of every bone -> _postacie\pozy\<tag>__<name>.json
  4. Wstaw pozę do gry        poza_instaluj.py: animation + action + the NPC moved, in the map's module
  Poza spoczynkowa clears the bones' pose (not the place)."""
import json, math, os, subprocess, sys
import numpy as np
import bpy
from bpy.props import StringProperty, EnumProperty, BoolProperty
from mathutils import Matrix

TOOLS = os.path.dirname(os.path.abspath(__file__))
REJESTR = os.path.join(TOOLS, '_postacie', 'pozy.json')
POZY = os.path.join(TOOLS, '_postacie', 'pozy')
KATALOG = r'C:\Users\Public\Documents\The Witcher'
C_AXES_INV = np.linalg.inv(np.array([[0.0, 1.0, 0.0, 0.0], [-1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0],
                                     [0.0, 0.0, 0.0, 1.0]]))


def _rejestr():
    return json.load(open(REJESTR, encoding='utf-8'))


def _postacie(self, context):
    try:
        return [(k, v['nazwa'], k) for k, v in _rejestr().items()]
    except OSError:
        return [('', '(brak _postacie\\pozy.json)', '')]


def _coll_name(tag):
    return f'Poza {tag}'


def _armature(tag):
    c = bpy.data.collections.get(_coll_name(tag))
    return next((o for o in c.all_objects if o.type == 'ARMATURE'), None) if c else None


def _gdzie_stoi(tag, modul):
    """the NPC's action point in the module: (x, y, z, model rotation deg about z: 0 = facing +y / north) or None"""
    sys.path.insert(0, TOOLS)
    import gff, math
    short = tag[5:] if tag.startswith('nasz_') else tag
    _, res = gff.read_erf(os.path.join(KATALOG, modul + '.adv'))
    for n, t, d in res:
        if t != 2023:
            continue
        g = gff.read(d)[2]
        for a in g['ActPtList'] if 'ActPtList' in g else []:
            if a['Region'] == f'action_{short}':
                yaw = 2 * math.degrees(math.atan2(a['OrientationZ'], a['OrientationW']))
                return a['PositionX'], a['PositionY'], a['PositionZ'], yaw
    return None


def _ziemia(context, x, y, z_default=0.0):
    """height of the map's terrain object ('... teren ...') under x, y"""
    from mathutils import Vector
    dg = context.evaluated_depsgraph_get()
    for o in context.scene.objects:
        if o.type == 'MESH' and 'teren' in o.name.lower():
            oe = o.evaluated_get(dg)
            mi = oe.matrix_world.inverted()
            ok, lc, *_ = oe.ray_cast(mi @ Vector((x, y, 500.0)), (mi.to_3x3() @ Vector((0, 0, -1))).normalized())
            if ok:
                return (oe.matrix_world @ lc).z
    return z_default


def _modul(context):
    name = getattr(context.scene, 'w1_mapa', '') or 'zt_niv'
    cfg = json.load(open(os.path.join(TOOLS, 'mapy', name + '.json'), encoding='utf-8-sig'))
    return name, cfg['MODUL']


# ---- the 'puppet': only the main bones shown, laid joint -> joint, hands and feet on IK handles (user 2026-11-17:
# "too many small bones, can't I just set the main ones like on a person?"). The game's nodes have their own axes
# (an edit bone = node world @ C_AXES, not along the limb), so the bones are re-laid in the posing copy and the pose
# is written back through the rest matrices of the nodes kept in the armature ('w1_wezly_rest')
GLOWNE = {'pelvis_g': 'torso_g', 'torso_g': 'torso2_g', 'torso2_g': 'neck_g', 'neck_g': 'head_g', 'head_g': None}
for _s in 'lr':
    GLOWNE.update({f'{_s}shoulder_g': f'{_s}bicep_g', f'{_s}bicep_g': f'{_s}forearm_g',
                   f'{_s}forearm_g': f'{_s}hand_g', f'{_s}hand_g': f'{_s}_finger12', f'{_s}thigh_g': f'{_s}shin_g',
                   f'{_s}shin_g': f'{_s}foot_g', f'{_s}foot_g': f'{_s}toe',
                   # fingers too (user 2026-11-17: "more such handles, every bone"): thumb, index, the rest
                   f'{_s}_finger0': f'{_s}_finger01', f'{_s}_finger01': None, f'{_s}_finger1': f'{_s}_finger11',
                   f'{_s}_finger11': None, f'{_s}_finger12': f'{_s}_finger13', f'{_s}_finger13': None})
UCHWYTY = {'lforearm_g': ('lbicep_g', 'lewa dłoń', -1), 'rforearm_g': ('rbicep_g', 'prawa dłoń', -1),
           'lshin_g': ('lthigh_g', 'lewa stopa', 1), 'rshin_g': ('rthigh_g', 'prawa stopa', 1)}


def _wezly(arm):
    """world matrix of every game node in the current pose (map = game coordinates)"""
    W = np.array(arm.matrix_world)
    rest = json.loads(arm.get('w1_wezly_rest', '{}'))
    out = {}
    for pb in arm.pose.bones:
        if pb.name in rest:
            out[pb.name] = (W @ np.array(pb.matrix) @ np.linalg.inv(np.array(pb.bone.matrix_local))
                            @ np.array(rest[pb.name])).tolist()
        else:
            out[pb.name] = (W @ np.array(pb.matrix) @ C_AXES_INV).tolist()
    return out


def _ksztalt():
    """the bone handle shape: a line along the bone + a ring round its middle (bone space, scaled by its length)"""
    me = bpy.data.meshes.get('Kształt kości (pozy)')
    if me is None:
        me = bpy.data.meshes.new('Kształt kości (pozy)')
        n = 16
        ring = [(0.22 * math.cos(2 * math.pi * k / n), 0.5, 0.22 * math.sin(2 * math.pi * k / n)) for k in range(n)]
        verts = [(0, 0, 0), (0, 1, 0)] + ring
        edges = [(0, 1)] + [(2 + k, 2 + (k + 1) % n) for k in range(n)]
        me.from_pydata(verts, edges, [])
    ob = bpy.data.objects.get('Kształt kości (pozy)')
    if ob is None:
        ob = bpy.data.objects.new('Kształt kości (pozy)', me)
    return ob


def _lalka(context, arm, coll):
    """main bones only, joint -> joint, IK handles for hands and feet"""
    from mathutils import Vector
    if 'w1_wezly_rest' in arm:
        return
    arm['w1_wezly_rest'] = json.dumps({b.name: (np.array(b.matrix_local) @ C_AXES_INV).tolist()
                                       for b in arm.data.bones})
    for o in context.selected_objects:
        o.select_set(False)
    context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    heads = {b.name: b.head.copy() for b in eb}
    up, fwd = Vector((0, 0, 1)), Vector((0, 1, 0))
    for n, child in GLOWNE.items():
        b = eb[n]
        if child:
            tail = heads[child]
        elif n == 'head_g':
            tail = heads[n] + up * 0.18
        else:                                          # a finger's last joint: on along its parent's direction
            d = heads[n] - heads[b.parent.name]
            tail = heads[n] + d.normalized() * max(0.025, d.length * 0.7)
        b.tail = tail if (tail - b.head).length > 0.02 else b.head + up * 0.05
        b.align_roll(fwd if n[1:] in ('bicep_g', 'forearm_g', 'thigh_g', 'shin_g') else up)
    # knees a little forward, elbows a little back (the rest legs are straight: the IK did not know which way to bend;
    # a pole target left the leg fully stretched toward its handle, 2026-11-17). Only the posing copy's bones move:
    # the pose goes back to the game through the nodes' rest matrices
    for s in 'lr':
        for joint, parent, dy in ((f'{s}shin_g', f'{s}thigh_g', 0.03), (f'{s}forearm_g', f'{s}bicep_g', -0.03)):
            eb[joint].head = eb[joint].head + Vector((0, dy, 0))
            eb[parent].tail = eb[joint].head.copy()
    for s in 'lr':                                     # the toe: a short bone forward along the foot
        b = eb[f'{s}toe']
        d = (heads[f'{s}toe'] - heads[f'{s}foot_g']).normalized()
        b.tail = b.head + d * 0.08
    bpy.ops.object.mode_set(mode='OBJECT')
    side_col = {'l': 'THEME03', 'r': 'THEME01'}
    shape = _ksztalt()
    for b in arm.data.bones:
        main = b.name in GLOWNE or b.name[1:] == 'toe'
        b.hide = not main
        if main:
            b.color.palette = side_col.get(b.name[0], 'THEME04')
            pb = arm.pose.bones[b.name]
            pb.custom_shape = shape                    # a ring round the middle of the bone + its line: easy to grab
            if hasattr(pb, 'custom_shape_wire_width'):
                pb.custom_shape_wire_width = 2.0
    arm.data.display_type = 'OCTAHEDRAL'
    arm['w1_lalka'] = 2
    # one handle above everything: the armature AND the IK handles hang under it (handles parented to the armature
    # made a dependency cycle - the legs did not reach their handles, 2026-11-17)
    root = bpy.data.objects.new('Cała postać (G / R)', None)
    root.empty_display_type = 'ARROWS'
    root.empty_display_size = 0.5
    root.show_in_front = True
    coll.objects.link(root)
    root.matrix_world = arm.matrix_world.copy()
    arm.parent = root
    arm.matrix_parent_inverse = Matrix()
    arm.matrix_basis = Matrix()
    for tip, (base, label, sign) in UCHWYTY.items():
        pb = arm.pose.bones[tip]
        tgt = bpy.data.objects.new(f'Uchwyt: {label}', None)
        tgt.empty_display_type = 'SPHERE'
        tgt.empty_display_size = 0.07
        tgt.show_in_front = True
        coll.objects.link(tgt)
        tgt.parent = root
        tgt.location = pb.bone.tail_local
        tgt['w1_start'] = list(tgt.location)
        pole = bpy.data.objects.new(f'Kierunek: {"łokieć" if sign < 0 else "kolano"} ({label.split()[0]})', None)
        pole.empty_display_type = 'CONE'
        pole.empty_display_size = 0.05
        pole.show_in_front = True
        coll.objects.link(pole)
        pole.parent = root
        pole.location = arm.data.bones[base].tail_local + Vector((0, 0.45 * sign, 0))
        pole['w1_start'] = list(pole.location)
        c = pb.constraints.new('IK')
        c.target, c.pole_target, c.chain_count = tgt, pole, 2
        c.pole_angle = math.radians(float(os.environ.get('POZY_BIEGUN_' + ('R' if sign < 0 else 'N'),
                                                         '-90' if sign < 0 else '90')))
    _ik(context, arm, context.scene.w1_poza_ik)


def _ik(context, arm, on):
    """IK handles on / off (user 2026-11-17: "when I lift the thigh the whole leg with knee and foot should come
    along, the shoulder should lift the hand too" = plain bending; the handles pinned hands and feet in place).
    Switching keeps the current pose: off = the IK result baked into the bones' own rotations; on = the handles
    and poles jump to where the hands / feet / elbows / knees are now."""
    from mathutils import Vector
    root = arm.parent
    ctx_upd = context.view_layer.update
    for tip, (base, label, sign) in UCHWYTY.items():
        pb = arm.pose.bones[tip]
        c = pb.constraints.get('IK')
        if c is None:
            continue
        chain = [arm.pose.bones[base], pb]
        if on and c.mute:
            rinv = root.matrix_world.inverted() @ arm.matrix_world
            c.target.location = rinv @ pb.tail
            elbow = rinv @ pb.head
            c.pole_target.location = elbow + (rinv.to_3x3() @ Vector((0, 0.45 * sign, 0)))
            c.mute = False
        elif not on and not c.mute:
            mats = [b.matrix.copy() for b in chain]
            c.mute = True
            ctx_upd()
            for b, m in zip(chain, mats):
                b.matrix = m
                ctx_upd()
        for o in (c.target, c.pole_target):
            o.hide_set(not on)
    ctx_upd()


def _ik_update(self, context):
    arm = _armature(context.scene.w1_poza_postac)
    if arm is not None and 'w1_wezly_rest' in arm:
        _ik(context, arm, context.scene.w1_poza_ik)


class W1_OT_poza_lalka(bpy.types.Operator):
    bl_idname = 'w1.poza_lalka'
    bl_label = 'Tylko główne kości + uchwyty'
    bl_description = ('Ukrywa palce, twarz i kości pomocnicze; dłonie i stopy na uchwytach (kule): przesuwasz uchwyt, '
                      'łokieć / kolano zginają się same')

    def execute(self, context):
        tag = context.scene.w1_poza_postac
        arm = _armature(tag)
        if arm is None:
            return {'CANCELLED'}
        _lalka(context, arm, bpy.data.collections[_coll_name(tag)])
        return {'FINISHED'}


class W1_OT_poza_postaw(bpy.types.Operator):
    bl_idname = 'w1.poza_postaw'
    bl_label = 'Postaw postać na mapie'
    bl_description = ('Postać (szkielet z kośćmi gry + ciało z teksturą) z jej pliku .blend w tej scenie, tam gdzie '
                      'stoi w module; potem G/R na szkielecie i zginanie kości w Pose Mode')

    def execute(self, context):
        import math
        tag = context.scene.w1_poza_postac
        info = _rejestr()[tag]
        if _armature(tag):
            self.report({'ERROR'}, f'„{_coll_name(tag)}” już jest w scenie')
            return {'CANCELLED'}
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        path = os.path.join(TOOLS, info['blend'])
        with bpy.data.libraries.load(path) as (src, dst):
            dst.collections = list(src.collections)
        root = bpy.data.collections.new(_coll_name(tag))
        context.scene.collection.children.link(root)
        arm = None
        for c in dst.collections:
            for o in c.all_objects:
                if o.type == 'ARMATURE' and arm is None:
                    arm = o
        if arm is None:
            self.report({'ERROR'}, f'{info["blend"]}: brak szkieletu')
            return {'CANCELLED'}
        keep = [arm] + [o for o in bpy.data.objects if o.type == 'MESH' and o.parent is arm and
                        not o.name.startswith('shadowbone') and o.users_collection and
                        any(c in dst.collections for c in o.users_collection)]
        for o in keep:
            root.objects.link(o)
        for c in dst.collections:                       # only the armature + body stay, in our collection
            for o in list(c.all_objects):
                if o not in keep:
                    bpy.data.objects.remove(o)
        for c in dst.collections:
            if c.name in bpy.data.collections:
                bpy.data.collections.remove(c)
        arm.name = f'{info["nazwa"]} (szkielet)'
        arm['w1_poza_tag'] = tag
        arm.show_in_front = True
        _, modul = _modul(context)
        gdzie = _gdzie_stoi(tag, modul)
        if gdzie:
            x, y, z, yaw = gdzie
            z = _ziemia(context, x, y, z)              # the action point's z is not the ground (Nivellen: 1.55)
            # the action point's quaternion is the model's own rotation (identity = facing north, game test)
            arm.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z')
        _lalka(context, arm, root)
        for o in context.selected_objects:
            o.select_set(False)
        arm.select_set(True)
        context.view_layer.objects.active = arm
        self.report({'INFO'}, f'{info["nazwa"]}: „Cała postać” G/R przesuwa i obraca, kule = dłonie i stopy, '
                              f'Ctrl+Tab na szkielecie = tułów i głowa (R), potem „Zapisz pozę”')
        return {'FINISHED'}


class W1_OT_poza_zapisz(bpy.types.Operator):
    bl_idname = 'w1.poza_zapisz'
    bl_label = 'Zapisz pozę'
    bl_description = 'Położenie wszystkich kości tej postaci -> _postacie\\pozy\\<postać>__<nazwa>.json'

    def execute(self, context):
        s = context.scene
        tag, name = s.w1_poza_postac, s.w1_poza_nazwa.strip().lower()
        arm = _armature(tag)
        if arm is None:
            self.report({'ERROR'}, 'najpierw „Postaw postać na mapie”')
            return {'CANCELLED'}
        if not name or not name.replace('_', '').isalnum() or len(name) > 12:
            self.report({'ERROR'}, 'nazwa pozy: 1–12 znaków a-z 0-9 _')
            return {'CANCELLED'}
        context.view_layer.update()
        W = np.array(arm.matrix_world)
        wezly = _wezly(arm)
        # the ground under the pelvis (the terrain of the map): the NPC's anchor height
        pel = np.array(wezly['pelvis_g'])[:3, 3]
        ziemia = _ziemia(context, pel[0], pel[1])
        os.makedirs(POZY, exist_ok=True)
        p = os.path.join(POZY, f'{tag}__{name}.json')
        json.dump({'postac': tag, 'poza': name, 'ziemia': ziemia, 'obiekt': W.tolist(), 'wezly': wezly},
                  open(p, 'w', encoding='utf-8'))
        self.report({'INFO'}, f'zapisano {os.path.relpath(p, TOOLS)} ({len(wezly)} kości, miednica '
                              f'{pel[0]:.2f} {pel[1]:.2f} {pel[2]:.2f}, ziemia {ziemia:.2f})')
        return {'FINISHED'}


class W1_OT_poza_wczytaj(bpy.types.Operator):
    bl_idname = 'w1.poza_wczytaj'
    bl_label = 'Wczytaj zapisaną pozę'
    bl_description = ('Zapisana poza o tej nazwie (_postacie\\pozy) z powrotem na postaci w scenie: miejsce i '
                      'wszystkie kości')

    def execute(self, context):
        s = context.scene
        tag, name = s.w1_poza_postac, s.w1_poza_nazwa.strip().lower()
        arm = _armature(tag)
        p = os.path.join(POZY, f'{tag}__{name}.json')
        if arm is None or not os.path.exists(p):
            self.report({'ERROR'}, 'brak postaci w scenie albo zapisanej pozy ' + name)
            return {'CANCELLED'}
        pose = json.load(open(p, encoding='utf-8'))
        if s.w1_poza_ik:
            s.w1_poza_ik = False                       # the handles would hold the old hands / feet
        Wo = np.array(pose['obiekt'])
        (arm.parent or arm).matrix_world = Matrix(Wo.tolist())
        context.view_layer.update()
        Wi = np.linalg.inv(np.array(arm.matrix_world))
        rest = json.loads(arm.get('w1_wezly_rest', '{}'))
        for pb in sorted(arm.pose.bones, key=lambda b: len(b.parent_recursive)):
            if pb.name in pose['wezly'] and pb.name in rest:
                M = Wi @ np.array(pose['wezly'][pb.name]) @ np.linalg.inv(np.array(rest[pb.name]))                     @ np.array(pb.bone.matrix_local)
                pb.matrix = Matrix(M.tolist())
                context.view_layer.update()
        self.report({'INFO'}, f'poza {name} wczytana')
        return {'FINISHED'}


class W1_OT_poza_wstaw(bpy.types.Operator):
    bl_idname = 'w1.poza_wstaw'
    bl_label = 'Wstaw pozę do gry'
    bl_description = ('Zapisana poza -> animacja tej postaci w module mapy, jej akcja i miejsce '
                      '(poza_instaluj.py; D\'jinni zamknięte)')

    def execute(self, context):
        s = context.scene
        cfgname, _ = _modul(context)
        p = subprocess.run(['python', os.path.join(TOOLS, 'poza_instaluj.py'), s.w1_poza_postac, s.w1_poza_nazwa.strip().lower(),
                            '--config', cfgname], capture_output=True, text=True, encoding='utf-8', errors='replace',
                           cwd=TOOLS, creationflags=0x08000000, timeout=600)
        if p.returncode != 0:
            self.report({'ERROR'}, 'poza_instaluj.py: ' + (p.stderr.strip().splitlines() or ['?'])[-1])
            return {'CANCELLED'}
        for line in p.stdout.strip().splitlines()[-6:]:
            self.report({'INFO'}, line)
        return {'FINISHED'}


class W1_OT_poza_zeruj(bpy.types.Operator):
    bl_idname = 'w1.poza_zeruj'
    bl_label = 'Poza spoczynkowa'
    bl_description = 'Kości tej postaci wracają do pozy spoczynkowej (miejsce postaci zostaje)'

    def execute(self, context):
        arm = _armature(context.scene.w1_poza_postac)
        if arm is None:
            return {'CANCELLED'}
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix()
        for o in bpy.data.collections[_coll_name(context.scene.w1_poza_postac)].objects:
            if 'w1_start' in o:                        # the IK handles back to the hands / feet
                o.location = o['w1_start']
        return {'FINISHED'}


class W1_PT_pozy(bpy.types.Panel):
    bl_label = 'Wiedźmin 1 — pozy postaci'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        s = context.scene
        col = self.layout.column(align=True)
        col.prop(s, 'w1_poza_postac')
        col.operator('w1.poza_postaw', icon='ARMATURE_DATA')
        col.operator('w1.poza_lalka', icon='BONE_DATA')
        col.label(text='Cała postać: G / R na strzałkach „Cała postać”')
        col.label(text='Ctrl+Tab, kość, R: udo niesie całą nogę,')
        col.label(text='bark / ramię całą rękę z dłonią')
        col.prop(s, 'w1_poza_ik')
        if s.w1_poza_ik:
            col.label(text='kule = dłonie i stopy (G), stożki = łokcie / kolana')
        col.operator('w1.poza_zeruj', icon='LOOP_BACK')
        col.separator()
        col.prop(s, 'w1_poza_nazwa')
        row = col.row(align=True)
        row.operator('w1.poza_zapisz', icon='FILE_TICK')
        row.operator('w1.poza_wczytaj', icon='FILE_FOLDER')
        col.operator('w1.poza_wstaw', icon='EXPORT')
        try:
            zap = sorted(f[len(s.w1_poza_postac) + 2:-5] for f in os.listdir(POZY)
                         if f.startswith(s.w1_poza_postac + '__') and f.endswith('.json'))
        except OSError:
            zap = []
        if zap:
            col.label(text='zapisane: ' + ', '.join(zap))


PROPS = {
    'w1_poza_postac': EnumProperty(name='Postać', items=_postacie, description='postać z _postacie\\pozy.json'),
    'w1_poza_nazwa': StringProperty(name='Nazwa pozy', default='delfin', description='1–12 znaków a-z 0-9 _'),
    'w1_poza_ik': BoolProperty(name='Uchwyty dłoni i stóp (kule)', default=False, update=_ik_update,
                               description='Włączone: dłonie i stopy trzymają się kul (G na kuli zgina łokieć / kolano). '
                                           'Wyłączone: zwykłe zginanie kości - udo niesie kolano i stopę, bark dłoń'),
}
CLASSES = (W1_OT_poza_lalka, W1_OT_poza_wczytaj, W1_OT_poza_postaw, W1_OT_poza_zapisz, W1_OT_poza_wstaw, W1_OT_poza_zeruj, W1_PT_pozy)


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
