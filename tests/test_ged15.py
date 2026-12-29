# -*- coding: utf-8 -*-
"""Tests Archiveo 15 : retouche en lot intelligente, familles, configuration exportable, fiches autonomes, tableau de paie, relecture comparee."""
import os, sys, json, tempfile, unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="archiveo_tests15_")
os.environ.setdefault("ARCHIVEO_DATA", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K  # noqa: E402
import ged15  # noqa: E402


def fresh():
    for f in K.DIRS["base"].glob("archiveo.db*"):
        f.unlink()
    return K.Database()


def doc(db, title, issuer, dtype, d, amount="", tid=None, client="", path="", status="classé", number="", text="", sha=None):
    db.conn.execute("INSERT INTO documents(title,issuer,doc_type,doc_date,year,month,amount,template_id,fields_json,stored_path,status,number,sha256,imported_at,text) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (title, issuer, dtype, d, d[:4], d[5:7], amount, tid, json.dumps({"client": client}), path, status, number, sha or f"s{title}{d}", "2026-12-01T10:00:00", text))
    db.conn.commit()
    return db.conn.execute("SELECT MAX(id) FROM documents").fetchone()[0]


def pdf_texte(path, n=2):
    f = K.fitz.open(); txt = "Facture numéro 2026 pour la société Dupont. Le montant total à payer est de quatre cents euros, merci de votre règlement avant la fin du mois de décembre. " * 4
    for _ in range(n):
        p = f.new_page(); p.insert_textbox(K.fitz.Rect(40, 40, 550, 780), txt, fontsize=11)
    f.save(str(path)); f.close(); return str(path)


def pdf_scan(path, pale=False):
    from PIL import Image, ImageDraw
    im = Image.new("L", (1240, 1754), 235 if pale else 255); dr = ImageDraw.Draw(im)
    for k in range(40):
        dr.rectangle([100, 100 + k * 36, 1100 - (k % 5) * 90, 118 + k * 36], fill=170 if pale else 20)
    tmp = Path(path).with_suffix(".png"); im.save(tmp)
    f = K.fitz.open(); p = f.new_page(width=595, height=842); p.insert_image(p.rect, filename=str(tmp)); f.save(str(path)); f.close(); tmp.unlink()
    return str(path)


class TestRetoucheLogique(unittest.TestCase):
    """Decisions du lot (sans PyMuPDF : tri et retouche simules)."""
    def setUp(self):
        self.o = (ged15.triage_scan, ged15.adapt_params, ged15.pdf_text_quality, K.retouch_pdf)
        self.tri = {"a": ("scan", "retoucher", 0.0), "b": ("texte", "garder", 0.9), "c": ("scan", "garder", 0.8), "d": ("erreur", "garder", 0.0), "e": ("scan", "retoucher", 0.7)}
        ged15.triage_scan = lambda f: dict(zip(("kind", "action", "text_quality"), self.tri[Path(f).stem]), level="moyen", why="test")
        ged15.adapt_params = lambda f, p: dict(p, contrast=30)
        self.after = {"a": 0.6, "b": 0.9, "e": 0.3}; self.used = []
        ged15.pdf_text_quality = lambda path: self.after[Path(path).stem.split("_")[0]]
        def fake(src, p, ov, dpi, q, ocr, prog=None):
            self.used.append((Path(src).stem, p.get("contrast"))); out = Path(tempfile.mkdtemp()) / (Path(src).stem + "_r.pdf"); out.write_bytes(b"x")
            if prog: prog(50, "page 1")
            return str(out)
        K.retouch_pdf = fake

    def tearDown(self):
        ged15.triage_scan, ged15.adapt_params, ged15.pdf_text_quality, K.retouch_pdf = self.o

    def test_statuts_du_lot(self):
        seen = []
        res = ged15.smart_retouch_batch([f"/x/{k}.pdf" for k in "abcde"], {"mode": "gris"}, 150, 70, True, progress=lambda v, m: seen.append((v, m)))
        self.assertEqual([r["status"] for r in res], ["retouché", "gardé", "gardé", "échec", "original conservé"])
        self.assertEqual(sorted(self.used), [("a", 30), ("e", 30)])                              # seuls les scans à retoucher, réglages adaptés
        self.assertTrue(res[0]["path"] and not res[4]["path"] and "meilleure" in res[4]["note"])
        self.assertEqual(seen[-1], (100, "Terminé")); self.assertTrue(any("a.pdf" in m for _, m in seen))

    def test_options(self):
        res = ged15.smart_retouch_batch(["/x/b.pdf"], {}, 150, 70, True, only_needed=False, adaptive=False, keep_best=False)
        self.assertEqual((res[0]["status"], self.used), ("retouché", [("b", None)]))             # tout retoucher, sans adaptation
        self.after["e"] = 0.3
        res = ged15.smart_retouch_batch(["/x/e.pdf"], {}, 150, 70, True, keep_best=False)
        self.assertEqual(res[0]["status"], "retouché")                                           # sans « garder le meilleur » : retouché même si moins bien lu

    def test_annulation_et_echec_de_retouche(self):
        stop = []
        res = ged15.smart_retouch_batch(["/x/a.pdf", "/x/e.pdf"], {}, 150, 70, True, cancel=lambda: bool(stop) or stop.append(1) or False)
        self.assertEqual([r["status"] for r in res], ["retouché", "annulé"])
        K.retouch_pdf = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("OCR en panne"))
        res = ged15.smart_retouch_batch(["/x/a.pdf"], {}, 150, 70, True)
        self.assertEqual((res[0]["status"], res[0]["note"]), ("échec", "OCR en panne"))


@unittest.skipIf(K.fitz is None or K.np is None, "PyMuPDF / NumPy absents")
class TestRetoucheEnLot(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="lot_"))

    def test_tri_texte_et_scan(self):
        t = ged15.triage_scan(pdf_texte(self.d / "t.pdf"))
        self.assertEqual((t["kind"], t["action"]), ("texte", "garder"))
        s = ged15.triage_scan(pdf_scan(self.d / "s.pdf"))
        self.assertEqual((s["kind"], s["action"]), ("scan", "retoucher"))                       # image pleine page sans texte lisible
        self.assertEqual(ged15.triage_scan(self.d / "absent.pdf")["kind"], "erreur")

    def test_lot_garde_les_pdf_texte_retouche_les_scans(self):
        files = [pdf_texte(self.d / "t.pdf"), pdf_scan(self.d / "s.pdf"), str(self.d / "absent.pdf")]
        seen = []
        res = ged15.smart_retouch_batch(files, dict(K.RETOUCH_DEFAULT), 100, 60, False, progress=lambda v, m: seen.append(v))
        self.assertEqual([r["status"] for r in res], ["gardé", "retouché", "échec"])
        self.assertTrue(Path(res[1]["path"]).exists()); self.assertIsNone(res[0]["path"]); self.assertEqual(seen[-1], 100)
        self.assertTrue(Path(files[0]).exists())                                                # l'original n'est jamais touché
        res2 = ged15.smart_retouch_batch(files[:1], dict(K.RETOUCH_DEFAULT), 100, 60, False, only_needed=False)
        self.assertEqual(res2[0]["status"], "retouché")                                         # « retoucher tout » reste possible

    def test_annulation(self):
        files = [pdf_scan(self.d / "a.pdf"), pdf_scan(self.d / "b.pdf")]; n = []
        res = ged15.smart_retouch_batch(files, dict(K.RETOUCH_DEFAULT), 100, 60, False, cancel=lambda: bool(n) or n.append(1) and False)
        self.assertEqual([r["status"] for r in res], ["retouché", "annulé"])

    def test_original_conserve_si_la_lecture_etait_meilleure(self):
        f = pdf_texte(self.d / "t.pdf"); orig = ged15.pdf_text_quality
        vals = iter([0.8, 0.3])
        ged15.pdf_text_quality = lambda *a, **k: next(vals)
        try:
            res = ged15.smart_retouch_batch([f], dict(K.RETOUCH_DEFAULT), 100, 60, True, only_needed=False)
        finally:
            ged15.pdf_text_quality = orig
        self.assertEqual(res[0]["status"], "original conservé"); self.assertIsNone(res[0]["path"]); self.assertIn("meilleure", res[0]["note"])

    def test_reglages_adaptes_respectent_le_prereglage(self):
        s = pdf_scan(self.d / "p.pdf", pale=True)
        p = ged15.adapt_params(s, dict(K.RETOUCH_DEFAULT))
        self.assertGreater(p["contrast"], 0)                                                    # scan pâle : contraste ajouté
        fixe = ged15.adapt_params(s, dict(K.RETOUCH_DEFAULT, contrast=10, gamma=1.3))
        self.assertEqual((fixe["contrast"], fixe["gamma"]), (10, 1.3))                           # le préréglage choisi n'est pas écrasé


