# -*- coding: utf-8 -*-
"""Archiveo 15.5 : styles connus comme avant, dupliques, figes et testes a blanc sans jamais modifier les documents classes.
Le scenario tourne dans un interpreteur separe avec sa propre base."""
import json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json, tempfile
sys.path.insert(0, os.environ["ROOT"])
import core as K
db = K.Database()
d = Path = __import__("pathlib").Path
tmp = d(tempfile.mkdtemp())
zones = [dict(field="montant", label="Net a payer", x0=.1, y0=.3, x1=.9, y1=.35, page=0, logo_hash="h", logo_png=b"png"), dict(field="date", label="Date", x0=.1, y0=.1, x1=.5, y1=.15, page=0)]
tid = db.save_template("Facture ACME", "Facture", "Factures", "acme", zones, issuer_name="ACME SAS", page_hash="aaaa", label_sig='[["total",0.5,0.5]]', sig_samples=3)
paths = []
for i, (dt, amt) in enumerate((("2024-01-31", "100,00"), ("2024-02-29", "250,50"))):
    p = tmp / f"d{i}.pdf"; p.write_bytes(b"%PDF " + str(i).encode()); paths.append(p)
    db.conn.execute("INSERT INTO documents(title,issuer,doc_type,doc_date,year,month,amount,status,sha256,stored_path,template_id,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (f"Doc {i}", "ACME SAS", "Facture", dt, dt[:4], dt[5:7], amt, "classé", f"s{i}", str(p), tid, "2026-12-01T10:00:00"))
db.conn.commit()
dump = lambda: json.dumps([list(r) for r in db.conn.execute("SELECT * FROM documents ORDER BY id")], default=str)
before = dump()
out = {}
nid = db.duplicate_template(tid, "Facture ACME v2")
cp = db.conn.execute("SELECT * FROM templates WHERE id=?", (nid,)).fetchone(); orig = db.conn.execute("SELECT * FROM templates WHERE id=?", (tid,)).fetchone()
out["copy_name"] = cp["name"]; out["same_issuer"] = cp["issuer_name"] == orig["issuer_name"]; out["same_sig"] = cp["label_sig"] == orig["label_sig"] and cp["sig_samples"] == orig["sig_samples"]
out["zones"] = [db.conn.execute("SELECT COUNT(*) FROM zones WHERE template_id=?", (x,)).fetchone()[0] for x in (tid, nid)]
out["logo_copied"] = db.conn.execute("SELECT COUNT(*) FROM zones WHERE template_id=? AND logo_png IS NOT NULL", (nid,)).fetchone()[0]
out["docs_on"] = [db.conn.execute("SELECT COUNT(*) FROM documents WHERE template_id=?", (x,)).fetchone()[0] for x in (tid, nid)]
out["default_name"] = db.conn.execute("SELECT name FROM templates WHERE id=?", (db.duplicate_template(tid),)).fetchone()[0]
try:
    db.duplicate_template(99999); out["missing"] = "no error"
except ValueError:
    out["missing"] = "ValueError"
out["lock0"] = db.style_is_locked(tid); out["none"] = db.style_is_locked(None)
db.style_set_locked(tid, True); out["lock1"] = db.style_is_locked(tid) and not db.style_is_locked(nid)
out["lock_persist"] = K.Database().style_is_locked(tid)
db.style_set_locked(tid, False); out["lock2"] = db.style_is_locked(tid)
def fake(path, templates, force_tpl_id=None, known_issuers=None, **kw):
    n = Path(path).name
    return {"date": "2024-01-31" if n == "d0.pdf" else "2024-02-28", "amount": "100,00" if n == "d0.pdf" else "251,00", "issuer": "ACME SAS"}
K.analyze_pdf = fake
res = sorted(db.style_test_documents(tid), key=lambda r: r["title"])
out["test"] = [[(f["label"], f["same"]) for f in r["fields"]] for r in res]
out["unchanged"] = dump() == before
print(json.dumps(out))
"""


class TestStyles155(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = dict(os.environ, ARCHIVEO_DATA=tempfile.mkdtemp(prefix="archiveo_styles_"), ROOT=str(ROOT))
        r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_duplication(self):
        o = self.o
        self.assertEqual(o["copy_name"], "Facture ACME v2"); self.assertTrue(o["same_issuer"] and o["same_sig"])
        self.assertEqual(o["zones"], [2, 2]); self.assertEqual(o["logo_copied"], 1)
        self.assertEqual(o["docs_on"], [2, 0])
        self.assertEqual(o["default_name"], "Facture ACME (copie)"); self.assertEqual(o["missing"], "ValueError")

    def test_style_fige(self):
        o = self.o
        self.assertFalse(o["lock0"]); self.assertFalse(o["none"]); self.assertTrue(o["lock1"]); self.assertTrue(o["lock_persist"]); self.assertFalse(o["lock2"])

    def test_test_a_blanc_ne_modifie_rien(self):
        o = self.o
        self.assertEqual(o["test"][0], [["Date", True], ["Valeur finale", True], ["Émetteur", True]])
        self.assertEqual(o["test"][1], [["Date", False], ["Valeur finale", False], ["Émetteur", True]])
        self.assertTrue(o["unchanged"])

    def test_reglages_par_defaut_comme_avant(self):
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r'value\("one_style", "true"\)', src))              # un seul style par type : facultatif, desactive par defaut
        self.assertIn('btn("🎨  Styles connus", 2)', src)                                 # la page Styles connus est de nouveau dans le menu
        self.assertGreaterEqual(src.count("style_is_locked("), 5)                         # les imports respectent les styles figes


if __name__ == "__main__":
    unittest.main()
