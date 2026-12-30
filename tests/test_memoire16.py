# -*- coding: utf-8 -*-
"""Archiveo 15.5 : memoire de saisie (propositions, corrections apprises, recherches). Le scenario tourne dans un interpreteur separe avec sa propre base."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K
db = K.Database(); out = {}
a1 = {"issuer": "Nous Vous Recommandons", "doc_type": "Fiche de paie", "title": "Bayer 2002", "fields": {"client": "URSSAF"}}
v1 = {"title": "Bayer 2002", "doc_type": "Fiche de paie Laurent", "issuer": "Bayer", "fields": {"client": "URSSAF"}, "tags": "paie, 2002 ; retraite", "subject": "(aucun)"}
db.memo_remember_document(v1, a1)
db.memo_remember("issuer", "Bayer"); db.memo_remember("issuer", "Bayer"); db.memo_remember("issuer", "Bayern")
out["sug_debut"] = db.memo_suggest("issuer", "bay")
out["sug_contient"] = db.memo_suggest("issuer", "ayer")
out["sug_accents"] = db.memo_suggest("doc_type", "FICHE")
out["tags"] = sorted(db.memo_suggest("tags"))
out["sujet_ignore"] = db.memo_suggest("subject")
out["ignores"] = [db.memo_remember("title", "Document"), db.memo_remember("issuer", ""), db.memo_remember("issuer", "x" * 200), db.memo_remember("inconnu", "abc")]
out["alias1"] = db.memo_alias_list()
a2 = {"issuer": "Nous Vous Recommandons", "doc_type": "Fiche de paie", "fields": {"client": "URSSAF"}}
out["notes"] = db.memo_apply(a2); out["a2_issuer"] = a2["issuer"]; out["a2_raw"] = a2.get("memo_raw"); out["a2_type"] = a2["doc_type"]
out["notes_bis"] = db.memo_apply(a2)
db.memo_remember_document(dict(v1), a2)
out["alias2"] = db.memo_alias_list()
a3 = {"issuer": "Nous Vous Recommandons", "fields": {}}; db.memo_apply(a3)
db.memo_remember_document(dict(v1, issuer="Nous Vous Recommandons"), a3)
out["alias3"] = db.memo_alias_list()
db.memo_search_remember("  edf   mars 2025 "); db.memo_search_remember("ab"); db.memo_search_remember("EDF mars 2025")
out["terms"] = db.memo_search_terms()[:3]
db.memo_forget("issuer", "Bayern"); out["apres_oubli"] = db.memo_suggest("issuer", "bayern")
out["stats"] = db.memo_stats()
out["hook_insert"] = K.Database.insert_document.__name__; out["hook_update"] = K.Database.update_document.__name__
db2 = K.Database()
rows = [("Facture gaz", "Facture", "ENGIE", json.dumps({"client": "Laurent"}), "classé", "h1"), ("Brouillon", "Facture", "ZZZ", "{}", "en attente", "h2")]
for r_ in rows:
    db2.conn.execute("INSERT INTO documents(title, doc_type, issuer, fields_json, status, sha256) VALUES (?,?,?,?,?,?)", r_)
db2.conn.commit()
out["backfill1"] = db2.memo_backfill() > 0; out["backfill2"] = db2.memo_backfill()
out["bf_issuer"] = db2.memo_suggest("issuer", "eng"); out["bf_attente"] = db2.memo_suggest("issuer", "zzz"); out["bf_client"] = db2.memo_suggest("client", "laur")
out["backfill3"] = db2.memo_backfill(force=True) > 0
out["recherche_gardee"] = db2.memo_search_terms()[0]
print(json.dumps(out))
"""


def scenario():
    d = Path(tempfile.mkdtemp(prefix="archiveo_memo_"))
    e = dict(os.environ, ARCHIVEO_DATA=str(d), ROOT=str(ROOT))
    r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestMemoireDeSaisie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = scenario()

    def test_propositions_les_plus_utilisees_d_abord(self):
        self.assertEqual(self.r["sug_debut"], ["Bayer", "Bayern"])
        self.assertIn("Bayer", self.r["sug_contient"]); self.assertEqual(self.r["sug_accents"], ["Fiche de paie Laurent"])
        self.assertEqual(self.r["tags"], ["2002", "paie", "retraite"])

    def test_valeurs_inutiles_ignorees(self):
        self.assertEqual(self.r["sujet_ignore"], []); self.assertEqual(self.r["ignores"], [False, False, False, False])

    def test_correction_apprise_puis_appliquee(self):
        self.assertEqual(self.r["alias1"], [{"field": "issuer", "raw": "Nous Vous Recommandons", "value": "Bayer", "uses": 1}])
        self.assertEqual(len(self.r["notes"]), 1); self.assertIn("Bayer", self.r["notes"][0])
        self.assertEqual(self.r["a2_issuer"], "Bayer"); self.assertEqual(self.r["a2_raw"], {"issuer": "Nous Vous Recommandons"})
        self.assertEqual(self.r["a2_type"], "Fiche de paie")
        self.assertEqual(self.r["notes_bis"], self.r["notes"])
        self.assertEqual(self.r["alias2"][0]["uses"], 2)

    def test_retablir_la_lecture_d_origine_oublie_la_correction(self):
        self.assertEqual(self.r["alias3"], [])

    def test_recherches_memorisees(self):
        self.assertEqual(self.r["terms"][0], "EDF mars 2025")
        self.assertEqual(self.r["terms"].count("EDF mars 2025") + self.r["terms"].count("edf mars 2025"), 1)

    def test_oubli_et_statistiques(self):
        self.assertEqual(self.r["apres_oubli"], []); self.assertGreaterEqual(self.r["stats"]["issuer"], 1); self.assertEqual(self.r["stats"]["alias"], 0)

    def test_reconstruction_depuis_les_documents(self):
        self.assertTrue(self.r["backfill1"]); self.assertEqual(self.r["backfill2"], 0)
        self.assertEqual(self.r["bf_issuer"], ["ENGIE"]); self.assertEqual(self.r["bf_attente"], []); self.assertEqual(self.r["bf_client"], ["Laurent"])
        self.assertTrue(self.r["backfill3"]); self.assertEqual(self.r["recherche_gardee"], "EDF mars 2025")

    def test_branchement_sur_le_classement(self):
        self.assertEqual((self.r["hook_insert"], self.r["hook_update"]), ("_insert_document", "_update_document"))


if __name__ == "__main__":
    unittest.main()