class TestUnSeulStyleParType(unittest.TestCase):
    def setUp(self):
        self.db = fresh(); ged15.configure(False)

    def tearDown(self):
        ged15.configure(False)

    def style(self, name, typ="Fiche de paie", issuer="BUREAU 2000", zones=()):
        return self.db.save_template(name, typ, "Paie", name.lower(), list(zones), issuer_name=issuer, page_hash=f"h{name}")

    def test_groupes_et_fusion_sans_toucher_aux_documents(self):
        a, b, c3 = self.style("Paie 2017"), self.style("Paie 2019"), self.style("Paie 2021")
        e1, e2 = self.style("Edf", "Facture", "EDF"), self.style("Orange", "Facture", "Orange")
        solo = self.style("Cni", "Carte d'identité", "")
        gen = [self.style("Doc 1", "Document"), self.style("Doc 2", "Document")]                                  # type générique : jamais regroupé
        ids = [doc(self.db, f"p{k}", "BUREAU 2000", "Fiche de paie", f"20{17 + k}-01-31", "2 000,00", tid=t_) for k, t_ in enumerate((a, a, b, c3))]
        before = [tuple(r) for r in self.db.conn.execute("SELECT title, doc_type, issuer, doc_date, amount, category, stored_path FROM documents ORDER BY id")]
        groups = {g["type"]: g for g in self.db.style_type_groups()}
        self.assertEqual(set(groups), {"Fiche de paie", "Facture"})
        self.assertEqual((groups["Fiche de paie"]["keep"], len(groups["Fiche de paie"]["styles"])), (a, 3))      # le plus utilisé est conservé
        self.assertEqual(groups["Facture"]["issuers"], ["EDF", "Orange"])                                         # émetteurs différents : signalé à l'écran
        res = self.db.one_style_per_type({"Fiche de paie": a})
        self.assertEqual(res, {"types": 1, "styles": 2, "documents": 2})
        self.assertEqual({r[0] for r in self.db.conn.execute("SELECT template_id FROM documents")}, {a})            # seul le lien interne change
        self.assertEqual(before, [tuple(r) for r in self.db.conn.execute("SELECT title, doc_type, issuer, doc_date, amount, category, stored_path FROM documents ORDER BY id")])   # documents gelés
        self.assertEqual([r[0] for r in self.db.conn.execute("SELECT name FROM templates WHERE doc_type='Fiche de paie'")], ["Paie 2017"])
        self.assertEqual(len(self.db.conn.execute("SELECT 1 FROM templates WHERE doc_type='Facture'").fetchall()), 2)   # non demandé : intact
        hashes = json.loads(self.db.template_get(a)["page_hashes"]); self.assertEqual(sorted(hashes), ["hParie 2017".replace("Parie", "Paie"), "hPaie 2019", "hPaie 2021"])   # les mises en page sont gardées
        self.assertEqual(self.db.one_style_per_type({"Fiche de paie": a, "Inconnu": 9}), {"types": 0, "styles": 0, "documents": 0})

    def test_un_nouveau_style_s_ajoute_au_style_du_type(self):
        a = self.style("Paie 2017"); self.style("Paie 2019")
        doc(self.db, "p", "BUREAU 2000", "Fiche de paie", "2018-01-31", "1,00", tid=a)
        n_avant = len(self.db.conn.execute("SELECT 1 FROM templates").fetchall())
        self.assertNotEqual(self.style("Paie 2022"), a)                                                           # réglage désactivé : comportement d'avant
        ged15.configure(True)
        zones = [{"field": "montant", "label": "Net", "x0": .5, "y0": .5, "x1": .7, "y1": .55, "page": 0}]
        a0 = self.db.template_get(a); self.db.conn.execute("INSERT INTO zones(template_id,field,label,x0,y0,x1,y1,page) VALUES (?,?,?,?,?,?,?,?)", (a, "montant", "Net", .1, .1, .2, .15, 0)); self.db.conn.commit()
        tid = self.style("Paie 2024", zones=zones)
        self.assertEqual(tid, a); self.assertEqual(self.db._style_absorbed["keep"], a)                              # l'appelant reçoit le style conservé
        self.assertEqual(len(self.db.conn.execute("SELECT 1 FROM templates").fetchall()), n_avant + 1 - 0)           # le style « Paie 2024 » n'a pas été créé à part
        self.assertIn("hPaie 2024", json.loads(self.db.template_get(a)["page_hashes"]))
        votes = self.db.conn.execute("SELECT x0 FROM zone_votes WHERE scope=? AND field='amount'", (f"t{a}",)).fetchall()
        self.assertEqual([round(v[0], 1) for v in votes], [0.5])                                                  # la zone « montant » de la nouvelle mise en page devient un emplacement appris
        self.assertNotEqual(self.style("Autre", "Document"), a)                                                   # type générique : style distinct
        self.db.set_style_exempt(["Fiche de paie"]); n = len(self.db.conn.execute("SELECT 1 FROM templates").fetchall())
        self.style("Paie 2025"); self.assertEqual(len(self.db.conn.execute("SELECT 1 FROM templates").fetchall()), n + 1)   # type exempté : plusieurs styles permis
        self.assertTrue({g["type"]: g for g in self.db.style_type_groups()}["Fiche de paie"]["exempt"])

    def test_plafond_de_mises_en_page(self):
        self.assertGreaterEqual(K.MAX_LAYOUT_VARIANTS, 20)


