# Journal des versions
Numérotation : la version précédemment nommée 2.6.0 est désormais la 8.7 ; les versions suivantes continuent à partir de 8.7.
## 16.4 (01/01/2027)
- **Correction** : la vue « Trous dans mes séries » (16.3) plantait à l'ouverture (« name 're' is not defined » dans ui14.py, vu dans Archiveo.log). L'import manquant est ajouté et un test vérifie désormais, pour chaque fichier du programme, que les modules utilisés (re, json, os, time...) sont bien importés.
## 16.3 (01/01/2027)
- **Vue « Trous dans mes séries » accessible** : texte plus grand, une ligne par série (émetteur, personne, type) sans texte coupé, mois écrits en toutes lettres (« juillet 2024 »), résumé (« 2 séries, 2 mois manquants »), boutons « Voir la chronologie » et « Lier deux noms ».
- **Lisibilité pour tout le programme** : les tables de toutes les fenêtres ne coupent plus le texte net (le milieu est élidé, retour à la ligne, lignes qui s'adaptent) et une info-bulle donne le texte complet.
- **Noms liés (nom de jeune fille / nom actuel)** : Contrôles › Noms liés, palette Ctrl+K ou bouton de la vue des trous. Les fiches de paie des deux noms forment une seule série pour la détection des trous et le contrôle des fiches de paie ; vos documents ne sont pas modifiés (case facultative pour aussi les renommer et les ranger dans le même dossier).
- Les séries de fiches de paie ne dépendent plus du nom contenu dans le type (« Fiche de paie Laurent », « Fiche de paie ») : le type est normalisé, la personne vient du destinataire, sinon du nom du type.
## 16.2 (31/12/2026)
- Tuile « Santé de l'archive » de l'accueil : elle explique le chiffre (« 1 mois manquant », « 2 documents à surveiller (conservation) »...) et son bouton « Voir le détail » ouvre directement le bon écran : mois manquants, sinon durées de conservation, sinon Contrôles. Les autres tuiles affichent aussi une ligne d'explication.
## 16.1 (31/12/2026)
- **Nouvelle interface** (maquettes « Tri rapide », « Chronologie », « Palette ») avec **vos thèmes** : aucune couleur n'est imposée, tout suit le thème choisi.
- **Accueil « Palette »** : un champ de recherche et de commandes (résultats au fil de la frappe), quatre tuiles (À valider, À vérifier, Importer, Santé), documents récents et suggestions. L'ancien accueil reste disponible sous « Tableau de bord ».
- **⚡ Tri rapide** (menu de gauche, tuile « À valider », Ctrl+K) : les documents « en attente » puis « à vérifier », un par un : file d'attente à gauche, aperçu au centre, champs à droite (Type en liste déroulante, Émetteur, Date, Valeur finale, Rangement). Entrée valide, Ctrl+→ passe, Ctrl+← revient ; une date invalide bloque la validation. Les fichiers sont renommés et rangés à la fin. Les documents déjà classés ne sont jamais touchés.
## 16.0 (31/12/2026)
- **Palette de commandes (Ctrl+K)** : une fenêtre de recherche unique : pages, actions (importer, découper, mois manquants, relire, restauration, réinitialiser...), thèmes et documents (titre, émetteur, type, numéro) trouvés au fil de la frappe. Accents et majuscules ignorés. Flèches pour choisir, Entrée pour valider.
- **Chronologie** (nouvelle page dans le menu) : grille types de documents x mois pour une année, avec filtre par type. Le nombre de documents est affiché par mois ; « ? » signale un mois manquant dans une série régulière (au moins 3 mois dans l'année : fiches de paie, relevés...). Double-clic : ouvrir le document (ou la liste s'il y en a plusieurs).
- **Huit nouveaux thèmes** en plus des onze d'origine, qui sont inchangés (« Turquoise » reste le thème par défaut) : Abricot, Abricot sombre, Twilight électrique, Nuit de Tokyo, Rosé des bois, Argile & olive, Minéral froid, Sauge & mousse. Contrastes vérifiés ; dégradés doux sur le fond et les boutons des nouveaux thèmes uniquement.
- Reste à venir (16.1) : « Tri rapide » (validation d'un document à la fois en plein écran) et refonte de l'accueil.
## 15.7 (31/12/2026)
- OCR automatique à l'import quand le texte est mal reconnu : (1) une page dont le PDF contient du texte illisible (mots sans voyelles, grande image avec texte de mauvaise qualité) est relue par OCR, et le texte d'origine est conservé si l'OCR n'est pas meilleur ; (2) une page lue avec une qualité inférieure à 55 % est relue en haute définition (400 dpi), la meilleure lecture est gardée. Les pages bien lues ne coûtent rien de plus. Les lectures sont indiquées dans le détail de l'import. Réglage : Outils › Général › « OCR automatique à l'import » (activé par défaut).
## 15.6 (31/12/2026)
- Champ « Type » en liste déroulante : à l'import (fenêtre de rangement), dans l'assistant de style et dans l'éditeur de style, le type se choisit parmi les types déjà connus (les plus utilisés d'abord, puis ceux des styles, puis les types usuels, sans doublon) ou se tape librement avec complétion. Des types toujours identiques rendent les filtres plus fiables (plus de « Fiche de paie lau » à côté de « Fiche de paie »).
## 15.5 (30/12/2026)
- Styles connus « comme avant » : « Un seul style par type » est désormais facultatif et désactivé par défaut (retour à un style par émetteur / mise en page) ; la page « 🎨 Styles connus » est de nouveau dans le menu de gauche (et dans Contrôles).
- Personnaliser sans toucher aux scans effectués : ⧉ Dupliquer un style (zones, logos, mises en page apprises copiés ; aucun document rattaché à la copie), 🔒 Figer un style (les imports ne le font plus évoluer : mise en page, valeur finale, émetteur, zones ; vous pouvez toujours le modifier ou l'enseigner vous-même), 🔬 Tester sur ses documents (lecture à blanc : ce que le style lirait aujourd'hui comparé à ce qui est enregistré, rien n'est écrit). Modifier, enseigner, dupliquer, figer, tester et fusionner un style ne modifient jamais les documents déjà classés ; pour corriger des documents, Contrôles › Relire et comparer.
## 15.4 (30/12/2026)
- Mode « Réinitialiser tout » (Outils › Sécurité, page Contrôles) : choix de ce qui est remis à zéro, confirmation en tapant REINITIALISER, anciennes données déplacées dans Data/Reinitialisation_AAAAMMJJ_HHMMSS (suppression définitive en option), sauvegardes jamais cochées d'avance.
## 15.3 (29/12/2026)
- Lecture des scans plus rapide (page nettoyée lue d'abord, pas de lecture en double, relecture ciblée plus courte), cache de lecture sur disque (800 Mo maximum), « ✂ Découper et retoucher » à l'import.
## 15.2 (29/12/2026)
- Correction du démarrage : pages « Importer » et « Contrôles » recréées, message d'erreur avec la cause, test de structure.
## 15.1 (29/12/2026)
- Six nouveaux thèmes (Paramètres › Thème) : Ardoise, Sable, Lavande, Corail, Contraste clair et Contraste élevé (noir et jaune, pour une meilleure lisibilité). Ils s'ajoutent à Turquoise, Clair, Sombre, Bleu nuit et Forêt.
## 15.0 (29/12/2026)
- Un seul style par type de document : un nouveau style d'un type qui en a déjà un s'ajoute à celui-ci (mises en page, zones, emplacements appris) au lieu d'en créer un second ; il évolue ensuite avec les imports. « Simplifier mes styles existants » (Styles, Plus d'actions › Classement, Outils) fusionne les styles d'un même type en choisissant celui à garder ; types génériques jamais regroupés, types « exemptés » possibles, alerte quand les émetteurs diffèrent. Documents déjà importés non relus ni modifiés (seul leur lien interne vers le style change). Jusqu'à 40 mises en page par style (5 avant).
- Retouche en lot intelligente : tri des fichiers (PDF numérique / scan net : importés tels quels ; scan à retoucher), contraste adapté à chaque fichier, original conservé si la lecture n'est pas améliorée, bouton « Arrêter le lot », compte rendu fichier par fichier (retouché ou original au choix) avant l'import.
- Import en tableau par familles : colonne « Famille / style », documents regroupés par famille, filtre par famille et « Appliquer à toute la famille » (type, rangement, étiquettes).
- Configuration exportable / importable (rangements, étiquettes, champs, sujets, regroupements de types, rangement par type, règles, vues, modèle de nom, styles).
- Archive autonome : une fiche .json par document (Bibliotheque/.archiveo_meta) tenue à jour en arrière-plan ; « Reconstruire la base depuis les fiches ».
- Tableau annuel des fiches de paie (année × mois, mois manquants, doublons, total, moyenne, export CSV).
- Relecture avec comparaison avant / après (dates, valeurs, clients, numéros, émetteurs) : on coche les différences à appliquer.
- Intégration continue : nouvelle tâche Windows avec Qt réel (hors écran) dans .github/workflows/ci.yml, en plus des tests de logique sous Linux avec PyMuPDF. Nouveau code dans ged15.py (logique) et ui15.py (fenêtres) ; 146 tests dont 9 ignorés ici (PyMuPDF absent de l'environnement de test).
## 14.9 (29/12/2026)
- Types de documents et rangements : nouvelle fenêtre (« Plus d'actions › Classement › Types de documents et rangements... », Outils) : pour chaque type (ex. « Carte d'identité ») le rangement voulu ; documents existants, fichiers, styles et prochains imports suivent (rangement imposé au type) ; les rangements éparpillés sont surlignés. Changer le type de documents applique le rangement imposé du nouveau type.
- Confirmation après chaque import : fenêtre détaillée (résumé, doublons, liste des documents arrivés avec rangement, type, date, valeur, étiquettes) ; « Voir ces documents dans la liste » limite la liste à l'import (bandeau « Afficher tous les documents »). Réglable (Outils › Affichage).
- Vues épurées : tableau de bord (actions d'abord, cartes de contrôle, graphiques repliables), menu « Plus d'actions » regroupé en rubriques (Classement, Relire un champ, Contrôles et analyses, Exporter, Sécurité), page Outils en onglets (Général, Classement, Fichiers, Sécurité, Diagnostic), taille du texte (normale, grande, très grande).
## 14.8 (29/12/2026)
- Étiquettes et sujet dès l'import : la fenêtre de validation a un champ « Étiquettes (pour la recherche) » (avec la liste des étiquettes existantes) et un « Sujet / dossier » ; les étiquettes saisies sont proposées d'avance au prochain document du même style. Colonne « Étiquettes » dans le tableau de validation. Nouveau « Plus d'actions › Ajouter des étiquettes aux documents sélectionnés ».
- Tableau de validation : colonne « Style » et bouton « 🔁 Style… » pour changer le style d'une ligne ; le bouton « Changer de style » de « Détails… » (et l'apprentissage) fonctionne enfin dans ce mode (il était sans effet).
## 14.7 (29/12/2026)
- Documents déjà classés intacts (réglage activé par défaut, Outils › « Documents déjà classés ») : un changement ne s'applique qu'aux prochains imports. Plus de proposition de relire les documents du même style après une correction de date / valeur / client, ni de recalculer les durées après une modification de règle, ni d'offres au démarrage (ranger par année, apprendre sur les documents existants, renommer la bibliothèque, recalcul des durées). Les actions lancées volontairement (Relire un champ, Appliquer les règles, Recalculer, Regrouper les types, Contrôler mes fiches de paie, Renommer tous mes fichiers...) restent disponibles.
## 14.6 (29/12/2026)
- Points de restauration automatiques : avant chaque changement (import, correction, rangement, renommage, fusion, suppression, apprentissage...) une copie compressée de la base est faite (intervalle réglable, 0 = à chaque changement ; copie immédiate avant les opérations lourdes) ; rotation (40 récents + 1 par jour pendant 45 jours, points manuels conservés).
- Restauration d'un point (Plus d'actions, Outils, tableau de bord) : base remise comme à ce moment ET fichiers déplacés / renommés / supprimés depuis remis à leur place (journal des déplacements + corbeille Archiveo 60 jours) ; appliquée au prochain démarrage ; réversible (point « avant restauration »).
- Types : « Corriger un champ › Le type... » sur les documents sélectionnés (le style peut suivre) ; la fenêtre de regroupement permet aussi de RENOMMER un type (chaînes A→B→C gérées, boucles ignorées) ; le contrôle des fiches de paie propose les bulletins enregistrés sous un autre type (onglet « Type à corriger »).
## 14.5 (29/12/2026)
- Contrôle des fiches de paie (« Plus d'actions » et Outils) : dates qui ne sont pas le dernier jour du mois (correction sûre, cochée d'avance), mois indiqué dans le bulletin différent de la date (à vérifier), dates absentes, mois manquants calculés APRÈS correction des dates, mois en double. Les dates cochées sont corrigées sans rien apprendre, la conservation est recalculée, les fichiers sont rangés et renommés ; copie de la base avant.
## 14.4 (29/12/2026)
- Regrouper des types de documents (bouton 🗂 à côté du filtre « Tous les types », menu « Plus d'actions », Outils) : « Fiche de paie BUREAU 2000 SYSTEMS » → « Fiche de paie » est proposé d'avance (type + nom de l'émetteur) ; choix libre pour tous les autres types. Documents, styles et emplacements appris suivent ; le regroupement est mémorisé pour les imports suivants ; copie de la base avant.
## 14.3 (29/12/2026)
- Liste des documents : tri par clic sur l'en-tête de n'importe quelle colonne (date et valeur : plus récent / plus grand d'abord ; re-clic : sens inverse ; Ctrl+clic : critères secondaires, 3 au plus). Tri sans accents ni majuscules, valeurs triées en nombres, cases vides toujours en fin de liste. Le tri est mémorisé, rappelé au-dessus de la liste (« Tri : Date ▼ · Émetteur ▲ ») et supprimable (clic droit sur l'en-tête). Le document sélectionné reste sélectionné.
## 14.2 (29/12/2026)
- Doublons : le compte rendu d'import indique le document déjà archivé (titre, statut, rangement) et propose « Voir le document déjà archivé » (liste sans filtre, document sélectionné). Une entrée dont le fichier archivé a disparu n'est plus comptée comme doublon : elle est remplacée par le nouvel import.
- Liste des documents : colonnes plus larges et redimensionnables (largeurs mémorisées), colonnes N°, Conserver jusqu'au, Qualité OCR, Étiquettes et Sujet masquées par défaut (clic droit sur l'en-tête pour les réafficher ou rétablir), infobulle avec le texte complet de chaque cellule, aperçu PDF plus étroit.
## 14.1 (28/12/2026)
- Page Outils : elle défile maintenant verticalement ; les cartes ne sont plus écrasées (textes et boutons coupés) ; réglages du classement automatique présentés sur une ligne chacun ; tableau de diagnostic à hauteur minimale.
## 14.0 (28/12/2026)
- Tableau de bord : cartes « Classés automatiquement », « Mois manquants dans mes séries », « Styles fiables », graphique du net des fiches de paie, contrôle d'intégrité.
- Fenêtre d'import « atelier de lecture » : fil d'ariane, panneau « Ce que le style a appris » (jauges de confiance par champ, actions Apprendre / Voir-oublier / Historique), alerte d'incohérence, raccourcis Ctrl+Entrée et Ctrl+L.
- Classement automatique (désactivé par défaut) : style reconnu et tous les champs lus justes plusieurs fois d'affilée ; incohérence ou doublon = validation ; contrôle par échantillon ; file « à contrôler » ; correction ultérieure = confiance remise à zéro.
- Validation en tableau (plusieurs documents) avec niveaux sûr / à vérifier / doute.
- Styles : historique et restauration (copie avant chaque modification, oubli, fusion, suppression), fusion, export / import, fiabilité par style.
- Trous au milieu des séries (fiches de paie, factures mensuelles), synthèse mensuelle, export comptable CSV.
- Contrôle d'intégrité (présence, taille, PDF, empreinte SHA-256), export d'un corpus de test, outils de mesure (tester_performance.bat) et tests d'interface réelle (tester_interface.bat).
- Nouveau code dans ged14.py (logique) et ui14.py (fenêtres) ; 114 tests (dont 4 d'interface réelle, à lancer à part).
## 13.20 (28/12/2026)
- Apprentissage pendant l'import : sélection sur le PDF mémorisée immédiatement (les documents suivants du lot en profitent), menu « Apprentissage » du formulaire (zones du style avec le document en cours ou création d'un style, apprendre la valeur finale maintenant, voir / oublier l'apprentissage), relecture du document avec saisies conservées.
## 13.19 (28/12/2026)
- Valeur finale désignée sur le PDF = référence : tout l'ancien apprentissage (emplacements, libellés, fiabilité) est oublié, la zone du style est remplacée par le rectangle désigné et l'emplacement est appris exactement là ; plus de question de mémorisation ; une zone désignée prime sur les libellés appris ; idem pour les zones date / client / numéro / émetteur.
## 13.18 (28/12/2026)
- Apprentissage d'un style : fenêtre « Apprentissage du style » (voir, oublier, réapprendre la mise en page et l'emplacement de la valeur finale), enseigner une autre valeur finale en remplaçant l'ancien apprentissage, contradiction = l'ancien emplacement perd la moitié de ses confirmations et le nouveau en hérite, « Enseigner ce style » avec remplacement de la mise en page.
## 13.17 (27/12/2026)
- Zoom dans l'éditeur de zones (boutons, molette, déplacement au clic droit, image plus nette, zoom sur une zone) ; page Styles connus avec filtre, grandes vignettes et aperçu zoomable du style avec ses zones ; aperçu du style dans « Rattacher à un style connu » et « Style proche » ; Ctrl + molette dans les aperçus de documents.
## 13.16 (27/12/2026)
- Styles : modifier un style connu (infos, émetteur imposé, date prioritaire, zones, mise à jour de sa mise en page) et l'enseigner avec d'autres documents (reconnaissance avant → après).
## 13.15 (27/12/2026)
- Noms de fichiers : modèle personnalisable, mots répétés et numéros inutilisables retirés, renommage de toute la bibliothèque avec journal et annulation, fichier renommé après correction d'un champ.
## 13.14 (27/12/2026)
- Mise à jour : script d'installation lancé sans fenêtre (CREATE_NO_WINDOW), sans tube ni « timeout » (cause du blocage sur « find »), liste des processus lue par findstr, pause par ping.
## 13.13 (27/12/2026)
- Changement de style : bouton dans la fenêtre d'import (autre style, aucun style, nouveau style) et bouton visible pour les documents déjà classés (relecture des valeurs, rangement du style, déplacement des fichiers, détachement).
## 13.12 (26/12/2026)
- Apprentissage de l'emplacement de la valeur finale (libellé, colonne, zone) par style et par émetteur : relecture au même endroit, confiance croissante (« ✔ Lecture sûre »), désapprentissage en cas d'erreur, amorçage depuis les documents déjà classés ; « salaire net » reconnu comme libellé.
## 13.11 (26/12/2026)
- Mises à jour : release permanente « maj » (update.json à adresse stable) ; Archiveo lit « maj », la liste des releases et « latest » puis garde la plus haute version ; publication et diagnostic mis à jour.
## 13.10 (26/12/2026)
- Destinataires : fenêtre de gestion (graphies, suggestions de regroupement, fusion / renommage avec déplacement des fiches de paie, mémorisation des alias pour les prochains imports).
## 13.9 (26/12/2026)
- Mises à jour : Archiveo choisit la plus haute version publiée (liste des releases GitHub) au lieu de suivre le drapeau « Latest » ; « Latest » est forcé et revérifié à chaque publication directe ; le diagnostic signale un drapeau « Latest » périmé.
## 13.8 (26/12/2026)
- Mises à jour : la fenêtre et le diagnostic affichent la version annoncée en ligne par update.json et la comparent à la version installée (plus de faux « à jour » quand la version en ligne est plus ancienne).
## 13.7 (26/12/2026)
- Fiches de paie rangées par destinataire puis année (variantes de nom regroupées, destinataire relu dans le texte, « Sans destinataire » sinon) ; migration des documents existants avec journal et annulation ; le fichier suit la correction du client.
## 13.6 (26/12/2026)
- Publication directe depuis le PC (paquet de mise à jour, installateur, release GitHub, vérification de update.json) sans attendre GitHub Actions ; la compilation GitHub ne remplace plus une release déjà publiée.
## 13.5 (26/12/2026)
- Classement par année uniquement (Rangement / Année) ; migration de la bibliothèque existante avec journal et annulation ; dossiers vides supprimés ; un fichier suit la correction de sa date.
## 13.4 (26/12/2026)
- Interface : fenêtres bornées à l'écran disponible, formulaires à lignes repliées, champ « Valeur finale » toujours lisible, boutons « Sur le PDF » compacts.
## 13.3 (25/12/2026)
- Installation de la mise à jour fiabilisée : fermeture forcée si besoin, attente par PID, nouvelles tentatives sur fichiers verrouillés, restauration en cas d'échec, contrôles préalables, journal détaillé, échec signalé au redémarrage, bouton Page des versions.
## 13.2 (25/12/2026)
- Doublons à quatre niveaux (identique, très probable, possible) : fichier, contenu, numéro d'émetteur, texte et mise en page ; garde-fous sur montants et numéros ; doublons identiques ignorés à l'import avec le document correspondant indiqué ; onglet Doublons par niveau avec raisons ; recalcul des empreintes des documents déjà archivés.
## 13.1 (24/12/2026)
- Mises à jour : diagnostic ciblé sur le workflow de publication (absent, jamais démarré, en cours, échec avec nom de l'étape, publication ignorée) ; autorisation GitHub « workflow » demandée à la connexion ; vérification que « Publier une version » existe ; Python 3.12 imposé à la compilation GitHub (ARCHIVEO_PY).
## 13.0 (24/12/2026)
- Contrôle de fiabilité de la lecture (taux d'accord par champ, écarts, CSV) ; alertes intelligentes (montant inhabituel, document manquant) ; total des valeurs sous la recherche ; import depuis le téléphone (serveur local) ; lecture exacte des factures Factur-X.
- Interface épurée : barre latérale à 6 entrées (reste sous « Plus »), barre du haut réduite (thème et rappels dans Paramètres), tableau de bord à 3 boutons, bloc « À surveiller » masqué s'il est vide, boutons des documents regroupés, filtres secondaires repliés.
## 12.12 (24/12/2026)
- Mises à jour : message clair pour l'erreur 404, bouton Diagnostic (dépôt privé, aucune release, release sans update.json, compilation GitHub en cours ou échouée), dépôt forcé en public, sonde finale de update.json dans le fichier tout automatique.
## 12.11 (24/12/2026)
- ARCHIVEO_TOUT_AUTOMATIQUE.bat : un seul fichier pour le compte GitHub, le dépôt, la publication, l'installateur local et le suivi de la compilation GitHub, avec journal complet (Journal_Automatique). Remplace github_setup.bat et publier.bat.
## 12.10 (24/12/2026)
- Mises à jour de A à Z : script d'installation corrigé (exclusion de Data seulement à la racine), adresse écrite par build_exe.bat, message après mise à jour avec les nouveautés, retour à la version précédente.
## 12.9 (24/12/2026)
- Mises à jour : vérification à chaque démarrage (plus de limite de 30 minutes), résultat toujours affiché (barre d'état, journal, fenêtre Mises à jour), invitation à configurer l'adresse si absente, saisie simplifiée « VOUS/Archiveo », adresse intégrée à toute compilation (assets/update_url.txt versionné).
## 12.8 (24/12/2026)
- Bulletins de paie : le net à payer est lu à la place du brut (lecture des valeurs en colonnes, intitulés « Net à payer / à percevoir / à verser » prioritaires, brut / imposable / cotisations écartés, « Net payé » proposé en alternative). Même correction pour les factures en colonnes.
## 12.7 (24/12/2026)
- Le logiciel s'appelle Archiveo (nom, installateur, raccourcis, documentation, dépôt).
- Hébergement et publication GitHub sans question : github_setup.bat (Git, GitHub CLI, connexion, dépôt public Archiveo, permissions, page de téléchargement) et publier.bat (numéro de version augmenté automatiquement si besoin) ; page publique générée à chaque release ; 24 tests automatiques.
## 12.6 (24/12/2026)
- Mise à jour proposée au démarrage (installer maintenant / plus tard / ignorer cette version), adresse GitHub intégrée à la compilation.
- Publication GitHub automatique de A à Z : tests, compilation, installateur, update.json avec SHA-256, release ; scripts github_setup.bat et publier.bat ; tests automatiques.
## 12.5 (24/12/2026)
- Importer et retoucher en lot : fichiers ou dossier, réglages choisis une seule fois dans l'atelier scan (aperçu sur n'importe quel fichier du lot) et appliqués à tous, progression, échecs isolés.
## 12.4 (21/12/2026)
- Reconnaissance : numéro et émetteur apprennent des corrections ; quasi-doublons (même document numérisé à des qualités différentes) ; découpage de lot par feuilles intercalaires Archiveo ou pages blanches.
- Numérisation : profils mémorisés, alerte « renumériser ? » à l'import avec réglages conseillés, découpage du lot avant import.
- Échéances : rappels détectés dans les documents (échéance, renouvellement, expiration...), tableau de bord à 90 jours, notification Windows, export calendrier .ics.
## 12.3 (20/12/2026)
- Numérisation : calibrage automatique (aperçu couleur, analyse du document, réglages proposés puis validation ou correction, annulation possible), page d'essai pour le chargeur, analyse de la page numérisée avec retouche conseillée et ouverture de l'atelier si le document est dégradé.
## 12.2 (20/12/2026)
- Valeur finale et client : lecture tolérante des vieux scans, client reconnu sans zone (libellés, civilités, adresse, clients connus), sélection sur le PDF, libellés appris / écartés, corrections et relectures (menus « Corriger » et « Relire »), page Apprentissage par champ, seconde lecture ciblée étendue.
## 12.1 (20/12/2026)
- Vieux scans : lecture tolérante des dates abîmées (chiffres / lettres confondus, chiffres séparés, virgules, barres lues « l », mois mal lus), dates acceptées dès 1950, seconde lecture ciblée (zoom, contraste, noir et blanc) des lignes de date quand la date est absente ou incertaine.
## 12.0 (20/12/2026)
- Resélection de la date par un rectangle sur le PDF (import et documents classés), mémorisation optionnelle de la zone « date » du style.
- Recherche plein texte FTS5 + index SQL, listes légères et fluides (temporisation, limite d'affichage), doublons écartés avant l'OCR, mémoire de lecture bornée, « Optimiser la base », temps de démarrage au journal.
- Regroupe 10.10.1 (correctif alt_row), 10.10.2 (dates d'impression / import écartées, « Relire les dates »), 10.11 (libellés de date appris, diagnostic `tester_champs.bat`) et 10.12 (correction de date, apprentissage positif et négatif, page « Apprentissage »).
## 10.10 (19/12/2026)
- Extraction du texte entièrement refaite : dates (contexte, OCR, fin de période), émetteurs (connus, mentions légales, domaines), numéros, valeurs (priorités), types de documents ; propositions alternatives dans la fenêtre de rangement ; émetteur rattaché au style et appris ; repli sur le texte quand une zone de style est illisible.
## 10.9 (19/12/2026)
- Score « texte habituel du style » (indépendant du cadrage du scan) ; liste classée des styles candidats pour chaque document ; redirection d'un style inconnu vers un style connu (fenêtre de choix, bouton dans l'assistant, réglage) ; « Appliquer un style » sur les documents déjà classés ; candidat refusé non reproposé.
## 10.8 (19/12/2026)
- Changement de l'emplacement des données (déplacer ou copier, vérification avant bascule, redémarrage), reprise d'un dossier existant, emplacement mémorisé hors du dossier du programme, alerte si le disque est absent, réparation automatique des chemins.
## 10.7 (16/12/2026)
- Correctif WinError 32 (fichier utilisé par un autre processus) lors du classement des documents en attente : aperçu sans verrou, fermeture des aperçus avant déplacement / suppression, nouvelles tentatives, suppression différée au prochain démarrage, message clair si un lecteur PDF garde le fichier ouvert.
## 10.6 (16/12/2026)
- Sélection multiple (Ctrl / Maj) dans la page des durées de conservation et suppression groupée avec confirmation, instantané et avertissement de délai.
## 10.5 (16/12/2026)
- Suppression d'un document directement depuis la page des durées de conservation (confirmation, avertissement de délai, tout supprimer ou retirer de la liste, instantané).
## 10.4 (16/12/2026)
- Aperçu PDF dans la page des durées de conservation (liste + aperçu), sélection automatique au filtre « Délai écoulé », boutons Ouvrir le PDF / Voir l'original, double-clic pour ouvrir.
## 10.3 (15/12/2026)
- Rangements : renommage (documents et styles suivis), compteur de documents, suppression si vide.
- Application d'une règle de conservation à tout un rangement (tous les documents ou seulement ceux sans règle).
- Création rapide d'une règle personnelle depuis les fenêtres de rangement / conservation (bouton +), ex. licence de 1 an.
## 10.2 (15/12/2026)
- Enregistrement d'un e-mail sans connexion à la boîte : .eml / .msg (glisser-déposer ou bouton), texte copié-collé ; PDF lisible avec fichier d'origine incorporé ; pièces jointes PDF/images importées séparément ; étiquette automatique « E-mail ».
## 10.1 (15/12/2026)
- Règles de conservation modifiables (durée, mode, mots-clés), rétablissement de la valeur officielle, règles personnelles ; recalcul proposé après modification et annulable.
- Date de fin de conservation fixable à la main par document (protégée des recalculs) ; colonne « Origine ».
- Détection des relevés de compte / fiches de paie durcie (le type du document prime sur une ligne citant un autre mot-clé).
## 10.0 (13/12/2026)
- Recherche par phrase (types, rangements, étiquettes, sujets, années, mois, bornes de valeur, états).
- Bouton « Plus tard » (style proche / nouveau style) et reprise du classement en attente.
- Échéances créées automatiquement depuis les champs dates ; pages suivantes renforcées (25 %) ; correction proposée des zones de style.
- Tests de non-régression sur vos documents (Corpus, attendu.json, tester_corpus.bat).
## 9.8 (13/12/2026)
- Numéro de version et date de compilation visibles (À propos), historique intégré, copie du numéro.
- Test complet, rapport d'erreur, instantanés automatiques de la base avant opérations en masse.
- Découpage d'un lot de pages en documents ; mémorisation des pages suivantes d'un style.
- Sauvegarde chiffrée AES-256, copie automatique vers un dossier miroir, code de verrouillage.
- Montants par émetteur/année, détection et suppression des doublons, export du dossier d'un sujet.
- signer_programme.bat (signature avec votre certificat).
## 9.7.1
- Fenêtre « Style proche » avec aperçu du document, logo et détails du style mémorisé (remplace la simple boîte de question).
## 9.7
- Zones libres (assistant et éditeur manuel) : champs personnalisés lus à l'import ou mots repères pour reconnaître un style ; copie automatique vers les champs personnalisés.
## 9.6
- Apprentissage d'un style sur toutes les pages (assistant et éditeur manuel) : navigation entre les pages, zone par page, option « dernière page ». Colonne page ajoutée aux zones (migration automatique).
## 9.5.1
- Retour du bouton « Supprimer le document » (avec choix : tout supprimer / retirer de la liste, alerte de conservation légale, sélection multiple).
## 9.5
- Étiquettes, champs personnalisés, vues enregistrées (menu latéral), sujets avec échéances et alertes, règles d'import, étiquettes apprises par émetteur, modification en lot, versions avant retouche, import des pièces jointes d'e-mails (IMAP), historique des actions.
## 9.4.1
- Correction de la détection de la règle de conservation (titre et en-tête prioritaires) : un relevé de compte n'est plus classé en impôts locaux / impôt sur le revenu à cause d'une ligne de prélèvement. Bouton « Recalculer toutes les durées ». Règles choisies à la main protégées. Mots-clés des relevés enrichis.
## 9.4
- Nouveau : page Outils et diagnostic, dossier surveillé, alertes d'échéances, export du dossier justificatif (PDF à signets ou ZIP), export CSV Excel avec totaux par émetteur/année.
## 9.3.2
- Correction : erreur « in method 'fz_pixmap_xres_set', argument 2 of type 'int' » en sélectionnant un document (aperçu) : PyMuPDF exige une résolution entière ; toutes les résolutions d'aperçu et de rendu sont maintenant arrondies.
## 9.3.1
- Correction : erreur « 'NoneType' object has no attribute 'clear' » à l'ouverture de l'atelier scan (Avant / Après) et des pages numérisées : la scène graphique était détruite par Qt faute de référence conservée.
## 9.3
- Aperçu avant / après : atelier scan (côte à côte synchronisé), pages numérisées (retouche automatique + page blanche), fenêtre de rangement et page Documents (archivé / original / avant-après).
## 9.2
- Numérisation : résolution libre (50-1200 dpi), format personnalisé, zone tracée sur un aperçu de la vitre, luminosité / contraste / seuil, type de document, pages max du chargeur, suppression des pages blanches, retouche automatique par préréglage, qualité JPEG, nom du document.
- OCR à la numérisation (IA, Tesseract, automatique, aucun) avec PDF brut conservé comme original.
- Précision de l'IA réglable (standard / précise / maximale) avec repli automatique ; réglage dans Paramètres.
## 9.1
- Numérisation depuis une imprimante multifonction : WIA (vitre, chargeur, recto-verso) et eSCL / AirScan réseau (détection automatique ou adresse IP), fenêtre native du pilote en secours, pages en miniatures, retouche avant import.
## 9.0
- Aperçu PDF permanent (fenêtre de rangement, page Documents).
- Atelier scan : tous les réglages de retouche (contraste, luminosité, gamma, fond, netteté, bruit, redressement, rotation, recadrage, noir et blanc) avec aperçu en direct, préréglages, import + retouche, retouche d'un document déjà classé.
- OCR par IA (RapidOCR / PP-OCRv5 latin) avec repli sur Tesseract ; archivage du scan nettoyé + texte consultable, original conservé (Data\Originaux).
- Sauvegarde et restauration (ZIP), rappel automatique, copies conservées.
- Numéro de version : 9.0.
## 8.9
- La règle de conservation légale est aussi reprise du dernier classement du style (y compris « aucune règle » si vous l'avez choisi).
## 8.8
- Style reconnu : titre, rangement, organisation, type et client repris du dernier classement de ce style (mémorisé à chaque « Classer ici »).
## 8.7
- Reconnaissance de style exigeante : reconnaissance automatique à 90 % et plus (seuil de confirmation 65 %), réglable (Stricte 90 / Standard 80 / Souple 70).
- Nouveau score : étiquettes fixes + position, logo, mises en page multiples, mots repères ; détail affiché.
- Apprentissage continu : « Oui, même style » affine le style (retire le contenu variable) ; compteur de confirmations dans « Styles connus ».
- Boutons de confirmation en français ; outil tester_un_style.bat ; base migrée automatiquement.
## 2.5.0
- Mode vieux scans, francs -> euros, file « Scans à vérifier », paramètres.
## 2.4.0 et antérieures
- OCR français intégré, installateur Windows, conservation légale, mises à jour, détection de style, détourage, journal, arborescence Data.
