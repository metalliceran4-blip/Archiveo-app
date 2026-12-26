# -*- coding: utf-8 -*-
"""Tests des outils de publication (version, notes, page de téléchargement, dépôt GitHub)."""
import sys
import unittest
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import github_setup as gs      # noqa: E402
import generer_site            # noqa: E402
import notes_version           # noqa: E402
import tout_automatique as ta  # noqa: E402
import diagnostic_github as dg  # noqa: E402


class TestOutilsPublication(unittest.TestCase):
    def test_next_version(self):
        self.assertEqual(gs.next_version("12.6"), "12.7")
        self.assertEqual(gs.next_version("12.9"), "12.10")
        self.assertEqual(gs.next_version("12.6.1"), "12.6.2")

    def test_repo_slug(self):
        self.assertEqual(gs.repo_slug("https://github.com/dupont/Archiveo.git"), "dupont/Archiveo")
        self.assertEqual(gs.repo_slug("git@github.com:dupont/Archiveo.git"), "dupont/Archiveo")
        self.assertEqual(gs.repo_slug("/tmp/depot.git"), "")

    def test_adresse_des_mises_a_jour_ecrite(self):
        import tempfile
        old = gs.ROOT
        try:
            gs.ROOT = Path(tempfile.mkdtemp())
            self.assertTrue(gs.ecrire_adresse_mises_a_jour("dupont/Archiveo"))
            self.assertFalse(gs.ecrire_adresse_mises_a_jour("dupont/Archiveo"))
            self.assertEqual((gs.ROOT / "assets" / "update_url.txt").read_text().strip(), "https://github.com/dupont/Archiveo/releases/latest/download/update.json")
        finally:
            gs.ROOT = old

    def test_adresse_seule_sans_depot(self):
        import tempfile, io, contextlib
        old = gs.ROOT
        try:
            gs.ROOT = Path(tempfile.mkdtemp())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                gs.adresse_seule()
            self.assertIn("non configuree", buf.getvalue())
            self.assertFalse((gs.ROOT / "assets" / "update_url.txt").exists())
        finally:
            gs.ROOT = old

    def test_journal_et_etapes(self):
        import tempfile
        old_dir, old_j, old_res = ta.LOGDIR, ta.J, list(ta.RESULTATS)
        try:
            ta.LOGDIR = Path(tempfile.mkdtemp())
            ta.RESULTATS.clear()
            ta.J = ta.Journal()
            self.assertTrue(ta.etape("etape reussie", lambda: "detail"))
            self.assertFalse(ta.etape("etape en echec", lambda: (_ for _ in ()).throw(RuntimeError("boum"))))
            self.assertFalse(ta.etape("sortie de github_setup", lambda: (_ for _ in ()).throw(SystemExit("erreur gh"))))
            self.assertEqual([r[1] for r in ta.RESULTATS], [True, False, False])
            ta.J.fermer()
            txt = ta.J.path.read_text(encoding="utf-8-sig")
            self.assertIn("ECHEC : etape en echec - boum", txt)
            self.assertIn("erreur gh", txt)
            self.assertTrue((ta.LOGDIR / "Tout_Automatique_dernier.log").exists())
        finally:
            ta.LOGDIR, ta.J = old_dir, old_j
            ta.RESULTATS[:] = old_res

    def test_suivi_github_par_empreinte(self):
        import json as _json
        runs = [{"databaseId": 2, "headSha": "bbb", "status": "in_progress"}, {"databaseId": 1, "headSha": "aaa", "status": "completed"}]
        old = ta.gs.sh
        try:
            ta.gs.sh = lambda *a, **k: (0, _json.dumps(runs))
            self.assertEqual(ta.dernier_run("x/y", "aaa")["databaseId"], 1)
            self.assertIsNone(ta.dernier_run("x/y", "zzz"))
            self.assertEqual(ta.dernier_run("x/y")["databaseId"], 2)
        finally:
            ta.gs.sh = old

    def test_noms_de_depot(self):
        self.assertEqual(gs.NOMS_DEPOT[0], "Archiveo")

    def test_page_de_telechargement(self):
        html = generer_site.page("dupont/Archiveo", "12.7", "- Nouveauté A\n- Nouveauté B\n\n---\nPied", datetime.date(2026, 12, 24))
        self.assertIn("https://github.com/dupont/Archiveo/releases/latest/download/Archiveo_Setup_12.7.exe", html)
        self.assertIn("Archiveo_12.7.zip", html)
        self.assertIn("<li>Nouveauté A</li>", html)
        self.assertIn("24/12/2026", html)

    def test_notes_de_la_version(self):
        n = notes_version.notes()
        self.assertTrue(n.strip())
        self.assertIn("Data", n)


