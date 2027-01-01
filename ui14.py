# -*- coding: utf-8 -*-
"""Archiveo 14 - fenetres ajoutees (hors de main.py) : documents classes automatiquement a controler, trous dans les series, historique et fiabilite des styles,
synthese mensuelle, controle d'integrite, validation en tableau. Les fonctions utilitaires de main.py (apercu PDF, ouverture de fichiers) sont passees en parametre."""
import csv
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import time

import core
import ged14
import ged15
from core import log, log_exception


def fold_key(s):
    return core.fold(s or "")


def label(text, kind=""):
    w = QLabel(text); w.setObjectName(kind) if kind else None; w.setWordWrap(kind in ("muted", "warn", "step")); return w


def fit(dlg, w, h, min_w=700, min_h=480):
    try:
        g = QApplication.primaryScreen().availableGeometry()
        dlg.resize(max(min_w, min(w, g.width() - 60)), max(min_h, min(h, g.height() - 80)))
    except Exception:
        dlg.resize(w, h)


def table(headers, widths=None):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setStretchLastSection(True); t.verticalHeader().setVisible(False)
    for i, w_ in enumerate(widths or []):
        t.setColumnWidth(i, w_)
    return t


def add_row(t, values, data=None):
    i = t.rowCount(); t.insertRow(i)
    for j, v in enumerate(values):
        it = QTableWidgetItem(str(v if v is not None else "")); it.setData(Qt.UserRole, data); t.setItem(i, j, it)
    return i


def selected_data(t):
    return sorted({t.item(ix.row(), 0).data(Qt.UserRole) for ix in t.selectedIndexes() if t.item(ix.row(), 0) is not None and t.item(ix.row(), 0).data(Qt.UserRole) is not None})


