# -*- coding: utf-8 -*-
"""Archiveo 15 - fenetres ajoutees : un seul style par type, compte rendu de la retouche en lot, tableau annuel des fiches de paie, relecture avec comparaison avant / apres."""
import csv
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import core
import ged15
from core import log, log_exception
from ui14 import add_row, fit, label, table

MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")


def checkable(text="", on=False, enabled=True):
    it = QTableWidgetItem(text); flags = Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | (Qt.ItemIsEnabled if enabled else Qt.NoItemFlags)
    it.setFlags(flags); it.setCheckState(Qt.Checked if on else Qt.Unchecked); return it


def euros(v):
    return "" if v is None else f"{v:,.2f}".replace(",", " ").replace(".", ",")


# ---------------------------------------------------------------- un seul style par type
class StylesParTypeDialog(QDialog):
    """Types de document qui ont plusieurs styles : on choisit le style conserve, les autres y sont fusionnes (mises en page, zones, apprentissage). Les documents ne sont pas modifiés."""

    def __init__(self, parent, db):
        super().__init__(parent); self.db = db; self.plan_applied = None
        self.setWindowTitle("Un seul style par type de document"); fit(self, 1120, 660, 860, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Chaque ligne est un type de document qui a plusieurs styles. Cochez les types à simplifier et choisissez le style à garder : les autres y sont fusionnés (leurs mises en page deviennent des variantes du style conservé, leurs zones et leur apprentissage sont repris). "
                            "Vos documents déjà importés ne sont ni relus ni modifiés (titre, date, valeur, rangement, fichiers) : seul leur lien interne vers le style est mis à jour. Une copie de la base est faite avant. Le style conservé continuera d'évoluer avec les prochains imports.", "muted"))
        self.groups = db.style_type_groups()
        self.t = table(["Fusionner", "Type", "Styles", "Documents", "Émetteurs", "Style à conserver", "Remarque"], [90, 190, 70, 90, 220, 260, 260]); self.combos = {}
        for g in self.groups:
            multi = len(g["issuers"]) > 1
            i = add_row(self.t, ["", g["type"], len(g["styles"]), sum(s["docs"] for s in g["styles"]), ", ".join(g["issuers"]) or "—", "", "⚠ émetteurs différents : une seule mise en page de référence pour tous" if multi else ""], g["type"])
            self.t.setItem(i, 0, checkable("", on=not g["exempt"] and not multi)); self.t.item(i, 0).setData(Qt.UserRole, g["type"])
            cb = QComboBox()
            for s in g["styles"]: cb.addItem(f"{s['name']}  ({s['docs']} doc., {s['layouts']} mise(s) en page)", s["id"])
            cb.setCurrentIndex(max(0, cb.findData(g["keep"]))); self.t.setCellWidget(i, 5, cb); self.combos[g["type"]] = cb
            if multi:
                for j in (1, 4, 6): self.t.item(i, j).setBackground(QColor("#fff3cd"))
            if g["exempt"]: self.t.item(i, 6).setText("Plusieurs styles autorisés pour ce type")
        lay.addWidget(self.t, 1)
        if not self.groups: lay.addWidget(label("Chaque type de document n'a déjà qu'un seul style.", "step"))
        r = QHBoxLayout()
        b1 = QPushButton("✔ Fusionner les types cochés"); b1.clicked.connect(self.apply); r.addWidget(b1)
        b2 = QPushButton("Toujours garder plusieurs styles pour les types cochés"); b2.setObjectName("secondary"); b2.clicked.connect(self.exempt); r.addWidget(b2)
        b3 = QPushButton("Fermer"); b3.setObjectName("secondary"); b3.clicked.connect(self.reject); r.addWidget(b3); r.addStretch(); lay.addLayout(r)
        b1.setEnabled(bool(self.groups)); b2.setEnabled(bool(self.groups))

    def checked(self):
        return [self.t.item(i, 0).data(Qt.UserRole) for i in range(self.t.rowCount()) if self.t.item(i, 0).checkState() == Qt.Checked]

    def plan(self):
        return {t: self.combos[t].currentData() for t in self.checked()}

    def apply(self):
        plan = self.plan()
        if not plan: QMessageBox.information(self, "Styles", "Cochez au moins un type."); return
        n = sum(len(g["styles"]) - 1 for g in self.groups if g["type"] in plan)
        if QMessageBox.question(self, "Un seul style par type", f"Fusionner {n} style(s) dans {len(plan)} style(s) conservé(s) ?\n\nLes documents déjà importés ne sont pas modifiés. Une copie de la base est faite avant.") != QMessageBox.Yes: return
        self.plan_applied = plan; self.accept()

    def exempt(self):
        types = self.checked()
        if not types: QMessageBox.information(self, "Styles", "Cochez au moins un type."); return
        self.db.set_style_exempt(types)
        for i in range(self.t.rowCount()):
            if self.t.item(i, 1).text() in types: self.t.item(i, 0).setCheckState(Qt.Unchecked); self.t.item(i, 6).setText("Plusieurs styles autorisés pour ce type")


