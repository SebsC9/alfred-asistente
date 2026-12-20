"""
Correr con: .venv\\Scripts\\python.exe tests\\test_quick.py
Qué frases se resuelven sin Claude y, sobre todo, cuáles no.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alfred"))
from quick import match


def order(text, **state):
    action = match(text, **state)
    return action and (action["payload"] or action["type"])


YES = {
    "Alfred, pausá": "pausar", "pausalo": "pausar", "Alfredo pausá la música": "pausar", "Pausa.": "pausar",
    "Alfred, sacale la pausa": "seguir", "dale play": "seguir", "seguí con el video": "seguir",
    "Alfred, siguiente canción": "siguiente", "pasá al siguiente video": "siguiente", "poné el próximo tema": "siguiente",
    "Alfred, volumen 30": "volumen 30", "volumen al 30%": "volumen 30", "poné el volumen en cincuenta": "volumen 50",
    "subí el volumen a 80 por favor": "volumen 80", "volumen cero": "volumen 0",
    "silenciá el video": "silenciar", "saltá el anuncio": "anuncio", "pantalla completa": "pantalla completa",
    "Alfred, bajá": "bajar", "bajá un poco más": "bajar", "subí": "subir",
    "Alfred, apagate": "QUIT", "apágate, Alfred": "QUIT", "hey Alfred, apagate por favor": "QUIT",
}
for text, expected in YES.items():
    assert order(text) == expected, (text, order(text))

NO = [
    "", "Alfred", "no pauses", "pausá el video en diez minutos", "cuando termine pausá", "qué es una pausa",
    "bajá el volumen", "subí el volumen", "volumen 300", "volumen", "bajá Discord", "bajá el archivo",
    "apagá la PC", "apagá la luz", "apagate en una hora", "no te apagues", "cerrá todo", "cerrá Discord",
    "poné el siguiente capítulo de la serie", "seguí", "pará", "siguiente", "seguí contándome", "gracias",
    "poné play a un video de gatos", "pausá y abrí Steam",
]
for text in NO:
    assert order(text) is None, (text, order(text))

# Estas dependen de lo que esté pasando.
assert order("Alfred, pará", playing=True) == "pausar"
assert order("siguiente", playing=True) == "siguiente"
assert order("Alfred, seguí", paused=True) == "seguir"
assert order("seguí", playing=True) is None

print("órdenes rápidas: todo bien")
