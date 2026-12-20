"""
Los ojos de Alfred: una captura de un monitor, solo cuando el usuario lo pide.

La imagen no se guarda en el disco. Va a Claude para que la mire y a la página,
así el usuario ve exactamente qué se mandó.
"""

import base64
import ctypes
import io
import time
from ctypes import wintypes

from PIL import Image, ImageGrab

user32 = ctypes.WinDLL("user32")
user32.FindWindowW.restype = wintypes.HWND
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
try:
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)   # medidas reales, sin el zoom de Windows
except OSError:
    pass

SW_MINIMIZE, SW_RESTORE = 6, 9
MAX_SIDE = 1920     # alcanza para leer texto chico


def monitors() -> list[tuple[int, int, int, int]]:
    """Cada monitor como (izquierda, arriba, derecha, abajo). Primero, el principal."""
    found = []
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    @kind
    def collect(_monitor, _dc, rect, _data):
        r = rect.contents
        found.append((r.left, r.top, r.right, r.bottom))
        return True

    user32.EnumDisplayMonitors(None, None, collect, 0)
    return sorted(found, key=lambda m: (m[:2] != (0, 0), m))   # el principal empieza en 0,0


def _alfred():
    """La ventana de Alfred y el monitor en que está, si se ve."""
    window = user32.FindWindowW("Chrome_WidgetWin_1", "Alfred")
    if not window or user32.IsIconic(window):
        return None, None
    r = wintypes.RECT()
    user32.GetWindowRect(window, ctypes.byref(r))
    x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    for m in monitors():
        if m[0] <= x < m[2] and m[1] <= y < m[3]:
            return window, m
    return window, None


def look(which: str) -> str:
    """Captura un monitor y devuelve un JPEG en base64."""
    screens = monitors()
    window, busy = _alfred()
    target = screens[0]
    if which.strip().lower().startswith("otr") and len(screens) > 1:
        target = next(m for m in screens if m != (busy or screens[0]))
    # Si Alfred está tapando lo que hay que mirar, se corre un momento.
    covering = window if busy == target else None
    if covering:
        user32.ShowWindowAsync(covering, SW_MINIMIZE)
        time.sleep(0.6)
    try:
        image = ImageGrab.grab(bbox=target, all_screens=True)
    finally:
        if covering:
            user32.ShowWindowAsync(covering, SW_RESTORE)
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("ascii")
