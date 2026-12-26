# -*- coding: utf-8 -*-
"""Archiveo - DIAGNOSTIC GITHUB : explique pourquoi une version n'apparait pas en ligne (releases, drapeau « Latest », update.json, compilations GitHub, envoi git, tags).
Lance par ARCHIVEO_DIAGNOSTIC_GITHUB.bat. Rapport : Journal_Automatique/Diagnostic_GitHub.txt (a joindre a votre message en cas de probleme). Aucun mot de passe, aucune modification."""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Journal_Automatique" / "Diagnostic_GitHub.txt"
L = []


def p(s=""):
    for l in str(s).splitlines() or [""]:
        L.append(l)
        try:
            print(l)
        except Exception:
            pass


def vt(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4]) or (0,)


def http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Archiveo-diagnostic", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8-sig"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return 0, str(e)


def git(*a):
    try:
        r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return r.returncode, (r.stdout or "").strip() + ((" " + r.stderr.strip()) if r.returncode and r.stderr else "")
    except Exception as e:
        return 1, str(e)


def local_version():
    try:
        return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "core.py").read_text(encoding="utf-8")).group(1)
    except Exception:
        return "?"


def main():
    p(f"ARCHIVEO - DIAGNOSTIC GITHUB - {datetime.now():%d/%m/%Y %H:%M:%S}")
    ver = local_version()
    p(f"Version dans ce dossier : {ver}")
    verdicts = []
    code, url = git("config", "--get", "remote.origin.url")
    mm = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?$", url or "")
    pref = ""
    try:
        pref = (ROOT / "assets" / "depot_github.txt").read_text(encoding="utf-8-sig").strip().splitlines()[0].strip()
    except Exception:
        pass
    if code or not mm:
        p("Dépôt GitHub de ce dossier : AUCUN (ce dossier n'est pas relié à GitHub : il n'a pas de dossier .git ou pas de remote « origin »).")
        verdicts.append("Ce dossier n'est PAS relié à GitHub (ZIP dézippé dans un dossier neuf) : rien n'a pu être envoyé au dépôt que lisent vos Archiveo."
                        + (f" ARCHIVEO_TOUT_AUTOMATIQUE.bat va le relier à {pref}." if pref else " Lancez ARCHIVEO_TOUT_AUTOMATIQUE.bat."))
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", pref or ""):
            return finish(verdicts, ver)
        slug = pref
        p(f"Dépôt visé (assets/depot_github.txt) : https://github.com/{slug}")
        owner = slug.split("/")[0]
        st_r, repos = http_json(f"https://api.github.com/users/{owner}/repos?per_page=100")
        if st_r == 200 and isinstance(repos, list):
            autres = [r_.get("name") for r_ in repos if str(r_.get("name", "")).lower().startswith("archiveo") and f"{owner}/{r_.get('name')}" != slug]
            if autres:
                p("Autres dépôts « Archiveo* » sur ce compte : " + ", ".join(autres))
                verdicts.append("Des dépôts parasites existent (" + ", ".join(autres) + ") : une publication faite depuis un dossier non relié a pu y atterrir. Sans danger ; supprimez-les si vous voulez (GitHub > Settings > Delete this repository).")
        api = f"https://api.github.com/repos/{slug}"
        git_ok = False
    else:
        slug = f"{mm.group(1)}/{mm.group(2)}"
        git_ok = True
    api = f"https://api.github.com/repos/{slug}"
    p(f"Dépôt : https://github.com/{slug}")

    p("\n== ENVOI (git) ==")
    if not git_ok:
        p("(dossier non relié à GitHub : aucun envoi possible depuis ici)")
    if git_ok:
        _, head = git("rev-parse", "HEAD")
        _, status = git("status", "--porcelain")
        _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
        _, last = git("log", "-1", "--format=%h %s (%cd)", "--date=short")
        nb = len([x for x in status.splitlines() if x.strip()])
        p(f"Branche locale : {branch} ; dernier commit local : {last} ; fichiers modifiés non envoyés : {nb}")
        c2, remote_main = git("ls-remote", "origin", "refs/heads/main")
        remote_sha = remote_main.split()[0] if c2 == 0 and remote_main else ""
        if remote_sha:
            p(f"Commit de main sur GitHub : {remote_sha[:7]} ; local : {head[:7]} -> " + ("IDENTIQUES" if remote_sha == head else "DIFFERENTS"))
            if remote_sha != head:
                verdicts.append("Votre dernier envoi n'est pas sur GitHub (git push non fait ou refusé) : relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat.")
        else:
            p(f"Commit distant : illisible ({remote_main[:120]})")
        c3, tags = git("ls-remote", "--tags", "origin")
        tg = sorted({re.sub(r"\^\{\}$", "", t.split("refs/tags/")[-1]) for t in tags.splitlines() if "refs/tags/" in t}, key=vt)
        p("Étiquettes (tags) sur GitHub : " + (", ".join(tg[-12:]) if tg else "aucune"))
    if shutil.which("gh"):
        r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        txt = (r.stdout or "") + (r.stderr or "")
        sc = re.search(r"Token scopes:\s*(.+)", txt)
        p(f"Connexion GitHub CLI : {'oui' if r.returncode == 0 else 'NON'} ; autorisations : {sc.group(1).strip() if sc else 'inconnues'}")
        if r.returncode == 0 and sc and "workflow" not in sc.group(1):
            verdicts.append("La connexion GitHub n'a pas l'autorisation « workflow » : relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat (elle sera demandée).")
        if r.returncode != 0:
            verdicts.append("Pas connecté à GitHub (gh) : relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat.")
    else:
        p("GitHub CLI (gh) : absent")

    p("\n== EN LIGNE (releases) ==")
    st, repo = http_json(api)
    if st != 200:
        p(f"Dépôt illisible (code {st}) : privé, introuvable ou GitHub injoignable.")
        return finish(verdicts + ["Le dépôt n'est pas lisible publiquement : il doit être PUBLIC (Settings > Danger Zone > Change visibility)."])
    p(f"Dépôt : {'PRIVÉ' if repo.get('private') else 'public'} ; branche par défaut : {repo.get('default_branch')}")
    if repo.get("private"):
        verdicts.append("Le dépôt est PRIVÉ : les mises à jour sont illisibles. Passez-le en public.")
    st, rels = http_json(api + "/releases?per_page=30")
    rels = rels if st == 200 and isinstance(rels, list) else []
    st, flag = http_json(api + "/releases/latest")
    latest_tag = flag.get("tag_name") if st == 200 and isinstance(flag, dict) else ""
    if not rels:
        p("Aucune release publiée.")
    for r in rels[:12]:
        assets = ", ".join(a.get("name", "") for a in r.get("assets", [])) or "aucun fichier"
        etat = "BROUILLON" if r.get("draft") else "pré-version" if r.get("prerelease") else "publiée"
        p(f"  {r.get('tag_name'):>8}  {etat:11}  {(r.get('published_at') or r.get('created_at') or '')[:10]}  {'<< LATEST (drapeau GitHub)' if r.get('tag_name') == latest_tag else ''}  [{assets}]")
    p(f"Drapeau « Latest » de GitHub : {latest_tag or 'aucun'}")
    st, man = http_json(f"https://github.com/{slug}/releases/latest/download/update.json")
    if st == 200 and isinstance(man, dict):
        p(f"update.json (adresse « latest ») : version {man.get('version')} du {man.get('date', '?')}")
    else:
        p(f"update.json (adresse « latest ») : illisible (code {st})")
    st, perm = http_json(f"https://github.com/{slug}/releases/download/maj/update.json")
    p("update.json permanent (release « maj ») : " + (f"version {perm.get('version')} du {perm.get('date', '?')}" if st == 200 and isinstance(perm, dict) else f"absent (code {st}) : sera créé par la prochaine publication (ARCHIVEO_TOUT_AUTOMATIQUE.bat)"))
    publiees = [r for r in rels if not r.get("draft") and not r.get("prerelease")]
    haute = max(publiees, key=lambda r: vt(r.get("tag_name")), default=None)
    if not haute:
        verdicts.append("Aucune release publiée : la version n'a jamais été publiée (voir les compilations ci-dessous).")
    else:
        if vt(haute.get("tag_name")) < vt(ver):
            verdicts.append(f"La plus haute version publiée est {haute.get('tag_name')} ; votre dossier contient {ver} : {ver} N'EST PAS PUBLIÉE.")
        if latest_tag and vt(latest_tag) < vt(haute.get("tag_name")):
            verdicts.append(f"GitHub marque « Latest » {latest_tag} alors que {haute.get('tag_name')} existe : l'ancien Archiveo (qui lit « latest ») propose {latest_tag}. Corrigez : GitHub > Releases > {haute.get('tag_name')} > Edit > cochez « Set as the latest release ».")

    p("\n== COMPILATIONS GITHUB (workflow « Publier une version ») ==")
    st, runs = http_json(api + "/actions/workflows/release.yml/runs?per_page=6")
    if st == 404:
        p("Workflow release.yml ABSENT du dépôt.")
        verdicts.append("Le workflow de publication est absent du dépôt (autorisation « workflow » manquante lors de l'envoi) : relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat.")
    elif st == 200 and isinstance(runs, dict):
        wr = runs.get("workflow_runs", [])
        if not wr:
            p("Aucune compilation n'a jamais démarré.")
            verdicts.append("GitHub n'a lancé aucune compilation : onglet Actions du dépôt (activer les workflows) ou autorisation « workflow » manquante.")
        for r in wr:
            p(f"  #{r.get('run_number')}  {str(r.get('created_at'))[:16].replace('T', ' ')}  {r.get('status')}/{r.get('conclusion') or '-'}  commit {str(r.get('head_sha'))[:7]}  {r.get('html_url')}")
        bad = next((r for r in wr if r.get("status") == "completed" and r.get("conclusion") not in ("success", "skipped")), None)
        if bad and bad is wr[0]:
            st2, jobs = http_json(f"{api}/actions/runs/{bad.get('id')}/jobs")
            for jb in (jobs or {}).get("jobs", []) if st2 == 200 else []:
                etape = next((s.get("name") for s in jb.get("steps", []) if s.get("conclusion") == "failure"), "")
                p(f"    job {jb.get('name')} : {jb.get('conclusion')}" + (f"  -> ÉTAPE EN ÉCHEC : {etape}" if etape else ""))
                if etape:
                    verdicts.append(f"La dernière compilation GitHub a échoué à l'étape « {etape} » (job {jb.get('name')}) : {bad.get('html_url')}")
    else:
        p(f"Compilations illisibles (code {st}).")
    return finish(verdicts, ver)


def finish(verdicts, ver=""):
    p("\n== CONCLUSION ==")
    if not verdicts:
        p("Rien d'anormal détecté : si la version n'apparaît pas, patientez la fin de la compilation GitHub ou envoyez ce rapport.")
    for v in verdicts:
        p("• " + v)
    p("\nSolution la plus sûre : ARCHIVEO_TOUT_AUTOMATIQUE.bat (publie la release depuis ce PC, force « Latest » et vérifie l'adresse des mises à jour).")
    try:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text("\n".join(L), encoding="utf-8-sig")
        print(f"\nRapport enregistré : {OUT}")
    except Exception as e:
        print(f"Rapport non enregistré : {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
