"""
La memoria de Alfred: un archivo de texto, un dato por línea.

Está en memoria.md, en la carpeta del proyecto. Se puede leer, corregir o borrar con el
Bloc de notas; los cambios a mano se toman al recargar la página.
"""

import os
import re
import unicodedata

MAX_FACTS = 100
MAX_LENGTH = 300
HEADER = "# Lo que Alfred recuerda\n\nUn dato por línea. Podés editar o borrar lo que quieras.\n\n"


def _key(text: str) -> str:
    """Versión para comparar: sin tildes, mayúsculas ni puntuación."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text))


class Memory:
    def __init__(self, path: str):
        self.path = path

    def facts(self) -> list[str]:
        try:
            with open(self.path, encoding="utf-8-sig") as f:
                return [l.strip()[2:].strip() for l in f if l.startswith("- ") and l.strip()[2:].strip()]
        except FileNotFoundError:
            return []

    def _save(self, facts: list[str]):
        # Se escribe aparte y se reemplaza: un corte no deja el archivo a medias.
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(HEADER + "".join(f"- {x}\n" for x in facts))
        os.replace(tmp, self.path)

    def remember(self, fact: str):
        fact = " ".join(fact.split())[:MAX_LENGTH]
        if not _key(fact):
            raise ValueError("Dato vacío")
        facts = self.facts()
        if _key(fact) in map(_key, facts):
            return
        if len(facts) >= MAX_FACTS:
            raise ValueError("Memoria llena")
        self._save(facts + [fact])

    def forget(self, fact: str) -> str:
        """Borra un solo dato. Si no está claro cuál es, no borra nada."""
        facts, wanted = self.facts(), _key(fact)
        if not wanted:
            raise ValueError("Dato vacío")
        matches = [f for f in facts if _key(f) == wanted] or \
                  [f for f in facts if f" {wanted} " in f" {_key(f)} "]
        if len(matches) != 1:
            raise ValueError(f"{len(matches)} coincidencias")
        self._save([f for f in facts if f != matches[0]])
        return matches[0]