class TestFamilles(unittest.TestCase):
    def test_cle_de_famille(self):
        self.assertEqual(ged15.family_key({"template_id": 4, "template_name": "EDF"}), ("s4", "EDF"))
        self.assertEqual(ged15.family_key({"doc_type": "Facture", "issuer": "EDF"})[1], "Facture · EDF")
        self.assertEqual(ged15.family_key({"doc_type": "Facture"})[0], "t:facture")
        self.assertEqual(ged15.family_key({})[0], "?")
        self.assertEqual(ged15.family_key({"doc_type": "FACTURE", "issuer": "edf"})[0], ged15.family_key({"doc_type": "Facture", "issuer": "EDF"})[0])


class TestConfiguration(unittest.TestCase):
    def test_export_puis_import_dans_une_base_vide(self):
        db = fresh()
        db.add_category("Papiers d'identité"); db.tag_id("garantie"); db.field_add("N° de contrat")
        db.conn.execute("INSERT INTO type_alias(alias, canonical) VALUES ('fiche de paie bureau 2000 systems', 'Fiche de paie')")
        db.conn.execute("INSERT INTO type_category(type_fold, doc_type, category) VALUES (?, 'Carte d''identité', 'Papiers d''identité')", (K.fold("Carte d'identité"),))
        db.conn.commit(); db.save_template("Edf", "Facture", "Factures", "edf", []); db.set_name_pattern("{date} {type} {issuer}")
        dest = Path(tempfile.mkdtemp()) / "config.json"; r = db.export_config(dest)
        self.assertEqual(r["styles"], 1); self.assertIn("type_category", r["tables"])
        db2 = fresh()
        out = db2.import_config(dest)
        self.assertEqual((out["ajoutes"]["tags"], out["styles"], out["meta"]), (1, 1, ["name_pattern"]))
        self.assertIn("Papiers d'identité", db2.categories()); self.assertEqual(db2.category_for_type("Carte d'identité"), "Papiers d'identité")
        self.assertEqual(db2.canon_type("Fiche de paie BUREAU 2000 SYSTEMS"), "Fiche de paie"); self.assertEqual(db2.name_pattern(), db.name_pattern())
        again = db2.import_config(dest)                                                         # deuxième import : rien de nouveau, pas de style en double
        self.assertEqual((again["ajoutes"], again["styles"]), ({}, 0))
        self.assertEqual(len(db2.conn.execute("SELECT 1 FROM templates").fetchall()), 1)
        with self.assertRaises(ValueError):
            bad = Path(tempfile.mkdtemp()) / "x.json"; bad.write_text("{}"); db2.import_config(bad)


