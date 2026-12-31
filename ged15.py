# -*- coding: utf-8 -*-
"""Archiveo 15 - modules ajoutes (hors de core.py) :
- retouche en lot intelligente : tri des fichiers (texte numerique / scan net / scan a retoucher), reglages adaptes a chaque fichier, original conserve si la lecture n'est pas amelioree ;
- familles de documents (validation en tableau) ;
- configuration exportable (types, regroupements, rangements, etiquettes, regles, styles...) ;
- archive autonome : une fiche de metadonnees par document, reconstruction de la base depuis la bibliotheque ;
- tableau annuel des fiches de paie ;
- relecture avec comparaison avant / apres.
Ce module s'ajoute a core.Database (import en fin de core.py, apres ged14)."""
import calendar, hashlib, json, os, re, shutil, sqlite3, tempfile
from datetime import date, datetime
from pathlib import Path

import core
from core import _ext, log, log_exception, fold, clean, _amount_float, is_payslip

try:
    import ged14
except Exception:                                                                              # pragma: no cover
    ged14 = None


# ================================================================== 1. RETOUCHE EN LOT INTELLIGENTE
def pdf_text_quality(path, max_pages=3):
    """Qualite moyenne (0 a 1) du texte present dans les premieres pages d'un PDF ; 0 si aucun texte."""
    fitz = core.fitz
    if fitz is None:
        return 0.0
    doc = fitz.open(str(path))
    try:
        vals = [core.text_quality(doc[i].get_text("text") or "") for i in range(min(max_pages, len(doc)))]
    finally:
        doc.close()
    return sum(vals) / len(vals) if vals else 0.0


def triage_scan(path):
    """Classe un PDF avant retouche. {'kind': 'texte' | 'scan' | 'erreur', 'level': 'bon'|'moyen'|'faible'|'', 'text_quality', 'action': 'retoucher'|'garder', 'why'}.
    - texte : PDF numerique (pas d'image pleine page) : le retoucher le degraderait, on le garde tel quel ;
    - scan deja net et deja lisible : garde ; scan penche, pale, jauni, de faible resolution ou illisible : a retoucher."""
    fitz = core.fitz
    out = {"kind": "erreur", "level": "", "text_quality": 0.0, "action": "garder", "why": ""}
    if fitz is None:
        out["why"] = "PyMuPDF absent"; return out
    try:
        doc = fitz.open(str(path))
    except Exception as e:
        out["why"] = f"fichier illisible : {e}"; return out
    try:
        n = len(doc)
        if n == 0:
            out["why"] = "PDF vide"; return out
        covers = [core._image_cover(doc[i]) for i in range(min(3, n))]
        out["text_quality"] = pdf_text_quality(path)
    finally:
        doc.close()
    if max(covers) < 0.6:
        out.update(kind="texte", action="garder", why="PDF numérique (texte) : rien à retoucher")
        return out
    out["kind"] = "scan"
    q = None
    try:
        import scanner
        q = scanner.pdf_scan_quality(path)
    except Exception:
        log_exception("Qualite du scan")
    out["level"] = (q or {}).get("level", "")
    readable = out["text_quality"] >= 0.45
    if out["level"] == "bon" and readable:
        out.update(action="garder", why="scan net et déjà lisible")
    elif out["level"] in ("moyen", "faible"):
        out.update(action="retoucher", why=(q or {}).get("summary", "scan à améliorer")[:160])
    elif not readable:
        out.update(action="retoucher", why="texte absent ou peu lisible : retouche et lecture OCR")
    else:
        out.update(action="garder", why="scan lisible")
    return out


def adapt_params(path, params, dpi=100):
    """Reglages de la retouche adaptes a CE fichier : le contraste et le gamma ne sont ajustes automatiquement que si le préréglage choisi ne les fixe pas."""
    p = dict(params or {})
    try:
        fitz = core.fitz
        doc = fitz.open(str(path))
        try:
            img = core.render_page_img(doc[0], dpi, False)
        finally:
            doc.close()
        auto = core.auto_params(img)
        if not p.get("contrast"):
            p["contrast"] = auto.get("contrast", 0)
        if abs(float(p.get("gamma", 1.0) or 1.0) - 1.0) < 1e-9:
            p["gamma"] = auto.get("gamma", 1.0)
    except Exception:
        log_exception("Reglages adaptes")
    return p


