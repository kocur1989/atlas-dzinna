"""Adaptive, crack-free triangulation of a height grid (right-triangulated irregular network, RTIN).

Port of the Martini algorithm (mapbox/martini, ISC licence): the (2^k + 1)^2 grid is cut into right isosceles
triangles by longest-edge bisection; a triangle is split while the height at the middle of its hypotenuse differs
from the interpolated one by more than max_err (errors propagate from children to parents, so neighbours sharing a
hypotenuse always split together -> no T-junctions / cracks).
Extra rule: a triangle is also split while its bounding box is wider or taller than max_cells grid cells. Both
triangles on a hypotenuse have the same box, so this keeps the mesh crack-free, and with max_cells = tile size (a
power of two) no triangle crosses a tile border.
usage: errors = rtin_errors(H); tris = rtin_mesh(errors, n, max_err, max_cells)   (indices into H.ravel())"""
import numpy as np

_COORDS = {}


def _coords(size):
    if size in _COORDS:
        return _COORDS[size]
    tile = size - 1
    assert tile & (tile - 1) == 0, f'siatka {size} — potrzebne 2^k + 1 punktów'
    ntri = tile * tile * 2 - 2
    coords = [0] * (ntri * 4)
    for i in range(ntri):
        id_ = i + 2
        ax = ay = bx = by = cx = cy = 0
        if id_ & 1:
            bx = by = cx = tile
        else:
            ax = ay = cy = tile
        id_ >>= 1
        while id_ > 1:
            mx, my = (ax + bx) >> 1, (ay + by) >> 1
            if id_ & 1:
                bx, by, ax, ay = ax, ay, cx, cy
            else:
                ax, ay, bx, by = bx, by, cx, cy
            cx, cy = mx, my
            id_ >>= 1
        k = 4 * i
        coords[k], coords[k + 1], coords[k + 2], coords[k + 3] = ax, ay, bx, by
    _COORDS[size] = coords
    return coords


def rtin_errors(H, scale=None, force=None):
    """H: (n, n) heights, n = 2^k + 1, row = y, column = x. -> flat list of errors per grid point.
    scale: (n, n) factor per grid point applied before the propagation (still crack-free): 0.2 there = the mesh
    there allows a 5x larger height error (simplified terrain in closed zones)
    force: (n, n) bool, True = the finest triangles there whatever the error (a flat slope has error 0 and kept big
    triangles: along a water line they showed as triangles of the wrong texture under the water, 2026-11-23)"""
    size = H.shape[0]
    assert H.shape == (size, size)
    coords = _coords(size)
    tile = size - 1
    ntri = tile * tile * 2 - 2
    nparent = ntri - tile * tile
    T = H.ravel().tolist()
    S = np.asarray(scale, np.float64).ravel().tolist() if scale is not None else None
    Fo = np.asarray(force, bool).ravel().tolist() if force is not None else None
    err = [0.0] * (size * size)
    for i in range(ntri - 1, -1, -1):
        k = 4 * i
        ax, ay, bx, by = coords[k], coords[k + 1], coords[k + 2], coords[k + 3]
        mx, my = (ax + bx) >> 1, (ay + by) >> 1
        cx, cy = mx + my - ay, my + ax - mx
        mid = my * size + mx
        e = abs((T[ay * size + ax] + T[by * size + bx]) / 2 - T[mid])
        if S is not None:
            e *= S[mid]
        if Fo is not None and Fo[mid]:
            e = 1e6
        if e > err[mid]:
            err[mid] = e
        if i < nparent:
            l = ((ay + cy) >> 1) * size + ((ax + cx) >> 1)
            r = ((by + cy) >> 1) * size + ((bx + cx) >> 1)
            m = err[l] if err[l] > err[r] else err[r]
            if m > err[mid]:
                err[mid] = m
    return err


def rtin_mesh(err, size, max_err, max_cells):
    """-> (m, 3) int array of grid-point indices, counter-clockwise seen from above (+z up, row = +y)"""
    tris = []

    def rec(ax, ay, bx, by, cx, cy):
        mx, my = (ax + bx) >> 1, (ay + by) >> 1
        if abs(ax - cx) + abs(ay - cy) > 1 and (
                err[my * size + mx] > max_err
                or max(ax, bx, cx) - min(ax, bx, cx) > max_cells
                or max(ay, by, cy) - min(ay, by, cy) > max_cells):
            rec(cx, cy, ax, ay, mx, my)
            rec(bx, by, cx, cy, mx, my)
        else:
            tris.append((ay * size + ax, by * size + bx, cy * size + cx))

    m = size - 1
    rec(0, 0, m, m, m, 0)
    rec(m, m, 0, 0, 0, m)
    t = np.array(tris, dtype=np.int64)
    x, y = t % size, t // size
    cross = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (y[:, 1] - y[:, 0]) * (x[:, 2] - x[:, 0])
    flip = cross < 0
    t[flip] = t[flip][:, [0, 2, 1]]
    return t
