# -*- coding: utf-8 -*-
"""Archiveo 15.3 : cache de lecture sur disque et lecture d'une page scannee avec moins de passes OCR."""
import os, sys, tempfile, time, unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="archiveo_tests153_")
os.environ.setdefault("ARCHIVEO_DATA", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K  # noqa: E402


class TestCacheLecture(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.f = self.d / "scan.pdf"; self.f.write_bytes(b"%PDF scan 1")
        for p in K.read_cache_dir().glob("*"): p.unlink()
        self.prec = K.AI_PRECISION

    def tearDown(self):
        K.AI_PRECISION = self.prec

    def rd(self, text="Facture EDF", work=True):
        w = self.d / "work.pdf"; w.write_bytes(b"%PDF propre")
        return {"text": text, "ocr": True, "score": 0.8, "info": "p.1 : nettoyé", "work_path": str(w) if work else ""}

    def test_aller_retour_et_copie_du_pdf_nettoye(self):
        self.assertIsNone(K.read_cache_get(self.f))
        K.read_cache_put(self.f, self.rd())
        got = K.read_cache_get(self.f)
        self.assertEqual((got["text"], got["ocr"], got["info"]), ("Facture EDF", True, "p.1 : nettoyé"))
        self.assertEqual(Path(got["work_path"]).read_bytes(), b"%PDF propre")
        Path(got["work_path"]).unlink()                                               # le consommateur peut supprimer sa copie : le cache reste
        self.assertIsNotNone(K.read_cache_get(self.f))

    def test_reglage_ou_contenu_different_nouvelle_lecture(self):
        K.read_cache_put(self.f, self.rd())
        K.AI_PRECISION = "max" if self.prec != "max" else "standard"
        self.assertIsNone(K.read_cache_get(self.f))                                    # précision changée : on relit
        K.AI_PRECISION = self.prec
        self.assertIsNotNone(K.read_cache_get(self.f))
        self.f.write_bytes(b"%PDF scan 2")
        self.assertIsNone(K.read_cache_get(self.f))                                    # autre contenu : on relit

    def test_sans_pdf_nettoye(self):
        K.read_cache_put(self.f, self.rd(work=False))
        self.assertEqual(K.read_cache_get(self.f)["work_path"], "")

    def test_purge_des_plus_anciennes(self):
        for i in range(4):
            f = self.d / f"s{i}.pdf"; f.write_bytes(b"%PDF " + str(i).encode()); K.read_cache_put(f, self.rd(f"t{i}", work=False)); time.sleep(0.03)
        size = max(p.stat().st_size for p in K.read_cache_dir().glob("*.json"))
        K.read_cache_prune(limit=size * 2 + 1)
        self.assertEqual(len(list(K.read_cache_dir().glob("*.json"))), 2)
        self.assertIsNone(K.read_cache_get(self.d / "s0.pdf")); self.assertIsNotNone(K.read_cache_get(self.d / "s3.pdf"))      # les plus récentes restent

    def test_analyze_pdf_utilise_le_cache(self):
        import inspect
        self.assertIn("read_cache_get", inspect.getsource(K.analyze_pdf))


@unittest.skipIf(K.Image is None or K.np is None, "Pillow / NumPy absents")
class TestScanPageRapide(unittest.TestCase):
    def setUp(self):
        self.o = {k: getattr(K, k) for k in ("render_gray", "is_blank", "ocr_pack", "enhance", "best_orientation", "finalize_pdf", "ARCHIVE_ENHANCED", "SCAN_MODE", "FAST_BEAUTY")}
        self.calls, self.scores = [], {}
        img = K.Image.new("L", (10, 10), 255)
        K.render_gray = lambda page, dpi=300: img
        K.is_blank = lambda g: False
        K.ocr_pack = self.fake_ocr
        K.enhance = lambda g, binarize=False, angle=None: (g, 0.5)
        K.best_orientation = lambda g, s: 0
        K.finalize_pdf = lambda r: r
        K.ARCHIVE_ENHANCED, K.SCAN_MODE, K.FAST_BEAUTY = True, "always", True

    def tearDown(self):
        for k, v in self.o.items(): setattr(K, k, v)

    def fake_ocr(self, img, method, dpi=300, bw=False):
        self.calls.append(method)
        return {"img": img, "items": [], "dpi": dpi, "bw": bw, "text": "x", "score": self.scores.get(method, 0.9), "method": method, "pdf": None, "engine": "ai"}

    def test_page_propre_une_seule_lecture(self):
        r = K.scan_page(object())
        self.assertEqual(self.calls, ["nettoyé"]); self.assertIn("moteur IA", r["method"])

    def test_page_difficile_sans_lecture_en_double(self):
        self.scores = {"nettoyé": 0.1, "brut": 0.2, "nettoyé + noir et blanc": 0.6}
        r = K.scan_page(object())
        self.assertEqual(self.calls, ["nettoyé", "brut", "nettoyé + noir et blanc"]); self.assertIn("noir et blanc", r["method"])

    def test_ancien_comportement_possible(self):
        K.FAST_BEAUTY = False; K.scan_page(object())
        self.assertEqual(self.calls, ["brut", "nettoyé"])

    def test_sans_archivage_embelli(self):
        K.ARCHIVE_ENHANCED = False; K.SCAN_MODE = "auto"; K.scan_page(object())
        self.assertEqual(self.calls, ["brut"])


if __name__ == "__main__":
    unittest.main()
