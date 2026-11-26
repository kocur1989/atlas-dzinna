r"""Raise the engine's tileset limit (24 -> 64 different tilesets per module) in djinni!.exe and witcher.exe.

The limit (found 2026-10-22, see nowa_mapa_procedura.md) is not in the module file: the tileset manager object
(0x310 B, allocated with 'push 0x310') holds two fixed arrays of 24 entries — tileset pointers at +0x00 and
reference counts at +0x60 — followed by a 0x250 B letter/variant cache at +0xC0 that other code uses. When all 24
slots are taken the register function returns NULL, area loading fails and D'jinni reports
'Cannot recover from errors, during module loading process. Error id: 3'.

Patch: the object grows to 0x510 B and the arrays move to its END (pointers +0x310, refcounts +0x410, 64 entries
each), so the cache at +0xC0 and every other field keep their offsets. Every instruction that touched the arrays
(only in the constructor, register, unregister and clear-all functions — a full scan of .text found no others) is
replaced by a jump into a new executable section '.tset' that does the same with the new offsets and 64, then
jumps back. The functions are located by byte signatures, so the same code serves both executables (they are
identical at these places); every expected byte is verified before anything is written.
usage: patch_tilesety.py            patch both (backups in sciezki.ORYGINALY, else tilesety_backup\)
       patch_tilesety.py --undo     restore both from the backups (hash-checked)
       patch_tilesety.py --out DIR  write patched copies to DIR, originals untouched (for inspection / tests)
       patch_tilesety.py --check    only report the state of the installed files"""
import hashlib, json, os, re, shutil, struct, sys, time

from sciezki import GRA as GAME, ORYGINALY
EXES = [os.path.join(GAME, 'System', 'djinni!.exe'), os.path.join(GAME, 'System', 'witcher.exe')]
BACKUP = ORYGINALY or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tilesety_backup')
SECTION = b'.tset'
SLOTS, OLD_SLOTS = 64, 24
PTR, REF = 0x310, 0x410                  # new array offsets inside the manager object
OLD_SIZE, NEW_SIZE = 0x310, PTR + 2 * 4 * SLOTS

# Anchors: byte signatures (from djinni!.exe) that occur exactly once; hooks are given relative to them.
# Each hook: (anchor, offset, expected original bytes, cave assembly or None for an in-place byte replacement).
# {h} = the hook's own address (jump targets inside the original function are h +/- a constant).
A_CTOR = bytes.fromhex('8bd133c933c0890c82894c826083c00183f8187cf15733c08dba')          # 0xab4060
A_UNREG = bytes.fromhex('8b44240456578bf933f68d9b000000003904b7')                      # 0xab3ee0
A_REG = bytes.fromhex('83ec2c56578bf933f68bff8b04b785c0')                              # 0xab40a5
A_CLEAR = bytes.fromhex('33f6eb038d49008b0cb785c9740f8b018b106a01ffd2c704b700000000')  # 0xab6909 (after the call)
A_ALLOC = bytes.fromhex('6810030000897c241c8906')                                       # 0xa433b8  push 0x310
HOOKS = [
    # constructor: zero both arrays
    ('ctor', A_CTOR, 6, '890c82894c826083c00183f8187cf1',
     'L: mov dword ptr [edx+eax*4+{PTR}], ecx; mov dword ptr [edx+eax*4+{REF}], ecx; add eax, 1; cmp eax, {SLOTS}; jl L; jmp {h}+15'),
    # unregister(tileset*): find slot, refcount--, delete at 0
    ('unreg_find', A_UNREG, 0x10, '3904b7740d83c60183fe187cf3',
     'L: cmp dword ptr [edi+esi*4+{PTR}], eax; je {h}+0x12; add esi, 1; cmp esi, {SLOTS}; jl L; jmp {h}+13'),
    ('unreg_dec', A_UNREG, 0x22, '8344b760ff837cb760007f1e8b0cb7',
     'add dword ptr [edi+esi*4+{REF}], -1; cmp dword ptr [edi+esi*4+{REF}], 0; jg {h}+0x2a; mov ecx, dword ptr [edi+esi*4+{PTR}]; jmp {h}+15'),
    ('unreg_zero', A_UNREG, 0x3d, 'c704b700000000c744b76000000000',
     'mov dword ptr [edi+esi*4+{PTR}], 0; mov dword ptr [edi+esi*4+{REF}], 0; jmp {h}+15'),
    # register(name...): search by name, then a free slot, then load
    ('reg_find', A_REG, 0x0b, '8b04b785c0742e',
     'mov eax, dword ptr [edi+esi*4+{PTR}]; test eax, eax; je {h}+0x35; jmp {h}+7'),
    ('reg_find_n', A_REG, 0x43, '83fe18', None),                                       # cmp esi, 24 -> 64
    ('reg_free', A_REG, 0x4b, '833cb7007438',
     'cmp dword ptr [edi+esi*4+{PTR}], 0; je {h}+0x3e; jmp {h}+6'),
    ('reg_free_n', A_REG, 0x54, '83fe18', None),
    ('reg_hit', A_REG, 0x6e, '8344b760018b04b7',
     'add dword ptr [edi+esi*4+{REF}], 1; mov eax, dword ptr [edi+esi*4+{PTR}]; jmp {h}+8'),
    ('reg_store', A_REG, 0xc2, '8904b77492',
     'mov dword ptr [edi+esi*4+{PTR}], eax; je {h}-0x69; jmp {h}+5'),
    ('reg_name', A_REG, 0xdb, '8b0cb78d54241c',
     'mov ecx, dword ptr [edi+esi*4+{PTR}]; lea edx, [esp+0x1c]; jmp {h}+7'),
    ('reg_fail', A_REG, 0x107, '8b0cb783c408',
     'mov ecx, dword ptr [edi+esi*4+{PTR}]; add esp, 8; jmp {h}+6'),
    ('reg_clear', A_REG, 0x11d, 'c704b700000000',
     'mov dword ptr [edi+esi*4+{PTR}], 0; jmp {h}+7'),
    ('reg_done', A_REG, 0x146, '8b04b78b4c2434c744b76001000000',
     'mov eax, dword ptr [edi+esi*4+{PTR}]; mov ecx, dword ptr [esp+0x34]; mov dword ptr [edi+esi*4+{REF}], 1; jmp {h}+15'),
    # clear all (destructor)
    ('clear_get', A_CLEAR, 0x07, '8b0cb785c9740f',
     'mov ecx, dword ptr [edi+esi*4+{PTR}]; test ecx, ecx; je {h}+0x16; jmp {h}+7'),
    ('clear_z1', A_CLEAR, 0x16, 'c704b700000000',
     'mov dword ptr [edi+esi*4+{PTR}], 0; jmp {h}+7'),
    ('clear_z2', A_CLEAR, 0x1d, 'c704b700000000c744b76000000000' + '83c60183fe187cd3',
     'mov dword ptr [edi+esi*4+{PTR}], 0; mov dword ptr [edi+esi*4+{REF}], 0; add esi, 1; cmp esi, {SLOTS}; jl {h}-0x16; jmp {h}+23'),
    # allocation size
    ('alloc', A_ALLOC, 0, '6810030000', None),
]
BYTE_PATCH = {'reg_find_n': bytes.fromhex('83fe') + bytes([SLOTS]), 'reg_free_n': bytes.fromhex('83fe') + bytes([SLOTS]),
              'alloc': b'\x68' + struct.pack('<I', NEW_SIZE)}