# ---------------------------------------------------------------- compte rendu de la retouche en lot
class RetouchReportDialog(QDialog):
    """Ce que la retouche en lot a fait fichier par fichier ; on choisit pour chacun le fichier retouché ou l'original avant l'import."""
    COLORS = {"retouché": "#e6f4ea", "original conservé": "#fff3cd", "échec": "#fde8e8", "annulé": "#eeeeee"}

    def __init__(self, parent, results):
        super().__init__(parent); self.results = results; self.setWindowTitle("Retouche en lot : compte rendu"); fit(self, 1120, 640, 860, 460)
        lay = QVBoxLayout(self)
        cnt = {}
        for r in results: cnt[r["status"]] = cnt.get(r["status"], 0) + 1
        lay.addWidget(label(f"{len(results)} fichier(s) : " + ", ".join(f"{n} {k}" for k, n in cnt.items()) + ". Cochez « Retouché » pour importer la version retouchée, décochez pour importer l'original. Les originaux ne sont jamais modifiés.", "step"))
        self.t = table(["Retouché", "Fichier", "État", "Lecture avant", "Lecture après", "Remarque"], [90, 300, 140, 100, 100, 420])
        for r in results:
            i = add_row(self.t, ["", Path(r["file"]).name, r["status"], "" if r["kind"] != "scan" and r["before"] == 0 else f"{r['before']:.0%}", "" if r["after"] is None else f"{r['after']:.0%}", r["note"]], r["file"])
            self.t.setItem(i, 0, checkable("", on=bool(r["path"]), enabled=bool(r["path"])))
            self.t.item(i, 0).setData(Qt.UserRole, r["file"])
            col = QColor(self.COLORS.get(r["status"], "#ffffff"))
            for j in range(1, 6): self.t.item(i, j).setBackground(col)
        lay.addWidget(self.t, 1)
        r_ = QHBoxLayout(); b1 = QPushButton("✔ Importer"); b1.clicked.connect(self.accept); b2 = QPushButton("Annuler l'import"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        r_.addWidget(b1); r_.addWidget(b2); r_.addStretch(); lay.addLayout(r_)

    def use_retouched(self):
        by = {r["file"]: r for r in self.results}; out = {}
        for i in range(self.t.rowCount()):
            f = self.t.item(i, 0).data(Qt.UserRole)
            out[f] = bool(by[f]["path"]) and self.t.item(i, 0).checkState() == Qt.Checked
        return out


# ---------------------------------------------------------------- tableau annuel des fiches de paie
class PayslipTableDialog(QDialog):
    """Une ligne par année, une colonne par mois : le net de chaque fiche, les mois manquants, les doublons, le total et la moyenne."""

    def __init__(self, parent, db, open_doc=None):
        super().__init__(parent); self.db, self.open_doc = db, open_doc; self.setWindowTitle("Fiches de paie : tableau annuel"); fit(self, 1360, 560, 960, 400)
        lay = QVBoxLayout(self)
        self.head = label("", "muted"); lay.addWidget(self.head)
        r = QHBoxLayout(); r.addWidget(label("Employeur :", "muted")); self.box = QComboBox(); self.box.addItem("Tous", ""); r.addWidget(self.box); r.addStretch(); lay.addLayout(r)
        self.t = table(["Année"] + list(MOIS) + ["Total", "Moyenne", "Manquants"], [60] + [78] * 12 + [100, 90, 150]); lay.addWidget(self.t, 1)
        self.t.cellDoubleClicked.connect(self.open_cell)
        self.table = self.db.payslip_table()
        for i in self.table["issuers"]: self.box.addItem(i, i)
        self.box.currentIndexChanged.connect(self.fill); self.fill()
        b = QHBoxLayout(); b1 = QPushButton("Exporter (CSV)..."); b1.clicked.connect(self.export); b2 = QPushButton("Fermer"); b2.setObjectName("secondary"); b2.clicked.connect(self.accept)
        b.addWidget(b1); b.addWidget(b2); b.addStretch(); lay.addLayout(b)

    def fill(self):
        self.table = self.db.payslip_table(self.box.currentData() or None); self.t.setRowCount(0); ys = self.table["years"]
        self.head.setText("Aucune fiche de paie classée." if not ys else f"{sum(y['count'] for y in ys)} fiche(s) sur {len(ys)} an(s). Net = valeur finale de chaque fiche. Orange : plusieurs fiches pour le même mois ; rouge : mois manquant. Double-clic : ouvrir la fiche.")
        for y in ys:
            vals = [y["year"]]
            for mo in range(1, 13):
                c_ = y["months"].get(mo); vals.append("" if not c_ else (euros(c_["net"]) if c_["net"] is not None else "?"))
            i = add_row(self.t, vals + [euros(y["total"]), euros(y["avg"]), ", ".join(MOIS[m - 1] for m in y["missing"])], y["year"])
            for mo in range(1, 13):
                c_ = y["months"].get(mo)
                if c_ and c_["dup"]: self.t.item(i, mo).setBackground(QColor("#ffe0b2")); self.t.item(i, mo).setText(self.t.item(i, mo).text() + " ⚠")
                elif not c_ and mo in y["missing"]: self.t.item(i, mo).setBackground(QColor("#f8d7da"))
            for j in range(0, 16):
                if self.t.item(i, j): self.t.item(i, j).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter if j else Qt.AlignCenter)

    def open_cell(self, row, col):
        if not self.open_doc or not 1 <= col <= 12: return
        y = next((y for y in self.table["years"] if y["year"] == self.t.item(row, 0).data(Qt.UserRole)), None)
        c_ = y["months"].get(col) if y else None
        if c_: self.open_id = c_["ids"][0]; self.accept()

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Exporter le tableau", "fiches_de_paie.csv", "CSV (*.csv)")
        if not p: return
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";"); w.writerow(["Année"] + list(MOIS) + ["Total", "Moyenne", "Manquants"])
            for y in self.table["years"]:
                w.writerow([y["year"]] + [("" if not y["months"].get(m) else euros(y["months"][m]["net"])) for m in range(1, 13)] + [euros(y["total"]), euros(y["avg"]), " ".join(MOIS[m - 1] for m in y["missing"])])
        QMessageBox.information(self, "Exporter", f"Tableau exporté :\n{p}")


