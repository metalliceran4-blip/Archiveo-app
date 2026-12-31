# -*- coding: utf-8 -*-
"""Archiveo 16 - logique sans interface : chronologie (grille mois x types, mois manquants) et palette de commandes (Ctrl+K)."""
import re
from collections import Counter

from core import fold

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
