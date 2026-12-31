# -*- coding: utf-8 -*-
"""Archiveo 16 : chronologie (mois manquants), palette de commandes (Ctrl+K), nouveaux themes (originaux inchanges)."""
import json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K, ged16
db = K.Database()
def doc(t, typ, dt="", y="", m="", iss="", num=""):
    db.conn.execute("INSERT INTO documents(title,doc_type,doc_date,year,month,issuer,number,status,sha256,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?)", (t, typ, dt, y, m, iss, num, "classé", t, "2026-12-01T10:00:00"))
for mo in (1, 2, 3, 4, 6, 7): doc(f"Paie {mo}", "Fiche de paie" if mo % 2 else "fiche de paie", f"2024-{mo:02d}-28", iss="ACME SAS")
doc("Paie 8 sans date", "Fiche de paie", "", "2024", "8", "ACME SAS")
doc("EDF janvier", "Facture", "2024-01-10", iss="EDF"); doc("EDF mars", "Facture", "2024-03-10", iss="EDF")
doc("Paie 2023", "Fiche de paie", "2023-12-28", iss="ACME SAS"); doc("Sans date", "Contrat")
db.conn.commit()
out = {"years": ged16.timeline_years(db)}
d = ged16.timeline_data(db, 2024); out["rows"] = [(r["type"], r["total"], sorted(r["months"]), r["missing"]) for r in d["rows"]]
d2 = ged16.timeline_data(db, 2024, "FICHE DE PAIE"); out["only"] = [r["type"] for r in d2["rows"]]
out["y2023"] = [(r["type"], r["total"]) for r in ged16.timeline_data(db, 2023)["rows"]]
cmds = [("Mois manquants", "trous séries fiches de paie", 0), ("Contrôles", "page vérifier corriger", 1), ("Importer des PDF...", "ajouter fichiers", 2), ("Thème : Abricot", "couleurs apparence", 3), ("Réglages", "page paramètres", 4)]
P = lambda q: [(r["kind"], r["label"], r["key"]) for r in ged16.palette_results(db, cmds, q)]
out["empty"] = len(P("")); out["trous"] = P("mois")[:1]; out["accent"] = P("controles")[:1]; out["multi"] = [x[1] for x in P("fiches paie") if x[0] == "cmd"]
out["doc"] = [x for x in P("acme") if x[0] == "doc"]; out["one_char"] = [x for x in P("a") if x[0] == "doc"]; out["theme"] = P("abricot")[:1]
print(json.dumps(out))
"""


class TestV16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = dict(os.environ, ARCHIVEO_DATA=tempfile.mkdtemp(prefix="archiveo_v16_"), ROOT=str(ROOT))
        r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_annees(self):
        self.assertEqual(self.o["years"], [2024, 2023])

    def test_mois_manquants(self):
        rows = {r[0].lower(): r for r in self.o["rows"]}
        paie = rows["fiche de paie"]
        self.assertEqual(paie[1], 7); self.assertEqual(paie[2], [1, 2, 3, 4, 6, 7, 8])          # la date du document ou, a defaut, annee / mois
        self.assertEqual(paie[3], [5])                                                          # mai manque (serie reguliere)
        self.assertEqual(rows["facture"][3], [])                                                # 2 mois seulement : pas une serie reguliere
        self.assertEqual(self.o["only"], [paie[0]]); self.assertEqual(self.o["y2023"], [["Fiche de paie", 1]])

    def test_palette_commandes(self):
        o = self.o
        self.assertEqual(o["empty"], 5); self.assertEqual(o["trous"][0][1], "Mois manquants")
        self.assertEqual(o["accent"][0][1], "Contrôles")                                        # accents ignores
        self.assertEqual(o["multi"][0], "Mois manquants"); self.assertEqual(o["theme"][0][1], "Thème : Abricot")

    def test_palette_documents(self):
        o = self.o
        self.assertGreaterEqual(len(o["doc"]), 3); self.assertEqual(o["one_char"], [])          # recherche de documents des 2 caracteres

    def test_themes_nouveaux_et_originaux(self):
        sys.path.insert(0, str(ROOT)); import themes_v16
        m = (ROOT / "main.py").read_text(encoding="utf-8")
        i = m.index("THEMES = {"); j = m.index("\n}\n", i) + 3; ns = {}; exec(m[i:j], {"dict": dict}, ns)
        orig = ns["THEMES"]; self.assertEqual(len(orig), 11)
        k = m.index("def _make_style_css"); fn = {}; exec(m[k:m.index("import ged14", k)], fn)
        keys = {"bg", "panel", "text", "muted", "accent", "accent_text", "side", "side_text", "border", "input", "quick"}
        for n, t in orig.items():
            self.assertEqual(themes_v16.extra_css(t), "", n)                                    # les themes d'origine ne changent pas d'un pixel
        for n, t in themes_v16.THEMES_NOUVEAUX.items():
            self.assertTrue(keys <= set(t), n); css = fn["_make_style_css"](t) + themes_v16.extra_css(t); self.assertEqual(css.count("{"), css.count("}"), n)
        self.assertFalse(set(orig) & set(themes_v16.THEMES_NOUVEAUX))
        self.assertIn('self.settings.value("theme", "Turquoise")', m)                           # theme par defaut inchange

    def test_interface_branchee(self):
        m = (ROOT / "main.py").read_text(encoding="utf-8")
        for s in ('QKeySequence("Ctrl+K")', 'btn("🗓  Chronologie", 11)', "self.page_timeline_safe()", "import ged16", "class CommandPalette(QDialog)"):
            self.assertIn(s, m)


if __name__ == "__main__":
    unittest.main()