# ---------------------------------------------------------------- documents classes automatiquement
class AutoReviewDialog(QDialog):
    """Documents classes sans validation : on les controle, on les confirme (la confiance du style monte) ou on les rouvre pour correction."""

    def __init__(self, parent, db, open_path, reopen):
        super().__init__(parent); self.db, self.open_path, self.reopen = db, open_path, reopen
        self.setWindowTitle("Documents classés automatiquement : à contrôler"); fit(self, 1000, 620)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Ces documents ont été classés sans fenêtre de validation parce que leur style est sûr. Confirmez-les (la confiance du style augmente) ou rouvrez-les pour les corriger : toute correction fait retomber la confiance du champ concerné.", "muted"))
        self.t = table(["Titre", "Émetteur", "Type", "Date", "Valeur", "Classé le"], [300, 150, 110, 90, 90, 130]); lay.addWidget(self.t, 1)
        self.t.doubleClicked.connect(lambda *_: self.open_selected())
        r = QHBoxLayout()
        for txt, fn, sec in (("✔ Valider la sélection", self.accept_selected, False), ("✔ Tout valider", self.accept_all, True), ("↩ Rouvrir pour correction", self.reopen_selected, True), ("Ouvrir le PDF", self.open_selected, True), ("Fermer", self.accept, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        lay.addLayout(r); self.load()

    def load(self):
        self.t.setRowCount(0); self.rows = self.db.auto_pending()
        for r in self.rows:
            add_row(self.t, [r["title"], r["issuer"], r["doc_type"], r["doc_date"], r["amount"], (r["ts"] or "")[:16].replace("T", " ")], r["id"])

    def accept_selected(self):
        ids = selected_data(self.t)
        if not ids: QMessageBox.information(self, "Contrôle", "Sélectionnez des documents."); return
        self.db.auto_review_accept(ids); self.load()

    def accept_all(self):
        self.db.auto_review_accept([r["id"] for r in self.rows]); self.load()

    def open_selected(self):
        ids = selected_data(self.t)
        r = next((x for x in self.rows if ids and x["id"] == ids[0]), None)
        if r and r["stored_path"]: self.open_path(r["stored_path"])

    def reopen_selected(self):
        ids = selected_data(self.t)
        if not ids: QMessageBox.information(self, "Contrôle", "Sélectionnez des documents."); return
        self.accept(); self.reopen(ids)


# ---------------------------------------------------------------- trous dans les series
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def human_month(iso):
    """« 2024-07 » -> « juillet 2024 »."""
    m = re.fullmatch(r"(\d{4})-(\d{2})", str(iso or ""))
    return f"{_MOIS[int(m.group(2)) - 1]} {m.group(1)}" if m and 1 <= int(m.group(2)) <= 12 else str(iso or "")


class GapsDialog(QDialog):
    """Trous dans les series : une ligne par serie (emetteur, personne, type), mois ecrits en toutes lettres, texte grand et jamais coupe. Les noms lies (nom de jeune fille) forment une seule serie."""

    def __init__(self, parent, gaps):
        super().__init__(parent); self.setWindowTitle("Trous dans mes séries de documents"); fit(self, 1180, 680, 760, 460); self.setStyleSheet("QTableWidget { font-size:15px; } QHeaderView::section { font-size:14px; }")
        lay = QVBoxLayout(self)
        intro = label("Un « trou » est un mois sans document AU MILIEU d'une série régulière (fiches de paie, factures mensuelles...). Les fiches de paie d'une même personne sont regroupées même si son nom a changé : utilisez « Lier deux noms » pour le nom de jeune fille.", "muted"); intro.setWordWrap(True); lay.addWidget(intro)
        total = sum(len(g["missing"]) for g in gaps)
        lay.addWidget(label(f"✔ Aucun trou détecté." if not gaps else f"{len(gaps)} série(s) avec des trous, {total} mois manquant(s) au total.", "step"))
        t = table(["Émetteur et personne", "Période couverte", "Documents", "Mois manquants"], [420, 230, 110, 330]); t.setWordWrap(True); t.setTextElideMode(Qt.ElideNone)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch); lay.addWidget(t, 1)
        for g in gaps:
            who = f"{g['issuer']}\n{g['doc_type']}" + (f" - {g['client']}" if g.get("client") else "")
            miss = ", ".join(human_month(x) for x in g["missing"])
            i = add_row(t, [who, f"{human_month(g['first'])}\nà {human_month(g['last'])}", g["n"], miss])
            for j in range(4): t.item(i, j).setToolTip(f"{who}\nManquant : {miss}")
        t.resizeRowsToContents()
        r = QHBoxLayout(); p = parent
        b1 = QPushButton("🗓  Voir la chronologie"); b1.setObjectName("secondary"); b1.clicked.connect(lambda: (self.accept(), p.goto(11)) if hasattr(p, "goto") else self.accept())
        b2 = QPushButton("🔗  Lier deux noms (nom de jeune fille)..."); b2.setObjectName("secondary"); b2.clicked.connect(lambda: (self.accept(), p.person_links_ui()) if hasattr(p, "person_links_ui") else None)
        b3 = QPushButton("Fermer"); b3.clicked.connect(self.accept)
        for b in (b1, b2): r.addWidget(b)
        r.addStretch(); r.addWidget(b3); lay.addLayout(r)


# ---------------------------------------------------------------- styles : historique et fiabilite
class StyleHistoryDialog(QDialog):
    def __init__(self, parent, db, tid, name):
        super().__init__(parent); self.db, self.tid, self.restored = db, tid, False
        self.setWindowTitle(f"Historique du style « {name} »"); fit(self, 780, 520, 600, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Une copie complète du style (zones, logo, mise en page, emplacements et libellés appris) est faite avant chaque modification, oubli, fusion ou suppression. Restaurer une copie est lui-même réversible.", "muted"))
        self.lst = QListWidget(); lay.addWidget(self.lst, 1)
        r = QHBoxLayout(); b1 = QPushButton("↩ Restaurer cette copie"); b1.clicked.connect(self.restore); b2 = QPushButton("Fermer"); b2.setObjectName("secondary"); b2.clicked.connect(self.accept)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); lay.addLayout(r); self.load()

    def load(self):
        self.lst.clear()
        for h in self.db.style_history(self.tid):
            it = QListWidgetItem(f"{h['ts'][:16].replace('T', ' ')}   —   {h['reason'] or 'copie'}"); it.setData(Qt.UserRole, h["id"]); self.lst.addItem(it)
        if not self.lst.count(): self.lst.addItem("Aucune copie pour l'instant : elles se créent à la prochaine modification du style.")

    def restore(self):
        it = self.lst.currentItem()
        if not it or it.data(Qt.UserRole) is None: return
        if QMessageBox.question(self, "Restaurer", f"Remettre le style dans l'état du {it.text().split('   —')[0]} ?\nL'état actuel est d'abord copié dans l'historique : vous pourrez revenir en arrière.") != QMessageBox.Yes: return
        if self.db.style_restore(it.data(Qt.UserRole)):
            self.restored = True; QMessageBox.information(self, "Restaurer", "Style restauré."); self.load()


class StyleReliabilityDialog(QDialog):
    ICON = {"fiable": "🟢", "en apprentissage": "🟡", "à surveiller": "🟠", "inutilisé": "⚪"}

    def __init__(self, parent, db):
        super().__init__(parent); self.setWindowTitle("Fiabilité de mes styles"); fit(self, 940, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Part des champs lus justes (comparés à ce que vous avez validé) par style. 🟢 fiable : 20 lectures ou plus, 95 % justes · 🟠 à surveiller : moins de 85 % · ⚪ inutilisé : aucun document depuis 6 mois.", "muted"))
        t = table(["", "Style", "Statut", "Documents", "Dernier import", "Lectures contrôlées", "Justes"], [30, 280, 130, 90, 110, 130, 80]); lay.addWidget(t, 1)
        order = {"à surveiller": 0, "en apprentissage": 1, "fiable": 2, "inutilisé": 3}
        for s in sorted(db.style_reliability(), key=lambda s: (order.get(s["status"], 9), s["name"].lower())):
            add_row(t, [self.ICON.get(s["status"], ""), s["name"], s["status"], s["docs"], s["last"], s["samples"], f"{s['rate']:.0%}" if s["rate"] is not None else "-"], s["id"])
        b = QPushButton("Fermer"); b.setObjectName("secondary"); b.clicked.connect(self.accept); lay.addWidget(b)


# ---------------------------------------------------------------- synthese mensuelle
class SummaryDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent); self.db = db; self.setWindowTitle("Synthèse mensuelle des valeurs"); fit(self, 960, 680)
        lay = QVBoxLayout(self); f = db.summary_filters()
        top = QHBoxLayout(); self.c_type, self.c_issuer, self.c_client, self.c_year = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        for cb, first, items in ((self.c_type, "Tous les types", f["doc_types"]), (self.c_issuer, "Tous les émetteurs", f["issuers"]), (self.c_client, "Tous les clients / destinataires", f["clients"]), (self.c_year, "Toutes les années", f["years"])):
            cb.addItem(first, None)
            for x in items: cb.addItem(x, x)
            cb.currentIndexChanged.connect(self.refresh); top.addWidget(cb)
        k = self.c_type.findData("Fiche de paie")
        if k > 0: self.c_type.setCurrentIndex(k)
        lay.addLayout(top); self.info = label("", "step"); lay.addWidget(self.info)
        self.t = table(["Période", "Documents", "Total", "Moyenne", "Min", "Max", ""], [90, 90, 110, 110, 100, 100, 260]); lay.addWidget(self.t, 1)
        r = QHBoxLayout(); b1 = QPushButton("Exporter en CSV..."); b1.setObjectName("secondary"); b1.clicked.connect(self.export); b2 = QPushButton("Fermer"); b2.setObjectName("secondary"); b2.clicked.connect(self.accept)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); lay.addLayout(r); self.refresh()

    def fmt(self, v):
        return f"{v:,.2f}".replace(",", " ").replace(".", ",") + " €"

    def refresh(self, *_):
        s = self.db.summary_months(self.c_type.currentData(), self.c_issuer.currentData(), self.c_client.currentData(), self.c_year.currentData())
        self.data = s; self.t.setRowCount(0); mx = max([m["total"] for m in s["months"]] or [1.0]) or 1.0
        for mth in s["months"]:
            i = add_row(self.t, [mth["period"], mth["n"], self.fmt(mth["total"]), self.fmt(mth["avg"]), self.fmt(mth["min"]), self.fmt(mth["max"])])
            bar = QProgressBar(); bar.setRange(0, 1000); bar.setValue(int(1000 * mth["total"] / mx)); bar.setTextVisible(False); self.t.setCellWidget(i, 6, bar)
        self.info.setText(" · ".join(f"{y['year']} : {self.fmt(y['total'])} ({y['n']} doc.)" for y in s["years"]) or "Aucune valeur pour ces critères.")

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Exporter la synthèse", "synthese_mensuelle.csv", "CSV (*.csv)")
        if not p: return
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";"); w.writerow(["Période", "Documents", "Total", "Moyenne", "Min", "Max"])
            for m in self.data["months"]: w.writerow([m["period"], m["n"]] + [f"{m[k]:.2f}".replace(".", ",") for k in ("total", "avg", "min", "max")])
        QMessageBox.information(self, "Export", f"{len(self.data['months'])} ligne(s) exportée(s).")


