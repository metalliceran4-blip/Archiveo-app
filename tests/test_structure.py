# -*- coding: utf-8 -*-
"""Structure de main.py : chaque methode ou attribut utilise par la fenetre principale existe (une page supprimee par erreur empechait le demarrage en 15.1)."""
import ast, re, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "main.py"
DYNAMIQUES = ("v14_",)                      # attributs crees par setattr dans le tableau de bord


class TestStructure(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(SRC.read_text(encoding="utf-8"))
        self.cls = next(n for n in self.tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        self.defs = {n.name for n in self.cls.body if isinstance(n, ast.FunctionDef)}
        self.assigned = set()
        for n in ast.walk(self.cls):
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                    for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                        if isinstance(x, ast.Attribute): self.assigned.add(x.attr)
                        if isinstance(x, ast.Name): self.assigned.add(x.id)

    def test_les_pages_du_demarrage_existent(self):
        init = next(n for n in self.cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        pages = {c.func.attr for c in ast.walk(init) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr.startswith("page_")}
        self.assertTrue({"page_import", "page_controls", "page_dashboard", "page_documents", "page_tools", "page_models"} <= pages)
        self.assertEqual(sorted(p for p in pages if p not in self.defs), [])

    def test_aucune_methode_ou_attribut_manquant(self):
        used = {n.attr for n in ast.walk(self.cls) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" and "_" in n.attr}
        missing = sorted(u for u in used if u not in self.defs and u not in self.assigned and not u.startswith(DYNAMIQUES))
        self.assertEqual(missing, [])

    def test_fonctions_core_utilisees_par_main_existent(self):
        """core.xxx appele par main.py : defini dans core.py (ou greffe depuis ged14 / ged15)."""
        names = set()
        for f in ("core.py", "ged14.py", "ged15.py"):
            src = (SRC.parent / f).read_text(encoding="utf-8")
            names |= set(re.findall(r"^(?:def|class)\s+(\w+)", src, re.M)) | set(re.findall(r"^(\w+)\s*=", src, re.M)) | set(re.findall(r"\bcore\.(\w+)\s*=", src))
        used = set(re.findall(r"\bcore\.([A-Za-z_]\w*)", SRC.read_text(encoding="utf-8")))
        reserve = {"fitz", "os", "np", "Image", "DIRS", "DATA", "APP"}
        self.assertEqual(sorted(u for u in used if u not in names and u not in reserve and not u.startswith("_")), [])

    def test_methodes_de_la_base_utilisees_par_main_existent(self):
        """self.db.xxx(...) appele par main.py : methode de core.Database ou greffee (ged14, ged15)."""
        defs = set()
        for f in ("core.py", "ged14.py", "ged15.py", "ged16.py"):
            txt = (SRC.parent / f).read_text(encoding="utf-8")
            defs |= set(re.findall(r"^\s*def (\w+)\(", txt, re.M)) | set(re.findall(r"\bDatabase\.(\w+)", txt))      # methodes definies ou greffees (Database.x = ...)
        used = set(re.findall(r"\bself\.db\.([A-Za-z_]\w*)\(", SRC.read_text(encoding="utf-8")))
        self.assertEqual(sorted(u for u in used if u not in defs), [])


class TestImports(unittest.TestCase):
    def test_modules_utilises_sont_importes(self):
        """Une erreur « name 're' is not defined » (16.3, vue des trous) ne doit plus pouvoir arriver : chaque module standard utilise dans un fichier y est importe."""
        std = ("re", "json", "os", "sys", "time", "shutil", "csv", "hashlib", "sqlite3", "subprocess", "datetime", "threading", "traceback", "zipfile", "uuid", "calendar", "tempfile")
        for f in sorted(SRC.parent.glob("*.py")):
            src = f.read_text(encoding="utf-8"); tree = ast.parse(src)
            imported = set(); defined = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import): imported |= {a.asname or a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom): imported |= {a.asname or a.name for a in n.names}
                elif isinstance(n, (ast.FunctionDef, ast.ClassDef)): defined.add(n.name)
                elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store): defined.add(n.id)
                elif isinstance(n, ast.arg): defined.add(n.arg)
            used = {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in std}
            self.assertEqual(sorted(x for x in used if x not in imported and x not in defined), [], f.name)


if __name__ == "__main__":
    unittest.main()
