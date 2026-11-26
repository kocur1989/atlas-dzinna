r"""Okno „Wygląd wody”: suwaki tafli rzeki / jeziora (fale, zmarszczki, prędkość, błyski, odbicie, kolor, przejrzystość)
dla map z kluczem WODA (nowa_mapa.py / Kreator obszarów).

„Zapisz w module” (kilka sekund, bez przebudowy mapy):
  * mapy\<tileset>.json: WODA "wyglad" {...} i "przejrzystosc" (każda następna przebudowa użyje tych wartości),
  * w gotowym module <MODUL>.adv i w _obszary\<tileset>\<tileset>.mdb: linie materiału water_running (woda.shader_lines
    mają liczby o stałej szerokości, więc podmiana jest bajt w bajt) i tekstura głębokości <tileset>_woda
    (przejrzystość przy brzegu i piana), przeliczona z projektu tak samo jak przy budowie.
Moduł nie może być wtedy otwarty w D'jinni: D'jinni nadpisuje .adv swoją kopią przy Play / zapisie.
Kopia modułu sprzed pierwszego zapisu: kopie\przygoda\<MODUL>_przed_suwakami.adv (w folderze kreatora)
usage: woda_suwaki.py [tileset]      (bez okna: woda_suwaki.py --zapisz <tileset>  zapisuje to, co jest w configu)"""
import json, math, os, shutil, struct, subprocess, sys, threading
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import woda
import sciezki
import uruchom
from w1res import T_MDB, T_DDS
MAPY = os.path.join(HERE, 'mapy')
MODULY = sciezki.MODULY                     # folder modułów z Ustawień kreatora
KOPIE = sciezki.w_kopii('przygoda')         # kopie robocze w folderze kreatora
NAZWY = {'fale': 'Siła fal', 'wielkosc': 'Wielkość zmarszczek', 'predkosc': 'Prędkość fal i nurtu',
         'blyski': 'Błyski słońca', 'ostrosc': 'Ostrość błysków', 'odbicie': 'Odbicie nieba i drzew',
         'znieksztalcenie': 'Falowanie odbicia i dna'}
OPISY = {'fale': 'jak mocno fale marszczą taflę (gra: 20; 0 = lustro bez fal)',
         'wielkosc': 'większe = szersze, łagodne fale; mniejsze = drobna zmarszczka (gra: 1)',
         'predkosc': 'jak szybko fale i piana płyną; 0 = stoją (gra: 1)',
         'blyski': 'odblaski słońca na falach (gra: 0,5)',
         'ostrosc': 'wysoko = małe ostre iskry, nisko = szeroki połysk (gra: 32)',
         'odbicie': 'ile nieba i drzew odbija się także z góry (gra: 0; jaskinia gl26: 0,4)',
         'znieksztalcenie': 'jak mocno fale wyginają odbicie i widoczne dno (gra: 1)'}
KROK = {'fale': 0.5, 'wielkosc': 0.05, 'predkosc': 0.05, 'blyski': 0.01, 'ostrosc': 1.0, 'odbicie': 0.01,
        'znieksztalcenie': 0.05}
GRA = {'fale': 20.0, 'wielkosc': 1.0, 'predkosc': 1.0, 'blyski': 0.5, 'ostrosc': 32.0, 'odbicie': 0.0,
       'znieksztalcenie': 1.0}
WZORY = [('Rzeka Kaer Morhen', dict(GRA, kolor=[0.25, 0.37, 0.3]), 0.0),
         ('Jezioro Brzeg', dict(GRA, kolor=[0.35, 0.67, 0.1]), 0.0),
         ('Grobla', dict(GRA, kolor=[0.3, 0.6, 0.3]), 0.0)]


# ------------------------------------------------------------------ projects
def projekty():
    """[(tileset, MODUL)] map configs with a stream / river / lake"""
    out = []
    for fn in sorted(os.listdir(MAPY)):
        if not fn.endswith('.json'):
            continue
        try:
            c = json.load(open(os.path.join(MAPY, fn), encoding='utf-8'))
        except (ValueError, OSError):
            continue
        w = c.get('WODA')
        if isinstance(w, str):
            try:
                w = json.loads(w)
            except ValueError:
                continue
        if isinstance(w, dict) and (w.get('strumien') or w.get('jezioro') or w.get('rzeki') or w.get('zbiorniki'))                 and c.get('MODUL'):
            out.append((c.get('TILESET', fn[:-5]), c['MODUL']))
    return out


