# -*- coding: utf-8 -*-
r"""Okno „O programie”: co potrafi, wymagania, ta wersja i plany, twórca, jak powstał program (pomoc AI), uwagi
autora, wersja gry, prawa CD PROJEKT RED, licencja, kontakt i zgłoszenie błędu. Treść przewijana (130% tekstu,
małe ekrany), przyciski na dole zawsze widoczne.
Wersja i autor: wersja.py (jedno miejsce, też dla paczka_wydania.py).
usage: o_programie.py"""
import os, platform, sys, webbrowser
from urllib.parse import quote
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import wersja

from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
SZER = 540
WERSJA_GRY = (1, 5, 0, 1304)                  # na tej wersji kreator powstał i jest sprawdzany (GOG, Enhanced Edition DC)


def wersja_pliku(exe):
    """(a, b, c, d) z zasobu wersji pliku .exe albo None"""
    try:
        import ctypes
        from ctypes import wintypes
        v = ctypes.windll.version
        n = v.GetFileVersionInfoSizeW(exe, None)
        if not n:
            return None
        buf = ctypes.create_string_buffer(n)
        if not v.GetFileVersionInfoW(exe, 0, n, buf):
            return None
        wsk, dl = ctypes.c_void_p(), wintypes.UINT()
        if not v.VerQueryValueW(buf, '\\', ctypes.byref(wsk), ctypes.byref(dl)):
            return None
        ms, ls = ctypes.cast(wsk, ctypes.POINTER(wintypes.DWORD * 4)).contents[2:4]
        return ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF
    except Exception:
        return None


def twoja_gra():
    """(wersja tekstem albo None, wydanie: GOG / Steam / None) gry ustawionej w kreatorze"""
    try:
        import sciezki
        gra = sciezki.znajdz_gre()[0]
    except Exception:
        return None, None
    w = wersja_pliku(os.path.join(gra, 'System', 'witcher.exe'))
    if os.path.isfile(os.path.join(gra, 'goggame-1207658924.dll')):
        wyd = 'GOG'
    elif 'steamapps' in gra.lower() or os.path.isfile(os.path.join(gra, 'System', 'steam_api.dll')):
        wyd = 'Steam'
    else:
        wyd = None
    return ('.'.join(map(str, w)) if w else None), wyd


def plik_programu(*nazwy):
    """pierwszy istniejący plik: obok programu (paczka), potem miejsca z warsztatu (uruchomienie z kodu)"""
    for n in nazwy:
        q = os.path.normpath(os.path.join(EKS, n))
        if os.path.isfile(q):
            return q
    return None


def tekst_zgloszenia():
    """(temat, treść) e-maila z błędem: wersje programu, gry i Windows, szkielet opisu"""
    import jezyk
    w, wyd = twoja_gra()
    gra = (w or '?') + (f' ({wyd})' if wyd else '')
    temat = f'{jezyk.t("Atlas Dżinna")} {wersja.WERSJA} — {jezyk.t("błąd")}'
    tresc = '\n'.join([
        f'{jezyk.t("Wersja kreatora")}: {wersja.WERSJA}',
        f'{jezyk.t("Wersja gry")}: {gra}',
        f'Windows: {platform.version()}',
        '',
        jezyk.t('Co robiłeś (krok po kroku):'),
        '',
        jezyk.t('Co się stało i czego się spodziewałeś:'),
        '',
        jezyk.t('Dołącz plik kreator_log.txt z folderu programu (i zrzut ekranu, jeśli się da).'),
    ])
    return temat, tresc


