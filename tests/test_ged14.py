# -*- coding: utf-8 -*-
"""Tests Archiveo 14 : confiance et classement automatique, coherence, trous, historique / fusion / echange de styles, syntheses, export comptable, integrite, corpus."""
import os, sys, json, tempfile, unittest, csv, time
from pathlib import Path
from datetime import date

_TMP = tempfile.mkdtemp(prefix="archiveo_tests14_")
os.environ["ARCHIVEO_DATA"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K  # noqa: E402


def fresh():
    for f in K.DIRS["base"].glob("archiveo.db*"):
        f.unlink()
    return K.Database()


def doc(db, title, issuer, dtype, d, amount="", tid=None, client="", path="", status="classé", number=""):
    db.conn.execute("INSERT INTO documents(title,issuer,doc_type,doc_date,year,month,amount,template_id,fields_json,stored_path,status,number,sha256,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (title, issuer, dtype, d, d[:4], d[5:7], amount, tid, json.dumps({"client": client}), path, status, number, f"s{title}{d}", "2026-12-01T10:00:00"))
    db.conn.commit()
    return db.conn.execute("SELECT MAX(id) FROM documents").fetchone()[0]


def analyse(tid, **kw):
    a = {"template_id": tid, "status": "known", "template_score": 0.97, "doc_type": "Facture", "date": "2026-11-30", "issuer": "EDF", "number": "FA-1", "amount": "84,60",
         "fields": {"client": "Jean"}, "text": "EDF facture", "low_conf": False}
    a.update(kw)
    return a


class TestConfianceEtAuto(unittest.TestCase):
    def setUp(self):
        self.db = fresh()
        self.tid = self.db.save_template("Edf", "Facture", "Factures", "edf", [])

    def valider(self, n, **modif):
        for _ in range(n):
            a = analyse(self.tid)
            v = {"date": a["date"], "issuer": a["issuer"], "number": a["number"], "amount": a["amount"], "fields": dict(a["fields"])}
            v.update(modif)
            self.db.record_trust(a, v)

    def test_serie_de_lectures_justes_et_rupture(self):
        self.valider(6)
        t = self.db.trust_of(self.tid, "amount")
        self.assertEqual((t["ok"], t["ko"], t["streak"], t["rate"]), (6, 0, 6, 1.0))
        self.valider(1, amount="99,00")                                              # une correction de la valeur : la serie retombe, les autres champs non
        self.assertEqual(self.db.trust_of(self.tid, "amount")["streak"], 0)
        self.assertEqual(self.db.trust_of(self.tid, "date")["streak"], 7)
        self.assertLess(self.db.trust_of(self.tid, "amount")["rate"], 1.0)

    def test_decision_automatique(self):
        a = analyse(self.tid)
        self.assertFalse(self.db.auto_decision(a, sample_every=0)["auto"])             # style jamais valide : non
        self.valider(5)
        d = self.db.auto_decision(a, sample_every=0)
        self.assertTrue(d["auto"], d)
        self.assertFalse(self.db.auto_decision(analyse(self.tid, status="unknown"), sample_every=0)["auto"])
        self.assertFalse(self.db.auto_decision(analyse(self.tid, amount=""), sample_every=0)["auto"])                 # valeur introuvable
        self.assertFalse(self.db.auto_decision(analyse(self.tid, low_conf=True), sample_every=0)["auto"])
        self.assertFalse(self.db.auto_decision(analyse(self.tid, template_score=0.8), sample_every=0)["auto"])
        self.assertFalse(self.db.auto_decision(analyse(self.tid, date="2999-01-01"), sample_every=0)["auto"])         # incoherence : date future

    def test_controle_par_echantillon(self):
        self.valider(5)
        res = [self.db.auto_decision(analyse(self.tid), sample_every=4)["auto"] for _ in range(8)]
        self.assertEqual(res, [True, True, True, False, True, True, True, False])      # 1 sur 4 retourne en validation

    def test_doublon_bloque_l_automatique(self):
        self.valider(5)
        did = doc(self.db, "EDF", "EDF", "Facture", "2026-11-30", "84,60", self.tid, "Jean", number="FA-1")
        self.db.conn.execute("UPDATE documents SET sha256='dup' WHERE id=?", (did,)); self.db.conn.commit()
        d = self.db.auto_decision(analyse(self.tid, sha256="dup"), sample_every=0)
        self.assertFalse(d["auto"]); self.assertIn("doublon", d["reasons"][0])

    def test_file_a_controler_et_corrections(self):
        self.valider(5)
        did = doc(self.db, "EDF", "EDF", "Facture", "2026-11-30", "84,60", self.tid, "Jean")
        self.db.auto_mark(did)
        self.assertEqual(self.db.auto_pending_count(), 1)
        self.db.correct_doc_field(did, "amount", "90,00")                              # correction apres coup : la confiance du style retombe
        self.assertEqual(self.db.auto_pending_count(), 0)
        self.assertEqual(self.db.trust_of(self.tid, "amount")["streak"], 0)
        did2 = doc(self.db, "EDF2", "EDF", "Facture", "2026-10-30", "80,00", self.tid, "Jean")
        self.db.auto_mark(did2); before = self.db.trust_of(self.tid, "date")["ok"]
        self.assertEqual(self.db.auto_review_accept([did2]), 1)                         # confirme : la confiance monte
        self.assertEqual(self.db.trust_of(self.tid, "date")["ok"], before + 1)
        self.db.correct_doc_field(did, "amount", "90,00")                              # meme valeur : aucune correction comptee
        self.db.correct_doc_field(did, "issuer", "EDF")
        self.assertEqual(self.db.trust_of(self.tid, "issuer")["ko"], 0)


class TestCoherence(unittest.TestCase):
    def test_net_superieur_au_brut(self):
        txt = "BULLETIN DE PAIE\nSalaire brut 2 500,00\nNet à payer avant impôt 2 100,00"
        self.assertEqual(K.coherence_issues(txt, "Fiche de paie", "2 100,00"), [])
        self.assertTrue(any("dépasse le brut" in x for x in K.coherence_issues(txt, "Fiche de paie", "2 900,00")))

    def test_ht_tva_ttc(self):
        txt = "FACTURE\nTotal HT 100,00\nTotal TVA 20,00\nTotal TTC 120,00"
        self.assertEqual(K.coherence_issues(txt, "Facture", "120,00"), [])
        bad = txt.replace("Total TVA 20,00", "Total TVA 25,00")
        self.assertTrue(any("TTC" in x for x in K.coherence_issues(bad, "Facture", "120,00")))

    def test_valeur_et_date(self):
        self.assertTrue(K.coherence_issues("", "Facture", "0,00"))
        self.assertTrue(any("futur" in x for x in K.coherence_issues("", "Facture", "10,00", "2999-05-01")))
        self.assertTrue(any("ancienne" in x for x in K.coherence_issues("", "Facture", "10,00", "1901-05-01")))
        self.assertEqual(K.coherence_issues("", "Facture", "10,00", "2026-05-01", today=date(2026, 12, 28)), [])


class TestTrous(unittest.TestCase):
    def test_mois_manquant_au_milieu(self):
        db = fresh()
        for mo in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12):                            # le cas de la capture : 2017-08 absent
            doc(db, f"p{mo}", "BUREAU 2000 SYSTEMS", "Fiche de paie", f"2017-{mo:02d}-31", "2 100,00", client="Jean")
        for mo in (1, 2, 3, 4):
            doc(db, f"e{mo}", "EDF", "Facture", f"2026-{mo:02d}-10", "50,00")        # serie complete : aucun trou
        g = db.find_gaps()
        self.assertEqual(len(g), 1)
        self.assertEqual((g[0]["issuer"], g[0]["missing"], g[0]["first"], g[0]["last"], g[0]["n"]), ("BUREAU 2000 SYSTEMS", ["2017-08"], "2017-01", "2017-12", 11))

    def test_series_irregulieres_ignorees(self):
        db = fresh()
        for d in ("2020-01-10", "2020-06-10", "2021-02-10", "2021-09-10", "2022-03-10"):
            doc(db, d, "Garage", "Facture", d, "120,00")
        self.assertEqual(db.find_gaps(), [])                                           # pas une serie mensuelle : pas de « trous »


class TestStyles14(unittest.TestCase):
    def setUp(self):
        self.db = fresh()
        z = [dict(field="montant", label="Valeur finale", x0=0.6, y0=0.8, x1=0.9, y1=0.85, page=0), dict(field="logo", label="Logo", x0=0.1, y0=0.05, x1=0.3, y1=0.1, page=0, logo_hash="h", logo_png=b"PNG")]
        self.tid = self.db.save_template("Paie ACME", "Fiche de paie", "Paie", "acme", z, page_hash="h1", label_sig=json.dumps([["a", 0.1, 0.1]]), sig_samples=3, page_hashes=json.dumps(["h1"]), issuer_name="ACME SAS")
        self.sc = K.zone_scopes(self.tid, "ACME SAS", "Fiche de paie")
        for i in range(3):
            self.db.conn.execute("INSERT INTO zone_votes(scope,field,page,x0,y0,x1,y1,label,col,votes) VALUES (?,?,?,?,?,?,?,?,?,?)", (self.sc[0], "amount", 0, .6, .8, .9, .85, "net a payer", 0, 4 + i))
        self.db.conn.commit()

    def test_historique_et_restauration_apres_oubli(self):
        self.db.update_template(self.tid, "Paie ACME v2", "Fiche de paie", "Paie", "acme", "ACME SAS", "date")      # instantane AVANT la modification
        self.db.forget_learning(self.tid, positions=True, hints=True, zone=True)
        info = self.db.style_learning(self.tid)
        self.assertEqual((info["positions"], info["zone"]), ([], False))
        hist = self.db.style_history(self.tid)
        self.assertGreaterEqual(len(hist), 2)
        premiere = hist[-1]                                                           # la plus ancienne : etat initial
        self.assertTrue(self.db.style_restore(premiere["id"]))
        t = self.db.template_get(self.tid)
        self.assertEqual(t["name"], "Paie ACME")
        self.assertEqual({z["field"] for z in t["zones"]}, {"montant", "logo"})
        self.assertEqual(next(z for z in t["zones"] if z["field"] == "logo")["logo_png"], b"PNG")
        self.assertEqual(sum(p["votes"] for p in self.db.style_learning(self.tid)["positions"]), 4 + 5 + 6)           # emplacements appris retrouves
        self.assertTrue(any("Avant restauration" in h["reason"] for h in self.db.style_history(self.tid)))             # la restauration est reversible

    def test_pas_de_copie_inutile(self):
        self.assertIsNotNone(self.db.style_snapshot(self.tid, "a"))
        self.assertIsNone(self.db.style_snapshot(self.tid, "b"))                      # rien n'a change : pas de doublon

    def test_restaurer_un_style_supprime(self):
        self.db.delete_template(self.tid)
        self.assertIsNone(self.db.template_get(self.tid))
        hid = self.db.style_history(self.tid)[0]["id"]
        self.assertTrue(self.db.style_restore(hid))
        self.assertEqual(self.db.template_get(self.tid)["name"], "Paie ACME")

    def test_fusion(self):
        t2 = self.db.save_template("Paie ACME bis", "Fiche de paie", "Paie", "", [dict(field="date", label="Date", x0=0.1, y0=0.1, x1=0.3, y1=0.15, page=0)], page_hash="h2",
                                   label_sig=json.dumps([["b", 0.2, 0.2]]), sig_samples=2, page_hashes=json.dumps(["h2"]))
        did = doc(self.db, "p", "ACME SAS", "Fiche de paie", "2026-11-30", "2 100,00", t2)
        self.db.conn.execute("INSERT INTO field_trust(template_id, field, ok, ko, streak) VALUES (?,?,?,?,?)", (t2, "amount", 8, 1, 3)); self.db.conn.commit()
        out = self.db.merge_templates(self.tid, t2)
        self.assertEqual(out["documents"], 1)
        self.assertIsNone(self.db.template_get(t2))
        k = self.db.template_get(self.tid)
        self.assertEqual({z["field"] for z in k["zones"]}, {"montant", "logo", "date"})                   # zone manquante recuperee
        self.assertEqual(set(json.loads(k["page_hashes"])), {"h1", "h2"}); self.assertEqual(k["sig_samples"], 5)
        self.assertEqual(self.db.conn.execute("SELECT template_id FROM documents WHERE id=?", (did,)).fetchone()[0], self.tid)
        self.assertEqual(self.db.trust_of(self.tid, "amount")["ok"], 8)
        self.assertTrue(self.db.style_history(t2))                                    # le style absorbe reste restaurable

    def test_export_import(self):
        p = Path(_TMP) / "styles.json"
        self.assertEqual(self.db.export_templates([self.tid], p), 1)
        ids = self.db.import_templates(p)
        self.assertEqual(len(ids), 1)
        t = self.db.template_get(ids[0])
        self.assertEqual(t["name"], "Paie ACME (importé)")
        self.assertEqual({z["field"] for z in t["zones"]}, {"montant", "logo"})
        self.assertEqual(next(z for z in t["zones"] if z["field"] == "logo")["logo_png"], b"PNG")
        self.assertEqual([v["votes"] for v in self.db.style_learning(ids[0])["positions"] if v["scope"] == f"t{ids[0]}"][:1], [6])    # emplacements appris suivent, rattaches au NOUVEAU style
        self.assertEqual(self.db.template_get(self.tid)["name"], "Paie ACME")        # l'original n'a pas bouge
        Path(p).write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.db.import_templates(p)

    def test_fiabilite(self):
        t2 = self.db.save_template("Vieux", "Facture", "Factures", "", [])
        for _ in range(25):
            self.db.conn.execute("INSERT OR IGNORE INTO field_trust(template_id, field) VALUES (?,?)", (self.tid, "amount")); self.db.conn.execute("UPDATE field_trust SET ok=ok+1 WHERE template_id=? AND field='amount'", (self.tid,))
        self.db.conn.commit()
        doc(self.db, "p", "ACME SAS", "Fiche de paie", "2026-11-30", "2 100,00", self.tid)
        self.db.conn.execute("UPDATE documents SET imported_at='2026-12-01T10:00:00'"); self.db.conn.commit()
        st = {r["name"]: r["status"] for r in self.db.style_reliability(today=date(2026, 12, 28))}
        self.assertEqual(st["Paie ACME"], "fiable"); self.assertEqual(st["Vieux"], "inutilisé")


class TestSyntheses(unittest.TestCase):
    def test_synthese_mensuelle_et_export(self):
        db = fresh()
        for mo, v in ((1, "2 000,00"), (2, "2 100,00"), (3, "2 200,00")):
            doc(db, f"p{mo}", "ACME", "Fiche de paie", f"2024-{mo:02d}-28", v, client="Jean")
        doc(db, "autre", "EDF", "Facture", "2024-02-10", "50,00")
        s = db.summary_months("Fiche de paie", client="Jean")
        self.assertEqual([(m["period"], m["total"]) for m in s["months"]], [("2024-01", 2000.0), ("2024-02", 2100.0), ("2024-03", 2200.0)])
        self.assertEqual(s["years"], [{"year": "2024", "n": 3, "total": 6300.0}])
        self.assertEqual(db.summary_months("Facture")["months"][0]["total"], 50.0)
        f = db.summary_filters()
        self.assertEqual((f["doc_types"], f["clients"], f["years"]), (["Facture", "Fiche de paie"], ["Jean"], ["2024"]))
        dest = Path(_TMP) / "compta.csv"
        n = K.export_accounting_csv(db.view_rows({}), dest)
        self.assertEqual(n, 4)
        with open(dest, encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh, delimiter=";"))
        self.assertEqual(rows[0][:6], ["Date", "Type", "Émetteur", "Numéro", "Libellé", "Valeur"])
        self.assertIn("2100,00", [r[5] for r in rows])                                # virgule decimale, sans separateur de milliers