def smart_retouch_batch(files, params, dpi=300, quality=85, do_ocr=True, only_needed=True, adaptive=True, keep_best=True, progress=None, cancel=None):
    """Retouche un lot de PDF. Retourne une liste (un element par fichier) :
    {'file','path' (PDF retouche ou None),'status','note','kind','level','before','after'}.
    status : 'retouché' | 'gardé' | 'original conservé' | 'échec' | 'annulé'. Le fichier retouché n'est utilise que s'il est choisi (path) ; l'original n'est jamais modifie."""
    res, n = [], len(files)
    for i, f in enumerate(files):
        item = {"file": str(f), "path": None, "status": "", "note": "", "kind": "", "level": "", "before": 0.0, "after": None}
        res.append(item)
        if cancel and cancel():
            item.update(status="annulé", note="lot annulé"); continue
        try:
            tri = triage_scan(f)
            item.update(kind=tri["kind"], level=tri["level"], before=tri["text_quality"], note=tri["why"])
            if tri["kind"] == "erreur":
                item.update(status="échec"); continue
            if only_needed and tri["action"] == "garder":
                item["status"] = "gardé"; continue
            p = adapt_params(f, params) if adaptive else dict(params or {})
            sub = (lambda v, msg, i=i, f=f: progress(int((i * 100 + v) / n), f"Fichier {i + 1}/{n} ({Path(f).name}) : {msg}")) if progress else None
            path = core.retouch_pdf(f, p, None, dpi, quality, do_ocr, sub)
            after = pdf_text_quality(path) if do_ocr else None
            item["after"] = after
            if keep_best and after is not None and tri["text_quality"] > 0.2 and after + 0.02 < tri["text_quality"]:
                try:
                    Path(path).unlink()
                except OSError:
                    pass
                item.update(status="original conservé", note=f"la lecture était meilleure avant la retouche ({tri['text_quality']:.0%} contre {after:.0%})")
            else:
                item.update(path=path, status="retouché")
        except Exception as e:
            log_exception(f"Retouche en lot intelligente : {f}")
            item.update(status="échec", note=str(e)[:200])
    if progress:
        progress(100, "Terminé")
    return res


# ================================================================== 2. FAMILLES DE DOCUMENTS
def family_key(a):
    """(cle, libelle) de la famille d'un document analyse : meme style, sinon meme (type, emetteur), sinon meme type."""
    tid = a.get("template_id")
    if tid:
        return f"s{tid}", a.get("template_name") or f"Style {tid}"
    t, iss = clean(a.get("doc_type") or ""), clean(a.get("issuer") or "")
    if t and iss:
        return f"ti:{fold(t)}|{fold(iss)}", f"{t} · {iss}"
    if t:
        return f"t:{fold(t)}", t
    return "?", "Non identifié"


# ================================================================== 3. CONFIGURATION EXPORTABLE
CONFIG_TABLES = (
    ("categories", ("name",), ("name",)),
    ("tags", ("name", "color"), ("name",)),
    ("field_defs", ("name", "ftype"), ("name",)),
    ("subjects", ("name", "kind", "note"), ("name",)),
    ("type_alias", ("alias", "canonical"), ("alias",)),
    ("type_category", ("type_fold", "doc_type", "category"), ("type_fold",)),
    ("client_aliases", ("alias_key", "canonical"), ("alias_key",)),
    ("issuer_alias", ("alias", "canonical", "n"), ("alias",)),
    ("import_rules", ("name", "field", "op", "value", "actions", "active"), ("name",)),
    ("saved_views", ("name", "filters", "pinned"), ("name",)),
)
CONFIG_META = ("name_pattern",)


