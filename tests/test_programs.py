"""
Correr con: .venv\\Scripts\\python.exe tests\\test_programs.py
Abre unas ventanitas propias por unos segundos. No toca ningún otro programa.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alfred"))
import programs as module
from programs import Programs, best_match

names = ["Google Chrome", "Discord", "Steam", "GeoGuessr Steam Edition", "Bloc de notas"]
assert best_match("chrome", names) == "Google Chrome"
assert best_match("steam", names) == "Steam"
assert best_match("el bloc de notas", names) == "Bloc de notas"
assert best_match("Discor", names) == "Discord"
assert best_match("banco", names) is None and best_match("", names) is None

# Ventanas de prueba: una se cierra, otra se niega (como con algo sin guardar)
# y otra se esconde al lado del reloj.
WINDOW = """
import sys, tkinter
root = tkinter.Tk(); root.title("Prueba de Alfred"); root.geometry("260x80+40+40")
mode = sys.argv[1]
if mode == "niega": root.protocol("WM_DELETE_WINDOW", lambda: None)
if mode == "esconde": root.protocol("WM_DELETE_WINDOW", root.withdraw)
root.after(25000, root.destroy); root.mainloop()
"""


class Only(Programs):
    """Ve únicamente la ventana de esta prueba."""

    def __init__(self, pid):
        super().__init__()
        self.pid = pid

    def _windows(self):
        mine = [w for ws in super()._windows().values() for w in ws if w[1] and w[1].pid == self.pid]
        return {"Prueba": mine} if mine else {}


def open_window(mode):
    # sys._base_executable: el python de .venv es un intermediario que abre otro proceso.
    process = subprocess.Popen([sys._base_executable, "-c", WINDOW, mode], creationflags=subprocess.CREATE_NO_WINDOW)
    p = Only(process.pid)
    for _ in range(50):
        if p.list():
            return process, p
        time.sleep(0.1)
    process.kill()
    raise AssertionError("no apareció la ventana de prueba")


process, p = open_window("cierra")
assert p.minimize("prueba") == "Minimicé Prueba."
time.sleep(0.5)
assert p.list() == ["Prueba"], "minimizada sigue figurando"
assert p.close("prueba") == "Cerré Prueba." and process.wait(3) == 0
assert "No veo abierto" in p.close("prueba")

process, p = open_window("niega")
assert "sigue abierto" in p.close("prueba") and process.poll() is None, "no se cierra a la fuerza"
assert "sigue abierto" in p.close("prueba") and process.poll() is None, "ni insistiendo"
process.kill()

process, p = open_window("esconde")
assert "al lado del reloj" in p.close("prueba") and process.poll() is None
assert p.close("prueba") == "Cerré Prueba del todo." and process.wait(3) is not None

everything = Programs()
assert not {n.lower() for n in everything.list()} & module.PROTECTED
everything._load_apps()
assert everything._apps and not any("ninstal" in n for n in everything._apps)
assert "No encontré" in everything.launch("programa que no existe xyz")
print("programas: todo bien")