class TestIntegrite(unittest.TestCase):
    def test_controle(self):
        db = fresh()
        d = Path(_TMP) / "arch"; d.mkdir(exist_ok=True)
        ok, vide, faux, absent, modif = (d / "ok.pdf"), (d / "vide.pdf"), (d / "faux.pdf"), (d / "absent.pdf"), (d / "modif.pdf")
        ok.write_bytes(b"%PDF-1.4 ok"); vide.write_bytes(b""); faux.write_bytes(b"GIF89a"); modif.write_bytes(b"%PDF-1.4 avant")
        ids = {n: doc(db, n.name, "X", "Facture", "2026-01-01", "1,00", path=str(n)) for n in (ok, vide, faux, absent, modif)}
        r = db.integrity_scan()
        self.assertEqual((r["checked"], len(r["missing"]), len(r["empty"]), len(r["not_pdf"]), len(r["modified"]), r["new_hashes"]), (5, 1, 1, 1, 0, 2))     # 1er passage : empreintes memorisees
        modif.write_bytes(b"%PDF-1.4 apres")
        r = db.integrity_scan()
        self.assertEqual([x["id"] for x in r["modified"]], [ids[modif]])              # fichier change depuis le dernier controle
        self.assertEqual(db.integrity_accept([ids[modif]]), 1)
        self.assertEqual(db.integrity_scan()["modified"], [])
        self.assertEqual(db.meta_get("integrity_problems"), "3")
        self.assertEqual(len(db.integrity_scan(quick=True)["missing"]), 1)

    def test_export_corpus(self):
        db = fresh()
        d = Path(_TMP) / "src"; d.mkdir(exist_ok=True); p = d / "a.pdf"; p.write_bytes(b"%PDF-1.4")
        tid = db.save_template("Edf", "Facture", "Factures", "edf", [])
        doc(db, "EDF", "EDF", "Facture", "2026-11-30", "84,60", tid, "Jean", path=str(p), number="FA-1")
        out = Path(_TMP) / "corpus"
        self.assertEqual(db.export_corpus(out, per_style=3), 1)
        exp = json.loads((out / "attendu.json").read_text(encoding="utf-8"))
        self.assertEqual(len(exp), 1)
        e = next(iter(exp.values()))
        self.assertEqual((e["issuer"], e["amount"], e["date"], e["number"], e["status"]), ("EDF", "84,60", "2026-11-30", "FA-1", "known"))
        self.assertTrue(all((out / n).exists() for n in exp))


