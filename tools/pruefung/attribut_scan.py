"""Sucht `self.<Name>`-Zugriffe in app.py und desktop_*.py, die die Klasse (samt Basisklassen, Qt und Mixins) nicht
kennt - Ursache später AttributeError (so wurde `FormularImportTab.aktualisieren` gefunden). Dynamisch angelegte
*_tab-Attribute und Mixin-Zugriffe melden Scheintreffer.
Aufruf: python tools/pruefung/attribut_scan.py [Projektordner]   (nur lesend, braucht PySide6)
"""
import ast, os, sys, importlib, inspect
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
sys.path[:0] = [ROOT, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))]; sys.dont_write_bytecode = True
import testumgebung  # noqa: E402,F401 - nie die echten Einstellungen (auch wenn ROOT ein älterer Stand ohne das Modul ist)
mods = [f[:-3] for f in sorted(os.listdir(ROOT)) if f.endswith(".py") and (f.startswith("desktop_") or f in ("app.py", "gui_hilfen.py"))]
from PySide6.QtWidgets import QApplication
app = QApplication([])
gefunden = []
mixins = {}
for m in mods:
    try:
        mod = importlib.import_module(m)
    except Exception as e:
        print("Importfehler", m, e); continue
    src = open(os.path.join(ROOT, m + ".py"), encoding="utf-8").read()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef): continue
        cls = getattr(mod, node.name, None)
        if cls is None or not inspect.isclass(cls): continue
        bekannt = set(dir(cls))
        # alle self.x = ... Zuweisungen in der Klasse und ihren Basisklassen (Quelltext der Basis suchen)
        def zuweisungen(klasse_node):
            s = set()
            for n in ast.walk(klasse_node):
                if isinstance(n, (ast.Attribute,)) and isinstance(n.value, ast.Name) and n.value.id == "self" and isinstance(n.ctx, (ast.Store, ast.Del)):
                    s.add(n.attr)
            return s
        bekannt |= zuweisungen(node)
        for basis in cls.__mro__[1:]:
            bm = inspect.getmodule(basis)
            if bm is None or not getattr(bm, "__file__", "").startswith(ROOT): continue
            try:
                btree = ast.parse(open(bm.__file__, encoding="utf-8").read())
            except Exception: continue
            for bn in ast.walk(btree):
                if isinstance(bn, ast.ClassDef) and bn.name == basis.__name__:
                    bekannt |= zuweisungen(bn)
        ist_mixin = "Mixin" in node.name
        for n in ast.walk(node):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" and isinstance(n.ctx, ast.Load):
                if n.attr not in bekannt:
                    gefunden.append((m, node.name, n.lineno, n.attr, ist_mixin))
# Mixin: Name gegen Hostklassen prüfen
host_namen = set()
for m in mods:
    mod = sys.modules.get(m)
    for name, k in inspect.getmembers(mod, inspect.isclass):
        for b in k.__mro__:
            if "Mixin" in b.__name__:
                host_namen |= set(dir(k))
for m, k, z, a, mix in gefunden:
    if mix and a in host_namen: continue
    print(f"{m}.py:{z}: Klasse {k}: self.{a} unbekannt{' (Mixin)' if mix else ''}")
print("fertig", len(gefunden))
