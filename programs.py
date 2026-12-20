"""
Los programas de la PC: ver cuáles están abiertos, cerrarlos, abrirlos y
minimizarlos.

Cerrar es como apretar la X: si hay algo sin guardar, el programa pregunta.
Solo se termina a la fuerza un programa que ya se cerró así, se quedó sin
ventanas al lado del reloj y se vuelve a pedir que se cierre.

Al cerebro le llegan los nombres de los programas, no los títulos de las
ventanas: ahí suele haber nombres de documentos, chats y páginas.
"""

import ctypes
import difflib
import json
import os
import re
import subprocess
import time
import unicodedata
from ctypes import wintypes

import psutil

# No figuran en la lista, así que no se pueden cerrar: partes de Windows, la
# voz de Alfred y Claude, donde puede haber trabajo en curso.
PROTECTED = {
    "applicationframehost", "textinputhost", "shellexperiencehost", "startmenuexperiencehost",
    "searchhost", "lockapp", "nvidia overlay", "voicestudio", "claude",
}
EXPLORER = "Explorador de archivos"
WM_CLOSE, SW_MINIMIZE, GW_OWNER, GWL_EXSTYLE, WS_EX_TOOLWINDOW, DWMWA_CLOAKED = 0x10, 6, 4, -20, 0x80, 14

user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
version = ctypes.WinDLL("version")
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, ENUM, wintypes.LPARAM]
user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.FindWindowW.argtypes, user32.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
for f in (user32.IsWindowVisible, user32.GetWindowTextLengthW):
    f.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def best_match(wanted: str, names) -> str | None:
    """El nombre que más se parece: igual, después el que lo contiene, después el parecido."""
    by_key = {normalize(n): n for n in names}
    key = normalize(wanted)
    if not key:
        return None
    if key in by_key:
        return by_key[key]
    inside = [k for k in by_key if f" {key} " in f" {k} "]
    if inside:
        return by_key[min(inside, key=len)]
    close = difflib.get_close_matches(key, by_key, 1, 0.8)
    return by_key[close[0]] if close else None


def window_text(hwnd) -> str:
    buffer = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(hwnd) + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    return buffer.value


def class_name(hwnd) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def owner_pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def description(path: str) -> str:
    """El nombre lindo que trae el programa: "Google Chrome" en vez de "chrome"."""
    size = version.GetFileVersionInfoSizeW(path, None)
    data = ctypes.create_string_buffer(size) if size else None
    value, length = ctypes.c_void_p(), wintypes.UINT()
    if data and version.GetFileVersionInfoW(path, 0, size, data) and version.VerQueryValueW(
            data, "\\VarFileInfo\\Translation", ctypes.byref(value), ctypes.byref(length)) and length.value >= 4:
        lang, page = ctypes.cast(value, ctypes.POINTER(wintypes.WORD * 2)).contents
        if version.VerQueryValueW(data, f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription",
                                  ctypes.byref(value), ctypes.byref(length)) and length.value > 1:
            return ctypes.wstring_at(value).strip()
    return ""