class TestTableau(unittest.TestCase):
    def test_niveaux(self):
        import ged14
        sure = {"auto": True, "reasons": []}; pas = {"auto": False, "reasons": ["lecture de la date pas encore assez fiable (2 justes d'affilée)"]}
        base = {"status": "known"}
        self.assertEqual(ged14.batch_level(base, sure), 0)
        self.assertEqual(ged14.batch_level(base, pas), 1)
        self.assertEqual(ged14.batch_level({"status": "unknown"}, sure), 2)
        self.assertEqual(ged14.batch_level(dict(base, low_conf=True), sure), 2)
        self.assertEqual(ged14.batch_level(dict(base, coherence=["date dans le futur"]), sure), 2)
        self.assertEqual(ged14.batch_level(dict(base, near_dup={"level": "possible"}), sure), 2)
        self.assertIn("pas encore assez fiable", ged14.batch_note(base, pas))
        self.assertIn("⚠ date dans le futur", ged14.batch_note(dict(base, coherence=["date dans le futur"]), sure))
        self.assertEqual(ged14.batch_note(base, sure), "")

    def test_valeurs_apres_edition(self):
        import ged14
        base = {"doc_type": "Facture", "issuer": "EDF", "number": "", "amount": "84,60", "date": "2026-11-30", "year": "2026", "month": "11", "category": "Factures", "fields": {"client": "Jean"}}
        v = ged14.batch_vals_from_cells(base, {"issuer": " Orange ", "date": "05/03/2025", "amount": "1 234,50 €", "category": "Telephone"})
        self.assertEqual((v["issuer"], v["date"], v["year"], v["month"], v["category"]), ("Orange", "2025-03-05", "2025", "03", "Telephone"))
        self.assertEqual(v["amount"], core_amount("1 234,50"))
        self.assertEqual(v["fields"], {"client": "Jean"}); self.assertEqual(base["issuer"], "EDF")        # la base n'est pas modifiee
        self.assertEqual(ged14.batch_vals_from_cells(base, {"tags": " garantie, voiture "})["tags"], "garantie, voiture")
        self.assertEqual(ged14.batch_vals_from_cells(base, {"date": "n'importe quoi"})["date"], "n'importe quoi")


