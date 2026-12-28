# -*- coding: utf-8 -*-
"""Mesure des temps de reponse d'Archiveo sur une base de test (donnees fictives, jamais vos vraies donnees).
Usage : tester_performance.bat [nombre de documents, 10000 par defaut] [--doublons]
--doublons : mesure aussi la recherche de doublons sur toute la base (lente sur une base tres homogene)."""
import os, sys, time, random, tempfile
from pathlib import Path

N = int(next((a for a in sys.argv[1:] if a.isdigit()), "10000"))
os.environ["ARCHIVEO_DATA"] = tempfile.mkdtemp(prefix="archiveo_perf_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K  # noqa: E402


def main():
    db = K.Database(); random.seed(1)
    issuers = ["EDF", "Orange", "BUREAU 2000 SYSTEMS", "Free", "AXA", "Impots", "Banque X", "Mutuelle Y"]
    types = ["Facture", "Fiche de paie", "Relevé bancaire", "Contrat"]
    words = "facture paiement montant client reference total net payer mois periode contrat assurance energie telephone".split()
    rows = []
    for i in range(N):
        iss, dt, y, mo = random.choice(issuers), random.choice(types), 2010 + i % 16, 1 + i % 12
        rows.append((f"{dt} {iss} {i}", f"{dt} {iss}", f"/x/{i}.pdf", f"sha{i}", "Cat" + str(i % 6), dt, iss, f"N{i}", f"{random.randint(50, 3000)},{random.randint(0, 99):02d}",
                     f"{y}-{mo:02d}-15", str(y), f"{mo:02d}", 1, " ".join(random.choice(words) for _ in range(150)), 0, "classé", "2026-01-01T00:00:00"))
    t = time.time()
    db.conn.executemany("INSERT INTO documents(title,original_name,stored_path,sha256,category,doc_type,issuer,number,amount,doc_date,year,month,pages,text,ocr,status,imported_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.conn.commit()
    print(f"Base de test : {N} documents (insertion {time.time() - t:.2f} s)\n")
    tests = [("Liste complete", lambda: db.view_rows({})), ("Recherche « facture »", lambda: db.search("facture", light=True)), ("Valeur > 2000 en 2020", lambda: db.view_rows({"amount_min": 2000, "year": "2020"})),
             ("Statistiques emetteur / annee", db.amount_stats), ("Alertes intelligentes", db.smart_alerts), ("Trous dans les series", db.find_gaps), ("Synthese mensuelle", lambda: db.summary_months("Fiche de paie")),
             ("Fiabilite des styles", db.style_reliability), ("Documents mal ranges", db.misplaced_count), ("Emetteurs connus", db.known_issuers), ("Empreintes connues", db.known_hashes)]
    if "--doublons" in sys.argv:
        tests.append(("Recherche de doublons", db.duplicate_groups))
    worst = 0.0
    for name, fn in tests:
        t = time.time(); fn(); d = time.time() - t; worst = max(worst, d)
        print(f"{name:<34}{d * 1000:9.1f} ms" + ("   <-- lent" if d > 1.0 else ""))
    print(f"\nPlus long : {worst * 1000:.0f} ms. Au-dela de 1 s, la fonction concernee merite d'etre optimisee.")


if __name__ == "__main__":
    main()
