"""Finanza.exe ouvert tel quel, par un double-clic dans son dossier : l'app s'ouvre, comme avec l'icône du Bureau.

Python lit ce fichier à chaque démarrage (ligne « import site » de python312._pth). Sans argument, il ne saurait pas quoi faire."""
import sys

if len(sys.orig_argv) == 1:
    import ctypes
    import os
    import subprocess
    p = subprocess.Popen([sys.executable, "-m", "finanza.lanceur"], cwd=os.path.dirname(sys.executable), close_fds=True)
    ctypes.windll.user32.AllowSetForegroundWindow(p.pid)              # sa fenêtre a le droit de passer devant
    os._exit(0)