class PE:
    def __init__(self, data):
        self.d = bytearray(data)
        d = self.d
        self.pe = struct.unpack_from('<I', d, 0x3c)[0]
        self.nsec = struct.unpack_from('<H', d, self.pe + 6)[0]
        self.opt = self.pe + 24
        self.base = struct.unpack_from('<I', d, self.opt + 28)[0]
        self.sec_align, self.file_align = struct.unpack_from('<2I', d, self.opt + 32)
        self.sec_table = self.opt + struct.unpack_from('<H', d, self.pe + 20)[0]
        self.sects = []
        for i in range(self.nsec):
            o = self.sec_table + 40 * i
            vs, va, rs, ra = struct.unpack_from('<4I', d, o + 8)
            self.sects.append((d[o:o + 8].rstrip(b'\0'), va, vs, ra, rs))

    def va2off(self, v):
        for n, va, vs, ra, rs in self.sects:
            if self.base + va <= v < self.base + va + rs:
                return ra + v - self.base - va
        raise ValueError(hex(v))

    def off2va(self, off):
        for n, va, vs, ra, rs in self.sects:
            if ra <= off < ra + rs:
                return self.base + va + off - ra
        raise ValueError(hex(off))

    def find_once(self, sig):
        n, va, vs, ra, rs = self.sects[0]
        assert n == b'.text'
        k = self.d.find(sig, ra, ra + rs)
        assert k >= 0, f'sygnatura {sig.hex()} nie znaleziona'
        assert self.d.find(sig, k + 1, ra + rs) < 0, f'sygnatura {sig.hex()} występuje więcej niż raz'
        return self.off2va(k)

    def add_section(self, name, code, flags=0x60000020):
        """append an executable section holding `code`; returns its VA"""
        assert self.sec_table + 40 * (self.nsec + 1) <= struct.unpack_from('<I', self.d, self.opt + 60)[0], 'brak miejsca w tablicy sekcji'
        align = lambda x, a: (x + a - 1) // a * a
        last = max(self.sects, key=lambda s: s[1])
        va = align(last[1] + last[2], self.sec_align)
        raw = align(len(self.d), self.file_align)
        rs = align(len(code), self.file_align)
        self.d += b'\0' * (raw - len(self.d)) + bytes(code) + b'\0' * (rs - len(code))
        o = self.sec_table + 40 * self.nsec
        hdr = name.ljust(8, b'\0') + struct.pack('<6I2HI', len(code), va, rs, raw, 0, 0, 0, 0, flags)
        assert len(hdr) == 40
        self.d[o:o + 40] = hdr
        self.nsec += 1
        struct.pack_into('<H', self.d, self.pe + 6, self.nsec)
        struct.pack_into('<I', self.d, self.opt + 56, align(va + len(code), self.sec_align))     # SizeOfImage
        struct.pack_into('<I', self.d, self.opt + 4, struct.unpack_from('<I', self.d, self.opt + 4)[0] + rs)  # SizeOfCode
        self.sects.append((name, va, len(code), raw, rs))
        return self.base + va

    def has_section(self, name):
        return any(s[0] == name for s in self.sects)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def patch(data):
    """returns (patched bytes, report lines)"""
    import keystone
    ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
    pe = PE(data)
    assert not pe.has_section(SECTION), 'plik jest już załatany (sekcja .tset)'
    anchors = {}
    plan = []
    for name, anchor, off, expect, asm in HOOKS:
        if anchor not in anchors:
            anchors[anchor] = pe.find_once(anchor)
        h = anchors[anchor] + off
        exp = bytes.fromhex(expect)
        got = bytes(pe.d[pe.va2off(h):pe.va2off(h) + len(exp)])
        assert got == exp, f'{name} @{h:#x}: oczekiwano {exp.hex()}, jest {got.hex()}'
        plan.append((name, h, exp, asm))
    # the cave: every hook's replacement code, one after another, assembled at its final address
    last = max(pe.sects, key=lambda s: s[1])
    cave_va = pe.base + (last[1] + last[2] + pe.sec_align - 1) // pe.sec_align * pe.sec_align
    code = bytearray()
    report = []
    jumps = {}
    for name, h, exp, asm in plan:
        if asm is None:
            continue
        src = asm.format(PTR=PTR, REF=REF, SLOTS=SLOTS, h='{h}')
        src = re.sub(r'\{h\}([+-](?:0x[0-9a-f]+|\d+))?', lambda m: hex(h + int(m.group(1) or '0', 0)), src)
        enc, _ = ks.asm(src, cave_va + len(code))
        jumps[name] = cave_va + len(code)
        report.append(f'  {name:12s} {h:#x} ({len(exp):2d} B) -> {cave_va + len(code):#x} ({len(enc)} B)')
        code += bytes(enc)
    sec_va = pe.add_section(SECTION, code)
    assert sec_va == cave_va
    for name, h, exp, asm in plan:
        o = pe.va2off(h)
        if asm is None:
            new = BYTE_PATCH[name]
            report.append(f'  {name:12s} {h:#x}: {exp.hex()} -> {new.hex()}')
        else:
            rel = jumps[name] - (h + 5)
            new = b'\xe9' + struct.pack('<i', rel) + b'\x90' * (len(exp) - 5)
        assert len(new) == len(exp)
        pe.d[o:o + len(new)] = new
    report.append(f'  sekcja {SECTION.decode()} @ {sec_va:#x}, {len(code)} B kodu; obiekt menedżera {OLD_SIZE:#x} -> {NEW_SIZE:#x} B, '
                  f'tablice +{PTR:#x}/+{REF:#x}, {SLOTS} slotów')
    return bytes(pe.d), report


