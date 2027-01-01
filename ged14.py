# -*- coding: utf-8 -*-
"""Archiveo 14 - modules ajoutes (hors de core.py pour garder les fichiers existants lisibles) :
- confiance par champ et classement automatique des documents surs, controles de coherence, file « a controler » ;
- trous dans les series (fiches de paie, factures mensuelles) ;
- historique, restauration, fusion, export / import des styles, fiabilite des styles ;
- syntheses mensuelles, export comptable ;
- controle d'integrite de l'archive, export d'un corpus de test.
Ce module s'ajoute a core.Database (import en fin de core.py)."""
import base64, calendar, csv, gzip, hashlib, json, os, re, shutil, sqlite3, threading, time
from datetime import date, datetime, timedelta
from pathlib import Path

import core
from core import _ext, log, log_exception, fold, clean, _amount_float, _same_amount, is_payslip

TRUST_FIELDS = ("date", "issuer", "number", "amount", "client")
FIELD_FR = {"date": "la date", "issuer": "l'émetteur", "number": "le numéro", "amount": "la valeur finale", "client": "le client"}


def _schema(self):
    if getattr(self, "_g14_ok", False):
        return
    c = self.conn
    c.execute("CREATE TABLE IF NOT EXISTS field_trust (template_id INTEGER, field TEXT, ok INTEGER DEFAULT 0, ko INTEGER DEFAULT 0, streak INTEGER DEFAULT 0, last TEXT, PRIMARY KEY(template_id, field))")
    c.execute("CREATE TABLE IF NOT EXISTS auto_review (doc_id INTEGER PRIMARY KEY, ts TEXT, reviewed INTEGER DEFAULT 0, sample INTEGER DEFAULT 0, note TEXT DEFAULT '')")
    c.execute("CREATE TABLE IF NOT EXISTS template_history (id INTEGER PRIMARY KEY AUTOINCREMENT, template_id INTEGER, ts TEXT, reason TEXT, state_hash TEXT, state_json TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_thist ON template_history(template_id, id)")
    c.execute("CREATE TABLE IF NOT EXISTS type_alias (alias TEXT PRIMARY KEY, canonical TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS type_category (type_fold TEXT PRIMARY KEY, doc_type TEXT, category TEXT)")
    try:
        c.execute("ALTER TABLE documents ADD COLUMN stored_sha TEXT")
    except Exception:
        pass
    c.commit()
    self._g14_ok = True


core.Database._g14_schema = _schema

_orig_init = core.Database.__init__


def _init_with_schema(self, *a, **k):
    try:
        apply_pending_restore()
    except Exception:
        log_exception("Application du point de restauration")
    _orig_init(self, *a, **k)
    try:
        self._g14_schema()
        purge_trash()
    except Exception:
        log_exception("Schema Archiveo 14")


core.Database.__init__ = _init_with_schema


def _meta_get(self, key, default=""):
    self._g14_schema()
    r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def _meta_set(self, key, value):
    self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?,?)", (key, str(value)))
    self.conn.commit()


core.Database.meta_get, core.Database.meta_set = _meta_get, _meta_set


# ================================================================== 1. CONFIANCE PAR CHAMP ET CLASSEMENT AUTOMATIQUE
def _same(field, a, b):
    if field == "date":
        return str(a)[:10] == str(b)[:10]
    if field == "amount":
        return _same_amount(a, b)
    return fold(a) == fold(b)


@_ext
def record_trust(self, a, vals):
    """Apres validation : compare ce que l'analyse proposait a ce que vous avez valide, champ par champ, pour le style reconnu (serie de lectures justes)."""
    self._g14_schema()
    tid = (a or {}).get("template_id")
    if not tid:
        return
    prop = {"date": a.get("date"), "issuer": a.get("issuer"), "number": a.get("number"), "amount": a.get("amount"), "client": (a.get("fields") or {}).get("client", "")}
    fin = {"date": vals.get("date"), "issuer": vals.get("issuer"), "number": vals.get("number"), "amount": vals.get("amount"), "client": (vals.get("fields") or {}).get("client", "")}
    now = datetime.now().isoformat(timespec="seconds")
    for f in TRUST_FIELDS:
        p, v = str(prop[f] or "").strip(), str(fin[f] or "").strip()
        if not p and not v:
            continue
        ok = bool(p) and _same(f, p, v)
        self.conn.execute("INSERT OR IGNORE INTO field_trust(template_id, field) VALUES (?,?)", (tid, f))
        if ok:
            self.conn.execute("UPDATE field_trust SET ok=ok+1, streak=streak+1, last=? WHERE template_id=? AND field=?", (now, tid, f))
        else:
            self.conn.execute("UPDATE field_trust SET ko=ko+1, streak=0, last=? WHERE template_id=? AND field=?", (now, tid, f))
    self.conn.commit()


@_ext
def trust_of(self, tid, field):
    self._g14_schema()
    r = self.conn.execute("SELECT ok, ko, streak FROM field_trust WHERE template_id=? AND field=?", (tid, field)).fetchone()
    ok, ko, st = (r["ok"], r["ko"], r["streak"]) if r else (0, 0, 0)
    return {"ok": ok, "ko": ko, "streak": st, "rate": (ok / float(ok + ko)) if ok + ko else 0.0}


def _line_amount(line):
    v = core.amount_from_text(line)
    return _amount_float(v) if v else None


def coherence_issues(text, doc_type, amount, date_iso="", today=None):
    """Controles de coherence : [messages]. Net superieur au brut (fiche de paie), HT + TVA different du TTC (facture), valeur nulle ou demesuree, date dans le futur ou trop ancienne."""
    today = today or date.today()
    out = []
    lines = [(fold(l), l) for l in (text or "").splitlines() if l.strip()]
    net = _amount_float(amount) if amount else None
    if is_payslip(doc_type) and net:
        brut = None
        for f, raw in lines:
            if re.search(r"\b(?:salaire\s+brut|total\s+brut|brut\s+total|brut)\b", f) and "net" not in f.split("brut")[0][-6:]:
                v = _line_amount(raw)
                if v and v > 0:
                    brut = v if brut is None else max(brut, v)
        if brut and net > brut * 1.0001:
            out.append(f"le net ({net:,.2f}) dépasse le brut ({brut:,.2f})".replace(",", " "))
    if fold(doc_type or "") in ("facture", "avoir", "devis"):
        ht = tva = ttc = None
        for f, raw in lines:
            v = _line_amount(raw)
            if v is None:
                continue
            if re.search(r"\b(?:total|montant|sous.?total)\s+h\.?t\.?\b|\btotal\s+hors\s+taxe", f):
                ht = v
            elif re.search(r"\b(?:total|montant)\s+(?:de\s+la\s+)?tva\b|\btotal\s+t\.?v\.?a\b", f):
                tva = v
            elif re.search(r"\b(?:total|montant)\s+t\.?t\.?c\.?\b|\bnet\s+a\s+payer\b", f):
                ttc = v
        if ht is not None and tva is not None and ttc is not None and abs(ht + tva - ttc) > 0.05:
            out.append(f"HT ({ht:,.2f}) + TVA ({tva:,.2f}) ≠ TTC ({ttc:,.2f})".replace(",", " "))
    if net is not None and (net <= 0 or net > 10_000_000):
        out.append("valeur finale nulle ou démesurée")
    if date_iso and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date_iso)[:10]):
        try:
            d = date.fromisoformat(str(date_iso)[:10])
            if d > today + timedelta(days=31):
                out.append(f"date dans le futur ({d:%d/%m/%Y})")
            elif d.year < 1950:
                out.append(f"date trop ancienne ({d:%d/%m/%Y})")
        except ValueError:
            out.append("date illisible")
    return out


core.coherence_issues = coherence_issues


@_ext
def auto_decision(self, a, min_streak=5, min_rate=0.95, min_score=0.9, sample_every=10, today=None, count=True):
    """Ce document peut-il etre classe sans validation ? {'auto': bool, 'reasons': [...], 'issues': [...]}. Exige un style reconnu, des champs tous sürs (série de lectures justes),
    aucune incoherence, aucun doublon possible ; un document sur `sample_every` est quand meme soumis a validation (controle par echantillon)."""
    self._g14_schema()
    issues = []
    no = lambda r: {"auto": False, "reasons": [r], "issues": issues}
    tid = a.get("template_id")
    if not tid or a.get("status") != "known":
        return no("style non reconnu")
    if (a.get("template_score") or 0) < min_score:
        return no("reconnaissance du style insuffisante")
    if a.get("low_conf"):
        return no("scan de mauvaise qualité")
    dtype = a.get("doc_type") or ""
    client = (a.get("fields") or {}).get("client", "")
    need = [("date", a.get("date")), ("issuer", a.get("issuer"))]
    if dtype in core.AMOUNT_TYPES:
        need.append(("amount", a.get("amount")))
    if is_payslip(dtype):
        need.append(("client", client))
    for f, val in need:
        if not str(val or "").strip():
            return no(f"{FIELD_FR[f]} introuvable")
        t = self.trust_of(tid, f)
        if t["streak"] < min_streak or t["ok"] < min_streak or t["rate"] < min_rate:
            return no(f"lecture de {FIELD_FR[f]} pas encore assez fiable ({t['streak']} justes d'affilée)")
    issues.extend(coherence_issues(a.get("text", ""), dtype, a.get("amount"), a.get("date"), today))
    if issues:
        return no("incohérence : " + " ; ".join(issues))
    try:
        ex = self.find_existing(a)
    except Exception:
        ex = None
    if ex:
        return no("doublon possible d'un document déjà archivé")
    if sample_every and count:
        n = int(self.meta_get("auto_counter", "0") or 0) + 1
        self.meta_set("auto_counter", n)
        if n % int(sample_every) == 0:
            return no("contrôle par échantillon")
    return {"auto": True, "reasons": ["tous les champs sont sûrs"], "issues": []}