class TestFichesAutonomes(unittest.TestCase):
    def test_ecriture_mise_a_jour_et_reconstruction(self):
        db = fresh()
        pdf = K.DIRS["lib"] / "Factures" / "2026" / "facture edf.pdf"; pdf.parent.mkdir(parents=True, exist_ok=True); pdf.write_bytes(b"%PDF-1.4 test")
        i = doc(db, "Facture EDF", "EDF", "Facture", "2026-11-30", "84,60", path=str(pdf), text="Facture EDF de novembre", sha="abc123")
        db.tag_apply([i], add=["maison", "énergie"]); db.subject_set([i], db.subject_id_by_name("Ma maison"))
        db.field_set(i, db.field_add("N° de contrat"), "C-42")
        todo = db.sidecars_pending(); self.assertEqual(todo, [i])
        self.assertEqual(db.write_sidecars(todo), 1); self.assertEqual(db.sidecars_pending(), [])                        # à jour
        db.conn.execute("UPDATE documents SET title='Facture EDF novembre' WHERE id=?", (i,)); db.conn.commit()
        self.assertEqual(db.sidecars_pending(), [i])                                                                       # modifié : à réécrire
        db.write_sidecars([i]); meta = json.loads(ged15.sidecar_file("abc123").read_text(encoding="utf-8"))
        self.assertEqual((meta["title"], meta["tags"], meta["subject"], meta["custom_fields"]), ("Facture EDF novembre", ["maison", "énergie"], "Ma maison", {"N° de contrat": "C-42"}))
        db.conn.execute("DELETE FROM documents"); db.conn.execute("DELETE FROM doc_tags"); db.conn.commit()                  # base perdue
        res = db.rebuild_from_sidecars()
        self.assertEqual(res, {"ajoutes": 1, "deja": 0, "sans_pdf": 0})
        r = db.conn.execute("SELECT * FROM documents WHERE sha256='abc123'").fetchone()
        self.assertEqual((r["title"], r["amount"], r["stored_path"], r["text"]), ("Facture EDF novembre", "84,60", str(pdf), "Facture EDF de novembre"))
        self.assertEqual(db.doc_tag_names(r["id"]), ["maison", "énergie"]); self.assertEqual(db.rebuild_from_sidecars()["deja"], 1)
        self.assertEqual(len(db.search("novembre")), 1)                                                                    # la recherche fonctionne de nouveau
        pdf.unlink(); db.conn.execute("DELETE FROM documents"); db.conn.commit()
        self.assertEqual(db.rebuild_from_sidecars()["sans_pdf"], 1)                                                        # PDF absent : rien d'inventé