class Programs:
    def __init__(self, hidden_marker: str = ".chrome-alfred"):
        self._marker = hidden_marker    # la ventana de Alfred también es Chrome
        self._names: dict[str, str] = {}
        self._tray: dict[str, list[psutil.Process]] = {}
        self._apps: dict[str, str] = {}

    # ---------- Ver ----------

    def _name(self, process: psutil.Process) -> str | None:
        stem = os.path.splitext(process.name())[0]
        if stem.lower() in PROTECTED:
            return None
        path = process.exe()
        if path not in self._names:
            nice = description(path)
            name = nice if 0 < len(nice) <= 40 else stem
            self._names[path] = name.removesuffix(".Root")   # WhatsApp se llama "WhatsApp.Root"
        return self._names[path]

    def _windows(self) -> dict[str, list[tuple[int, psutil.Process | None]]]:
        """Nombre de programa -> sus ventanas, incluidas las minimizadas."""
        handles, found = [], {}

        @ENUM
        def collect(hwnd, _):
            handles.append(hwnd)
            return True

        user32.EnumWindows(collect, 0)
        for hwnd in handles:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, GW_OWNER):
                continue
            if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW or not user32.GetWindowTextLengthW(hwnd):
                continue
            cloaked = wintypes.DWORD()
            dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), 4)
            if cloaked.value:
                continue
            kind = class_name(hwnd)
            if kind == "ApplicationFrameWindow":    # apps de la Store: el título es el nombre
                found.setdefault(window_text(hwnd), []).append((hwnd, None))
                continue
            try:
                process = psutil.Process(owner_pid(hwnd))
                if process.name().lower() == "explorer.exe":
                    if kind == "CabinetWClass":     # carpetas sí; el escritorio y la barra, no
                        found.setdefault(EXPLORER, []).append((hwnd, None))
                    continue
                if process.name().lower() == "chrome.exe" and self._marker in " ".join(process.cmdline()):
                    continue
                name = self._name(process)
            except (psutil.Error, OSError):
                continue
            if name:
                found.setdefault(name, []).append((hwnd, process))
        return found

    def list(self) -> list[str]:
        return sorted(self._windows(), key=str.lower)

    # ---------- Cerrar y minimizar ----------

    def close(self, wanted: str) -> str:
        windows = self._windows()
        name = best_match(wanted, windows)
        if not name:
            waiting = best_match(wanted, self._tray)
            return self._finish(waiting) if waiting else f"No veo abierto {wanted}, o no me está permitido cerrarlo."
        targets = windows[name]
        sent = [bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)) for hwnd, _ in targets]
        if not any(sent):
            return f"Windows no me deja cerrar {name}: se abrió como administrador."

        handles = {hwnd for hwnd, _ in targets}
        for _ in range(20):
            time.sleep(0.2)
            left = {hwnd for hwnd, _ in self._windows().get(name, [])} & handles
            if not left:
                break
        else:
            return f"Le pedí a {name} que se cierre, pero sigue abierto. Quizás esté preguntando si guarda los cambios."

        processes = list({p.pid: p for _, p in targets if p}.values())
        _, alive = psutil.wait_procs(processes, timeout=1.5)
        if alive and name not in self._windows():
            self._tray[name] = alive
            return f"Cerré la ventana de {name}, pero sigue funcionando al lado del reloj. Si quiere, lo cierro del todo."
        return f"Cerré {name}."

    def _finish(self, name: str) -> str:
        """Termina lo que quedó sin ventanas después de que Alfred lo cerró."""
        targets = []
        for process in self._tray.pop(name):
            try:
                folder = os.path.dirname(process.exe())
                # Solo sus propios ayudantes: lo que haya abierto con él (un juego) no se toca.
                targets += [c for c in process.children(recursive=True) if os.path.dirname(c.exe()) == folder] + [process]
            except (psutil.Error, OSError):
                continue
        for process in targets:
            try:
                process.terminate()   # no hace nada si ese número ya es de otro programa
            except psutil.Error:
                pass
        _, alive = psutil.wait_procs(targets, timeout=3)
        return f"No pude cerrar {name} del todo." if alive else f"Cerré {name} del todo."

    def minimize(self, wanted: str) -> str:
        windows = self._windows()
        name = best_match(wanted, windows)
        if not name:
            return f"No veo abierto {wanted}."
        for hwnd, _ in windows[name]:
            user32.ShowWindowAsync(hwnd, SW_MINIMIZE)
        return f"Minimicé {name}."

    # ---------- Apagar a Alfred ----------

    def shut_down(self, voice: str = "voicestudio.exe", window: str = "Alfred") -> str:
        """Cierra la voz y después la ventana de Alfred; al cerrarse esa
        ventana, abrir_alfred.pyw apaga el servidor."""
        family = {}
        for process in psutil.process_iter(["name"]):
            if (process.info["name"] or "").lower() == voice:
                try:
                    family.update({p.pid: p for p in [process, *process.children(recursive=True)]})
                except psutil.Error:
                    continue

        def windows() -> list[int]:
            found = []

            @ENUM
            def collect(hwnd, _):
                if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and owner_pid(hwnd) in family:
                    found.append(hwnd)
                return True

            user32.EnumWindows(collect, 0)
            return found

        for hwnd in windows():
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        _, alive = psutil.wait_procs(list(family.values()), timeout=5)
        if alive and not windows():    # quedó escondido al lado del reloj; si pregunta algo, no se toca
            for process in alive:
                try:
                    process.terminate()
                except psutil.Error:
                    pass
            _, alive = psutil.wait_procs(alive, timeout=3)
        hwnd = user32.FindWindowW("Chrome_WidgetWin_1", window)
        if hwnd:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return "La voz sigue abierta." if alive else "Todo cerrado."

    # ---------- Abrir ----------

    def _load_apps(self):
        """Lo mismo que se ve en el menú Inicio, sin enlaces ni desinstaladores."""
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json @(Get-StartApps)"],
            capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout.decode("utf-8", "replace")
        self._apps = {
            a["Name"]: a["AppID"] for a in json.loads(out or "[]")
            if not re.match(r"https?:", a["AppID"], re.I) and not re.search(r"desinstal|uninstall", a["Name"], re.I)
        }

    def launch(self, wanted: str) -> str:
        name = best_match(wanted, self._apps)
        if not name:
            self._load_apps()    # la primera vez, o si se instaló algo nuevo
            name = best_match(wanted, self._apps)
        if not name:
            return f"No encontré {wanted} entre los programas instalados."
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + self._apps[name]])
        return f"Abriendo {name}."

    def run(self, kind: str, payload: str) -> str:
        """Una acción del cerebro. Puede nombrar varios programas separados por |."""
        action = {"CLOSE": self.close, "LAUNCH": self.launch, "MINIMIZE": self.minimize}[kind]
        wanted = [w.strip() for w in payload.split("|") if w.strip()][:15]
        return " ".join(action(w) for w in wanted) or "No entendí de qué programa me habla."