@_ext
def auto_mark(self, doc_id, note=""):
    self._g14_schema()
    self.conn.execute("INSERT OR REPLACE INTO auto_review(doc_id, ts, reviewed, sample, note) VALUES (?,?,0,0,?)", (doc_id, datetime.now().isoformat(timespec="seconds"), note))
    self.conn.commit()


@_ext
def auto_pending(self, limit=1000):
    self._g14_schema()
    return self.conn.execute("SELECT d.id, d.title, d.issuer, d.doc_type, d.doc_date, d.amount, d.template_id, d.stored_path, a.ts FROM auto_review a JOIN documents d ON d.id=a.doc_id "
                             "WHERE a.reviewed=0 ORDER BY a.ts DESC LIMIT ?", (limit,)).fetchall()


@_ext
def auto_pending_count(self):
    self._g14_schema()
    return self.conn.execute("SELECT COUNT(*) FROM auto_review a JOIN documents d ON d.id=a.doc_id WHERE a.reviewed=0").fetchone()[0]


@_ext
def auto_review_accept(self, ids):
    """Vous avez controle ces documents classes automatiquement : ils sont confirmes (et renforcent la confiance du style)."""
    self._g14_schema()
    now = datetime.now().isoformat(timespec="seconds"); n = 0
    for i in ids:
        r = self.conn.execute("SELECT template_id, doc_date, issuer, number, amount, fields_json FROM documents WHERE id=?", (i,)).fetchone()
        if not r:
            continue
        n += self.conn.execute("UPDATE auto_review SET reviewed=1, note='confirmé' WHERE doc_id=? AND reviewed=0", (i,)).rowcount
        if r["template_id"]:
            try:
                cl = (json.loads(r["fields_json"] or "{}").get("client") or "")
            except ValueError:
                cl = ""
            for f, v in (("date", r["doc_date"]), ("issuer", r["issuer"]), ("number", r["number"]), ("amount", r["amount"]), ("client", cl)):
                if str(v or "").strip():
                    self.conn.execute("INSERT OR IGNORE INTO field_trust(template_id, field) VALUES (?,?)", (r["template_id"], f))
                    self.conn.execute("UPDATE field_trust SET ok=ok+1, streak=streak+1, last=? WHERE template_id=? AND field=?", (now, r["template_id"], f))
    self.conn.commit()
    return n


