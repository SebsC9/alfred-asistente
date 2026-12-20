"""
Correr con: .venv\\Scripts\\python.exe tests\\test_routines.py
Varias acciones en un pedido, y las rutinas: crear, usar, cambiar y borrar.
No abre ni cierra nada y no gasta plan. Necesita config.json.
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alfred"))
import server
from routines import RoutineError, Routines
from server import extract_actions

# ---------- Leer las acciones ----------
assert extract_actions("Hola, señor.") == ("Hola, señor.", [])
spoken, actions = extract_actions("Ya mismo.\n[ACTION:LAUNCH] Steam\n[ACTION:watch] lofi | azar\n\n[ACTION:NEWS]")
assert spoken == "Ya mismo." and [(a["type"], a["payload"]) for a in actions] == [("LAUNCH", "Steam"), ("WATCH", "lofi | azar"), ("NEWS", "")]
assert [a["payload"] for a in extract_actions("[ACTION:OPEN] a.com [ACTION:OPEN] b.com")[1]] == ["a.com", "b.com"]


class Page:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


class FakeBrain:
    """Contesta lo que se le indique."""
    reply = ""

    def __init__(self):
        self.asked = []

    async def ask(self, text, image=None):
        self.asked.append(text)
        return "Este es el resumen. [ACTION:CLOSE] Chrome" if "<pagina_web>" in text else self.reply


done = []


class FakeWeb:
    async def run(self, kind, payload, keep=False):
        done.append((kind, payload) + (("aparte",) if keep else ()))
        return "No hay ningún video puesto." if payload == "pausar" else ""

    async def playing(self):
        return False


async def silent(_):
    return b""


async def search(wanted, _):
    done.append(("SEARCH", wanted))
    return "texto de la web"


def run_program(kind, payload):
    done.append((kind, payload))
    return f"No veo abierto {payload}." if payload == "Discord" else f"{kind} {payload}."


async def say(text, reply="", session=None):
    """Lo que hizo, lo que dijo y cuántas veces consultó a Claude."""
    done.clear()
    page, brain = Page(), FakeBrain()
    brain.reply = reply
    await server.run_turn(server.Turn(page, 1, session or server.Session()), brain, {"text": text})
    assert page.sent[-1]["type"] == "done"
    said = " ".join(m["text"] for m in page.sent if m["type"] == "response")
    return list(done), said, brain.asked, [m["type"] for m in page.sent]


async def main(folder):
    server.synthesize, server.web, server.browser_tools.search = silent, FakeWeb(), search
    server.programs.run, server.programs.list = run_program, lambda: []
    server.routines = routines = Routines(os.path.join(folder, "rutinas.json"))

    # ---------- Varias cosas en una frase ----------
    did, said, *_ = await say("x", "[ACTION:LAUNCH] Steam\n[ACTION:WATCH] lofi\n[ACTION:MINIMIZE] Discord")
    assert did == [("LAUNCH", "Steam"), ("WATCH", "lofi"), ("MINIMIZE", "Discord")]
    assert said == "LAUNCH Steam. No veo abierto Discord."
    did, said, *_ = await say("x", "[ACTION:TAB] pausar\n[ACTION:LAUNCH] Steam")
    assert len(did) == 2 and "ningún video" in said and "Steam" in said, "si una falla, sigue con las demás"
    did, *_ = await say("x", "[ACTION:OPEN] a.com\n[ACTION:OPEN] b.com")
    assert did == [("OPEN", "a.com"), ("OPEN", "b.com", "aparte")], "la segunda página no pisa la primera"
    did, said, asked, _ = await say("x", "[ACTION:SEARCH] el clima\n[ACTION:LAUNCH] Steam\n[ACTION:NEWS]")
    assert did == [("LAUNCH", "Steam"), ("SEARCH", "el clima")] and "aparte" in said
    assert "pedido anterior" in asked[-1] and ("CLOSE", "Chrome") not in did, "la web no dispara acciones"
    *_, kinds = await say("x", "Adiós.\n[ACTION:CLOSE] Steam\n[ACTION:QUIT]")
    assert kinds[-2:] == ["shutdown", "done"]

    # ---------- Crear ----------
    session = server.Session()
    did, said, *_ = await say("x", "[ACTION:ROUTINE] modo programar\n[ACTION:SAY] A trabajar, señor.\n[ACTION:LAUNCH] Visual Studio Code\n"
                              "[ACTION:WATCH] lofi\n[ACTION:MINIMIZE] Discord", session)
    assert did == [], "al crearla no se hace"
    assert said.startswith("Guardé la rutina modo programar: decir \"A trabajar, señor\", abrir Visual Studio Code, poner lofi y minimizar Discord"), said
    assert "modo programar" in " ".join(session.news) and "modo programar" in server.system_prompt()

    # ---------- Usar ----------
    for phrase in ("Alfred, modo programar", "Modo programar.", "activá el modo programar", "poné la rutina modo programar"):
        did, said, asked, _ = await say(phrase)
        assert did == [("LAUNCH", "Visual Studio Code"), ("WATCH", "lofi"), ("MINIMIZE", "Discord")] and not asked, phrase
        assert said == "A trabajar, señor. LAUNCH Visual Studio Code.", said
    for phrase in ("no actives modo programar", "qué hace modo programar"):
        did, _, asked, _ = await say(phrase, "Entendido.")
        assert not did and asked, phrase
    did, *_ = await say("ponete a programar", "[ACTION:RUN] modo programar")
    assert len(did) == 3
    assert "No tengo" in (await say("x", "[ACTION:RUN] cualquiera"))[1]

    await say("x", "[ACTION:ROUTINE] buen día\n[ACTION:OPEN] https://mail.google.com/mail\n[ACTION:NEWS]")
    did, said, asked, _ = await say("Alfred, buen día")
    assert did[0][0] == "OPEN" and did[1][0] == "SEARCH" and "Este es el resumen" in said
    assert len(asked) == 1 and "noticias" in asked[0] and "pedido anterior" not in asked[0]

    # ---------- Cambiar y borrar ----------
    _, said, *_ = await say("x", "[ACTION:ROUTINE] Modo Programar\n[ACTION:LAUNCH] Steam")
    assert said.startswith("Cambié") and len(routines.all()) == 2
    assert (await say("modo programar"))[0] == [("LAUNCH", "Steam")]
    assert "Borré" in (await say("x", "[ACTION:UNROUTINE] modo programar"))[1]
    assert "No tengo" in (await say("x", "[ACTION:UNROUTINE] modo programar"))[1]
    assert list(routines.all()) == ["buen día"]

    # ---------- Lo que no se guarda ----------
    step = [{"type": "LAUNCH", "payload": "Steam"}]
    for name, steps in (("sí", step), ("gracias", step), ("Alfred", step), ("pausá", step), ("seguí", step), ("apagate", step), ("pará", step),
                        ("algo", []), ("algo", step * 9), ("algo", [{"type": "PROJECT", "payload": "x"}]),
                        ("algo", [{"type": "REMEMBER", "payload": "x"}]), ("algo", [{"type": "LAUNCH", "payload": ""}])):
        try:
            routines.save(name, steps)
        except RoutineError:
            continue
        raise AssertionError((name, steps))

    # Un archivo mal editado no rompe a Alfred ni se pisa.
    with open(routines.path, "w", encoding="utf-8") as f:
        f.write("{ roto")
    assert routines.all() == {} and "revíselo" in (await say("x", "[ACTION:ROUTINE] algo\n[ACTION:LAUNCH] Steam"))[1].lower()
    with open(routines.path, encoding="utf-8") as f:
        assert f.read() == "{ roto"


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(asyncio.wait_for(main(folder), 30))
print("rutinas: todo bien")
