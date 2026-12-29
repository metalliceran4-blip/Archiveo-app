# -*- coding: utf-8 -*-
"""Structure de main.py : chaque methode appelee par la fenetre principale existe (une page supprimee par erreur empechait le demarrage en 15.1)."""
import ast, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "main.py"


class TestStructure(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(SRC.read_text(encoding="utf-8"))
        self.cls = next(n for n in self.tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")

    def test_les_pages_du_demarrage_existent(self):
        defs = {n.name for n in self.cls.body if isinstance(n, ast.FunctionDef)}
        init = next(n for n in self.cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        pages = {c.func.attr for c in ast.walk(init) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr.startswith("page_")}
        self.assertTrue({"page_import", "page_controls", "page_dashboard", "page_documents", "page_tools"} <= pages)
        self.assertEqual(sorted(p for p in pages if p not in defs), [])

    def test_aucune_methode_de_la_fenetre_principale_manquante(self):
        defs = {n.name for n in self.cls.body if isinstance(n, ast.FunctionDef)}
        calls = {n.func.attr for n in ast.walk(self.cls) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "self"}
        assigned = set()
        for n in ast.walk(self.cls):
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                    for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                        if isinstance(x, ast.Attribute): assigned.add(x.attr)
        self.assertEqual(sorted(c for c in calls if "_" in c and c not in defs and c not in assigned), [])


if __name__ == "__main__":
    unittest.main()