class TestTableauDePaie(unittest.TestCase):
    def test_annees_mois_manquants_et_doublons(self):
        db = fresh()
        for d, a in (("2023-01-31", "2 000,00"), ("2023-02-28", "2 100,00"), ("2023-04-30", "2 300,00"), ("2024-01-31", "2 500,00")):
            doc(db, f"Paie {d}", "BUREAU 2000", "Fiche de paie", d, a)
        doc(db, "Paie dup", "BUREAU 2000", "Fiche de paie", "2023-02-28", "9 999,00")
        doc(db, "Facture", "EDF", "Facture", "2023-03-31", "50,00")
        t = db.payslip_table(); self.assertEqual(t["issuers"], ["BUREAU 2000"])
        y23, y24 = t["years"]
        self.assertEqual((y23["year"], y23["count"], y23["missing"], y23["total"]), (2023, 3, [3, 5, 6, 7, 8, 9, 10, 11, 12], 6400.0))   # janv. 2000 + fév. 2100 (le doublon ne compte pas) + avril 2300
        self.assertTrue(y23["months"][2]["dup"]); self.assertFalse(y23["months"][1]["dup"])
        self.assertEqual((y24["count"], y24["missing"], y24["avg"]), (1, [], 2500.0))                                        # pas de « manquants » hors de la période couverte
        self.assertEqual(db.payslip_table("autre")["years"], [])


class TestRelectureComparee(unittest.TestCase):
    def test_comparer_puis_appliquer_seulement_ce_qui_est_choisi(self):
        db = fresh()
        a = doc(db, "Facture A", "EDF", "Facture", "2026-12-20", "", text="EDF Facture du 15/03/2024 Montant : 84,60 EUR")
        b = doc(db, "Facture B", "EDF", "Facture", "2026-12-20", "", text="EDF Facture du 02/05/2024")
        diff = db.reread_compare(("date",))
        self.assertTrue(diff and all(x["field"] == "date" for x in diff))
        self.assertEqual({x["id"] for x in diff}, {a, b}); self.assertTrue(all(x["old"] and x["new"] for x in diff))
        done = db.reread_apply([("date", a)])
        self.assertEqual(done, {"date": 1})
        self.assertEqual(db.conn.execute("SELECT doc_date FROM documents WHERE id=?", (a,)).fetchone()[0], "2024-03-15")
        self.assertEqual(db.conn.execute("SELECT doc_date FROM documents WHERE id=?", (b,)).fetchone()[0], "2026-12-20")      # l'autre n'a pas bougé
        self.assertEqual(db.reread_apply([]), {})


if __name__ == "__main__":
    unittest.main()