class TestTri(unittest.TestCase):
    def rows(self):
        db = fresh()
        specs = [("b", "Émile SA", "952,87", "2003-11-30"), ("a", "bureau 2000", "1 564,78", "2017-08-31"), ("c", "Axa", "", "2014-01-31"), ("d", "Zèbre", "2 045,78", ""), ("e", "Axa", "100,00", "2014-01-31")]
        for t_, iss, amt, d in specs:
            doc(db, t_, iss, "Facture", d or "2000-01-01", amt)
            if not d: db.conn.execute("UPDATE documents SET doc_date='', year='', month='' WHERE title=?", (t_,))
        db.conn.commit()
        return db.conn.execute("SELECT * FROM documents").fetchall()

    def titles(self, rows):
        return "".join(r["title"] for r in rows)

    def test_valeur_numerique_et_vides_a_la_fin(self):
        import ged14
        rows = self.rows()
        self.assertEqual(self.titles(ged14.sort_documents(rows, [(5, True)])), "ebadc")           # 100 < 952 < 1 564 < 2 045 (tri numérique, pas alphabétique) ; valeur vide en dernier
        self.assertEqual(self.titles(ged14.sort_documents(rows, [(5, False)])), "dabec")          # décroissant : le vide reste à la fin

    def test_date_et_texte_sans_accent_ni_casse(self):
        import ged14
        rows = self.rows()
        self.assertEqual(self.titles(ged14.sort_documents(rows, [(6, False)])), "acebd")      # récent d'abord : 2017, 2014, 2014, 2003 ; sans date en dernier
        self.assertEqual(self.titles(ged14.sort_documents(rows, [(3, True)])), "ceabd")         # Axa, Axa, bureau, Émile, Zèbre (É après b : accents ignorés)

    def test_tri_secondaire(self):
        import ged14
        rows = self.rows()
        r = ged14.sort_documents(rows, [(3, True), (5, False)])                                  # émetteur croissant, puis valeur décroissante
        self.assertEqual(self.titles(r)[:2], "ec")                                               # Axa : 100 puis (vide)... le vide reste après
        self.assertEqual(ged14.sort_label([(6, False), (3, True)], ["Titre", "Rangement", "Type", "Émetteur", "N°", "Valeur", "Date du document"]), "Date du document ▼ · Émetteur ▲")


