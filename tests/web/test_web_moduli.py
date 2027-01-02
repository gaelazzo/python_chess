"""The page imports the desktop modules it lists in web/js/avvio.js (MODULI) and
puts empty stand-ins for the desktop-only ones (web/py/finti.py, DESKTOP): a
desktop module imported by them and in neither list stops the page at start
(ModuleNotFoundError in the browser), which the Python tests do not see because
on the PC every file is there."""
import ast
import os
import re

RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _leggi(percorso):
    with open(os.path.join(RADICE, percorso), encoding="utf-8") as f:
        return f.read()


def _liste():
    js = _leggi("web/js/avvio.js")
    moduli = re.findall(r'"([\w/]+\.py)"', js[js.index("const MODULI"):js.index("const PAGINA")])
    finti = _leggi("web/py/finti.py")
    inizio = finti.index("DESKTOP = {")
    desktop = set(re.findall(r'"(\w+)"', finti[inizio:finti.index("}", inizio)]))
    return moduli, desktop


def _locale(nome):
    """The file of a module of the program, None when it is not one of its own."""
    for percorso in (nome.replace(".", "/") + ".py", nome.replace(".", "/") + "/__init__.py"):
        if os.path.exists(os.path.join(RADICE, percorso)):
            return percorso
    return None


def test_every_desktop_module_the_page_imports_is_loaded_or_stood_in_for():
    moduli, desktop = _liste()
    caricati = {m[:-3].replace("/", ".") for m in moduli}
    pagina = ["web/py/" + f for f in os.listdir(os.path.join(RADICE, "web", "py")) if f.endswith(".py")]
    da_leggere, letti, mancano = list(moduli) + pagina, set(), set()
    while da_leggere:
        percorso = da_leggere.pop()
        if percorso in letti or not os.path.exists(os.path.join(RADICE, percorso)):
            continue
        letti.add(percorso)
        for nodo in ast.walk(ast.parse(_leggi(percorso))):
            if isinstance(nodo, ast.Import):
                nomi = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
                nomi = [nodo.module]
            else:
                continue
            for nome in nomi:
                if nome.split(".")[0] in desktop:
                    continue
                if percorso.startswith("web/py/") and os.path.exists(os.path.join(RADICE, "web/py", nome + ".py")):
                    continue                                  # a module of the page itself
                locale = _locale(nome)
                if locale is None:
                    continue                                  # python-chess, the standard library
                if nome not in caricati:
                    mancano.add(f"{nome} (imported by {percorso})")
                da_leggere.append(locale)
    assert not mancano, "add to MODULI in web/js/avvio.js or to DESKTOP in web/py/finti.py: " + ", ".join(sorted(mancano))
