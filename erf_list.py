import struct, sys, collections

T = {1:'bmp',3:'tga',4:'wav',6:'plt',7:'ini',10:'txt',2002:'mdl',2009:'nss',2010:'ncs',2012:'are',2013:'set',
     2014:'ifo',2015:'bic',2016:'wok',2017:'2da',2022:'txi',2023:'git',2025:'uti',2027:'utc',2029:'dlg',
     2030:'itp',2032:'utt',2033:'dds',2035:'uts',2036:'ltr',2037:'gff',2038:'fac',2040:'ute',2042:'utd',
     2044:'utp',2045:'dft',2046:'gic',2047:'gui',2051:'utm',2052:'dwk',2053:'pwk',2056:'jrl',2058:'utw',
     2060:'ssf',2064:'ndb',2065:'ptm',2066:'ptt',3000:'lyt',3001:'vis',3007:'tpc',3008:'mdx',3015:'mp3',
     3018:'qdb',3019:'qst',3020:'npc',3021:'spn',3022:'utx',3023:'mmd',3024:'smm',3025:'uta',3026:'mde',
     3027:'mdv',3028:'mda',3029:'mba',3030:'oct',3031:'bfx',3032:'pdb',3033:'TheWitcherSave',3034:'pvs',
     3035:'cfx',3036:'luc',3038:'prb',3039:'cam',3040:'vds',3041:'bin',3042:'wob',3043:'api',3044:'properties',
     3045:'png',2083:'qdb',2084:'qst',2085:'npc',2086:'spn',2070:'phy',2074:'cut'}

def entries(path):
    with open(path, 'rb') as f:
        d = f.read(160)
        cnt, off_loc, off_key, off_res = struct.unpack_from('<4I', d, 16)
        f.seek(off_key)
        kl = f.read(off_res - off_key)
        esz = len(kl) // cnt if cnt else 24
        rlen = esz - 8
        f.seek(off_res)
        rl = f.read(cnt * 8)
        for i in range(cnt):
            o = i * esz
            name = kl[o:o+rlen].split(b'\0')[0].decode('latin1')
            rid, rtype = struct.unpack_from('<IH', kl, o + rlen)
            roff, rsize = struct.unpack_from('<II', rl, i * 8)
            yield name, T.get(rtype, str(rtype)), roff, rsize

if __name__ == '__main__':
    path = sys.argv[1]
    flt = sys.argv[2] if len(sys.argv) > 2 else None
    es = list(entries(path))
    c = collections.Counter(e[1] for e in es)
    print(path, len(es), 'entries;', dict(c.most_common()))
    for n, t, o, s in es:
        if flt and t not in flt.split(','):
            continue
        print(f'  {n}.{t}  {s}')

