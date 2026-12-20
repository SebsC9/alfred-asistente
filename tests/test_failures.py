"""
Correr con: .venv\\Scripts\\python.exe tests\\test_failures.py
Qué pasa cuando algo falla: que avise el motivo, vuelva a escuchar y no pierda
la charla. Usa un Claude de mentira: no gasta plan. Necesita config.json.
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "alfred"))
import brain as brain_module
import server
from brain import Brain, BrainError
from projects import Projects

# Cuenta los mensajes que recibió: así se ve si es el mismo proceso.
FAKE_CLAUDE = r'''
import json, sys, time
def out(**e): print(json.dumps(e), flush=True)
n = 0
for line in sys.stdin:
    m = json.loads(line)
    if m["type"] == "control_request":
        out(type="result", is_error=True, subtype="error_during_execution"); continue
    n += 1
    text = m["message"]["content"][-1]["text"]
    if "LIMITE" in text:
        out(type="rate_limit_event", rate_limit_info={"status": "rejected", "resetsAt": 1800000000})
        out(type="result", is_error=True, result="You've hit your session limit")
    elif "INTERNET" in text:
        for i in range(1, 5): out(type="system", subtype="api_retry", attempt=i, error_status=None)
    elif "SESION" in text: out(type="result", is_error=True, result="Invalid API key. Please run /login")
    elif "MUERE" in text: sys.exit()
    elif "CUELGA" in text: pass
    else:
        out(type="rate_limit_event", rate_limit_info={"status": "allowed"})
        out(type="result", result=f"respuesta {n}")
'''


async def fails(brain, text):
    try:
        await brain.ask(text)
    except BrainError as e:
        return e
    raise AssertionError(f"{text} tenía que fallar")


async def test_brain(fake):
    real = asyncio.create_subprocess_exec
    brain_module.shutil.which = lambda _: "claude"
    brain_module.asyncio.create_subprocess_exec = lambda *_, **options: real(sys.executable, fake, **options)
    brain = Brain(lambda: "", timeout=1.5)
    assert await brain.ask("hola") == "respuesta 1"

    e = await fails(brain, "LIMITE")
    assert e.kind == "limite" and e.resets == 1800000000 and not e.forgot
    assert "límite" in server.excuse(e) and "Se renueva" in server.excuse(e)
    assert await brain.ask("hola") == "respuesta 3", "un error contestado no reinicia la charla"
    assert (await fails(brain, "SESION")).kind == "sesion"
    e = await fails(brain, "INTERNET")
    assert e.kind == "internet" and not e.forgot
    e = await fails(brain, "CUELGA")
    assert e.kind == "demora" and not e.forgot
    assert await brain.ask("hola") == "respuesta 7", "se frena el pedido y sigue la misma charla"

    e = await fails(brain, "MUERE")
    assert e.forgot and "perdí el hilo" in server.excuse(e)
    assert await brain.ask("hola") == "respuesta 1", "arranca de nuevo"
    await brain.close()


class Page:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


class FakeBrain:
    def __init__(self, error=None):
        self.error, self.asked = error, []

    async def ask(self, text, image=None):
        self.asked.append(text)
        if self.error:
            raise self.error
        return "Muy bien."


class FakeWeb:
    connected = True

    def __init__(self, playing=False):
        self.done, self.media = [], playing

    async def run(self, kind, payload, keep=False):
        self.done.append((kind, payload))
        return ""

    async def playing(self):
        return self.media


async def say(text, brain, session=None):
    page = Page()
    await server.run_turn(server.Turn(page, 1, session or server.Session()), brain, {"text": text})
    assert page.sent[-1]["type"] == "done", "sin esto la página queda en Pensando"
    return " ".join(m["text"] for m in page.sent if m["type"] == "response"), page.sent


async def test_server():
    async def silent(_):
        return b""
    server.synthesize = silent
    server.programs.list = lambda: []
    server.web = web = FakeWeb()

    # Un error cualquiera: avisa y vuelve a escuchar.
    real = server.projects.list
    server.projects.list = lambda: 1 / 0
    assert "Algo me falló" in (await say("hola", FakeBrain()))[0]
    server.projects.list = real
    assert "internet" in (await say("hola", FakeBrain(BrainError("x", "internet"))))[0]
    for kind in ("limite", "sesion", "saturado", "demora", "falta", "otro"):
        assert server.excuse(BrainError("x", kind))

    # Si Claude falla, lo que tenía que saber se le cuenta la próxima vez.
    session, brain = server.Session(), FakeBrain(BrainError("x"))
    session.news.append("se cerró Discord")
    await say("hola", brain, session)
    brain.error = None
    await say("hola", brain, session)
    assert "se cerró Discord" in brain.asked[-1] and not session.news

    # Órdenes rápidas: a Claude no le llega nada.
    session, brain = server.Session(), FakeBrain()
    assert (await say("Alfred, pausá", brain, session))[0] == ""
    await say("seguí", brain, session)
    assert web.done == [("TAB", "pausar"), ("TAB", "seguir")] and not brain.asked
    assert session.news, "se entera en la charla siguiente"
    await say("seguí", brain, session)
    assert len(brain.asked) == 1, "sin una pausa antes, 'seguí' es de la charla"
    web.media = True
    await say("pará", brain)
    assert web.done[-1] == ("TAB", "pausar") and len(brain.asked) == 1
    spoken, sent = await say("Alfred, apagate", brain)
    assert spoken.startswith("Hasta luego") and any(m["type"] == "shutdown" for m in sent) and len(brain.asked) == 1


def test_projects(folder):
    os.makedirs(os.path.join(folder, "a", "Agenda"))
    os.makedirs(os.path.join(folder, "b"))
    projects = Projects([os.path.join(folder, "b"), os.path.join(folder, "a")], folder)
    os.rmdir(os.path.join(folder, "b"))
    assert list(projects.list()) == ["Agenda"], "una carpeta que falta no arruina las demás"


async def main():
    with tempfile.TemporaryDirectory() as folder:
        test_projects(folder)
        fake = os.path.join(folder, "claude.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write(FAKE_CLAUDE)
        await test_server()
        await test_brain(fake)


asyncio.run(asyncio.wait_for(main(), 40))
print("fallas: todo bien")