class TestTypes(unittest.TestCase):
    def test_regrouper_les_deux_fiches_de_paie(self):
        db = fresh()
        tid = db.save_template("Paie B2000", "Fiche de paie BUREAU 2000 SYSTEMS", "Paie", "b2000", [], issuer_name="BUREAU 2000 SYSTEMS")
        for i in range(3): doc(db, f"a{i}", "Bureau 2000", "Fiche de paie", f"2014-0{i + 1}-28", "1 380,68")
        for i in range(2): doc(db, f"b{i}", "BUREAU 2000 SYSTEMS", "Fiche de paie BUREAU 2000 SYSTEMS", f"2017-0{i + 1}-28", "1 564,78", tid)
        doc(db, "c", "Banque", "Contrat", "2020-01-01", ""); doc(db, "d", "Banque", "Contrat PEL", "2020-01-01", "")
        doc(db, "e", "Ymsoft", "Contrat", "2020-01-01", ""); doc(db, "f", "Ymsoft", "Contrat Ymsoft", "2020-01-01", "")
        db.conn.execute("INSERT INTO zone_votes(scope,field,page,x0,y0,x1,y1,label,col,votes) VALUES (?,?,?,?,?,?,?,?,?,?)", ("i:bureau 2000 systems|fiche de paie bureau", "amount", 0, .6, .8, .9, .85, "net a payer", 0, 7)); db.conn.commit()
        sug = {s["alias"]: s["canonical"] for s in db.suggest_type_merges()}
        self.assertEqual(sug, {"Fiche de paie BUREAU 2000 SYSTEMS": "Fiche de paie", "Contrat Ymsoft": "Contrat"})          # « Contrat PEL » est un vrai sous-type : non propose
        res = db.merge_doc_types({"Fiche de paie BUREAU 2000 SYSTEMS": "Fiche de paie"})
        self.assertEqual((res["documents"], res["styles"], res["scopes"]), (2, 1, 1))
        self.assertEqual(dict(db.doc_type_counts())["Fiche de paie"], 5)
        self.assertNotIn("Fiche de paie BUREAU 2000 SYSTEMS", dict(db.doc_type_counts()))
        self.assertEqual(db.template_get(tid)["doc_type"], "Fiche de paie")
        self.assertEqual(db.conn.execute("SELECT votes FROM zone_votes WHERE scope='i:bureau 2000 systems|fiche de paie'").fetchone()[0], 7)       # l'apprentissage suit le nouveau type
        self.assertEqual(db.canon_type("fiche de paie bureau 2000 systems"), "Fiche de paie")                    # imports suivants : meme regroupement, casse ignoree
        self.assertEqual(db.canon_type("Facture"), "Facture")
        self.assertEqual(db.merge_doc_types({"Facture": "Facture", "": "x"}), {"documents": 0, "styles": 0, "scopes": 0})

    def test_chaines_renommage_et_boucles(self):
        db = fresh()
        for ty in ("Contrat PEL", "Contrat", "A", "B"): doc(db, ty, "X", ty, "2020-01-01", "")
        res = db.merge_doc_types({"Contrat PEL": "Contrat", "Contrat": "Contrat de travail"})           # chaine : tout finit dans « Contrat de travail »
        self.assertEqual(dict(db.doc_type_counts()), {"Contrat de travail": 2, "A": 1, "B": 1})
        self.assertEqual(db.merge_doc_types({"A": "B", "B": "A"}), {"documents": 0, "styles": 0, "scopes": 0})  # boucle : ignorée, rien ne bouge
        self.assertEqual(dict(db.doc_type_counts())["A"], 1)


