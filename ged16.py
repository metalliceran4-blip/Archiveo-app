# -*- coding: utf-8 -*-
"""Archiveo 16 - memoire de saisie :
- chaque document classe memorise ses titres, types, emetteurs, clients, etiquettes et sujets (les plus utilises sont proposes en premier) ;
- les corrections d'un emetteur ou d'un client lu de travers sont apprises et appliquees aux documents suivants ;
- les recherches sont memorisees et proposees dans les champs de recherche.
Ce module s'ajoute a core.Database (import en fin de core.py, apres ged15)."""
import json, re
from datetime import datetime

import core
from core import _ext, log, log_exception, fold, clean

FIELD_LABELS = {"issuer": "Émetteurs", "doc_type": "Types", "client": "Clients", "tags": "Étiquettes", "subject": "Sujets", "title": "Titres", "search": "Recherches"}
ALIAS_LABELS = {"issuer": "Émetteur", "client": "Client"}
ALIAS_FIELDS = ("issuer", "client")                      # champs mal lus par l'OCR ; le type n'est jamais remplace tout seul
SKIP = {"", "document", "aucun", "inconnu", "sans titre", "en attente"}
MAX_LEN = 120


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _schema(self):
    if getattr(self, "_g16_ok", False):
        return
    c = self.conn
    c.execute("CREATE TABLE IF NOT EXISTS memo_values (field TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, uses INTEGER DEFAULT 0, last TEXT, PRIMARY KEY(field, key))")
    c.execute("CREATE TABLE IF NOT EXISTS memo_alias (field TEXT NOT NULL, raw_key TEXT NOT NULL, raw TEXT NOT NULL, value TEXT NOT NULL, uses INTEGER DEFAULT 0, last TEXT, PRIMARY KEY(field, raw_key))")
    c.commit()
    self._g16_ok = True


@_ext
def memo_remember(self, field, value, n=1, commit=True):
    """Memorise une valeur saisie (ignore le vide, les valeurs par defaut et les textes trop longs)."""
    _schema(self)
    v = clean(value or ""); k = fold(v)
    if field not in FIELD_LABELS or not v or k in SKIP or len(v) > MAX_LEN:
        return False
    now = _now()
    self.conn.execute("INSERT INTO memo_values(field, key, value, uses, last) VALUES (?,?,?,?,?) ON CONFLICT(field, key) DO UPDATE SET uses = uses + ?, last = ?, value = ?",
                      (field, k, v, n, now, n, now, v))
    if commit:
        self.conn.commit()
    return True


def _alias_update(self, field, raw, final, applied=False):
    rr, ff = clean(raw or ""), clean(final or "")
    rk, fk = fold(rr), fold(ff)
    if not rk or rk in SKIP or len(rr) > MAX_LEN or not fk or fk in SKIP:
        return
    cur = self.conn.execute("SELECT value, uses FROM memo_alias WHERE field=? AND raw_key=?", (field, rk)).fetchone()
    if rk == fk:
        if cur:                                                  # l'utilisateur a retabli la lecture d'origine : la correction est oubliee
            self.conn.execute("DELETE FROM memo_alias WHERE field=? AND raw_key=?", (field, rk))
        return
    if cur and fold(cur[0]) == fk:
        self.conn.execute("UPDATE memo_alias SET uses = uses + 1, last = ? WHERE field=? AND raw_key=?", (_now(), field, rk))
    else:
        self.conn.execute("INSERT OR REPLACE INTO memo_alias(field, raw_key, raw, value, uses, last) VALUES (?,?,?,?,1,?)", (field, rk, rr, ff, _now()))


@_ext
def memo_remember_document(self, v, a=None):
    """Appele quand un document est classe : v = valeurs validees, a = lecture d'origine (pour apprendre les corrections)."""
    _schema(self)
    f_ = v.get("fields") or {}
    n = 0
    for k, val in (("title", v.get("title")), ("doc_type", v.get("doc_type")), ("issuer", v.get("issuer")), ("client", f_.get("client")), ("subject", v.get("subject"))):
        n += bool(self.memo_remember(k, val, commit=False))
    for t in re.split(r"[,;]", v.get("tags") or ""):
        n += bool(self.memo_remember("tags", t, commit=False))
    if a:
        raws = a.get("memo_raw") or {}
        a_f = a.get("fields") if isinstance(a.get("fields"), dict) else {}
        cur = {"issuer": a.get("issuer"), "client": a_f.get("client")}
        fin = {"issuer": v.get("issuer"), "client": f_.get("client")}
        for k in ALIAS_FIELDS:
            _alias_update(self, k, raws.get(k) or cur.get(k), fin.get(k), applied=k in raws)
    self.conn.commit()
    return n


@_ext
def memo_apply(self, a):
    """Applique les corrections apprises a une lecture (emetteur, client). Retourne les messages a afficher."""
    notes = []
    try:
        _schema(self)
        raws = {}
        a_f = a.get("fields") if isinstance(a.get("fields"), dict) else None
        for k in ALIAS_FIELDS:
            cur = a.get(k) if k != "client" else (a_f or {}).get("client")
            rk = fold(clean(cur or ""))
            if not rk or rk in SKIP:
                continue
            r = self.conn.execute("SELECT value, uses FROM memo_alias WHERE field=? AND raw_key=?", (k, rk)).fetchone()
            if not r or fold(r[0]) == rk:
                continue
            if k == "client":
                a_f["client"] = r[0]
            else:
                a[k] = r[0]
            raws[k] = cur
            notes.append(f"{ALIAS_LABELS[k]} « {cur} » remplacé par « {r[0]} » (correction déjà faite {r[1]} fois)")
        if raws:
            a["memo_raw"] = {**(a.get("memo_raw") or {}), **raws}
            a["memo_notes"] = notes
        elif a.get("memo_notes"):
            notes = list(a["memo_notes"])
    except Exception:
        log_exception("Mémoire de saisie : corrections")
    return notes


