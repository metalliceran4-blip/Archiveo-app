# -*- coding: utf-8 -*-
"""Archiveo 16 - logique sans interface : chronologie (grille mois x types, mois manquants) et palette de commandes (Ctrl+K)."""
import re
from collections import Counter

import json

import core
from core import fold, clean, person_key, _ext

MONTHS = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]


def doc_year_month(doc_date, year="", month=""):
    """(annee, mois) d'un document : date du document, sinon colonnes annee / mois ; None si inconnu."""
    m = re.match(r"\s*(\d{4})-(\d{1,2})", str(doc_date or ""))
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
    else:
        try:
            y, mo = int(year), int(month)
        except (TypeError, ValueError):
            return None
    return (y, mo) if 1900 < y < 2200 and 1 <= mo <= 12 else None


def timeline_years(db):
    ys = set()
    for r in db.conn.execute("SELECT doc_date, year, month FROM documents"):
        k = doc_year_month(r[0], r[1], r[2])
        if k:
            ys.add(k[0])
    return sorted(ys, reverse=True)


def timeline_data(db, year, only_type=None, min_months=3):
    """Une ligne par type de document pour l'annee : {'type','total','months':{mois:[{'id','title'}]},'missing':[mois]}.
    Un mois est « manquant » quand le type est regulier (au moins `min_months` mois dans l'annee) et qu'il n'a aucun document entre son premier et son dernier mois."""
    by = {}
    for r in db.conn.execute("SELECT id, title, doc_type, doc_date, year, month FROM documents WHERE COALESCE(doc_type,'')<>''"):
        k = doc_year_month(r[3], r[4], r[5])
        if not k or k[0] != int(year):
            continue
        key = fold(r[2])
        if only_type and key != fold(only_type):
            continue
        e = by.setdefault(key, {"labels": Counter(), "months": {}})
        e["labels"][r[2]] += 1
        e["months"].setdefault(k[1], []).append({"id": r[0], "title": r[1] or ""})
    rows = []
    for e in by.values():
        ms = sorted(e["months"])
        missing = [m for m in range(ms[0], ms[-1]) if m not in e["months"]] if len(ms) >= min_months else []
        rows.append({"type": e["labels"].most_common(1)[0][0], "total": sum(len(v) for v in e["months"].values()), "months": e["months"], "missing": missing})
    rows.sort(key=lambda r: (-r["total"], fold(r["type"])))
    return {"year": int(year), "rows": rows[:40]}


def palette_results(db, commands, query, limit=12):
    """commands : [(libelle, mots-cles, cle)]. Retourne les commandes qui correspondent (accents et casse ignores), puis les documents (titre, emetteur, type, numero)
    si la saisie fait au moins 2 caracteres : [{'kind': 'cmd' | 'doc', 'label', 'detail', 'key'}]."""
    q = fold(query or "").strip()
    toks = q.split()
    cmds = []
    for label, hint, key in commands:
        hay = fold(f"{label} {hint}")
        if all(t in hay for t in toks):
            cmds.append((0 if toks and fold(label).startswith(toks[0]) else 1, len(label), {"kind": "cmd", "label": label, "detail": "", "key": key}))
    cmds.sort(key=lambda x: (x[0], x[1]))
    out = [c[2] for c in cmds][: (limit if not toks else 6)]
    if len(q) >= 2:
        where, args = [], []
        for t in toks[:4]:
            like = "%" + t.replace("%", "").replace("_", "") + "%"
            where.append("(title LIKE ? OR issuer LIKE ? OR doc_type LIKE ? OR number LIKE ?)"); args += [like] * 4
        try:
            for r in db.conn.execute(f"SELECT id, title, issuer, doc_type, doc_date FROM documents WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", args + [max(1, limit - len(out))]):
                out.append({"kind": "doc", "label": r[1] or "(sans titre)", "detail": " - ".join(x for x in (r[2], r[3], r[4]) if x), "key": r[0]})
        except Exception:
            pass
    return out[:limit]


