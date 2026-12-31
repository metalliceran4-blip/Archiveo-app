# -*- coding: utf-8 -*-
"""Archiveo 15.7 : OCR automatique a l'import quand le texte est mal reconnu (pages simulees, moteur OCR simule)."""
import os, sys, tempfile, unittest
from pathlib import Path

os.environ.setdefault("ARCHIVEO_DATA", tempfile.mkdtemp(prefix="archiveo_tests157_"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K  # noqa: E402

BON = "Facture de la société pour les services rendus pendant le mois de janvier sur le contrat de maintenance annuel du matériel informatique"
MAUVAIS = "bcdf ghjk lmnp qrst vwxz bcdg hjkl mnpq rstv wxzb cdfg hjkm"
OCR_BON = "Facture de la société pour les services rendus pendant le mois de janvier sur le contrat de maintenance"


class Page:
    def __init__(self, text): self.text = text
    def get_text(self, kind="text"): return self.text


class TestAutoOcr(unittest.TestCase):
    def setUp(self):
        self.o = {k: getattr(K, k) for k in ("scan_page", "ocr_possible", "AUTO_OCR")}
        K.ocr_possible = lambda: True; K.AUTO_OCR = True
        self.calls, self.results = [], []
        def fake(page, mode=None, dpi=300):
            self.calls.append((mode, dpi)); return self.results[len(self.calls) - 1]
        K.scan_page = fake

    def tearDown(self):
        for k, v in self.o.items(): setattr(K, k, v)

    def res(self, text, score, method="brut"): return {"text": text, "score": score, "pdf": None, "method": method}

    def test_les_textes_de_test_sont_bien_classes(self):
        self.assertGreaterEqual(K.text_quality(BON), K.AUTO_OCR_TEXT_Q); self.assertLess(K.text_quality(MAUVAIS), 0.25)
        self.assertTrue(K.weak_text(Page(MAUVAIS))); self.assertFalse(K.weak_text(Page(BON)))

    def test_texte_correct_aucun_ocr(self):
        r = K.read_document([Page(BON)])
        self.assertEqual(self.calls, []); self.assertFalse(r["ocr"]); self.assertEqual(r["text"], BON)

    def test_texte_du_pdf_mal_lu_ocr_automatique(self):
        self.results = [self.res(OCR_BON, 0.9)]
        r = K.read_document([Page(MAUVAIS)])
        self.assertEqual(self.calls, [(None, 300)]); self.assertTrue(r["ocr"]); self.assertIn("service", r["text"]); self.assertIn("OCR automatique", r["info"])

    def test_ocr_pas_meilleur_texte_du_pdf_conserve(self):
        self.results = [self.res("zzzz qqqq xxxx wwww vvvv kkkk jjjj hhhh", 0.9)]
        r = K.read_document([Page(MAUVAIS)])
        self.assertEqual(r["text"], MAUVAIS); self.assertFalse(r["ocr"]); self.assertIn("conservé", r["info"])

    def test_lecture_faible_seconde_lecture_en_haute_definition(self):
        self.results = [self.res("fact", 0.30), self.res(OCR_BON, 0.80)]
        r = K.read_document([Page("")])
        self.assertEqual(self.calls, [(None, 300), ("always", K.AUTO_OCR_DPI)])
        self.assertIn("service", r["text"]); self.assertIn("haute définition", r["info"]); self.assertAlmostEqual(r["score"], 0.80)

    def test_seconde_lecture_pas_meilleure_on_garde_la_premiere(self):
        self.results = [self.res(OCR_BON, 0.40), self.res("autre", 0.41)]
        r = K.read_document([Page("")])
        self.assertAlmostEqual(r["score"], 0.40); self.assertNotIn("haute définition", r["info"])

    def test_bonne_lecture_une_seule_passe(self):
        self.results = [self.res(OCR_BON, 0.70)]
        K.read_document([Page("")]); self.assertEqual(len(self.calls), 1)

    def test_desactive_pas_d_ocr_sur_texte_mal_lu_ni_seconde_lecture(self):
        K.AUTO_OCR = False
        K.read_document([Page(MAUVAIS)]); self.assertEqual(self.calls, [])
        self.results = [self.res("fact", 0.30)]
        K.read_document([Page("")]); self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