@_ext
def export_config(self, dest, with_styles=True):
    """Fichier .json avec la configuration : rangements, etiquettes, champs, sujets, regroupements de types, rangement par type, alias, regles, vues, modele de nom et (option) styles appris."""
    self._g14_schema()
    data = {"archiveo_config": 1, "exported": datetime.now().isoformat(timespec="seconds"), "version": getattr(core, "APP_VERSION", ""), "tables": {}, "meta": {}}
    for tbl, cols, _key in CONFIG_TABLES:
        try:
            data["tables"][tbl] = [dict(r) for r in self.conn.execute(f"SELECT {', '.join(cols)} FROM {tbl}")]
        except sqlite3.Error:
            data["tables"][tbl] = []
    for k in CONFIG_META:
        v = self.meta_get(k, "")
        if v:
            data["meta"][k] = v
    data["styles"] = None
    if with_styles:
        ids = [r[0] for r in self.conn.execute("SELECT id FROM templates")]
        if ids:
            tmp = Path(tempfile.mkdtemp()) / "styles.json"
            self.export_templates(ids, tmp)
            data["styles"] = json.loads(tmp.read_text(encoding="utf-8"))
            shutil.rmtree(tmp.parent, ignore_errors=True)
    Path(dest).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return {"tables": {k: len(v) for k, v in data["tables"].items() if v}, "styles": len((data["styles"] or {}).get("styles", []))}


