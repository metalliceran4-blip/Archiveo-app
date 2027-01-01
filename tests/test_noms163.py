# -*- coding: utf-8 -*-
"""Archiveo 16.3 : noms lies (nom de jeune fille / nom actuel) pour les series de fiches de paie ; interface accessible branchee."""
import json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K, ged16
db = K.Database()
def pay(typ, ym, client, issuer="Centre Hospitalier"):
    fj = json.dumps({"client": client} if client else {})
    db.conn.execute("INSERT INTO documents(title,issuer,doc_type,doc_date,year,month,status,sha256,fields_json,text,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (f"{typ} {ym}", issuer, typ, f"{ym}-28", ym[:4], ym[5:], "classé", f"{typ}{ym}", fj, "", "2026-12-01T10:00:00"))
mois = lambda a, b: [f"{y}-{m:02d}" for y in (2012, 2013) for m in range(1, 13) if a <= f"{y}-{m:02d}" <= b]
for ym in mois("2012-06", "2012-11"): pay("Fiche de paie Sonia Martin", ym, "Sonia Martin")
for ym in mois("2013-01", "2013-06"): pay("Fiche de paie Sonia Laurent", ym, "Sonia Laurent")
for ym in mois("2012-06", "2012-11") + mois("2013-01", "2013-06"): pay("Fiche de paie Paul Laurent", ym, "Paul Laurent")
pay("Fiche de paie Paul Laurent", "2012-12", "")                                  # client absent : le nom du type sert de personne
db.conn.commit()
summ = lambda gs: sorted((g["client"], g["doc_type"], g["n"], g["first"], g["last"], g["missing"]) for g in gs)
out = {"before": summ(db.find_gaps())}
try: db.person_links_add(["Sonia Martin", "sonia  martin"]); out["same"] = "no error"
except ValueError: out["same"] = "ValueError"
grp = db.person_links_add(["Sonia Martin", "Sonia Laurent"], label="Sonia Laurent")
out["group"] = grp; out["key"] = [db.person_group("SONIA MARTIN"), db.person_group("Paul Laurent")[1]]
out["after"] = summ(db.find_gaps()); out["audit"] = sorted((g["client"], g["missing"]) for g in db.payslip_audit()["gaps"])
db.person_links_add(["Sonia Laurent", "S. Laurent"]); out["merged"] = [len(db.person_links()), sorted(db.person_links()[0]["names"])]
db.person_links_remove(0); out["removed"] = [db.person_links(), summ(db.find_gaps())]
out["docs_untouched"] = db.conn.execute("SELECT COUNT(*) FROM documents WHERE doc_type LIKE '%Martin%'").fetchone()[0]
print(json.dumps(out))
"""


class TestNoms163(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = dict(os.environ, ARCHIVEO_DATA=tempfile.mkdtemp(prefix="archiveo_noms_"), ROOT=str(ROOT))
        r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_sans_lien_pas_de_trou_apparent(self):
        self.assertEqual(self.o["before"], [])                       # deux series de 6 mois sans trou ; Paul complet grace au nom du type

    def test_avec_lien_le_trou_apparait(self):
        a = self.o["after"]
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0], ["Sonia Laurent", "Fiche de paie", 12, "2012-06", "2013-06", ["2012-12"]])
        self.assertEqual(self.o["audit"], [["Sonia Laurent", ["2012-12"]]])     # le controle des fiches de paie suit le meme regroupement

    def test_liens(self):
        o = self.o
        self.assertEqual(o["same"], "ValueError"); self.assertEqual(o["key"][1], "Paul Laurent")
        self.assertEqual(o["key"][0][1], "Sonia Laurent"); self.assertEqual(o["merged"], [1, ["S. Laurent", "Sonia Laurent", "Sonia Martin"]])
        self.assertEqual(o["removed"], [[], []])                      # supprimer le lien rend les series independantes

    def test_documents_non_modifies(self):
        self.assertEqual(self.o["docs_untouched"], 6)

    def test_interface_accessible_branchee(self):
        m = (ROOT / "main.py").read_text(encoding="utf-8"); u = (ROOT / "ui14.py").read_text(encoding="utf-8")
        for s in ("class PersonLinksDialog(QDialog)", "class ReadableTables(QObject)", "installEventFilter(self._readable)", "def person_links_ui(self)", "Lier deux noms (nom de jeune fille)"):
            self.assertIn(s, m)
        for s in ("def human_month", "t.setTextElideMode(Qt.ElideNone)", "resizeRowsToContents"):
            self.assertIn(s, u)
        self.assertEqual(u.count("def human_month"), 1)


if __name__ == "__main__":
    unittest.main()
