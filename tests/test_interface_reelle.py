# -*- coding: utf-8 -*-
"""Tests de l'interface REELLE (PySide6 + PyMuPDF), sans ecran (Qt « offscreen »). Desactives par defaut : lancez tester_interface.bat (ARCHIVEO_TEST_UI=1).
Ils construisent la fenetre principale et chaque fenetre ajoutee en version 14, avec une base de test jetable."""
import os, sys, json, tempfile, unittest
from pathlib import Path

RUN = os.environ.get("ARCHIVEO_TEST_UI") == "1"
if RUN:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["ARCHIVEO_DATA"] = tempfile.mkdtemp(prefix="archiveo_ui_")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@unittest.skipUnless(RUN, "interface reelle : lancer tester_interface.bat")
class TestInterfaceReelle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        import core, main, ui14
        cls.core, cls.main, cls.ui14 = core, main, ui14
        cls.db = core.Database()
        cls.tid = cls.db.save_template("Facture EDF", "Facture", "Factures", "edf", [dict(field="montant", label="Valeur finale", x0=.6, y0=.8, x1=.9, y1=.85, page=0)], issuer_name="EDF")
        for mo in (1, 2, 3, 5, 6):
            cls.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,doc_date,year,month,amount,status,fields_json,sha256,template_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (f"p{mo}", "ACME", "Fiche de paie", f"2024-{mo:02d}-28", "2024", f"{mo:02d}", "2 100,00", "classé", '{"client":"Jean"}', f"s{mo}", cls.tid))
        cls.db.conn.commit()

    def fake(self, **kw):
        a = {"original_name": "x.pdf", "path": "x.pdf", "template_id": self.tid, "template_name": "Facture EDF", "template_score": 0.97, "title": "t", "category": "Factures", "doc_type": "Facture",
             "issuer": "EDF", "number": "FA-1", "amount": "84,60", "date": "2026-11-30", "year": "2026", "month": "11", "fields": {"client": "Jean"}, "issuer_alts": [], "candidates": [],
             "status": "known", "text": "EDF", "rule_id": "", "ocr": False, "pages": 1, "sha256": "z", "original_path": "", "work_path": "", "coherence": []}
        a.update(kw); return a

    def test_fenetre_principale(self):
        w = self.main.MainWindow(); w.refresh()
        for k in ("v14_auto_n", "v14_gap_n", "v14_rel_n", "v14_chart"): self.assertTrue(hasattr(w, k), k)
        w.close()

    def test_interface_16(self):
        """Chronologie, palette Ctrl+K, nouveaux themes : a lancer avec tester_interface.bat (Qt reel)."""
        w = self.main.MainWindow(); w.goto(11); w.fill_timeline()
        self.assertGreaterEqual(w.tl_table.rowCount(), 1); self.assertEqual(w.tl_table.columnCount(), 14)
        acts = w.palette_actions(); self.assertGreater(len(acts), 20)
        d = self.main.CommandPalette(w, self.db, [(a, b, i) for i, (a, b, _f) in enumerate(acts)]); d.fill("mois"); self.assertGreaterEqual(d.lst.count(), 1)
        for n in ("Abricot", "Abricot sombre", "Twilight électrique"): w.theme_box.setCurrentText(n); self.assertTrue(w.styleSheet())
        w.theme_box.setCurrentText("Turquoise")
        w.goto(12); w.fill_home(); self.assertIn("todo", w.hm_tiles); w.home_search("mois"); self.assertGreaterEqual(w.hm_results.count(), 1)
        self.db.conn.execute("INSERT INTO documents(title,doc_type,status,sha256,stored_path) VALUES (?,?,?,?,?)", ("Tri test", "Facture", "en attente", "tri1", "")); self.db.conn.commit()
        q = __import__("ged16").tri_queue(self.db); self.assertTrue(q)
        d = self.main.TriRapideDialog(w, self.db, q); d.show_row(0); self.assertEqual(d.lst.count(), len(q)); d.f_date.setText("01/02/2026"); d.validate(); self.assertTrue(d.done_ids); d.done(0)
        self.db.person_links_add(["Ancien Nom", "Nouveau Nom"], label="Nouveau Nom")
        self.main.PersonLinksDialog(w, self.db).load(); self.ui14.GapsDialog(w, [{"issuer": "Centre Hospitalier", "doc_type": "Fiche de paie", "client": "Nouveau Nom", "n": 12, "first": "2012-06", "last": "2013-06", "missing": ["2012-12"]}])
        w.close()

    def test_fenetres_v14(self):
        ui = self.ui14
        ui.GapsDialog(None, self.db.find_gaps()); ui.StyleReliabilityDialog(None, self.db); ui.SummaryDialog(None, self.db)
        ui.StyleHistoryDialog(None, self.db, self.tid, "Facture EDF"); ui.IntegrityDialog(None, self.db, lambda p: None)
        ui.AutoReviewDialog(None, self.db, lambda p: None, lambda ids: None)

    def test_formulaire_atelier(self):
        d = self.main.ValidateDialog(None, self.db, self.fake(coherence=["date dans le futur"]), 1, 1)
        self.assertEqual(d.values()["amount"], "84,60")
        self.main.ValidateDialog(None, self.db, self.fake(template_id=None, status="unknown"), 1, 1)

    def test_tableau_de_validation(self):
        docs = [self.fake(original_name="a.pdf"), self.fake(original_name="b.pdf", status="unknown", template_id=None)]
        d = self.ui14.BatchValidateDialog(None, self.db, docs, lambda a: {"doc_type": a["doc_type"], "issuer": a["issuer"], "number": a["number"], "amount": a["amount"], "date": a["date"], "category": a["category"], "fields": a["fields"]}, self.main.PdfPreview, lambda a, v: None)
        self.assertEqual(d.t.rowCount(), 2)
        self.assertEqual([x["level"] for x in d.docs], [1, 2])


if __name__ == "__main__":
    unittest.main()