def wczytaj(ts):
    path = os.path.join(MAPY, f'{ts}.json')
    cfg = json.load(open(path, encoding='utf-8'))
    w = cfg['WODA']
    return cfg, (json.loads(w) if isinstance(w, str) else w)


def zapisz_config(ts, look, przejrzystosc):
    path = os.path.join(MAPY, f'{ts}.json')
    cfg = json.load(open(path, encoding='utf-8'))
    as_text = isinstance(cfg['WODA'], str)
    w = json.loads(cfg['WODA']) if as_text else cfg['WODA']
    w['wyglad'] = {k: round(float(look[k]), 3) for k, *_ in woda.WYGLAD}
    w['wyglad']['kolor'] = [round(float(c), 3) for c in look['kolor']]
    w['przejrzystosc'] = round(float(przejrzystosc), 3)
    cfg['WODA'] = json.dumps(w, ensure_ascii=False) if as_text else w
    raw = open(path, 'rb').read().decode('utf-8')           # keep the file's own indent and line ends
    nl = chr(13) + chr(10) if chr(13) + chr(10) in raw else chr(10)
    lines = raw.replace(chr(13), '').split(chr(10))
    second = lines[1] if len(lines) > 1 else ''
    ind = (len(second) - len(second.lstrip(' '))) or 1
    txt = json.dumps(cfg, ensure_ascii=False, indent=ind).replace(chr(10), nl)
    open(path, 'wb').write((txt + (nl if raw.endswith(chr(10)) else '')).encode('utf-8'))
    return w


# ------------------------------------------------------------------ writing into a built module
def djinni_otwarty(modul):
    """True when a D'jinni window has this module open (its title ends with the module name)"""
    if os.name != 'nt':
        return False
    import ctypes
    from ctypes import wintypes
    titles = []
    cb_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        n = ctypes.windll.user32.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            ctypes.windll.user32.GetWindowTextW(h, b, n + 1)
            titles.append(b.value)
        return True
    ctypes.windll.user32.EnumWindows(cb_t(cb), 0)
    m = modul.lower()
    return any("d'jinni" in t.lower() and m in t.lower() for t in titles)


def _erf_zasob(data, name, rtype):
    """(offset, size) of a resource inside an ERF / .adv"""
    cnt, off_loc, off_key, off_res = struct.unpack_from('<4I', data, 16)
    esz = (off_res - off_key) // cnt if cnt else 24
    for i in range(cnt):
        o = off_key + i * esz
        nm = bytes(data[o:o + esz - 8]).split(b'\0')[0].decode('latin1').lower()
        rt = struct.unpack_from('<H', data, o + esz - 4)[0]
        if nm == name.lower() and rt == rtype:
            return struct.unpack_from('<II', data, off_res + i * 8)
    return None


def _preset(speed, nurt, tafla):
    """which preset a water node was built with, from the signs / proportions of its speeds (they are only scaled by
    'predkosc'): a river (all >= 0, 'szybki' l08 or 'wolny' gl09), a lake (mixed signs), a pond (all < 0)"""
    if min(speed) >= 0:
        if max(speed) <= 0:
            return nurt
        r = speed[2] / max(speed[0], 1e-9)
        return woda.NURT['szybki'] if r > 2.5 else woda.NURT['wolny']
    if max(speed) < 0:
        return woda.TAFLA['staw']
    return woda.TAFLA['jezioro']


def linie_wody(mdb_bytes, wcfg):
    """-> [(offset of the line block, old block length, new block bytes)] for every water_running node"""
    import mdb
    m = mdb.Model(bytes(mdb_bytes))
    look = woda.look_of(wcfg)
    nurt = woda.NURT[wcfg.get('nurt', 'szybki')]
    tafla = woda.TAFLA[(wcfg.get('jezioro') or {}).get('rodzaj', 'jezioro')]
    out = []
    for n in m.nodes:
        if n.mesh is None or n.mesh['kind'] != 'trimesh':
            continue
        try:
            old = m.tex_strings(n)
        except (struct.error, UnicodeDecodeError):
            continue
        if not old or old[0] != 'shader water_running':
            continue
        o = m.off_tex + n.mesh['tex_info']
        cnt = struct.unpack_from('<I', m.d, o)[0]
        p = e = o + 8
        for _ in range(cnt):
            e = m.d.index(b'\0', e) + 1
        get = {l.split()[1]: l.split()[2:] for l in old if len(l.split()) > 2}
        tex = get['depth_texture'][0]
        wobble = float(get['bump_scales'][0])
        speed = [float(v) for v in get['water_speed']]
        preset = _preset(speed, nurt, tafla)
        new = woda.shader_lines(tex, preset, wobble, look)
        if len(new) != cnt:
            raise ValueError(f'węzeł wody ma {cnt} linii materiału, nowe {len(new)} - przebuduj moduł')
        blob = b''.join(b' ' + l.encode('latin1') + b' \r\n\0' for l in new)
        if len(blob) > e - p:
            raise ValueError('linie materiału dłuższe niż w module (moduł zbudowany starszą wersją) - przebuduj moduł '
                             'raz przyciskiem „Przebuduj moduł”, potem zapis działa w kilka sekund')
        out.append((p, e - p, blob + b'\0' * (e - p - len(blob))))
    return out


