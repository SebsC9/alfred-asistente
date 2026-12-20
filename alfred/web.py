"""
El Chrome del usuario, manejado por voz: poner videos, bajar, pausar, elegir.

Chrome no deja que otro programa maneje el perfil de una persona, así que el
trabajo lo hace una extensión propia (carpeta extension/). Ella se conecta a
este servidor y acá se le mandan las órdenes.
"""

import asyncio
import itertools
import json
import os
import re
import subprocess
from urllib.parse import quote

# Sale de la clave pública de extension/manifest.json: es siempre el mismo.
EXTENSION_ORIGIN = "chrome-extension://ikockpkmgooniigdeegjacdpabgdoafh"
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(BASE, "extension", "manifest.json"), encoding="utf-8") as f:
    EXTENSION_VERSION = json.load(f)["version"]
MISSING = "Para eso necesito la extensión de Alfred en su Chrome. Si ya la instaló, espere unos segundos y pídamelo de nuevo."
LOST = "Se cortó la conexión con Chrome. Vuelve sola en unos segundos; pídamelo de nuevo."


def find_chrome() -> str | None:
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        path = os.path.join(os.environ.get(var, ""), "Google", "Chrome", "Application", "chrome.exe")
        if os.path.isfile(path):
            return path
    return None


def tidy(title: str) -> str:
    """Un título ajeno para decir en voz alta: corto, sin emojis y sin nada que
    parezca una acción o un bloque."""
    title = re.split(r"\s[|•]\s", title)[0]
    title = re.sub(r"[^\w\s.,:;¿?¡!'\"()&%$/+-]", "", title)
    title = re.sub(r"\.(?=\s)", "", title)    # "vs." no termina la frase
    return re.sub(r"\s+", " ", title).strip(" .,:;!-")[:90]


class WebError(Exception):
    """Algo que se le puede decir al usuario tal cual."""


class Web:
    def __init__(self):
        self._socket = None
        self._waiting: dict[int, asyncio.Future] = {}
        self._ids = itertools.count(1)
        self._arrived = asyncio.Event()

    @property
    def connected(self) -> bool:
        return self._socket is not None

    async def serve(self, socket):
        """Atiende a la extensión mientras esté conectada."""
        self._socket = socket
        self._arrived.set()
        ping = asyncio.create_task(self._keep_awake(socket))
        try:
            await socket.send_json({"kind": "VERSION", "payload": EXTENSION_VERSION})
            while True:
                data = await socket.receive_json()
                future = self._waiting.pop(data.get("id"), None)
                if future and not future.done():
                    future.set_result(data)
        finally:
            ping.cancel()
            if self._socket is socket:
                self._socket = None
                self._arrived.clear()
                for future in self._waiting.values():    # nadie va a contestar: que no esperen
                    if not future.done():
                        future.set_result({"error": LOST, "detail": "se cortó la conexión"})

    @staticmethod
    async def _keep_awake(socket):
        while True:    # Chrome duerme las extensiones a los 30 segundos sin actividad
            await asyncio.sleep(20)
            await socket.send_json({"kind": "PING"})

    async def _send(self, kind: str, payload=None, timeout: float = 35):
        if not self._socket:
            raise WebError(MISSING)
        number = next(self._ids)
        future = self._waiting[number] = asyncio.get_running_loop().create_future()
        try:
            await self._socket.send_json({"id": number, "kind": kind, "payload": payload})
            reply = await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError:
            raise WebError("Chrome no me respondió. ¿Lo intento de nuevo?")
        except Exception as e:    # se cortó justo al mandarle la orden
            print(f"[chrome] {kind}: {type(e).__name__}: {e}", flush=True)
            raise WebError(LOST)
        finally:
            self._waiting.pop(number, None)
        if "error" in reply:
            print(f"[chrome] {kind}: {str(reply.get('detail'))[:200]}", flush=True)
            raise WebError(str(reply["error"]))
        return reply.get("value")

    async def _open_outside(self, url: str) -> bool:
        """Sin la extensión a mano: abre la página en el Chrome del usuario y
        espera un poco, porque al abrirse Chrome la extensión se conecta sola."""
        chrome = find_chrome()
        if not chrome:
            raise WebError("No encuentro Google Chrome.")
        subprocess.Popen([chrome, url])
        try:
            await asyncio.wait_for(self._arrived.wait(), 5)
            return True
        except asyncio.TimeoutError:
            return False

    async def _run(self, kind: str, payload: str, keep: bool) -> str:
        if kind == "OPEN":
            url, _, how = (part.strip() for part in payload.partition(" | "))
            url = url if "://" in url else "https://" + url
            if not re.match(r"https?://[^/\s\"]+\.?[^\s\"]*$", url):
                raise WebError("Solo puedo abrir páginas web.")
            if self.connected:
                await self._send("OPEN", {"url": url, "fresh": "nueva" in how.lower(), "keep": keep})
            else:
                await self._open_outside(url)
            return ""
        if kind == "WATCH":
            topic, _, how = (part.strip() for part in payload.partition("|"))
            if not topic:
                raise WebError("¿Un video de qué?")
            # sp=... es el filtro "solo videos" de YouTube: deja afuera canales y listas.
            url = f"https://www.youtube.com/results?search_query={quote(topic)}&sp=EgIQAQ%3D%3D"
            here = not self.connected
            if here and not await self._open_outside(url):
                return "Se lo busqué en YouTube. Para ponerlo yo, me falta la extensión de Alfred en su Chrome."
            result = await self._send("WATCH", {"url": url, "random": "azar" in how.lower(),
                                                "fresh": "nueva" in how.lower(), "here": here})
        elif kind == "PICK":
            result = await self._send("PICK", payload)
        else:
            await self._send("TAB", payload)
            return ""
        title = tidy(result["title"])
        if result.get("link"):
            return f"Entré en {title}."
        return f"Le pongo {title}." if not result.get("stuck") else f"Le dejé listo {title}, pero Chrome no lo arrancó solo. Dele play usted."

    async def run(self, kind: str, payload: str, keep: bool = False) -> str:
        """Una acción del cerebro. Devuelve qué decir, o '' si alcanza con hacerlo.
        keep: no reemplazar la página que abrió recién, en este mismo pedido."""
        try:
            return await self._run(kind, payload, keep)
        except WebError as e:
            return str(e)

    # ---------- Convivir con el micrófono ----------

    async def playing(self) -> bool:
        try:
            return self.connected and bool(await self._send("PLAYING", timeout=1))
        except WebError:
            return False

    async def quiet(self, on: bool):
        """Baja el video mientras Alfred piensa y habla, y después lo deja como estaba."""
        try:
            if self.connected:
                await self._send("QUIET", on, timeout=2)
        except WebError:
            pass
