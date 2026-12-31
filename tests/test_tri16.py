# -*- coding: utf-8 -*-
"""Archiveo 16.1 : tri rapide (file, validation, dates) et branchement de l'accueil / du tri dans main.py."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K, ged16
db = K.Database()
def doc(t, st, **kw):
    cols = dict(title=t, status=st, sha256=t, imported_at="2026-12-01T10:00:00", doc_type="", issuer="", stored_path=f"/x/{t}.pdf"); cols.update(kw)
    db.conn.execute(f"INSERT INTO documents({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))
doc("A", "classé"); doc("B", "à vérifier", issuer="EDF"); doc("C", "en attente", doc_type="Facture", doc_date="2026-11-30"); doc("D", "en attente")
db.conn.commit()
out = {"queue": [(r["title"], r["status"]) for r in ged16.tri_queue(db)]}
ids = {r[1]: r[0] for r in db.conn.execute("SELECT id, title FROM documents")}
snap = lambda t: dict(db.conn.execute("SELECT * FROM documents WHERE title=?", (t,)).fetchone())
a_before = snap("A")
kw = ged16.tri_apply(db, ids["C"], {"doc_type": " Facture ", "issuer": "EDF", "date": "05/01/2026", "amount": "84,60", "category": "Factures"})
c = snap("C"); out["c"] = [c["status"], c["doc_type"], c["issuer"], c["doc_date"], c["year"], c["month"], c["amount"], c["category"]]
try: ged16.tri_apply(db, ids["D"], {"date": "31/02/2026"}); out["bad"] = "no error"
except ValueError as e: out["bad"] = str(e)
out["d_status"] = snap("D")["status"]; out["a_same"] = snap("A") == a_before
ged16.tri_apply(db, ids["D"], {"issuer": "ACME", "date": ""}); d = snap("D"); out["d"] = [d["status"], d["issuer"], d["doc_date"]]
out["queue2"] = [r["title"] for r in ged16.tri_queue(db)]
out["dates"] = [ged16.parse_date(x) for x in ("2026-03-04", "4/3/2026", "04.03.26", "04-03-1999", "", "31/04/2026", "abc")]
print(json.dumps(out))
"""


class TestTri16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = dict(os.environ, ARCHIVEO_DATA=tempfile.mkdtemp(prefix="archiveo_tri_"), ROOT=str(ROOT))
        r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_file_d_attente(self):
        self.assertEqual(self.o["queue"], [["C", "en attente"], ["D", "en attente"], ["B", "à vérifier"]])    # en attente d'abord, classes exclus

    def test_validation(self):
        o = self.o
        self.assertEqual(o["c"], ["classé", "Facture", "EDF", "2026-01-05", "2026", "01", "84,60", "Factures"])
        self.assertIn("Date invalide", o["bad"]); self.assertEqual(o["d_status"], "en attente")             # une date invalide ne valide rien
        self.assertTrue(o["a_same"])                                                                         # un document deja classe n'est pas touche
        self.assertEqual(o["d"], ["classé", "ACME", ""]); self.assertEqual(o["queue2"], ["B"])

    def test_dates(self):
        self.assertEqual(self.o["dates"], ["2026-03-04", "2026-03-04", "2026-03-04", "1999-03-04", "", None, None])

    def test_interface_branchee(self):
        m = (ROOT / "main.py").read_text(encoding="utf-8")
        for s in ('btn("🏠  Accueil", 12)', 'btn("📊  Tableau de bord", 0, sub=True)', "self.page_home_safe()", "class TriRapideDialog(QDialog)", "def home_health_open(self)", 'self.hm_sub["health"].setText(', "self.goto(12); self.setup_palette()", 'self.tri_btn = QPushButton("⚡  Tri rapide")'):
            self.assertIn(s, m)
        self.assertEqual(m.count("objectName(\"kpi\")") + m.count('label("0", "kpi")') >= 1, True)                # tuiles : couleurs du thème (objectName kpi), pas de couleur en dur
        i = m.index("def page_home(self)"); j = m.index("def fill_home", i)
        self.assertNotRegex(m[i:j], r"#[0-9a-fA-F]{6}")                                                      # l'accueil n'impose aucune couleur : tout vient du theme choisi


if __name__ == "__main__":
    unittest.main()