def tekstura_glebokosci(cfg, wcfg):
    """<tileset>_woda.dds computed exactly as nowa_mapa builds it (same heights of the project)"""
    import nowa_mapa
    from w1res import ResIndex
    ts = cfg['TILESET']
    nowa_mapa.load_config(ts)
    nowa_mapa.set_heights(np.load(os.path.join(HERE, '_obszary', ts, f'{ts}_wysokosci.npy')))
    w = woda.Woda(wcfg, ts, nowa_mapa.HALF, nowa_mapa.hsample)
    return w.depth_files(ResIndex().get('river_alpha', T_DDS)[:128])   # {name.dds: bytes}, every stream / lake


def zapisz_modul(ts, log=print):
    """the WODA of the config -> the built module + the project's .mdb (in place)"""
    cfg, wcfg = wczytaj(ts)
    modul = cfg['MODUL']
    adv = os.path.join(MODULY, modul + '.adv')
    if not os.path.isfile(adv):
        raise FileNotFoundError(f'nie ma modułu {adv} - zbuduj go najpierw (Przebuduj moduł)')
    if djinni_otwarty(modul):
        raise RuntimeError(f"moduł {modul} jest otwarty w D'jinni - zamknij go (Close Module), D'jinni nadpisałby zmiany")
    data = bytearray(open(adv, 'rb').read())
    hit = _erf_zasob(data, ts, T_MDB)
    if not hit:
        raise ValueError(f'w {modul}.adv nie ma modelu {ts}')
    roff, rsize = hit
    zmiany = linie_wody(data[roff:roff + rsize], wcfg)
    if not zmiany:
        raise ValueError('w modelu nie ma wody water_running')
    for p, ln, blob in zmiany:
        data[roff + p:roff + p + ln] = blob
    tekstury = tekstura_glebokosci(cfg, wcfg)
    tex_ok = True
    for fn, dds in tekstury.items():
        th = _erf_zasob(data, fn[:-4], T_DDS)
        if th and th[1] == len(dds):
            data[th[0]:th[0] + th[1]] = dds
        else:
            tex_ok = False
    os.makedirs(KOPIE, exist_ok=True)
    kopia = os.path.join(KOPIE, f'{modul}_przed_suwakami.adv')
    if not os.path.exists(kopia):
        shutil.copy2(adv, kopia)
    tmp = adv + '.suwaki'
    open(tmp, 'wb').write(data)
    os.replace(tmp, adv)
    # the project's copies, so a module re-packed without a rebuild has the same water
    mpath = os.path.join(HERE, '_obszary', ts, f'{ts}.mdb')
    if os.path.isfile(mpath):
        md = bytearray(open(mpath, 'rb').read())
        for p, ln, blob in linie_wody(md, wcfg):
            md[p:p + ln] = blob
        open(mpath, 'wb').write(md)
    for fn, dds in tekstury.items():
        tpath = os.path.join(HERE, '_obszary', ts, fn)
        if os.path.isfile(tpath) and os.path.getsize(tpath) == len(dds):
            open(tpath, 'wb').write(dds)
    log(f'zapisano w {modul}.adv: {len(zmiany)} węzł(y) wody'
        + (', tekstura głębokości' if tex_ok else ' (tekstura głębokości bez zmian - inny rozmiar, przebuduj moduł)'))
    return len(zmiany)