# ---------------------------------------------------------------- integrite
class IntegrityDialog(QDialog):
    def __init__(self, parent, db, open_folder):
        super().__init__(parent); self.db, self.open_folder, self.res = db, open_folder, None
        self.setWindowTitle("Contrôle d'intégrité de l'archive"); fit(self, 900, 600)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Vérifie que chaque document classé est toujours là, non vide, bien un PDF, et NON MODIFIÉ depuis le dernier contrôle (empreinte SHA-256 mémorisée au premier passage). Le contrôle complet lit tous les fichiers : quelques minutes pour une grosse archive.", "muted"))
        self.prog = QProgressBar(); self.prog.setVisible(False); lay.addWidget(self.prog)
        self.info = label(f"Dernier contrôle : {(db.meta_get('integrity_last') or 'jamais')[:16].replace('T', ' ')}", "step"); lay.addWidget(self.info)
        self.lst = QListWidget(); lay.addWidget(self.lst, 1)
        r = QHBoxLayout()
        for txt, fn, sec in (("Contrôle complet", lambda: self.run(False), False), ("Contrôle rapide (présence)", lambda: self.run(True), True), ("Ces fichiers modifiés sont normaux", self.accept_modified, True), ("Ouvrir le dossier", self.open_sel, True), ("Fermer", self.accept, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        lay.addLayout(r)

    def run(self, quick):
        self.prog.setVisible(True); self.prog.setValue(0); QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            def pr(v, msg): self.prog.setValue(v); QApplication.processEvents()
            self.res = self.db.integrity_scan(pr, quick)
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Controle d'integrite"); QMessageBox.warning(self, "Intégrité", str(e)); return
        QApplication.restoreOverrideCursor(); self.prog.setVisible(False); r = self.res; self.lst.clear()
        for key, lab in (("missing", "Fichier introuvable"), ("empty", "Fichier vide"), ("not_pdf", "Ce n'est plus un PDF"), ("modified", "Fichier modifié depuis le dernier contrôle")):
            for it in r[key]:
                li = QListWidgetItem(f"{lab} : {it['title']}   [{it['path']}]"); li.setData(Qt.UserRole, it); li.setData(Qt.UserRole + 1, key); self.lst.addItem(li)
        n = sum(len(r[k]) for k in ("missing", "empty", "not_pdf", "modified"))
        self.info.setText(f"{r['checked']} fichier(s) contrôlé(s) : " + ("✔ aucun problème" if not n else f"⚠ {n} problème(s)") + (f" · {r['new_hashes']} empreinte(s) mémorisée(s) pour la première fois" if r["new_hashes"] else ""))

    def accept_modified(self):
        ids = [self.lst.item(k).data(Qt.UserRole)["id"] for k in range(self.lst.count()) if self.lst.item(k).data(Qt.UserRole + 1) == "modified"]
        if not ids: QMessageBox.information(self, "Intégrité", "Aucun fichier modifié dans la liste."); return
        if QMessageBox.question(self, "Intégrité", f"Considérer ces {len(ids)} fichier(s) comme normaux (retouche, remplacement voulu) et mémoriser leur nouvelle empreinte ?") == QMessageBox.Yes:
            self.db.integrity_accept(ids); self.run(False)

    def open_sel(self):
        it = self.lst.currentItem()
        if it and it.data(Qt.UserRole): self.open_folder(it.data(Qt.UserRole)["path"])


# ---------------------------------------------------------------- validation en tableau
class BatchValidateDialog(QDialog):
    """Valider plusieurs documents d'un coup : un tableau (corrigez les cellules), l'aperçu du PDF de la ligne, les documents sûrs déjà cochés. Style, type, étiquettes : modifiables ligne par ligne."""
    COLS = ["✔", "Confiance", "Fichier", "Famille / style", "Type", "Émetteur", "Date", "Numéro", "Valeur", "Rangement", "Étiquettes", "Remarque"]
    ICON = {0: "🟢 sûr", 1: "🟠 à vérifier", 2: "🔴 doute"}
    EDIT = {4: "doc_type", 5: "issuer", 6: "date", 7: "number", 8: "amount", 9: "category", 10: "tags"}

    def __init__(self, parent, db, docs, make_vals, preview_cls, details_fn, restyle_fn=None):
        super().__init__(parent); self.db, self.make_vals, self.details_fn, self.restyle_fn, self.result_rows = db, make_vals, details_fn, restyle_fn, []
        self.setWindowTitle(f"Valider {len(docs)} documents en tableau"); fit(self, 1600, 820, 1100, 560)
        outer = QHBoxLayout(self); left = QVBoxLayout(); outer.addLayout(left, 8)
        left.addWidget(label("Corrigez les cellules si besoin (type, émetteur, date, valeur, rangement, étiquettes), cochez les documents à classer. Les 🟢 sûrs sont cochés d'avance ; les 🟠 et 🔴 demandent un coup d'œil. Les lignes non cochées sont mises « en attente » (rien n'est perdu). « 🔁 Style… » change le style de la ligne ; « Détails… » ouvre la fenêtre complète. Ctrl+Entrée : classer les lignes cochées.", "muted"))
        self.t = QTableWidget(0, len(self.COLS)); self.t.setHorizontalHeaderLabels(self.COLS); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.verticalHeader().setVisible(False)
        for j, w_ in enumerate((34, 100, 190, 150, 100, 140, 95, 100, 90, 110, 150)): self.t.setColumnWidth(j, w_)
        self.t.horizontalHeader().setStretchLastSection(True); left.addWidget(self.t, 1)
        fr = QHBoxLayout(); self.only_doubt = QCheckBox("N'afficher que les documents à vérifier ou en doute"); self.only_doubt.toggled.connect(self.apply_filter); fr.addWidget(self.only_doubt)
        self.fam_box = QComboBox(); self.fam_box.setMinimumWidth(260); self.fam_box.currentIndexChanged.connect(lambda _i: self.apply_filter(self.only_doubt.isChecked())); fr.addWidget(self.fam_box)
        self.fam_btn = QPushButton("Appliquer à toute la famille"); self.fam_btn.setObjectName("secondary"); self.fam_btn.setToolTip("Copie le type, le rangement et les étiquettes de la ligne sélectionnée sur les autres documents de la même famille (même style, ou même type et émetteur). Dates, numéros et valeurs ne sont pas copiés.")
        self.fam_btn.clicked.connect(self.apply_family); fr.addWidget(self.fam_btn); fr.addStretch(); left.addLayout(fr)
        self.fam_note = label("", "muted"); left.addWidget(self.fam_note)
        self.docs = []
        for a in sorted(docs, key=lambda x: (fold_key(ged15.family_key(x)[1]), x["original_name"].lower())): self.docs.append(self.make_doc(a, make_vals(a)))       # les documents d'une même famille se suivent
        self.t.blockSignals(True)
        for d in self.docs: self.add(d)
        self.t.blockSignals(False)
        self.fill_fam_box()
        r = QHBoxLayout()
        for txt, fn, sec in (("Cocher les 🟢 sûrs", self.check_sure, True), ("Tout cocher", lambda: self.check_all(True), True), ("Tout décocher", lambda: self.check_all(False), True), ("🔁 Style…", self.restyle, True), ("Détails…", self.details, True), ("Annuler (tout ignorer)", self.reject, True), ("✔ Classer les lignes cochées", self.accept, False)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        left.addLayout(r)
        self.preview = preview_cls(); self.preview.setMinimumWidth(360); outer.addWidget(self.preview, 3)
        self.t.currentCellChanged.connect(lambda cur, _c, _p, _q: self.show_preview(cur))
        sc = QShortcut(QKeySequence("Ctrl+Return"), self); sc.activated.connect(self.accept)
        if self.docs: self.t.selectRow(0); self.show_preview(0)

    def make_doc(self, a, vals):
        try: dec = self.db.auto_decision(a, sample_every=0, count=False)
        except Exception: log_exception("Niveau de confiance"); dec = {"auto": False, "reasons": []}
        return {"a": a, "vals": vals, "level": ged14.batch_level(a, dec), "note": ged14.batch_note(a, dec)}

    def add(self, d):
        i = self.t.rowCount(); self.t.insertRow(i)
        chk = QTableWidgetItem(""); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable); chk.setCheckState(Qt.Checked if d["level"] == 0 else Qt.Unchecked); self.t.setItem(i, 0, chk)
        self.fill(i, d)

    def fill(self, i, d):
        a, v = d["a"], d["vals"]
        for j, txt in ((1, self.ICON[d["level"]]), (2, a["original_name"]), (3, ged15.family_key(a)[1] if a.get("template_id") else "— " + ged15.family_key(a)[1]), (11, d["note"])):
            it = QTableWidgetItem(txt); it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.t.setItem(i, j, it)
        for j, k in self.EDIT.items(): self.t.setItem(i, j, QTableWidgetItem(str(v.get(k) or "")))

    def fam(self, i):
        return ged15.family_key(self.docs[i]["a"])

    def fill_fam_box(self):
        cur = self.fam_box.currentData(); counts = {}
        for i in range(len(self.docs)):
            k, lab = self.fam(i); n, _l = counts.get(k, (0, lab)); counts[k] = (n + 1, lab)
        self.fam_box.blockSignals(True); self.fam_box.clear(); self.fam_box.addItem(f"Toutes les familles ({len(counts)})", None)
        for k, (n, lab) in sorted(counts.items(), key=lambda kv: fold_key(kv[1][1])): self.fam_box.addItem(f"{lab}  ({n})", k)
        self.fam_box.setCurrentIndex(max(0, self.fam_box.findData(cur))); self.fam_box.blockSignals(False)

    def apply_filter(self, on):
        k = self.fam_box.currentData()
        for i, d in enumerate(self.docs): self.t.setRowHidden(i, (bool(on) and d["level"] == 0) or (k is not None and self.fam(i)[0] != k))

    def apply_family(self):
        i = self.t.currentRow()
        if not 0 <= i < len(self.docs): return
        vals = self.row_vals(i); key, lab = self.fam(i); n = 0
        for j in range(len(self.docs)):
            if j != i and self.fam(j)[0] == key:
                for col, k in ((4, "doc_type"), (9, "category"), (10, "tags")):
                    if self.t.item(j, col): self.t.item(j, col).setText(str(vals.get(k) or ""))
                n += 1
        self.fam_note.setText(f"Famille « {lab} » : type, rangement et étiquettes copiés sur {n} autre(s) document(s)." if n else f"Famille « {lab} » : aucun autre document.")

    def show_preview(self, row):
        if row is None or not 0 <= row < len(self.docs): return
        a = self.docs[row]["a"]; p = a.get("work_path") if a.get("work_path") and Path(a["work_path"]).exists() else a["path"]
        self.preview.load(p)

    def check_sure(self):
        for i, d in enumerate(self.docs): self.t.item(i, 0).setCheckState(Qt.Checked if d["level"] == 0 else Qt.Unchecked)

    def check_all(self, on):
        for i in range(self.t.rowCount()):
            if not self.t.isRowHidden(i): self.t.item(i, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def row_vals(self, i):
        d = self.docs[i]
        return ged14.batch_vals_from_cells(d["vals"], {k: (self.t.item(i, j).text() if self.t.item(i, j) else "") for j, k in self.EDIT.items()})

    def replace_doc(self, i, a, vals):
        keep = self.t.item(i, 0).checkState() if self.t.item(i, 0) else Qt.Unchecked
        self.docs[i] = self.make_doc(a, vals); self.t.item(i, 0).setCheckState(Qt.Checked if self.docs[i]["level"] == 0 else keep); self.fill(i, self.docs[i]); self.fill_fam_box(); self.show_preview(i)

    def restyle(self):
        i = self.t.currentRow()
        if not 0 <= i < len(self.docs) or self.restyle_fn is None: return
        vals = self.row_vals(i); b = self.restyle_fn(self.docs[i]["a"], vals)
        if b is not None: self.replace_doc(i, b, self.make_vals(dict(b, tags=vals.get("tags", ""), subject=vals.get("subject", ""))))

    def details(self):
        i = self.t.currentRow()
        if not 0 <= i < len(self.docs): return
        res = self.details_fn(self.docs[i]["a"], self.row_vals(i))
        if res: self.replace_doc(i, res[1], res[0])

    def accept(self):
        self.result_rows = []
        for i, d in enumerate(self.docs):
            if self.t.item(i, 0).checkState() == Qt.Checked: self.result_rows.append({"a": d["a"], "vals": self.row_vals(i)})
        if not self.result_rows and QMessageBox.question(self, "Valider en tableau", "Aucune ligne cochée : mettre tous ces documents en attente ?") != QMessageBox.Yes: return
        super().accept()


# ---------------------------------------------------------------- regrouper des types de documents
class TypeMergeDialog(QDialog):
    """Liste tous les types de documents ; pour chacun on choisit dans quel autre type le regrouper. Les regroupements évidents (type + nom de l'émetteur) sont déjà préparés."""

    def __init__(self, parent, db):
        super().__init__(parent); self.db, self.result = db, None
        self.setWindowTitle("Regrouper ou renommer des types de documents"); fit(self, 900, 640, 720, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Colonne de droite : choisissez le type qui doit remplacer le type de la ligne, ou TAPEZ un nouveau nom pour le renommer (ex. « Fiche de paie » → « Bulletin de salaire »). Les lignes surlignées sont des regroupements proposés : le type est un autre type suivi du nom de l'émetteur (ex. « Fiche de paie BUREAU 2000 SYSTEMS »). Les documents, les styles et ce que le logiciel a appris suivent ; les imports suivants utiliseront directement le type regroupé. Une copie de la base est faite avant.", "muted"))
        self.types = db.doc_type_counts(); sug = {s["alias"]: s["canonical"] for s in db.suggest_type_merges()}
        self.t = table(["Type actuel", "Documents", "Regrouper dans / renommer en"], [380, 90, 340]); self.combos = {}
        for name, n in self.types:
            i = add_row(self.t, [name, n, ""], name)
            cb = QComboBox(); cb.setEditable(True); cb.addItem(self.NONE, None)
            for other, _ in self.types:
                if other != name: cb.addItem(other, other)
            if name in sug and cb.findData(sug[name]) >= 0:
                cb.setCurrentIndex(cb.findData(sug[name]))
                for j in range(2): self.t.item(i, j).setBackground(QColor("#fff3cd"))
            self.t.setCellWidget(i, 2, cb); self.combos[name] = cb
        lay.addWidget(self.t, 1)
        r = QHBoxLayout(); b1 = QPushButton("✔ Regrouper"); b1.clicked.connect(self.apply); b2 = QPushButton("Fermer"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); lay.addLayout(r)

    NONE = "(ne pas regrouper)"

    def mapping(self):
        out = {}
        for name, cb in self.combos.items():
            txt = (cb.currentText() or "").strip()
            if txt and txt != self.NONE and txt != name: out[name] = txt
        return out

    def apply(self):
        mp = self.mapping(); cnt = dict(self.types)
        if not mp: QMessageBox.information(self, "Regrouper", "Aucun regroupement choisi."); return
        txt = "\n".join(f"•  {a}  ({cnt.get(a, 0)})  →  {b}" for a, b in mp.items())
        if QMessageBox.question(self, "Regrouper", f"Appliquer ces regroupements ?\n\n{txt}\n\nUne copie de la base est faite avant.") != QMessageBox.Yes: return
        try: self.result = self.db.merge_doc_types(mp)
        except Exception as e: log_exception("Regroupement de types"); QMessageBox.warning(self, "Regrouper", f"Regroupement impossible :\n{e}"); return
        QMessageBox.information(self, "Regrouper", f"{self.result['documents']} document(s) et {self.result['styles']} style(s) mis à jour.")
        self.accept()


# ---------------------------------------------------------------- controle des fiches de paie
class PayslipAuditDialog(QDialog):
    """Fiches de paie : dates à remettre au dernier jour du mois, mois manquants, mois en double. Les corrections cochées sont appliquées sans apprentissage."""

    def __init__(self, parent, audit):
        super().__init__(parent); self.audit, self.selected, self.retype = audit, [], []
        self.setWindowTitle("Contrôle des fiches de paie"); fit(self, 1100, 700, 860, 520)
        lay = QVBoxLayout(self); fx = audit["fixes"] + audit["no_date"]
        lay.addWidget(label(f"{audit['total']} fiche(s) de paie classée(s) examinée(s) : {len(audit['fixes']) + len(audit['no_date'])} date(s) à corriger, {sum(len(g['missing']) for g in audit['gaps'])} mois manquant(s), {len(audit['duplicates'])} mois en double.", "step"))
        tabs = QTabWidget(); lay.addWidget(tabs, 1)
        self.t = QTableWidget(0, 6); self.t.setHorizontalHeaderLabels(["✔", "Document", "Émetteur", "Date actuelle", "Nouvelle date", "Pourquoi"]); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.verticalHeader().setVisible(False)
        for j, w_ in enumerate((34, 280, 170, 110, 110)): self.t.setColumnWidth(j, w_)
        self.t.horizontalHeader().setStretchLastSection(True)
        for f in fx:
            i = self.t.rowCount(); self.t.insertRow(i); chk = QTableWidgetItem(""); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if f["safe"] and f["new"] else Qt.Unchecked); chk.setData(Qt.UserRole, f); self.t.setItem(i, 0, chk)
            for j, v in enumerate((f["title"], f["issuer"], f["old"] or "(vide)", f["new"] or "?", f["reason"] + ("" if f["safe"] else "   — à vérifier avant de cocher")), 1):
                it = QTableWidgetItem(str(v)); it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.t.setItem(i, j, it)
        tabs.addTab(self.t, f"Dates à corriger ({len(fx)})")
        tg = table(["Série", "Période couverte", "Fiches", "Mois manquants"], [330, 170, 80, 300])
        for g_ in audit["gaps"]: add_row(tg, [f"{g_['issuer']}" + (f" · {g_['client']}" if g_.get("client") else ""), f"{g_['first']} → {g_['last']}", g_["n"], ", ".join(g_["missing"])])
        tabs.addTab(tg, f"Mois manquants ({sum(len(g_['missing']) for g_ in audit['gaps'])})")
        td = table(["Émetteur", "Mois", "Fiches", "Documents", "Valeurs"], [200, 90, 70, 380, 200])
        for d_ in audit["duplicates"]: add_row(td, [d_["issuer"], d_["period"], len(d_["ids"]), " | ".join(d_["titles"]), " | ".join(str(a) for a in d_["amounts"])])
        tabs.addTab(td, f"Mois en double ({len(audit['duplicates'])})")
        self.tr = QTableWidget(0, 5); self.tr.setHorizontalHeaderLabels(["✔", "Document", "Émetteur", "Type actuel", "Type proposé"]); self.tr.setSelectionBehavior(QAbstractItemView.SelectRows); self.tr.verticalHeader().setVisible(False)
        for j, w_ in enumerate((34, 380, 200, 140)): self.tr.setColumnWidth(j, w_)
        self.tr.horizontalHeader().setStretchLastSection(True)
        for f in audit.get("retype", []):
            i = self.tr.rowCount(); self.tr.insertRow(i); chk = QTableWidgetItem(""); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable); chk.setCheckState(Qt.Unchecked); chk.setData(Qt.UserRole, f); self.tr.setItem(i, 0, chk)
            for j, v in enumerate((f["title"], f["issuer"], f["old"], f["new"]), 1):
                it = QTableWidgetItem(str(v)); it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.tr.setItem(i, j, it)
        tabs.addTab(self.tr, f"Type à corriger ({len(audit.get('retype', []))})")
        lay.addWidget(label("Les dates et types cochés sont corrigés ; les fichiers sont rangés et renommés selon vos réglages. L'onglet « Type à corriger » propose les bulletins de paie enregistrés sous un autre type (rien n'est coché d'avance). Aucune « correction de lecture » n'est apprise. Une copie de la base est faite avant. Les mois manquants et les doubles sont à traiter vous-même (importer le bulletin manquant, supprimer le doublon).", "muted"))
        r = QHBoxLayout(); b1 = QPushButton("✔ Appliquer les lignes cochées"); b1.clicked.connect(self.apply); b2 = QPushButton("Cocher les sûres"); b2.setObjectName("secondary"); b2.clicked.connect(lambda: self.check(True))
        b3 = QPushButton("Tout décocher"); b3.setObjectName("secondary"); b3.clicked.connect(lambda: self.check(False)); b4 = QPushButton("Fermer"); b4.setObjectName("secondary"); b4.clicked.connect(self.reject)
        for b in (b1, b2, b3, b4): r.addWidget(b)
        r.addStretch(); lay.addLayout(r)

    def check(self, safe_only):
        for i in range(self.t.rowCount()):
            f = self.t.item(i, 0).data(Qt.UserRole); self.t.item(i, 0).setCheckState(Qt.Checked if (safe_only and f["safe"] and f["new"]) else Qt.Unchecked)

    def apply(self):
        self.selected = [(self.t.item(i, 0).data(Qt.UserRole)["id"], self.t.item(i, 0).data(Qt.UserRole)["new"]) for i in range(self.t.rowCount()) if self.t.item(i, 0).checkState() == Qt.Checked and self.t.item(i, 0).data(Qt.UserRole)["new"]]
        self.retype = [self.tr.item(i, 0).data(Qt.UserRole) for i in range(self.tr.rowCount()) if self.tr.item(i, 0).checkState() == Qt.Checked]
        if not self.selected and not self.retype: QMessageBox.information(self, "Fiches de paie", "Aucune ligne cochée (dates ou types)."); return
        self.accept()


# ---------------------------------------------------------------- points de restauration
class RestorePointsDialog(QDialog):
    KIND = {"auto": "automatique", "manuel": "manuel", "avant restauration": "avant restauration"}

    def __init__(self, parent, db, restore_cb, open_folder):
        super().__init__(parent); self.db, self.restore_cb, self.open_folder = db, restore_cb, open_folder
        self.setWindowTitle("Points de restauration"); fit(self, 960, 620, 760, 440)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Un point de restauration est une copie de la base (classement, types, dates, styles, apprentissage) faite AVANT un changement. Restaurer un point remet aussi à leur place les fichiers déplacés, renommés ou supprimés depuis (la corbeille d'Archiveo les garde 60 jours). Les documents importés depuis ce point disparaissent de la base (leurs PDF restent dans le dossier de la bibliothèque). La restauration s'applique au prochain démarrage et reste réversible : un point « avant restauration » est créé.", "muted"))
        self.t = table(["Date", "Avant quel changement", "Type", "Documents", "Taille"], [150, 330, 140, 90, 90]); self.t.setSelectionMode(QAbstractItemView.SingleSelection); lay.addWidget(self.t, 1)
        self.info = label("", "step"); lay.addWidget(self.info)
        r = QHBoxLayout()
        for txt, fn, sec in (("🕘 Restaurer ce point", self.restore, False), ("＋ Créer un point maintenant", self.create, True), ("🗑 Supprimer", self.delete, True), ("Ouvrir le dossier", lambda: self.open_folder(str(ged14.rp_dir())), True), ("Fermer", self.reject, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        r.addStretch(); lay.addLayout(r); self.load()

    def load(self):
        self.t.setRowCount(0); self.pts = ged14.list_restore_points()
        for p in self.pts:
            add_row(self.t, [time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(p["t"])), p["label"], self.KIND.get(p.get("kind"), p.get("kind", "")), p.get("docs", ""), f"{p['size'] / 1048576:.1f} Mo"], p["path"])
        tot = sum(p["size"] for p in self.pts)
        self.info.setText(f"{len(self.pts)} point(s), {tot / 1048576:.1f} Mo" + (f" · le plus récent : {time.strftime('%d/%m/%Y %H:%M', time.localtime(self.pts[0]['t']))}" if self.pts else " · aucun point pour l'instant : le premier sera créé avant votre prochain changement"))

    def current(self):
        ids = selected_data(self.t)
        return next((p for p in self.pts if ids and p["path"] == ids[0]), None)

    def restore(self):
        p = self.current()
        if not p: QMessageBox.information(self, "Restauration", "Sélectionnez un point."); return
        if self.restore_cb(p): self.accept()

    def create(self):
        from PySide6.QtWidgets import QInputDialog
        txt, ok = QInputDialog.getText(self, "Nouveau point", "Nom du point (ex. « avant le grand ménage ») :")
        if not ok: return
        if self.db.restore_point(txt.strip() or "point manuel", kind="manuel") is None: QMessageBox.warning(self, "Point de restauration", "Le point n'a pas pu être créé (voir le journal).")
        self.load()

    def delete(self):
        p = self.current()
        if not p: return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le point « {p['label']} » du {time.strftime('%d/%m/%Y %H:%M', time.localtime(p['t']))} ?") == QMessageBox.Yes:
            ged14.delete_restore_point(p["path"]); self.load()


# ---------------------------------------------------------------- types de documents et rangements
class TypeRangementDialog(QDialog):
    """Pour chaque type de document : où sont rangés ses documents aujourd'hui, et dans quel rangement ils DOIVENT l'être (documents existants, styles et prochains imports)."""
    NONE = "(ne pas changer)"

    def __init__(self, parent, db):
        super().__init__(parent); self.db = db; self.setWindowTitle("Types de documents et rangements"); fit(self, 1000, 660, 800, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Colonne de droite : choisissez (ou tapez pour créer) le rangement où doivent être rangés TOUS les documents de ce type, par exemple « Papiers d'identité » pour les cartes d'identité. Les documents existants sont déplacés (fichiers compris), les styles de ce type et les prochains imports suivent. Les lignes surlignées ont des documents répartis dans plusieurs rangements. Une copie de la base est faite avant.", "muted"))
        self.rows = db.type_category_overview(); cats = db.categories()
        self.t = table(["Type de document", "Documents", "Rangements actuels", "Rangement voulu"], [250, 90, 330, 250]); self.combos = {}
        for o in self.rows:
            now = ", ".join(f"{c_ or '(aucun)'} ({n})" for c_, n in o["cats"])
            i = add_row(self.t, [o["type"], o["docs"], now, ""], o["type"])
            cb = QComboBox(); cb.setEditable(True); cb.addItem(self.NONE)
            for c_ in cats: cb.addItem(c_)
            if o["mapped"]: cb.setCurrentText(o["mapped"])
            if len(o["cats"]) > 1:
                for j in range(3): self.t.item(i, j).setBackground(QColor("#fff3cd"))
            self.t.setCellWidget(i, 3, cb); self.combos[o["type"]] = cb
        lay.addWidget(self.t, 1)
        r = QHBoxLayout(); b1 = QPushButton("✔ Appliquer et ranger les fichiers"); b1.clicked.connect(self.apply); b2 = QPushButton("Fermer"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); lay.addLayout(r)

    def mapping(self):
        out = {}
        for t, cb in self.combos.items():
            txt = (cb.currentText() or "").strip()
            cur = next((o for o in self.rows if o["type"] == t), None)
            if txt and txt != self.NONE and (cur is None or txt != cur["mapped"] or len(cur["cats"]) > 1 or cur["cats"][0][0] != txt): out[t] = txt
        return out

    def apply(self):
        mp = self.mapping()
        if not mp: QMessageBox.information(self, "Rangements", "Aucun changement choisi."); return
        n = {o["type"]: o["docs"] for o in self.rows}
        if QMessageBox.question(self, "Rangements", "Ranger ainsi ?\n\n" + "\n".join(f"•  {t}  ({n.get(t, 0)})  →  {c_}" for t, c_ in mp.items()) + "\n\nLes fichiers sont déplacés ; une copie de la base est faite avant.") != QMessageBox.Yes: return
        self.mapping_applied = mp; self.accept()


# ---------------------------------------------------------------- confirmation apres chaque import
class ImportReportDialog(QDialog):
    """Compte rendu d'un import : ce qui a été fait, la liste des documents arrivés (rangement, type, date, valeur, étiquettes), les doublons ; accès direct à ces documents."""

    def __init__(self, parent, db, text, ids, dup_rows):
        super().__init__(parent); self.action = ""; self.ids, self.dup_rows = ids, dup_rows
        self.setWindowTitle("Import terminé"); fit(self, 1080, 680, 820, 480)
        lay = QVBoxLayout(self)
        info = label(text, "step"); info.setWordWrap(True); lay.addWidget(info)
        rows = db.doc_rows(ids)
        lay.addWidget(label(f"Documents arrivés dans l'archive ({len(rows)}) :", "h2"))
        t = table(["Titre", "Rangement", "Type", "Émetteur", "Date", "Valeur", "Étiquettes", "Statut"], [280, 150, 120, 150, 90, 90, 130, 90]); lay.addWidget(t, 1)
        for r in rows: add_row(t, [r["title"], r["category"], r["doc_type"], r["issuer"], r["doc_date"], r["amount"], r["tags"], r["status"]], r["id"])
        if not rows: lay.addWidget(label("Aucun nouveau document.", "muted"))
        b = QHBoxLayout()
        if rows:
            b1 = QPushButton("Voir ces documents dans la liste"); b1.clicked.connect(lambda: self.finish("see")); b.addWidget(b1)
        if dup_rows:
            b2 = QPushButton("Voir le document déjà archivé" if len(dup_rows) == 1 else "Voir le premier doublon"); b2.setObjectName("secondary"); b2.clicked.connect(lambda: self.finish("dup")); b.addWidget(b2)
        b3 = QPushButton("OK"); b3.setObjectName("secondary" if rows or dup_rows else ""); b3.clicked.connect(self.accept); b.addWidget(b3); b.addStretch(); lay.addLayout(b)

    def finish(self, act):
        self.action = act; self.accept()
