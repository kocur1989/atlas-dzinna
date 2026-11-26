"""World-space geometry helpers for a Witcher 1 area model (mdb.py): node transforms and nodes near a point.
usage: area_geom.py <model.mdb> <x> <y> [radius]   (world coords, area origin = 1500,1500 for single-tile areas)"""
import math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb

AREA_OFFSET = (1500.0, 1500.0, 0.0)


def qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return (w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2)


def qrot(q, v):
    w, x, y, z = q
    n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    w, x, y, z = w / n, x / n, y / n, z / n
    r = qmul(qmul((w, x, y, z), (0.0, v[0], v[1], v[2])), (w, -x, -y, -z))
    return r[1], r[2], r[3]


def world_transform(n):
    """(rotation quaternion w,x,y,z ; translation) mapping node-local -> model space, through all parents."""
    chain = []
    while n is not None:
        chain.append(n)
        n = n.parent
    q, t = (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    for p in reversed(chain):
        # child = parent * (rot_p, pos_p)
        pt = qrot(q, p.pos)
        t = (t[0] + pt[0], t[1] + pt[1], t[2] + pt[2])
        q = qmul(q, p.rot)
    return q, t


def to_world(n, verts, offset=AREA_OFFSET):
    q, t = world_transform(n)
    ident = abs(q[0]) > 0.999999
    out = []
    for v in verts:
        r = v if ident else qrot(q, v)
        out.append((r[0] + t[0] + offset[0], r[1] + t[1] + offset[1], r[2] + t[2] + offset[2]))
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    m = mdb.Model(open(sys.argv[1], 'rb').read())
    x, y = float(sys.argv[2]), float(sys.argv[3])
    rad = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0
    for i, n in enumerate(m.nodes):
        if not n.mesh or n.mesh['verts'][1] == 0:
            continue
        w = to_world(n, m.vertices(n))
        near = [p for p in w if (p[0] - x) ** 2 + (p[1] - y) ** 2 <= rad * rad]
        if near:
            zs = [p[2] for p in near]
            extra = f" render={n.mesh.get('render')}" if n.mesh['kind'] == 'trimesh' else ''
            print(f'#{i:5} {n.name:28} {n.tname:9} verts near={len(near):5} z {min(zs):7.2f}..{max(zs):7.2f}{extra}')
