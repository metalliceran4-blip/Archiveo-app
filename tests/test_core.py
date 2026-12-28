# -*- coding: utf-8 -*-
"""Tests automatiques d'Archiveo (sans interface) : lecture des dates, valeurs, clients, numéros, émetteurs, vieux scans,
apprentissage, recherche, quasi-doublons, intercalaires, rappels d'échéance, manifeste de mise à jour.
Lancement : python -m unittest discover -s tests -v   (exécutés aussi par GitHub Actions avant chaque publication)."""
import os
import sys
import json
import types
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from datetime import date, timedelta

_TMP = tempfile.mkdtemp(prefix="archiveo_tests_")
os.environ["ARCHIVEO_DATA"] = _TMP                       # jamais dans les vraies données
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K                                         # noqa: E402


facture="""EDF SA
22-30 avenue de Wagram
75008 PARIS
www.edf.fr

Madame Claire Dupont
12 rue des Lilas
69003 LYON

FACTURE D'ELECTRICITE
Facture n° FA-2025-004512
Date de facture : 12/03/2025
Date d'échéance : 11/04/2025
Période de consommation du 01/02/2025 au 28/02/2025

Consommation 350 kWh          52,10
Abonnement                    18,40
Total HT                      70,50
TVA 20 %                      14,10
Total TTC                     84,60
Net à payer                   84,60 €
EDF SA au capital de 1 000 000 000 euros - RCS Paris 552 081 317
"""
rel="""BANQUE POPULAIRE AUVERGNE RHONE-ALPES
Agence de Lyon Part-Dieu
BP 1234 69003 LYON CEDEX

M. Laurent MARTIN
5 rue Victor Hugo
69002 LYON

RELEVE DE COMPTE COURANT
Du 01/03/2025 au 31/03/2025
N° de compte 12345678901
IBAN FR76 3000 4000 0312 3456 7890 143

Ancien solde au 28/02/2025        1 250,00
05/03 PRELEVEMENT EDF              84,60
12/03 VIREMENT SALAIRE          2 100,00
Nouveau solde au 31/03/2025       3 265,40
Date d'édition : 02/04/2025
"""
paie="""SOCIETE DUPONT SARL
12 rue de la Paix 75002 PARIS
SIRET 123 456 789 00012

BULLETIN DE PAIE
Période : Mars 2025
Nom : MARTIN Laurent  Date de naissance : 14/07/1978
Salaire brut                     2 850,00
Cotisations salariales            -640,20
Net à payer avant impôt sur le revenu   2 209,80
Impôt sur le revenu prélevé à la source     -118,00
Net payé                         2 091,80
Congés payés acquis  25,00
"""
free="""free
Votre facture Freebox
N° de facture : 2025-7788-9912
Facture du 5 avril 2025
Montant à régler avant le 25 avril 2025
Abonnement Freebox Pop         39,99
TOTAL TTC                      39,99 EUR
www.free.fr  Free SAS au capital de 3 440 000 euros
"""
ass="""MAIF
Avis d'échéance
Contrat n° 4587412 M
Date d'effet : 01/01/2026
Prime annuelle TTC : 412,35 euros
À régler avant le 15/01/2026
Lyon, le 3 décembre 2025
"""
lettre="""Mairie de Villeurbanne
Direction de l'urbanisme

Villeurbanne, le 17 septembre 2024

Objet : Autorisation de travaux
Madame, Monsieur,
Veuillez agréer nos salutations.
"""
noisy="""EDF
Facture n° FA-2O25-OO4512
Date de facture : l2/O3/2O25
Total TTC       l23,45 €
"""
francs="""CREDIT LYONNAIS
RELEVE DE COMPTE
Date : 15/03/1999
Nouveau solde  1 234,50 F
"""
browser="""20/12/2026, 10:09                     Espace client - Mes factures
Mes factures
Facture n° 55120
Date de facture : 04/11/2026
Montant à payer 63,20 €
https://client.exemple.fr/factures/55120                                  1/1
"""
imprime="""ENGIE
Facture de gaz naturel
Imprimé le 20/12/2026
Facture du 15/10/2026
Total TTC 120,00 €
"""
telecharge="""Relevé de compte
Du 01/11/2026 au 30/11/2026
Téléchargé le 19/12/2026
Nouveau solde 500,00 €
"""
seule="""TICKET DE CAISSE
Magasin Carrefour
20/12/2026 09:41
Total 23,50 EUR
"""
docA="""SOCIETE ALPHA
Date de saisie : 02/01/2026
Pièce du 03/11/2026
Montant 55,00 €
"""
docB="""SOCIETE ALPHA
Date de saisie : 05/01/2026
Pièce du 17/12/2026
Montant 70,00 €
"""
mut="""MUTUELLE HARMONIE
Attestation de tiers payant
Date de rattachement : 01/01/2024
Édité le 18/12/2026
Assuré : Laurent MARTIN
Période de validité : du 01/01/2026 au 31/12/2026
Attestation établie le 12/01/2026
"""


TODAY = date(2026, 12, 20)


def best_date(text):
    good = [x for x in K.find_dates(text, TODAY) if x["score"] > -2.5]
    return good[0]["iso"] if good else None


class TestDates(unittest.TestCase):
    def test_documents_usuels(self):
        for nom, txt, attendu in (("facture", facture, "2025-03-12"), ("relevé", rel, "2025-03-31"), ("free", free, "2025-04-05"), ("assurance", ass, "2025-12-03"),
                                  ("lettre", lettre, "2024-09-17"), ("ocr bruité", noisy, "2025-03-12"), ("francs", francs, "1999-03-15")):
            with self.subTest(nom):
                self.assertEqual(K.extract_fields(txt)["date"], attendu)

    def test_date_impression_ou_import_ecartee(self):
        for nom, txt, attendu in (("navigateur", browser, "2026-11-04"), ("imprimé", imprime, "2026-10-15"), ("téléchargé", telecharge, "2026-11-30")):
            with self.subTest(nom):
                self.assertEqual(best_date(txt), attendu)

    def test_vieux_scans(self):
        for txt, attendu in (("Lyon, le l2 rnars l998", "1998-03-12"), ("Date : l2/O3/l998", "1998-03-12"), ("Facture du 12,03,1998", "1998-03-12"), ("Fait le 12l03l1998", "1998-03-12"),
                             ("Date de facture : 12 03 1998", "1998-03-12"), ("Paris, le 3 d3cembre 1997", "1997-12-03"), ("Fait à Nice le 2 ao0t 1995", "1995-08-02"),
                             ("Date: 1 2/0 3/19 98", "1998-03-12"), ("Lyon, le 14 avril 1983\nMadame,", "1983-04-14"), ("Date : 12/O3/'98", "1998-03-12")):
            with self.subTest(txt):
                self.assertEqual(best_date(txt), attendu)


class TestMontants(unittest.TestCase):
    CAS = (("Net a payer : 1 234,5O EUR", "1 234,50"), ("NET A PAYER 1.234,56", "1 234,56"), ("TOTAL TTC l 234,56", "1 234,56"), ("Net à payer 55 , 00 €", "55,00"), ("T0TAL TTC 84,6O", "84,60"),
           ("Nouveau solde 1'234,50", "1 234,50"), ("Montant à régler : 55,00 F", "55,00"), ("Net a payer 1234 56 EUR", "1 234,56"), ("Net a payer 84.6", "84,60"),
           ("Total TTC : 84,60 €\nTotal HT 70,50", "84,60"), ("Nct a payer : 55,00", "55,00"), ("Net a payer\n\n1 234,56", "1 234,56"), ("TOTAL A PAYER 1,234.56 EUR", "1 234,56"),
           ("Montant TTC 1 2 3 4,56", "1 234,56"), ("Net a payer 5S,00", "55,00"), ("Total general 12 345,67", "12 345,67"))

    def test_montants_abimes(self):
        for txt, attendu in self.CAS:
            with self.subTest(txt):
                self.assertEqual(K.find_amounts(txt)[0][0], attendu)

    def test_documents(self):
        self.assertEqual(K.extract_fields(facture)["amount"], "84,60")
        self.assertEqual(K.extract_fields(rel)["amount"], "3 265,40")        # « ancien solde » est écarté
        self.assertEqual(K.extract_fields(paie)["amount"], "2 209,80")        # « Net à payer avant impôt » ; « Net payé » reste proposé en alternative
        self.assertIn("2 091,80", [x["value"] for x in K.find_amounts_ex(paie)[:3]])

    ENTETE = "SOCIETE DUPONT SARL\nBULLETIN DE PAIE\nPériode : Mars 2025\nNom : MARTIN Laurent\n"
    BULLETINS = (
        ("colonnes verticales", "Salaire brut\nCotisations salariales\nNet imposable\nNet à payer avant impôt sur le revenu\n2 850,00\n640,20\n2 301,50\n2 209,80\n", "2 209,80"),
        ("intitulés en ligne", "Salaire brut   Net imposable   Net à payer avant impôt\n2 850,00       2 301,50        2 209,80\n", "2 209,80"),
        ("quatre colonnes", "Salaire brut  Net à payer  Heures  Taux\n2 850,00  2 209,80  151,67  18,79\n", "2 209,80"),
        ("avec cumul", "Salaire brut 2 850,00 31 350,00\nNet à payer avant impôt sur le revenu 2 209,80 26 517,60\n", "2 209,80"),
        ("moins de valeurs que d'intitulés", "Période\nSalaire brut\nNet imposable\nNet à payer\n2 301,50\n2 209,80\n", "2 209,80"),
        ("(en euros) intercalé", "Brut\nNet à payer\n(en euros)\n2 850,00\n2 209,80\n", "2 209,80"),
        ("ancien bulletin", "Total brut 2 100,00\nNet imposable 1 700,10\nNET A PAYER\n(en euros)\n1 654,32\n", "1 654,32"),
        ("net à percevoir", "Salaire brut 2 850,00\nNet à percevoir 2 209,80\n", "2 209,80"),
        ("OCR abîmé", "Net a payer avant imp0t sur le revenu 2 209,8O\nSalaire brut 2 850,00\n", "2 209,80"),
    )

    def test_bulletins_de_paie_net_et_non_brut(self):
        for nom, corps, attendu in self.BULLETINS:
            with self.subTest(nom):
                self.assertEqual(K.find_amounts_ex(self.ENTETE + corps)[0]["value"], attendu)

    def test_factures_en_colonnes(self):
        self.assertEqual(K.find_amounts_ex("Total HT\nTVA 20 %\nTotal TTC\n70,50\n14,10\n84,60\n")[0]["value"], "84,60")
        self.assertEqual(K.find_amounts_ex("Total HT   TVA   Total TTC\n70,50   14,10   84,60\n")[0]["value"], "84,60")

    def test_zone_tracee(self):
        self.assertEqual(K.amount_from_text("Net à payer 5S,OO €"), "55,00")
        self.assertEqual(K.amount_from_text("aucun montant"), "")


