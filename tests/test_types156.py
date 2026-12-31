# -*- coding: utf-8 -*-
"""Archiveo 15.6 : liste des types de documents deja connus (champ « Type » en liste deroulante)."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K
db = K.Database()
def doc(i, t): db.conn.execute("INSERT INTO documents(title,doc_type,status,sha256,imported_at) VALUES (?,?,?,?,?)", (f"d{i}", t, "classé", f"s{i}", "2026-12-01T10:00:00"))
for i, t in enumerate(["Fiche de paie"] * 5 + ["Contrat PEL"] * 2 + ["Relevé bancaire"] + ["facture"] * 3 + ["Facture"]): doc(i, t)
db.conn.commit()
db.save_template("Style A", "Attestation", "Divers", "a", [dict(field="logo", label="Logo", x0=.1, y0=.1, x1=.2, y1=.2, page=0)])
db.save_template("Style B", "Fiche de paie", "Paie", "b", [dict(field="logo", label="Logo", x0=.1, y0=.1, x1=.2, y1=.2, page=0)])
print(json.dumps(db.known_doc_types()))
"""


class TestTypes156(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = dict(os.environ, ARCHIVEO_DATA=tempfile.mkdtemp(prefix="archiveo_types_"), ROOT=str(ROOT))
        r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
        assert r.returncode == 0, r.stderr
        cls.types = json.loads(r.stdout.strip().splitlines()[-1])

    def test_les_plus_utilises_d_abord(self):
        t = self.types
        self.assertEqual(t[:3], ["Fiche de paie", "facture", "Contrat PEL"])      # 5, 3 (+1 « Facture » : doublon ignore), 2

    def test_sans_doublon_casse_ignoree(self):
        low = [x.lower() for x in self.types]
        self.assertEqual(len(low), len(set(low)))
        self.assertEqual(sum(1 for x in low if x == "facture"), 1)

    def test_types_des_styles_et_types_usuels_presents(self):
        t = self.types
        self.assertIn("Attestation", t)                                              # type d'un style connu, sans document
        for usuel in ("Impôts", "Assurance", "Devis", "Document"): self.assertIn(usuel, t)
        self.assertLess(t.index("Relevé bancaire"), t.index("Attestation"))          # utilise avant simplement connu


if __name__ == "__main__":
    unittest.main()