class TestFichesDePaie(unittest.TestCase):
    def setUp(self):
        self.db = fresh()
        def paie(d, text="", client="Jean", amount="2 100,00", title=None):
            return doc(self.db, title or f"paie {d}", "BUREAU 2000 SYSTEMS", "Fiche de paie", d, amount, client=client, status="classé"), self.db.conn.execute("UPDATE documents SET text=? WHERE id=(SELECT MAX(id) FROM documents)", (text,))
        self.paie = paie
        for mo in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12):                          # 2017-08 absent
            paie(f"2017-{mo:02d}-{calendar_end(2017, mo):02d}")
        self.mid = paie("2018-01-15", title="mi-janvier")[0]                       # pas le dernier jour du mois
        paie("2017-05-31", title="doublon mai")                                    # deux bulletins pour 2017-05
        self.per = paie("2018-03-01", text="BULLETIN DE PAIE\nPériode du 01/02/2018 au 28/02/2018\nNet à payer 2 100,00", title="fevrier date en mars")[0]
        self.db.conn.commit()

    def test_audit(self):
        a = self.db.payslip_audit()
        self.assertEqual(a["total"], 11 + 3)
        fx = {f["id"]: f for f in a["fixes"]}
        self.assertEqual((fx[self.mid]["new"], fx[self.mid]["safe"]), ("2018-01-31", True))                     # remise au dernier jour du mois : sans risque
        self.assertEqual((fx[self.per]["new"], fx[self.per]["safe"]), ("2018-02-28", False))                    # période lue dans le bulletin : à confirmer
        self.assertEqual([g["missing"] for g in a["gaps"]], [["2017-08"]])
        self.assertEqual([(d["period"], len(d["ids"])) for d in a["duplicates"]], [("2017-05", 2)])
        self.assertEqual(a["no_date"], [])

    def test_application_sans_apprentissage(self):
        before = self.db.conn.execute("SELECT COUNT(*) FROM date_feedback").fetchone()[0] if self.db.conn.execute("SELECT name FROM sqlite_master WHERE name='date_feedback'").fetchone() else None
        ids = self.db.apply_payslip_fixes([(self.mid, "2018-01-31"), (self.per, "2018-02-28"), (self.mid, "pas une date")])
        self.assertEqual(sorted(ids), sorted([self.mid, self.per]))
        r = self.db.conn.execute("SELECT doc_date, year, month FROM documents WHERE id=?", (self.mid,)).fetchone()
        self.assertEqual(tuple(r), ("2018-01-31", "2018", "01"))
        r = self.db.conn.execute("SELECT doc_date, year, month FROM documents WHERE id=?", (self.per,)).fetchone()
        self.assertEqual(tuple(r), ("2018-02-28", "2018", "02"))
        a = self.db.payslip_audit()
        self.assertEqual(a["fixes"], [])
        if before is not None:
            self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM date_feedback").fetchone()[0], before)    # aucune « correction » apprise
        self.assertEqual(self.db.apply_payslip_fixes([]), [])

    def test_periode_du_texte(self):
        import ged14
        self.assertEqual(ged14.payslip_period("Période du 01/08/2017 au 31/08/2017"), (2017, 8))
        self.assertEqual(ged14.payslip_period("BULLETIN DE PAIE\nPériode : 03/2019"), (2019, 3))
        self.assertEqual(ged14.payslip_period("Bulletin de paie du mois de septembre 2016"), (2016, 9))
        self.assertIsNone(ged14.payslip_period("Facture du 01/08/2017"))

    def test_date_absente(self):
        did = doc(self.db, "sans date", "BUREAU 2000 SYSTEMS", "Fiche de paie", "2016-06-30", "2 000,00")
        self.db.conn.execute("UPDATE documents SET doc_date='' WHERE id=?", (did,)); self.db.conn.commit()
        nd = self.db.payslip_audit()["no_date"]
        self.assertEqual([(x["id"], x["new"], x["safe"]) for x in nd], [(did, "2016-06-30", True)])


