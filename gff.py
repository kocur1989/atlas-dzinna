"""Read/write BioWare GFF V3.2 (Witcher flavour) as a mutable tree, plus ERF (MOD/ADV) packing.

A struct is S(stype, [F(label, type, value), ...]).
  type 14 -> value is S, type 15 -> value is [S, ...], type 12 -> value is LocStr dict
  {'strref': int, <substring id>: str}, others -> python scalar / tuple / bytes.
"""
import struct, copy

class F:
    __slots__ = ('label', 'type', 'value')
    def __init__(self, label, type, value):
        self.label, self.type, self.value = label, type, value
    def __repr__(self):
        return f'F({self.label!r},{self.type},{self.value!r})'

class S:
    def __init__(self, stype=0, fields=None):
        self.stype = stype
        self.fields = fields or []
    def f(self, label):
        for x in self.fields:
            if x.label == label:
                return x
        raise KeyError(label)
    def __getitem__(self, label):
        return self.f(label).value
    def __setitem__(self, label, value):
        self.f(label).value = value
    def __contains__(self, label):
        return any(x.label == label for x in self.fields)
    def add(self, label, type, value):
        self.fields.append(F(label, type, value))
        return self
    def clone(self):
        return copy.deepcopy(self)
    def __repr__(self):
        return f'S({self.stype}, {self.fields!r})'

# ----------------------------------------------------------------- reading
class Cp1250(str):
    # text stored in Windows-1250 by old D'jinni versions; written back the same way
    pass

def _dec(b):
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        return Cp1250(b.decode('cp1250'))

def read(data):
    (ftype, ver, so, sc, fo, fc, lo, lc, fdo, fdc, fio, fic, lio, lic) = struct.unpack_from('<4s4s12I', data, 0)
    labels = [data[lo + i*16: lo + i*16 + 16].split(b'\0')[0].decode('latin1') for i in range(lc)]

    def field(idx):
        t, li, v = struct.unpack_from('<3I', data, fo + idx*12)
        raw = struct.pack('<I', v)
        if t == 0: val = v & 0xff
        elif t == 1: val = struct.unpack('<b', raw[:1])[0]
        elif t == 2: val = v & 0xffff
        elif t == 3: val = struct.unpack('<h', raw[:2])[0]
        elif t == 4: val = v
        elif t == 5: val = struct.unpack('<i', raw)[0]
        elif t == 8: val = struct.unpack('<f', raw)[0]
        elif t == 6: val = struct.unpack_from('<Q', data, fdo + v)[0]
        elif t == 7: val = struct.unpack_from('<q', data, fdo + v)[0]
        elif t == 9: val = struct.unpack_from('<d', data, fdo + v)[0]
        elif t == 10:
            n = struct.unpack_from('<I', data, fdo + v)[0]
            val = _dec(data[fdo+v+4: fdo+v+4+n])
        elif t == 11:
            n = data[fdo + v]
            val = data[fdo+v+1: fdo+v+1+n].decode('latin1')
        elif t == 12:
            total, strref, cnt = struct.unpack_from('<IiI', data, fdo + v)
            p = fdo + v + 12; val = {'strref': strref}
            for _ in range(cnt):
                sid, n = struct.unpack_from('<iI', data, p)
                val[sid] = _dec(data[p+8: p+8+n]); p += 8 + n
        elif t == 13:
            n = struct.unpack_from('<I', data, fdo + v)[0]
            val = data[fdo+v+4: fdo+v+4+n]
        elif t == 14: val = rstruct(v)
        elif t == 15:
            n = struct.unpack_from('<I', data, lio + v)[0]
            val = [rstruct(i) for i in struct.unpack_from(f'<{n}I', data, lio + v + 4)]
        elif t == 16: val = struct.unpack_from('<4f', data, fdo + v)
        elif t == 17: val = struct.unpack_from('<3f', data, fdo + v)
        elif t == 18: val = v
        else: raise ValueError(f'unknown field type {t}')
        return F(labels[li], t, val)

    def rstruct(i):
        stype, di, n = struct.unpack_from('<iII', data, so + i*12)
        if n == 1: idxs = [di]
        else: idxs = list(struct.unpack_from(f'<{n}I', data, fio + di)) if n else []
        return S(stype, [field(x) for x in idxs])

    return ftype.decode('latin1'), ver.decode('latin1'), rstruct(0)

