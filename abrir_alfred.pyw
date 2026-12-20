"""
Enciende todo con un doble clic y lo apaga al cerrar la ventana.

1. Abre VoiceStudio (la voz), si está cerrado.
2. Enciende el servidor, sin ventana. Lo que escribe queda en alfred.log.
3. Abre Alfred en su propia ventana de Chrome.
4. Cuando se cierra esa ventana, apaga el servidor que encendió.

VoiceStudio queda abierto: es un programa aparte y quizás se esté usando. Para
cerrar los dos, se le dice "Alfred, apagate".
"""

import ctypes
import os
import socket
import subprocess
import sys
import time

import psutil

BASE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(BASE, "alfred")
sys.path.insert(0, CODE)
from web import find_chrome

VOICE_PORT, PORT = 3900, 8340
VOICE_APP = r"shell:AppsFolder\Yupcha.VoiceStudio_7typsprfwscpe!App"
user32 = ctypes.windll.user32
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def is_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def complain(text: str):
    user32.MessageBoxW(None, text, "Alfred", 0x10)


def start_server() -> subprocess.Popen | None:
    with open(os.path.join(BASE, "alfred.log"), "w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [os.path.join(BASE, ".venv", "Scripts", "python.exe"), os.path.join(CODE, "server.py")],
            cwd=BASE, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    for _ in range(100):
        if is_open(PORT):
            return server
        if server.poll() is not None:
            return None
        time.sleep(0.2)
    stop(server)
    return None


def stop(server: subprocess.Popen):
    """Apaga el servidor y lo que él haya abierto, menos el Chrome del usuario."""
    try:
        parent = psutil.Process(server.pid)
        family = parent.children(recursive=True) + [parent]
    except psutil.NoSuchProcess:
        return
    for p in family:
        try:
            if p.name().lower() != "chrome.exe":
                p.kill()
        except psutil.NoSuchProcess:
            pass


def main():
    # Si ya está abierto, trae la ventana al frente en vez de abrir otro.
    mutex = kernel32.CreateMutexW(None, False, "Alfred-asistente")
    if mutex and ctypes.get_last_error() == 183:
        window = user32.FindWindowW("Chrome_WidgetWin_1", "Alfred")
        if window:
            if user32.IsIconic(window):
                user32.ShowWindow(window, 9)
            user32.SetForegroundWindow(window)
        return

    chrome = find_chrome()
    if not chrome:
        return complain("No encuentro Google Chrome. Alfred lo necesita para escucharlo.")
    if not is_open(VOICE_PORT):
        subprocess.Popen(["explorer.exe", VOICE_APP])

    server = None
    if not is_open(PORT):
        server = start_server()
        if not server:
            return complain("No pude encender a Alfred. El motivo está en el archivo alfred.log.")
    try:
        subprocess.run([
            chrome, f"--user-data-dir={os.path.join(BASE, '.chrome-alfred')}", "--no-first-run",
            "--no-default-browser-check", "--start-maximized",
            # Que siga escuchando aunque un video tape su ventana.
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows", f"--app=http://localhost:{PORT}",
        ])
        time.sleep(2)   # que el servidor termine de cerrar la conversación
    finally:
        if server:
            stop(server)


if __name__ == "__main__":
    sys.exit(main())