class TestDiagnosticGithub(unittest.TestCase):
    def test_version_locale_non_publiee_et_latest_perime(self):
        api = "https://api.github.com/repos/dupont/Archiveo-app"
        rel = lambda tag: {"tag_name": tag, "draft": False, "prerelease": False, "assets": [{"name": "update.json"}]}
        table = {api: (200, {"private": False, "default_branch": "main"}), api + "/releases?per_page=30": (200, [rel("v13.2"), rel("v13.10")]), api + "/releases/latest": (200, {"tag_name": "v13.2"}),
                 api + "/actions/workflows/release.yml/runs?per_page=6": (200, {"workflow_runs": []})}
        old_http, old_git, old_out, old_which = dg.http_json, dg.git, dg.OUT, dg.shutil.which
        dg.L.clear()
        try:
            dg.http_json = lambda u, timeout=20: table.get(u, (404, None))
            dg.git = lambda *a: (0, "https://github.com/dupont/Archiveo-app.git") if a[:2] == ("config", "--get") else (1, "")
            dg.OUT = Path(sys.path[0]) / "_diag_test.txt"
            dg.shutil.which = lambda n: None
            dg.main()
        finally:
            dg.http_json, dg.git, dg.OUT, dg.shutil.which = old_http, old_git, old_out, old_which
            (Path(sys.path[0]) / "_diag_test.txt").unlink(missing_ok=True)
        rapport = "\n".join(dg.L)
        self.assertIn("GitHub marque « Latest » v13.2 alors que v13.10 existe", rapport)      # comparaison numerique : 13.10 > 13.2
        self.assertIn("Aucune compilation n'a jamais démarré", rapport)



class TestDiagnosticDossierNonRelie(unittest.TestCase):
    def test_dossier_sans_depot(self):
        old_http, old_git, old_out, old_which = dg.http_json, dg.git, dg.OUT, dg.shutil.which
        dg.L.clear()
        try:
            dg.http_json = lambda u, timeout=20: (404, None)
            dg.git = lambda *a: (1, "")
            dg.OUT = Path(sys.path[0]) / "_diag_test2.txt"
            dg.main()
        finally:
            dg.http_json, dg.git, dg.OUT, dg.shutil.which = old_http, old_git, old_out, old_which
            (Path(sys.path[0]) / "_diag_test2.txt").unlink(missing_ok=True)
        self.assertIn("n'est PAS relié à GitHub", "\n".join(dg.L))


class TestLiaisonDepotExistant(unittest.TestCase):
    """Un ZIP dezippe dans un dossier neuf (sans .git) doit publier sur LE depot lu par les Archiveo installes, en gardant son historique."""

    def test_depot_prefere(self):
        old = gs.ROOT
        import tempfile
        tmp = Path(tempfile.mkdtemp()); (tmp / "assets").mkdir()
        try:
            gs.ROOT = tmp
            self.assertEqual(gs.depot_prefere(), "")
            (tmp / "assets" / "depot_github.txt").write_text("metalliceran4-blip/Archiveo-app\n", encoding="utf-8")
            self.assertEqual(gs.depot_prefere(), "metalliceran4-blip/Archiveo-app")
            (tmp / "assets" / "depot_github.txt").write_text("n'importe quoi\n", encoding="utf-8")
            self.assertEqual(gs.depot_prefere(), "")
        finally:
            gs.ROOT = old

    def test_liaison_sans_perdre_l_historique(self):
        import shutil as sh_, subprocess as sp, tempfile
        if not sh_.which("git"):
            self.skipTest("git absent")
        tmp = Path(tempfile.mkdtemp()); bare, seed, work = tmp / "remote.git", tmp / "seed", tmp / "work"
        def run(*a, cwd):
            return sp.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
        run("git", "init", "--bare", "-b", "main", str(bare), cwd=tmp)
        seed.mkdir(); run("git", "init", "-b", "main", cwd=seed)
        run("git", "config", "user.name", "t", cwd=seed); run("git", "config", "user.email", "t@t.fr", cwd=seed)
        (seed / "core.py").write_text("APP_VERSION = '13.2'"); (seed / "ancien.txt").write_text("a supprimer")
        run("git", "add", "-A", cwd=seed); run("git", "commit", "-m", "Archiveo 13.2", cwd=seed)
        run("git", "remote", "add", "origin", str(bare), cwd=seed); run("git", "push", "-u", "origin", "main", cwd=seed)
        work.mkdir(); (work / "core.py").write_text("APP_VERSION = '13.11'"); (work / "nouveau.txt").write_text("x")
        old = gs.ROOT
        try:
            gs.ROOT = work
            gs.sh("git", "init", "-b", "main"); gs.sh("git", "config", "user.name", "t"); gs.sh("git", "config", "user.email", "t@t.fr")
            self.assertTrue(gs.relier_depot_existant("x/y", url=str(bare)))
            self.assertTrue(gs.commit_all("Archiveo 13.11"))
            gs.sh("git", "push", "-u", "origin", "main")                                     # avance rapide : pas de refus « unrelated histories »
        finally:
            gs.ROOT = old
        verif = tmp / "verif"
        run("git", "clone", str(bare), str(verif), cwd=tmp)
        self.assertEqual(run("git", "rev-list", "--count", "HEAD", cwd=verif), "2")          # historique conserve : 13.2 puis 13.11
        self.assertIn("13.11", (verif / "core.py").read_text())
        self.assertTrue((verif / "nouveau.txt").exists())
        self.assertFalse((verif / "ancien.txt").exists())                                    # le depot reflete vos fichiers


if __name__ == "__main__":
    unittest.main()