class TestChangerLeType(unittest.TestCase):
    def test_changer_le_type_et_retyper_les_bulletins(self):
        db = fresh()
        tid = db.save_template("Paie B2000", "Document", "Paie", "b2000", [], issuer_name="BUREAU 2000 SYSTEMS")
        a = doc(db, "a", "BUREAU 2000 SYSTEMS", "Fiche de paie", "2017-01-31", "2 100,00", client="Jean")
        b = doc(db, "b", "BUREAU 2000 SYSTEMS", "Document", "2017-02-28", "2 100,00", tid, client="Jean")
        c_ = doc(db, "c", "EDF", "Document", "2017-02-28", "50,00")
        db.conn.execute("UPDATE documents SET text=? WHERE id=?", ("BULLETIN DE PAIE\nPériode du 01/02/2017 au 28/02/2017", b))
        db.conn.execute("UPDATE documents SET text=? WHERE id=?", ("Facture EDF", c_)); db.conn.commit()
        rt = db.payslip_audit()["retype"]
        self.assertEqual([(r["id"], r["old"], r["new"]) for r in rt], [(b, "Document", "Fiche de paie")])              # seul le bulletin mal typé est proposé
        n0 = len(__import__("ged14").list_restore_points())
        self.assertEqual(db.set_doc_type([b], "Fiche de paie", update_styles=True), 1)
        self.assertEqual(db.conn.execute("SELECT doc_type FROM documents WHERE id=?", (b,)).fetchone()[0], "Fiche de paie")
        self.assertEqual(db.template_get(tid)["doc_type"], "Fiche de paie")                                            # les prochains imports de ce style auront le bon type
        self.assertEqual(db.conn.execute("SELECT doc_type FROM documents WHERE id=?", (c_,)).fetchone()[0], "Document")
        self.assertEqual(db.set_doc_type([b], "Fiche de paie"), 0)                                                     # déjà de ce type
        self.assertEqual(db.set_doc_type([], "x"), 0); self.assertEqual(db.set_doc_type([b], "  "), 0)
        self.assertEqual(db.payslip_audit()["retype"], [])


class TestRangementParType(unittest.TestCase):
    def test_rangement_par_type_et_prochains_imports(self):
        db = fresh()
        tid = db.save_template("Carte d'identité", "Carte d'identité", "Divers", "cni", [])
        a = doc(db, "cni jean", "Préfecture", "Carte d'identité", "2020-05-01", "", tid)
        b = doc(db, "cni marie", "Préfecture", "Carte d'identité", "2021-05-01", "")
        c_ = doc(db, "facture", "EDF", "Facture", "2021-05-01", "10,00")
        for i in (a, b, c_): db.conn.execute("UPDATE documents SET category=? WHERE id=?", ("Divers" if i != c_ else "Factures", i))
        db.conn.execute("UPDATE documents SET category='Identité' WHERE id=?", (b,)); db.conn.commit()
        ov = {o["type"]: o for o in db.type_category_overview()}
        self.assertEqual(sorted(ov["Carte d'identité"]["cats"]), [("Divers", 1), ("Identité", 1)])                       # rangements actuels incohérents
        self.assertEqual(ov["Carte d'identité"]["mapped"], "")
        res = db.set_type_category({"Carte d'identité": "Papiers d'identité", "Facture": " ", "": "x"})
        self.assertEqual((res["documents"], res["styles"], sorted(res["ids"])), (2, 1, sorted([a, b])))
        self.assertIn("Papiers d'identité", db.categories())                                                             # le rangement est créé
        self.assertEqual({r[0] for r in db.conn.execute("SELECT category FROM documents WHERE doc_type=\"Carte d'identité\"")}, {"Papiers d'identité"})
        self.assertEqual(db.conn.execute("SELECT category FROM documents WHERE id=?", (c_,)).fetchone()[0], "Factures")  # les autres types ne bougent pas
        self.assertEqual(db.template_get(tid)["category"], "Papiers d'identité")
        self.assertEqual(db.category_for_type("carte d'identité"), "Papiers d'identité")                                  # prochains imports : casse ignorée
        self.assertIsNone(db.category_for_type("Facture"))
        self.assertEqual(db.set_type_category({"Carte d'identité": "Papiers d'identité"})["ids"], [])                      # déjà dans ce rangement : rien à déplacer
        self.assertEqual(db.type_category_overview()[0]["mapped"], "Papiers d'identité")

    def test_filtre_par_identifiants_et_lignes_de_compte_rendu(self):
        db = fresh()
        ids = [doc(db, f"d{i}", "EDF", "Facture", "2021-05-01", "10,00") for i in range(4)]
        db.tag_apply([ids[1]], add=["garantie"])
        self.assertEqual(sorted(r["id"] for r in db.view_rows({"ids": [ids[1], ids[3]]})), sorted([ids[1], ids[3]]))
        self.assertEqual(len(db.view_rows({})), 4)
        rows = db.doc_rows([ids[3], ids[1], 9999])
        self.assertEqual([(r["title"], r["tags"]) for r in rows], [("d3", ""), ("d1", "garantie")])                      # ordre conservé, inconnu ignoré