# ----------------------------------------------------------------- writing
def write(root, ftype, ver='V3.2'):
    structs, fields, labels, fdata, fidx, lidx = [], [], [], bytearray(), bytearray(), bytearray()
    label_ix = {}

    def lab(l):
        if l not in label_ix:
            label_ix[l] = len(labels); labels.append(l)
        return label_ix[l]

    def wstruct(s):
        si = len(structs); structs.append(None)
        fis = [wfield(f) for f in s.fields]
        if len(fis) == 1:
            structs[si] = (s.stype, fis[0], 1)
        else:
            off = len(fidx)
            for x in fis: fidx.extend(struct.pack('<I', x))
            structs[si] = (s.stype, off, len(fis))
        return si

    def wfield(f):
        fi = len(fields); fields.append(None)
        t, v = f.type, f.value
        if t == 0: d = v & 0xff
        elif t == 1: d = struct.unpack('<I', struct.pack('<b', v) + b'\0\0\0')[0]
        elif t == 2: d = v & 0xffff
        elif t == 3: d = struct.unpack('<I', struct.pack('<h', v) + b'\0\0')[0]
        elif t == 4: d = v & 0xffffffff
        elif t == 5: d = struct.unpack('<I', struct.pack('<i', v))[0]
        elif t == 8: d = struct.unpack('<I', struct.pack('<f', v))[0]
        elif t in (6, 7, 9):
            d = len(fdata); fdata.extend(struct.pack({6: '<Q', 7: '<q', 9: '<d'}[t], v))
        elif t == 10:
            b = v.encode('cp1250' if isinstance(v, Cp1250) else 'utf-8'); d = len(fdata); fdata.extend(struct.pack('<I', len(b)) + b)
        elif t == 11:
            b = v.encode('latin1'); assert len(b) < 256; d = len(fdata); fdata.extend(bytes([len(b)]) + b)
        elif t == 12:
            subs = [(k, x.encode('cp1250' if isinstance(x, Cp1250) else 'utf-8')) for k, x in v.items() if k != 'strref']
            body = struct.pack('<iI', v['strref'], len(subs))
            for k, b in subs: body += struct.pack('<iI', k, len(b)) + b
            d = len(fdata); fdata.extend(struct.pack('<I', len(body)) + body)
        elif t == 13:
            d = len(fdata); fdata.extend(struct.pack('<I', len(v)) + v)
        elif t == 14:
            d = wstruct(v)
        elif t == 15:
            # reserve the list slot first so nested lists come after it (order is irrelevant to readers)
            sis = [wstruct(s) for s in v]
            d = len(lidx); lidx.extend(struct.pack('<I', len(sis)))
            for x in sis: lidx.extend(struct.pack('<I', x))
        elif t == 16: d = len(fdata); fdata.extend(struct.pack('<4f', *v))
        elif t == 17: d = len(fdata); fdata.extend(struct.pack('<3f', *v))
        elif t == 18: d = v
        else: raise ValueError(t)
        fields[fi] = (t, lab(f.label), d)
        return fi

    wstruct(root)
    so = 56
    sb = b''.join(struct.pack('<iII', *s) for s in structs)
    fb = b''.join(struct.pack('<3I', *f) for f in fields)
    lb = b''.join(l.encode('latin1').ljust(16, b'\0')[:16] for l in labels)
    fo = so + len(sb); lo = fo + len(fb); fdo = lo + len(lb)
    fio = fdo + len(fdata); lio = fio + len(fidx)
    hdr = struct.pack('<4s4s12I', ftype.encode('latin1').ljust(4)[:4], ver.encode('latin1'),
                      so, len(structs), fo, len(fields), lo, len(labels), fdo, len(fdata),
                      fio, len(fidx), lio, len(lidx))
    return hdr + sb + fb + lb + bytes(fdata) + bytes(fidx) + bytes(lidx)

# ----------------------------------------------------------------- ERF
def read_erf(path):
    """-> (header_info, [(resref, type, bytes)])"""
    d = open(path, 'rb').read()
    ftype = d[:8]
    lc, lsz, cnt, off_loc, off_key, off_res, by, bd, desc = struct.unpack_from('<9I', d, 8)
    esz = (off_res - off_key) // cnt if cnt else 24
    out = []
    for i in range(cnt):
        o = off_key + i * esz
        name = d[o:o + esz - 8].split(b'\0')[0].decode('latin1')
        rid, rtype = struct.unpack_from('<IH', d, o + esz - 8)
        roff, rsize = struct.unpack_from('<II', d, off_res + i * 8)
        out.append((name, rtype, d[roff:roff + rsize]))
    return (ftype, by, bd, desc, d[off_loc:off_key]), out

def write_erf(path, header, resources):
    ftype, by, bd, desc, locblob = header
    cnt = len(resources)
    off_loc = 160
    off_key = off_loc + len(locblob)
    off_res = off_key + cnt * 24
    off_data = off_res + cnt * 8
    keys, rl, blob = bytearray(), bytearray(), bytearray()
    for i, (name, rtype, data) in enumerate(resources):
        assert len(name) <= 16, name
        keys += name.encode('latin1').ljust(16, b'\0') + struct.pack('<IHH', i, rtype, 0)
        rl += struct.pack('<II', off_data + len(blob), len(data))
        blob += data
    hdr = ftype + struct.pack('<9I', 0, 0, cnt, off_loc, off_key, off_res, by, bd, desc)
    hdr = hdr.ljust(160, b'\0')
    with open(path, 'wb') as f:
        f.write(hdr + locblob + keys + rl + blob)

