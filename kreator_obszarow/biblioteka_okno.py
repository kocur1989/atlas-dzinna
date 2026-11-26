# -*- coding: utf-8 -*-
r"""Okno „Biblioteka lokacji” samodzielnego Kreatora obszarów: mapa jako lokacja do wyboru w D'jinni
(Module Explorer > Areas > Add New Area > Locations > ZL_…), obok oficjalnych GL45 / G01.
Zapis buduje osobny teren zl_xxx (bez budynków, płotów i skał) i kładzie go do Data\Meshes\Locations (biblioteka_tilesetow.py).
usage: biblioteka_okno.py [tileset mapy]"""
import os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
if EKS not in sys.path:
    sys.path.insert(0, EKS)
import biblioteka_tilesetow as bib

if HERE not in sys.path:
    sys.path.insert(0, HERE)
from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
OPIS = ('Mapa z biblioteki to lokacja do wyboru w D\'jinni, jak oficjalne: Module Explorer > Areas > Add New Area\n'
        '> Locations > ZL_… > plik .set. Ten sam teren możesz wtedy dać do wielu modułów.\n'
        'W bibliotece jest sam teren: wysokości, drogi, drzewa, trawa, woda. Budynki, płoty i skały stawiasz\n'
        'w obszarze (D\'jinni albo „Zbuduj mapę i moduł” kreatora).')


class Biblioteka:
    def __init__(self, master, ts=None, nazwa=None, przed_zapisem=None):
        """ts / nazwa: otwarta mapa kreatora; przed_zapisem() -> False przerywa (np. niezapisane zmiany)"""
        self.ts, self.nazwa, self.przed = ts, nazwa, przed_zapisem
        self.q = queue.Queue()
        self.watek = None
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        d.title('Atlas Dżinna — biblioteka lokacji')
        if master.winfo_viewable():
            d.transient(master)
        d.resizable(False, False)
        tk.Label(d, text='Biblioteka lokacji (D\'jinni)', bg=C['bg'], fg=C['accent'],
                 font=('Segoe UI', 11, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        tk.Label(d, text=OPIS, bg=C['bg'], fg=C['dim'], justify='left').pack(anchor='w', padx=12)
        self.lb = tk.Listbox(d, width=90, height=8, bg=C['panel'], fg=C['fg'], selectbackground=C['sel'],
                             relief='flat', font=('Segoe UI', 10), activestyle='none')
        self.lb.pack(padx=12, pady=8)
        self.l_stan = tk.Label(d, text='', bg=C['bg'], fg=C['dim'], anchor='w', justify='left', wraplength=640)
        self.l_stan.pack(fill='x', padx=12)
        dol = tk.Frame(d, bg=C['bg'])
        dol.pack(anchor='e', padx=12, pady=12)
        etyk = f'Zapisz mapę „{nazwa or ts}”' if ts else 'Zapisz mapę (najpierw otwórz mapę)'
        self.b_zapisz = ttk.Button(dol, text=etyk, command=self.zapisz, state='normal' if ts else 'disabled')
        self.b_zapisz.pack(side='left', padx=4)
        self.b_usun = ttk.Button(dol, text='Usuń zaznaczoną', command=self.usun)
        self.b_usun.pack(side='left', padx=4)
        ttk.Button(dol, text='Otwórz folder', command=self.folder).pack(side='left', padx=4)
        ttk.Button(dol, text='Zamknij', command=self.zamknij).pack(side='left', padx=4)
        d.protocol('WM_DELETE_WINDOW', self.zamknij)
        self.odswiez()
        d.after(100, self._pompa)

    def odswiez(self):
        self.wpisy = bib.lista()
        self.lb.delete(0, 'end')
        for zl, o in self.wpisy:
            mapa = f', z mapy {o["mapa"]}' if o.get('mapa') else ''
            self.lb.insert('end', f'{zl.upper():10}  {o.get("nazwa", zl)}{mapa}   ({o.get("data", "?")}, '
                                  f'{o.get("plikow", "?")} plików)')
        if not self.wpisy:
            self.lb.insert('end', '(biblioteka jest pusta)')
        if self.ts:
            zl = bib.nazwa_w_bibliotece(self.ts)
            jest = any(z == zl for z, _ in self.wpisy)
            self.l_stan.config(text=f'Otwarta mapa {self.ts} -> w bibliotece jako {zl.upper()}'
                                    + (' (już jest; zapis podmieni ją na obecną wersję)' if jest else ''),
                               fg=C['dim'])

    def zapisz(self):
        if self.watek and self.watek.is_alive():
            return
        if self.przed and self.przed() is False:
            return
        self.b_zapisz.config(state='disabled')
        self.b_usun.config(state='disabled')
        self.l_stan.config(text='Buduję teren bez obiektów i zapisuję do biblioteki (ok. 1 min)…', fg=C['fg'])

        def praca():
            try:
                msg = bib.zapisz(self.ts, self.nazwa, log=lambda l: self.q.put(('log', l)))
                self.q.put(('koniec', True, msg))
            except Exception as ex:
                self.q.put(('koniec', False, f'{ex}'))
        self.watek = threading.Thread(target=praca, daemon=True)
        self.watek.start()

    def _pompa(self):
        try:
            while True:
                r, *a = self.q.get_nowait()
                if r == 'log':
                    self.l_stan.config(text=a[0], fg=C['fg'])
                elif r == 'koniec':
                    ok, msg = a
                    self.b_zapisz.config(state='normal' if self.ts else 'disabled')
                    self.b_usun.config(state='normal')
                    self.odswiez()
                    self.l_stan.config(text=msg, fg=C['ok'] if ok else C['bad'])
        except queue.Empty:
            pass
        if self.d.winfo_exists():
            self.d.after(100, self._pompa)

    def usun(self):
        sel = self.lb.curselection()
        if not sel or not self.wpisy:
            return
        zl = self.wpisy[sel[0]][0]
        if not messagebox.askyesno('Biblioteka lokacji', f'Usunąć {zl.upper()} z biblioteki?\n\nObszary w modułach '
                                   'D\'jinni zrobione na tym tilesecie przestaną się wczytywać.', parent=self.d):
            return
        try:
            msg = bib.usun(zl)
        except Exception as ex:
            msg = str(ex)
        self.odswiez()
        self.l_stan.config(text=msg, fg=C['dim'])

    def folder(self):
        try:
            k = bib.katalog()
            os.makedirs(k, exist_ok=True)
            subprocess.Popen(['explorer', k])
        except Exception as ex:
            messagebox.showerror('Biblioteka lokacji', str(ex), parent=self.d)

    def zamknij(self):
        if self.watek and self.watek.is_alive():
            messagebox.showinfo('Biblioteka lokacji', 'Zapis jeszcze trwa — poczekaj chwilę.', parent=self.d)
            return
        self.d.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    root.withdraw()
    b = Biblioteka(root, sys.argv[1] if len(sys.argv) > 1 else None)
    b.d.bind('<Destroy>', lambda e: root.destroy() if e.widget is b.d else None)
    root.mainloop()
