"""Correr con: .venv\\Scripts\\python.exe tests\\test_projects.py

No usa Claude: simula las ediciones para probar copia, aplicar y deshacer.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alfred"))
from projects import ProjectError, Projects


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def error(fn, *args):
    try:
        fn(*args)
    except ProjectError as e:
        return str(e)
    raise AssertionError("tenía que fallar")


with tempfile.TemporaryDirectory() as d:
    root, n = os.path.join(d, "Proyectos"), 0
    shop = os.path.join(root, "Mi Tienda")
    write(os.path.join(shop, "index.html"), "<h1>Hola</h1>\r\n")
    write(os.path.join(shop, ".env"), "CLAVE=123")
    write(os.path.join(shop, "node_modules", "x.js"), "x")
    p = Projects([root], os.path.join(d, "respaldos"))

    def propose(edit, create=None):
        global n
        n += 1
        copy = os.path.join(d, f"copia{n}")
        os.makedirs(copy)
        base = {} if create else p._snapshot(shop, copy)
        edit(copy)
        return p._collect("x", create or shop, copy, base), copy

    # Buscar por nombre hablado, sin poder salir de la carpeta
    assert p.find("mi tienda")[1] == p.find("tienda")[1] == os.path.realpath(shop)
    for bad in ("..", "", "otro", "../Proyectos"):
        error(p.find, bad)
    assert os.path.dirname(p.new_path("../../afuera")[1]) == os.path.realpath(root)
    for bad in ("..", "con", "MI TIENDA"):
        error(p.new_path, bad)

    # Las claves y dependencias no llegan a la copia, ni se pueden pisar
    def naughty(copy):
        assert sorted(os.listdir(copy)) == ["index.html"]
        write(os.path.join(copy, ".env"), "CLAVE=robada")
    assert propose(naughty)[0] is None

    # Aplicar y deshacer
    def edit(copy):
        write(os.path.join(copy, "index.html"), "<h1>Chau</h1>\r\n")
        write(os.path.join(copy, "css", "a.css"), "h1{}")
    prop, _ = propose(edit)
    assert [(f["path"], f["new"]) for f in prop["files"]] == [("css/a.css", True), ("index.html", False)]
    assert read(os.path.join(shop, "index.html")) == "<h1>Hola</h1>\r\n"  # proponer no toca nada
    done = p.apply(prop)
    assert read(os.path.join(shop, "index.html")) == "<h1>Chau</h1>\r\n"
    p.undo(done)
    assert read(os.path.join(shop, "index.html")) == "<h1>Hola</h1>\r\n"
    assert not os.path.exists(os.path.join(shop, "css"))
    assert read(os.path.join(shop, ".env")) == "CLAVE=123"

    # Si editaste el archivo mientras tanto, no lo pisa
    prop, _ = propose(edit)
    write(os.path.join(shop, "index.html"), "mío")
    error(p.apply, prop)
    assert read(os.path.join(shop, "index.html")) == "mío" and not os.path.exists(os.path.join(shop, "css"))

    # Proyecto nuevo: aparece al aplicar y desaparece al deshacer
    _, path = p.new_path("Agenda")
    prop, _ = propose(lambda c: write(os.path.join(c, "README.md"), "hola"), create=path)
    assert not os.path.exists(path)
    done = p.apply(prop)
    assert read(os.path.join(path, "README.md")) == "hola"
    p.undo(done)
    assert not os.path.exists(path) and os.path.isdir(root)
print("proyectos: todo bien")