@_ext
def memo_suggest(self, field, prefix="", limit=15):
    """Valeurs deja utilisees pour ce champ : celles qui commencent par la saisie d'abord, puis celles qui la contiennent ; les plus utilisees en premier."""
    _schema(self)
    q = fold(clean(prefix or ""))
    rows = self.conn.execute("SELECT value, key FROM memo_values WHERE field=? ORDER BY uses DESC, last DESC LIMIT 2000", (field,)).fetchall()
    if q:
        out = [r[0] for r in rows if r[1].startswith(q)] + [r[0] for r in rows if q in r[1] and not r[1].startswith(q)]
    else:
        out = [r[0] for r in rows]
    return out[:limit]


@_ext
def memo_search_remember(self, q):
    q = clean(q or "")
    if len(q) < 3 or len(q) > 80:
        return False
    return self.memo_remember("search", q)


@_ext
def memo_search_terms(self, limit=800):
    """Liste pour les champs de recherche : dernieres recherches, puis emetteurs, types, clients, etiquettes, sujets, titres."""
    _schema(self)
    seen, out = set(), []

    def add(rows):
        for r in rows:
            k = fold(r[0])
            if k and k not in seen:
                seen.add(k); out.append(r[0])
    add(self.conn.execute("SELECT value FROM memo_values WHERE field='search' ORDER BY last DESC LIMIT 60"))
    for f in ("issuer", "doc_type", "client", "tags", "subject", "title"):
        add(self.conn.execute("SELECT value FROM memo_values WHERE field=? ORDER BY uses DESC, last DESC LIMIT 200", (f,)))
    return out[:limit]


@_ext
def memo_backfill(self, force=False):
    """Remplit la memoire avec les documents deja classes (une fois ; force=True : recalcul, recherches et corrections conservees)."""
    _schema(self)
    flag = self.conn.execute("SELECT 1 FROM memo_values WHERE field='_meta' AND key='backfill'").fetchone()
    if flag and not force:
        return 0
    if force:
        self.conn.execute("DELETE FROM memo_values WHERE field IN ('title','doc_type','issuer','client','tags','subject')")
    n = 0
    for r in self.conn.execute("SELECT title, doc_type, issuer, fields_json FROM documents WHERE status='classé'").fetchall():
        try:
            cl = (json.loads(r[3] or "{}") or {}).get("client")
        except Exception:
            cl = None
        for k, val in (("title", r[0]), ("doc_type", r[1]), ("issuer", r[2]), ("client", cl)):
            n += bool(self.memo_remember(k, val, commit=False))
    try:
        for t in self.tag_all():
            self.memo_remember("tags", t["name"], max(1, t["n"] or 1), commit=False)
        for s in self.subject_all():
            self.memo_remember("subject", s["name"], max(1, s["n"] or 1), commit=False)
    except Exception:
        log_exception("Mémoire de saisie : étiquettes et sujets")
    self.conn.execute("INSERT OR REPLACE INTO memo_values(field, key, value, uses, last) VALUES ('_meta','backfill','1',1,?)", (_now(),))
    self.conn.commit()
    return n


@_ext
def memo_list(self, field, q="", limit=500):
    _schema(self)
    k = fold(clean(q or ""))
    rows = self.conn.execute("SELECT value, key, uses, last FROM memo_values WHERE field=? ORDER BY uses DESC, last DESC", (field,)).fetchall()
    return [{"value": r[0], "uses": r[2], "last": r[3]} for r in rows if not k or k in r[1]][:limit]


@_ext
def memo_forget(self, field, value):
    _schema(self)
    self.conn.execute("DELETE FROM memo_values WHERE field=? AND key=?", (field, fold(clean(value or ""))))
    self.conn.commit()


@_ext
def memo_alias_list(self):
    _schema(self)
    return [{"field": r[0], "raw": r[1], "value": r[2], "uses": r[3]} for r in self.conn.execute("SELECT field, raw, value, uses FROM memo_alias ORDER BY uses DESC, last DESC")]


@_ext
def memo_alias_forget(self, field, raw):
    _schema(self)
    self.conn.execute("DELETE FROM memo_alias WHERE field=? AND raw_key=?", (field, fold(clean(raw or ""))))
    self.conn.commit()


@_ext
def memo_stats(self):
    _schema(self)
    out = {k: self.conn.execute("SELECT COUNT(*) FROM memo_values WHERE field=?", (k,)).fetchone()[0] for k in FIELD_LABELS}
    out["alias"] = self.conn.execute("SELECT COUNT(*) FROM memo_alias").fetchone()[0]
    return out


_orig_insert_document = core.Database.insert_document


def _insert_document(self, a, v, status):
    r = _orig_insert_document(self, a, v, status)
    try:
        if status == "classé":
            self.memo_remember_document(v, a)
    except Exception:
        log_exception("Mémoire de saisie : document classé")
    return r


core.Database.insert_document = _insert_document

_orig_update_document = core.Database.update_document


def _update_document(self, doc_id, **kw):
    _orig_update_document(self, doc_id, **kw)
    try:
        for f in ("title", "doc_type", "issuer"):
            if f in kw:
                self.memo_remember(f, kw[f])
        if kw.get("fields_json"):
            self.memo_remember("client", (json.loads(kw["fields_json"]) or {}).get("client"))
    except Exception:
        log_exception("Mémoire de saisie : document modifié")


core.Database.update_document = _update_document