class TestClientsNumerosEmetteurs(unittest.TestCase):
    def test_clients(self):
        self.assertEqual(K.extract_fields(facture)["client"], "Claire Dupont")
        self.assertEqual(K.extract_fields(rel)["client"], "Laurent MARTIN")
        self.assertEqual(K.extract_fields(paie)["client"], "MARTIN Laurent")
        self.assertEqual(K.find_clients("TICKET DE CAISSE\nMagasin Carrefour\nTotal 23,50 EUR"), [])

    def test_client_connu_abime(self):
        r = K.find_clients("Mme Cl aire DUPONT\n12 rue des Lilas", known_clients=["Claire DUPONT"])
        self.assertEqual(r[0]["value"], "Claire DUPONT")

    def test_numeros_et_emetteurs(self):
        self.assertEqual(K.extract_fields(facture)["number"], "FA-2025-004512")
        self.assertEqual(K.extract_fields(free)["number"], "2025-7788-9912")
        self.assertEqual(K.extract_fields(facture)["issuer"], "EDF SA")
        self.assertEqual(K.extract_fields(free)["issuer"], "Free")


class TestApprentissage(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def _doc(self, titre, issuer, text, **kw):
        cols = dict(title=titre, issuer=issuer, text=text, doc_date="2026-11-02", year="2026", month="11", imported_at="2026-12-20T10:00:00", doc_type="Facture",
                    sha256=hashlib.sha1(text.encode()).hexdigest(), status="classé", stored_path="x", amount="", number="", fields_json="{}")
        cols.update(kw)
        self.db.conn.execute(f"INSERT INTO documents({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))
        self.db.conn.commit()
        return self.db.conn.execute("SELECT MAX(id) FROM documents").fetchone()[0]

    def test_date_libelle_appris_et_refuse(self):
        a = self._doc("A", "Societe Alpha", docA, doc_date="2026-01-02")
        self.db.correct_doc_date(a, "2026-11-03")
        self.db.templates()
        hh, aa = K.hints_for(None, "Societe Alpha"), K.hints_for(None, "Societe Alpha", anti=True)
        r = K.find_dates(docB, TODAY, hints=hh, anti=aa)
        self.assertEqual(r[0]["iso"], "2026-12-17")
        self.assertTrue(r[0]["hint"])

    def test_valeur_et_client_appris(self):
        docA_ = "SOCIETE BETA\nMme Laure ROUX\nPatient : Claire DUPONT\nTotal TTC 120,00 €\nSolde restant dû 100,00 €\n"
        docB_ = "SOCIETE BETA\nMme Julie MARTIN\nPatient : Paul DURAND\nTotal TTC 90,00 €\nSolde restant dû 70,00 €\n"
        a = self._doc("A", "Societe Beta", docA_, amount="120,00", fields_json=json.dumps({"client": "Laure ROUX"}))
        self.db.correct_doc_field(a, "amount", "100,00")
        self.db.correct_doc_field(a, "client", "Claire DUPONT")
        self.db.templates()
        ax = K.find_amounts_ex(docB_, K.hints_for(None, "Societe Beta", "amount"), K.hints_for(None, "Societe Beta", "amount", anti=True))
        self.assertEqual(ax[0]["value"], "70,00")
        cx = K.find_clients(docB_, self.db.known_clients(), K.hints_for(None, "Societe Beta", "client"), None, "Societe Beta")
        self.assertEqual(cx[0]["value"], "Paul DURAND")

    def test_numero_appris(self):
        t1 = "SOCIETE GAMMA\nIdentifiant adhérent : AH-775-2231\nN° de police : PL998877\nPrime 120,00 €\n"
        t2 = "SOCIETE GAMMA\nIdentifiant adhérent : AH-100-9999\nN° de police : PL111222\nPrime 130,00 €\n"
        a = self._doc("G", "Societe Gamma", t1, number="PL998877", doc_type="Assurance")
        self.db.correct_doc_field(a, "number", "AH-775-2231")
        self.db.templates()
        nx = K.find_numbers_ex(t2, K.hints_for(None, "Societe Gamma", "number"), K.hints_for(None, "Societe Gamma", "number", anti=True))
        self.assertEqual(nx[0]["value"], "AH-100-9999")

    def test_alias_emetteur(self):
        a = self._doc("G", "Societe Gamma", "SOCIETE GAMMA\nPrime 120,00 €\n")
        self.db.correct_doc_field(a, "issuer", "Societe Gamma Assurances")
        self.db.templates()
        self.assertEqual(K.ISSUER_ALIAS.get("societe gamma"), "Societe Gamma Assurances")


class TestBaseEtRecherche(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def test_recherche_sans_accents(self):
        self.db.conn.execute("INSERT INTO documents(title,text,sha256,status,imported_at) VALUES ('Facture électricité','Net à payer 84,60 électricité','z','classé','2026-12-20')")
        self.db.conn.commit()
        self.assertTrue(K.FTS_OK)
        self.assertEqual(len(self.db.search("electricite")), 1)
        self.assertEqual(len(self.db.search("inexistant")), 0)

    def test_quasi_doublons(self):
        scan = facture.replace("12/03/2025", "l2/O3/2O25").replace("84,60", "84,6O").replace("Consommation", "Consomrnation")
        suivante = facture.replace("84,60", "91,25").replace("70,50", "76,04").replace("FA-2025-004512", "FA-2025-005231").replace("12/03/2025", "12/04/2025").replace("350 kWh", "390 kWh")
        for i, (t, tx, am) in enumerate((("mars", facture, "84,60"), ("mars (2e scan)", scan, "84,6O"), ("avril", suivante, "91,25"))):
            self.db.conn.execute("INSERT INTO documents(title,issuer,text,imported_at,doc_type,sha256,status,amount,ocr_score) VALUES (?,?,?,?,?,?,?,?,?)",
                                 (t, "EDF SA", tx, f"2026-12-2{i}T10:00:00", "Facture", f"h{i}", "classé", am, 0.9))
        self.db.conn.commit()
        groupes = self.db.near_duplicates()
        self.assertEqual(len(groupes), 1)
        self.assertEqual({d["title"] for d in groupes[0]["docs"]}, {"mars", "mars (2e scan)"})

    def test_rappels_et_calendrier(self):
        t0 = date.today()
        fr = lambda d: d.strftime("%d/%m/%Y")
        tx = f"MAIF\nAvis d'échéance\nÀ régler avant le {fr(t0 + timedelta(days=20))}\nRenouvellement le {fr(t0 + timedelta(days=40))}\nPrime 412,35 €\n"
        self.db.conn.execute("INSERT INTO documents(title,text,sha256,status,imported_at,doc_type) VALUES ('Avis MAIF',?,'m','classé','2026-12-20','Assurance')", (tx,))
        self.db.conn.commit()
        self.assertEqual(self.db.detect_reminders_all(), 2)
        self.assertEqual(self.db.detect_reminders_all(), 0)                      # pas de doublon
        ics = Path(_TMP) / "e.ics"
        self.assertEqual(self.db.export_ics(str(ics)), 2)
        self.assertIn("BEGIN:VALARM", ics.read_text(encoding="utf-8"))


class TestImages(unittest.TestCase):
    def test_intercalaire(self):
        from PIL import Image
        sep = K.make_separator_image()
        self.assertTrue(K.is_separator(sep))
        self.assertTrue(K.is_separator(sep.rotate(1.2, fillcolor=255)))
        self.assertFalse(K.is_separator(Image.new("L", (1240, 1754), 255)))
        self.assertFalse(K.is_separator(Image.new("L", (1240, 1754), 0)))


class TestMiseAJour(unittest.TestCase):
    def test_manifeste(self):
        d = Path(tempfile.mkdtemp(prefix="maj_"))
        z = d / "Archiveo_99.0.zip"
        z.write_bytes(b"PK-test")
        (d / "update.json").write_text(json.dumps({"version": "99.0", "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "fichier": z.name, "notes": "Essai", "date": "2030-01-01"}), encoding="utf-8")
        info = K.check_update(str(d / "update.json"))
        self.assertTrue(info["available"])
        self.assertEqual(info["version"], "99.0")
        (d / "update.json").write_text(json.dumps({"version": "0.1", "sha256": "ab", "fichier": z.name}), encoding="utf-8")
        self.assertFalse(K.check_update(str(d / "update.json"))["available"])

    def test_script_de_mise_a_jour(self):
        s = K.build_update_script("C:\\App", "C:\\New", "C:\\Bak", "99.0", "C:\\log.txt")
        self.assertIn('/XD "%APP%\\Data"', s)                       # Data exclu A LA RACINE seulement
        self.assertNotIn("/XD Data", s)                              # sinon tout sous-dossier « data » des bibliotheques serait ignore
        self.assertIn('rmdir /s /q "%NEW%"', s)
        self.assertIn("goto rollback", s)
        sp = K.build_update_script("C:\\App", "C:\\New", "C:\\Bak", "99.0", "C:\\log.txt", pid=4321, journal="C:\\j.txt", marker="C:\\r.txt")
        self.assertIn('tasklist /FI "PID eq 4321" /FO LIST > "%TMPW%"', sp)       # attente par PID exact, liste ecrite dans un fichier
        self.assertIn('findstr /R /C:"PID *: *4321$" "%TMPW%"', sp)            # « PID: » ou « PID : » (Windows en francais), pas de faux positif sur la memoire
        self.assertNotIn("|", sp)                                              # aucun tube : « tasklist | find » se bloquait sans console
        self.assertNotIn("timeout /t", sp)                                     # « timeout » refuse de tourner sans console : pause par ping
        self.assertIn("ping -n 2 127.0.0.1", sp)
        self.assertIn("taskkill /F /PID 4321", sp)                             # arret force si Archiveo ne se ferme pas
        self.assertIn("/R:3 /W:2", sp)                                         # fichiers verrouilles : nouvelles tentatives
        self.assertIn('>"%MARK%" echo ok', sp)
        self.assertIn('call :jlog', sp)
        self.assertTrue(all(ord(ch) < 128 for ch in sp.replace("C:\\", "")), "script .bat : ASCII seulement")
        retour = K.build_update_script("a", "b", "c", "1", "l", purge_new=False, action="Retour")
        self.assertNotIn('rmdir /s /q "%NEW%"', retour)              # la sauvegarde restauree est conservee

    def test_diagnostic_des_mises_a_jour(self):
        url = "https://github.com/dupont/Archiveo-app/releases/latest/download/update.json"
        api = "https://api.github.com/repos/dupont/Archiveo-app"
        def scenario(reponses):
            old = K._http_json
            K._http_json = lambda u, timeout=15: reponses.get(u, (404, None))
            try:
                return " | ".join(K.diagnose_update(url))
            finally:
                K._http_json = old
        self.assertIn("introuvable ou PRIVÉ", scenario({}))
        self.assertIn("PLUS ANCIENNE", scenario({api: (200, {"private": False}), url: (200, {"version": "0.1", "date": "2020-01-01"})}))      # en ligne plus ancien que l'installe
        self.assertIn("introuvable à l'adresse de mise à jour", scenario({api: (200, {"private": False})}))
        flag = lambda tag: {api + "/releases?per_page=5": (200, [{"tag_name": "v13.8", "assets": []}, {"tag_name": "v13.2", "assets": []}]), api + "/releases/latest": (200, {"tag_name": tag})}
        self.assertIn("marque « Latest » la release v13.2 alors que v13.8 existe", scenario(dict(flag("v13.2"), **{api: (200, {"private": False})})))
        wf = api + "/actions/workflows/release.yml/runs?per_page=1"
        base_ok = {api: (200, {"private": False}), api + "/releases?per_page=5": (200, [])}
        self.assertIn("ABSENT du dépôt", scenario(dict(base_ok, **{wf: (404, None)})))
        self.assertIn("JAMAIS démarré", scenario(dict(base_ok, **{wf: (200, {"workflow_runs": []})})))
        run = {"id": 5, "status": "completed", "conclusion": "failure", "html_url": "https://x/run/5"}
        jobs = {"jobs": [{"name": "detecter", "conclusion": "success", "steps": []}, {"name": "publier", "conclusion": "failure", "steps": [{"name": "Compilation (PyInstaller)", "conclusion": "failure"}]}]}
        r_ = scenario(dict(base_ok, **{wf: (200, {"workflow_runs": [run]}), api + "/actions/runs/5/jobs": (200, jobs)}))
        self.assertIn("ÉCHOUÉ", r_)
        self.assertIn("étape en échec : Compilation (PyInstaller)", r_)
        run_ok = dict(run, conclusion="success")
        jobs_skip = {"jobs": [{"name": "detecter", "conclusion": "success", "steps": []}, {"name": "publier", "conclusion": "skipped", "steps": []}]}
        self.assertIn("IGNORÉE", scenario(dict(base_ok, **{wf: (200, {"workflow_runs": [run_ok]}), api + "/actions/runs/5/jobs": (200, jobs_skip)})))
        self.assertIn("PRIVÉ", scenario({api: (200, {"private": True}), api + "/releases?per_page=5": (200, []), api + "/actions/runs?per_page=1": (200, {"workflow_runs": []})}))
        enc = {api: (200, {"private": False}), api + "/releases?per_page=5": (200, []), wf: (200, {"workflow_runs": [{"id": 9, "status": "in_progress", "html_url": "https://x/run"}]})}
        self.assertIn("en cours", scenario(enc))
        enc[wf] = (200, {"workflow_runs": [{"id": 9, "status": "completed", "conclusion": "failure", "html_url": "https://x/run"}]})
        r = scenario(enc)
        self.assertIn("Aucune release publiée", r)
        self.assertIn("ÉCHOUÉ", r)
        sans_json = dict(enc, **{api + "/releases?per_page=5": (200, [{"tag_name": "v12.12", "draft": False, "prerelease": False, "assets": [{"name": "Archiveo_Setup_12.12.exe"}]}])})
        self.assertIn("n'a pas de fichier update.json", scenario(sans_json))
        ok = dict(enc, **{api + "/releases?per_page=5": (200, [{"tag_name": "v12.12", "draft": False, "prerelease": False, "assets": [{"name": "update.json"}]}])})
        self.assertIn("contient update.json", scenario(ok))
        old = K._http_json
        K._http_json = lambda u, timeout=15: (0, "pas de réseau")
        try:
            self.assertIn("injoignable", " ".join(K.diagnose_update(url)))
            self.assertIn("hors GitHub", " ".join(K.diagnose_update("https://monsite.fr/update.json")))
        finally:
            K._http_json = old

    def test_lancement_du_script_sans_fenetre(self):
        lance = {}
        class FauxPopen:
            def __init__(self, cmd, **kw):
                lance.update(kw); lance["cmd"] = cmd
                if kw["creationflags"] & 0x01000000:
                    raise OSError("sortie du job refusee")
        old = K.subprocess.Popen
        K.subprocess.Popen = FauxPopen
        try:
            K.spawn_update_script("C:\\x.bat")
        finally:
            K.subprocess.Popen = old
        self.assertTrue(lance["creationflags"] & 0x08000000)                   # CREATE_NO_WINDOW : aucune fenetre noire
        self.assertFalse(lance["creationflags"] & 0x00000008)                  # plus de DETACHED_PROCESS (une fenetre par commande, entree invalide)
        self.assertFalse(lance["creationflags"] & 0x01000000)                  # repli sans CREATE_BREAKAWAY_FROM_JOB quand Windows le refuse
        self.assertIs(lance["stdin"], K.subprocess.DEVNULL)

    def test_resultat_de_mise_a_jour_et_precontroles(self):
        jour, mark = K.update_paths()
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text("ok\n99.0\n")
        self.assertEqual(K.read_update_result(), ("ok", "99.0"))
        self.assertFalse(mark.exists())                                        # consomme
        mark.write_text("echec\nFichiers verrouilles\n")
        self.assertEqual(K.read_update_result(), ("echec", "Fichiers verrouilles"))
        self.assertIsNone(K.read_update_result())
        old = K.APP
        try:
            K.APP = Path(_TMP) / "dossier_inexistant" / "sous"
            with self.assertRaises(RuntimeError) as e:
                K.check_install_writable()
            self.assertIn("n'est pas modifiable", str(e.exception))
            K.APP = Path(_TMP)
            K.check_install_writable()
        finally:
            K.APP = old

    def test_la_plus_haute_version_parmi_toutes_les_sources(self):
        base = "https://github.com/dupont/Archiveo-app/releases"
        def manifeste(v):
            return json.dumps({"version": v, "sha256": "ab" * 32, "url": f"{base}/download/v{v}/Archiveo_{v}.zip", "date": "2026-12-26"}).encode()
        def essai(sources, api=(403, None)):
            old_r, old_h = K._read_bytes, K._http_json
            def lire(src, timeout=20):
                if src in sources:
                    return sources[src]
                raise OSError("404")
            K._read_bytes, K._http_json = lire, (lambda u, timeout=15: api)
            try:
                return K.check_update(f"{base}/latest/download/update.json")
            finally:
                K._read_bytes, K._http_json = old_r, old_h
        latest, perm = f"{base}/latest/download/update.json", f"{base}/download/maj/update.json"
        # « latest » reste sur 13.2 mais la release permanente « maj » annonce 13.11 : on prend 13.11
        info = essai({latest: manifeste("13.2"), perm: manifeste("13.11")})
        self.assertEqual(info["version"], "13.11")
        self.assertTrue(info["zip"].endswith("Archiveo_13.11.zip"))
        # « maj » absente : la liste des releases (API) donne 13.10 alors que « latest » dit 13.2
        rel = {"tag_name": "v13.10", "draft": False, "prerelease": False, "assets": [{"name": "update.json", "browser_download_url": f"{base}/download/v13.10/update.json"}]}
        info = essai({latest: manifeste("13.2"), f"{base}/download/v13.10/update.json": manifeste("13.10")}, api=(200, [rel]))
        self.assertEqual(info["version"], "13.10")
        # seule l'adresse « latest » repond (API et « maj » indisponibles) : on l'utilise
        self.assertEqual(essai({latest: manifeste("13.2")})["version"], "13.2")
        with self.assertRaises(OSError):
            essai({})                                                   # rien ne repond : erreur claire
        self.assertEqual(K.manifest_candidates("D:\\Partage\\update.json"), ["D:\\Partage\\update.json"])

    def test_choix_de_la_plus_haute_version(self):
        url = "https://github.com/dupont/Archiveo-app/releases/latest/download/update.json"
        def rel(tag, **kw):
            return dict({"tag_name": tag, "draft": False, "prerelease": False, "assets": [{"name": "update.json", "browser_download_url": f"https://github.com/dupont/Archiveo-app/releases/download/{tag}/update.json"}]}, **kw)
        def avec(reponse):
            old = K._http_json
            K._http_json = lambda u, timeout=15: reponse
            try:
                return K.resolve_manifest_url(url)
            finally:
                K._http_json = old
        # « Latest » reste sur v13.2 alors que v13.8 existe : on prend v13.8 (13.10 > 13.9 : comparaison numerique, pas alphabetique)
        got = avec((200, [rel("v13.2"), rel("v13.10"), rel("v13.9"), rel("v14.0", prerelease=True), rel("v13.99", draft=True), dict(rel("v13.11"), assets=[])]))
        self.assertTrue(got.endswith("/v13.10/update.json"), got)
        self.assertEqual(avec((403, None)), url)                       # limite de l'API : repli sur l'adresse « latest »
        self.assertEqual(avec((200, [])), url)
        self.assertEqual(K.resolve_manifest_url("D:\\Partage\\update.json"), "D:\\Partage\\update.json")   # adresse non GitHub : inchangee

    def test_adresse_du_depot_acceptee(self):
        attendu = "https://github.com/dupont/Archiveo/releases/latest/download/update.json"
        for saisie in ("https://github.com/dupont/Archiveo", "github.com/dupont/Archiveo.git", "dupont/Archiveo", "https://github.com/dupont/Archiveo/releases", attendu):
            with self.subTest(saisie):
                self.assertEqual(K.normalize_update_url(saisie), attendu)
        for inchangee in ("D:\\Partage\\update.json", "https://monsite.fr/a/update.json", ""):
            self.assertEqual(K.normalize_update_url(inchangee), inchangee)

    def test_adresse_github_par_defaut(self):
        f = Path(K.resource_path("assets/update_url.txt"))
        existait = f.exists()
        ancien = f.read_text(encoding="utf-8") if existait else None
        try:
            f.write_text("https://github.com/exemple/archiveo/releases/latest/download/update.json\n", encoding="utf-8")
            self.assertEqual(K.default_update_url(), "https://github.com/exemple/archiveo/releases/latest/download/update.json")
            f.write_text("http://pas-https.example/update.json", encoding="utf-8")
            self.assertEqual(K.default_update_url(), "")                         # https obligatoire
        finally:
            if existait: f.write_text(ancien, encoding="utf-8")
            else: f.unlink(missing_ok=True)




XML_FX = b"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
<rsm:ExchangedDocument><ram:ID>FA-2026-0042</ram:ID><ram:IssueDateTime><udt:DateTimeString format="102">20261110</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction><ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Plomberie Durand SARL</ram:Name></ram:SellerTradeParty><ram:BuyerTradeParty><ram:Name>Claire Dupont</ram:Name></ram:BuyerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode><ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:GrandTotalAmount>420.00</ram:GrandTotalAmount><ram:DuePayableAmount>1234.5</ram:DuePayableAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>"""


class TestVersion13(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def _doc(self, title, issuer, dtype, amount, dd, text="", number="", client=""):
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,amount,doc_date,text,sha256,status,imported_at,number,fields_json) VALUES (?,?,?,?,?,?,?,'classé','2026-12-01T10:00:00',?,?)",
                             (title, issuer, dtype, amount, dd, text, title + dd, number, json.dumps({"client": client})))
        self.db.conn.commit()

    def test_facturx_xml(self):
        r = K.parse_facturx_xml(XML_FX)
        self.assertEqual((r["number"], r["date"], r["issuer"], r["client"], r["amount"]), ("FA-2026-0042", "2026-11-10", "Plomberie Durand SARL", "Claire Dupont", "1 234,50"))
        self.assertEqual(K.parse_facturx_xml(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>'), {})
        self.assertEqual(K.parse_facturx_xml(b"<a/>"), {})
        self.assertEqual(K.parse_facturx_xml(b"<a"), {})

    def test_facturx_dans_un_pdf(self):
        class Doc:
            def embfile_names(self): return ["logo.xml", "factur-x.xml"]
            def embfile_get(self, n): return XML_FX if n == "factur-x.xml" else b"<a/>"
            def close(self): pass
        old = K.fitz
        K.fitz = types.SimpleNamespace(open=lambda p: Doc())
        try:
            self.assertEqual(K.facturx_fields("x.pdf")["amount"], "1 234,50")
        finally:
            K.fitz = old

    def test_total_des_valeurs(self):
        self.assertEqual(K.sum_amounts([{"amount": "84,60"}, {"amount": "1 234,50"}, {"amount": ""}]), (1319.1, 2))
        self.assertEqual(K.fmt_eur(1234.5), "1 234,50")

    def test_fiabilite(self):
        self._doc("Facture EDF", "EDF SA", "Facture", "84,60", "2025-03-12", facture, number="FA-2025-004512", client="Claire Dupont")
        self._doc("Valeur erronée", "EDF SA", "Facture", "999,99", "2025-03-12", facture)
        rep = self.db.reliability_report()
        self.assertEqual(rep["docs"], 2)
        self.assertEqual(rep["fields"]["amount"]["n"], 2)
        self.assertEqual(rep["fields"]["amount"]["ok"], 1)
        self.assertEqual([x["field"] for x in rep["details"]], ["amount"])
        csv_ = K.reliability_csv(rep, Path(_TMP) / "fiab.csv")
        self.assertIn("999,99", Path(csv_).read_text(encoding="utf-8-sig"))

    def test_alertes(self):
        today = date(2026, 12, 24)
        for mo, am in ((6, "82,10"), (7, "85,40"), (8, "79,90"), (9, "88,00"), (10, "84,20"), (11, "131,50")):
            self._doc(f"EDF {mo}", "EDF", "Facture", am, f"2026-{mo:02d}-12")
        for mo in (7, 8, 9, 10, 11):
            self._doc(f"Paie {mo}", "Dupont SARL", "Fiche de paie", "2 209,80", f"2026-{mo:02d}-30")
        al = self.db.smart_alerts(today=today)
        genres = {(a["kind"], a["title"].split(" (")[0]) for a in al}
        self.assertIn(("Montant inhabituel", "EDF"), genres)
        self.assertIn(("Document manquant", "EDF"), genres)
        self.assertNotIn(("Document manquant", "Dupont SARL"), genres)             # fiche de paie : le 30 du mois, pas encore en retard le 24
        self.assertEqual(len(self.db.smart_alerts(today=today, ignored={a["key"] for a in al})), 0)
        self.assertIn(("Document manquant", "Dupont SARL"), {(a["kind"], a["title"].split(" (")[0]) for a in self.db.smart_alerts(today=date(2026, 12, 31))})


class TestDoublons(unittest.TestCase):
    """13.2 : doublons a quatre niveaux (fichier, contenu, cle metier, texte), gardes-fous (numeros et montants contradictoires)."""
    LONG = " Détail de consommation électrique et conditions générales de vente" * 6

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.base = facture + "\n" + self.LONG
        self.scan = self.base.replace("12/03/2025", "l2/O3/2O25").replace("84,60", "84,6O").replace("Consommation", "Consomrnation").replace("électrique", "electrlque")
        self.avril = self.base.replace("84,60", "91,25").replace("70,50", "76,04").replace("FA-2025-004512", "FA-2025-005231").replace("12/03/2025", "12/04/2025").replace("350 kWh", "390 kWh")

    def doc(self, text, **kw):
        return dict(sha256=kw.get("sha", ""), text=text, issuer="EDF SA", number=kw.get("number", "FA-2025-004512"), amount=kw.get("amount", "84,60"), doc_date=kw.get("date", "2025-03-12"),
                    pages=1, fp_text=K.text_fingerprint(text), fp_page="")

    def test_niveaux(self):
        v = K.pair_verdict
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="a"))[0], "identique")                          # meme fichier
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.base, sha="b"))[0], "identique")                          # meme texte, fichier different
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b"))[0], "tres_probable")                      # rescan : meme numero, texte voisin
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b", amount="84,6O"))[0], "tres_probable")      # un chiffre mal lu
        self.assertIsNone(v(self.doc(self.base, sha="a"), self.doc(self.avril, sha="b", number="FA-2025-005231", amount="91,25", date="2025-04-12")))   # facture du mois suivant
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc("autre " * 80, sha="b", amount="500,00"))[0], "possible")      # meme numero, montants differents
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b", number="FA-2O25-0O4512"))[0], "tres_probable")   # numero abime par l'OCR

    def test_mise_en_page(self):
        h = "0110" * 64
        a = dict(sha256="x", text="", issuer="", number="", amount="", doc_date="", pages=2, fp_text="", fp_page=h)
        b = dict(a, sha256="y", fp_page=h[:250] + "101010")
        self.assertEqual(K.pair_verdict(a, b)[0], "possible")                                  # images sans texte : jamais plus que « possible »
        self.assertIsNone(K.pair_verdict(a, dict(b, fp_page="1" * 256)))

    def _ins(self, title, text, sha, number="FA-2025-004512", amount="84,60", date="2025-03-12", ocr=0.95, imported="2026-12-01T10:00:00"):
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,number,amount,doc_date,text,sha256,status,imported_at,ocr_score,pages,stored_path) VALUES (?,?,?,?,?,?,?,?,'classé',?,?,1,'')",
                             (title, "EDF SA", "Facture", number, amount, date, text, sha, imported, ocr))
        self.db.conn.commit()

    def test_groupes_et_import(self):
        self._ins("Original", self.base, "s1")
        self._ins("Retéléchargée", self.base, "s2", imported="2026-12-05T10:00:00")
        self._ins("Rescan", self.scan, "s3", ocr=0.8, imported="2026-12-06T10:00:00")
        self._ins("Avril", self.avril, "s4", number="FA-2025-005231", amount="91,25", date="2025-04-12")
        self.assertEqual(self.db.ensure_fingerprints(), 4)
        self.assertEqual(self.db.ensure_fingerprints(), 0)
        gs_ = self.db.duplicate_groups()
        self.assertEqual(len(gs_), 1)
        self.assertEqual({d["title"] for d in gs_[0]["docs"]}, {"Original", "Retéléchargée", "Rescan"})
        self.assertEqual(gs_[0]["docs"][0]["title"], "Original")                                 # le meilleur scan (OCR 0,95, le plus ancien) en premier
        probe = dict(sha256="nouveau", text=self.scan, issuer="EDF SA", number="FA-2025-004512", amount="84,60", date="2025-03-12", pages=1, doc_type="Facture")
        self.assertEqual(self.db.find_existing(probe)["level"], "identique")                      # texte deja archive tel quel
        mai = self.base.replace("84,60", "95,00").replace("70,50", "79,17").replace("FA-2025-004512", "FA-2025-009999").replace("12/03/2025", "12/05/2025").replace("350 kWh", "410 kWh")
        self.assertIsNone(self.db.find_existing(dict(probe, text=mai, number="FA-2025-009999", amount="95,00", date="2025-05-12")))
        self.assertEqual(self.db.find_existing(dict(probe, sha256="s1"))["level"], "identique")   # meme fichier

    def test_empreinte_du_contenu(self):
        self.assertEqual(K.text_fingerprint(self.base), K.text_fingerprint(self.base.upper().replace(" ", "\n")))     # insensible a la casse, aux espaces et aux accents
        self.assertEqual(K.text_fingerprint("trop court"), "")


class TestRangementParAnnee(unittest.TestCase):
    """13.5 : classement par date uniquement (Rangement / Annee) et migration de la bibliotheque existante."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        shutil.rmtree(K.DIRS["lib"], ignore_errors=True); shutil.rmtree(K.DIRS["orig"], ignore_errors=True)
        self.db = K.Database()

    def _doc(self, rel, category, year, month="", issuer="EDF", with_orig=True, status="classé"):
        p = K.DIRS["lib"] / rel
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF-1.4 " + rel.encode())
        orig = ""
        if with_orig:
            o = K.orig_dest(p); o.parent.mkdir(parents=True, exist_ok=True); o.write_bytes(b"orig"); orig = str(o)
        self.db.conn.execute("INSERT INTO documents(title,issuer,category,year,month,stored_path,original_path,status,sha256,imported_at) VALUES (?,?,?,?,?,?,?,?,?,'2026-12-01')",
                             (p.stem, issuer, category, year, month, str(p), orig, status, rel))
        self.db.conn.commit()
        return p

    def test_destination_par_annee(self):
        d = K.build_destination("Factures", "2025", "03", "a.pdf", "EDF", "cat/emetteur/annee/mois")      # ancien paramètre ignoré
        self.assertEqual(d.parent, K.DIRS["lib"] / "Factures" / "2025")
        self.assertEqual(K.build_destination("Factures", "", "", "b.pdf").parent.name, "Sans date")
        self.assertEqual(list(K.LAYOUTS), ["cat/annee"])

    def test_migration_et_annulation(self):
        a = self._doc("Factures/2025/03 - Mars/facture1.pdf", "Factures", "2025", "03")
        b = self._doc("Factures/EDF/2024/facture2.pdf", "Factures", "2024")
        c_ = self._doc("Factures/BUREAU 2000/facture3.pdf", "Factures", "")                  # sans date
        ok = self._doc("Factures/2023/facture4.pdf", "Factures", "2023")                       # deja bien range
        att = self._doc("_En attente/Sans date/x.pdf", "_En attente", "", status="en attente")   # non classe : intact
        n = self.db.misplaced_count(); self.assertEqual(n, 3)
        r = self.db.reorganize_by_year()
        self.assertEqual((r["moved"], r["already"], r["errors"]), (3, 1, 0))
        rows = {x["title"]: x for x in self.db.conn.execute("SELECT * FROM documents")}
        self.assertEqual(Path(rows["facture1"]["stored_path"]), K.DIRS["lib"] / "Factures" / "2025" / "facture1.pdf")
        self.assertEqual(Path(rows["facture2"]["stored_path"]).parent.name, "2024")
        self.assertEqual(Path(rows["facture3"]["stored_path"]).parent.name, "Sans date")
        self.assertTrue(Path(rows["facture1"]["original_path"]).exists())                        # l'original suit
        self.assertEqual(Path(rows["facture1"]["original_path"]), K.orig_dest(rows["facture1"]["stored_path"]))
        self.assertTrue(att.exists())
        self.assertFalse((K.DIRS["lib"] / "Factures" / "EDF").exists())                         # dossiers emetteur et mois vides supprimes
        self.assertFalse((K.DIRS["lib"] / "Factures" / "2025" / "03 - Mars").exists())
        self.assertFalse((K.DIRS["lib"] / "Factures" / "BUREAU 2000").exists())
        self.assertEqual(self.db.misplaced_count(), 0)
        self.assertEqual(self.db.reorganize_by_year()["moved"], 0)                              # 2e passage : rien a faire
        self.assertTrue(Path(r["journal"]).exists())
        u = self.db.undo_reorganization(r["journal"])                                           # retour a l'etat initial
        self.assertEqual((u["restored"], u["errors"]), (3, 0))
        self.assertTrue(a.exists() and b.exists() and c_.exists() and ok.exists())

    def test_collision_de_noms(self):
        self._doc("Factures/2025/03 - Mars/f.pdf", "Factures", "2025", "03")
        self._doc("Factures/2025/04 - Avril/f.pdf", "Factures", "2025", "04")
        r = self.db.reorganize_by_year()
        names = sorted(p.name for p in (K.DIRS["lib"] / "Factures" / "2025").iterdir())
        self.assertEqual(len(names), 2)
        self.assertEqual(r["moved"], 2)

    def test_changement_de_date_deplace_le_fichier(self):
        p = self._doc("Factures/2025/facture.pdf", "Factures", "2025")
        self.db.conn.execute("UPDATE documents SET year='2021' WHERE stored_path=?", (str(p),)); self.db.conn.commit()
        self.assertEqual(self.db.relocate_documents()["moved"], 1)
        self.assertTrue((K.DIRS["lib"] / "Factures" / "2021" / "facture.pdf").exists())


class TestPaieParDestinataire(unittest.TestCase):
    """13.7 : fiches de paie rangees par destinataire puis annee ; les autres documents par annee."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        shutil.rmtree(K.DIRS["lib"], ignore_errors=True); shutil.rmtree(K.DIRS["orig"], ignore_errors=True)
        self.db = K.Database()

    def _doc(self, rel, doc_type, client, year, category="Fiches de paie", text=""):
        p = K.DIRS["lib"] / rel
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF " + rel.encode())
        fj = json.dumps({"client": client} if client else {})
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,category,year,stored_path,original_path,fields_json,text,status,sha256,imported_at) VALUES (?,?,?,?,?,?,'',?,?,'classé',?,'2026-12-01')",
                             (p.stem, "ACME", doc_type, category, year, str(p), fj, text, rel))
        self.db.conn.commit()
        return p

    def test_destination(self):
        d = K.build_destination("Fiches de paie", "2025", "03", "f.pdf", "ACME", doc_type="Fiche de paie", client="Mme Claire DUPONT")
        self.assertEqual(d.parent, K.DIRS["lib"] / "Fiches de paie" / "Claire DUPONT" / "2025")
        self.assertEqual(K.build_destination("Fiches de paie", "2025", "03", "g.pdf", doc_type="Bulletin de salaire", client="").parent.parent.name, "Sans destinataire")
        self.assertEqual(K.build_destination("Factures", "2025", "03", "h.pdf", doc_type="Facture", client="Claire DUPONT").parent, K.DIRS["lib"] / "Factures" / "2025")
        self.assertTrue(K.is_payslip("Fiche de paie") and K.is_payslip("bulletin de paie") and not K.is_payslip("Facture"))

    def test_variantes_du_meme_nom(self):
        self.assertEqual(K.person_key("Claire DUPONT"), K.person_key("DUPONT Claire"))
        self.assertEqual(K.person_key("Mme Claire Dupont"), K.person_key("claire dupont"))
        self.assertNotEqual(K.person_key("Claire DUPONT"), K.person_key("Paul DUPONT"))

    def test_migration_des_fiches_de_paie(self):
        a = self._doc("Fiches de paie/2025/03 - Mars/paie1.pdf", "Fiche de paie", "Claire DUPONT", "2025")
        b = self._doc("Fiches de paie/ACME/2025/paie2.pdf", "Fiche de paie", "DUPONT Claire", "2025")
        c_ = self._doc("Fiches de paie/2024/paie3.pdf", "Fiche de paie", "Paul DUPONT", "2024")
        d = self._doc("Fiches de paie/2023/paie4.pdf", "Fiche de paie", "", "2023")                  # destinataire illisible
        e = self._doc("Factures/2025/facture.pdf", "Facture", "Claire DUPONT", "2025", category="Factures")
        r = self.db.reorganize_by_year()
        self.assertEqual(r["errors"], 0)
        rows = {x["title"]: Path(x["stored_path"]) for x in self.db.conn.execute("SELECT * FROM documents")}
        lib = K.DIRS["lib"] / "Fiches de paie"
        self.assertEqual(rows["paie1"].parent.parent, rows["paie2"].parent.parent)                    # « Claire DUPONT » = « DUPONT Claire » : un seul dossier
        self.assertEqual(rows["paie1"].parent.name, "2025")
        self.assertEqual(rows["paie3"].parent, lib / "Paul DUPONT" / "2024")
        self.assertEqual(rows["paie4"].parent, lib / "Sans destinataire" / "2023")
        self.assertEqual(rows["facture"], K.DIRS["lib"] / "Factures" / "2025" / "facture.pdf")        # les autres documents : par annee seulement
        self.assertEqual(self.db.misplaced_count(), 0)
        self.assertEqual(self.db.reorganize_by_year()["moved"], 0)
        u = self.db.undo_reorganization(r["journal"])
        self.assertEqual(u["errors"], 0)
        self.assertTrue(a.exists() and b.exists() and c_.exists() and d.exists() and e.exists())

    def test_fusion_des_graphies_d_un_destinataire(self):
        a = self._doc("Fiches de paie/Clair DUPONT/2025/p1.pdf", "Fiche de paie", "Clair DUPONT", "2025")                # faute de lecture
        b = self._doc("Fiches de paie/DUPONT Claire/2024/p2.pdf", "Fiche de paie", "DUPONT Claire", "2024")              # ordre inverse
        c_ = self._doc("Fiches de paie/Claire DUPONT/2025/p3.pdf", "Fiche de paie", "Claire DUPONT", "2025")
        d = self._doc("Fiches de paie/Claire DUPONT/2023/p4.pdf", "Fiche de paie", "Claire DUPONT", "2023")
        e = self._doc("Fiches de paie/Paul DUPONT/2025/p5.pdf", "Fiche de paie", "Paul DUPONT", "2025")                 # autre personne
        f = self._doc("Fiches de paie/Pauline DUPONT/2025/p6.pdf", "Fiche de paie", "Pauline DUPONT", "2025")           # autre personne
        sug = self.db.client_suggestions()
        self.assertEqual(len(sug), 1)                                                                                      # Paul / Pauline ne sont pas regroupes
        self.assertEqual({n for n, _ in sug[0]["names"]}, {"Clair DUPONT", "DUPONT Claire", "Claire DUPONT"})
        self.assertEqual(sug[0]["canonical"], "Claire DUPONT")                                                              # la graphie la plus frequente
        self.assertTrue(K._similar_person("marie martin", "maria martin") and not K._similar_person("paul dupont", "pauline dupont"))
        res = self.db.rename_client(["Clair DUPONT", "DUPONT Claire"], "Claire DUPONT")
        self.assertEqual((res["docs"], res["errors"]), (4, 0))
        rows = {x["title"]: x for x in self.db.conn.execute("SELECT * FROM documents")}
        for titre, annee in (("p1", "2025"), ("p2", "2024"), ("p3", "2025"), ("p4", "2023")):
            self.assertEqual(Path(rows[titre]["stored_path"]).parent, K.DIRS["lib"] / "Fiches de paie" / "Claire DUPONT" / annee)
            self.assertEqual(json.loads(rows[titre]["fields_json"])["client"], "Claire DUPONT")
        self.assertFalse((K.DIRS["lib"] / "Fiches de paie" / "Clair DUPONT").exists())                                      # anciens dossiers vides supprimes
        self.assertFalse((K.DIRS["lib"] / "Fiches de paie" / "DUPONT Claire").exists())
        self.assertEqual(Path(rows["p5"]["stored_path"]).parent.parent.name, "Paul DUPONT")
        self.assertEqual(self.db.canonical_client("Clair DUPONT"), "Claire DUPONT")                                         # memorise pour les prochains documents
        self.assertEqual(self.db.canonical_client("DUPONT claire"), "Claire DUPONT")
        self.assertEqual(self.db.canonical_client("Paul Martin"), "Paul Martin")
        for p in (a, b, c_, d, e, f):                                                                                       # aucun fichier perdu : tous retrouves a leur nouvel emplacement
            self.assertEqual(sum(1 for x in K.DIRS["lib"].rglob(p.name) if x.is_file()), 1)

    def test_graphie_imposee_par_l_utilisateur(self):
        self._doc("Fiches de paie/DUPONT Claire/2025/p1.pdf", "Fiche de paie", "DUPONT Claire", "2025")
        self.db.rename_client(["DUPONT Claire"], "Claire Dupont")                                                           # le dossier prend l'orthographe choisie
        p = Path(self.db.conn.execute("SELECT stored_path FROM documents").fetchone()[0])
        self.assertEqual(p.parent.parent.name, "Claire Dupont")

    def test_destinataire_lu_dans_le_texte(self):
        txt = "BULLETIN DE PAIE\nMois de mars 2025\nMadame Claire DUPONT\n12 rue des Lilas\n75010 PARIS\nNet à payer 2 100,00 €\n" * 2
        p = self._doc("Fiches de paie/2025/paie5.pdf", "Fiche de paie", "", "2025", text=txt)
        r = self.db.reorganize_by_year()
        row = self.db.conn.execute("SELECT stored_path, fields_json FROM documents").fetchone()
        client = json.loads(row["fields_json"]).get("client", "")
        if client:                                                                                    # lu : le dossier porte son nom et le client est enregistre
            self.assertEqual(r["clients_lus"], 1)
            self.assertEqual(Path(row["stored_path"]).parent.parent.name, K.safe_name(client, 40))
        else:
            self.assertEqual(Path(row["stored_path"]).parent.parent.name, "Sans destinataire")


class _FakePage:
    """Page PDF minimale (mots + dimensions) : l'apprentissage de position ne depend que de page.get_text('words') et page.rect."""
    def __init__(self, rows):
        self.rect = types.SimpleNamespace(x0=0.0, y0=0.0, x1=600.0, y1=800.0)
        self.words = []
        for y, cells in rows:
            for x, txt in cells:
                self.words.append((float(x), float(y), float(x) + 6.0 * len(txt), float(y) + 10.0, txt, 0, 0, 0))

    def get_text(self, mode="text", **kw):
        return self.words if mode == "words" else " ".join(w[4] for w in self.words)


class _FakeDoc(list):
    def close(self):
        pass


def _bulletin(net, y_net=700, brut="2 800,00", imposable="2 300,00"):
    """Fiche de paie fictive : le net a payer est dans un tableau (libelle a gauche, montants a droite, colonne du cumul apres)."""
    return _FakeDoc([_FakePage([
        (40, [(50, "BULLETIN"), (120, "DE"), (140, "PAIE")]),
        (200, [(50, "Taux"), (200, "7,30"), (300, "Base"), (350, "1 500,00")]),
        (y_net - 40, [(50, "TOTAL"), (110, "BRUT"), (470, "2"), (480, "800,00") if brut == "2 800,00" else (470, brut)]),
        (y_net - 20, [(50, "NET"), (80, "IMPOSABLE"), (470, imposable.split()[0]), (482, imposable.split()[1])]),
        (y_net, [(50, "NET"), (80, "A"), (95, "PAYER"), (130, "AVANT"), (170, "IMPOT"), (470, net.split()[0]), (482, net.split()[1]), (540, "27 900,00")]),
    ])])


class TestApprentissageEmplacement(unittest.TestCase):
    """13.12 : le logiciel apprend OU est la valeur finale (salaire net) et la relit au meme endroit, meme si la ligne descend ou monte."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.old_fitz = K.fitz
        self.docs = {}
        K.fitz = types.SimpleNamespace(open=lambda p: self.docs[str(p)])
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}

    def tearDown(self):
        K.fitz = self.old_fitz
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}

    def _pdf(self, name, doc):
        p = K.DIRS["tmp"] / name
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF")
        self.docs[str(p)] = doc
        return p

    def test_localisation_du_net_a_payer(self):
        hits = K.locate_value(_bulletin("2 100,00"), "2 100,00")
        self.assertEqual(hits[0]["label"], "net a payer avant impot")                  # libelle lu a gauche du montant
        self.assertEqual(hits[0]["col"], 0)                                           # premiere colonne de montants de la ligne (le cumul vient apres)
        self.assertGreater(hits[0]["score"], 4)
        brut = K.locate_value(_bulletin("2 100,00"), "2 800,00")
        self.assertLess(brut[0]["score"], hits[0]["score"])                           # le brut est moins probable que le net

    def test_apprend_puis_relit_au_meme_endroit(self):
        a1 = self._pdf("a1.pdf", _bulletin("2 100,00"))
        r = self.db.learn_field_position("amount", {}, "2 100,00", a1, None, "ACME SAS", "Fiche de paie")
        self.assertTrue(r["learned"])
        self.db.learn_field_position("amount", {}, "2 120,40", self._pdf("a2.pdf", _bulletin("2 120,40")), None, "ACME SAS", "Fiche de paie")
        self.db.refresh_learned()
        scopes = K.zone_scopes(None, "ACME SAS", "Fiche de paie")
        votes = K.LEARNED_ZONES[scopes[0]]["amount"]
        self.assertEqual(len(votes), 1)                                                # meme libelle : une seule position, 2 confirmations
        self.assertEqual(votes[0]["votes"], 2)
        # nouveau mois : le net est plus bas dans la page et a un autre montant
        lr = K.read_learned_amount(_bulletin("2 187,35", y_net=735), scopes)
        self.assertEqual(lr["value"], "2 187,35")
        self.assertNotEqual(lr["value"], "2 300,00")                                   # pas le net imposable
        self.assertIn("libellé", lr["method"])

    def test_confiance_et_desapprentissage(self):
        a1 = self._pdf("b1.pdf", _bulletin("2 100,00"))
        for i in range(5):
            self.db.learn_field_position("amount", {}, "2 100,00", a1, None, "ACME SAS", "Fiche de paie", bootstrap=True)
        self.db.refresh_learned()
        sc = K.zone_scopes(None, "ACME SAS", "Fiche de paie")[0]
        lr = K.read_learned_amount(_bulletin("2 150,00"), [sc])
        self.assertEqual(lr["votes"], 5)
        for _ in range(5):                                                              # 5 documents valides sans correction : lecture sure
            self.db.learn_field_position("amount", {"learned_amount": dict(lr)}, "2 150,00", a1 if False else self._pdf("b2.pdf", _bulletin("2 150,00")), None, "ACME SAS", "Fiche de paie")
        self.db.refresh_learned()
        self.assertEqual(K.LEARNED_STATS[(sc, "amount")]["ok"], 5)
        lr2 = K.read_learned_amount(_bulletin("2 150,00"), [sc])
        self.assertTrue(lr2["sure"])
        self.assertIn("Lecture sûre", lr2["reason"])
        # une erreur : la serie retombe a 0, la confirmation fautive est retiree
        bad = dict(lr2, value="1 111,11")
        res = self.db.learn_field_position("amount", {"learned_amount": bad}, "2 150,00", self._pdf("b3.pdf", _bulletin("2 150,00")), None, "ACME SAS", "Fiche de paie")
        self.assertFalse(res["ok"])
        self.db.refresh_learned()
        self.assertEqual(K.LEARNED_STATS[(sc, "amount")]["streak"], 0)
        self.assertFalse(K.read_learned_amount(_bulletin("2 150,00"), [sc])["sure"])

    def test_amorcage_depuis_les_documents_existants(self):
        for i, net in enumerate(("2 100,00", "2 120,40", "2 090,10")):
            p = self._pdf(f"c{i}.pdf", _bulletin(net))
            self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,amount,stored_path,status,sha256,imported_at) VALUES (?,?,?,?,?,'classé',?,'2026-12-01')", (f"paie{i}", "ACME SAS", "Fiche de paie", net, str(p), f"s{i}"))
        self.db.conn.commit()
        out = self.db.learn_from_existing()
        self.assertEqual((out["docs"], out["learned"]), (3, 3))
        self.assertEqual(self.db.learned_summary()["confirmations"], 3 * 1)           # 1 vote par document pour la portee « emetteur »
        lr = K.read_learned_amount(_bulletin("2 222,22", y_net=690), K.zone_scopes(None, "ACME SAS", "Fiche de paie"))
        self.assertEqual(lr["value"], "2 222,22")

    def test_detacher_un_style(self):
        for i in range(3):
            self.db.conn.execute("INSERT INTO documents(title,template_id,template_score,status,sha256,imported_at) VALUES (?,?,?,'classé',?,'2026-12-01')", (f"d{i}", 5 if i < 2 else None, 0.9, f"s{i}"))
        self.db.conn.commit()
        ids = [r[0] for r in self.db.conn.execute("SELECT id FROM documents ORDER BY id")]
        self.assertEqual(self.db.detach_styles(ids), 2)                                    # seuls les documents qui avaient un style
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM documents WHERE template_id IS NOT NULL").fetchone()[0], 0)
        self.assertEqual(self.db.detach_styles(ids), 0)

    def test_pdf_sans_texte_ne_plante_pas(self):
        vide = _FakeDoc([_FakePage([])])
        r = self.db.learn_field_position("amount", {}, "2 100,00", self._pdf("v.pdf", vide), None, "ACME SAS", "Fiche de paie", bootstrap=True)
        self.assertFalse(r["learned"])
        self.assertIsNone(K.read_learned_amount(vide, ["i:acme sas|fiche de paie"]))


class TestNomsDeFichiers(unittest.TestCase):
    """13.15 : noms de fichiers propres (sans repetition de l'emetteur), modele personnalisable, renommage de la bibliotheque avec journal et annulation."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.tmp = Path(tempfile.mkdtemp())

    def _v(self, **kw):
        v = dict(date="2017-01-31", year="2017", month="01", doc_type="Fiche de paie", issuer="BUREAU 2000 SYSTEMS", number="BUREAU 2000 SYSTEMS BUREAU 2000 SYSTEMS", client="Jean Dupont", amount="1 234,56")
        v.update(kw); return v

    def test_nom_sans_repetition(self):
        self.assertEqual(K.doc_filename(self._v()), "2017-01-31 Fiche de paie BUREAU 2000 SYSTEMS.pdf")      # le cas de la capture : emetteur repete par un numero mal lu
        self.assertEqual(K.doc_filename(self._v(doc_type="Facture", issuer="EDF", number="FA-2017-0042", date="2017-03-02")), "2017-03-02 Facture EDF FA-2017-0042.pdf")
        self.assertEqual(K.doc_filename(self._v(doc_type="Facture", issuer="EDF", number="EDF EDF")), "2017-01-31 Facture EDF.pdf")
        self.assertEqual(K.doc_filename(self._v(doc_type="Facture", issuer="Free Free Mobile", number="")), "2017-01-31 Facture Free Mobile.pdf")
        self.assertEqual(K.doc_filename(self._v(issuer="", number="", doc_type="", date="", year="")), "sans-date.pdf")
        self.assertNotIn("/", K.doc_filename(self._v(issuer='A/B:C*D?"E')))

    def test_modele_personnalise(self):
        self.assertEqual(K.doc_filename(self._v(), "{date} {type} - {emetteur} - {client}"), "2017-01-31 Fiche de paie - BUREAU 2000 SYSTEMS - Jean Dupont.pdf")
        self.assertEqual(K.doc_filename(self._v(client=""), "{date} {type} - {emetteur} - {client}"), "2017-01-31 Fiche de paie - BUREAU 2000 SYSTEMS.pdf")   # separateur vide supprime
        self.assertEqual(K.doc_filename(self._v(), "{annee}-{mois} {emetteur} {valeur}"), "2017-01 BUREAU 2000 SYSTEMS 1 234,56.pdf")
        self.assertEqual(self.db.set_name_pattern("n'importe quoi"), K.NAME_PATTERN_DEFAULT)                      # modele sans variable : refuse
        self.assertEqual(self.db.set_name_pattern("{annee} {emetteur}"), "{annee} {emetteur}")
        self.assertEqual(self.db.name_pattern(), "{annee} {emetteur}")

    def _doc(self, name, number, title, issuer="BUREAU 2000 SYSTEMS", date="2017-01-31", orig=True):
        d = self.tmp / "Paie" / "Jean" / date[:4]; d.mkdir(parents=True, exist_ok=True)
        p = d / name; p.write_bytes(b"%PDF " + name.encode())
        o = ""
        if orig:
            od = self.tmp / "Originaux" / "Paie" / "Jean" / date[:4]; od.mkdir(parents=True, exist_ok=True)
            op = od / name; op.write_bytes(b"orig"); o = str(op)
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,number,doc_date,year,month,fields_json,stored_path,original_path,status,sha256,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?,'classé',?,'2026-12-01')",
                             (title, issuer, "Fiche de paie", number, date, date[:4], date[5:7], '{"client":"Jean Dupont"}', str(p), o, name))
        self.db.conn.commit()
        return p

    def test_renommer_la_bibliotheque_et_annuler(self):
        long_ = "BUREAU 2000 SYSTEMS BUREAU 2000 SYSTEMS"
        a = self._doc(f"2017-01-31 Fiche de paie {long_}.pdf", long_, f"Fiche de paie {long_}")
        b = self._doc("2017-10-31 Fiche de paie BUREAU 2000.pdf", "", "Ma fiche perso", issuer="BUREAU 2000", date="2017-10-31")
        c_ = self._doc("2017-02-28 Fiche de paie BUREAU 2000 SYSTEMS.pdf", "", "Fiche de paie BUREAU 2000 SYSTEMS", date="2017-02-28")   # deja bien nomme
        d = self._doc("autre nom.pdf", long_, f"Fiche de paie {long_}", orig=False)                                                       # meme nom cible que a -> suffixe (1)
        plan = self.db.plan_renames()
        self.assertEqual(sorted(Path(p["old"]).name for p in plan), sorted([a.name, d.name]))                    # b et c_ : deja au bon nom ; plan sans effet sur le disque
        self.assertTrue(a.exists())
        out = self.db.rename_library()
        self.assertEqual((out["renamed"], out["errors"]), (2, 0))
        self.assertTrue(Path(out["journal"]).exists())
        rows = {r["id"]: r for r in self.db.conn.execute("SELECT * FROM documents")}
        names = sorted(Path(r["stored_path"]).name for r in rows.values())
        self.assertIn("2017-01-31 Fiche de paie BUREAU 2000 SYSTEMS.pdf", names)
        self.assertIn("2017-01-31 Fiche de paie BUREAU 2000 SYSTEMS (1).pdf", names)                              # collision geree, rien d'ecrase
        ra = next(r for r in rows.values() if r["original_path"] and "SYSTEMS BUREAU" not in r["original_path"] and r["number"] == long_)
        self.assertEqual(Path(ra["original_path"]).name, Path(ra["stored_path"]).name)                           # l'original conserve suit
        self.assertTrue(Path(ra["original_path"]).exists() and Path(ra["stored_path"]).exists())
        self.assertEqual(ra["title"], "Fiche de paie BUREAU 2000 SYSTEMS")                                        # titre automatique nettoye
        self.assertEqual(rows[2]["title"], "Ma fiche perso")                                                      # titre saisi a la main : intact
        self.assertEqual(self.db.rename_documents()["renamed"], 0)                                                # idempotent
        back = self.db.undo_renaming()
        self.assertEqual(back["restored"], 2)
        self.assertTrue(a.exists() and d.exists())
        self.assertEqual(self.db.conn.execute("SELECT title FROM documents WHERE id=1").fetchone()[0], f"Fiche de paie {long_}")

    def test_import_utilise_le_meme_nom(self):
        self.db.set_name_pattern("{date} {type} {emetteur}")
        v = self._v()
        self.assertEqual(K.doc_filename(v, self.db.name_pattern()), "2017-01-31 Fiche de paie BUREAU 2000 SYSTEMS.pdf")


class TestEvolutionDuStyle(unittest.TestCase):
    """13.16 : modifier un style connu (infos, zones) et l'enseigner avec d'autres documents."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.zone = dict(field="montant", label="Valeur finale", x0=0.6, y0=0.8, x1=0.9, y1=0.85, page=0)
        self.tid = self.db.save_template("Edf", "Facture", "Factures", "edf", [dict(self.zone), dict(field="logo", label="Logo", x0=0.1, y0=0.05, x1=0.3, y1=0.1, page=0, logo_hash="abc", logo_png=b"PNG")],
                                         page_hash="h", label_sig="[]", sig_samples=1)

    def test_modifier_les_informations_garde_les_signatures(self):
        self.db.update_template(self.tid, "EDF facture", "Facture", "Energie", "edf, electricite", "EDF", "periode")
        t = next(x for x in self.db.templates() if x["id"] == self.tid)
        self.assertEqual((t["name"], t["category"], t["issuer_name"], t["date_pref"], t["anchors"]), ("EDF facture", "Energie", "EDF", "periode", "edf, electricite"))
        self.assertEqual((t["page_hash"], t["sig_samples"], len(t["zones"])), ("h", 1, 2))                     # signature et zones intactes

    def test_remplacer_les_zones_conserve_le_logo(self):
        zs = [dict(z) for z in next(x for x in self.db.templates() if x["id"] == self.tid)["zones"]]
        zs = [dict(z, y0=0.7, y1=0.75) if z["field"] == "montant" else z for z in zs] + [dict(field="date", label="Date", x0=0.6, y0=0.1, x1=0.9, y1=0.15, page=0)]
        self.db.replace_zones(self.tid, zs)
        t = next(x for x in self.db.templates() if x["id"] == self.tid)
        by = {z["field"]: z for z in t["zones"]}
        self.assertEqual(sorted(by), ["date", "logo", "montant"])
        self.assertAlmostEqual(by["montant"]["y0"], 0.7)                                                        # zone deplacee
        self.assertEqual(by["logo"]["logo_png"], b"PNG")                                                        # logo et empreinte conserves
        self.db.replace_zones(self.tid, [dict(self.zone)])
        self.assertEqual(len(next(x for x in self.db.templates() if x["id"] == self.tid)["zones"]), 1)           # zone supprimee

    def test_documents_du_style(self):
        p = Path(tempfile.mkdtemp()) / "a.pdf"; p.write_bytes(b"%PDF")
        for i, path in enumerate((str(p), "/inexistant/b.pdf")):
            self.db.conn.execute("INSERT INTO documents(title,template_id,stored_path,status,sha256,imported_at) VALUES (?,?,?,'classé',?,'2026-12-01')", (f"d{i}", self.tid, path, f"s{i}"))
        self.db.conn.commit()
        self.assertEqual([d["title"] for d in self.db.template_documents(self.tid)], ["d0"])                     # fichier absent : ecarte

    def test_enseigner_le_style(self):
        appels = []
        def faux_analyze(path, templates, force_tpl_id=None, known_issuers=None, **kw):
            appels.append((Path(path).name, force_tpl_id))
            if force_tpl_id is not None:
                return {"page_sig": json.dumps([["edf", 0.1, 0.1]]), "page_hash": "h2", "date": "2026-11-30", "amount": "84,60", "issuer": "EDF", "candidates": []}
            apres = any(a[0] == Path(path).name and a[1] == self.tid for a in appels[:-1])
            return {"candidates": [{"id": self.tid, "score": 0.9 if apres else 0.6}]}
        old = K.analyze_pdf
        K.analyze_pdf = faux_analyze
        try:
            res = self.db.teach_style(self.tid, ["/x/f1.pdf", "/x/f2.pdf"])
        finally:
            K.analyze_pdf = old
        self.assertEqual([(round(r["before"], 2), round(r["after"], 2)) for r in res], [(0.6, 0.9), (0.6, 0.9)])
        self.assertEqual((res[0]["date"], res[0]["amount"], res[0]["issuer"]), ("2026-11-30", "84,60", "EDF"))
        t = next(x for x in self.db.templates() if x["id"] == self.tid)
        self.assertGreaterEqual(len(json.loads(t["page_hashes"] or "[]")), 2)                                    # la mise en page du document est ajoutee comme variante
        self.assertGreaterEqual(t["sig_samples"], 2)                                                             # et les etiquettes fixes sont affinees


class TestApercuStyle(unittest.TestCase):
    """13.17 : lecture rapide d'un style avec ses zones (apercu de la page Styles)."""

    def test_template_get(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        db = K.Database()
        tid = db.save_template("Edf", "Facture", "Factures", "edf", [dict(field="montant", label="Valeur finale", x0=0.6, y0=0.8, x1=0.9, y1=0.85, page=0)])
        t = db.template_get(tid)
        self.assertEqual((t["name"], len(t["zones"]), t["zones"][0]["field"]), ("Edf", 1, "montant"))
        self.assertIsNone(db.template_get(99999))


class TestOubliDuStyle(unittest.TestCase):
    """13.18 : mieux apprendre un style et lui faire oublier ce qu'il avait appris (autre valeur finale, autre mise en page)."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.old_fitz = K.fitz
        self.docs = {}
        K.fitz = types.SimpleNamespace(open=lambda p: self.docs[str(p)])
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}
        self.tid = self.db.save_template("Paie ACME", "Fiche de paie", "Paie", "acme", [dict(field="montant", label="Valeur finale", x0=0.6, y0=0.8, x1=0.9, y1=0.85, page=0)],
                                         page_hash="h", label_sig=json.dumps([["acme", 0.1, 0.1]]), sig_samples=3, page_hashes=json.dumps(["h", "h2"]), issuer_name="ACME SAS")
        self.sc = K.zone_scopes(self.tid, "ACME SAS", "Fiche de paie")

    def tearDown(self):
        K.fitz = self.old_fitz
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}

    def _pdf(self, name, doc):
        p = K.DIRS["tmp"] / name
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF")
        self.docs[str(p)] = doc
        return p

    def _autre_bulletin(self, net):
        """Le net est maintenant sur une autre ligne (« net paye apres impot »), l'ancien libelle porte un autre montant."""
        return _FakeDoc([_FakePage([
            (40, [(50, "BULLETIN"), (120, "DE"), (140, "PAIE")]),
            (660, [(50, "NET"), (80, "A"), (95, "PAYER"), (130, "AVANT"), (170, "IMPOT"), (470, "2"), (482, "100,00")]),
            (700, [(50, "NET"), (80, "PAYE"), (120, "APRES"), (160, "IMPOT"), (470, net.split()[0]), (482, net.split()[1])]),
        ])])

    def _appris(self, n=6):
        a = self._pdf("o1.pdf", _bulletin("2 100,00"))
        for _ in range(n):
            self.db.learn_field_position("amount", {}, "2 100,00", a, self.tid, "ACME SAS", "Fiche de paie", bootstrap=True)
        self.db.refresh_learned()

    def test_contradiction_l_ancien_emplacement_perd_la_main(self):
        self._appris(6)
        autre = self._autre_bulletin("1 950,00")
        lr = K.read_learned_amount(autre, self.sc)
        self.assertEqual(lr["value"], "2 100,00")                                       # l'ancien libelle lit encore l'ancien montant : faux
        res = self.db.learn_field_position("amount", {"learned_amount": lr}, "1 950,00", self._pdf("o2.pdf", autre), self.tid, "ACME SAS", "Fiche de paie")
        self.assertFalse(res["ok"])
        self.db.refresh_learned()
        votes = sorted((v["votes"], v["label"]) for v in K.LEARNED_ZONES[self.sc[0]]["amount"])
        self.assertEqual(votes, [(3, "net a payer avant impot"), (4, "net paye apres impot")])    # l'ancien perd la moitie, le nouveau en herite (+1)
        self.assertEqual(K.read_learned_amount(autre, self.sc)["value"], "1 950,00")             # des la prochaine lecture, le nouvel emplacement gagne

    def test_remplacer_oublie_tout_l_ancien(self):
        self._appris(6)
        autre = self._autre_bulletin("1 950,00")
        self.db.learn_field_position("amount", {}, "1 950,00", self._pdf("o3.pdf", autre), self.tid, "ACME SAS", "Fiche de paie", bootstrap=True, replace=True)
        self.db.refresh_learned()
        vs = K.LEARNED_ZONES[self.sc[0]]["amount"]
        self.assertEqual([(v["label"], v["votes"]) for v in vs], [("net paye apres impot", 1)])  # plus aucune trace de l'ancien libelle

    def test_oublier_l_apprentissage_de_la_valeur_finale(self):
        self._appris(4)
        self.db.conn.execute("INSERT INTO documents(title,template_id,issuer,doc_type,amount,status,sha256,imported_at) VALUES ('p',?,?,?,?,'classé','s1','2026-12-01')", (self.tid, "ACME SAS", "Fiche de paie", "2 100,00"))
        self.db.conn.commit()
        self.db.record_field_feedback("amount", None, self.tid, "ACME SAS", "NET A PAYER AVANT IMPOT 2 100,00", "", "2 100,00", "import")
        info = self.db.style_learning(self.tid)
        self.assertEqual((info["variants"], info["labels"], info["samples"], info["zone"]), (2, 1, 3, True))
        self.assertEqual(info["positions"][0]["votes"] * 1, max(p["votes"] for p in info["positions"]))
        self.assertTrue(info["hints"])
        out = self.db.forget_learning(self.tid, positions=True, hints=True, zone=False)
        self.assertGreaterEqual(out["positions"], 1); self.assertGreaterEqual(out["hints"], 1); self.assertEqual(out["zone"], 0)
        info = self.db.style_learning(self.tid)
        self.assertEqual((info["positions"], info["hints"], info["zone"]), ([], [], True))        # la zone dessinee est conservee tant qu'on ne le demande pas
        self.assertNotIn(self.sc[0], K.LEARNED_ZONES)
        self.assertEqual(self.db.forget_learning(self.tid, positions=False, hints=False, zone=True)["zone"], 1)
        self.assertFalse(self.db.style_learning(self.tid)["zone"])

    def test_mise_en_page_oubliee_ou_remplacee(self):
        self.db.relearn_layout(self.tid, "hNEW", json.dumps([["nouveau", 0.2, 0.2], ["logo", 0.1, 0.1]]), "[]")
        t = self.db.template_get(self.tid)
        self.assertEqual((t["page_hash"], json.loads(t["page_hashes"]), t["sig_samples"], len(json.loads(t["label_sig"]))), ("hNEW", ["hNEW"], 1, 2))   # remplacee, pas enrichie
        self.db.forget_layout(self.tid)
        t = self.db.template_get(self.tid)
        self.assertEqual((t["page_hash"], t["page_hashes"], t["label_sig"], t["sig_samples"]), ("", "", "[]", 0))
        self.assertEqual(len(t["zones"]), 1)                                              # les zones dessinees ne bougent pas

    def test_enseigner_une_autre_valeur_finale(self):
        self._appris(6)
        autre = self._autre_bulletin("1 950,00")
        res = self.db.teach_final_value(self.tid, self._pdf("o4.pdf", autre), "1 950,00", replace=True, proposed="2 100,00", text="NET PAYE APRES IMPOT 1 950,00")
        self.assertTrue(res["learned"])
        vs = K.LEARNED_ZONES[self.sc[0]]["amount"]
        self.assertEqual([v["label"] for v in vs], ["net paye apres impot"])
        self.assertEqual(K.read_learned_amount(autre, self.sc)["value"], "1 950,00")

    def test_enseigner_le_style_en_remplacant_la_mise_en_page(self):
        p = self._pdf("o5.pdf", _bulletin("2 100,00"))
        self.db.conn.execute("INSERT INTO documents(title,template_id,issuer,doc_type,amount,stored_path,status,sha256,imported_at) VALUES ('p',?,?,?,?,?,'classé','s9','2026-12-01')", (self.tid, "ACME SAS", "Fiche de paie", "2 100,00", str(p)))
        self.db.conn.commit()
        def faux(path, templates, force_tpl_id=None, known_issuers=None, **kw):
            if force_tpl_id is not None:
                return {"page_sig": json.dumps([["neuf", 0.3, 0.3]]), "page_hash": "hX", "pages_sig": "", "date": "2026-11-30", "amount": "2 100,00", "issuer": "ACME SAS", "candidates": []}
            return {"candidates": [{"id": self.tid, "score": 0.9}]}
        old = K.analyze_pdf
        K.analyze_pdf = faux
        try:
            res = self.db.teach_style(self.tid, [str(p)], replace_layout=True)
        finally:
            K.analyze_pdf = old
        t = self.db.template_get(self.tid)
        self.assertEqual((json.loads(t["page_hashes"]), t["sig_samples"]), (["hX"], 1))               # l'ancienne mise en page est oubliee
        self.assertTrue(res[0]["learned"])                                                            # et la valeur finale de ce document classe est apprise
        self.db.refresh_learned()
        self.assertTrue(K.LEARNED_ZONES)


class TestSelectionFaitFoi(unittest.TestCase):
    """13.19 : la valeur finale designee a la main sur le PDF est la reference : tout l'ancien apprentissage est oublie."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.old_fitz = K.fitz
        self.docs = {}
        K.fitz = types.SimpleNamespace(open=lambda p: self.docs[str(p)])
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}
        self.tid = self.db.save_template("Facture ACME", "Facture", "Factures", "acme", [dict(field="montant", label="Valeur finale", x0=0.1, y0=0.3, x1=0.9, y1=0.35, page=0)], issuer_name="ACME SAS")
        self.sc = K.zone_scopes(self.tid, "ACME SAS", "Facture")

    def tearDown(self):
        K.fitz = self.old_fitz
        K.LEARNED_ZONES, K.LEARNED_STATS = {}, {}

    def _pdf(self, name, doc):
        p = K.DIRS["tmp"] / name
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF")
        self.docs[str(p)] = doc
        return p

    def _facture(self):
        """Le meme montant apparait deux fois : en haut (« net a payer ») et en bas (« reste a regler »)."""
        return _FakeDoc([_FakePage([
            (300, [(50, "NET"), (80, "A"), (95, "PAYER"), (470, "2"), (482, "100,00")]),
            (700, [(50, "RESTE"), (100, "A"), (115, "REGLER"), (470, "2"), (482, "100,00")]),
        ])])

    def test_la_designation_remplace_tout(self):
        ancien = self._pdf("s0.pdf", _bulletin("2 100,00"))
        for _ in range(6):
            self.db.learn_field_position("amount", {}, "2 100,00", ancien, self.tid, "ACME SAS", "Facture", bootstrap=True)
        self.db.record_field_feedback("amount", None, self.tid, "ACME SAS", "NET A PAYER AVANT IMPOT 2 100,00", "", "2 100,00", "import")
        self.assertTrue(self.db.style_learning(self.tid)["positions"] and self.db.style_learning(self.tid)["hints"])
        doc = self._pdf("s1.pdf", self._facture())
        n = (470 / 600.0, 700 / 800.0, 560 / 600.0, 712 / 800.0)                                     # rectangle trace sur la ligne du bas
        out = self.db.adopt_picked_amount(self.tid, {}, "2 100,00", doc, 0, n, "ACME SAS", "Facture", "RESTE A REGLER 2 100,00", "")
        self.assertTrue(out["zone"] and out["learned"])
        info = self.db.style_learning(self.tid)
        self.assertEqual([(p["label"], p["votes"]) for p in info["positions"]], [("reste a regler", 1)] * len(info["positions"]))   # plus aucune trace des anciens emplacements
        self.assertNotIn("net a payer avant impot", " ".join(p["label"] for p in info["positions"]))
        self.assertNotIn("net a payer avant impot", " ".join(h["hint"] for h in info["hints"]))        # ni des anciens libelles
        self.assertEqual((info["ok"], info["ko"]), (0, 0))                                              # ni de l'ancienne fiabilite
        z = next(z for z in self.db.template_get(self.tid)["zones"] if z["field"] == "montant")
        self.assertAlmostEqual(z["y0"], n[1]); self.assertAlmostEqual(z["x0"], n[0])                   # la zone du style EST le rectangle designe

    def test_c_est_l_emplacement_designe_qui_est_retenu_pas_le_meilleur_du_texte(self):
        doc = self._pdf("s2.pdf", self._facture())
        haut = (470 / 600.0, 300 / 800.0, 560 / 600.0, 312 / 800.0)
        self.db.adopt_picked_amount(self.tid, {}, "2 100,00", doc, 0, haut, "ACME SAS", "Facture")
        self.assertEqual([p["label"] for p in self.db.style_learning(self.tid)["positions"]][0], "net a payer")
        bas = (470 / 600.0, 700 / 800.0, 560 / 600.0, 712 / 800.0)
        self.db.adopt_picked_amount(self.tid, {}, "2 100,00", doc, 0, bas, "ACME SAS", "Facture")
        labels = {p["label"] for p in self.db.style_learning(self.tid)["positions"]}
        self.assertEqual(labels, {"reste a regler"})                                                    # la 2e designation remplace la 1re

    def test_enseigner_une_valeur_sans_style_pendant_l_import(self):
        sc = K.zone_scopes(None, "ACME SAS", "Facture")
        doc = self._pdf("s4.pdf", self._facture())
        haut = (470 / 600.0, 300 / 800.0, 560 / 600.0, 312 / 800.0)
        for _ in range(3):
            self.db.learn_field_position("amount", {}, "2 100,00", doc, None, "ACME SAS", "Facture", bootstrap=True, prefer_rect=(0, haut))
        res = self.db.teach_final_value(None, doc, "2 100,00", replace=False, issuer="ACME SAS", doc_type="Facture")
        self.assertTrue(res["learned"])
        self.db.refresh_learned()
        self.assertEqual(sum(v["votes"] for v in K.LEARNED_ZONES[sc[0]]["amount"]), 4)                  # ajoute : 3 + 1
        res = self.db.teach_final_value(None, doc, "2 100,00", replace=True, issuer="ACME SAS", doc_type="Facture")
        self.db.refresh_learned()
        self.assertEqual(sum(v["votes"] for v in K.LEARNED_ZONES[sc[0]]["amount"]), 1)                  # remplace : l'ancien est oublie

    def test_sans_style_l_apprentissage_de_l_emetteur_est_remplace(self):
        sc = K.zone_scopes(None, "ACME SAS", "Facture")
        doc = self._pdf("s3.pdf", self._facture())
        haut = (470 / 600.0, 300 / 800.0, 560 / 600.0, 312 / 800.0); bas = (470 / 600.0, 700 / 800.0, 560 / 600.0, 712 / 800.0)
        for _ in range(4):
            self.db.learn_field_position("amount", {}, "2 100,00", doc, None, "ACME SAS", "Facture", bootstrap=True, prefer_rect=(0, haut))
        out = self.db.adopt_picked_amount(None, {}, "2 100,00", doc, 0, bas, "ACME SAS", "Facture")
        self.assertFalse(out["zone"]); self.assertTrue(out["learned"])
        self.db.refresh_learned()
        self.assertEqual([(v["label"], v["votes"]) for v in K.LEARNED_ZONES[sc[0]]["amount"]], [("reste a regler", 1)])


if __name__ == "__main__":
    unittest.main()
