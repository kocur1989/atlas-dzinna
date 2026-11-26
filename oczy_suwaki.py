r"""Eye sliders like in The Sims (2026-11-17, user: "a mechanism to adjust the eyes - rotation, scale, width, size -
sliders like in Sims"). Pure numpy, shared by the Blender panel (w1_oczy_blender.py, live preview on the work file)
and the rebuild (_postacie/zw_vereena/twarz.py), so both move the eyes exactly the same way.
Settings: <character folder>\oczy_suwaki.json = {"x": mm outwards, "z": mm up, "glebokosc": mm forwards,
  "obrot": deg (outer corner up), "szerokosc": %, "wysokosc": %, "wielkosc": %, "galka": %,
  "oczy": {"L": [cx, cz, cy], "P": [...]}}   (eye centres = ball centres before any change, model space)
Both eyes mirror each other (L = the game's left = -x; 'outwards' = away from the nose).
The face around each eye moves with it inside an ellipse REGION (mm, full) fading out to FADE x that size, only the
front of the face (not the hair behind)."""
import json, math, os
import numpy as np

DEFAULTS = {'x': 0.0, 'z': 0.0, 'glebokosc': 0.0, 'obrot': 0.0, 'szerokosc': 100.0, 'wysokosc': 100.0,
            'wielkosc': 100.0, 'galka': 100.0}
REGION = (17.0, 12.0)          # half axes (outwards, up) in mm of the fully moved area round an eye
FADE = 1.7
SIDE = {'L': -1.0, 'P': 1.0}   # outwards in x


def load(folder):
    p = os.path.join(folder, 'oczy_suwaki.json')
    if not os.path.exists(p):
        return None
    d = json.load(open(p, encoding='utf-8'))
    return {**DEFAULTS, **d}


def save(folder, params, eyes):
    d = {k: float(params[k]) for k in DEFAULTS}
    d['oczy'] = {k: [float(x) for x in v] for k, v in eyes.items()}
    json.dump(d, open(os.path.join(folder, 'oczy_suwaki.json'), 'w', encoding='utf-8'), indent=1)


def is_default(params):
    return params is None or all(abs(params[k] - v) < 1e-6 for k, v in DEFAULTS.items())


def _local(params):
    """2x2 map of (outwards, up) mm round the eye centre + the forwards scale"""
    a = math.radians(params['obrot'])
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    s = params['wielkosc'] / 100.0
    return R @ np.diag([s * params['szerokosc'] / 100.0, s * params['wysokosc'] / 100.0]), s


def deform(P, params, eyes):
    """points (n,3) model space -> moved points; eyes {'L': (cx, cz, cy), 'P': ...}"""
    P = np.asarray(P, float)
    if is_default(params):
        return P.copy()
    A, s = _local(params)
    out = P.copy()
    for nm, (cx, cz, cy) in eyes.items():
        sg = SIDE[nm]
        u = sg * (P[:, 0] - cx) * 1000.0
        v = (P[:, 2] - cz) * 1000.0
        rho = np.sqrt((u / REGION[0]) ** 2 + (v / REGION[1]) ** 2)
        t = np.clip((FADE - rho) / (FADE - 1.0), 0, 1)
        w = t * t * (3 - 2 * t) * (P[:, 1] > cy - 0.01)
        if not w.any():
            continue
        uv = (A @ np.vstack([u, v])).T
        tgt = np.c_[cx + sg * (uv[:, 0] + params['x']) / 1000.0,
                    P[:, 1] + (P[:, 1] - cy) * (s - 1) + params['glebokosc'] / 1000.0,
                    cz + (uv[:, 1] + params['z']) / 1000.0]
        out += (tgt - P) * w[:, None]
    return out


def ball(P, params, eye, side):
    """eyeball points (n,3): moved with the eye centre, scaled round it (size x ball %), never squashed"""
    P = np.asarray(P, float)
    if is_default(params):
        return P.copy()
    cx, cz, cy = eye
    sg = SIDE[side]
    k = params['wielkosc'] / 100.0 * params['galka'] / 100.0
    C = np.array([cx, cy, cz])
    C2 = C + np.array([sg * params['x'], params['glebokosc'], params['z']]) / 1000.0
    return C2 + (P - C) * k


def centre(eye, params, side):
    """the moved eye centre (x, z) - where the slit and the ball go"""
    cx, cz, cy = eye
    if is_default(params):
        return cx, cz
    return cx + SIDE[side] * params['x'] / 1000.0, cz + params['z'] / 1000.0


def curve(pts, params):
    """slit curve points [(u mm outwards, dz mm up)] round the eye centre -> the same after rotation / scaling"""
    if is_default(params):
        return list(pts)
    A, _ = _local(params)
    return [tuple(A @ np.array(p, float)) for p in pts]