# ---------------------------------------------------------------- relecture avec comparaison avant / apres
class RereadCompareDialog(QDialog):
    """Relit tous les documents avec le moteur actuel SANS rien modifier, montre les différences (avant / après) et n'applique que celles que l'on coche."""
    NAMES = (("date", "Dates"), ("amount", "Valeurs finales"), ("client", "Clients"), ("number", "Numéros"), ("issuer", "Émetteurs"))

    def __init__(self, parent, db):
        super().__init__(parent); self.db = db; self.picks = []; self.setWindowTitle("Relire et comparer avant / après"); fit(self, 1200, 700, 900, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Cochez les champs à relire puis « Comparer » : rien n'est modifié tant que vous n'avez pas coché des lignes et cliqué sur « Appliquer ». Une copie de la base est faite avant.", "muted"))
        r = QHBoxLayout(); self.cbs = {}
        for k, n in self.NAMES:
            cb = QCheckBox(n); cb.setChecked(k == "date"); r.addWidget(cb); self.cbs[k] = cb
        b0 = QPushButton("Comparer"); b0.clicked.connect(self.compare); r.addWidget(b0); r.addStretch(); lay.addLayout(r)
        self.info = label("", "step"); lay.addWidget(self.info)
        self.t = table(["Appliquer", "Champ", "Document", "Avant", "Après"], [90, 120, 380, 220, 260]); lay.addWidget(self.t, 1)
        b = QHBoxLayout()
        for txt, fn, sec in (("Tout cocher", lambda: self.mark(True), True), ("Tout décocher", lambda: self.mark(False), True), ("✔ Appliquer les lignes cochées", self.apply, False), ("Fermer", self.reject, True)):
            x = QPushButton(txt); x.clicked.connect(fn)
            if sec: x.setObjectName("secondary")
            b.addWidget(x)
        b.addStretch(); lay.addLayout(b)

    def compare(self):
        fields = [k for k, cb in self.cbs.items() if cb.isChecked()]
        if not fields: QMessageBox.information(self, "Comparer", "Cochez au moins un champ."); return
        self.t.setRowCount(0); names = dict(self.NAMES)
        try: diff = self.db.reread_compare(fields)
        except Exception as e: log_exception("Relecture comparee"); QMessageBox.warning(self, "Comparer", str(e)); return
        for d in diff:
            i = add_row(self.t, ["", names[d["field"]], d["title"], d["old"] or "(vide)", d["new"]], (d["field"], d["id"])); self.t.setItem(i, 0, checkable("", on=False)); self.t.item(i, 0).setData(Qt.UserRole, (d["field"], d["id"]))
        self.info.setText(f"{len(diff)} différence(s) trouvée(s)." if diff else "Aucune différence : la relecture donne les mêmes valeurs que celles enregistrées.")

    def mark(self, on):
        for i in range(self.t.rowCount()): self.t.item(i, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def apply(self):
        picks = [self.t.item(i, 0).data(Qt.UserRole) for i in range(self.t.rowCount()) if self.t.item(i, 0).checkState() == Qt.Checked]
        if not picks: QMessageBox.information(self, "Appliquer", "Aucune ligne cochée."); return
        if QMessageBox.question(self, "Appliquer", f"Appliquer {len(picks)} modification(s) ? Une copie de la base est faite avant.") != QMessageBox.Yes: return
        self.picks = picks; self.accept()