@_ext
def import_config(self, src, with_styles=True):
    """Fusionne une configuration exportee : ce qui existe deja n'est pas ecrase (sauf le modele de nom) ; les styles de meme nom sont ignores.
    Retourne {'ajoutes': {table: n}, 'styles': n, 'meta': [cles]}."""
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    if data.get("archiveo_config") != 1:
        raise ValueError("Ce fichier n'est pas une configuration Archiveo.")
    self._g14_schema()
    self.restore_point("import de configuration", force=True)
    out = {"ajoutes": {}, "styles": 0, "meta": []}
    for tbl, cols, key in CONFIG_TABLES:
        rows = (data.get("tables") or {}).get(tbl) or []
        n = 0
        for r in rows:
            vals = [r.get(c_) for c_ in cols]
            cond = " AND ".join(f"{k} = ?" for k in key)
            if self.conn.execute(f"SELECT 1 FROM {tbl} WHERE {cond}", [r.get(k) for k in key]).fetchone():
                continue
            try:
                self.conn.execute(f"INSERT INTO {tbl}({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals); n += 1
            except sqlite3.Error:
                log_exception(f"Import de configuration : {tbl}")
        if n:
            out["ajoutes"][tbl] = n
    for k, v in (data.get("meta") or {}).items():
        if k in CONFIG_META:
            self.meta_set(k, v); out["meta"].append(k)
    self.conn.commit()
    st = data.get("styles") if with_styles else None
    if st and st.get("styles"):
        have = {r[0] for r in self.conn.execute("SELECT name FROM templates")}
        new = [s for s in st["styles"] if (s.get("template") or {}).get("name") not in have]
        if new:
            tmp = Path(tempfile.mkdtemp()) / "styles.json"
            tmp.write_text(json.dumps(dict(st, styles=new), ensure_ascii=False, default=str), encoding="utf-8")
            out["styles"] = len(self.import_templates(tmp))
            shutil.rmtree(tmp.parent, ignore_errors=True)
    self.log_action("configuration", None, f"Configuration importée : {out}")
    return out


# ================================================================== 4. ARCHIVE AUTONOME (fiches de metadonnees)
SIDECAR_VERSION = 1
_SC_CACHE = {}


def sidecar_dir():
    return core.DIRS["lib"] / ".archiveo_meta"


def sidecar_file(sha):
    return sidecar_dir() / f"{sha}.json"


def _doc_columns(conn):
    return [r[1] for r in conn.execute("PRAGMA table_info(documents)")]


@_ext
def doc_meta(self, doc_id):
    """Toutes les informations d'un document (colonnes, texte, etiquettes, sujet, champs personnalises) pour sa fiche autonome."""
    r = self.conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not r:
        return None
    d = {k: r[k] for k in r.keys() if k != "id"}
    d["tags"] = self.doc_tag_names(doc_id)
    sub = self.conn.execute("SELECT name FROM subjects WHERE id=?", (r["subject_id"],)).fetchone() if r["subject_id"] else None
    d["subject"] = sub[0] if sub else ""
    d["custom_fields"] = {x[0]: x[1] for x in self.conn.execute("SELECT f.name, v.value FROM doc_fields v JOIN field_defs f ON f.id=v.field_id WHERE v.doc_id=? AND COALESCE(v.value,'')<>''", (doc_id,))}
    d["archiveo_sidecar"] = SIDECAR_VERSION
    return d


def _sig(self, rows, tags, fields):
    out = {}
    for r in rows:
        out[r["id"]] = (r["sha256"], r["stored_path"], r["title"], r["category"], r["doc_type"], r["issuer"], r["number"], r["amount"], r["doc_date"], r["status"], r["subject_id"],
                        r["fields_json"], r["template_id"], r["keep_until"], r["rule_id"], r["tl"], tuple(tags.get(r["id"], ())), tuple(sorted(fields.get(r["id"], {}).items())))
    return out


@_ext
def sidecars_pending(self):
    """Identifiants des documents dont la fiche autonome est absente ou n'est plus a jour (sans lire le texte)."""
    rows = self.conn.execute("SELECT id, sha256, stored_path, title, category, doc_type, issuer, number, amount, doc_date, status, subject_id, fields_json, template_id, keep_until, rule_id, length(COALESCE(text,'')) AS tl FROM documents").fetchall()
    tags = {}
    for x in self.conn.execute("SELECT d.doc_id, t.name FROM doc_tags d JOIN tags t ON t.id=d.tag_id ORDER BY t.name COLLATE NOCASE"):
        tags.setdefault(x[0], []).append(x[1])
    fields = {}
    for x in self.conn.execute("SELECT v.doc_id, f.name, v.value FROM doc_fields v JOIN field_defs f ON f.id=v.field_id WHERE COALESCE(v.value,'')<>''"):
        fields.setdefault(x[0], {})[x[1]] = x[2]
    sig = _sig(self, rows, tags, fields); sha = {r["id"]: r["sha256"] for r in rows}; todo = []
    for i, s in sig.items():
        if _SC_CACHE.get(i) != s or not sidecar_file(sha[i]).exists():
            todo.append(i)
    self._sc_sigs = sig
    return todo


@_ext
def write_sidecars(self, ids):
    """Ecrit la fiche autonome de chaque document (Bibliotheque/.archiveo_meta/<sha256>.json) ; retourne le nombre de fiches ecrites."""
    n = 0
    sigs = getattr(self, "_sc_sigs", {})
    sidecar_dir().mkdir(parents=True, exist_ok=True)
    for i in ids:
        d = self.doc_meta(i)
        if not d or not d.get("sha256"):
            continue
        try:
            tmp = sidecar_file(d["sha256"]).with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
            os.replace(tmp, sidecar_file(d["sha256"])); n += 1
            if i in sigs:
                _SC_CACHE[i] = sigs[i]
        except OSError:
            log_exception("Fiche autonome")
    return n


@_ext
def rebuild_from_sidecars(self, progress=None):
    """Recree dans la base les documents dont la fiche autonome existe mais qui sont absents (base perdue ou restauree a une date ancienne), a condition que leur PDF soit dans la bibliotheque.
    Retourne {'ajoutes', 'deja', 'sans_pdf'}."""
    self._g14_schema()
    self.restore_point("reconstruction depuis les fiches", force=True)
    out = {"ajoutes": 0, "deja": 0, "sans_pdf": 0}
    d = sidecar_dir()
    if not d.exists():
        return out
    known = {r[0] for r in self.conn.execute("SELECT sha256 FROM documents")}
    lib = core.DIRS["lib"]; by_name = {}
    for p in lib.rglob("*.pdf"):
        by_name.setdefault(p.name.lower(), []).append(p)
    cols = [c_ for c_ in _doc_columns(self.conn) if c_ != "id"]
    tpl_ids = {r[0] for r in self.conn.execute("SELECT id FROM templates")}
    files = sorted(d.glob("*.json")); n = len(files)
    for k, f in enumerate(files):
        if progress and k % 20 == 0:
            progress(int(k * 100 / max(1, n)), f"Fiche {k + 1}/{n}")
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sha = data.get("sha256")
        if not sha:
            continue
        if sha in known:
            out["deja"] += 1; continue
        pdf = Path(data.get("stored_path") or "")
        if not pdf.is_file():
            cand = by_name.get(pdf.name.lower(), [])
            pdf = cand[0] if cand else None
        if not pdf:
            out["sans_pdf"] += 1; continue
        row = {c_: data.get(c_) for c_ in cols if c_ in data}
        row["stored_path"] = str(pdf)
        if row.get("template_id") not in tpl_ids:
            row["template_id"] = None
        row["subject_id"] = self.subject_id_by_name(data.get("subject")) if data.get("subject") else None
        try:
            cur = self.conn.execute(f"INSERT INTO documents({', '.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        except sqlite3.Error:
            log_exception("Reconstruction depuis les fiches"); continue
        did = cur.lastrowid; known.add(sha)
        for t in data.get("tags") or []:
            self.tag_apply([did], add=[t])
        for name, val in (data.get("custom_fields") or {}).items():
            self.conn.execute("INSERT OR IGNORE INTO field_defs(name) VALUES (?)", (name,))
            fid = self.conn.execute("SELECT id FROM field_defs WHERE name=?", (name,)).fetchone()[0]
            self.conn.execute("INSERT OR REPLACE INTO doc_fields(doc_id, field_id, value) VALUES (?,?,?)", (did, fid, val))
        out["ajoutes"] += 1
    self.conn.commit()
    if progress:
        progress(100, "Terminé")
    self.log_action("reconstruction", None, f"Reconstruction depuis les fiches autonomes : {out}")
    return out


# ================================================================== 5. TABLEAU ANNUEL DES FICHES DE PAIE
@_ext
def payslip_table(self, issuer=None):
    """Fiches de paie classees, par annee et par mois. {'issuers': [...], 'years': [{'year','months': {1..12: {'ids','net','issuers','dup'}}, 'total','count','avg','missing'}]}.
    Le net d'un mois = valeur finale de la fiche ; en cas de doublon, la premiere fiche compte (le mois est signale). Les mois manquants ne sont comptes qu'entre la premiere et la derniere fiche."""
    rows = [r for r in self.conn.execute("SELECT id, title, issuer, doc_type, doc_date, year, month, amount, text FROM documents WHERE status='classé' ORDER BY doc_date, id") if is_payslip(r["doc_type"])]
    issuers = sorted({clean(r["issuer"] or "") for r in rows if clean(r["issuer"] or "")})
    per = {}
    for r in rows:
        if issuer and clean(r["issuer"] or "") != issuer:
            continue
        ym = None
        try:
            ym = ged14.payslip_period(r["text"]) if ged14 else None
        except Exception:
            ym = None
        if not ym:
            iso = str(r["doc_date"] or "")[:10]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
                ym = (int(iso[:4]), int(iso[5:7]))
            elif re.fullmatch(r"\d{4}", str(r["year"] or "")) and str(r["month"] or "").isdigit() and 1 <= int(r["month"]) <= 12:
                ym = (int(r["year"]), int(r["month"]))
        if not ym:
            continue
        per.setdefault(ym, []).append(r)
    if not per:
        return {"issuers": issuers, "years": []}
    first, last = min(per), max(per)
    years = []
    for y in range(first[0], last[0] + 1):
        months, total, cnt, miss = {}, 0.0, 0, []
        for mo in range(1, 13):
            docs = per.get((y, mo), [])
            if docs:
                nets = [_amount_float(d["amount"]) for d in docs]
                net = next((v for v in nets if v is not None), None)
                months[mo] = {"ids": [d["id"] for d in docs], "net": net, "issuers": sorted({clean(d["issuer"] or "") for d in docs}), "dup": len(docs) > 1}
                cnt += 1; total += net or 0.0
            elif (y, mo) > first and (y, mo) < last:
                miss.append(mo)
        years.append({"year": y, "months": months, "total": round(total, 2), "count": cnt, "avg": round(total / cnt, 2) if cnt else 0.0, "missing": miss})
    return {"issuers": issuers, "years": years}


# ================================================================== 6. RELECTURE AVEC COMPARAISON AVANT / APRES
COMPARE_FIELDS = ("date", "amount", "client", "number", "issuer")


@_ext
def reread_compare(self, fields=COMPARE_FIELDS):
    """Relit TOUS les documents classes avec le moteur actuel sans rien modifier : [{'field','id','title','old','new'}]."""
    out = []
    for f in fields:
        try:
            res = self.redetect_dates(None, only_suspect=False) if f == "date" else self.redetect_field(f, None, only_suspect=False)
        except Exception:
            log_exception(f"Relecture comparee : {f}"); continue
        for did, title, old, new in res:
            out.append({"field": f, "id": did, "title": title or "", "old": old or "", "new": new or ""})
    return out


@_ext
def reread_apply(self, picks):
    """Applique les differences choisies [(champ, id)] ; point de restauration avant. Retourne {champ: nombre}."""
    by = {}
    for f, i in picks:
        by.setdefault(f, []).append(i)
    if not by:
        return {}
    self.restore_point("relecture comparée", force=True)
    done = {}
    for f, ids in by.items():
        res = self.redetect_dates(ids, only_suspect=False, apply=True) if f == "date" else self.redetect_field(f, ids, only_suspect=False, apply=True)
        done[f] = len(res)
    return done



# ================================================================== 7. UN SEUL STYLE PAR TYPE DE DOCUMENT
CONFIG = {"one_style": False}              # activé par l'application selon le réglage (par défaut : oui)
GENERIC_TYPES = {"", "document", "autre", "divers", "inconnu"}


def configure(one_style=True):
    CONFIG["one_style"] = bool(one_style)


def generic_type(t):
    return fold(t or "") in GENERIC_TYPES


@_ext
def style_exempt_types(self):
    try:
        return set(json.loads(self.meta_get("style_exempt_types", "[]") or "[]"))
    except ValueError:
        return set()


@_ext
def set_style_exempt(self, types, exempt=True):
    cur = self.style_exempt_types()
    for t in types:
        (cur.add if exempt else cur.discard)(fold(t))
    self.meta_set("style_exempt_types", json.dumps(sorted(cur)))


def _style_docs(self):
    return {r[0]: r[1] for r in self.conn.execute("SELECT template_id, COUNT(*) FROM documents WHERE template_id IS NOT NULL GROUP BY template_id")}


@_ext
def style_type_groups(self):
    """Types de document qui ont plusieurs styles : [{'type','styles':[{'id','name','docs','issuer','layouts'}],'issuers':[...],'keep'(style le plus utilise),'exempt'}]."""
    docs = _style_docs(self); ex = self.style_exempt_types(); by = {}
    for r in self.conn.execute("SELECT id, name, doc_type, issuer_name, page_hashes FROM templates ORDER BY id"):
        if generic_type(r["doc_type"]):
            continue
        try:
            lay = len(json.loads(r["page_hashes"] or "[]"))
        except ValueError:
            lay = 0
        by.setdefault(fold(r["doc_type"]), {"type": r["doc_type"], "styles": []})["styles"].append({"id": r["id"], "name": r["name"], "docs": docs.get(r["id"], 0), "issuer": clean(r["issuer_name"] or ""), "layouts": lay})
    out = []
    for k, grp in by.items():
        if len(grp["styles"]) < 2:
            continue
        grp["issuers"] = sorted({s["issuer"] for s in grp["styles"] if s["issuer"]}, key=fold)
        grp["keep"] = max(grp["styles"], key=lambda s: (s["docs"], -s["id"]))["id"]
        grp["exempt"] = k in ex
        out.append(grp)
    return sorted(out, key=lambda g_: (-len(g_["styles"]), fold(g_["type"])))


@_ext
def merge_keep_style(self, keep, drop):
    """Fusionne le style `drop` dans `keep` (style_snapshot, zones manquantes, mises en page, emplacements appris) ; en plus, la zone « montant » de `drop` devient
    un emplacement appris de `keep` quand les deux en avaient une (le style evolue au lieu de perdre la mise en page). Les documents deja importes ne changent pas :
    seul leur lien interne vers le style est mis a jour."""
    k, d = self.template_get(keep), self.template_get(drop)
    if not k or not d or keep == drop:
        return {}
    kz = {z["field"] for z in k["zones"]}
    res = self.merge_templates(keep, drop)
    now = datetime.now().isoformat(timespec="seconds")
    for z in d["zones"]:
        if z["field"] == "montant" and "montant" in kz:
            self.conn.execute("INSERT INTO zone_votes(scope, field, page, x0, y0, x1, y1, label, col, votes, updated) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (f"t{keep}", "amount", int(z.get("page") or 0), z["x0"], z["y0"], z["x1"], z["y1"], z.get("label") or "", 0, 2, now))
    self.conn.commit()
    return res


@_ext
def one_style_per_type(self, plan):
    """plan {type: id du style conserve} : tous les autres styles de ce type sont fusionnes dans celui-la. Point de restauration avant.
    Retourne {'types','styles','documents'} ; documents = liens internes mis a jour (aucun document n'est relu ni modifie)."""
    groups = {fold(g_["type"]): g_ for g_ in self.style_type_groups()}
    todo = []
    for t, keep in (plan or {}).items():
        g_ = groups.get(fold(t))
        if g_ and keep in {s["id"] for s in g_["styles"]}:
            todo.append((g_, keep))
    out = {"types": 0, "styles": 0, "documents": 0}
    if not todo:
        return out
    self.restore_point("un seul style par type", force=True)
    for g_, keep in todo:
        for s in g_["styles"]:
            if s["id"] != keep:
                out["documents"] += (self.merge_keep_style(keep, s["id"]) or {}).get("documents", 0); out["styles"] += 1
        out["types"] += 1
    self.log_action("style", None, f"Un seul style par type : {out}")
    return out


_orig_save_template = core.Database.save_template


def _save_template(self, name, doc_type, category, anchors, zones, *a, **k):
    """Un nouveau style d'un type qui en a deja un s'ajoute a ce style (il evolue) au lieu d'en creer un second."""
    tid = _orig_save_template(self, name, doc_type, category, anchors, zones, *a, **k)
    self._style_absorbed = None
    try:
        if CONFIG["one_style"] and not generic_type(doc_type) and fold(doc_type) not in self.style_exempt_types():
            same = [r["id"] for r in self.conn.execute("SELECT id, doc_type FROM templates WHERE id<>? ORDER BY id", (tid,)) if fold(r["doc_type"]) == fold(doc_type)]
            if same:
                docs = _style_docs(self); keep = max(same, key=lambda i: (docs.get(i, 0), -i))
                kname = (self.template_get(keep) or {}).get("name", "")
                self.merge_keep_style(keep, tid)
                self._style_absorbed = {"new": tid, "keep": keep, "name": kname}
                log(f"Un seul style par type : le nouveau style « {name} » est ajouté au style #{keep} « {kname} »")
                return keep
    except Exception:
        log_exception("Un seul style par type")
    return tid


core.Database.save_template = _save_template


# ================================================================== 8. STYLES CONNUS : DUPLIQUER, FIGER, TESTER A BLANC (aucun document classe n'est touche)
@_ext
def style_locked_ids(self):
    try:
        return {int(x) for x in json.loads(self.meta_get("locked_styles", "[]") or "[]")}
    except (ValueError, TypeError):
        return set()


@_ext
def style_is_locked(self, tid):
    try:
        return bool(tid) and int(tid) in self.style_locked_ids()
    except (ValueError, TypeError):
        return False


@_ext
def style_set_locked(self, tid, locked=True):
    """Un style fige n'evolue plus tout seul pendant les imports (mise en page, valeur finale, emetteur, zones). Les modifications faites par l'utilisateur restent possibles."""
    cur = self.style_locked_ids()
    (cur.add if locked else cur.discard)(int(tid))
    self.meta_set("locked_styles", json.dumps(sorted(cur)))
    log(f"Style #{tid} {'fige' if locked else 'libere'}")


@_ext
def duplicate_template(self, tid, name=None):
    """Copie un style (infos, signature, mises en page apprises, zones avec leurs logos) sous un autre nom. Aucun document n'est rattache a la copie et aucun document n'est modifie."""
    t = self.conn.execute("SELECT * FROM templates WHERE id=?", (tid,)).fetchone()
    if not t:
        raise ValueError("Style introuvable")
    cols = [k for k in t.keys() if k != "id"]
    d = {k: t[k] for k in cols}
    d["name"] = (name or "").strip() or f"{t['name']} (copie)"
    d["created_at"] = datetime.now().isoformat()
    new = self.conn.execute(f"INSERT INTO templates({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [d[k] for k in cols]).lastrowid
    for z in self.conn.execute("SELECT * FROM zones WHERE template_id=?", (tid,)).fetchall():
        zc = [k for k in z.keys() if k not in ("id", "template_id")]
        self.conn.execute(f"INSERT INTO zones(template_id,{','.join(zc)}) VALUES (?,{','.join('?' * len(zc))})", [new] + [z[k] for k in zc])
    self.conn.commit()
    log(f"Style #{tid} duplique en #{new} : {d['name']}")
    return new


def _same_value(key, a, b):
    if key == "amount":
        try:
            return abs(_amount_float(a) - _amount_float(b)) < 0.005
        except Exception:
            pass
    return fold(str(a or "")) == fold(str(b or ""))


@_ext
def style_test_documents(self, tid, limit=30):
    """Lecture a blanc : relit les documents classes d'un style avec le style tel qu'il est maintenant et compare a ce qui est enregistre. N'ecrit RIEN dans la base ni sur les documents.
    Retourne [{'id','title','error','fields':[{'label','stored','read','same'}]}]."""
    out = []
    tpls, issuers = self.templates(), self.known_issuers()
    for d in self.template_documents(tid, limit):
        r = self.conn.execute("SELECT doc_date, amount, issuer FROM documents WHERE id=?", (d["id"],)).fetchone()
        item = {"id": d["id"], "title": d["title"], "error": "", "fields": []}
        try:
            b = core.analyze_pdf(d["stored_path"], tpls, force_tpl_id=tid, known_issuers=issuers)
            for label_, key, stored in (("Date", "date", r["doc_date"]), ("Valeur finale", "amount", r["amount"]), ("Émetteur", "issuer", r["issuer"])):
                read = b.get(key) or ""
                item["fields"].append({"label": label_, "stored": stored or "", "read": read, "same": _same_value(key, read, stored)})
        except Exception as e:
            log_exception(f"Test du style #{tid} sur le document {d['id']}")
            item["error"] = str(e)
        out.append(item)
    return out


# ================================================================== 9. TYPES DE DOCUMENTS DEJA CONNUS (liste deroulante du champ « Type »)
DEFAULT_DOC_TYPES = ("Facture", "Fiche de paie", "Relevé bancaire", "Contrat", "Impôts", "Assurance", "Justificatif", "Devis", "Document")


@_ext
def known_doc_types(self):
    """Types deja utilises (les plus frequents d'abord), types des styles connus, puis types usuels : sans doublon (casse et accents ignores). Sert a la liste deroulante du champ « Type »."""
    seen, out = set(), []
    try: rows = sorted(self.doc_type_counts(), key=lambda r: (-int(r[1]), fold(r[0])))
    except Exception: rows = []
    try: tpl = [t.get("doc_type") or "" for t in self.templates()]
    except Exception: tpl = []
    for t in [r[0] for r in rows] + sorted(tpl, key=fold) + list(DEFAULT_DOC_TYPES):
        t = (t or "").strip(); k = fold(t)
        if t and k not in seen:
            seen.add(k); out.append(t)
    return out
