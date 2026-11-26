"""DDS DXT5 (BC3) writer with a full mipmap chain, header laid out like the game's textures (flags 0xA1007,
caps 0x401008), plus a reader that returns RGBA numpy arrays.
Mipmaps average colour weighted by alpha, so transparent texels of leaf cards do not bleed dark fringes.
usage (test): dds_zapis.py <name from the game> <out.dds>   (decode + re-encode, prints the mean error)"""
import io, os, struct, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def read_rgba(data):
    """DDS bytes -> float array (h, w, 4), 0..255"""
    return np.asarray(Image.open(io.BytesIO(data)).convert('RGBA'), dtype=np.float64)


def _mips(img):
    out = [img]
    while img.shape[0] > 1 or img.shape[1] > 1:
        h, w = max(1, img.shape[0] // 2), max(1, img.shape[1] // 2)
        sy, sx = img.shape[0] // h, img.shape[1] // w
        b = img[:h * sy, :w * sx].reshape(h, sy, w, sx, 4)
        a = b[..., 3:4]
        rgb = (b[..., :3] * a).sum((1, 3)) / np.maximum(a.sum((1, 3)), 1e-6)
        flat = b[..., :3].mean((1, 3))
        alpha = a.mean((1, 3))
        rgb = np.where(alpha > 0.5, rgb, flat)
        img = np.concatenate([rgb, alpha], -1)
        out.append(img)
    return out


def _blocks(img):
    h, w = img.shape[:2]
    H4, W4 = max(4, (h + 3) // 4 * 4), max(4, (w + 3) // 4 * 4)
    p = np.zeros((H4, W4, 4))
    p[:h, :w] = img
    p[h:, :w] = p[h - 1:h, :w]
    p[:, w:] = p[:, w - 1:w]
    return p.reshape(H4 // 4, 4, W4 // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)


def _color(b):
    def to565(c):
        c = np.clip(np.round(c), 0, 255).astype(np.int64)
        return ((c[..., 0] * 31 + 127) // 255 << 11) | ((c[..., 1] * 63 + 127) // 255 << 5) | ((c[..., 2] * 31 + 127) // 255)

    def from565(v):
        return np.stack([(v >> 11 & 31) * 255 / 31, (v >> 5 & 63) * 255 / 63, (v & 31) * 255 / 31], -1)
    rgb = b[..., :3]
    # end points: principal axis extremes (better than per-channel min/max for leaf greens)
    mean = rgb.mean(1, keepdims=True)
    d = rgb - mean
    cov = np.einsum('bki,bkj->bij', d, d)
    axis = np.ones((len(b), 3)) / np.sqrt(3)
    for _ in range(4):
        axis = np.einsum('bij,bj->bi', cov, axis)
        axis /= np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-9)
    t = np.einsum('bki,bi->bk', d, axis)
    hi = mean[:, 0] + axis * t.max(1, keepdims=True)
    lo = mean[:, 0] + axis * t.min(1, keepdims=True)
    c0, c1 = to565(hi), to565(lo)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    same = c0 == c1
    c0 = np.where(same & (c0 < 0xFFFF), c0 + 1, c0)            # keep 4-colour mode (c0 > c1)
    c1 = np.where(same & (c0 == c1), c1 - 1, c1)
    a, z = from565(c0), from565(c1)
    pal = np.stack([a, z, (2 * a + z) / 3, (a + 2 * z) / 3], 1)
    idx = ((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1).argmin(-1).astype(np.uint64)
    bits = (idx << (2 * np.arange(16, dtype=np.uint64))).sum(1).astype(np.uint32)
    return c0.astype(np.uint16), c1.astype(np.uint16), bits


def _alpha(b):
    al = b[..., 3]
    a0, a1 = np.clip(np.round(al.max(1)), 0, 255).astype(np.int64), np.clip(np.round(al.min(1)), 0, 255).astype(np.int64)
    a1 = np.where(a0 == a1, np.maximum(a0 - 1, 0), a1)
    a0 = np.where(a0 == a1, a0 + 1, a0)                           # 8-value mode needs a0 > a1
    k = np.arange(8)
    w0 = np.array([7, 0, 6, 5, 4, 3, 2, 1]) / 7.0                # code -> weight of a0 (8-value mode)
    pal = a0[:, None] * w0 + a1[:, None] * (1 - w0)
    idx = np.abs(al[:, :, None] - pal[:, None, :]).argmin(-1).astype(np.uint64)
    bits = (idx << (3 * np.arange(16, dtype=np.uint64))).sum(1)
    return a0.astype(np.uint8), a1.astype(np.uint8), bits


def _dxt5_level(img):
    b = _blocks(img)
    a0, a1, abits = _alpha(b)
    c0, c1, cbits = _color(b)
    rec = np.zeros(len(b), dtype=[('a0', 'u1'), ('a1', 'u1'), ('ab', 'u1', 6), ('c0', '<u2'), ('c1', '<u2'), ('cb', '<u4')])
    rec['a0'], rec['a1'] = a0, a1
    rec['ab'] = np.stack([(abits >> np.uint64(8 * k)) & np.uint64(255) for k in range(6)], 1).astype(np.uint8)
    rec['c0'], rec['c1'], rec['cb'] = c0, c1, cbits
    return rec.tobytes()


def dds_dxt5(img, mipmaps=True):
    """img: (h, w, 4) RGBA 0..255 (h, w powers of two) -> DDS bytes"""
    img = np.asarray(img, dtype=np.float64)
    levels = _mips(img) if mipmaps else [img]
    h, w = img.shape[:2]
    # without mipmaps: like the game's 32x32 GUI icons (flags 0x81007, mip count 0, caps 0x1000)
    flags, count, caps = (0xA1007, len(levels), 0x401008) if mipmaps else (0x81007, 0, 0x1000)
    head = struct.pack('<4s7I44x', b'DDS ', 124, flags, h, w, w * h, 0, count)
    head += struct.pack('<2I4s5I', 32, 4, b'DXT5', 0, 0, 0, 0, 0) + struct.pack('<5I', caps, 0, 0, 0, 0)
    return head + b''.join(_dxt5_level(l) for l in levels)


if __name__ == '__main__':
    import w1res
    r = w1res.ResIndex()
    src = r.get(sys.argv[1], w1res.T_DDS)
    a = read_rgba(src)
    out = dds_dxt5(a, mipmaps=struct.unpack_from('<I', src, 28)[0] > 1)
    open(sys.argv[2], 'wb').write(out)
    b = read_rgba(out)
    print('rozmiar', len(src), '->', len(out), 'średni błąd RGBA', np.abs(a - b).mean(axis=(0, 1)).round(2))
