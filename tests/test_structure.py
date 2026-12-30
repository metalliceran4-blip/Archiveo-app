# -*- coding: utf-8 -*-
"""Structure de main.py : chaque methode ou attribut utilise par la fenetre principale existe (une page supprimee par erreur empechait le demarrage en 15.1)."""
import ast, unittest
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
        self.assertTrue({"page_import", "page_controls", "page_dashboard", "page_documents", "page_tools"} <= pages)
        self.assertEqual(sorted(p for p in pages if p not in self.defs), [])

    def test_aucune_methode_ou_attribut_manquant(self):
        used = {n.attr for n in ast.walk(self.cls) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" and "_" in n.attr}
        missing = sorted(u for u in used if u not in self.defs and u not in self.assigned and not u.startswith(DYNAMIQUES))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