@_ext
def note_correction(self, doc_id, field):
    """Un champ d'un document classe a ete corrige apres coup : la confiance du style pour ce champ retombe (serie remise a zero) et le controle est clos."""
    self._g14_schema()
    r = self.conn.execute("SELECT template_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    f = {"amount": "amount", "date": "date", "issuer": "issuer", "number": "number", "client": "client"}.get(field)
    if r and r["template_id"] and f:
        self.conn.execute("INSERT OR IGNORE INTO field_trust(template_id, field) VALUES (?,?)", (r["template_id"], f))
        self.conn.execute("UPDATE field_trust SET ko=ko+1, streak=0, last=? WHERE template_id=? AND field=?", (datetime.now().isoformat(timespec="seconds"), r["template_id"], f))
    self.conn.execute("UPDATE auto_review SET reviewed=1, note=? WHERE doc_id=? AND reviewed=0", (f"corrigé ({field})", doc_id))
    self.conn.commit()


def _wrap_correction(name, getter):
    orig = getattr(core.Database, name)

    def w(self, doc_id, *args, **kw):
        before = None
        try:
            before = getter(self, doc_id, args)
        except Exception:
            pass
        res = orig(self, doc_id, *args, **kw)
        try:
            field, old, new = before if before else (None, None, None)
            if field:
                after = getter(self, doc_id, args, after=True)
                if after and str(after[1] or "") != str(old or ""):
                    self.note_correction(doc_id, field)
        except Exception:
            log_exception("Confiance apres correction")
        return res
    w.__name__ = name
    setattr(core.Database, name, w)


def _cur_field(self, doc_id, args, after=False):
    field = args[0] if len(args) > 1 else None
    if field is None:
        return None
    col = {"amount": "amount", "number": "number", "issuer": "issuer"}.get(field)
    if col:
        r = self.conn.execute(f"SELECT {col} FROM documents WHERE id=?", (doc_id,)).fetchone()
        return (field, r[0] if r else "", None)
    if field == "client":
        r = self.conn.execute("SELECT fields_json FROM documents WHERE id=?", (doc_id,)).fetchone()
        try:
            return (field, json.loads(r[0] or "{}").get("client", ""), None)
        except Exception:
            return (field, "", None)
    return None


def _cur_date(self, doc_id, args, after=False):
    r = self.conn.execute("SELECT doc_date FROM documents WHERE id=?", (doc_id,)).fetchone()
    return ("date", r[0] if r else "", None)


_wrap_correction("correct_doc_field", _cur_field)
_wrap_correction("correct_doc_date", _cur_date)


# ================================================================== 2. TROUS DANS LES SERIES
def _midx(y, m):
    return int(y) * 12 + int(m) - 1


def _mlabel(i):
    return f"{i // 12}-{i % 12 + 1:02d}"


def _payslip_suffix(dt):
    """« Fiche de paie Sonia Laurent » -> « Sonia Laurent » (certains types contiennent le nom de la personne)."""
    return re.sub(r"(?i)^\s*(fiche|bulletin)s?\s+de\s+(paie|paye|salaire)s?\s*[-·:]?\s*", "", dt or "").strip()


def _pgroup(db, raw, dt):
    """(cle, libelle) de la personne d'une fiche de paie : client saisi, sinon nom contenu dans le type ; les noms lies (nom de jeune fille / nom actuel) donnent la meme cle."""
    name = (raw or "").strip() or _payslip_suffix(dt)
    f = getattr(db, "person_group", None)
    if f:
        try:
            return f(name)
        except Exception:
            pass
    return fold(name), name


@_ext
def find_gaps(self, min_docs=4, doc_types=None):
    """Mois manquants AU MILIEU d'une serie reguliere (fiches de paie : toujours ; autres documents : serie mensuelle reguliere). [{'issuer','doc_type','client','n','first','last','missing'}]."""
    rows = self.conn.execute("SELECT issuer, doc_type, doc_date, year, month, fields_json FROM documents WHERE status='classé' AND COALESCE(issuer,'')<>''").fetchall()
    groups = {}
    for r in rows:
        dt = r["doc_type"] or ""
        if doc_types and dt not in doc_types:
            continue
        iso = str(r["doc_date"] or "")[:7]
        if re.fullmatch(r"\d{4}-\d{2}", iso):
            y, mo = iso.split("-")
        elif re.fullmatch(r"\d{4}", str(r["year"] or "")) and re.fullmatch(r"\d{1,2}", str(r["month"] or "")):
            y, mo = r["year"], r["month"]
        else:
            continue
        if not 1 <= int(mo) <= 12:
            continue
        cl, lab = "", ""
        if is_payslip(dt):
            try:
                raw = json.loads(r["fields_json"] or "{}").get("client") or ""
            except ValueError:
                raw = ""
            cl, lab = _pgroup(self, raw, dt)
            dt = "Fiche de paie"                                  # « Fiche de paie Laurent » et « Fiche de paie » forment une seule serie
        groups.setdefault((fold(r["issuer"]), dt, cl), {"issuer": r["issuer"], "months": set(), "client": lab})["months"].add(_midx(y, mo))
    out = []
    for (fi, dt, cl), g in groups.items():
        ms = sorted(g["months"])
        if len(ms) < min_docs:
            continue
        span = ms[-1] - ms[0] + 1
        miss = [i for i in range(ms[0], ms[-1] + 1) if i not in g["months"]]
        if not miss or span > 600:
            continue
        if not is_payslip(dt):
            steps = [b - a for a, b in zip(ms, ms[1:])]
            if sum(1 for s in steps if s == 1) / float(len(steps)) < 0.7:
                continue
        elif len(miss) > 0.6 * span:
            continue
        out.append({"issuer": g["issuer"], "doc_type": dt, "client": g.get("client") or cl, "n": len(ms), "first": _mlabel(ms[0]), "last": _mlabel(ms[-1]), "missing": [_mlabel(i) for i in miss]})
    return sorted(out, key=lambda x: (-len(x["missing"]), x["issuer"]))


# ================================================================== 3. STYLES : HISTORIQUE, RESTAURATION, FUSION, ECHANGE, FIABILITE
_VOLATILE = {"updated", "last", "id"}


def _tpl_state(conn, tid):
    t = conn.execute("SELECT * FROM templates WHERE id=?", (tid,)).fetchone()
    if not t:
        return None
    zones = []
    for z in conn.execute("SELECT * FROM zones WHERE template_id=?", (tid,)):
        d = dict(z)
        d["logo_png"] = base64.b64encode(d["logo_png"]).decode("ascii") if d.get("logo_png") else None
        d.pop("id", None)
        zones.append(d)
    scopes = core._style_scopes(conn, tid)
    q = ",".join("?" * len(scopes))
    votes = [dict(r) for r in conn.execute(f"SELECT * FROM zone_votes WHERE scope IN ({q})", scopes)]
    stats = [dict(r) for r in conn.execute(f"SELECT * FROM zone_stats WHERE scope IN ({q})", scopes)]
    keys = [str(tid)] + sorted({fold(r["issuer"]) for r in conn.execute("SELECT DISTINCT issuer FROM documents WHERE template_id=?", (tid,)) if r["issuer"]})
    qk = ",".join("?" * len(keys))
    hints = [dict(r) for r in conn.execute(f"SELECT * FROM field_hints WHERE field='amount' AND key IN ({qk})", keys)]
    anti = [dict(r) for r in conn.execute(f"SELECT * FROM field_antihints WHERE field='amount' AND key IN ({qk})", keys)]
    return {"template": dict(t), "zones": zones, "votes": votes, "stats": stats, "hints": hints, "anti": anti}


def _state_hash(st):
    def clean_(o):
        if isinstance(o, dict):
            return {k: clean_(v) for k, v in o.items() if k not in _VOLATILE}
        if isinstance(o, list):
            return [clean_(x) for x in o]
        return o
    return hashlib.sha1(json.dumps(clean_(st), sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


@_ext
def style_snapshot(self, tid, reason=""):
    """Copie de l'etat complet d'un style (infos, zones et logo, signatures, emplacements et libelles appris). Sans effet si rien n'a change depuis la derniere copie."""
    self._g14_schema()
    st = _tpl_state(self.conn, tid)
    if not st:
        return None
    h = _state_hash(st)
    last = self.conn.execute("SELECT state_hash FROM template_history WHERE template_id=? ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
    if last and last["state_hash"] == h:
        return None
    hid = self.conn.execute("INSERT INTO template_history(template_id, ts, reason, state_hash, state_json) VALUES (?,?,?,?,?)",
                            (tid, datetime.now().isoformat(timespec="seconds"), reason, h, json.dumps(st, ensure_ascii=False, default=str))).lastrowid
    self.conn.execute("DELETE FROM template_history WHERE template_id=? AND id NOT IN (SELECT id FROM template_history WHERE template_id=? ORDER BY id DESC LIMIT 40)", (tid, tid))
    self.conn.commit()
    return hid


@_ext
def style_history(self, tid):
    self._g14_schema()
    return [dict(r) for r in self.conn.execute("SELECT id, ts, reason FROM template_history WHERE template_id=? ORDER BY id DESC", (tid,))]


def _apply_state(self, st, tid):
    conn = self.conn
    t = st["template"]
    cols = [k for k in t if k != "id"]
    if conn.execute("SELECT 1 FROM templates WHERE id=?", (tid,)).fetchone():
        conn.execute("UPDATE templates SET " + ", ".join(f"{k}=?" for k in cols) + " WHERE id=?", [t[k] for k in cols] + [tid])
    else:
        conn.execute("INSERT INTO templates(id, " + ", ".join(cols) + ") VALUES (?," + ",".join("?" * len(cols)) + ")", [tid] + [t[k] for k in cols])
    conn.execute("DELETE FROM zones WHERE template_id=?", (tid,))
    for z in st["zones"]:
        conn.execute("INSERT INTO zones(template_id,field,label,x0,y0,x1,y1,logo_hash,logo_png,page) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (tid, z["field"], z["label"], z["x0"], z["y0"], z["x1"], z["y1"], z.get("logo_hash"), base64.b64decode(z["logo_png"]) if z.get("logo_png") else None, int(z.get("page") or 0)))
    scopes = core._style_scopes(conn, tid) if conn.execute("SELECT 1 FROM templates WHERE id=?", (tid,)).fetchone() else [f"t{tid}"]
    for sc in set(scopes) | {v["scope"] for v in st["votes"]}:
        conn.execute("DELETE FROM zone_votes WHERE scope=? AND field='amount'", (sc,)); conn.execute("DELETE FROM zone_stats WHERE scope=? AND field='amount'", (sc,))
    for v in st["votes"]:
        conn.execute("INSERT INTO zone_votes(scope,field,page,x0,y0,x1,y1,label,col,votes,updated) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (v["scope"], v["field"], v["page"], v["x0"], v["y0"], v["x1"], v["y1"], v["label"], v.get("col") or 0, v["votes"], v.get("updated")))
    for s in st["stats"]:
        conn.execute("INSERT OR REPLACE INTO zone_stats(scope,field,ok,ko,streak,last) VALUES (?,?,?,?,?,?)", (s["scope"], s["field"], s["ok"], s["ko"], s["streak"], s.get("last")))
    keys = {str(tid)} | {h["key"] for h in st["hints"] + st["anti"]}
    for k in keys:
        conn.execute("DELETE FROM field_hints WHERE field='amount' AND key=?", (k,)); conn.execute("DELETE FROM field_antihints WHERE field='amount' AND key=?", (k,))
    for h in st["hints"]:
        conn.execute("INSERT OR REPLACE INTO field_hints(scope,key,field,hint,n) VALUES (?,?,?,?,?)", (h["scope"], h["key"], h["field"], h["hint"], h["n"]))
    for h in st["anti"]:
        conn.execute("INSERT OR REPLACE INTO field_antihints(scope,key,field,hint,n) VALUES (?,?,?,?,?)", (h["scope"], h["key"], h["field"], h["hint"], h["n"]))
    conn.commit()


@_ext
def style_restore(self, hist_id):
    """Remet un style dans l'etat d'une copie de l'historique (une copie « avant restauration » est faite d'abord : la restauration est elle-meme reversible)."""
    self._g14_schema()
    r = self.conn.execute("SELECT template_id, state_json, ts, reason FROM template_history WHERE id=?", (hist_id,)).fetchone()
    if not r:
        return False
    tid, st = r["template_id"], json.loads(r["state_json"])
    self.style_snapshot(tid, f"Avant restauration de la copie du {r['ts'][:16].replace('T', ' ')}")
    _apply_state(self, st, tid)
    self.refresh_learned()
    core.HINTS, core.ANTI = self.all_hints(), self.all_hints(anti=True)
    self.log_action("style", None, f"Style #{tid} restauré (copie du {r['ts'][:16]} : {r['reason']})")
    return True


@_ext
def merge_templates(self, keep, drop):
    """Fusionne le style `drop` dans le style `keep` : documents, zones manquantes, mises en page, emplacements appris, confiance et libelles. `drop` est ensuite supprime (reversible par l'historique)."""
    self._g14_schema()
    if keep == drop or not self.template_get(keep) or not self.template_get(drop):
        return {}
    self.style_snapshot(keep, "Avant fusion"); self.style_snapshot(drop, "Avant fusion (style absorbé)")
    k, d = self.template_get(keep), self.template_get(drop)
    out = {"documents": self.conn.execute("UPDATE documents SET template_id=? WHERE template_id=?", (keep, drop)).rowcount, "zones": 0}
    have = {z["field"] for z in k["zones"]}
    for z in d["zones"]:
        if z["field"] not in have or z["field"] == "autre":
            self.conn.execute("INSERT INTO zones(template_id,field,label,x0,y0,x1,y1,logo_hash,logo_png,page) VALUES (?,?,?,?,?,?,?,?,?,?)",
                              (keep, z["field"], z["label"], z["x0"], z["y0"], z["x1"], z["y1"], z.get("logo_hash"), z.get("logo_png"), int(z.get("page") or 0))); out["zones"] += 1
    def js(s):
        try:
            return json.loads(s or "[]")
        except ValueError:
            return []
    hashes = []
    for h in js(k.get("page_hashes")) + js(d.get("page_hashes")) + [k.get("page_hash") or "", d.get("page_hash") or ""]:
        if h and h not in hashes:
            hashes.append(h)
    sig = k.get("label_sig") if js(k.get("label_sig")) else d.get("label_sig")
    self.conn.execute("UPDATE templates SET page_hashes=?, label_sig=?, sig_samples=?, pages_sig=COALESCE(NULLIF(pages_sig,''),?), issuer_name=COALESCE(NULLIF(issuer_name,''),?) WHERE id=?",
                      (json.dumps(hashes[-core.MAX_LAYOUT_VARIANTS:]), sig or "[]", int(k.get("sig_samples") or 0) + int(d.get("sig_samples") or 0), d.get("pages_sig") or "", d.get("issuer_name") or "", keep))
    self.conn.execute("UPDATE zone_votes SET scope=? WHERE scope=?", (f"t{keep}", f"t{drop}"))
    self.conn.execute("DELETE FROM zone_stats WHERE scope=?", (f"t{drop}",))
    self.conn.execute("UPDATE OR IGNORE field_hints SET key=? WHERE scope='style' AND key=?", (str(keep), str(drop)))
    self.conn.execute("UPDATE OR IGNORE field_antihints SET key=? WHERE scope='style' AND key=?", (str(keep), str(drop)))
    for r in self.conn.execute("SELECT field, ok, ko, streak FROM field_trust WHERE template_id=?", (drop,)).fetchall():
        self.conn.execute("INSERT OR IGNORE INTO field_trust(template_id, field) VALUES (?,?)", (keep, r["field"]))
        self.conn.execute("UPDATE field_trust SET ok=ok+?, ko=ko+?, streak=MIN(streak, ?) WHERE template_id=? AND field=?", (r["ok"], r["ko"], r["streak"], keep, r["field"]))
    self.conn.execute("DELETE FROM field_trust WHERE template_id=?", (drop,))
    self.conn.commit()
    self.conn.execute("DELETE FROM zones WHERE template_id=?", (drop,)); self.conn.execute("DELETE FROM templates WHERE id=?", (drop,)); self.conn.commit()
    self.refresh_learned()
    core.HINTS, core.ANTI = self.all_hints(), self.all_hints(anti=True)
    self.log_action("style", None, f"Styles fusionnés : #{drop} absorbé par #{keep} ({out})")
    return out


@_ext
def export_templates(self, ids, dest):
    """Fichier .json de styles (zones, logos, signatures, emplacements et libelles appris) pour les copier sur un autre ordinateur."""
    data = {"archiveo_styles": 1, "exported": datetime.now().isoformat(timespec="seconds"), "styles": []}
    for tid in ids:
        st = _tpl_state(self.conn, tid)
        if st:
            st["votes"] = [v for v in st["votes"] if v["scope"] == f"t{tid}"]
            st["hints"] = [h for h in st["hints"] if h["scope"] == "style"]; st["anti"] = [h for h in st["anti"] if h["scope"] == "style"]
            st["stats"] = []
            data["styles"].append(st)
    Path(dest).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return len(data["styles"])


@_ext
def import_templates(self, src):
    """Importe des styles exportes : chacun devient un NOUVEAU style (nom suffixe si deja pris). Retourne les identifiants crees."""
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    if data.get("archiveo_styles") != 1:
        raise ValueError("Ce fichier n'est pas un export de styles Archiveo.")
    names = {r[0] for r in self.conn.execute("SELECT name FROM templates")}
    new_ids = []
    for st in data["styles"]:
        t = dict(st["template"]); t.pop("id", None)
        name = t.get("name") or "Style importé"
        if name in names:
            name += " (importé)"
            while name in names:
                name += " +"
        names.add(name); t["name"] = name
        cols = list(t)
        tid = self.conn.execute("INSERT INTO templates(" + ", ".join(cols) + ") VALUES (" + ",".join("?" * len(cols)) + ")", [t[k] for k in cols]).lastrowid
        stx = dict(st); stx["template"] = dict(t, id=tid)
        stx["votes"] = [dict(v, scope=f"t{tid}") for v in st.get("votes", [])]
        stx["hints"] = [dict(h, key=str(tid)) for h in st.get("hints", [])]; stx["anti"] = [dict(h, key=str(tid)) for h in st.get("anti", [])]; stx["stats"] = []
        _apply_state(self, stx, tid)
        new_ids.append(tid)
    self.refresh_learned()
    core.HINTS, core.ANTI = self.all_hints(), self.all_hints(anti=True)
    return new_ids


@_ext
def style_reliability(self, today=None):
    """Fiabilite de chaque style : [{'id','name','docs','last','samples','rate','status'}] ; statut : fiable / à surveiller / en apprentissage / inutilisé."""
    self._g14_schema()
    today = today or date.today()
    out = []
    for t in self.conn.execute("SELECT id, name FROM templates ORDER BY name"):
        n, last = self.conn.execute("SELECT COUNT(*), MAX(imported_at) FROM documents WHERE template_id=?", (t["id"],)).fetchone()
        s = self.conn.execute("SELECT COALESCE(SUM(ok),0) ok, COALESCE(SUM(ko),0) ko FROM field_trust WHERE template_id=?", (t["id"],)).fetchone()
        tot = s["ok"] + s["ko"]
        rate = s["ok"] / float(tot) if tot else None
        old = True
        if last:
            try:
                old = (today - date.fromisoformat(str(last)[:10])).days > 180
            except ValueError:
                old = False
        if n == 0 or old:
            status = "inutilisé"
        elif tot >= 10 and rate is not None and rate < 0.85:
            status = "à surveiller"
        elif tot >= 20 and rate is not None and rate >= 0.95:
            status = "fiable"
        else:
            status = "en apprentissage"
        out.append({"id": t["id"], "name": t["name"], "docs": n, "last": (last or "")[:10], "samples": tot, "rate": rate, "status": status})
    return out


def _wrap_snapshot(name, reason):
    orig = getattr(core.Database, name)

    def w(self, *args, **kw):
        try:
            tid = args[0] if args else kw.get("tid")
            if tid:
                self.style_snapshot(tid, reason)
        except Exception:
            log_exception("Historique du style")
        return orig(self, *args, **kw)
    w.__name__ = name
    setattr(core.Database, name, w)


for _n, _r in (("update_template", "Modification du style"), ("replace_zones", "Zones remplacées"), ("relearn_layout", "Mise en page réapprise"), ("forget_layout", "Mise en page oubliée"),
               ("forget_learning", "Apprentissage de la valeur finale oublié"), ("set_zone", "Zone modifiée"), ("update_zone", "Zone déplacée"), ("delete_template", "Suppression du style"),
               ("adopt_picked_amount", "Valeur finale désignée à la main"), ("teach_final_value", "Valeur finale enseignée")):
    _wrap_snapshot(_n, _r)


# ================================================================== 4. SYNTHESES ET EXPORT COMPTABLE
@_ext
def summary_filters(self):
    q = lambda col: [r[0] for r in self.conn.execute(f"SELECT DISTINCT {col} FROM documents WHERE status='classé' AND COALESCE({col},'')<>'' ORDER BY {col}")]
    clients = set()
    for r in self.conn.execute("SELECT fields_json FROM documents WHERE status='classé' AND fields_json LIKE '%client%'"):
        try:
            cl = json.loads(r[0] or "{}").get("client")
        except ValueError:
            cl = ""
        if cl:
            clients.add(cl)
    years = sorted({str(r[0])[:4] for r in self.conn.execute("SELECT COALESCE(NULLIF(year,''), substr(doc_date,1,4)) FROM documents WHERE status='classé'") if r[0]}, reverse=True)
    return {"doc_types": q("doc_type"), "issuers": q("issuer"), "clients": sorted(clients), "years": years}


@_ext
def summary_months(self, doc_type=None, issuer=None, client=None, year=None):
    """Valeurs par mois : [{'period': 'AAAA-MM', 'n', 'total', 'avg', 'min', 'max'}] et totaux par annee dans 'years'."""
    agg = {}
    for r in self.conn.execute("SELECT doc_type, issuer, amount, doc_date, year, month, fields_json FROM documents WHERE status='classé'"):
        if doc_type and r["doc_type"] != doc_type or issuer and r["issuer"] != issuer:
            continue
        v = _amount_float(r["amount"])
        if v is None:
            continue
        iso = str(r["doc_date"] or "")[:7]
        if not re.fullmatch(r"\d{4}-\d{2}", iso):
            if re.fullmatch(r"\d{4}", str(r["year"] or "")) and re.fullmatch(r"\d{1,2}", str(r["month"] or "")):
                iso = f"{r['year']}-{int(r['month']):02d}"
            else:
                continue
        if year and iso[:4] != str(year):
            continue
        if client:
            try:
                cl = json.loads(r["fields_json"] or "{}").get("client") or ""
            except ValueError:
                cl = ""
            if cl != client:
                continue
        agg.setdefault(iso, []).append(v)
    months = [{"period": p, "n": len(vs), "total": round(sum(vs), 2), "avg": round(sum(vs) / len(vs), 2), "min": min(vs), "max": max(vs)} for p, vs in sorted(agg.items())]
    years = {}
    for mth in months:
        y = years.setdefault(mth["period"][:4], {"year": mth["period"][:4], "n": 0, "total": 0.0})
        y["n"] += mth["n"]; y["total"] = round(y["total"] + mth["total"], 2)
    return {"months": months, "years": sorted(years.values(), key=lambda y: y["year"])}


def export_accounting_csv(rows, dest):
    """Export comptable : une ligne par document, valeurs a virgule decimale, séparateur « ; », UTF-8 avec BOM (s'ouvre directement dans Excel)."""
    with open(dest, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Date", "Type", "Émetteur", "Numéro", "Libellé", "Valeur", "Client", "Rangement", "Fichier"])
        n = 0
        for r in rows:
            try:
                cl = json.loads(r["fields_json"] or "{}").get("client") or ""
            except Exception:
                cl = ""
            v = _amount_float(r["amount"])
            w.writerow([r["doc_date"] or "", r["doc_type"] or "", r["issuer"] or "", r["number"] or "", r["title"] or "", f"{v:.2f}".replace(".", ",") if v is not None else "", cl, r["category"] or "", Path(r["stored_path"] or "").name])
            n += 1
    return n


core.export_accounting_csv = export_accounting_csv


# ================================================================== 5. INTEGRITE ET CORPUS DE TEST
def _sha_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


@_ext
def integrity_scan(self, progress=None, quick=False):
    """Controle l'archive : fichier absent, vide, qui n'est plus un PDF, ou MODIFIE depuis le dernier controle (empreinte SHA-256 memorisee au premier passage).
    quick=True : presence et taille seulement. Retourne {'checked','missing','empty','not_pdf','modified','new_hashes'} (listes de documents {'id','title','path'})."""
    self._g14_schema()
    rows = self.conn.execute("SELECT id, title, stored_path, stored_sha FROM documents WHERE status='classé' AND COALESCE(stored_path,'')<>''").fetchall()
    out = {"checked": 0, "missing": [], "empty": [], "not_pdf": [], "modified": [], "new_hashes": 0}
    for k, r in enumerate(rows):
        p = Path(r["stored_path"]); item = {"id": r["id"], "title": r["title"], "path": str(p)}
        out["checked"] += 1
        try:
            if not p.exists():
                out["missing"].append(item); continue
            if p.stat().st_size == 0:
                out["empty"].append(item); continue
            with open(p, "rb") as f:
                if f.read(5) != b"%PDF-":
                    out["not_pdf"].append(item); continue
            if not quick:
                sha = _sha_file(p)
                if not r["stored_sha"]:
                    self.conn.execute("UPDATE documents SET stored_sha=? WHERE id=?", (sha, r["id"])); out["new_hashes"] += 1
                elif r["stored_sha"] != sha:
                    out["modified"].append(item)
        except OSError:
            out["missing"].append(item)
        if progress and k % 25 == 0:
            progress(int(k * 100 / max(1, len(rows))), f"{k + 1}/{len(rows)} fichiers")
    self.conn.commit()
    self.meta_set("integrity_last", datetime.now().isoformat(timespec="seconds"))
    self.meta_set("integrity_problems", len(out["missing"]) + len(out["empty"]) + len(out["not_pdf"]) + len(out["modified"]))
    log(f"Controle d'integrite : {out['checked']} fichier(s), {len(out['missing'])} absent(s), {len(out['empty'])} vide(s), {len(out['not_pdf'])} non PDF, {len(out['modified'])} modifie(s)")
    return out


@_ext
def integrity_accept(self, ids):
    """Les fichiers modifies sont normaux (retouche, remplacement voulu) : l'empreinte memorisee est mise a jour."""
    n = 0
    for i in ids:
        r = self.conn.execute("SELECT stored_path FROM documents WHERE id=?", (i,)).fetchone()
        if r and r["stored_path"] and Path(r["stored_path"]).exists():
            self.conn.execute("UPDATE documents SET stored_sha=? WHERE id=?", (_sha_file(r["stored_path"]), i)); n += 1
    self.conn.commit()
    return n


@_ext
def export_corpus(self, dest, per_style=5):
    """Copie dans `dest` quelques documents de chaque style avec les valeurs VALIDEES comme resultat attendu (attendu.json) : jeu de non-regression pour tester_corpus.bat.
    Les PDF sont copies tels quels : masquez-y les informations personnelles avant de les partager."""
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    expected, n = {}, 0
    for t in self.conn.execute("SELECT id, name FROM templates"):
        for r in self.conn.execute("SELECT id, title, issuer, number, amount, doc_date, doc_type, category, rule_id, stored_path, fields_json FROM documents WHERE template_id=? AND status='classé' ORDER BY id DESC LIMIT ?", (t["id"], per_style)):
            p = Path(r["stored_path"] or "")
            if not p.exists():
                continue
            name = core.safe_name(f"{t['name']}_{r['id']}", 80) + ".pdf"
            shutil.copy2(p, dest / name)
            try:
                cl = json.loads(r["fields_json"] or "{}").get("client") or ""
            except ValueError:
                cl = ""
            vals = {"issuer": r["issuer"], "number": r["number"], "amount": r["amount"], "date": r["doc_date"], "doc_type": r["doc_type"], "category": r["category"], "rule_id": r["rule_id"], "status": "known", "client": cl}
            expected[name] = {k: str(vals.get(k) or "") for k in core.CORPUS_FIELDS}
            n += 1
    (dest / "attendu.json").write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


# ================================================================== 6. VALIDATION EN TABLEAU (logique sans interface)
def batch_level(a, dec):
    """Niveau d'un document dans le tableau de validation : 0 = sûr, 1 = à vérifier, 2 = doute (style inconnu, scan faible, incohérence, doublon possible)."""
    if a.get("low_conf") or a.get("coherence") or a.get("near_dup") or a.get("status") != "known":
        return 2
    return 0 if (dec or {}).get("auto") else 1


def batch_note(a, dec):
    notes = []
    if a.get("status") != "known":
        notes.append("style non reconnu")
    if a.get("low_conf"):
        notes.append("scan de mauvaise qualité")
    if a.get("coherence"):
        notes.append("⚠ " + " ; ".join(a["coherence"]))
    if a.get("near_dup"):
        notes.append("ressemble à un document déjà archivé")
    if not notes and not (dec or {}).get("auto"):
        notes.extend((dec or {}).get("reasons") or [])
    return " · ".join(notes)


def batch_vals_from_cells(base, cells):
    """Valeurs d'un document apres edition d'une ligne du tableau. cells : {'doc_type','issuer','date','number','amount','category'} (texte). La date accepte AAAA-MM-JJ ou JJ/MM/AAAA."""
    v = dict(base)
    v["fields"] = dict(base.get("fields") or {})
    for k in ("doc_type", "issuer", "number", "category", "tags"):
        if k in cells:
            v[k] = str(cells[k]).strip()
    if "amount" in cells:
        txt = str(cells["amount"]).strip()
        v["amount"] = core.amount_from_text(txt) or txt
    if "date" in cells:
        txt = str(cells["date"]).strip()
        iso, y, mo = core.parse_date(txt) if txt else ("", "", "")
        v["date"] = iso or txt
        if y:
            v["year"], v["month"] = y, mo
    return v


# ================================================================== 7. TRI DE LA LISTE DES DOCUMENTS
SORT_COLS = ("title", "category", "doc_type", "issuer", "number", "amount", "date", "keep", "ocr", "status", "tags", "subject")      # dans l'ordre des colonnes de la liste
SORT_DESC_FIRST = (5, 6)                                                                                                         # valeur et date : le plus grand / récent d'abord au premier clic


def _rv(r, k):
    try:
        return r[k]
    except (KeyError, IndexError):
        return None


def sort_value(r, col, tmap=None, smap=None):
    """Valeur de tri d'un document pour la colonne `col` (None = vide, toujours classé à la fin). Textes sans accents ni majuscules, valeurs en nombres, dates en AAAA-MM-JJ."""
    k = SORT_COLS[col]
    if k == "amount":
        return _amount_float(_rv(r, "amount") or "")
    if k == "date":
        d = str(_rv(r, "doc_date") or "")[:10]
        if d:
            return d
        y, mo = str(_rv(r, "year") or ""), str(_rv(r, "month") or "")
        return f"{y}-{mo.zfill(2)}" if y else None
    if k == "keep":
        return str(_rv(r, "keep_until") or "") or None
    if k == "ocr":
        return _rv(r, "ocr_score") if _rv(r, "ocr") else None
    if k == "tags":
        return fold(", ".join((tmap or {}).get(_rv(r, "id"), []))) or None
    if k == "subject":
        return fold((smap or {}).get(_rv(r, "subject_id"), "")) or None
    return fold(str(_rv(r, k) or "")) or None


def sort_documents(rows, sorts, tmap=None, smap=None):
    """Trie les lignes selon [(colonne, croissant), ...] : le premier critère est le principal. Les valeurs vides restent à la fin, dans les deux sens."""
    rows = list(rows)
    for col, asc in reversed(sorts or []):
        full, empty = [], []
        for r in rows:
            v = sort_value(r, col, tmap, smap)
            (empty if v in (None, "") else full).append((v, r))
        full.sort(key=lambda t: t[0], reverse=not asc)
        rows = [r for _, r in full] + [r for _, r in empty]
    return rows


def sort_label(sorts, names):
    """« Date ▼ · Émetteur ▲ » pour le rappel affiché au-dessus de la liste."""
    return " · ".join(f"{names[c]} {'▲' if asc else '▼'}" for c, asc in sorts or [])


# ================================================================== 8. REGROUPER DES TYPES DE DOCUMENTS
@_ext
def doc_type_counts(self):
    return [(r[0], r[1]) for r in self.conn.execute("SELECT doc_type, COUNT(*) FROM documents WHERE COALESCE(doc_type,'')<>'' GROUP BY doc_type ORDER BY doc_type COLLATE NOCASE")]


@_ext
def suggest_type_merges(self):
    """Types « Fiche de paie BUREAU 2000 SYSTEMS » = un autre type existant (« Fiche de paie ») + le nom de l'emetteur de ces documents. [{'alias','canonical','docs','remainder'}]
    Les vrais sous-types (« Contrat PEL ») ne sont pas proposes : ce qui suit le type n'est pas un emetteur."""
    counts = dict(self.doc_type_counts())
    issuers = {}
    for r in self.conn.execute("SELECT doc_type, issuer FROM documents WHERE COALESCE(issuer,'')<>'' GROUP BY doc_type, issuer"):
        issuers.setdefault(r[0], set()).add(fold(r[1]))
    for r in self.conn.execute("SELECT doc_type, issuer_name FROM templates WHERE COALESCE(issuer_name,'')<>''"):
        issuers.setdefault(r[0], set()).add(fold(r[1]))
    out = []
    for t, n in counts.items():
        ft, best = fold(t), None
        for s in counts:
            fs = fold(s)
            if s == t or not ft.startswith(fs + " "):
                continue
            rem = ft[len(fs) + 1:]
            if any(len(i) >= 3 and (rem == i or rem in i or i in rem) for i in issuers.get(t, ())) and (best is None or len(fs) > len(fold(best[0]))):
                best = (s, rem)
        if best:
            out.append({"alias": t, "canonical": best[0], "docs": n, "remainder": best[1]})
    return sorted(out, key=lambda x: (-x["docs"], x["alias"]))


@_ext
def canon_type(self, t):
    """Type de document apres regroupement (un type regroupe reste regroupe aux imports suivants)."""
    if not t:
        return t
    r = self.conn.execute("SELECT canonical FROM type_alias WHERE alias=?", (fold(t),)).fetchone()
    return r[0] if r else t


@_ext
def merge_doc_types(self, mapping):
    """Regroupe des types : {ancien: nouveau}. Met a jour documents, styles et emplacements appris par emetteur + type, et memorise l'equivalence pour les imports suivants. Instantane de la base avant."""
    mapping = {a: b for a, b in (mapping or {}).items() if a and b and a != b}
    resolved = {}
    for a_, b_ in mapping.items():                                      # chaines (A -> B et B -> C) : A va directement dans C ; les boucles sont ignorees
        seen, cur = {a_}, b_
        while cur in mapping and cur not in seen:
            seen.add(cur); cur = mapping[cur]
        if cur not in seen and cur != a_:
            resolved[a_] = cur
    mapping = resolved
    if not mapping:
        return {"documents": 0, "styles": 0, "scopes": 0}
    self.snapshot("avant regroupement de types de documents")
    done = {"documents": 0, "styles": 0, "scopes": 0}
    for alias, canon in mapping.items():
        isss = {r[0] for r in self.conn.execute("SELECT DISTINCT issuer FROM documents WHERE doc_type=? AND COALESCE(issuer,'')<>''", (alias,))}
        isss |= {r[0] for r in self.conn.execute("SELECT DISTINCT issuer_name FROM templates WHERE doc_type=? AND COALESCE(issuer_name,'')<>''", (alias,))}
        for iss in isss:
            old, new = core.zone_scopes(None, iss, alias)[0], core.zone_scopes(None, iss, canon)[0]
            if old != new:
                done["scopes"] += self.conn.execute("UPDATE zone_votes SET scope=? WHERE scope=?", (new, old)).rowcount
                self.conn.execute("UPDATE OR IGNORE zone_stats SET scope=? WHERE scope=?", (new, old)); self.conn.execute("DELETE FROM zone_stats WHERE scope=?", (old,))
        done["documents"] += self.conn.execute("UPDATE documents SET doc_type=? WHERE doc_type=?", (canon, alias)).rowcount
        done["styles"] += self.conn.execute("UPDATE templates SET doc_type=? WHERE doc_type=?", (canon, alias)).rowcount
        self.conn.execute("INSERT OR REPLACE INTO type_alias(alias, canonical) VALUES (?,?)", (fold(alias), canon))
    self.conn.commit()
    self.refresh_learned()
    self.log_action("types", None, f"Types regroupés : {mapping} -> {done}")
    return done


# ================================================================== 9. CONTROLE DES FICHES DE PAIE (presence, doublons, date = dernier jour du mois)
_MOIS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}


def month_end(y, m):
    return date(int(y), int(m), calendar.monthrange(int(y), int(m))[1])


def payslip_period(text):
    """Mois de paie lu dans le texte du bulletin : (annee, mois) ou None. « du 01/08/2017 au 31/08/2017 », « période : 08/2017 », « août 2017 » pres de « bulletin / période »."""
    t = fold(text or "")[:3500]
    mm = re.search(r"\bdu\s+(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\s+au\s+(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", t)
    if mm:
        y, mo = int(mm[6]), int(mm[5]); y = y + 2000 if y < 100 else y
        if 1 <= mo <= 12 and 1990 <= y <= 2100:
            return y, mo
    mm = re.search(r"\bperiode\b[^\n]{0,25}?\b(\d{1,2})[/.\-](20\d{2}|19\d{2})\b", t)
    if mm and 1 <= int(mm[1]) <= 12:
        return int(mm[2]), int(mm[1])
    mm = re.search(r"\b(?:periode|bulletin|paie|mois)\b[^\n]{0,40}?\b(" + "|".join(_MOIS) + r")\s+(20\d{2}|19\d{2})\b", t)
    if mm:
        return int(mm[2]), _MOIS[mm[1]]
    return None


@_ext
def payslip_audit(self):
    """Controle des fiches de paie classees : dates qui ne sont pas le dernier jour du mois, mois lu dans le bulletin different de la date, mois manquants, mois en double.
    {'total', 'fixes': [{'id','title','issuer','old','new','reason','safe'}], 'gaps': [...], 'duplicates': [...], 'no_date': [...]}"""
    rows = [r for r in self.conn.execute("SELECT id, title, issuer, doc_type, doc_date, year, month, amount, text, fields_json FROM documents WHERE status='classé'") if is_payslip(r["doc_type"])]
    out = {"total": len(rows), "fixes": [], "gaps": [], "duplicates": [], "no_date": []}
    months = {}
    for r in rows:
        try:
            cl = json.loads(r["fields_json"] or "{}").get("client") or ""
        except ValueError:
            cl = ""
        d = None
        iso = str(r["doc_date"] or "")[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
            try:
                d = date.fromisoformat(iso)
            except ValueError:
                d = None
        per = payslip_period(r["text"])
        item = {"id": r["id"], "title": r["title"], "issuer": r["issuer"], "old": iso}
        if d is None:
            y, mo = str(r["year"] or ""), str(r["month"] or "")
            if re.fullmatch(r"\d{4}", y) and mo.isdigit() and 1 <= int(mo) <= 12:
                out["no_date"].append(dict(item, new=month_end(y, mo).isoformat(), reason="date illisible : mois et année connus", safe=True))
            elif per:
                out["no_date"].append(dict(item, new=month_end(*per).isoformat(), reason=f"date absente : période lue dans le bulletin ({per[1]:02d}/{per[0]})", safe=False))
            else:
                out["no_date"].append(dict(item, new="", reason="aucune date ni période exploitable", safe=False))
            continue
        key_month = (d.year, d.month)
        if per and per != key_month:
            new = month_end(*per)
            out["fixes"].append(dict(item, new=new.isoformat(), reason=f"le bulletin indique la période {per[1]:02d}/{per[0]}, la date est en {d.month:02d}/{d.year}", safe=False))
            key_month = per
        elif d != month_end(d.year, d.month):
            out["fixes"].append(dict(item, new=month_end(d.year, d.month).isoformat(), reason="la date n'est pas le dernier jour du mois", safe=True))
        pk_, pl_ = _pgroup(self, cl, r["doc_type"]); months.setdefault((fold(r["issuer"]), pk_), {}).setdefault(key_month, []).append(dict(item, client=pl_, amount=r["amount"]))
    for (fi, fc), per_month in months.items():
        for (y, mo), docs in per_month.items():
            if len(docs) > 1:
                out["duplicates"].append({"issuer": docs[0]["issuer"], "client": docs[0]["client"], "period": f"{y}-{mo:02d}", "ids": [x["id"] for x in docs], "titles": [x["title"] for x in docs], "amounts": [x["amount"] for x in docs]})
    for (fi, fc), per_month in months.items():                 # mois manquants APRES correction des dates : une fiche datée du mois suivant ne compte pas comme un trou
        idx = sorted(_midx(y, mo) for (y, mo) in per_month)
        if len(idx) < 3 or idx[-1] - idx[0] > 600:
            continue
        have = set(idx); miss = [i for i in range(idx[0], idx[-1] + 1) if i not in have]
        if miss:
            first = next(iter(per_month.values()))[0]
            out["gaps"].append({"issuer": first["issuer"], "doc_type": "Fiche de paie", "client": first.get("client", ""), "n": len(idx), "first": _mlabel(idx[0]), "last": _mlabel(idx[-1]), "missing": [_mlabel(i) for i in miss]})
    out["gaps"].sort(key=lambda x: (-len(x["missing"]), x["issuer"]))
    # bulletins de paie enregistres sous un autre type (« Document »...) : proposes a retyper
    kinds = {}
    for r in rows:
        kinds[r["doc_type"]] = kinds.get(r["doc_type"], 0) + 1
    paie_type = max(kinds, key=kinds.get) if kinds else "Fiche de paie"
    out["retype"] = []
    for r in self.conn.execute("SELECT id, title, issuer, doc_type, doc_date FROM documents WHERE status='classé' AND (lower(substr(text,1,900)) LIKE '%bulletin de paie%' OR lower(substr(text,1,900)) LIKE '%bulletin de salaire%')"):
        if not is_payslip(r["doc_type"]):
            out["retype"].append({"id": r["id"], "title": r["title"], "issuer": r["issuer"], "old": r["doc_type"] or "(vide)", "new": paie_type, "date": r["doc_date"] or ""})
    out["duplicates"].sort(key=lambda x: (x["issuer"], x["period"])); out["fixes"].sort(key=lambda x: (not x["safe"], x["old"]))
    return out


@_ext
def apply_payslip_fixes(self, fixes):
    """Applique [(id, 'AAAA-MM-JJ')] : date, annee, mois et conservation recalculee ; AUCUN apprentissage (une remise au dernier jour du mois n'est pas une correction de lecture).
    Retourne les identifiants modifies (a ranger / renommer ensuite)."""
    fixes = [(i, iso) for i, iso in fixes if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso or "")]
    if not fixes:
        return []
    self.snapshot("avant correction des dates de fiches de paie")
    done = []
    for i, iso in fixes:
        d = self.conn.execute("SELECT doc_date, rule_id, keep_manual, event_date FROM documents WHERE id=?", (i,)).fetchone()
        if not d:
            continue
        y, mo = iso[:4], iso[5:7]
        self.conn.execute("UPDATE documents SET doc_date=?, year=?, month=? WHERE id=?", (iso, y, mo, i))
        if not d["keep_manual"] and d["rule_id"]:
            k = core.compute_keep(core.get_rule(d["rule_id"]), iso, y, mo, d["event_date"] or "")
            self.conn.execute("UPDATE documents SET keep_until=?, keep_mode=?, keep_note=? WHERE id=?", (k["until"], k["mode"], k["label"], i))
        self.log_action("dates", i, f"Fiche de paie : date {d['doc_date'] or '(vide)'} -> {iso}")
        done.append(i)
    self.conn.commit()
    return done


# ================================================================== 10. POINTS DE RESTAURATION (base + deplacements / suppressions de fichiers)
RP_CONFIG = {"enabled": True, "gap": 60, "max": 40, "trash_days": 60}
_RP = {"last": None, "busy": False}
_MOVE = threading.local()


def configure_restore_points(enabled=True, gap=60, max_points=40, trash_days=60):
    RP_CONFIG.update(enabled=bool(enabled), gap=max(0, int(gap)), max=max(3, int(max_points)), trash_days=max(7, int(trash_days)))


def rp_dir():
    d = core.DIRS["backup"] / "_Points_de_restauration"
    d.mkdir(parents=True, exist_ok=True)
    return d


def trash_dir():
    d = core.DIRS["backup"] / "_Corbeille"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _journal():
    return core.DIRS["base"] / "mouvements_fichiers.jsonl"


def _marker():
    return core.DIRS["base"] / "restauration_en_attente.json"


def _result_file():
    return core.DIRS["base"] / "restauration_resultat.json"


def _under(p, roots):
    try:
        rp = Path(p).resolve()
        return any(r in rp.parents for r in roots)
    except OSError:
        return False


def _roots():
    return [core.DIRS["lib"].resolve(), core.DIRS["orig"].resolve()]


def _log_move(src, dst):
    try:
        with open(_journal(), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "src": str(src), "dst": str(dst)}, ensure_ascii=False) + "\n")
    except OSError:
        log_exception("Journal des deplacements")


_orig_safe_move, _orig_safe_unlink = core.safe_move, core.safe_unlink


def _safe_move(src, dst, *a, **k):
    """Deplace un fichier ; si le fichier source est dans l'archive (ou la corbeille), le deplacement est inscrit au journal : un point de restauration pourra le defaire."""
    track = _under(src, _roots() + [trash_dir().resolve()])
    _MOVE.active = True
    try:
        final = _orig_safe_move(src, dst, *a, **k)
    finally:
        _MOVE.active = False
    if track:
        _log_move(src, final)
    return final


def _safe_unlink(path, *a, **k):
    """Un fichier de l'archive n'est plus effacé : il est mis dans la corbeille d'Archiveo (purgée après `trash_days` jours) et le geste est inscrit au journal."""
    p = Path(path)
    if getattr(_MOVE, "active", False) or not RP_CONFIG["enabled"] or not p.is_file() or not _under(p, _roots()):
        return _orig_safe_unlink(path, *a, **k)
    dst = trash_dir() / f"{int(time.time() * 1000)}_{core.safe_name(p.name, 120)}"
    try:
        _orig_safe_move(p, dst)
    except Exception:
        log_exception("Corbeille")
        return _orig_safe_unlink(path, *a, **k)
    _log_move(p, dst)
    return True


core.safe_move, core.safe_unlink = _safe_move, _safe_unlink


def purge_trash(days=None):
    """Efface de la corbeille les fichiers plus anciens que `days` jours."""
    days = days or RP_CONFIG["trash_days"]; limit = (time.time() - days * 86400) * 1000; n = 0
    for p in trash_dir().iterdir():
        try:
            if int(p.name.split("_", 1)[0]) < limit and p.is_file():
                p.unlink(); n += 1
        except (ValueError, OSError):
            pass
    return n


def _meta_path(p):
    return p.with_name(p.name[:-6] + ".json")                       # .db.gz -> .json


def list_restore_points():
    """[{'path','t','label','kind','docs','size'}] du plus recent au plus ancien."""
    out = []
    for j in rp_dir().glob("pr_*.json"):
        try:
            m = json.loads(j.read_text(encoding="utf-8")); gz = j.with_name(j.stem + ".db.gz")
            if gz.exists():
                out.append(dict(m, path=str(gz), size=gz.stat().st_size))
        except (OSError, ValueError):
            pass
    return sorted(out, key=lambda x: -x["t"])


def _write_point(src_db, label, kind="auto"):
    """Copie coherente de la base (API de sauvegarde SQLite) compressee dans le dossier des points de restauration."""
    t = time.time(); stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(t)) + f"{int((t % 1) * 1000):03d}"
    base = f"pr_{stamp}_{core.safe_name(label or 'point', 30)}"
    tmp = rp_dir() / (base + ".tmp")
    s, d = sqlite3.connect(str(src_db)), sqlite3.connect(str(tmp))
    try:
        s.backup(d)
        try:
            docs = d.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        except sqlite3.Error:
            docs = 0
    finally:
        d.close(); s.close()
    gz = rp_dir() / (base + ".db.gz")
    with open(tmp, "rb") as f, gzip.open(gz, "wb", compresslevel=6) as o:
        shutil.copyfileobj(f, o, 1 << 20)
    tmp.unlink()
    _meta_path(gz).write_text(json.dumps({"t": t, "label": label or "point", "kind": kind, "docs": docs}, ensure_ascii=False), encoding="utf-8")
    _RP["last"] = t
    return gz


def _rotate():
    """Garde les `max` points les plus recents, puis un par jour jusqu'a 45 jours ; les points manuels sont conserves."""
    pts = list_restore_points(); keep = set(); days = set()
    for k, p in enumerate(pts):
        if k < RP_CONFIG["max"] or p.get("kind") == "manuel":
            keep.add(p["path"])
        else:
            day = time.strftime("%Y%m%d", time.localtime(p["t"]))
            if day not in days and time.time() - p["t"] < 45 * 86400:
                days.add(day); keep.add(p["path"])
    for p in pts:
        if p["path"] not in keep:
            for f in (Path(p["path"]), _meta_path(Path(p["path"]))):
                try:
                    f.unlink()
                except OSError:
                    pass
    left = [p for p in pts if p["path"] in keep]
    if left and _journal().exists():
        t0 = min(p["t"] for p in left)
        try:
            lines = [l for l in _journal().read_text(encoding="utf-8").splitlines() if l.strip() and json.loads(l)["t"] >= t0]
            _journal().write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        except (OSError, ValueError):
            pass


@_ext
def restore_point(self, label="", force=False, kind="auto"):
    """Point de restauration AVANT un changement. Hors `force`, au plus un point toutes les `gap` secondes (0 = a chaque changement) ; un point « force » (suppression, fusion, rangement...) est toujours fait,
    sauf s'il y en a deja un de moins de 3 secondes. Retourne le chemin du point ou None."""
    if _RP["busy"] or (not RP_CONFIG["enabled"] and kind != "manuel"):
        return None
    now = time.time()
    if _RP["last"] is None:
        pts = list_restore_points(); _RP["last"] = pts[0]["t"] if pts else 0.0
    if kind != "manuel":
        if now - _RP["last"] < (3 if force else RP_CONFIG["gap"]):
            return None
    _RP["busy"] = True
    try:
        self.conn.commit()
        gz = _write_point(core.DIRS["base"] / "archiveo.db", label, kind)
        _rotate()
        log(f"Point de restauration : {Path(gz).name}")
        return gz
    except Exception:
        log_exception("Point de restauration")
        return None
    finally:
        _RP["busy"] = False


core.Database.snapshot = lambda self, label="": self.restore_point(label or "opération", force=True)         # les anciens « instantanes » deviennent des points de restauration


def _wrap_point(name, label, force):
    orig = getattr(core.Database, name, None)
    if orig is None:
        return

    def w(self, *a, **k):
        try:
            self.restore_point(label, force=force)
        except Exception:
            log_exception("Point de restauration")
        return orig(self, *a, **k)
    w.__name__ = name
    setattr(core.Database, name, w)


for _n, _l in (("insert_document", "import d'un document"), ("update_document", "modification d'un document"), ("correct_doc_field", "correction d'un champ"), ("correct_doc_date", "correction d'une date"),
               ("field_set", "champ personnalisé"), ("field_delete", "champ personnalisé supprimé"), ("tag_apply", "étiquettes"), ("tag_delete", "étiquette supprimée"), ("tag_rename", "étiquette renommée"),
               ("subject_set", "sujet"), ("add_category", "rangement ajouté"), ("apply_rule_category", "règle de rangement"), ("update_retention", "conservation"), ("rule_save", "règle de conservation"),
               ("save_template", "nouveau style"), ("update_template", "modification de style"), ("update_zone", "zone déplacée"), ("set_zone", "zone modifiée"), ("replace_zones", "zones remplacées"),
               ("teach_style", "style enseigné"), ("adopt_picked_amount", "valeur finale désignée"), ("teach_final_value", "valeur finale enseignée")):
    _wrap_point(_n, _l, False)
for _n, _l in (("delete_template", "suppression d'un style"), ("delete_category", "suppression d'un rangement"), ("rename_category", "rangement renommé"), ("rename_client", "destinataire renommé"),
               ("subject_delete", "sujet supprimé"), ("rule_delete", "règle supprimée"), ("redetect_dates", "relecture des dates"), ("redetect_field", "relecture d'un champ"), ("recompute_retention", "recalcul des durées"),
               ("rules_apply_existing", "règles appliquées aux documents"), ("relocate_documents", "rangement des fichiers"), ("rename_documents", "renommage des fichiers"), ("reorganize_by_year", "rangement par année"),
               ("undo_renaming", "annulation d'un renommage"), ("undo_reorganization", "annulation d'un rangement"), ("undo_last_recompute", "annulation d'un recalcul"), ("reset_date_learning", "apprentissage des dates effacé"),
               ("forget_layout", "mise en page oubliée"), ("forget_learning", "apprentissage oublié"), ("relearn_layout", "mise en page réapprise"), ("learn_from_existing", "apprentissage sur les documents existants"),
               ("merge_templates", "fusion de styles"), ("set_name_pattern", "modèle de nom de fichier")):
    _wrap_point(_n, _l, True)


def schedule_restore(point_path):
    """Programme la restauration d'un point : elle s'applique au prochain demarrage, avant l'ouverture de la base (aucun fichier verrouille)."""
    pts = {p["path"]: p for p in list_restore_points()}
    p = pts.get(str(point_path))
    if not p:
        raise ValueError("Point de restauration introuvable.")
    _marker().write_text(json.dumps({"path": p["path"], "t": p["t"], "label": p["label"]}, ensure_ascii=False), encoding="utf-8")
    return p


def _undo_moves_since(ts):
    """Defait, du plus recent au plus ancien, les deplacements / suppressions de fichiers faits apres `ts`. Chaque geste defait est lui-meme inscrit au journal (la restauration est reversible)."""
    out = {"restored": 0, "missing": 0}
    if not _journal().exists():
        return out
    ents = []
    for l in _journal().read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if e.get("t", 0) > ts:
            ents.append(e)
    for e in reversed(ents):
        src, dst = Path(e["src"]), Path(e["dst"])
        if dst.exists() and not src.exists():
            try:
                src.parent.mkdir(parents=True, exist_ok=True); core.safe_move(dst, src); out["restored"] += 1
            except Exception:
                log_exception(f"Restauration du fichier {src}"); out["missing"] += 1
        elif not dst.exists() and not src.exists():
            out["missing"] += 1
    return out


def apply_pending_restore():
    """Au demarrage, avant d'ouvrir la base : copie de securite de la base actuelle (point « avant restauration »), fichiers remis a leur place, base remplacee."""
    mk = _marker()
    if not mk.exists():
        return None
    try:
        info = json.loads(mk.read_text(encoding="utf-8")); gz = Path(info["path"]); ts = float(info["t"])
    except (OSError, ValueError, KeyError):
        mk.unlink(missing_ok=True); return None
    dbp = core.DIRS["base"] / "archiveo.db"; res = {"label": info.get("label", ""), "t": ts, "ok": False}
    if gz.exists():
        if dbp.exists():
            try:
                _write_point(dbp, f"avant restauration du {time.strftime('%d-%m %H:%M', time.localtime(ts))}", "avant restauration")
            except Exception:
                log_exception("Copie de securite avant restauration")
        res.update(_undo_moves_since(ts))
        tmp = dbp.with_suffix(".restore")
        with gzip.open(gz, "rb") as f, open(tmp, "wb") as o:
            shutil.copyfileobj(f, o, 1 << 20)
        for suf in ("-wal", "-shm"):
            Path(str(dbp) + suf).unlink(missing_ok=True)
        os.replace(tmp, dbp); res["ok"] = True
        log(f"Point de restauration applique : {gz.name} ({res.get('restored', 0)} fichier(s) remis, {res.get('missing', 0)} introuvable(s))")
    else:
        res["error"] = "Le point de restauration n'existe plus."
    _result_file().write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    mk.unlink(missing_ok=True)
    _RP["last"] = None
    return res


def pop_restore_result():
    f = _result_file()
    if not f.exists():
        return None
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        r = None
    f.unlink(missing_ok=True)
    return r


def delete_restore_point(path):
    for f in (Path(path), _meta_path(Path(path))):
        try:
            f.unlink()
        except OSError:
            pass
    _RP["last"] = None


@_ext
def set_doc_type(self, ids, new_type, update_styles=False):
    """Change le type de documents classes (point de restauration avant). update_styles : les styles de ces documents prennent aussi ce type (les prochains imports l'auront)."""
    new_type = (new_type or "").strip(); ids = [int(i) for i in ids or []]
    if not new_type or not ids:
        return 0
    self.restore_point("type de document modifié", force=True)
    n = 0
    for k in range(0, len(ids), 400):
        part = ids[k:k + 400]; q = ",".join("?" * len(part))
        n += self.conn.execute(f"UPDATE documents SET doc_type=? WHERE id IN ({q}) AND COALESCE(doc_type,'')<>?", [new_type] + part + [new_type]).rowcount
        if update_styles:
            self.conn.execute(f"UPDATE templates SET doc_type=? WHERE id IN (SELECT DISTINCT template_id FROM documents WHERE id IN ({q}) AND template_id IS NOT NULL)", [new_type] + part)
    self.conn.commit()
    self.log_action("types", None, f"Type « {new_type} » appliqué à {n} document(s)")
    return n


# ================================================================== 11. RANGEMENT PAR TYPE DE DOCUMENT + COMPTE RENDU D'IMPORT
@_ext
def type_category_overview(self):
    """Pour chaque type de document : nombre de documents, rangements actuels [(rangement, n)] et rangement impose aux prochains imports (« » si aucun)."""
    self._g14_schema()
    maps = {r[0]: r[1] for r in self.conn.execute("SELECT type_fold, category FROM type_category")}
    cats = {}
    for r in self.conn.execute("SELECT doc_type, COALESCE(category,'') c, COUNT(*) n FROM documents WHERE COALESCE(doc_type,'')<>'' GROUP BY doc_type, c"):
        cats.setdefault(r["doc_type"], []).append((r["c"], r["n"]))
    out = []
    for t, lst in cats.items():
        lst.sort(key=lambda x: -x[1])
        out.append({"type": t, "docs": sum(n for _, n in lst), "cats": lst, "mapped": maps.get(fold(t), "")})
    return sorted(out, key=lambda x: fold(x["type"]))


@_ext
def category_for_type(self, t):
    """Rangement impose a ce type de document (regle « type -> rangement »), ou None."""
    if not t:
        return None
    self._g14_schema()
    r = self.conn.execute("SELECT category FROM type_category WHERE type_fold=?", (fold(t),)).fetchone()
    return r[0] if r and r[0] else None


@_ext
def set_type_category(self, mapping):
    """{type: rangement} : tous les documents de ces types et leurs styles passent dans ce rangement (cree s'il n'existe pas), et les prochains imports de ce type y seront ranges.
    Retourne {'documents', 'styles', 'ids'} : ids = documents dont le rangement a change (leurs fichiers sont a deplacer ensuite avec relocate_documents)."""
    mapping = {t: (c_ or "").strip() for t, c_ in (mapping or {}).items() if t and (c_ or "").strip()}
    if not mapping:
        return {"documents": 0, "styles": 0, "ids": []}
    self._g14_schema()
    self.restore_point("rangement par type de document", force=True)
    out = {"documents": 0, "styles": 0, "ids": []}
    known = {fold(x) for x in self.categories()}
    for t, cat in mapping.items():
        if fold(cat) not in known:
            self.add_category(cat); known.add(fold(cat))
        ids = [r[0] for r in self.conn.execute("SELECT id FROM documents WHERE doc_type=? AND COALESCE(category,'')<>?", (t, cat))]
        if ids:
            for k in range(0, len(ids), 400):
                part = ids[k:k + 400]
                self.conn.execute(f"UPDATE documents SET category=? WHERE id IN ({','.join('?' * len(part))})", [cat] + part)
        out["ids"] += ids
        out["styles"] += self.conn.execute("UPDATE templates SET category=? WHERE doc_type=? AND COALESCE(category,'')<>?", (cat, t, cat)).rowcount
        self.conn.execute("INSERT OR REPLACE INTO type_category(type_fold, doc_type, category) VALUES (?,?,?)", (fold(t), t, cat))
    out["documents"] = len(out["ids"])
    self.conn.commit()
    self.log_action("rangement", None, f"Rangement par type : {mapping} -> {out['documents']} document(s), {out['styles']} style(s)")
    return out


@_ext
def doc_rows(self, ids):
    """Lignes d'affichage (titre, rangement, type, emetteur, date, valeur, statut, etiquettes) de documents ; ordre des ids conserve."""
    ids = [int(i) for i in ids or []]; rows = {}
    for k in range(0, len(ids), 400):
        part = ids[k:k + 400]
        for r in self.conn.execute(f"SELECT id, title, category, doc_type, issuer, doc_date, amount, status FROM documents WHERE id IN ({','.join('?' * len(part))})", part):
            rows[r["id"]] = dict(r, tags=", ".join(self.doc_tag_names(r["id"])))
    return [rows[i] for i in ids if i in rows]


_orig_view_rows = core.Database.view_rows


def _view_rows(self, filters):
    rows = _orig_view_rows(self, filters)
    ids = (filters or {}).get("ids")
    if ids:
        keep = set(int(i) for i in ids)
        rows = [r for r in rows if r["id"] in keep]
    return rows


core.Database.view_rows = _view_rows
