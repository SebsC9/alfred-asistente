"""
Las rutinas: una frase del usuario que dispara varias cosas juntas.

Se crean hablando y quedan en rutinas.json, en la carpeta del proyecto. Se
puede corregir con el Bloc de notas: cada paso es una acción y su dato.
Al decir la frase, los pasos se hacen sin consultar a Claude.
"""

import json
import os
import re
from urllib.parse import urlsplit

import quick

MAX_ROUTINES, MAX_STEPS, MAX_LENGTH = 30, 8, 300
# Lo que puede hacer sola. Ni proyectos ni recuerdos: eso se pide en el momento.
DESCRIPTIONS = {
    "SAY": "decir \"{}\"", "LAUNCH": "abrir {}", "OPEN": "abrir la página {}", "WATCH": "poner {}", "TAB": "{}",
    "CLOSE": "cerrar {}", "MINIMIZE": "minimizar {}",
    "SEARCH": "buscar {}", "NEWS": "contarle las noticias", "QUIT": "apagarme",
}
NO_DATA = {"NEWS", "QUIT"}
TOO_COMMON = {"si", "no", "ok", "dale", "bueno", "listo", "claro", "gracias", "hola", "chau", "que", "perfecto"}
START = re.compile(r"^(?:activa|pone|hace|ejecuta|empeza|arranca)(?: el| la| mi)?(?: rutina)? ")


class RoutineError(Exception):
    """El mensaje se le dice al usuario tal cual."""


def describe(steps: list[dict]) -> str:
    """Los pasos, contados para el usuario."""
    said = []
    for step in steps:
        data = step["payload"].replace("|", " y ") if step["type"] in ("CLOSE", "MINIMIZE") else step["payload"].split("|")[0]
        if step["type"] == "OPEN":
            data = urlsplit(data if "://" in data else "//" + data).netloc.removeprefix("www.") or data
        said.append(DESCRIPTIONS[step["type"]].format(" ".join(data.split()).strip(" .")))
    return ", ".join(said[:-1]) + (" y " if len(said) > 1 else "") + said[-1]


def _valid(step: dict) -> bool:
    return step["type"] in DESCRIPTIONS and (step["type"] in NO_DATA or 0 < len(step["payload"]) <= MAX_LENGTH)


class Routines:
    def __init__(self, path: str):
        self.path = path
        self._problem = None    # el último error al leer, para avisarlo una sola vez

    def _read(self) -> dict[str, list[dict]]:
        try:
            with open(self.path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}
        found = {}
        for name, lines in data.items():
            parts = [line.partition(" ") for line in lines]
            steps = [{"type": kind.upper(), "payload": payload.strip()} for kind, _, payload in parts]
            found[name] = [s for s in steps if _valid(s)][:MAX_STEPS]
        return {name: steps for name, steps in found.items() if steps}

    def all(self) -> dict[str, list[dict]]:
        try:
            return self._read()
        except (OSError, ValueError, AttributeError, TypeError) as e:    # lo editaron a mano y quedó mal
            if str(e) != self._problem:
                print(f"[rutinas] No pude leer rutinas.json: {e}", flush=True)
            self._problem = str(e)
            return {}

    def _write(self, routines: dict[str, list[dict]]):
        data = {name: [f"{s['type']} {s['payload']}".strip() for s in steps] for name, steps in routines.items()}
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(self.path + ".tmp", self.path)

    def _editable(self) -> dict[str, list[dict]]:
        try:
            return self._read()
        except (OSError, ValueError, AttributeError, TypeError):    # guardar encima borraría lo que haya
            raise RoutineError("El archivo rutinas.json tiene un error y no quiero pisarlo. Revíselo, por favor.")

    def _find(self, name: str, routines) -> str | None:
        key = quick.normalize(name)
        return next((n for n in routines if key and quick.normalize(n) == key), None)

    def match(self, text: str) -> tuple[str, list[dict]] | None:
        """La rutina que se llama así, si lo que dijo es solo eso."""
        routines, said = self.all(), quick.normalize(text)
        name = self._find(said, routines) or self._find(START.sub("", said), routines)
        return (name, routines[name]) if name else None

    def save(self, name: str, steps: list[dict]) -> str:
        name, routines = " ".join(name.split())[:60].strip(" .\"'"), self._editable()
        key = quick.normalize(name)
        if len(key) < 3 or key in TOO_COMMON:
            raise RoutineError("Esa frase es demasiado común: la rutina arrancaría sin querer. Elija otra.")
        if quick.match(name, playing=True) or quick.match(name, paused=True):
            raise RoutineError("Esa frase ya es una orden mía. Elija otra.")
        if not steps or len(steps) > MAX_STEPS:
            raise RoutineError(f"Una rutina lleva entre uno y {MAX_STEPS} pasos.")
        if not all(map(_valid, steps)):
            raise RoutineError("Uno de esos pasos no lo puedo hacer en una rutina, así que no la guardé.")
        old = self._find(name, routines)
        if not old and len(routines) >= MAX_ROUTINES:
            raise RoutineError("Ya tengo demasiadas rutinas. Pídame que borre alguna.")
        if old:
            del routines[old]
        routines[name] = steps
        self._write(routines)
        return f"{'Cambié' if old else 'Guardé'} la rutina {name}: {describe(steps)}."

    def remove(self, name: str) -> str:
        routines = self._editable()
        found = self._find(name, routines)
        if not found:
            raise RoutineError(f"No tengo una rutina llamada {name}.")
        del routines[found]
        self._write(routines)
        return f"Borré la rutina {found}."
