"""Correr con: .venv\\Scripts\\python.exe tests\\test_memory.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alfred"))
from memory import Memory


def fails(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False


with tempfile.TemporaryDirectory() as d:
    m = Memory(os.path.join(d, "memoria.md"))
    assert m.facts() == []
    m.remember("Su café favorito es el cortado")
    m.remember("su cafe favorito es el CORTADO.")  # repetido
    m.remember("Su perro\n- se llama Toby")  # no puede colar otra línea
    assert len(m.facts()) == 2, m.facts()
    assert fails(m.remember, "  ")
    assert fails(m.forget, "su")  # ambiguo: no borra nada
    assert fails(m.forget, "gato")
    assert len(m.facts()) == 2
    assert "café" in m.forget("café favorito")
    assert len(m.facts()) == 1
print("memoria: todo bien")
