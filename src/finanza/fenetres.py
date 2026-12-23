"""Les fenêtres de l'app ouvertes sur ce PC (version installée, Windows).

Chaque fenêtre dépose un fichier à son numéro de processus. Le serveur sait ainsi s'il en reste une, et relancer Finanza
ramène devant la fenêtre déjà ouverte au lieu d'en ajouter une."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

DIR = "fenetres-ouvertes"


def _dll(name: str):
    from ctypes import wintypes as w
    d = ctypes.WinDLL(name)
    if name == "kernel32":
        d.OpenProcess.restype, d.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
        d.WaitForSingleObject.argtypes, d.CloseHandle.argtypes = (w.HANDLE, w.DWORD), (w.HANDLE,)
        d.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
        d.GetProcessTimes.argtypes = (w.HANDLE,) + (ctypes.POINTER(w.FILETIME),) * 4
    else:
        for f in ("IsWindowVisible", "GetWindowTextLengthW", "IsIconic", "SetForegroundWindow"):
            getattr(d, f).argtypes = (w.HWND,)
        d.ShowWindow.argtypes, d.GetWindowThreadProcessId.argtypes = (w.HWND, ctypes.c_int), (w.HWND, ctypes.POINTER(w.DWORD))
    return d


def _vit(trace: Path) -> bool:
    """Le processus qui a laissé cette trace tourne encore. Windows réutilise les numéros : c'est lui s'il est de Finanza et plus vieux qu'elle."""
    from ctypes import wintypes as w
    k = _dll("kernel32")
    h = k.OpenProcess(0x1000 | 0x100000, False, int(trace.name))      # lire son nom | attendre sa fin
    if not h:
        return False
    try:
        nom, n, ne, x = ctypes.create_unicode_buffer(1024), w.DWORD(1024), w.FILETIME(), w.FILETIME()
        if k.WaitForSingleObject(h, 0) != 0x102 or not k.QueryFullProcessImageNameW(h, 0, nom, ctypes.byref(n)) \
                or not k.GetProcessTimes(h, ctypes.byref(ne), ctypes.byref(x), ctypes.byref(x), ctypes.byref(x)):
            return False
        debut = (ne.dwHighDateTime << 32 | ne.dwLowDateTime) / 1e7 - 11644473600
        return Path(nom.value).name.lower() == Path(sys.executable).name.lower() and debut < trace.stat().st_mtime + 2
    except OSError:                                                   # trace effacée entre-temps : la fenêtre vient de se fermer
        return False
    finally:
        k.CloseHandle(h)


def ouvre(data: Path) -> None:
    (data / DIR).mkdir(parents=True, exist_ok=True)
    (data / DIR / str(os.getpid())).touch()


def ferme(data: Path) -> None:
    (data / DIR / str(os.getpid())).unlink(missing_ok=True)


def ouvertes(data: Path) -> list[int]:
    """Numéros de processus des fenêtres encore là ; la trace de celles qui ont disparu est effacée."""
    out = []
    for f in list((data / DIR).glob("[0-9]*")):
        if _vit(f):
            out.append(int(f.name))
        else:
            f.unlink(missing_ok=True)
    return out


def devant(pid: int) -> bool:
    """Ramène la fenêtre de ce processus au premier plan. Faux tant qu'elle n'est pas affichée."""
    from ctypes import wintypes as w
    u, found = _dll("user32"), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def chaque(h, _):
        p = w.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
            found.append(h)
        return True
    u.EnumWindows(chaque, 0)
    if not found:
        return False
    if u.IsIconic(found[0]):
        u.ShowWindow(found[0], 9)                                     # réduite dans la barre des tâches : on la rouvre
    u.SetForegroundWindow(found[0])
    return True


def session_finit() -> bool:
    """Windows s'arrête ou ferme la session."""
    return bool(ctypes.WinDLL("user32").GetSystemMetrics(0x2000))