# ================================================================== TRI RAPIDE (documents a valider, un par un)
def tri_queue(db, limit=500):
    """Documents a valider : « en attente » d'abord, puis « a verifier » : [{'id','title','issuer','doc_type','doc_date','amount','category','status','stored_path','template_id','template_score'}]."""
    rows = db.conn.execute("SELECT id, title, issuer, doc_type, doc_date, amount, category, status, stored_path, template_id, template_score FROM documents "
                           "WHERE status IN ('en attente','à vérifier') ORDER BY CASE status WHEN 'en attente' THEN 0 ELSE 1 END, id LIMIT ?", (limit,)).fetchall()
    keys = ("id", "title", "issuer", "doc_type", "doc_date", "amount", "category", "status", "stored_path", "template_id", "template_score")
    return [dict(zip(keys, r)) for r in rows]


def parse_date(s):
    """Date saisie -> AAAA-MM-JJ (formats AAAA-MM-JJ, JJ/MM/AAAA, JJ.MM.AAAA, JJ-MM-AAAA, JJ/MM/AA) ; '' si vide ; None si invalide."""
    s = (s or "").strip()
    if not s:
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})", s)
        if not m:
            return None
        d, mo, y = (int(x) for x in m.groups())
        if y < 100:
            y += 2000 if y < 70 else 1900
    try:
        from datetime import date
        date(y, mo, d)
    except ValueError:
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def tri_apply(db, doc_id, vals):
    """Valide un document : met a jour les champs fournis (doc_type, issuer, date, amount, category), annee et mois suivent la date, statut « classé ». Leve ValueError si la date est invalide."""
    kw = {}
    for k in ("doc_type", "issuer", "amount", "category"):
        if k in vals:
            kw[k] = (vals[k] or "").strip()
    if "date" in vals:
        iso = parse_date(vals["date"])
        if iso is None:
            raise ValueError("Date invalide : utilisez JJ/MM/AAAA.")
        kw["doc_date"] = iso
        if iso:
            kw["year"], kw["month"] = iso[:4], iso[5:7]
    kw["status"] = "classé"
    db.update_document(doc_id, **kw)
    try:
        db.log_action("tri rapide", doc_id, "Validé en tri rapide")
    except Exception:
        pass
    return kw


# ================================================================== NOMS LIES (nom de jeune fille / nom actuel) : une seule serie de fiches de paie, documents non modifies
@_ext
def person_links(self):
    """[{'label': nom retenu, 'names': [noms lies]}]"""
    try:
        data = json.loads(self.meta_get("person_links", "[]") or "[]")
    except ValueError:
        return []
    return [d for d in data if isinstance(d, dict) and d.get("names")]


def _save_links(db, links):
    db.meta_set("person_links", json.dumps(links, ensure_ascii=False))


@_ext
def person_links_add(self, names, label=None):
    """Lie plusieurs noms d'une meme personne (ex. nom de jeune fille et nom actuel). `label` = nom retenu pour l'affichage (par defaut le dernier). Les groupes qui partagent un nom sont fusionnes."""
    names = [clean(n) for n in names if clean(n)]
    keys = {person_key(n) for n in names}
    if len(keys) < 2:
        raise ValueError("Choisissez deux noms différents.")
    label = clean(label) if label else names[-1]
    links = self.person_links(); merged = {"label": label, "names": list(dict.fromkeys(names))}
    rest = []
    for g in links:
        gk = {person_key(n) for n in g["names"]}
        if gk & keys:
            merged["names"] += [n for n in g["names"] if n not in merged["names"]]
        else:
            rest.append(g)
    _save_links(self, rest + [merged]); self.log_action("noms liés", None, " = ".join(merged["names"]))
    return merged


@_ext
def person_links_remove(self, index):
    links = self.person_links()
    if 0 <= index < len(links):
        gone = links.pop(index); _save_links(self, links); self.log_action("noms déliés", None, " = ".join(gone["names"]))


@_ext
def person_group(self, name):
    """(cle, libelle) d'une personne : les noms lies partagent la meme cle et le meme libelle."""
    k = person_key(name or "")
    for g in self.person_links():
        if k and k in {person_key(n) for n in g["names"]}:
            return person_key(g["label"]) or k, g["label"]
    return k, clean(name or "")
