# -*- coding: utf-8 -*-
"""Archiveo 15.4 : mode « tout reinitialiser ». Chaque scenario tourne dans un interpreteur separe avec son propre dossier de donnees."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PREPARE = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K
D = K.DIRS
(D["base"] / "archiveo.db").write_bytes(b"db"); (D["base"] / "CacheLecture").mkdir(exist_ok=True); (D["base"] / "CacheLecture" / "a.json").write_text("{}")
(D["lib"] / "Factures").mkdir(exist_ok=True); (D["lib"] / "Factures" / "f.pdf").write_bytes(b"pdf"); (D["orig"] / "o.pdf").write_bytes(b"o")
(D["config"] / "archiveo.ini").write_text("[x]"); (D["backup"] / "b.zip").write_bytes(b"z"); (D["tmp"] / "t.tmp").write_bytes(b"t")
sizes = K.reset_sizes()
K.schedule_reset(json.loads(os.environ["SCOPES"]), os.environ["PERM"] == "1")
print(json.dumps({"docs": sizes["docs"][0], "marker": K.RESET_FILE.exists()}))
"""
APPLY = r"""
import os, sys, json
sys.path.insert(0, os.environ["ROOT"])
import core as K
D = K.DIRS
old = sorted(p.name for p in K.DATA.glob("Reinitialisation_*"))
out = {"notice": K.RESET_NOTICE, "marker": K.RESET_FILE.exists(), "old": old}
for k in ("base", "lib", "orig", "config", "backup", "tmp"):
    out[k] = sorted(str(p.relative_to(D[k])).replace(os.sep, "/") for p in D[k].rglob("*") if p.is_file())
if old:
    r = K.DATA / old[0]
    out["moved"] = sorted(str(p.relative_to(r)).replace(os.sep, "/") for p in r.rglob("*") if p.is_file())
print(json.dumps(out))
"""


def lance(code, data, **env):
    e = dict(os.environ, ARCHIVEO_DATA=str(data), ROOT=str(ROOT), **env)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=e, cwd=str(ROOT), timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestReinitialisation(unittest.TestCase):
    def scenario(self, scopes, perm=False):
        d = Path(tempfile.mkdtemp(prefix="archiveo_reset_"))
        prep = lance(PREPARE, d, SCOPES=json.dumps(scopes), PERM="1" if perm else "0")
        self.assertTrue(prep["marker"]); self.assertGreaterEqual(prep["docs"], 4)
        return lance(APPLY, d)

    def test_tout_sauf_sauvegardes_met_de_cote(self):
        r = self.scenario(["docs", "settings", "caches"])
        self.assertFalse(r["marker"]); self.assertEqual(len(r["old"]), 1)
        self.assertEqual((r["base"], r["lib"], r["orig"], r["config"], r["tmp"]), ([], [], [], [], []))
        self.assertEqual(r["backup"], ["b.zip"])
        for f in ("Base/archiveo.db", "Base/CacheLecture/a.json", "Bibliotheque/Factures/f.pdf", "Originaux/o.pdf", "Config/archiveo.ini", "Temp/t.tmp"):
            self.assertIn(f, r["moved"])
        self.assertEqual(len([f for f in r["moved"] if f.endswith("a.json")]), 1)
        self.assertIn("Réinitialisation terminée", r["notice"]); self.assertIn(r["old"][0], r["notice"])

    def test_suppression_definitive(self):
        r = self.scenario(["docs", "settings", "caches"], perm=True)
        self.assertEqual(r["old"], []); self.assertEqual((r["base"], r["lib"], r["config"]), ([], [], []))
        self.assertIn("supprimées définitivement", r["notice"])

    def test_caches_seulement_garde_les_documents(self):
        r = self.scenario(["caches"])
        self.assertEqual(r["base"], ["archiveo.db"]); self.assertEqual(r["lib"], ["Factures/f.pdf"]); self.assertEqual(r["config"], ["archiveo.ini"])
        self.assertEqual(r["tmp"], []); self.assertEqual(r["moved"], ["Base/CacheLecture/a.json", "Temp/t.tmp"])

    def test_sauvegardes_si_demande(self):
        r = self.scenario(["backups"])
        self.assertEqual(r["backup"], []); self.assertEqual(r["base"], ["CacheLecture/a.json", "archiveo.db"])

    def test_rien_a_reinitialiser_refuse(self):
        sys.path.insert(0, str(ROOT)); os.environ.setdefault("ARCHIVEO_DATA", tempfile.mkdtemp())
        import core as K
        with self.assertRaises(ValueError): K.schedule_reset([])
        with self.assertRaises(ValueError): K.schedule_reset(["inconnu"])


if __name__ == "__main__":
    unittest.main()