# ------------------------------------------------------------------ window
def okno(start=None):
    """okno suwaków we wspólnym wyglądzie kreatora (wyglad.py, OKNA_PLAN.md etap 5); komunikaty przez jezyk.t"""
    import tkinter as tk
    from tkinter import ttk, messagebox, colorchooser
    sys.path.insert(0, os.path.join(HERE, 'kreator_obszarow'))
    import jezyk, wyglad
    from wyglad import C, PX, F_MALY
    root = tk.Tk()
    jezyk.przygotuj(root)                     # język interfejsu kreatora
    wyglad.styl(root)
    T = jezyk.t
    root.title('Wygląd wody')
    root.configure(bg=C['bg'])
    root.resizable(False, False)
    lista = projekty()
    if not lista:
        messagebox.showinfo('Wygląd wody', 'Nie ma map z rzeką ani jeziorem (klucz WODA i MODUL w mapy\\*.json).')
        return
    pad = dict(padx=10, pady=3)

    def etyk(rodzic, tekst, dim=False, **kw):
        return tk.Label(rodzic, text=tekst, bg=rodzic['bg'], fg=C['dim'] if dim else C['fg'], anchor='w',
                        justify='left', font=F_MALY if dim else ('Segoe UI', 9), **kw)

    def suwak(rodzic, v, lo, hi, krok):
        """ttk.Scale jak w innych oknach + wartość po prawej; skok co krok"""
        f = tk.Frame(rodzic, bg=rodzic['bg'])
        cyfry = max(0, -int(math.floor(math.log10(krok)))) if krok < 1 else 0
        war = tk.Label(f, bg=rodzic['bg'], fg=C['accent'], width=6, anchor='e', font=F_MALY)

        def ruch(*_):
            x = round(round(v.get() / krok) * krok, 6)
            if abs(x - v.get()) > 1e-9:
                v.set(x)
            war.config(text=f'{x:.{cyfry}f}')
        ttk.Scale(f, variable=v, from_=lo, to=hi, orient='horizontal', length=PX(300), command=ruch).pack(side='left')
        war.pack(side='left', padx=(6, 0))
        v.trace_add('write', ruch)
        return f
    top = tk.Frame(root, bg=C['bg'])
    top.grid(row=0, column=0, sticky='we', padx=10, pady=(10, 4))
    etyk(top, 'Mapa:').pack(side='left')
    wybor = tk.StringVar()
    nazwy = [f'{ts}  ({mod})' for ts, mod in lista]
    cb = ttk.Combobox(top, textvariable=wybor, values=nazwy, state='readonly', width=40)
    cb.pack(side='left', padx=6)
    zmienne = {}
    wyglad.naglowek(root, 'Tafla rzeki i jeziora', panel=False).grid(row=1, column=0, sticky='w', padx=10,
                                                                     pady=(8, 2))
    ramka = tk.Frame(root, bg=C['panel'])
    ramka.grid(row=2, column=0, sticky='we', **pad)
    for i, (k, lo, hi, _) in enumerate(woda.WYGLAD):
        v = tk.DoubleVar()
        zmienne[k] = v
        etyk(ramka, NAZWY[k], width=24).grid(row=2 * i, column=0, sticky='w', padx=8, pady=(4, 0))
        suwak(ramka, v, lo, hi, KROK[k]).grid(row=2 * i, column=1, padx=8, pady=(4, 0))
        etyk(ramka, OPISY[k], dim=True).grid(row=2 * i + 1, column=0, columnspan=2, sticky='w', padx=8)
    n = 2 * len(woda.WYGLAD)
    etyk(ramka, 'Kolor wody', width=24).grid(row=n, column=0, sticky='w', padx=8, pady=(6, 0))
    kolor = [0.25, 0.37, 0.3]
    probka = tk.Label(ramka, width=12, relief='flat', cursor='hand2')
    probka.grid(row=n, column=1, sticky='w', padx=8, pady=(6, 0))
    etyk(ramka, 'jaśniejszy = dno lepiej widać, ciemny = mętna woda; zabarwia widoczne dno', dim=True).grid(
        row=n + 1, column=0, columnspan=2, sticky='w', padx=8)
    przej = tk.DoubleVar()
    etyk(ramka, 'Przejrzystość przy brzegu', width=24).grid(row=n + 2, column=0, sticky='w', padx=8, pady=(6, 0))
    suwak(ramka, przej, 0.0, 1.0, 0.05).grid(row=n + 2, column=1, padx=8, pady=(6, 0))
    etyk(ramka, 'więcej = czystsze, płaskie płycizny i mniej piany (gra: 0); zmienia też teksturę głębokości',
         dim=True).grid(row=n + 3, column=0, columnspan=2, sticky='w', padx=8, pady=(0, 8))

    def pokaz_kolor():
        probka.configure(bg='#%02x%02x%02x' % tuple(int(round(c * 255)) for c in kolor))

    def wybierz_kolor(_=None):
        c = colorchooser.askcolor(color=probka.cget('bg'), title=T('Kolor wody'), parent=root)
        if c and c[0]:
            kolor[:] = [x / 255.0 for x in c[0]]
            pokaz_kolor()
    probka.bind('<Button-1>', wybierz_kolor)
    ttk.Button(ramka, text='Wybierz…', command=wybierz_kolor).grid(row=n, column=1, sticky='e', padx=8, pady=(6, 0))

    def ustaw(look, p=None):
        for k, *_ in woda.WYGLAD:
            zmienne[k].set(round(look[k], 3))
        kolor[:] = list(look['kolor'])
        pokaz_kolor()
        if p is not None:
            przej.set(p)

    wyglad.naglowek(root, 'Wzory z gry', panel=False).grid(row=3, column=0, sticky='w', padx=10, pady=(8, 2))
    wz = tk.Frame(root, bg=C['bg'])
    wz.grid(row=4, column=0, sticky='we', **pad)
    for i, (nazwa, look, p) in enumerate(WZORY):
        ttk.Button(wz, text=nazwa, command=lambda l=look, p=p: ustaw(l, p)).grid(row=0, column=i, padx=(0, 6), pady=4)

    def domyslne():
        _, w = wczytaj(aktualny())
        w = {k: v for k, v in w.items() if k not in ('wyglad', 'przejrzystosc')}
        ustaw(woda.look_of(w), woda.CLEAR)
    ttk.Button(wz, text='Domyślne narzędzia', command=domyslne).grid(row=0, column=len(WZORY), padx=(0, 6), pady=4)

    status = tk.StringVar(value=T('Wybierz mapę.'))
    dol = tk.Frame(root, bg=C['bg'])
    dol.grid(row=5, column=0, sticky='we', padx=10, pady=(10, 4))

    def aktualny():
        return lista[nazwy.index(wybor.get())][0]

    def wczytaj_mape(_=None):
        cfg, w = wczytaj(aktualny())
        ustaw(woda.look_of(w), float(w.get('przejrzystosc', woda.CLEAR)))
        status.set(T(f'{cfg["MODUL"]}.adv - ustaw suwaki i „Zapisz w module” (moduł zamknięty w D\'jinni).'))
    cb.bind('<<ComboboxSelected>>', wczytaj_mape)

    def biezacy_look():
        look = {k: zmienne[k].get() for k, *_ in woda.WYGLAD}
        look['kolor'] = list(kolor)
        return look

    def zapisz():
        ts = aktualny()
        try:
            zapisz_config(ts, biezacy_look(), przej.get())
            root.config(cursor='watch')
            root.update()
            n_ = zapisz_modul(ts, log=lambda s: status.set(T(s)))
            status.set(status.get() + T(' - otwórz moduł w grze / D\'jinni.'))
        except Exception as e:                      # shown to the user, nothing half-written (temp file + replace)
            messagebox.showerror('Wygląd wody', str(e))
            status.set(T('Nie zapisano: {0}').replace('{0}', str(e)))
        finally:
            root.config(cursor='')

    def przebuduj():
        ts = aktualny()
        modul = dict(lista)[ts]
        if djinni_otwarty(modul):
            messagebox.showerror('Wygląd wody', f"Moduł {modul} jest otwarty w D'jinni - zamknij go (Close Module).")
            return
        zapisz_config(ts, biezacy_look(), przej.get())
        status.set(T(f'Przebudowa {ts} (kilka minut)…'))
        btn_b.state(['disabled'])

        def run():
            p = subprocess.run(uruchom.polecenie('kreator_obszarow/generator.py', '--projekt', ts, '--modul'),
                               cwd=HERE, env=uruchom.srodowisko(), capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            ok = p.returncode == 0
            root.after(0, lambda: (status.set(T('Moduł przebudowany.') if ok else
                                              T('Przebudowa nie powiodła się: {0}').replace(
                                                  '{0}', (p.stderr or p.stdout)[-300:])),
                                   btn_b.state(['!disabled'])))
        threading.Thread(target=run, daemon=True).start()

    ttk.Button(dol, text='Zapisz w module', style='Glowny.TButton', command=zapisz).pack(side='left')
    btn_b = ttk.Button(dol, text='Przebuduj moduł', command=przebuduj)
    btn_b.pack(side='left', padx=8)
    tk.Label(root, textvariable=status, wraplength=PX(540), bg=C['bg'], fg=C['dim'], justify='left', anchor='w',
             font=F_MALY).grid(row=6, column=0, sticky='w', padx=10, pady=(0, 10))
    k = 0
    if start:
        for i, (ts, _) in enumerate(lista):
            if ts == start:
                k = i
    cb.current(k)
    wczytaj_mape()
    root.mainloop()


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--zapisz']:
        zapisz_modul(a[1])
    else:
        okno(a[0] if a else None)