def check_patched(path):
    pe = PE(open(path, 'rb').read())
    return pe.has_section(SECTION)


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    manifest = os.path.join(BACKUP, 'patch_tilesety.json')
    if '--check' in argv:
        for p in EXES:
            print(f'{os.path.basename(p):12s} {"ZAŁATANY (64 tilesety)" if check_patched(p) else "oryginalny (24 tilesety)"}  md5 {md5(p)}')
        return
    if '--undo' in argv:
        info = json.load(open(manifest))
        for p in EXES:
            b = os.path.join(BACKUP, os.path.basename(p))
            assert md5(b) == info[os.path.basename(p)]['md5'], f'kopia {b} nie zgadza się z zapisanym hashem'
            shutil.copyfile(b, p)
            print(f'przywrócono {p} z {b} (md5 {info[os.path.basename(p)]["md5"]})')
        return
    out_dir = argv[argv.index('--out') + 1] if '--out' in argv else None
    info = json.load(open(manifest)) if os.path.exists(manifest) else {}
    for p in EXES:
        name = os.path.basename(p)
        data = open(p, 'rb').read()
        print(f'== {name} ({len(data)} B, md5 {md5(p)})')
        patched, report = patch(data)
        print('\n'.join(report))
        if out_dir:
            dst = os.path.join(out_dir, name)
        else:
            os.makedirs(BACKUP, exist_ok=True)
            b = os.path.join(BACKUP, name)
            if not os.path.exists(b):
                shutil.copyfile(p, b)
                print(f'  kopia oryginału: {b}')
            info[name] = {'md5': md5(b), 'size': len(data), 'backup': b, 'patched': time.strftime('%Y-%m-%d %H:%M')}
            json.dump(info, open(manifest, 'w'), indent=1)
            dst = p
        with open(dst, 'wb') as fh:
            fh.write(patched)
        print(f'  zapisano {dst} ({len(patched)} B)')


if __name__ == '__main__':
    main(sys.argv[1:])