class OProgramie:
    def __init__(self, master):
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        d.title('O programie')
        if master.winfo_viewable():
            d.transient(master)
        d.resizable(False, True)
        dol = tk.Frame(d, bg=C['bg'])                    # przyciski pierwsze: przy małym oknie nie znikają
        dol.pack(side='bottom', fill='x', padx=24, pady=(4, 16))
        tk.Frame(d, bg=C['line'], height=1).pack(side='bottom', fill='x')
        cv = tk.Canvas(d, bg=C['bg'], highlightthickness=0, bd=0)
        pas = ttk.Scrollbar(d, orient='vertical', command=cv.yview)
        cv.configure(yscrollcommand=pas.set)
        cv.pack(side='left', fill='both', expand=True)
        kolumny = tk.Frame(cv, bg=C['bg'])
        cv.create_window(24, 20, window=kolumny, anchor='nw')
        f = tk.Frame(kolumny, bg=C['bg'])                 # lewa: o programie; prawa: luźne uwagi (okno niższe)
        f.pack(side='left', anchor='n')
        tk.Frame(kolumny, bg=C['line'], width=1).pack(side='left', fill='y', padx=20)
        fu = tk.Frame(kolumny, bg=C['bg'])
        fu.pack(side='left', anchor='n')

        def lab(t, kolor=C['fg'], czc=('Segoe UI', 10), pady=(0, 6), r=None):
            tk.Label(r or f, text=t, bg=C['bg'], fg=kolor, font=czc, justify='left', anchor='w',
                     wraplength=SZER).pack(fill='x', pady=pady)

        def sekcja(t, r=None):
            tk.Frame(r or f, bg=C['line'], height=1).pack(fill='x', pady=(8, 8))
            lab(t, C['accent'], ('Segoe UI', 10, 'bold'), (0, 4), r)

        def lab_skreslone(czesci, r):
            """akapit z przekreślonym słowem: [(tekst, skreślony?)], każda część tłumaczona osobno"""
            import jezyk
            tx = tk.Text(r, bg=C['bg'], fg=C['fg'], font=('Segoe UI', 10), wrap='word', relief='flat', bd=0,
                         highlightthickness=0, width=1, height=1, cursor='arrow')
            tx.tag_configure('skr', overstrike=True, foreground=C['dim'])
            for tekst, skr in czesci:
                tx.insert('end', jezyk.t(tekst), ('skr',) if skr else ())
            tx.configure(state='disabled')
            tx.pack(fill='x', pady=(0, 6))
            # wysokość z miary czcionki (count displaylines w niezmapowanym oknie w Canvas liczył od szer. 1 znaku)
            from tkinter import font as tkfont
            fn = tkfont.Font(font=('Segoe UI', 10))
            linie, x, spacja = 1, 0, fn.measure(' ')
            for slowo in tx.get('1.0', 'end-1c').split():
                w = fn.measure(slowo)
                if x and x + spacja + w > SZER:
                    linie, x = linie + 1, w
                else:
                    x += (spacja if x else 0) + w
            tx.configure(width=SZER // fn.measure('0'), height=linie)

        def punkty(lista, r=None):
            for t in lista:
                lab('•  ' + jezyk.t(t), pady=(0, 2), r=r)

        import jezyk
        lab('Atlas Dżinna', C['accent'], ('Segoe UI', 18, 'bold'), (0, 0))
        lab(f'dla Wiedźmina 1 (Enhanced Edition)   •   wersja {wersja.WERSJA}', C['dim'], ('Segoe UI', 10), (0, 10))
        lab('Program do robienia nowych map (obszarów) do Wiedźmina: teren, drogi, woda, las, budynki '
            'i płoty z modeli gry. Gotowa mapa to moduł do zagrania w grze i do dalszej pracy w D\'jinni.')

        sekcja('Co potrafi')
        punkty(['Nowa mapa w jednym oknie, z planem z góry przed utworzeniem: polana, wioska, wzgórza, dolina '
                'z rzeką, bagno, bagna z wyspami, miasto za murami, pola uprawne.',
                'Generatory z ustawieniami: wielkość miasta i liczba bram, udziały upraw na polach, ilość wody '
                'i wysp na bagnach.',
                'Poprawki pędzlami: teren, drogi, las i trawa, malowane podłoże, rzeki, jeziora i mosty.',
                'Budynki, płoty i palisady z bramami z modeli gry.',
                'Podziemia: jaskinie z własnym edytorem, krypty i kanały z generatora (plan i podgląd z wnętrza).',
                'Gotowy moduł do zagrania w grze (z minimapą) i do dalszej pracy w D\'jinni.',
                'Opcjonalnie: rzeźbienie terenu w Blenderze, biblioteka lokacji dla D\'jinni, paczka mapy dla '
                'innych graczy.'])

        sekcja('Wymagania')
        punkty(['Windows 10 lub nowszy, Wiedźmin 1 Enhanced Edition (GOG albo Steam).',
                'Ok. 600 MB wolnego miejsca (program, modele z gry przygotowane u Ciebie, mapy).',
                'Nic więcej do instalowania: Python nie jest potrzebny, D\'jinni i Blender są dla chętnych.'])

        sekcja('Ta wersja i plany')
        lab('To wersja próbna dla testerów. Plener, wioska, woda i jaskinie są sprawdzone w grze; miasta, pola, '
            'bagna, krypty i kanały są świeże i mogą mieć błędy. Wielkość mapy ogranicza gra — kreator sam tego '
            'pilnuje.')
        lab('W planach: poprawki po uwagach testerów.', C['dim'])

        sekcja('Twórca')
        lab(f'{wersja.AUTOR} — pomysł, projekt, decyzje i testy w grze oraz w D\'jinni.')

        sekcja('Jak powstał program — użycie AI')
        lab('Kod programu, rozpracowanie formatów plików gry i dokumentację pisała sztuczna inteligencja: '
            'Claude (model językowy firmy Anthropic), na polecenie i pod kierunkiem twórcy. Twórca opisywał, '
            'co program ma robić, sprawdzał każdą funkcję w grze i w D\'jinni i decydował, co zostaje.')
        lab('AI nie tworzyła modeli do paczki: modele budynków, tekstury i dźwięki pochodzą z Twojej instalacji '
            'gry. Wyjątek: obraz ekranu startowego wygenerowało AI (ChatGPT) według pomysłu autora.', C['dim'])

        lab('Luźne uwagi autora', C['accent'], ('Segoe UI', 14, 'bold'), (6, 10), fu)
        lab('Alergia na AI? Lepiej nie używać! 😃 Ostrzegam uczciwie: AI siedział w tym programie głębiej niż '
            'utopiec w bagnie pod Wyzimą.', r=fu)
        lab_skreslone([('Jesteśmy poważni i dorośli (przynajmniej w teorii). Program można rozwijać, poprawiać, '
                        'rozbierać na części i składać od nowa — byle z głową i z szacunkiem dla autora. Poszło na '
                        'niego mnóstwo czasu, nerwów i ', False), ('kawy', True), (' herbaty 😃', False)], fu)
        lab('– Claude, skreśl kawę i zostaw herbatę. Dobrze wiesz, że nie lubię kawy.\n– OK, już poprawiam.',
            C['dim'], ('Segoe UI', 10, 'italic'), r=fu)
        lab('Jeśli coś nie działa, nie przeklinaj od razu na kanale. Najpierw sprawdź, czy to nie wina D\'jinni '
            '— zwykle to jej sprawka. A jeśli nie, zgłoś błąd: autor i Claude usiądą do tego razem. Jeden będzie '
            'klikał, drugi przepraszał.', r=fu)
        godz = getattr(wersja, 'GODZINY', None)
        if godz:
            lab(f'Licznik zmarnowanych godzin: co najmniej {godz} h — i wciąż rośnie.', C['accent'],
                ('Segoe UI', 10, 'bold'), (6, 6), fu)

        sekcja('Wersja gry', fu)
        lab('Robione i sprawdzane na: Wiedźmin Enhanced Edition Director\'s Cut, wersja 1.5 (GOG, plik '
            'witcher.exe 1.5.0.1304).', r=fu)
        lab('Steam: powinien działać — to ta sama wersja gry 1.5 z tymi samymi plikami, a kreator sam znajduje grę '
            'ze Steama. Nikt jeszcze tego nie sprawdził, więc jeśli masz wersję ze Steama, daj znać na Discordzie, '
            'czy działa.', C['dim'], r=fu)
        w, wyd = twoja_gra()
        if w:
            zgodna = w == '.'.join(map(str, WERSJA_GRY))
            import jezyk                              # części tłumaczone osobno (sklejony tekst nie trafi w słownik)
            lab(jezyk.t(f'Twoja gra: {w}') + (f' ({wyd})' if wyd else '') + jezyk.t(
                ' — ta sama wersja ✓' if zgodna else ' — inna wersja niż sprawdzana, mogą być problemy'),
                '#86c986' if zgodna else '#e58080', r=fu)

        def link(etykieta, tekst, akcja, r=fu):
            w = tk.Frame(r, bg=C['bg'])
            w.pack(fill='x', pady=(0, 4))
            if etykieta:
                tk.Label(w, text=etykieta, bg=C['bg'], fg=C['dim'], font=('Segoe UI', 10), width=9,
                         anchor='w').pack(side='left')
            l = tk.Label(w, text=tekst, bg=C['bg'], fg='#7fb2e5', font=('Segoe UI', 10, 'underline'), cursor='hand2')
            l.pack(side='left')
            l.bind('<Button-1>', lambda e: akcja())

        sekcja('Prawa', fu)
        lab('Nieoficjalny utwór fanowski. Nieautoryzowany i niewspierany przez CD PROJEKT RED. '
            'Wiedźmin i The Witcher są znakami towarowymi CD PROJEKT S.A.', r=fu)
        lab('Program nie zawiera plików gry — do działania potrzebna jest Twoja kopia gry Wiedźmin. '
            'Program jest darmowy (zasady CD PROJEKT RED dla twórczości fanowskiej: bez celów komercyjnych).',
            C['dim'], r=fu)
        lic = plik_programu('LICENSE', os.path.join('..', 'fixpack', 'LICENSE'))
        if lic:
            link('', jezyk.t('Licencja kodu: MIT (plik LICENSE)'), lambda: os.startfile(lic))
        else:
            lab('Licencja kodu: MIT (plik LICENSE w folderze programu).', C['dim'], r=fu)
        lab('Biblioteki: Python, Tcl/Tk, NumPy, SciPy, Pillow.', C['dim'], r=fu)

        sekcja('Kontakt z autorem', fu)                   # adresy: wersja.py (EMAIL, DISCORD)
        if getattr(wersja, 'EMAIL', ''):
            link('E-mail', wersja.EMAIL, lambda: webbrowser.open('mailto:' + wersja.EMAIL))
        if getattr(wersja, 'DISCORD', ''):
            link('Discord', wersja.DISCORD.replace('https://', ''), lambda: webbrowser.open(wersja.DISCORD))
        if getattr(wersja, 'EMAIL', ''):
            def zglos():
                temat, tresc = tekst_zgloszenia()
                webbrowser.open(f'mailto:{wersja.EMAIL}?subject={quote(temat)}&body={quote(tresc)}')
            link(jezyk.t('Błąd?'), jezyk.t('Zgłoś błąd e-mailem (wersje wpiszą się same)'), zglos)
        lab('Na Discordzie najszybciej: kanał #błędy, zrzut ekranu i plik kreator_log.txt z folderu programu.',
            C['dim'], r=fu)

        ttk.Button(dol, text='Folder programu', command=lambda: os.startfile(EKS)).pack(side='left')
        instr = plik_programu('CZYTAJ_MNIE.txt', os.path.join('_wydanie', f'AtlasDzinna-{wersja.WERSJA}',
                                                               'CZYTAJ_MNIE.txt'))
        if instr:
            ttk.Button(dol, text='Instrukcja', command=lambda: os.startfile(instr)).pack(side='left', padx=(6, 0))
        ttk.Button(dol, text='Zamknij', command=d.destroy).pack(side='right')
        d.bind('<Escape>', lambda e: d.destroy())

        # wysokość: cała treść, ale nie więcej niż ekran (pasek zadań, ramka); reszta przewijana kółkiem
        kolumny.update_idletasks()
        szer, wys = kolumny.winfo_reqwidth() + 48, kolumny.winfo_reqheight() + 28
        cv.configure(width=szer, height=wys, scrollregion=(0, 0, szer, wys))
        maks = d.winfo_screenheight() - dol.winfo_reqheight() - 140
        if wys > maks:
            cv.configure(height=maks)
            pas.pack(side='right', fill='y')

            def kolko(e):
                cv.yview_scroll(int(-e.delta / 120) * 3, 'units')
            d.bind('<MouseWheel>', kolko)
        d.update_idletasks()
        d.geometry(f'+{max(0, (d.winfo_screenwidth() - d.winfo_reqwidth()) // 2)}+'
                   f'{max(0, (d.winfo_screenheight() - d.winfo_reqheight()) // 2 - 30)}')
        d.grab_set()
        d.focus_force()


if __name__ == '__main__':
    import jezyk
    root = tk.Tk()
    jezyk.przygotuj(root)
    root.withdraw()
    o = OProgramie(root)
    o.d.bind('<Destroy>', lambda e: root.destroy() if e.widget is o.d else None)
    root.mainloop()
