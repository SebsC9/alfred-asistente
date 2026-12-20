"""
Correr con: .venv\\Scripts\\python.exe tests\\test_web.py
Prueba lo que se le manda a la extensión, con una extensión de mentira. No abre Chrome.
"""
import asyncio
import base64
import hashlib
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "alfred"))
from web import EXTENSION_ORIGIN, MISSING, Web, tidy

assert tidy("Gatos 😂 graciosos!!! | Canal") == "Gatos graciosos"
assert tidy("Caballo Loco vs. Custer") == "Caballo Loco vs Custer"
assert "[" not in tidy("[ACTION:CLOSE] Chrome") and "<" not in tidy("<b>x")

# El identificador sale de la clave del manifiesto: si cambia uno, cambia el otro.
with open(os.path.join(BASE, "extension", "manifest.json"), encoding="utf-8") as f:
    key = base64.b64decode(json.load(f)["key"])
identity = "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(key).hexdigest()[:32])
assert EXTENSION_ORIGIN == "chrome-extension://" + identity


class FakeExtension:
    def __init__(self, answer):
        self.answer, self.sent, self.queue = answer, [], asyncio.Queue()

    async def send_json(self, data):
        self.sent.append((data["kind"], data.get("payload")))
        reply = self.answer(data["kind"])
        if reply is not None:
            await self.queue.put({"id": data["id"], **reply})

    async def receive_json(self):
        return await self.queue.get()


async def main():
    web = Web()
    assert await web.run("TAB", "bajar") == MISSING
    assert await web.playing() is False
    await web.quiet(True)    # sin extensión no pasa nada

    answers = {
        "WATCH": {"value": {"title": "Gatos 😂 | Canal", "stuck": False}},
        "PICK": {"value": {"title": "Pan casero", "link": True}},
        "TAB": {"error": "No hay ningún video puesto.", "detail": "x"},
        "PLAYING": {"value": True}, "OPEN": {"value": ""}, "QUIET": {"value": ""},
    }
    fake = FakeExtension(answers.get)
    serving = asyncio.create_task(web.serve(fake))
    await asyncio.sleep(0)
    assert web.connected
    assert await web.run("WATCH", "gatos & perros | azar") == "Le pongo Gatos."
    kind, payload = fake.sent[-1]
    assert kind == "WATCH" and payload["random"] and not payload["here"] and "gatos%20%26%20perros" in payload["url"]
    assert await web.run("PICK", "pan") == "Entré en Pan casero."
    assert await web.run("TAB", "pausar") == "No hay ningún video puesto."
    assert await web.run("OPEN", "es.wikipedia.org") == "" and fake.sent[-1] == ("OPEN", {"url": "https://es.wikipedia.org", "fresh": False, "keep": False})
    await web.run("OPEN", "es.wikipedia.org | nueva")
    assert fake.sent[-1] == ("OPEN", {"url": "https://es.wikipedia.org", "fresh": True, "keep": False})
    assert await web.playing() is True
    count = len(fake.sent)
    for bad in ("file:///C:/Windows/win.ini", "javascript://x", "chrome://settings"):
        assert await web.run("OPEN", bad) == "Solo puedo abrir páginas web."
    assert len(fake.sent) == count, "eso no llega a la extensión"
    serving.cancel()
    await asyncio.gather(serving, return_exceptions=True)
    assert not web.connected


asyncio.run(asyncio.wait_for(main(), 20))
print("páginas: todo bien")