class TestPointsDeRestauration(unittest.TestCase):
    def setUp(self):
        import ged14, shutil as sh
        self.g = ged14
        for d in (ged14.rp_dir(), ged14.trash_dir()):
            for f in d.iterdir():
                if f.is_file(): f.unlink()
        ged14._journal().unlink(missing_ok=True); ged14._marker().unlink(missing_ok=True); ged14._RP["last"] = None
        ged14.configure_restore_points(True, 60, 3, 60)
        self.db = fresh()

    def tearDown(self):
        self.g.configure_restore_points(True, 60, 40, 60)

    def test_cadence_force_et_rotation(self):
        g = self.g
        self.assertTrue(self.db.restore_point("a"))
        self.assertIsNone(self.db.restore_point("b"))                              # moins de 60 s apres : pas de nouveau point
        self.assertIsNone(self.db.restore_point("c", force=True))                  # un point « force » vient d'etre fait il y a moins de 3 s : doublon evite
        for k in range(5):
            g._RP["last"] = 0.0; self.db.restore_point(f"p{k}", force=True); time.sleep(0.002)
        pts = g.list_restore_points()
        self.assertEqual(len(pts), 4)                                              # 3 derniers + le plus recent du jour pour les plus anciens
        self.assertEqual(pts[0]["label"], "p4"); self.assertEqual(pts[0]["kind"], "auto")
        self.db.restore_point("a la main", kind="manuel")
        for k in range(4):
            g._RP["last"] = 0.0; self.db.restore_point(f"q{k}", force=True); time.sleep(0.002)
        self.assertIn("a la main", [p["label"] for p in g.list_restore_points()])  # un point manuel n'est jamais purge

    def test_un_changement_cree_un_point(self):
        g = self.g; g.configure_restore_points(True, 0, 40, 60)                    # 0 = a chaque changement
        did = doc(self.db, "x", "EDF", "Facture", "2026-01-01", "10,00")
        n0 = len(g.list_restore_points()); time.sleep(0.01)
        self.db.correct_doc_field(did, "amount", "20,00")
        self.assertEqual(len(g.list_restore_points()), n0 + 1)
        self.assertIn("correction d'un champ", [p["label"] for p in g.list_restore_points()])

    def test_restauration_base_et_fichiers_puis_retour(self):
        g = self.g; g.configure_restore_points(True, 60, 40, 60)
        lib = K.DIRS["lib"]; (lib / "Factures" / "2020").mkdir(parents=True, exist_ok=True)
        a, z = lib / "Factures" / "2020" / "a.pdf", lib / "Factures" / "2020" / "z.pdf"
        a.write_bytes(b"%PDF-A"); z.write_bytes(b"%PDF-Z")
        did = doc(self.db, "a", "EDF", "Facture", "2020-01-01", "10,00", path=str(a))
        P = self.db.restore_point("avant les changements", kind="manuel"); time.sleep(0.02)
        b = lib / "Autre" / "2020" / "b.pdf"
        moved = K.safe_move(a, b)                                                   # rangement : journalise
        self.db.conn.execute("UPDATE documents SET amount='99,00', stored_path=? WHERE id=?", (str(moved), did)); self.db.conn.commit()
        self.assertTrue(K.safe_unlink(z))                                           # suppression : corbeille
        self.assertFalse(z.exists()); self.assertEqual(len(list(g.trash_dir().iterdir())), 1)
        g.schedule_restore(P); self.db.conn.close(); time.sleep(0.02)
        res = g.apply_pending_restore()
        self.assertTrue(res["ok"]); self.assertEqual((res["restored"], res["missing"]), (2, 0))
        db2 = K.Database()
        r = db2.conn.execute("SELECT amount, stored_path FROM documents WHERE id=?", (did,)).fetchone()
        self.assertEqual((r["amount"], r["stored_path"]), ("10,00", str(a)))
        self.assertTrue(a.exists() and z.exists() and not b.exists())               # fichiers revenus ou ils etaient (renommage et suppression defaits)
        self.assertEqual(g.pop_restore_result()["ok"], True); self.assertIsNone(g.pop_restore_result())
        back = next(p for p in g.list_restore_points() if p["kind"] == "avant restauration")
        time.sleep(0.02)
        g.schedule_restore(back["path"]); db2.conn.close(); time.sleep(0.02)        # on revient a l'etat d'avant la restauration
        res2 = g.apply_pending_restore(); self.assertTrue(res2["ok"]); self.assertEqual(res2["restored"], 2)
        db3 = K.Database()
        r = db3.conn.execute("SELECT amount, stored_path FROM documents WHERE id=?", (did,)).fetchone()
        self.assertEqual((r["amount"], r["stored_path"]), ("99,00", str(b)))
        self.assertTrue(b.exists() and not a.exists() and not z.exists())

    def test_point_introuvable_et_corbeille(self):
        g = self.g
        with self.assertRaises(ValueError): g.schedule_restore("/nulle/part.db.gz")
        lib = K.DIRS["lib"]; (lib / "T").mkdir(parents=True, exist_ok=True); f = lib / "T" / "old.pdf"; f.write_bytes(b"%PDF")
        K.safe_unlink(f); only = next(g.trash_dir().iterdir())
        old = g.trash_dir() / ("1000_" + only.name.split("_", 1)[1]); only.rename(old)
        self.assertEqual(g.purge_trash(30), 1)                                       # plus vieux que 30 jours : efface
        tmpf = Path(_TMP) / "hors_archive.txt"; tmpf.write_text("x"); self.assertTrue(K.safe_unlink(tmpf)); self.assertFalse(tmpf.exists())
        self.assertEqual(len(list(g.trash_dir().iterdir())), 0)                     # hors archive : suppression normale, pas de corbeille


def calendar_end(y, m):
    import calendar
    return calendar.monthrange(y, m)[1]


def core_amount(s):
    return K.amount_from_text(s)


if __name__ == "__main__":
    unittest.main()
