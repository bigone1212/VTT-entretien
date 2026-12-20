# Mise à jour — 20/12/2026 — Maillons : le calcul d'usure ne relit plus tout à chaque appel (version test, étape 1 du diagnostic Neon)

- Demande de Math (« Ok » à l'étape 1 proposée) : réduire les données lues dans Neon. Seule la façon de lire change : aucun changement de ce qui s'affiche ni de la façon de calculer l'usure.
- `lire_sorties_preparees(cursor, velo_id, reglages)` (nouveau, avant `surplus_usure`) : lit d'abord seulement de petits champs (numéro, date, distance, dénivelés, terrain, surfaces, pluie, température, et les LONGUEURS du tracé et des données Bosch). Si cette empreinte et les réglages sont ceux de la fois précédente, elle réutilise les sorties déjà préparées, gardées en mémoire du serveur (`SORTIES_USURE_MEMOIRE`, une entrée par vélo, sans le tracé ni les surfaces ni les données Bosch). Sinon elle relit tout, comme avant, et remplace l'entrée.
- Utilisée par `calculer_etat_velo` (route `/api/etat`, alertes automatiques) et par les statistiques d'usure de l'administrateur. Les anciennes requêtes lourdes sont retirées de ces deux endroits.
- Le tracé n'est jamais modifié après l'import dans le code actuel : sa longueur suffit à le surveiller. Les autres colonnes modifiables (terrain, surfaces, pluie, température, données Bosch) sont dans l'empreinte. Si un jour une route modifie le tracé sans changer sa longueur, il faudra l'ajouter à l'empreinte.
- La mémoire est perdue à chaque redémarrage de Render : le premier appel après un réveil relit tout une fois.
- Mesure sur une base d'essai de 150 sorties (tracés de 1 500 points) : environ 8,9 Mo lus par appel avant, environ 233 Ko après quand rien n'a changé ; durée 0,21 s puis 0,02 s. Pas encore vu sur les vraies données (Neon bloqué).
- Essais : nouveau `tests/test_etat_memoire.py` (13 essais : même résultat avec et sans mémoire, une seule lecture si rien ne change, relecture après changement de terrain, surfaces, pluie, température, données Bosch, distance, suppression, nouvelle sortie, réglage) ; tous les `tests/test_*.py` réussis, un par un.
- Reste à faire (étape 2) : `/api/sorties` relit encore les photos en entier et le tracé de chaque sortie. Pas de déploiement ni d'envoi sur `main` pour l'instant ; la version test attend toujours que Neon soit débloqué.

# Diagnostic — 20/12/2026 — pourquoi la base Neon lit autant de données (lecture du code, aucune modification)

- Neon compte les données qui sortent de la base vers Render. Les données ne pèsent que 46 Mo par branche : ce sont les lectures répétées qui coûtent. Base bloquée, donc rien mesuré sur les vraies données : ce qui suit vient du code et d'estimations.
- Cause 1 — `GET /api/etat` (`calculer_etat_velo`) : à chaque appel, relit pour TOUTES les sorties du vélo le tracé (`trace`, jusqu'à 1 500 points, environ 56 Ko), `surfaces` et `donnees_bosch`, pour recalculer l'usure. La page l'appelle à l'ouverture, au retour dans l'appli après 1 minute, et après presque chaque action (une vingtaine d'endroits : `chargerEtat`). Estimation : 150 sorties x environ 60 Ko = environ 9 Mo par appel.
- Cause 2 — `GET /api/sorties` (`lister_sorties`) : `SELECT *` sur toutes les sorties, donc aussi la colonne `photos` en entier (jusqu'à 8 photos de 700 000 caractères par sortie) alors que seules les miniatures (60 000 caractères) partent vers le téléphone, plus le tracé complet. Une sortie avec photos peut peser plusieurs Mo.
- Causes plus petites : `GET /api/sauvegarde` (tout, à la demande), statistiques d'usure de l'administrateur (même relecture que la cause 1, pour tous les vélos), `remplir_pluie_sorties` (8 tracés au plus par passage, en arrière-plan), démarrage du serveur (une insertion par sortie dans `recherche_lieux_gpx`, très léger en sortie de données).
- Les alertes automatiques ajoutent au plus un calcul d'état par vélo, par jour et par moment : négligeable.
- Pistes proposées (rien de fait, à valider par Math) : (1) pour `/api/etat`, ne relire les gros champs que si une sortie a changé, détecté avec une empreinte légère (numéro, date, longueurs des champs, pluie, terrain) ; (2) pour `/api/sorties`, ne plus lire les photos complètes et répondre « rien de changé » avec la même empreinte ; (3) mesurer les vraies tailles dès que Neon est débloqué : nombre de sorties et somme des longueurs de `trace`, `photos`, `donnees_bosch` (lecture seule).

# Panne — 19/12/2026 (matin) — base Neon bloquée (quota dépassé) : vraie version et version test touchées

- Le « Deploie » du commit 1de0b78 (alertes automatiques) sur `maillons-test-2026` a échoué (`update_failed`, dep-dcj4356k1f9s73a16n4g) : au démarrage, `init_db()` n'arrive pas à se connecter à Neon (« Your account or project has exceeded the quota »). Ce n'est pas le code. Render a gardé l'ancienne version test (642f015) en ligne.
- La vraie version est touchée aussi : ses relevés de nuit (releve-nuit) échouent avec la même erreur depuis le 19/12 vers 00 h 30 UTC.
- Constat Neon (lecture seule) : projet `vtt-entretien`, plan gratuit (free_v3), les deux branches (`production` et `maillons-test`) sont à l'état « archived » depuis le 18/12. Données sortantes du mois : environ 5,55 Go (branche test 3,2 Go, production 2,35 Go) ; remise à zéro le 01/01/2027. Taille réelle des données : environ 46 Mo par branche. Cause probable : limite mensuelle de données sortantes du plan gratuit (environ 5 Go, à vérifier dans la console Neon).
- Rien n'a été modifié côté Neon ni Render. Décision à prendre par Math : passer le projet sur un plan payant (déblocage immédiat) ou attendre le 01/01. À faire ensuite : mesurer ce qui lit autant de données (piste : `/api/etat` relit toutes les sorties du vélo, traces comprises, à chaque ouverture).
- Ajustement des alertes : le contrôle ne calcule plus qu'une fois par jour et par moment (ligne `controle:matin` / `controle:soir` dans `notifications_auto`, personne 0), sauf si un envoi a raté ; le deuxième essai de GitHub ne relit donc rien. Essais : `tests/test_alertes_auto.py` passe à 14 essais ; tous réussis un par un.

# Mise à jour — 19/12/2026 — Maillons : alertes automatiques sur le téléphone (version test)

- Demande de Math : être prévenu automatiquement quand un entretien ou une vérification arrive, et pour la batterie « le soir ou en fin d'après-midi, pour pouvoir la recharger : il faut toute la nuit pour une charge complète ». Option choisie : vraie notification sur le téléphone (le tuyau existait déjà : abonnement, clé d'envoi, service worker, message manuel « Message à tous »).
- Le matin : un entretien ou une vérification qui passe à l'orange (85 %, « à prévoir ») ou au rouge (100 %, « à faire »), et pour l'administrateur les références de pièces à confirmer. Un message groupé par vélo (« 2 entretiens à faire, 1 vérification à prévoir », ou le nom de la pièce s'il n'y en a qu'une). En fin d'après-midi : batterie à 30 % estimés ou moins (« branche-la ce soir, une charge complète prend toute la nuit »), après relecture de Bosch pour avoir un niveau à jour.
- Rien n'est envoyé deux fois : nouvelle table `notifications_auto` (personne, clé, valeur, date), créée toute seule au démarrage. Une pièce entretenue repasse sous 85 % et son alerte est réarmée ; la batterie est réarmée quand elle remonte à 40 % ou plus. Un envoi raté n'est pas retenu (nouvel essai au passage suivant). Au premier passage d'une personne, tout ce qui est déjà orange ou rouge est signalé en un seul message.
- Seules les personnes qui ont activé « Notifications » sur un téléphone reçoivent des alertes, chacune pour ses vélos.
- Code : `calculer_etat_velo` (extrait de la route `/api/etat`, même résultat) ; `preparer_alertes_matin` / `preparer_alertes_soir` ; `lancer_controle_notifications` ; route `POST /api/notifications/controle?moment=matin|soir` (sans code, comme le relevé du soir : ne renvoie aucune donnée personnelle, au plus une fois par 20 minutes par moment) ; route `POST /api/notifications/controle-test` (administrateur) et bouton « Essayer les alertes automatiques sur mon téléphone » dans Réglages, sous « Message à tous » : envoie tout ce qui est en cours sur son propre téléphone sans rien consommer.
- Nouveau fichier `.github/workflows/notifications-auto.yml` : 07h07 et 08h07 UTC (matin), 15h17 et 16h17 UTC (fin d'après-midi), seulement vers la vraie version (la version test a ses propres abonnés : doublons). Attention : GitHub ne lance les tâches planifiées que depuis `main` ; le fichier ne démarrera donc qu'après « Envoie ». Lancement à la main possible dans l'onglet Actions (choix matin ou soir).
- Seuils réglables en tête du bloc dans `main.py` : `SEUIL_ALERTE_ORANGE`, `SEUIL_ALERTE_ROUGE`, `SEUIL_BATTERIE_BASSE`, `SEUIL_BATTERIE_REARME`.
- Essais : nouveau `tests/test_alertes_auto.py` (13 essais) et tous les autres `tests/test_*.py`, un par un, réussis. Essai avec le vrai calcul d'état sur une base de test : 21 pièces en rouge = 14 entretiens + 7 vérifications dans le message. Pas encore vu sur un vrai téléphone ni avec un vrai envoi (réseau Bosch et services de notification bloqués dans l'espace de travail).
- Seuls `main.py`, `RELAIS_MAILLONS.md`, un nouveau fichier de test et le nouveau fichier GitHub sont touchés. Pas de déploiement, pas d'envoi sur `main`.

# Mise à jour — 15/12/2026 (après-midi) — Maillons : vignettes des pièces à l'échelle (version test)

- Demande de Math : les photos doivent se mettre à l'échelle de la petite image de l'onglet Mon vélo (avant, elles étaient rognées pour remplir la vignette).
- `main.py` (CSS seulement) : vignettes des cartes de la fiche et des sous-pièces en `object-fit: contain` avec 2 px de marge sur fond blanc : l'image entière est visible, bandes blanches possibles sur les photos non carrées. Aucun changement de fonctionnement.
- Essais : tous les `tests/test_*.py` réussis (un par un) ; navigateur avec une image large (900x300, bords bleu et rouge) : les deux bords sont visibles sur la carte (42 px) et sur la ligne (64 px).
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 15/12/2026 (après-midi) — Maillons : même image pour la carte et sa pièce principale (version test)

- Constat de Math : dans la fenêtre « Transmission », le dérailleur (etc.) existe déjà comme carte de la fiche ; il fallait coller deux fois la même image.
- `main.py` (affichage seulement) : la première pièce de chaque catégorie du catalogue (ex. « Dérailleur XT 12 vitesses SGS ») prend la même image que la carte de la fiche de cette catégorie (clé = nom de la carte). Poser l'image d'un côté la fait apparaître de l'autre. Les autres pièces (kits joints, outils, etc.) gardent leur image propre (clé = marque + nom + référence). Aucune nouvelle route, aucun changement de base de données.
- Limite connue : pour les cartes de synthèse (Freins, Direction, Cadre), la première pièce de la catégorie (étrier, jeu de direction, cadre) partage l'image de la carte.
- Essais : tous les `tests/test_*.py` réussis (un par un) ; navigateur 390x844 : carte Dérailleur -> ligne du dérailleur ; ligne Cassette -> carte Cassette ; les pièces de la fourche restent sans image.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 15/12/2026 (après-midi) — Maillons : menu trois points sur les sous-pièces (version test)

- Demande de Math : un menu à trois petits points sur les sous-pièces, comme sur les cartes principales.
- `main.py` (affichage seulement) : dans « Pièces et références », les boutons de chaque ligne sont remplacés par un menu trois points : Copier la référence (message « Référence copiée ✓ »), Chercher à l'achat, Image de la pièce, puis Modifier / Confirmer / Supprimer pour l'administrateur, ou « Je connais la référence » / « Corriger la référence » pour les autres. Aucun changement de fonctionnement ni de base de données.
- Essais : tous les `tests/test_*.py` réussis (un par un) ; navigateur 390x844 : menu, copie, image, vignette, rechargement. Menu des non-administrateurs non essayé dans le navigateur (même code, autres entrées).
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 15/12/2026 (midi) — Maillons : images et achat pour les sous-pièces (version test)

- Demande de Math : même chose que pour la pièce principale, mais pour les sous-pièces (kits joints, fourche, etc.) : image + endroit où acheter.
- `main.py` (affichage seulement, aucune nouvelle route) : chaque ligne de la fenêtre « Pièces et références » a maintenant « Chercher à l'achat » (Google Shopping : marque + nom + référence) et « Image » ; vignette 64 px à gauche, la toucher ouvre l'image en grand. Même système et même table `pieces_images` que la pièce principale, clé = marque + nom + référence (pour ne pas mélanger deux kits différents qui portent le même nom). Mêmes règles : tout le monde peut ajouter, seul l'administrateur remplace ou retire.
- Correction au passage : le chargement des images se fait par paquets de 80 (avant, au-delà de 80 pièces, les suivantes n'étaient pas chargées).
- Essais : tous les `tests/test_*.py` réussis (un par un) ; navigateur 390x844 : ajout d'une image sur une sous-pièce, vignette, rechargement, toucher la vignette ; la fenêtre des pièces reste ouverte derrière. L'ouverture de la page Google n'a pas pu être vue (réseau bloqué ici).
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 15/12/2026 — Maillons : images des pièces partagées (version test)

- Demande de Math : mettre une image (depuis un lien ou une copie) sur les pièces de l'onglet Mon vélo, partagée quand c'est la même pièce chez un autre utilisateur.
- `main.py` : nouvelle table `pieces_images` (une image par pièce, clé = nom sans accents ni ponctuation, donc partagée entre tous les vélos qui ont la même pièce). Routes `POST /api/pieces-images/lire`, `PUT /api/pieces-images`, `DELETE /api/pieces-images`. Image JPEG réduite à 600 px sur le téléphone, 300 000 caractères au plus.
- Écran : menu des trois points d'une carte de la fiche technique (Cube et autres vélos) > « Image de la pièce » : photo du téléphone, image copiée-collée, ou lien (page produit ou image, via `/api/photo-depuis-lien` déjà existant). La vignette remplace l'icône de la carte ; la toucher ouvre l'image en grand.
- Règles : tout le monde peut ajouter l'image d'une pièce qui n'en a pas ; seul l'administrateur peut la remplacer ou la retirer.
- Essais : tous les `tests/test_*.py` réussis (nouveau `tests/test_pieces_images.py`) ; navigateur 390x844 : ajout par fichier, collage, vignette, rechargement, retrait ; aucune erreur JavaScript, aucun backslash ajouté. La récupération par lien n'a pas pu être essayée ici (réseau bloqué) : elle réutilise le code de la photo du vélo depuis un lien.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : noms des modes sous les barres (version test)

- Demande de Math : le nom du mode sous chaque barre, de la même couleur que le mode. `ecranPurion()` : ajout de `.purion-nom` (Turbo rouge, eMTB violet, Tour+ bleu, Eco vert), mêmes couleurs que les barres.
- Essais : tous les `tests/test_*.py` réussis ; navigateur 390x844 avec données factices, nuit, jour et 6 thèmes, aucune erreur JavaScript, aucun backslash ajouté. Rouge et violet un peu sombres sur les fonds foncés (Montagne, Anneaux, Noël).
- Pas déployé, pas envoyé sur `main`.

# Déploiement — 11/12/2026 — version test

- À la demande de Math (« Deploie »), le commit 3985702 (encart Autonomie sur l'Accueil) est « live » sur maillons-test-2026 (dep-dce5g65g1s2s73aq7p6g). Rien envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : encart Autonomie déplacé sur l'Accueil (version test)

- Demande de Math : mot « Autonomie » au-dessus des barres, et l'encart sur l'onglet Accueil avec le fond du thème.
- `main.py` : l'encart est retiré de la fiche « Batterie Bosch » (Réglages). Nouvelle partie `autonomie` de l'Accueil (titre « Autonomie », flèche vers Réglages), placée sous les cadrans, réorganisable avec « Organiser ma page » (un ordre déjà enregistré la reçoit sous les cadrans). Visible seulement si le vélo est relié à Bosch. Fond de bloc identique à Mon activité / Bilan, y compris jour et nuit (thème Maillons) ; les autres thèmes gardent leur propre fond. Le fond noir de l'écran Purion est supprimé.
- Essais : tous les `tests/test_*.py` réussis ; navigateur 390x844 avec données factices : nuit, jour et 6 thèmes (Sportif, Numérique, Épuré, Montagne, Anneaux, Noël) ; aucune erreur JavaScript, aucun backslash ajouté.
- Pas déployé, pas envoyé sur `main`.

# Déploiement — 11/12/2026 — version test

- À la demande de Math (« Deploie »), le commit da2ed9b (écran Purion réduit aux km et barres de couleur) est « live » sur maillons-test-2026 (dep-dcduk1gu01pc73bp2fo0). Rien envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : écran Purion réduit au bas (version test)

- Demande de Math : seulement ce qui est sous « AUTONOMIE », sans « km ». `ecranPurion()` : fond noir, une colonne par mode (km en blanc, barre de couleur), Turbo à gauche, Eco à droite. Plus de %, de nom de mode, de titre ni de toucher (remplace l'entrée précédente sur ces points).
- Essais : tous les `tests/test_*.py` réussis ; navigateur 390x844 avec données factices, aucune erreur JavaScript, aucun backslash ajouté.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : portées présentées comme l'écran du Purion 200 (version test)

- Demande de Math, avec photo de l'écran « Autonomie » du Purion 200. `main.py`, `ecranPurion()` : dans « Batterie Bosch », écran noir avec % estimé et nom du mode en haut, « AUTONOMIE », « km », une colonne par mode (Turbo rouge à gauche, eMTB violet, Tour+ bleu, Eco vert à droite). Toucher une colonne l'affiche en blanc avec son nom (Turbo par défaut : l'appli ne connaît pas le mode actif du vélo). Remplace la liste à noms colorés. Même rendu nuit, jour et tous thèmes.
- Essais : tous les `tests/test_*.py` réussis ; navigateur 390x844 avec données factices (nuit, jour, thème Sportif, toucher Eco), aucune erreur JavaScript, aucun backslash ajouté.
- Pas déployé, pas envoyé sur `main`.

# Déploiement — 11/12/2026 — version test

- À la demande de Math (« Deploie »), le commit fb3a0a3 (modes en couleur, km restants dans le cadran batterie, et changements précédents de la branche) est « live » sur maillons-test-2026 (dep-dcdu8pt6e07s73ad3r9g). Les mentions « Pas déployé » plus bas sont dépassées. Rien envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : kilomètres restants dans le cadran batterie (version test)

- Demande de Math. `main.py`, cadran batterie de l'Accueil : sous le %, « ≈ 42 km » remplace « restante » (`portee_km` de `/api/bosch/niveau` : énergie restante divisée par la consommation habituelle). Sans consommation connue, « restante » reste affiché. Vaut pour tous les thèmes.
- Essais : tous les `tests/test_*.py` réussis ; navigateur 390x844 avec valeurs factices, thème Maillons nuit et jour, 6 autres thèmes de nuit ; aucune erreur JavaScript, aucun backslash ajouté. Non vu avec les vraies données Bosch.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : noms des modes en couleur comme le Purion 200 (version test)

- Demande de Math : le texte des modes de la portée estimée comme sur son Purion 200 (Eco en vert vers Turbo en rouge).
- `main.py`, fiche « Batterie Bosch », bloc « Portée estimée par mode » : seul le nom du mode est coloré (Eco vert, Tour+ bleu, eMTB violet, Turbo rouge ; teintes plus foncées en mode jour). Couleurs standard Bosch Smart System, à confirmer par Math sur son écran.
- Essais : tous les `tests/test_*.py` réussis ; aperçu navigateur 390x844 nuit et jour avec des données factices ; aucune erreur JavaScript, aucun backslash ajouté. Non vu avec les vraies données Bosch.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : cadrans indépendants avec ombres et ordre d'empilement (version test)

- Suite du déplacement par appui long. Demande de Math : bouger les cadrans indépendamment les uns des autres « avec la gestion des ombres » (interprété : quand deux cadrans se recouvrent, celui qu'on vient de déplacer passe devant et projette son ombre sur l'autre).
- `main.py`. Chaque cadran se déplace seul (clés `jauge-entretien`, `jauge-verifs`, `jauge-batterie`). Ombre portée sous chaque cadran (`drop-shadow`, noire en nuit, teintée encre en jour manuel ; plus forte pendant le déplacement avec le halo de la couleur d'accent). Ordre d'empilement mémorisé : le dernier élément déplacé est devant (liste `z` dans `maillon_face_pos`, z-index 10 et plus ; pendant le déplacement, 40). « Ordre et disposition d’origine » efface aussi cet ordre.
- Essais : navigateur 390x844 nuit et jour, cadran Entretien glissé sur Vérifications : il passe devant avec son ombre, position et ordre gardés, aucune erreur JavaScript, aucun backslash ajouté. Non essayé au doigt. En mode jour automatique (téléphone en clair, réglage Auto), l'ombre est celle de la nuit (plus sombre) : non vu, à ajuster si Math le voit.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : déplacer librement les éléments de l'Accueil par appui long (version test)

- Demande de Math : en appuyant 2 à 3 secondes sur un élément de l'Accueil, pouvoir le bouger comme il veut dans l'encart. `main.py`, thème Maillons (face de montre) seulement : `activerDeplacementFace`. Éléments déplaçables : les 3 cadrans (Entretien, Vérifications, Batterie), le compteur km, les heures, « Cette semaine », « Interventions et coût de l'année ».
- Fonctionnement : appui de 2 s sans bouger (l'élément s'éclaircit pendant l'attente, vibration courte au déclenchement) puis l'élément suit le doigt avec un halo ; il reste dans le panneau ; relâcher le pose. Position enregistrée sur le téléphone (`localStorage`, clé `maillon_face_pos`, en unités cqw, pas sur le serveur ni dans Neon). Un toucher court garde son rôle (ouvrir un cadran, aller à Sorties) ; après un déplacement, le toucher de fin n'ouvre rien. Le balayage d'onglets est coupé pendant un déplacement.
- Retour à la disposition d'origine : menu ⋮ de l'Accueil > « Ordre et disposition d’origine » (efface l'ordre des blocs et les positions de la montre).
- Essais : navigateur 390x844 avec souris (appui 2,3 s puis glissement) sur un cadran et sur « Cette semaine » : position changée, gardée après rechargement, aucun dialogue ni changement d'onglet après le déplacement, clic court sur la semaine mène toujours à Sorties, aucune erreur JavaScript, aucun backslash ajouté. NON essayé au doigt sur un vrai téléphone. Pas de garde-fou contre le chevauchement : deux éléments peuvent se recouvrir.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : « Mes records » comme le bilan, miniature du parcours à la couleur choisie (version test)

- `main.py`. « Mes records » (onglet Sorties) reprend le design de « Bilan de mes sorties » : les 59 règles CSS du bilan (nuit, jour manuel, jour auto) s'appliquent aussi à `#recordsSorties` (même panneau, titre, tuiles).
- La miniature du parcours (liste des sorties repliées, `dessinerTraceAvecFond`) trace sa ligne avec la couleur d'accent choisie dans Paramètres > Apparence (`var(--accent)`, au lieu du bleu fixe `#3b82f6`) ; le liseré blanc dessous est gardé ; la couleur suit le changement de palette sans recharger. Le tracé coloré vitesse/puissance de la fiche n'est pas touché.
- Essais : navigateur 390x844, nuit et jour ; records ressemblant au bilan (avec tuiles de test injectées, la base de test n'a pas de données Bosch) ; ligne de la miniature = bleu, orange, rose selon la palette ; aucune erreur JavaScript, aucun backslash ajouté. La carte satellite elle-même n'a pas pu se charger dans l'essai (réseau bloqué) : le tracé a été contrôlé sans fond.
- Pas déployé (le déploiement du fond des encarts, 5b0ae7f, est en cours), pas envoyé sur `main`.

# Mise à jour — 11/12/2026 — Maillons : fond de l'Accueil sur TOUS les encarts des onglets (version test)

- Suite de la demande de Math (« le fond des encarts de chaque onglet comme celui de l'encart de l'Accueil »). `main.py`, CSS seulement, thème Maillons : en plus des grands panneaux et des cartes d'Entretien (déjà faits), les encarts intérieurs et ceux de Paramètres et Mon compte prennent le même fond (rayures + dégradé vert sombre, ou fond clair vitré en mode jour) : `.sync-card` (sauf les bilans, déjà faits), `.velo-ligne`, `.fiche-technique-velo`, `.connexion-carte`, `.apparence`, `.mes-reglages` (hors panneau principal de Mon vélo). 3 copies : nuit, jour manuel, jour auto. Les 6 autres thèmes ne changent pas.
- Essais : navigateur 390x844, nuit et jour, onglets Mon vélo, Sorties, Paramètres, Mon compte, Historique, Entretien, aucune erreur JavaScript, aucun backslash ajouté.
- Le déploiement précédent (c8becac, fond des grands panneaux) est « live » sur maillons-test-2026. Celui-ci n'est pas déployé ni envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : fond de l'Accueil repris sur les autres onglets (version test)

- Demande de Math : que les fonds de tous les onglets soient comme celui de l'Accueil. `main.py`, CSS seulement, thème Maillons uniquement (les 6 autres thèmes ne changent pas) : le grand panneau de Historique, Sorties (`.history-section`) et Mon vélo (`#blocAjouterVelo`) prend le fond du panneau de l'Accueil (rayures + dégradé vert sombre, cadre acier, halo) ; les cartes de l'onglet Entretien (`#page-entretien .card`) prennent le même dégradé sans cadre. Version jour : le fond clair vitré de l'Accueil (3 copies : nuit, jour manuel, jour auto). Les rubriques imbriquées de Mon vélo gardent leur style.
- Essais : navigateur 390x844, nuit et jour, 5 onglets, aucune erreur JavaScript, aucun backslash ajouté. Non vus : Mon compte et Paramètres (pas touchés), l'onglet Entretien en mode Vérifications.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : compteurs km et heures un peu plus gros (version test)

- `main.py`, CSS seulement : chiffres des compteurs km et heures de la face de l'Accueil agrandis d'environ 12 % (5.4 à 6.1 cqw de large, 8.2 à 9.2 de haut), même taille pour les deux. Essais : navigateur 390x844, jour et nuit, aucune erreur, aucun backslash ajouté ; compteur à 4 chiffres et heures « 127:45 » alignés, sans toucher les cadrans. Non vu : compteur à 6 chiffres.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : trio centré, semaine cliquable, balayage entre onglets (version test)

- `main.py`. Face de l'Accueil (thème Maillons) : le trio de cadrans est centré dans le panneau (marges gauche et droite égales, et centré en hauteur entre le compteur et le bas) ; batterie 58, Entretien et Vérifications 42 (en unités cqw). Sans batterie, les deux cadrans restent centrés.
- « Cette semaine » (km + barres) est un lien : un toucher ouvre l'onglet Sorties (`location.hash = 'sorties'`, aussi au clavier).
- Balayage du doigt gauche/droite pour changer d'onglet, dans l'ordre de la barre : Accueil, Entretien, Historique, Réglages, Sorties. Ignoré si une fenêtre est ouverte, sur la carte/3D (canvas), les curseurs, les champs, les zones qui défilent en largeur, et pendant la réorganisation de l'Accueil. Geste d'au moins 80 px, surtout horizontal, en moins de 0,7 s.
- Essais : navigateur 390x844, aucune erreur JavaScript, aucun backslash ajouté ; toucher sur la semaine puis balayages simulés (Accueil, Entretien, Réglages, Sorties) corrects. Non essayé sur un vrai téléphone.
- Pas déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : fenêtres km et heures claires en mode jour (version test)

- Demande de Math : le fond des compteurs kilomètres et heures était noir en mode jour. `main.py`, CSS seulement : en mode jour (Réglages Jour, ou Auto avec téléphone en clair), les fenêtres km et heures passent en gris-blanc vitré avec chiffres en encre foncée (2 copies : jour manuel et jour auto). Le mode nuit ne change pas.
- Essais : navigateur 390x844 en jour et en nuit, aucune erreur JavaScript, aucun backslash ajouté. La fenêtre des heures n'a pas pu être vue (pas de données Bosch dans la base de test), mais elle reçoit les mêmes règles.
- Déployé sur maillons-test-2026, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : cadran batterie en échelle 0 à 100 % (correction, version test)

- Demande de Math : une batterie ne peut pas être en dessous de 0 ni au-dessus de 100 %. Cela corrige l'entrée précédente (échelle de -10 % à 110 %), qui est ANNULÉE sur ce point.
- `main.py`. Le cadran batterie de la face de montre reste COMPLET (il comble le vide entre les trois cadrans), mais l'échelle va de 0 à 100 % sur 270° : zones rouge (0-20), orange (20-40), vert (40-100), partie allumée jusqu'au niveau, le reste teinté en pâle ; repères « 0 » et « 100 » aux deux bouts ; graduations standard des autres cadrans (repères tous les 25 %). Plus de zone bleue ni rouge foncé, plus de valeur négative ou supérieure à 100 à l'écran : le chiffre est le `niveau` de `/api/bosch/niveau`, déjà limité à 0-100 côté serveur.
- Nettoyage : `niveauAccueil` revient à `{ velo, valeur }` et `anneauAccueil` à 5 paramètres (`estimation.brut` n'est plus lu côté Accueil, il reste dans la réponse du serveur) ; les 3 règles CSS de graduations spéciales (`.echelle ::after`, nuit et jour) sont retirées. La correction du plantage sur chiffre négatif (valeur limitée à 0 minimum pour l'écran à segments) est gardée, par prudence.
- Essais faits : navigateur 390x844 en nuit et en jour, batterie à 72, 100, 15 et 0 %, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons, version jour : effet vitre bien visible (version test)

- Demande de Math : mettre un effet vitre sur le mode jour, car on ne le voyait pas (le reflet blanc de la nuit disparaissait sur les cadrans clairs).
- `main.py`, CSS seul, mode jour seulement (`:root[data-theme="light"]` et `@media (prefers-color-scheme: light)` en Auto, même mécanique que le bloc « version JOUR »). Nouveau bloc « effet vitre » juste après le bloc jour. Le mode nuit n'est pas touché.
- Cadrans : le verre est maintenant teinté (bords légèrement bleu-vert), avec un reflet net en haut à gauche (adouci après un premier essai qui blanchissait trop le haut des arcs), une diagonale claire, un filet blanc intérieur et une ombre en bas à droite ; le fond du cadran est un peu plus gris (`#f4fafa` vers `#b3ccd0`) pour que le reflet blanc ressorte. Panneau de la face et panneaux des bilans Sorties et Historique : même fond un peu plus gris avec un reflet diagonal en haut à gauche.
- Essais faits : navigateur 390x844 en mode jour, face de montre (batterie à 72, 105, 15 et -4 %) et bilan des sorties, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : version jour, cadran batterie complet gradué de -10 % à 110 %, interventions au milieu (version test)

- Demande de Math : une version JOUR de la montre (tout noir seulement pour la nuit) ; les interventions alignées sur le milieu de la partie kilomètres ; compléter le cadran batterie (vide entre les 3 cadrans) avec une échelle qui accepte plus de 100 % et moins de 0 %. Pas d'envoi sur `main` pour l'instant.
- Cadran batterie (`anneauAccueil`, `main.py`) : en face de montre il n'est plus un demi-cadran mais un cadran COMPLET comme les deux autres (les anciennes règles CSS `.demi` sont supprimées). Échelle de -10 % à 110 % sur 270° (0 et 100 écrits dans le cadran, repères principaux tous les 20 %) ; zones colorées : sous 0 rouge foncé, 0-20 rouge, 20-40 orange, 40-100 vert, au-dessus de 100 bleu ; la partie allumée va jusqu'au niveau, le reste de l'échelle reste teinté en pâle ; aiguille et chiffre suivent la valeur réelle, par exemple « 105 % » ou « -4 % ». La valeur réelle vient de `estimation.brut` de `/api/bosch/niveau` (non limitée à 0-100 ; `niveau` reste limité) : `niveauAccueil` garde maintenant `brut` et `anneauAccueil` reçoit un 6e paramètre `brut`. Piège corrigé : un chiffre négatif faisait planter l'écran à segments (`ecranSegments`), la valeur passée est limitée à 0 minimum. Les autres thèmes gardent leur cadran batterie inchangé (vérifié, 6 thèmes).
- Mise en page : batterie d = 60 cqw à gauche (`left: 1cqw`), Entretien et Vérifications d = 44 cqw à droite (`left: 54cqw`) : la fin de l'échelle reste visible entre les deux cadrans. « Cette année » (interventions et coût) est centrée verticalement par rapport au bloc « Cette semaine ».
- Version JOUR (CSS seul, thème Maillons) : montre claire (fond blanc-menthe rayé, cadre acier, cadrans blancs à graduations foncées, aiguilles foncées, textes bleu-vert foncé, fenêtres km et heures restées sombres comme des écrans) et les deux bilans (Sorties, Historique) en version claire. S'applique avec `:root[data-theme="light"]` (Réglages : Jour) et, en Auto, avec `@media (prefers-color-scheme: light)` quand `data-theme` n'est pas posé. Bloc « version JOUR » juste après le bloc nuit dans le CSS.
- Essais faits : navigateur 390x844 en jour et en nuit, batterie à 72 %, 105 %, 15 % et -4 %, bilans Sorties et Historique en jour et en nuit, aucune erreur JavaScript, aucun backslash ajouté, `tests/test_niveau_batterie.py` relancé.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Accueil Maillons : la face prend tout l'écran, plus de Nouveautés (version test)

- Demande de Math : enlever les Nouveautés et agrandir le reste pour que l'Accueil remplisse l'écran du téléphone ; question : existe-t-il un mode jour ?
- Nouveautés : dans `dessinerAccueil`, le bloc `nouveautes` n'est plus posé quand `faceMontre` est vrai (thème Maillons seulement ; les autres thèmes le gardent). Les pastilles rouges des onglets ne changent pas.
- Mise en page (CSS seul, thème Maillons, bloc `@supports (width: 1cqw)`) : la face passe en HAUTEUR. Largeur = `min(100%, (100dvh - 310px) * 100 / 158)` avec `aspect-ratio: 100 / 158`, donc elle remplit l'espace entre la barre du haut et la barre d'onglets (vérifié à 390x844 et 360x740, aucun défilement ajouté). La carte claire autour du panneau est retirée (le panneau sombre est la carte) ; marges du panneau 6 px. De haut en bas : km au compteur et heures côte à côte (même taille, chiffres 5,4 cqw) ; trio de cadrans agrandi (Batterie d = 60 cqw à gauche, Entretien et Vérifications d = 46 cqw à droite) ; en bas « Cette semaine » (km et barres) à gauche et « Cette année » (interventions et coût) à droite, titres alignés. Sans cadran Batterie, Entretien et Vérifications se centrent (`:has(.demi)`).
- Mode jour : il existe déjà. Réglages, boutons Auto / Jour / Nuit (`#segmentsTheme`, mémorisé dans `maillon_theme`) ; Auto suit le réglage du téléphone. En jour, fond de l'appli clair et face de montre restée sombre (carte claire retirée autour).
- Essais faits : navigateur en jour et en nuit (390x844) et petit téléphone (360x740), cadran batterie et chrono des heures ajoutés à la main, aucune erreur JavaScript, aucun backslash ajouté. Non vérifié : un compteur à 6 chiffres.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 10/12/2026 — Maillons : Mon activité et Bilan des interventions retirés de l'Accueil, design repris dans Sorties et Historique (version test)

- Demande de Math : plus besoin du bloc « Mon activité » sur l'Accueil ; mettre ce design dans « Bilan de mes sorties » (onglet Sorties) ; pareil pour « Bilan des interventions » (onglet Historique).
- `main.py`, affichage seulement. Accueil : dans `dessinerAccueil`, quand `faceMontre` est vrai (thème Maillons, style d'Accueil « maillons », `cqw` géré), les blocs « Mon activité » et « Bilan des interventions » ne sont plus posés (`if (!faceMontre)`). Le résumé de la semaine et celui de l'année sont déjà dans la face de montre. Les 6 autres thèmes gardent les deux blocs (vérifié) ; les clés `activite` et `carnet` restent dans `ACCUEIL_PARTIES`, donc l'ordre déjà choisi par Math n'est pas perdu.
- Sorties et Historique : nouvelles règles CSS préfixées `:root:not([data-amb]) #bilanSorties` et `#bilanHistorique` (thème Maillons seulement, jour et nuit) : même panneau sombre rayé à cadre acier et halo ; titre lumineux espacé ; choix Semaine/Mois/Année (Mois/Année/Depuis le début) en poussoirs d'acier ; tuiles en verre sombre aux chiffres lumineux ; colonnes en segments lumineux dans un creux sombre, colonne choisie en lumineux. Aucun changement de fonctionnement (mêmes boutons, mêmes chiffres, même repli).
- Essais faits : navigateur 390 px avec base locale inventée, Accueil, bilan des sorties et bilan de l'historique vérifiés sur capture, 7 thèmes comptés sur l'Accueil, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 (nuit) — Accueil Maillons : semaine au milieu, année en bas dans la face de montre (version test)

- Demande de Math : inverser la place de « Cette année » (interventions et coût) et de « Cette semaine » (km et barres).
- `main.py`, CSS seul : `.accueil-semaine` à `top: 21cqw` (`bottom: 13cqw`), `.accueil-annee` à `top: 53cqw`. Rien d'autre changé.
- Essais faits : navigateur 390 px, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 (nuit) — Accueil Maillons : interventions et coût de l'année dans la face de montre (version test)

- Demande de Math : les interventions et le coût de cette année, dans la face, entre la ligne « km total / heures » et les km de la semaine.
- `main.py`. Nouvelle fonction `anneeFace()` (avant `semaineFace`) : compte les interventions de l'année en cours dans `historiqueDonnees` et additionne leur coût (même règle que le bloc « Bilan des interventions »). Bouton `.accueil-annee` ajouté dans la face avant le résumé de la semaine, seulement s'il y a des interventions ; toucher = ouvrir l'Historique. Le bloc « Bilan des interventions » en dessous reste inchangé.
- CSS (bloc `@supports (width: 1cqw)`, thème Maillons seulement) : `.accueil-annee` à `top: 23cqw`, `left: 54cqw` ; le résumé de la semaine descend à `top: 36cqw`.
- Essais faits : navigateur 390 px (12 interventions inventées, cadran batterie et chrono ajoutés à la main), aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 (nuit) — Accueil Maillons : « Bilan des interventions » dans le même panneau (version test)

- Demande de Math : après validation de la face de montre et de Mon activité, passer au bilan des interventions.
- `main.py`, CSS seul, aucun fonctionnement changé (toucher le bloc ouvre toujours l'Historique, mêmes chiffres). Thème Maillons seulement (`:root:not([data-amb])`), pas pendant « Organiser ma page ».
- Le bloc `data-partie="carnet"` rejoint le sélecteur du panneau commun (`:is([data-partie="activite"], [data-partie="carnet"], [data-partie="compteur"]:has(> .accueil-jauges))`) : fond sombre rayé, cadre acier, halo, 8 px d'écart avec le bloc du dessus.
- Habillage : titre lumineux espacé ; trois tuiles en verre sombre à filet de la couleur du thème (« Ce mois-ci » en verre teinté lumineux), chiffres blancs avec lueur, étiquettes à 0,55 rem et interlettrage réduit pour que « Depuis le début » tienne ; frise des 12 mois dans un creux sombre, barres en segments (le mois en cours en lumineux), lettres des mois discrètes.
- Essais faits : navigateur 390 px avec base locale inventée (13 interventions), aucune erreur JavaScript, aucun débordement des étiquettes mesuré, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 (nuit) — Accueil Maillons : trio plus à gauche et plus grand, km et heures côte à côte, résumé de la semaine dans le coin (version test)

- Demande de Math : trio de cadrans plus à gauche et légèrement plus grand ; kilomètres totaux décalés à gauche avec les heures totales à côté ; en bas à droite, les km parcourus pendant la semaine et dessous les petites barres des jours de la semaine.
- `main.py`. Nouvelle petite fonction `semaineFace()` (juste avant `dessinerActivite`) : elle lit les mêmes chiffres que « Mon activité » (`periodeActivite('semaine', 0)`, `totauxActivite`, km par jour, même calcul Bosch) et fabrique un petit bloc `.accueil-semaine` (texte « Cette semaine », km de la semaine, 7 barres L M M J V S D, jour du jour en couleur). Il est ajouté dans la face seulement quand `faceMontre` est vrai, après le compteur. Le bloc « Mon activité » reste inchangé en dessous (semaine, mois, année).
- CSS (bloc `@supports (width: 1cqw)`, thème Maillons seulement) : zone des cadrans en 100 / 65 ; Entretien et Vérifications d = 30 cqw (`left: 21cqw`, `top: 2cqw` et `33cqw`), Batterie d = 39 cqw (`left: 3cqw`, `top: 12cqw`) ; compteur km (chiffres réduits à 4,2 cqw) à `left: 67cqw`, heures à `left: 90cqw`, même ligne (`top: 5cqw`) ; résumé de la semaine en bas à droite (`left: 54cqw`, `top: 34cqw`), barres en segments lumineux, non touchable.
- Retouches demandées ensuite : fenêtres des km et des heures à la même hauteur et aux chiffres de même taille (4,4 cqw, interligne 6,6 cqw), donc alignées sur la même ligne ; le résumé de la semaine n'a plus ni contour ni fond propre (il prend le fond du panneau).
- Essais faits : navigateur 390 px, cadran batterie et chrono des heures ajoutés à la main pour l'essai (l'espace libre n'a pas été vérifié avec un compteur à 5 chiffres), aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 (soir) — Accueil Maillons : plus de boîtier rond, cadrans dans le même panneau que Mon activité (version test)

- Demande de Math : la forme de montre ronde au-dessus de « Mon activité » n'a pas lieu d'être (garder tout l'intérieur), décaler le trio de cadrans un peu à gauche, rapprocher Mon activité du reste de façon logique, plus de vigueur dans les couleurs du niveau de batterie.
- `main.py`, CSS seul, aucun fonctionnement changé. Tout est dans un bloc `@supports (width: 1cqw)` placé après les règles de Mon activité, thème Maillons seulement (`:root:not([data-amb])`), pas pendant « Organiser ma page ».
- Boîtier : lunette en acier, fond guilloché et graduations de `.accueil-jauges` supprimés (fond et ombre retirés, `::before` et `::after` cachés). Les cadrans, compteur km et chrono sont gardés tels quels.
- Mise en page : la zone des cadrans passe de carrée à 100 / 61 (moins de vide) ; toutes les positions remontent de 18 cqw ; trio décalé de 6 cqw vers la gauche (Entretien et Vérifications `left: 28cqw`, Batterie `left: 11cqw`). Compteur km à `top: 7cqw`, chrono à `top: 38cqw`.
- Intégration : le bloc « compteur » qui contient les cadrans reçoit le même panneau sombre à cadre acier que « Mon activité » (sélecteur `:is([data-partie="activite"], [data-partie="compteur"]:has(> .accueil-jauges))`), avec 8 px d'écart entre les deux.
- Batterie plus vive : l'assombrissement (`brightness(0.75)`) est retiré, l'arc est saturé et éclairci avec une double lueur dans sa couleur (`--couleur` posée par `habillerJauge`), le pourcentage est en blanc lumineux.
- Essais faits : navigateur 390 px, sans batterie, à 72 % et à 15 % (cadran ajouté à la main pour l'essai), aucune erreur JavaScript, aucun backslash ajouté. Le chrono des heures ne s'affiche pas dans la base d'essai (pas de données d'heures).
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 09/12/2026 — Refonte de l'Accueil, thème Maillons : bloc « Mon activité » (version test)

- Demande de Math : continuer la refonte graphique de l'Accueil (haut de gamme, façon montre à chronographe) avec le bloc « Mon activité ».
- `main.py`, CSS seul, aucun fonctionnement changé (mêmes boutons Semaine / Mois / Année, mêmes flèches, mêmes chiffres, même toucher sur un jour). Règles préfixées `:root:not([data-amb])` et `.accueil-tableau:not(.en-rangement) > .accueil-bloc[data-partie="activite"]` : thème Maillons seulement, et pas pendant « Organiser ma page ».
- Habillage : panneau sombre vert-bleu aux fines rayures avec cadre acier et halo ; choix Semaine/Mois/Année en poussoirs d'acier (le choisi est en métal brillant) ; total de km dans une fenêtre encastrée aux chiffres lumineux ; trois tuiles (sorties, dénivelé, en selle) en verre sombre ; graphique en barres à SEGMENTS LED lumineux ; calendrier du mois en pastilles rondes lumineuses (jour du jour cerclé, jour touché entouré de blanc).
- Essais faits : navigateur 390 px avec base locale inventée, vues Semaine, Mois et Année vérifiées sur capture, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 08/12/2026 — Refonte de l'Accueil, thème Maillons : compteur et cadrans (version test)

- Demande de Math : repenser tout l'onglet Accueil côté design, thème par thème ; on commence par Maillons, couleurs gardées ; refaire le compteur et les cercles Vérifications, Entretien et Santé batterie. Les autres thèmes viennent ensuite, un par un.
- `main.py`, CSS seul, aucun fonctionnement changé. Toutes les règles sont préfixées `:root:not([data-amb])` (= thème Maillons seulement ; les autres thèmes ne bougent pas) et placées juste après `.accueil-jauge-nom`.
- Compteur : panneau sombre vert-bleu avec halo, anneaux décoratifs, chiffres en tuiles façon horloge à palettes (trait central, reflet, lueur), unité en lettres espacées lumineuses, chiffres centrés.
- Cadrans (3e version, d'après la photo de montre à chronographe donnée par Math) : tableau de bord. Les cadrans sont posés sur un panneau sombre assorti au compteur (fines rayures, halo). Chaque cadran : lunette métal, fond en creux, graduations sur 3/4 (repères principaux en couleur du thème), arc d'état épais avec lueur (rouge, orange, vert), AIGUILLE avec moyeu métal qui pointe la valeur (part en retard ou bientôt ; position de départ si tout est bon ; santé de la batterie en %), nombre et « SUR N » dans le creux du bas, nom en petites lettres espacées avec un point d'état. L'aiguille réutilise l'élément `.accueil-aiguille` déjà présent (variable `--part`, 0 à 1, posée par `habillerJauge`) et tourne de -135° à +135°. La couleur de la piste non remplie passe par `--cadran-piste` (repli = ancienne couleur : les autres thèmes ne changent pas). Piège : un `clip-path` sur le parent coupe ses enfants, donc la forme de l'aiguille est sur son `::before` et le moyeu sur son `::after`.
- Cadrans (4e version, d'après la photo annotée de la montre « Custom data » donnée par Math) : les cadrans ne sont plus en rangée mais posés dans une FACE DE MONTRE ronde (diamètre max 340 px, centrée) : lunette striée en métal, fond sombre vert-bleu à fines rayures horizontales, graduations tout autour avec quatre repères en couleur du thème (12, 3, 6, 9 h). Trois sous-cadrans de tailles différentes placés en triangle (Entretien grand à gauche, Vérifications en haut à droite, Batterie en bas). Positions et tailles en `cqw` (unité de conteneur : tout suit la largeur de la face), sous `@supports (width: 1cqw)` ; sans cette prise en charge le navigateur retombe sur la version 3 (rangée sur panneau sombre). Les boutons restent les mêmes éléments (même clic, mêmes données) ; seule leur position change (`:nth-child(1/2/3)` = Entretien, Vérifications, Batterie). Si la batterie manque, la face montre deux cadrans et le bas reste vide.
- Cadrans (5e version, « je veux du waouh » de Math ; positions gardées) : finition haut de gamme. Lunette de la face en acier poli (dégradé conique brillant + moletage), halo de la couleur du thème ; fond guilloché (cercles fins + rayons) avec reflet de verre ; graduations lumineuses. Chaque sous-cadran : lunette en acier à anneaux, verre avec reflet en diagonale (pseudo-élément `::after` du bouton, dans le bloc `@supports`), arc d'état en SEGMENTS LED (60 segments, masque conique `repeating-conic-gradient`) avec double halo, aiguille qui balaie au chargement (`aiguilleBalaye`) et arc qui apparaît (`arcRevele`) ; animations coupées si `prefers-reduced-motion`.
- Compteur dans la face (6e version, demande de Math : « intégrer le compteur kilométrique et temps dans le cadran ») : en thème Maillons, `dessinerAccueil` range l'élément `.accueil-compteur` DANS `.accueil-jauges` et supprime le bloc « cadrans » séparé (même principe que le style Anneaux : un seul bloc, clé `compteur`). Condition `faceMontre` : style Accueil « maillons », pas de `data-amb`, et `CSS.supports('width','1cqw')` (sinon ancienne présentation). Côté CSS (dans `@supports`) : `.accueil-compteur` en `display: contents`, chiffres km en haut de la face (tuiles en `cqw`), chronomètre heures au centre entre les deux grands cadrans, Batterie en bas. Nouvelles positions : Entretien (gauche) et Vérifications (droite) d = 30,6 cqw, Batterie d = 27 cqw. Important : le cadran Batterie doit rester ajouté AVANT le compteur dans `.accueil-jauges` (les positions utilisent `:nth-child(1/2/3)`) : le compteur est ajouté en dernier.
- Habillage du compteur et du chrono (7e version, « faut les modifier pour que ce soit au design ») : le compteur km devient une fenêtre d'affichage encastrée (cadre acier à anneaux, verre sombre avec reflet, chiffres lumineux vert-bleu séparés par de fins traits, plus de tuiles à palettes) ; le chronomètre des heures devient un petit cadran rond en acier (sans couronne ni poussoirs : `chronoAccueil` n'est utilisé que par le style Maillons, sa `viewBox` est maintenant `2 16 96 96`), chiffres en vert-bleu du thème (au lieu du cyan), reflet de verre. Tout est dans le bloc `@supports (width: 1cqw)`, préfixé `.accueil-jauges` : les autres thèmes et l'ancienne présentation ne changent pas.
- Idée de Math pour plus tard : la photo d'une montre de sport (arcs 3/4 emboîtés, chiffres en gras) pourrait inspirer un thème à part, pas le thème Maillons.
- Essais faits : captures 390 px en jour et en nuit, avec et sans cadran batterie (ajouté à la main pour l'essai), aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 07/12/2026 — Design par thème, étape 1 : Accueil, bloc « Bilan des interventions » (version test)

- Demande de Math : améliorer le design onglet par onglet en fonction du thème. On avance un onglet à la fois ; étape 1 = Accueil (bilan). Prochains : Entretien, Historique, Sorties, Mon vélo (Réglages).
- `main.py` seulement, CSS seul (aucun fonctionnement changé). Le thème choisi dans Réglages pose `data-amb` sur la racine ; chaque habillage s'y accroche : Sportif (italique, bandes orange rayées, bord épais), Numérique (écran noir, chiffres cyan lumineux, barres en segments), Épuré (filets fins, chiffres légers, barres minces), Montagne (barres en sommets, mois en cours coiffé de neige), Anneaux (tuiles et barres en anneaux), Noël (rouge et vert). Maillons garde l'habillage de base. Jour et nuit vérifiés pour les 7 thèmes.
- Piège : dans une règle CSS à plusieurs sélecteurs, chaque sélecteur doit porter le préfixe `:root[data-amb="..."]`, sinon le style fuit sur les autres thèmes.
- Essais faits : captures 390 px des 7 thèmes en jour et en nuit, aucune erreur JavaScript, aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 07/12/2026 — Habillage graphique du bilan des interventions (version test)

- Demande de Math : un vrai design qui donne envie de regarder. Graphisme uniquement : aucun fonctionnement changé (toucher le bloc ouvre toujours l'Historique, mêmes chiffres).
- `main.py` seulement. Accueil : trois grosses tuiles (Ce mois-ci en dégradé de la couleur du thème, Cette année, Depuis le début) avec le nombre en grand et le coût, puis une frise animée du coût des 12 derniers mois (mois en cours en couleur vive). Historique : nombres plus grands dans la couleur du thème et colonne choisie en dégradé. Couleurs prises dans les variables du thème (jour et nuit, tous les thèmes) ; animation coupée si le téléphone demande moins d'animations.
- Essais faits : navigateur 390 px, jour et nuit, capture vérifiée, toucher ouvre l'Historique, aucune erreur JavaScript ; aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 07/12/2026 — Accueil : « Bilan des interventions » à la place de « Dernier entretien » (version test)

- Demande de Math : afficher le bilan de l'historique sur l'Accueil à la place du dernier entretien.
- `main.py` seulement, affichage uniquement. Le bloc de l'Accueil (même emplacement, même clé interne `carnet`, donc l'ordre choisi par Math est conservé) s'appelle maintenant « Bilan des interventions » et montre trois lignes : Ce mois-ci, Cette année, Depuis le début (nombre d'interventions et coût). Toucher le bloc ouvre l'Historique. Le nom a aussi changé dans le menu « Organiser ma page ».
- Piège rencontré : dans `dessinerAccueil`, `nombre` est une petite fonction locale différente de la fonction globale `nombre` ; le texte « intervention(s) » est donc composé directement.
- Essais faits : navigateur 390 px avec base locale inventée (chiffres vérifiés, toucher ouvre l'Historique, aucune erreur JavaScript) ; aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 07/12/2026 — Bilan de l'historique par mois et par année (version test)

- Demande de Math : en haut de l'onglet Historique, une synthèse comme celle des Sorties, avec le nombre d'interventions et le prix, par mois et par année.
- `main.py` seulement, uniquement de l'affichage (aucune route ni base touchée). Nouveau bloc repliable « Bilan de mes interventions » au-dessus du total : boutons Mois / Année, deux tuiles (nombre d'interventions, coût) avec le pourcentage d'évolution par rapport à la période d'avant, colonnes de coût touchables pour changer de période. Résumé visible même replié : « Ce mois-ci : N interventions · X € ». Réutilise les fonctions du bilan des Sorties. Compte toutes les interventions du vélo (ignore le filtre de la liste). Caché s'il n'y a aucune intervention.
- Ajout demandé ensuite : troisième bouton « Depuis le début » (total des interventions et du coût depuis la première intervention du vélo, avec sa date).
- Essais faits : navigateur 390 px avec base locale inventée (chiffres du mois et de l'année vérifiés à la main, aucune erreur JavaScript) ; aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 07/12/2026 — Pastille rouge « références à confirmer » (version test)

- Demande de Math : être prévenu par une pastille rouge quand il y a des références proposées par d'autres à confirmer.
- `main.py` seulement. Nouvelle route `GET /api/pieces-modele/a-confirmer?velo_id=` (passe par `controle_acces`) : renvoie le nombre de pièces « proposées » et leur répartition par famille ; renvoie 0 pour un utilisateur non administrateur.
- Écran (administrateur seulement) : point rouge sur l'onglet « Mon vélo » (reste tant qu'il y a des propositions, même après visite de l'onglet), pastille « N à confirmer » sur le bouton « Toutes les pièces et références », petit chiffre rouge sur chaque carte concernée (Freins et Transmission regroupent leurs sous-pièces). Tout disparaît quand tout est confirmé ; mis à jour à l'ouverture, au changement de vélo et après chaque confirmation, modification ou suppression.
- Essais faits : `tests/test_pieces_modele.py` (7 réussis, dont le nouveau compteur) ; navigateur 390 px : Math voit onglet, bouton et cartes, tout disparaît après confirmation, Julie (non admin) ne voit rien, aucune erreur JavaScript. Aucun backslash ajouté.
- Pas encore déployé, pas envoyé sur `main`.

# Mise à jour — 06/12/2026 — Pièces, joints et références par modèle de vélo (version test)

- Demande de Math : lister toutes les pièces de son VTTAE (joints, kits de joints, dessus de potence, références) et les intégrer à Maillons avec des sous-fenêtres. Choix de Math : pièces modifiables depuis l'appli, partagées entre toutes les personnes qui ont le même modèle (hors remplacements de pièces, qui restent personnels), avec la possibilité de lui donner une référence quand c'est « à vérifier ».
- `main.py` seulement (la table est créée dans `main.py`, `db.py` n'est pas touché). Nouvelle table `pieces_modele` (clé = marque + modèle + année, sans accents ni parenthèses). 55 pièces de départ pour le Cube Stereo Hybrid ONE44 EXC 800 (2025), ajoutées une seule fois : Fox 36 (803-00-933, outil 398-00-772), Fox Float Rhythm (803-00-816 ; 803-00-142 à vérifier), freins Shimano XT M8120 (écrou, olive, banjo, joints, purgeur), jeu de direction Acros AZF-1034 (bouchon, partie haute et basse à vérifier), transmission, roues, selle, etc. Les références non trouvées sont marquées « À vérifier ».
- Écran : toutes les cartes de la fiche technique du CUBE sont touchables et ouvrent une fenêtre (Freins et Transmission regroupent leurs sous-pièces) ; nouvelle carte « Direction et cockpit » ; bouton « Toutes les pièces et références » ; bouton équivalent dans la fiche des autres vélos (même modèle = mêmes pièces).
- Droits : tout utilisateur connecté peut ajouter une pièce ou donner la référence d'une pièce « à vérifier » (elle apparaît pour tous, « Proposée, à confirmer »). Seul l'administrateur modifie une pièce confirmée, confirme, supprime. Bouton « Copier la liste à vérifier » pour envoyer la liste à Claude.
- Routes : `GET/POST /api/pieces-modele`, `PUT/DELETE /api/pieces-modele/{id}`, `POST /api/pieces-modele/{id}/confirmer` (toutes passent par `controle_acces`). Textes affichés par `textContent` (données partagées entre utilisateurs), liens `https://` seulement.
- Essais faits : `tests/test_pieces_modele.py` (6 réussis) ; tests existants fichier par fichier (réussis ; lancés tous ensemble, 5 échouent déjà sans mes changements) ; navigateur 390 px avec base locale inventée, côté administrateur et côté autre utilisateur, aucune erreur JavaScript. Pas essayé sur un vrai téléphone.
- Pas encore déployé, pas envoyé sur `main`. À faire ensuite : Math envoie les références « à vérifier » (bouton « Copier la liste à vérifier »), puis éventuellement sous-pièces des autres cartes (moteur Bosch, tige télescopique).


# Mise à jour — 06/12/2026 — Historique trié par date

- Math a demandé que l'historique soit toujours trié de la date la plus récente à la plus ancienne, même si une intervention est ajoutée après coup avec une ancienne date.
- Cause : l'onglet Historique suivait l'ordre de saisie renvoyé par le serveur (`ORDER BY h.id DESC`). Correction côté affichage seulement (`interventionsVisibles` dans `main.py`) : tri par date, puis par ordre de saisie pour le même jour. Les tris « plus ancien » et par coût sont inchangés. Aucun changement de base de données ni du serveur.
- Essai fait : tri vérifié sur un jeu de données (intervention de mars saisie en dernier, bien rangée après octobre et novembre ; sans date en dernier). Pas d'essai sur un vrai téléphone.
- Pas encore déployé : en attente du « Deploie » de Math. Pas sur `main`.
- UptimeRobot (compte de Math) visite la vraie version toutes les 5 minutes pour que Render ne s'endorme plus. Rien dans le dépôt ; ne pas le mettre sur la version test.


# Mise à jour — 03/12/2026 — Annonce des thèmes dans « Quoi de neuf »

- Math a demandé une notification pour prévenir des thèmes. La fenêtre « Quoi de neuf » (une fois par téléphone) annonce maintenant les thèmes, où les choisir, et le menu ⋮ de l'accueil.
- `main.py` seulement (texte et numéro d'annonce 2026-12-03). Pas de changement de base de données.
- Essai fait : la fenêtre s'ouvre avec le bon texte, ne revient pas après fermeture, aucune erreur. Pas d'essai sur un vrai téléphone.
- Pas encore déployé : en attente du « Deploie » de Math.
- La notification « push » à tous les abonnés se tape à la main dans Paramètres → Notifications (zone d'envoi), pas depuis ici.


# Mise à jour — 03/12/2026 — Envoi du décor de Noël en mode jour sur la vraie version

- Math a dit « Deploie et envoie » : sapins et guirlande de Noël aussi en mode jour passent sur `main`.
- `main.py` seulement ; aucun changement de base de données.
- Essais faits avant envoi : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas d'essai de ma part sur un vrai téléphone.


# Mise à jour — 03/12/2026 — Noël : sapins et guirlande aussi en mode jour (version test)

- Demande de Math : il ne voyait ni sapin ni guirlande (décor réservé au mode nuit, il était en mode jour).
- `main.py` : décor de Noël en haut de page ajouté en mode jour (ciel clair, collines bleutées, sapins, guirlande). Apparence seulement.
- Essais : navigateur 390 px, jour et nuit, données inventées ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 03/12/2026 — Envoi du thème Noël sur la vraie version

- Math a dit « Deploie et envoie » : le thème Noël (neige qui tombe, guirlande, sapins) passe sur `main`.
- `main.py` seulement ; aucun changement de base de données.
- Essais faits avant envoi : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas d'essai de ma part sur un vrai téléphone.


# Mise à jour — 02/12/2026 — Thème Noël avec flocons qui tombent (version test)

- Demande de Math : un thème Noël ; validé sur image (« Oui »), avec des flocons qui tombent en animation.
- `main.py` : 7e thème « Noël » (Paramètres > Apparence > Thème de l'appli) : fond vert sapin et neige, guirlande, sapins et collines en haut de page (nuit), rouge Noël et liseré doré, jour et nuit ; 38 flocons animés (décor seulement : ne bloquent aucun bouton, coupés si le téléphone demande de réduire les animations). Vert Maillons = bon, orange = bientôt, rouge = à faire. Aucun changement serveur ni base.
- Essais : navigateur 390 px, jour et nuit, données inventées ; flocons en mouvement vérifiés, clics non gênés ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 02/12/2026 — Envoi des thèmes de l'appli sur la vraie version

- Math a dit « Deploie et envoie » : les 6 thèmes (Maillons, Sportif, Numérique, Épuré, Montagne, Anneaux) appliqués à tous les onglets, avec décors du haut de page, passent sur `main`.
- `main.py` seulement ; aucun changement de base de données. Thème par défaut : Maillons.
- Essais faits avant envoi : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas d'essai de ma part sur un vrai téléphone.
- Reste à faire : estimation du % de batterie (en attente d'un relevé à 100 %) ; éventuellement import de thèmes par fichier.


# Mise à jour — 02/12/2026 — Décors du haut de page pour les thèmes (version test)

- Demande de Math : des images ou fonds comme Montagne pour les autres thèmes ; a dit « Oui » sur images d'essai.
- `main.py` : décors SVG en en-tête pour Sportif, Numérique, Épuré, Anneaux (mode nuit seulement, comme Montagne). Apparence seulement, aucun changement serveur ni base.
- Essais : navigateur 390 px, 6 thèmes, jour et nuit, données inventées ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 02/12/2026 — Les 6 thèmes appliqués à toute l'appli (version test)

- Demande de Math : le choix de style est un thème, à appliquer à tous les onglets ; pastilles et listes d'entretien dans le vert du thème Maillons quand tout va bien.
- `main.py` : apparence seulement. Paramètres > Apparence > « Thème de l'appli » (Maillons, Sportif, Numérique, Épuré, Montagne, Anneaux) change couleurs, fonds, cartes et boutons de tous les onglets, en mode jour comme en mode nuit. Vert (Maillons) = bon, orange = bientôt, rouge = à faire dans tous les thèmes. « Couleurs de l'appli » ne joue que pour le thème Maillons. Même mémoire sur le téléphone que le style de l'accueil (`maillons_accueil_style`) ; aucun changement serveur ni base.
- Essais : navigateur 390 px, 7 pages x 6 thèmes x jour/nuit, données inventées ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : styles « Montagne » et « Anneaux » (version test)

- Demande de Math : deux styles de plus, très graphiques ; validés sur images (« Oui très chouette »).
- `main.py` : apparence seulement. Montagne (paysage, vététiste, cadrans en roues) ; Anneaux (compteurs et cadrans en un seul bloc). Aucun changement serveur ni base.
- Essais : navigateur 390 px sombre et 320 px clair, données inventées (aussi 23 140 km / 1 182 h) ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Envoi des styles de l'Accueil sur la vraie version

- Math a dit « Deploie et envoie » : le choix entre 4 styles (Maillons, Sportif, Numérique, Épuré) passe sur `main`.
- `main.py` seulement ; aucun changement de base de données. Le style par défaut reste « Maillons ».
- Essais faits avant envoi : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas d'essai de ma part sur un vrai téléphone.
- Reste à faire : estimation du % de batterie (en attente d'un relevé à 100 %).


# Mise à jour — 01/12/2026 — Accueil : choix entre 4 styles (version test)

- Demande de Math : choisir dans les Paramètres entre plusieurs styles ; il a validé « Les 3 » sur images.
- `main.py` : Paramètres > Apparence > « Style de l'accueil » : Maillons (inchangé, par défaut), Sportif, Numérique, Épuré. Compteurs et cadrans seulement ; gardé sur le téléphone ; aucun changement serveur ni base.
- Essais : navigateur 390 px sombre et 320 px clair, données inventées (aussi 23 140 km / 1 182 h) ; choix gardé après rechargement ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Envoi de l'onglet Accueil sur la vraie version

- Math a dit « Deploie et envoie » : l'onglet Accueil (tableau de bord, activité, organisation au doigt, menu trois points) passe sur `main`.
- Aucun changement de base de données ni de `db.py`. L'Accueil devient la page d'ouverture de l'appli.
- Essais faits avant envoi : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas d'essai de ma part sur un vrai téléphone.
- Reste à faire : choix entre plusieurs styles dans les Paramètres ; estimation du % de batterie (en attente d'un relevé à 100 %).


# Mise à jour — 01/12/2026 — Accueil : menu trois points (version test)

- Demande de Math : un menu à trois petits points à la place du bouton « Organiser ».
- `main.py` : menu ⋮ sur l'Accueil (« Organiser ma page », « Ordre d’origine ») ; bouton « Terminer » visible pendant le rangement.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : faire glisser les parties au doigt (version test)

- Demande de Math : pouvoir déplacer les parties en les faisant glisser sur le smartphone.
- `main.py` : en mode « Organiser », les parties se réduisent à leur titre et se glissent au doigt ; les flèches restent. Apparence et ordre local seulement (aucun changement serveur ni base).
- Essais : navigateur au format téléphone avec événements tactiles simulés et données inventées ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : organiser les parties comme des widgets (version test)

- Demande de Math : pouvoir déplacer les parties du tableau de bord pour organiser sa page.
- `main.py` : bouton « Organiser » sur l'Accueil, flèches pour monter ou descendre chaque partie, « Ordre d’origine », « Terminer ». Ordre gardé sur le téléphone (aucun changement serveur ni base).
- Essais : navigateur au format téléphone avec des données inventées (ordre gardé après rechargement) ; tests fichier par fichier. Pas essayé sur un vrai téléphone.
- Reste à faire : choix entre plusieurs styles dans les Paramètres.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : compteurs écartés, heures centrées (version test)

- Demande de Math : écarter davantage les deux compteurs et centrer la valeur des heures.
- `main.py` : apparence seulement. Centrage de la valeur mesuré dans le navigateur de test.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : chronomètre numérique pour les heures (version test)

- Math a envoyé une image d'exemple : chronomètre chromé à écran noir et chiffres lumineux.
- `main.py` : apparence seulement ; chronomètre dessiné pour Maillons (SVG, chiffres à 7 segments) à la place du cadran à aiguille.
- Essais : navigateur au format téléphone (390 et 320 px, dont de grands nombres) avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.
- Reste : déplacement des blocs (widgets) et choix de styles dans Paramètres.


# Mise à jour — 01/12/2026 — Accueil : cadran d'heures à aiguille (version test)

- Demandes de Math : (1) un affichage des heures digne d'un tableau de bord ; (2) choix entre plusieurs styles dans Paramètres ; (3) déplacer les parties de l'accueil comme des widgets.
- Fait : (1) seulement, apparence ; cadran rond à aiguille (un tour d'arc toutes les 100 h).
- Reste : (2) et (3), pas commencés.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : heures sans rouleaux (version test)

- Demande de Math : le temps total ne doit pas avoir le même compteur que le kilométrage.
- `main.py` : apparence seulement ; horloge et chiffre simple à côté du compteur kilométrique.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : « Mon activité » (version test)

- Demande de Math : à la place de « Dernière sortie », la synthèse de l'onglet Sorties avec graphiques et calendrier (semaine, mois, année).
- `main.py` : bloc « Mon activité » (barres par jour ou par mois, calendrier du mois, flèches pour les périodes d'avant, km, sorties, dénivelé, temps) ; mêmes sources que le bilan des Sorties (Bosch si relié, sinon sorties importées). Aucun changement du serveur ni de la base.
- Essais : navigateur au format téléphone avec des données inventées (dont de fausses sorties Bosch) ; tests fichier par fichier. Non essayé sur un vrai téléphone ni avec les vraies données Bosch.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 01/12/2026 — Accueil : heures à côté du compteur (version test)

- Demande de Math : heures totales à côté du compteur kilométrique, plus de cycles de recharge, plus de commentaires sous les trois cadrans.
- `main.py` : apparence seulement.
- Essais : navigateur au format téléphone (390 et 320 px) avec des données inventées, y compris de grands nombres ; tests fichier par fichier. Non essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Accueil sans rappel des km et heures en haut (version test)

- Demande de Math : pas besoin de rappeler le kilométrage et les heures en haut à droite.
- `main.py` : la case en haut à droite est masquée sur l'Accueil seulement (elle reste sur les autres onglets).
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Accueil en tableau de bord (version test)

- Demande de Math : pas plusieurs encarts, un tableau de bord.
- `main.py` : apparence seulement ; un seul cadre : compteur, heures et cycles, trois cadrans (Entretien, Vérifications, Batterie santé), puis dernière sortie, dernier entretien et nouveautés (masquées s'il n'y en a pas).
- Essais : navigateur au format téléphone (390 px sombre, 320 px clair) avec des données inventées ; tests fichier par fichier. Non essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Accueil : jauges Entretien et Vérifications (version test)

- Demande de Math : les vérifications à côté, en synthèse comme les cadrans de processeur d'un ordinateur.
- `main.py` : deux jauges rondes côte à côte (nombre en retard au centre, arc rouge / orange sur le total) ; toucher une jauge ouvre Entretien dans le bon mode.
- Essais : navigateur au format téléphone (390 et 320 px) avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Accueil : seulement le nombre à faire (version test)

- Demande de Math : « À faire maintenant » n'affiche plus la liste, juste le nombre en rouge.
- `main.py` : nombre en retard en rouge (en orange s'il n'y a que du « bientôt ») ; le toucher ouvre Entretien.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Accueil plus visuel (version test)

- Demande de Math : un accueil plus agréable à l'œil, avec un compteur pour le kilométrage total, au design de l'appli.
- `main.py` : apparence seulement ; compteur à rouleaux animés, tuiles (heures, batterie en anneau, cycles, dernière sortie), jauges sur les pièces à faire.
- Essais : navigateur au format téléphone (390 et 320 px, thèmes sombre et clair) avec des données inventées ; tests fichier par fichier. Non essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Onglet « Accueil » (version test)

- Demande de Math (liste validée par « Oui ») : un accueil qui résume les autres onglets pour le vélo choisi : à faire maintenant, mon vélo (km, heures, batterie), dernière sortie et mois, dernier entretien, nouveautés.
- `main.py` : onglet et page `accueil`, affichée par défaut à l'ouverture ; aucun changement du serveur ni de la base.
- Le niveau de charge actuel de la batterie n'est pas affiché : l'appli ne le reçoit pas.
- Essais : navigateur au format téléphone avec des données inventées ; tests fichier par fichier. Non essayé sur un vrai téléphone.
- Enregistré sur la branche test. Pas encore déployé, pas envoyé sur `main`.


# Mise à jour — 30/11/2026 — Statistiques d'usure dans Paramètres envoyées sur `main`

- « Envoie » de Math le 30/11/2026 : `main.py` identique à la version test (commit 57e9fdd), appliqué sur `main` (déploiement automatique).
- Essais avant envoi : tests fichier par fichier réussis ; syntaxe JavaScript et ouverture de la page sans erreur dans un navigateur de test. Pas de nouvel essai sur téléphone par Claude.


# Mise à jour — 29/11/2026 — Statistiques d'usure dans Paramètres (version test)

- Demande de Math : la rubrique « Statistiques d'usure » va dans Paramètres, avec les réglages de l'usure.
- `main.py` : contenu déplacé de Mon compte vers Paramètres, **tout en haut dans** la rubrique « Réglages de l'usure » (précision de Math après un premier essai en rubrique séparée ; fonctionnement inchangé).
- Essais : affichage, interrupteur et conservation du choix dans un navigateur simulant un téléphone ; tests fichier par fichier.
- Enregistré sur la branche test. Pas encore envoyé sur `main`.


# Mise à jour — 29/11/2026 — Bouton « Relier » seulement sur les vélos Bosch (version test)

- Accord de Math : le bouton « Relier » n'apparaît que sur un vélo électrique dont le moteur est un Bosch ou n'est pas précisé.
- Essais : navigateur simulant un téléphone, réponses Bosch simulées (électrique sans moteur précisé, sans moteur, Shimano).
- Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 29/11/2026 — Liaison Bosch selon le vélo affiché (version test)

- Demande de Math : la liaison Bosch doit correspondre au vélo choisi sous le logo. Liaison automatique écartée (elle remplacerait le kilométrage du vélo affiché) ; accord de Math pour une liaison avec confirmation, en version test.
- `main.py` : dans la carte Bosch et la fenêtre Bosch, état de la liaison pour le vélo affiché + bouton « Relier (plutôt) à ce vélo : nom » avec confirmation ; deuxième liste de vélos supprimée ; gros bouton logo remplacé par « Gérer mon vélo Bosch » ; « Copier le détail brut » retiré.
- Essais : navigateur simulant un téléphone, avec des réponses Bosch simulées (aucun appel réel à Bosch).
- Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 29/11/2026 — Mon compte : changer la photo en touchant la photo (version test)

- Demande de Math : le changement de photo de profil se fait en appuyant sur la photo.
- `main.py` : la photo ronde est devenue un bouton (petit appareil photo en repère) ; bouton « Changer la photo » retiré ; « Retirer la photo » gardé dans « Mon profil » ; message affiché sous la photo.
- Essais : choix d'une image, enregistrement et retrait dans un navigateur simulant un téléphone ; tests fichier par fichier.
- Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 29/11/2026 — « Quoi de neuf » : notifications (version test)

- Accord de Math : annonce des notifications dans la fenêtre « Quoi de neuf » (remplace l'annonce des statistiques d'usure).
- « Deploie et envoie » de Math le 29/11/2026 : version test et `main`.


# Mise à jour — 29/11/2026 — proposer d'installer Maillons (version test)

- Demande de Math : proposer aux personnes d'installer Maillons comme une application (il ne connaît pas iOS).
- `main.py` : carte en bas d'écran après connexion, sur téléphone et si Maillons n'est pas installée. Android : bouton « Installer » quand le navigateur le permet, sinon les étapes ; iPhone : les étapes Safari (d'après l'assistance Apple). « Plus tard » : pas redemandé avant 7 jours. Bouton pour la revoir dans Paramètres → Notifications.
- Essais : navigateur simulant Android, iPhone, ordinateur et appli installée ; validé par Math sur Android. **Non essayé sur un vrai iPhone.**
- Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 29/11/2026 — Interrupteur Bosch et notifications (version test)

Demande de Math : un interrupteur (à droite) pour la connexion Bosch et pour des notifications sur le téléphone.

- Bosch : logo + interrupteur ; confirmation avant de déconnecter. Le lien « Déconnecter Bosch » est retiré.
- Paramètres : rubrique « Notifications » (interrupteur par téléphone). L'administrateur y écrit un message et l'envoie à tous les abonnés (confirmation demandée).
- Se déconnecter du compte désabonne le téléphone.
- Serveur : tables `notifications_cle` (clé d'envoi créée toute seule, rien à régler sur Render) et `abonnements_notif` ; routes `/api/notifications/...` ; service worker : `push` et `notificationclick`.
- Fichiers touchés : `main.py`, `requirements.txt` (ajout de `pywebpush`), `tests/test_notifications.py` (nouveau).
- Essais : tests fichier par fichier réussis ; interrupteurs essayés dans un navigateur avec abonnement simulé ; affichage d'une notification vérifié dans Chromium. Vrai envoi essayé par Math le 29/11/2026 sur Android, avec Maillons installée comme application : reçu. Dans le navigateur simple, l'interrupteur n'a pas marché chez lui (cause non identifiée). iPhone non essayé.

Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — Paramètres et interrupteur (version test)

- Demande de Math : croix à la place de la flèche dans Paramètres, bloc de titre « Paramètres » supprimé, interrupteur à droite pour le partage des statistiques d'usure.
- Interrupteurs Bosch et notifications : voir l’entrée du 29/11 ; déconnexion du compte laissée en bouton (conseil).
- Déployé sur la version test, puis « Envoie » de Math le 29/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — croix pour fermer « Mon compte » (version test)

- Demande de Math : une croix à la place de la flèche retour en haut de « Mon compte » (même action).
- Déployé sur la version test, puis « Envoie » de Math le 28/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — rubriques repliables dans « Mon compte » (version test)

- Demande de Math : une flèche vers le bas pour déployer chaque rubrique, sauf la connexion Bosch.
- `main.py` : « Mon profil », « Mot de passe », « Statistiques d'usure » et « Personnes » repliés au départ (même système que les Paramètres) ; « Connexions » reste ouverte. Mot de passe provisoire : rubrique ouverte d'office.
- Déployé sur la version test, puis « Envoie » de Math le 28/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — Strava retiré de « Connexions » (version test)

- Demande de Math : « Enlevez Strava sans intérêt ». Bloc Strava retiré de la section « Connexions » ; l'import d'archive Strava de l'onglet Sorties est conservé. Pas de connexion directe à prévoir.
- Déployé sur la version test, puis « Envoie » de Math le 28/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — section « Connexions » (version test)

- Demande de Math : section dans Mon compte avec de beaux boutons Bosch et Strava, logos fournis par lui, et « Comment faire ». Des photos pour la section sont encore à recevoir.
- `main.py` : section « Connexions » (bloc Bosch déplacé, mêmes identifiants ; logos intégrés en images dans la page ; bouton Strava = import d'archive existant, pas de connexion directe à Strava).
- Strava en direct : non fait (abonnement Strava exigé pour une application API). Script de 19 h sur le PC de Math : hors dépôt, demandé à voir.
- Déployé sur la version test, puis « Envoie » de Math le 28/11/2026 : appliqué sur `main` (déploiement automatique).


# Mise à jour — 28/11/2026 — annonce « Statistiques d'usure » (version test)

- Demande de Math (« Ajoute ») : nouvelle annonce « Quoi de neuf » (`id` 2026-11-28), qui remplace la précédente.
- Enregistré sur la branche test. Pas déployé, pas envoyé sur `main`.


# Mise à jour — 28/11/2026 — statistiques d'usure (version test)

- Choix de Math : pas de liste ni d'anonymat ; les remplacements servent à affiner les seuils. Option A : l'appli propose, l'administrateur valide.
- `main.py` : colonne `personnes.partage_stats` (accord, décoché au départ) ; bloc « Statistiques d'usure » dans Mon compte ; conseil à partir de 3 remplacements et 10 % d'écart, par sorte de pièce et type de vélo, en km d'usure (médiane). Calcul du surplus d'usure mis en commun avec `/api/etat`.
- Limites : les coefficients ne sont pas ajustés ; un vélo ajouté après « Appliquer » reçoit encore la durée d'origine.
- `tests/test_stats_usure.py` ajouté. Enregistré sur la branche test. Pas déployé, pas envoyé sur `main`.


# Mise à jour — 28/11/2026 — usure des galets et puissance habituelle (version test)

- Math trouvait l'usure des galets trop forte, puis a demandé de corriger l'ensemble.
- `main.py` : les galets forment leur propre famille (kilomètres, terrain, pluie ; plus d'effort, cadence ni montées). Puissance habituelle : réglage à 100 = moyenne des sorties du vélo ; autre valeur = respectée.
- `tests/test_usure_effort.py` : deux cas ajoutés, valeur 101 là où le test voulait une référence fixe.
- Enregistré sur la branche test. Pas déployé, pas envoyé sur `main`.


# Mise à jour — 27/11/2026 — fenêtre « Quoi de neuf » (version test)

- Demande de Math : informer des nouveautés par une fenêtre dans l'appli ; vraies notifications téléphone : plus tard, pour les choses importantes. Le partage anonyme attend.
- `main.py` seul : fenêtre affichée une fois par appareil après connexion. Pour une nouvelle annonce : changer `id` et `points` dans `NOUVEAUTES`.
- Vérifié en local (navigateur format téléphone) : affichage, fermeture, pas de retour, retour avec un nouvel `id`. Tests lancés fichier par fichier : réussis (lancés ensemble avant cette modification : 3 échecs, cause non cherchée).
- Enregistré sur la branche test. Pas déployé, pas envoyé sur `main`.


# Mise à jour — 15/11/2026 — survol 3D simplifié, bibliothèque fiable, caméra fluide, fusion sur main

Travail validé par Math sur le service de test puis sur la vraie version (« ça marche très bien »).

## Accueil Maillons : plus de relief entre les cadrans (version test)
- Entretien et Vérifications projettent une ombre portée sur le cadran Batterie, qui est assombri pour paraître en retrait. Apparence seulement.

## Accueil : cadran Batterie = niveau restant seulement, échelle réduite (version test)
- Le cadran Batterie n'affiche plus la santé : il n'apparaît que si le niveau restant est connu. Son arc passe de 220 à 150 degrés pour que le 0 % et le 100 % restent visibles à côté des deux autres cadrans. Valable pour tous les thèmes pour la donnée ; l'échelle réduite ne concerne que le thème Maillons.

## Accueil Maillons : noms écrits en arc dans les cadrans (version test)
- Entretien, Vérifications et Batterie portent leur nom en arc de cercle à l'intérieur du cadran, le long des graduations (texte SVG courbe, taille adaptée à la longueur). Les étiquettes sous les cadrans disparaissent dans ce thème. Cadrans un peu plus grands (28). Apparence seulement.

## Accueil Maillons : cadrans serrés, batterie en arc large qui épouse les deux autres (version test)
- Entretien et Vérifications resserrés ; la Batterie est un grand cadran (arc de 220 degrés) glissé derrière eux, visible à gauche. Le nom Entretien passe au-dessus de son cadran. Apparence seulement, thème Maillons.

## Accueil Maillons : demi-cadran Batterie façon photo (version test)
- Entretien et Vérifications en deux cadrans ronds l'un sous l'autre ; la Batterie en demi-cadran vertical (arc à gauche, plein en haut) glissé derrière eux, à leur gauche ; compteur km (plus petit) et heures à droite. Propre au thème Maillons, apparence seulement.

## Accueil Maillons : cadrans à gauche, compteurs à droite (version test)
- Dans la face de montre : Entretien en haut, Batterie en demi-cadran au milieu, Vérifications en bas (colonne de gauche) ; compteur km (un peu plus petit) et heures à droite. Le demi-cadran Batterie est propre au thème Maillons ; les autres thèmes gardent leur disposition. Apparence seulement.

## Accueil : le cadran Batterie montre le niveau restant (version test)
- Si le niveau restant estimé est connu (repère donné dans les Réglages), le cadran Batterie de l'Accueil affiche ce % avec « RESTANTE » (rouge sous 20 %, orange sous 40 %, vert au-dessus). Sinon il garde la santé de la batterie. Aucune donnée modifiée.

## Accueil Maillons : heures dans une fenêtre assortie au compteur km (version test)
- Les heures roulées ne sont plus un chrono rond : même fenêtre acier à chiffres lumineux que le compteur km, avec l'étiquette HEURES dessous. Seul le thème Maillons est touché ; aucune donnée ni fonction modifiée.

## Diagnostic de départ (journaux Render du service de test)
- OpenStreetMap (Overpass) ne répondait jamais depuis Render : `overpass-api.de` injoignable (réseau), `kumi.systems` et `private.coffee` en dépassement du délai de 4 s. Chaque sortie perdait environ 43 s pour rien.
- IGN trouvait des dizaines de noms par sortie, mais presque tous étaient des « lieux-dits habités » classés `lieu_dit`, genre jamais affiché : la plupart des sorties avaient 0 nom affichable.
- Plusieurs chemins de recherche se concurrençaient (serveur, recherche IGN du navigateur jusqu'à 72 requêtes à chaque ouverture, recherche Overpass du navigateur, bouton « Relancer les noms », cache navigateur).

## Ce qui a été fait (main.py seul)
1. **L'écran ne lit que la bibliothèque** (`/api/sorties/{id}/lieux/bibliotheque`). Suppression des recherches IGN et OSM du navigateur, du cache `localStorage` et de la fusion de listes. Si le serveur n'a pas fini (`/lieux/etat` ≠ `termine`), l'écran relance la préparation puis relit toutes les 5 s (12 fois au plus).
2. **Serveur** : les lieux-dits habités IGN (géocodage, zones d'habitation, toponymie) sont classés `hameau` (donc affichés) ; les lieux-dits non habités dont la nature est col, sommet, pic, montagne, colline, butte ou puy sont classés `col` / `sommet`. Rayon d'affichage de 500 m pour ville, village, col et sommet, 200 m pour le reste (serveur et écran).
3. **Bibliothèque** : un classement ne peut plus être dégradé (le meilleur rang est conservé) ; requête SQL qualifiée (plus de « genre is ambiguous »). `classification_version` passe à 4 : toutes les sorties sont recalculées une fois au démarrage.
4. **OpenStreetMap** : délai Overpass de 15 s (au lieu de 4 s), serveur `overpass.openstreetmap.fr` ajouté en premier, requête allégée (`out center tags`, sans `geom`). Si aucun serveur ne répond au premier tronçon, la recherche OSM s'arrête (plus de 43 s perdues). Statut `termine` après 2 essais au lieu de 4. Résultat : le Puech du Cayla et son altitude apparaissent.
5. **Fluidité** (survol 3D, vérifiée sur téléphone) : caméra et noms à 60 images par seconde (seuil de cadence corrigé, ligne parcourue environ 3 fois/s, repères environ 10 fois/s, cadrage environ 5 fois/s) ; calcul d'anti-chevauchement des noms limité à 4 fois/s pendant la lecture ; un nom n'est posé sur la carte que pendant sa fenêtre (200 m avant, 100 m après) puis retiré ; noms sans ombre floue (classe `v3d-nom-lieu`, `will-change: transform`).
6. **Nettoyage** : bandeau « Recherche des noms de lieux… » et ancien style `.v3d-lieu` retirés. Lecture des noms au format `['Nom']` réécrite sans backslash dans le JavaScript (c'était contraire à la règle et à l'origine de l'avertissement `SyntaxWarning` au démarrage).
- Règle d'affichage conservée : nom visible 200 m avant son point, caché 100 m après, comme les panneaux de pente ; texte blanc à contour sombre comme Vmax ; la bibliothèque reste la seule source de l'écran.
- Les rivières et ruisseaux ne sont plus dans la version actuelle : Math a dit qu'ils ne sont pas obligatoires.
- Colonne ajoutée par `init_db()` : `recherche_lieux_gpx.classification_version` (ajout simple, rien n'est supprimé).

## Commits
- Branche de test `reprise/2026-11-13-maillons-complet-test` : `3fceea4`, `4c43fc6`, `bacfa6d`, `29266e6`, `67dfbd6`, `cad3ff8`, `26fa24d`, `7f40667`, `db914c4`, `f0bb476`.
- `main` : `60a9f48` (main.py seul, repris de la branche de test).
- Service de test `maillons-test-2026` : déploiement manuel ; vraie version `VTT-entretien` : déploiement automatique à chaque enregistrement sur `main`.

## Reste à faire / idées
- Les noms sursautent encore un peu : ce sont des étiquettes HTML posées sur la carte, dont la position suit le relief avec un léger décalage. Piste (option 2, à faire sur la branche de test) : couche de symboles native MapLibre (`symbol` avec `text-halo`), filtre mis à jour pour la règle 200 m / 100 m. Point à régler d'abord : la police (`glyphs`) vient d'un serveur externe, il faut une solution fiable.
- Overpass : `overpass-api.de` reste injoignable depuis Render ; surveiller les journaux `[Maillons lieux]` (`osm_reponses_ok`).
- `densifier_m()` est une fonction serveur orpheline (non utilisée), laissée en place.

---

# Mise à jour — 14/11/2026 — correction de la connexion Neon pendant la recherche des lieux

- Diagnostic confirmé dans le code et les journaux Render : `preparer_lieux_sortie()` ouvrait une connexion PostgreSQL Neon, puis la gardait ouverte pendant les nombreux appels réseau IGN, WFS et OpenStreetMap. Pendant ces attentes, Neon / le réseau pouvait fermer la connexion SSL. Le bloc d'erreur réutilisait ensuite le même curseur et la même connexion morte pour tenter d'enregistrer le statut, ce qui provoquait une deuxième erreur.
- Correction dans `main.py` sur la branche existante `reprise/2026-11-13-maillons-complet-test` :
  1. lecture de la trace et passage à `en_cours` dans une connexion courte, fermée avant le premier appel réseau ;
  2. aucune connexion PostgreSQL conservée pendant les appels IGN / WFS / OSM ;
  3. ouverture d'une nouvelle connexion après les recherches pour enregistrer les noms IGN/OSM, relire la bibliothèque et sauvegarder le résultat ;
  4. en cas d'erreur, fermeture de la connexion fautive et tentative d'enregistrer l'erreur avec une nouvelle connexion ;
  5. verrou par sortie pour empêcher le traitement de démarrage et une relance manuelle de lancer deux recherches concurrentes sur la même sortie.
- Le cas d'une trace vide ou invalide ouvre également une connexion courte pour enregistrer un état final.
- Commits applicatifs : `94accd7ba25debcc99ed0ba11ec7a80afc5be584` et `14b658d397ea796956f396effd1e46b88255e31d`.
- Seul `main.py` a été modifié côté application ; les couches IGN, la logique des catégories, les rayons, la bibliothèque, les filtres et le survol 3D ne sont pas modifiés par ce correctif.
- Vérifications de cohérence du correctif effectuées avant écriture : fermeture avant réseau, absence d'écriture DB pendant le réseau, reconnexion avant sauvegarde, gestion d'erreur avec nouvelle connexion et verrou anti-doublon. Les tests complets GitHub Actions restent à confirmer.
- Aucun déploiement Render, aucune fusion, aucun changement sur `main`, aucune opération sur Neon et aucune modification de données de production.
- La branche de test est en avance de 80 commits et en retard de 3 commits sur `main` ; le diff actuel entre les branches concerne `.github/workflows/maillons-check.yml`, `RELAIS_MAILLONS.md` et `main.py`. Vérifier le résultat de la demande de fusion et les éventuels conflits avant toute fusion.

---

# Mise à jour — 14/11/2026 — correction des couches IGN et réduction du temps de recherche

- Le test après le déploiement précédent a montré que le résultat restait vide. La cause structurelle des appels WFS était confirmée : les deux couches interrogées étaient des lieux-dits non habités, alors que l'affichage doit surtout récupérer les zones d'habitation et les cours d'eau. De plus, le géocodage inverse envoyait une limite de 50 résultats ; elle est ramenée à 20 et le corps d'une erreur HTTP IGN est désormais conservé dans les logs.
- Les couches WFS sont maintenant `BDTOPO_V3:zone_d_habitation`, `BDTOPO_V3:cours_d_eau` et `BDTOPO_V3:lieu_dit_non_habite`. Le traitement accepte les polygones d'habitation (point représentatif calculé à partir de leur contour) et les lignes de cours d'eau (point le plus proche du parcours). La recherche WFS garde une marge de 500 m pour les zones d'habitation.
- OpenStreetMap : une requête par tronçon récupère désormais à la fois les lieux et les rivières, au lieu de deux requêtes. Délai réseau par serveur ramené à 6 secondes et trois serveurs essayés. La requête utilise une sortie Overpass valide `out tags geom`.
- Aucun changement aux filtres d'affichage, à la bibliothèque, aux coordonnées de la trace, aux couches satellite/plan ou au survol 3D. Les lieux-dits non habités restent conservés dans la bibliothèque mais ne sont pas affichés.
- Commits applicatifs sur la branche existante : `7ba7d61b44d3d95eabfe563201fa5716c37fa18e` puis `55553b963be74421dbef5307626c1adcb4545d42`. Aucun nouveau branchement, aucun changement sur `main`, aucune fusion, aucune opération Neon.
- À faire : contrôle syntaxique/build Render, puis déploiement Render test uniquement. Les réponses réelles IGN/OSM doivent être confirmées dans les logs après le déploiement.

---

# Mise à jour — 14/11/2026 — correction IGN / OpenStreetMap après diagnostic Render

- Diagnostic réel sur la sortie 17 : géocodage IGN reverse en erreur HTTP 400 ; WFS a renvoyé 29 objets dont 2 lieux-dits non habités à moins de 200 m, mais ils sont correctement exclus de l'affichage ; OpenStreetMap n'a obtenu aucune réponse exploitable sur les 5 tronçons.
- Dans `main.py`, les requêtes IGN reverse n'envoient plus `type=locality` ni des catégories POI codées en dur. Elles interrogent séparément les index documentés `address` et `poi`, puis classent les propriétés reçues. Cela évite le paramètre reverse qui provoquait les HTTP 400 et les filtres POI trop restrictifs.
- La recherche Overpass essaie désormais aussi le miroir `maps.mail.ru`, réduit le délai individuel à 12 secondes et conserve les erreurs des serveurs dans le diagnostic `osm_erreurs`. Une réponse valide avec zéro élément reste distincte d'une panne.
- Aucun changement aux rayons confirmés (500 m villes/villages ; 200 m autres catégories), à la bibliothèque, à l'ordre de priorité, aux filtres, aux coordonnées ou au survol 3D.
- Branche existante uniquement : `reprise/2026-11-13-maillons-complet-test`. Aucun changement sur `main`, aucune fusion, aucune opération Neon, aucun nouveau branchement.
- Commit applicatif : `d574c0cc680d20f7cadc9f04904b0dec4b81747d`.
- À vérifier : contrôles syntaxiques et workflow GitHub Actions ; puis déploiement Render test uniquement. Les appels réels aux services externes devront être confirmés dans les logs après une relance manuelle sur la sortie 17.
- Documentation officielle consultée : guide Géoplateforme géocodage et documentation Overpass QL ; les appels IGN utilisent désormais les index `address` et `poi` sans filtre reverse non documenté.

---

# Mise à jour — 14/11/2026 — correction du classement des noms IGN

- Branche existante conservée : `reprise/2026-11-13-maillons-complet-test`. Aucun nouveau branchement.
- Dans `main.py`, les requêtes de géocodage inverse IGN sont maintenant séparées par index : BAN (`address`), POI d'habitation (`zone d'habitation`), hydrographie (`hydrographie`) et relief (`élément topographique ou forestier`). Le filtre de catégorie ne peut donc plus réduire la recherche BAN.
- Le classement des réponses IGN reconnaît maintenant les sous-catégories réelles « lieu-dit habité », « cours d'eau », « col », « sommet » et « pic ». Avant ce correctif, plusieurs de ces réponses étaient classées génériquement en `lieu`, puis éliminées du survol.
- Les erreurs des appels IGN ne sont plus totalement silencieuses : les trois premiers messages d'erreur sont écrits dans les logs Render pour faciliter le diagnostic.
- Les règles confirmées avec Math restent inchangées : 500 m pour villes/villages ; 200 m pour hameaux, rivières, cols et sommets. Priorité bibliothèque, puis CARTO, IGN, OSM. Aucun effacement de bibliothèque.
- Les lieux-dits non habités restent conservés en bibliothèque mais ne sont pas ajoutés à l'affichage, conformément aux catégories demandées.
- Documentation consultée : guide officiel Géoplateforme du géocodage (GetCapabilities et index address/POI) et liste de catégories BD TOPO. Les noms exacts des couches WFS BDTOPO restent à confirmer par GetCapabilities ; aucune modification hasardeuse de ces identifiants n'a été faite.
- Contrôles réseau réels sur Caussenus et rendu navigateur non encore effectués. Le workflow GitHub Actions doit être vérifié après ce commit.
- Aucun déploiement Render, aucune modification de `main`, aucune opération Neon.

---

# Mise à jour — 14/11/2026 — fiabilisation des noms géographiques du survol 3D (Claude, à vérifier en ligne)

- Base : commit `c80eac7` (classement IGN et habitations isolées, ajoutés par ailleurs le matin même) conservé tel quel. Un seul fichier applicatif modifié : `main.py`, sur la branche existante `reprise/2026-11-13-maillons-complet-test`.
- Causes corrigées :
  1. **Rivières** : OpenStreetMap donnait le centre de la rivière entière (hors des 200 m). La recherche serveur récupère maintenant la géométrie de la rivière et pose le nom au point de la rivière le plus proche du parcours.
  2. **Bibliothèque non prioritaire** : la recherche complète remplaçait la liste de la bibliothèque. Les deux listes sont maintenant fusionnées (la bibliothèque passe en premier, jamais écrasée par une liste vide).
  3. **Réponse Overpass vide ou « délai dépassé » prise pour un succès** : la sortie était marquée « terminée » avec zéro nom et jamais relancée. Désormais, une réponse incomplète laisse la sortie « en_attente » (4 essais au plus) et les noms déjà trouvés restent utilisables.
  4. **Distance au parcours** : mesurée au segment le plus proche (la trace stockée est allégée à 400 points), au lieu du sommet le plus proche.
  5. **Rayon** : 500 m pour les villes et villages (décision de Math), 200 m pour hameaux, rivières, cols et sommets.
- Serveur : recherche OpenStreetMap plus légère (uniquement villes, villages, hameaux, habitations isolées, sommets, cols, rivières), découpée en tronçons autour du tracé. Les lieux déjà présents dans la bibliothèque ne sont pas supprimés. `natural=ridge` n'est plus recherché (lignes trop longues).
- Écran : texte des noms protégé (&, <, >), noms cachés derrière une crête moins estompés (75 %), un petit compte-rendu de 8 secondes indique le nombre de noms et leur origine (bibliothèque / OpenStreetMap / IGN). Le backslash `col\\b` de la recherche IGN du navigateur a été supprimé (règle : pas de backslash dans le JavaScript).
- Non modifié : la recherche directe IGN/OSM du navigateur reste en secours ; son OSM place toujours les rivières au centre de leur tracé (les vraies rivières viennent du serveur). Filtres, lecture 3D, couches satellite/plan, `main`, base Neon : inchangés. Aucun déploiement.
- Tests faits (sans réseau) : syntaxe Python, syntaxe des deux scripts JavaScript, 17 contrôles des fonctions serveur sur des cas fabriqués (rayons, rivière qui croise le parcours, réponse Overpass « délai dépassé »), 5 contrôles des fonctions JavaScript. **Non testé** : réponses réelles d'Overpass/IGN, rendu dans un vrai navigateur, tests GitHub Actions (à regarder après le push). Ne pas déployer sans accord explicite de Math.

---

# Mise à jour — 14/11/2026 — correction de l'affichage des noms géographiques (à vérifier)

- Retour utilisateur : après le déploiement précédent, aucun nom n'est visible sur le satellite.
- Inspection du JavaScript dans `main.py` : deux causes certaines ont été identifiées :
  1. les marqueurs de lieux étaient placés avec `pointA(l.d)`, donc projetés sur le tracé au lieu de conserver leurs coordonnées géographiques originales `l.coord` ;
  2. `majVisibiliteReperesV3d()` masquait tous les noms sauf un seul, pendant une courte fenêtre au passage du cycliste. À l'arrêt ou au début de la lecture, la plupart des noms étaient donc invisibles.
- Correction ciblée dans `main.py` :
  - les marqueurs utilisent maintenant `setLngLat(l.coord)`, sans déplacer les coordonnées ;
  - tous les noms géographiques retenus restent visibles sur la carte tant que le bouton « Repères » est activé, indépendamment de la position de lecture ;
  - le bouton « Repères » continue de masquer/afficher l'ensemble des repères ;
  - les repères de pente et Vmax gardent leur comportement existant.
- Fichier applicatif modifié : `main.py` uniquement pour ce correctif. Pas de changement aux filtres, à la recherche, à la bibliothèque, aux catégories autorisées, au rayon de 200 m, aux couches satellite/plan ou aux fonctions de lecture 3D.
- Commit applicatif : `30cdcac8465ac7179a7db26ca38b9a8cdde458d5`, branche existante `reprise/2026-11-13-maillons-complet-test`.
- Aucun nouveau branchement, aucun changement de `main`, aucune fusion, aucune opération Neon et aucun déploiement Render effectué pour ce correctif.
- À faire : vérifier le workflow GitHub Actions et les contrôles JavaScript. Demander l'accord explicite de Math avant tout nouveau déploiement de test. Le rendu visuel réel reste à confirmer par Math dans son navigateur.

---

# Mise à jour — 14/11/2026 — noms blancs sur le satellite

- Retour utilisateur : rendre les noms des lieux blancs comme l'étiquette Vmax.
- Dans `main.py`, le plan raster n'est plus superposé en mode satellite (opacité 0, transition 500 ms). Les repères de lieux utilisent déjà le même générateur de marqueur que Vmax : texte blanc avec contour sombre pour rester lisible.
- En mode Plan, le fond normal reste affiché à 100 %. Aucun changement aux recherches, à la bibliothèque, aux filtres ou à la lecture 3D.
- Commit applicatif : `31f0ed3c54e8d6f72482dee1c0d63bf9047177e6`, branche existante `reprise/2026-11-13-maillons-complet-test`.
- Aucun déploiement Render déclenché. Production et branche `main` inchangées.

---

# Mise à jour — 14/11/2026 — superposition du plan sur le satellite

- Retour utilisateur : la recherche des noms ne fonctionne toujours pas ; la carte non satellite affiche déjà les noms utiles. Nouvelle piste choisie : superposer le fond plan sur l'imagerie satellite avec transparence.
- Dans `main.py`, les deux cartes concernées (fiche sortie et survol 3D) gardent désormais les deux couches visibles : le plan OSM est à 32 % d'opacité sur le satellite, et passe à 100 % en mode Plan.
- Transition d'opacité configurée sur 500 ms. Aucun changement à la bibliothèque géographique, aux recherches IGN/OSM, aux filtres, à la lecture 3D ou aux autres fichiers applicatifs.
- Commit : `93e4f26f6dac27aec416ff7185573d552ad90e7d`, branche existante `reprise/2026-11-13-maillons-complet-test`.
- Aucun déploiement Render déclenché. Aucun changement sur `main`, aucune fusion, aucune opération Neon.
- À faire : contrôler le workflow / la syntaxe puis demander l'accord explicite de Math avant de déployer sur le service Render de test.

---

# Tâche en cours — 14/11/2026 — corriger l'affichage des repères à 200 m

- Retour après le dernier déploiement de test : aucun nom ne s'affiche. Le besoin est maintenant strict : afficher uniquement les noms situés sur le parcours ou à 200 m maximum.
- Catégories à conserver à l'affichage : villes, villages, hameaux, rivières, cols et sommets / points hauts.
- Les noms plus éloignés et les autres catégories restent conservés dans la bibliothèque géographique ; ils ne sont simplement pas présentés pendant le survol.
- Correction ciblée dans `main.py`, sur la branche existante `reprise/2026-11-13-maillons-complet-test` : rayon d'affichage navigateur fixé à 200 m ; filtre serveur limité à 200 m ; cols et sommets réintégrés dans les filtres navigateur et serveur ; requête OSM navigateur complétée pour récupérer cols et sommets ; cache navigateur renouvelé de v4 à v5.
- Commit applicatif : `c199699dc4954757319167527dd59064631b2cbd`.
- Fichiers modifiés : `main.py` et ce relais uniquement. Aucun nouveau branchement, aucun changement de `main`, aucune opération Neon, aucun déploiement Render à ce stade.
- Vérifier le workflow GitHub Actions et la syntaxe avant de demander l'autorisation pour un nouveau déploiement de test.

---

# Tâche en cours — 14/11/2026 — ajouter les cols et points hauts à l'affichage

- Précision de Math : conserver également les cols et les points hauts / sommets dans les repères affichés.
- Catégories d'affichage actuelles : villes, villages, hameaux, rivières, cols et sommets / points hauts.
- Les autres lieux (lieux-dits isolés, forêts, attractions, canaux, ruisseaux, etc.) restent exclus de l'affichage mais leurs données déjà enregistrées dans la bibliothèque ne sont pas supprimées.
- OSM direct (carte navigateur) interroge maintenant aussi `natural=peak|hill|ridge`, `mountain_pass=yes` et `natural=saddle`. Le classement IGN direct comprend les catégories col / mountain pass / saddle et peak / summit / sommet / point haut.
- Le traitement serveur conserve également les cols et sommets issus d'OSM et de la bibliothèque, et le filtre final les autorise.
- Rayon d'accrochage au parcours adapté pour cols et sommets. Cache navigateur renouvelé en version v4 lors de l'étape précédente.
- Branche existante uniquement : `reprise/2026-11-13-maillons-complet-test`. Pas de nouvelle branche, aucun changement de `main`, aucun déploiement Render, aucune modification Neon.
- Commit de cette précision : `6e3302ab136f9e6865fb7c996cdf157214e41aac`. Les contrôles automatisés sont en attente / en cours ; vérifier la dernière exécution avant tout déploiement.
- Ne pas déployer sans nouvel accord explicite.

---

# Tâche en cours — 14/11/2026 — limiter les noms affichés et définir les priorités des sources

- Nouvelle précision de Math : l'affichage doit se limiter aux villes, villages, hameaux et rivières. Les autres lieux-dits, sommets, cols, forêts, attractions, etc. ne doivent plus apparaître pendant le survol.
- Ne pas supprimer les données déjà présentes dans la bibliothèque géographique : conserver les noms enregistrés, mais filtrer ce qui est présenté à l'écran.
- Ordre de priorité demandé : 1) bibliothèque géographique ; 2) noms issus des données géographiques de la carte non satellite (CARTO/OSM) ; 3) géocodage inversé IGN ; 4) OSM complémentaire.
- Précision technique : les tuiles CARTO utilisées par la carte sont des images raster ; leurs inscriptions ne sont pas directement interrogeables comme attributs. Pour cette étape, utiliser les données géographiques OSM qui alimentent la carte comme source complémentaire, sans OCR des images.
- Travail limité à `main.py` et à ce relais sur la branche existante `reprise/2026-11-13-maillons-complet-test`. Aucun nouveau branchement, aucun changement de `main`, aucune fusion, aucune opération Neon.
- Après modification : invalider le cache local de la liste affichée, contrôler les filtres et les priorités avec les tests existants. Ne pas déployer Render sans nouvel accord explicite.

---

# Mise à jour — 14/11/2026 — recherche géographique complémentaire vérifiée

- Le workflow GitHub Actions `43518683346` pour le commit applicatif `157e165dbe972fdca5ce554a5dc2f815807537a3` est terminé avec succès.
- Toutes les étapes du workflow sont passées, y compris syntaxe Python/JavaScript, tests applicatifs et tests navigateur existants.
- Le correctif fusionne les lieux pré-calculés avec les recherches directes OSM/IGN, invalide le cache v2 en passant à v3 et relève la limite à 60.
- Ces tests automatiques ne valident pas encore le nombre réel de lieux-dits retournés par les services IGN/OSM sur un GPX réel.
- Le correctif n'est pas encore déployé sur Render. Ne pas déployer sans accord explicite. Production, branche `main` et base Neon inchangées.

---

# Mise à jour — 13/11/2026 — correction de la recherche complémentaire (vérifications en cours)

- Commit applicatif `157e165dbe972fdca5ce554a5dc2f815807537a3` sur la branche existante.
- `chercherLieuxV3d()` ne s'arrête plus dès que la préparation serveur est terminée : elle fusionne maintenant les lieux préparés avec les recherches directes OpenStreetMap et IGN.
- Cache navigateur invalidé par passage de la clé `v2` à `v3`, pour forcer une nouvelle recherche au prochain chargement de la sortie.
- Limite portée de 18 à 60 lieux dans la préparation serveur et dans la sélection navigateur.
- Les coordonnées des sources ne sont pas déplacées ; la bibliothèque reste conservée et complémentaire.
- Workflow GitHub Actions `43518683346` déclenché sur ce commit ; statut encore `in_progress` au moment de cette note. Aucun résultat final annoncé.
- Aucun déploiement Render, aucune modification de `main`, aucune nouvelle branche, aucune fusion et aucune opération Neon.

---

# Tâche en cours — 13/11/2026 — rétablir la recherche complémentaire des lieux

- Retour utilisateur après déploiement : l'interface semble n'afficher que la bibliothèque et trop peu de lieux-dits.
- Inspection de `main.py` sur la branche de test : `chercherLieuxV3d()` retourne immédiatement les résultats serveur dès que le statut est `termine`, même si la liste est vide ou pauvre ; la recherche directe OSM/IGN du navigateur n'est alors jamais exécutée.
- Le cache navigateur utilise la clé `maillons-v3d-lieux-v2` et peut donc réutiliser les anciennes listes sans relancer les recherches. Le serveur et le navigateur plafonnent également les résultats à 18.
- Correction ciblée prévue sur la branche existante : fusionner les résultats pré-calculés avec les recherches directes OSM/IGN, invalider l'ancien cache par changement de version de clé, augmenter raisonnablement la limite de lieux et conserver les coordonnées sources. Préserver la lecture 3D, les filtres et le fonctionnement de la bibliothèque.
- Aucun changement sur `main`, aucune nouvelle branche, aucune fusion, aucune opération Neon. Déploiement test non autorisé à ce stade ; demander l'accord de Math après vérifications.

---

# Mise à jour — 13/11/2026 — ajout WFS IGN (à vérifier)

- Commit `a505db912908577b06b49e4f0113a71388d0cc27` sur la branche de test existante : ajout d'une recherche WFS directe dans les couches IGN `BDTOPO_V3:lieu_dit_non_habite` et `BDCARTO_V5:lieu_dit_non_habite`, en complément du géocodage inverse IGN déjà présent et d'Overpass.
- Les requêtes sont découpées le long du GPX, avec une emprise de 200 m autour de chaque tronçon ; les objets ponctuels ne sont retenus que si leur coordonnée d'origine est à 200 m ou moins du tracé. Les coordonnées ne sont pas déplacées.
- Les résultats des deux couches WFS sont enregistrés dans la bibliothèque géographique partagée comme sources IGN.
- Les services WFS sont publics ; documentation IGN : `https://data.geopf.fr/wfs/ows`, WFS 2.0.0, limite publiée de 30 requêtes/seconde. Référence couche BD CARTO repérée dans le catalogue IGN : `BDCARTO_V5:lieu_dit_non_habite`.
- **À vérifier** : nom exact de couche WFS BD CARTO dans le service courant, structure des attributs et réponses réelles ; disponibilité réseau depuis Render ; temps de traitement sur un GPX réel. Les erreurs d'une couche sont ignorées pour préserver les sources déjà en place.
- GitHub Actions déclenché par le push ; résultat à contrôler. Aucun déploiement Render déclenché. Aucun changement de `main`, aucune fusion, aucune opération sur Neon.
- Geofabrik : ses PBF régionaux sont des extractions OSM quotidiennes, mais leur téléchargement/traitement à chaque import GPX serait trop lourd pour Render Free ; à évaluer plutôt comme source de préchargement régional. GeoNames reste à évaluer comme complément, pas encore intégré.

---

# Tâche en cours — 13/11/2026 — enrichissement des lieux-dits

- Accord de Math : ajouter des sources complémentaires pour trouver davantage de lieux-dits, en priorité les couches vectorielles IGN BD TOPO et BD CARTO, puis étudier un enrichissement OSM par extractions Geofabrik et GeoNames.
- Travail limité à la branche existante `reprise/2026-11-13-maillons-complet-test`. Ne pas créer de branche, ne pas modifier `main`, ne pas fusionner, ne pas toucher à la base Neon de production.
- Objectif : requêter les objets nommés autour du GPX (cible de proximité 200 m), conserver les coordonnées géographiques originales, dédoublonner et enregistrer dans la bibliothèque géographique existante. Préserver la lecture 3D et les filtres.
- Avant intégration, vérifier les noms techniques et attributs des couches WFS IGN, les limites de requête et les formats de réponse. Geofabrik implique le téléchargement/traitement d'extraits régionaux volumineux : ne pas télécharger un PBF complet dans chaque tâche GPX ni introduire de charge excessive sur Render Free. GeoNames sera évalué comme source complémentaire distincte.
- Aucun déploiement n'est autorisé implicitement par cet accord de développement ; le service Render test reste en déploiement manuel.

---

# Mise à jour — 13/11/2026 — IGN prioritaire, OpenStreetMap en complément

- Commit `070f28eef6634042a9692e6fbe06834bf6a2cf73` : la préparation géographique côté serveur interroge désormais d'abord l'API de géocodage IGN de la Géoplateforme (points d'intérêt BD TOPO), avec des recherches autour de points répartis sur le parcours ; OpenStreetMap/Overpass est ensuite interrogé pour compléter les résultats.
- Les lieux IGN sont enregistrés dans la bibliothèque géographique partagée avec la source `IGN`. Les lieux OpenStreetMap gardent leur source propre. Les noms de la bibliothèque restent réutilisés entre sorties.
- L'API IGN est celle documentée par l'IGN : `https://data.geopf.fr/geocodage/reverse`, index `poi`, zone circulaire autour des points du parcours. L'API est ouverte ; sa documentation indique une limite de 50 requêtes/seconde.
- Modifications sur la seule branche `reprise/2026-11-13-maillons-complet-test`. Aucun changement sur `main`, aucune fusion, aucune opération sur la base Neon de production.
- Vérification à faire : syntaxe et workflow GitHub, puis déploiement Render de test déjà autorisé par Math. Aucun test navigateur ou test réel de résultat IGN encore effectué.
- Render test : service `srv-dbfm8r0ae00c738k4840`, déploiement automatique désactivé ; déclencher uniquement le déploiement manuel de ce service.

---

# Mise à jour — 13/11/2026 — bibliothèque géographique partagée

- Commit `b46163cc21e3de36999123b37100a9f2abd315a0` : réutilisation des noms déjà enregistrés dans la bibliothèque géographique commune, même si Overpass est indisponible.
- La file d'attente persistante, la reprise des tâches interrompues à la prochaine consultation et le chargement prioritaire des noms préparés côté serveur sont dans `main.py`.
- Render `maillons-test-2026` est bien configuré sur la branche `reprise/2026-11-13-maillons-complet-test`, en offre Free, avec déploiement automatique désactivé. Le dernier déploiement actif est toujours l'ancien commit `a0ac5a054f97b0fad84c41a23ea3e9d7816ac5a0` ; les changements ci-dessus ne sont donc pas encore en ligne.
- Aucun résultat de vérification GitHub Actions n'est remonté par l'outil de statut consulté ; ne pas déclarer les tests réussis. Aucun test navigateur réel ni test sur Render n'a été effectué pour cette nouvelle préparation.
- Limite connue avant validation : la préparation serveur utilise actuellement OpenStreetMap ; l'IGN reste disponible dans la recherche navigateur de secours, mais n'est pas encore intégré au traitement serveur anticipé.
- Aucun déploiement, aucune fusion, aucune modification de `main` ou de la base de production.

---
# Mise à jour — 13/11/2026 — préparation géographique automatique (en cours)

- Travail sur la seule branche `reprise/2026-11-13-maillons-complet-test`.
- `main.py` : ajout d'une file persistante en base pour chaque sortie importée ; recherche OpenStreetMap en tâche de fond ; enregistrement des lieux dans une bibliothèque géographique commune ; rattachement des noms au point et à la distance du parcours.
- À la reprise du service Render, les tâches interrompues repassent en attente et repartent lors de la consultation de la sortie. Le traitement ne tourne pas lorsque le service gratuit est endormi.
- La lecture 3D demande d'abord les lieux déjà préparés sur le serveur ; si la préparation n'est pas terminée ou si l'API serveur est indisponible, la recherche habituelle dans le navigateur reste disponible.
- Commits : `33dfebfe0f534952e4871835c4328fea89c0c326` et `e178101477da2dc58136ec83283e472f40a5ca16`.
- La bibliothèque serveur alimente actuellement la recherche OpenStreetMap. L'enrichissement IGN côté serveur et les tests de bout en bout restent à vérifier.
- Aucun changement sur `main`, aucune fusion de PR, aucune modification volontaire des données de production. Aucun déploiement Render déclenché.
- Étape suivante : attendre le résultat du workflow GitHub, corriger toute erreur, puis demander l'accord de Math juste avant le déploiement sur Maillons test.

---
# Mise à jour — 13/11/2026 — noms des lieux affichés au passage (en cours)

- Demande de Math : mémoriser à l'avance les noms de villages, lieux-dits et sommets, puis les afficher brièvement au passage du cycliste, en texte aérien comme les panneaux de pente et Vmax.
- Travail effectué uniquement sur la branche `reprise/2026-11-13-maillons-complet-test`, dans `main.py` :
  - recherche IGN / OpenStreetMap conservée ;
  - noms mémorisés dans le stockage local du navigateur, avec une clé liée à la sortie et à un échantillon de son tracé, pour éviter de refaire la recherche à chaque lecture ;
  - chaque lieu est rattaché au point du GPX le plus proche et seuls les lieux suffisamment proches du tracé sont conservés ;
  - affichage en texte aérien sans étiquette encadrée, uniquement pendant une courte fenêtre au passage, un nom à la fois ;
  - la lecture du survol attend la fin de la préparation des repères.
- Commits `main.py` : `3d0605c76f959522d7545a5cb974d817ed9bd568` puis `519c50f6c3b01b31e3c8166d0ad43685858956cf` (correction du dédoublonnage et du rayon de proximité).
- Tests : à vérifier via GitHub Actions ; aucun test navigateur réel effectué à ce stade.
- Render `maillons-test-2026` vérifié : il suit bien cette branche, mais `autoDeploy=no`. Aucun déploiement déclenché.
- Aucun changement sur `main`, aucune fusion de PR, aucune modification de base Neon ni de données.
- **Tâche en cours** : vérifier le workflow automatique, puis demander l'accord explicite de Math avant de déployer sur Maillons test.

---

# Complément — 13/11/2026 — intégration de la PR #58 dans la branche de test

- La PR #58 est fusionnée dans `main` : suppression des photos supplémentaires depuis le menu de la galerie, sans croix sur les photos.
- Cette évolution est également reportée dans la branche de test complète, avec ses vérifications navigateur mises à jour.
- La branche de test reste basée sur les fonctionnalités de `main` et ajoute le mode Cinéma ainsi que les repères géographiques IGN/OSM.
- Aucun déploiement Render, aucune modification de `main`, aucune fusion de la PR #57.

---

# Mise à jour — 13/11/2026 — branche de test complète (préparation)

- Branche créée depuis le dernier `main` (PR #56 et toutes les évolutions précédentes conservées).
- Mode Cinéma et ajustements GPX réintégrés depuis la PR #57, sans fusionner la PR.
- Recherche géographique IGN + OpenStreetMap réintégrée : villages, lieux-dits, sommets, cols et points de vue.
- Aucune modification de `main`, aucune fusion de PR #57, aucun déploiement Render et aucune opération Neon.
- Étape suivante : vérifier les contrôles automatiques et les fichiers avant de proposer un essai sur Maillons test.

---

# Mise à jour du relais — 31/10/2026 — PR #22 fusionnée (chercher la fiche avec mon IA)

- PR #22 : **fusionnée** avec l'accord explicite de Math le 31/10/2026 (commit de fusion `01f69796edb49316a4b4758d13f45da2679bc872`). Fichiers : `main.py`, `.github/workflows/maillons-check.yml`. Aucun changement serveur ni de données.
- Contenu : panneau « Pas de résultat ? Chercher avec mon IA (Claude, ChatGPT…) » dans le formulaire de fiche d'un vélo. (1) « Copier la demande » : texte prêt (nom du vélo, format JSON attendu, valeurs permises, consigne de ne rien inventer et de donner la source) ; (2) zone « Réponse de l'IA » où coller la réponse ; (3) « Remplir la fiche » : champs + liste de composants via la fonction partagée `afficherResultatFiche` (extraite de `rechercherFicheVelo`). Réponse de l'IA traitée comme non fiable : valeurs reconnues seulement, affichage en texte, liens http/https seulement. Une version = cochée d'office, plusieurs = à choisir. Aucune clé API, aucun frais, aucun compte.
- Explication donnée à Math : aucun compte Google ni profil n'est nécessaire ; l'appli ne se connecte à aucune IA, Math utilise son propre compte Claude/ChatGPT dans leur application.
- Tests : CI de la branche en succès, dont un nouveau test navigateur (« Tester la recherche avec l'IA ») ; le test de la fiche technique relancé après le refactor. Après fusion, Claude a revérifié la syntaxe Python et JavaScript de `main` (le CI ne tourne pas sur `main`).
- Limites : pas testé sur Render, téléphone, ni avec une vraie réponse de Claude/ChatGPT (le texte de la demande pourra demander des ajustements). **Déploiement Render non vérifié.** Aucune opération Neon.
- Étape suivante : Math essaie le parcours (copier la demande, la coller dans son IA, coller la réponse, « Remplir la fiche ») et dit ce qui est à ajuster.

---

# Mise à jour du relais — 31/10/2026 — PR #21 fusionnée (vraie fiche Opticycles) ; projet « chercher avec mon IA »

- Math a enregistré la vraie page Opticycles du Trek Fuel EXe 9.7 2025 depuis son ordinateur (Ctrl+S, HTML) et l'a envoyée. Premier test sur du vrai HTML (jusque-là, pages reconstituées).
- Avant : seuls amortisseur, freins, moteur, batterie ressortaient, fourche mal lue, valeurs parasites (44,0mm, 410,0mm, 69,30°). PR #21 : **fusionnée** avec l'accord explicite de Math le 31/10/2026 (commit de fusion `4f0da060b2bd0c97ac99427b4e0e38b7ba717882`). Lecture des lignes libellé/valeur en `<span>` ; versions par taille séparées (« Taille M : … ») ; mesures et nombres seuls écartés ; mots répétés fusionnés (« TQ TQ ») ; transmission = groupe + vitesses ; libellés mémorisés (0,03 s sur la vraie page, 376 Ko). Test CI sur un extrait de la vraie page (fichiers : `main.py`, `.github/workflows/maillons-check.yml`). CI de la branche en succès.
- Limites : le site Opticycles refuse le serveur Render (403) : l'appli ne peut pas lire cette page directement. La fourche y est écrite « Fox RockShox Rhythm 36 Lyrik Select+ » (données mélangées par le site, non résolu). **Déploiement Render non vérifié.** Aucune opération Neon.
- Idée de Math (19h) : lien avec une IA (Claude/ChatGPT) pour trouver la fiche. Claude a expliqué : pas de connexion au compte d'abonnement ; deux voies (copier-coller gratuit, ou clé API payante à l'usage). **Math choisit la voie gratuite par copier-coller** (31/10/2026 19:56) : bouton qui copie une demande toute faite pour son IA, zone pour coller la réponse JSON, l'appli remplit la fiche (composants « à confirmer »). À faire sur une branche `reprise/…`, fusion seulement avec son accord.

---

# Mise à jour du relais — 31/10/2026 — test de Math après les PR #18 à #20

- Retour de Math (31/10/2026, ~13h13) après son essai sur son appli avec le lien Roulez Jeunesse du Trek Fuel EXe 9.7 : « tout a l'air ok », il doit seulement faire le choix quand plusieurs versions sont proposées ; « c'est pas mal ». Il n'a pas détaillé les composants vus. Déploiement Render non vérifié par Claude (le retour de Math laisse penser qu'il était fait).
- Rien d'ouvert côté code. Idées non demandées, à ne faire que si Math le veut : la recherche par nom du vélo dépend de DuckDuckGo/Bing, qui n'ont rien renvoyé une fois (« Aucune fiche trouvée ») ; le lien collé dans le champ marche.

---

# Mise à jour du relais — 31/10/2026 — PR #20 fusionnée (la fiche suit les composants trouvés)

- Demande de Math (31/10/2026) : la fiche technique des autres vélos ne doit plus rester figée ; il a approuvé le principe (une carte par composant trouvé, rien d'affiché pour l'inconnu).
- PR #20 : **fusionnée** avec l'accord explicite de Math le 31/10/2026. Commit de fusion sur `main` : `8d5eb3f6c5dd9cb409e46d5f808114386969279a`. Fichiers : `main.py`, `.github/workflows/maillons-check.yml`. Aucun changement serveur ni de données.
- Changement : les lignes fixes Freins / Suspension / Pneus / Transmission / Moteur / Batterie (avec « À confirmer ») sont remplacées par `#ficheAutreEquipement` : une carte (`.ftv-item`) par composant de `fiche_composants`, triées (fonction `afficherEquipementFiche`), avec « Validé par toi » ou « À confirmer » et le site source. Les anciens réglages du vélo (freins, suspension, tubeless, transmission, moteur, batterie) s'affichent encore s'ils sont connus et non couverts par un composant. Vélo sans rien : message invitant à « Modifier cette fiche ». Fiche du CUBE inchangée. Les ids `ficheAutreFreins`, `ficheAutreMoteur(Ligne)`, `ficheAutreBatterie(Ligne)`, `ficheComposantsTechniques`, etc. n'existent plus.
- Tests : CI de la branche en succès (commit `1200f08`) ; un 1er essai (`f1f0a5c`) avait échoué à cause du test navigateur adapté (lecture du texte d'une fiche fermée), corrigé et rejoué en local puis sur GitHub. Le test navigateur n'a pas été relancé sur `main` après la fusion (le CI ne tourne pas sur `main`).
- Limites : rendu vérifié dans un navigateur de test (capture) ; Render et téléphone non testés. **Déploiement Render non vérifié : ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon.
- Étape suivante : Math refait la recherche du Trek Fuel EXe 9.7 avec le lien Roulez Jeunesse, enregistre le vélo, ouvre sa fiche et dit si le rendu lui convient (et si la fourche Fox Rhythm 36 ressort bien).

---

# Mise à jour du relais — 31/10/2026 — PR #18 et #19 fusionnées

- Retour de Math sur la vraie fiche Roulez Jeunesse (après PR #17) : moteur TQ HPR50, batterie 360 Wh, freins, pneus, amortisseur trouvés ; mais cadre « ✅ » et « S,M,L,XL », fourche « ✅ », roues en doublon des pneus.
- PR #18 : **fusionnée** avec l'accord explicite de Math le 31/10/2026 (commit de fusion `23f70a46233ced62cf397a9e6604daa8dbaa4725`). Cases cochées et listes de tailles ignorées ; la fourche est alors cherchée dans les phrases ; pneus de la section « Roues » non répétés ; valeurs coupées en fin de ligne/paragraphe. Test ajouté au CI.
- PR #19 : **fusionnée** avec l'accord explicite de Math le 31/10/2026 (commit de fusion `c70b8c11a34d8d0fdbe250bf99723631370a39bc`). (1) Une seule source suffit : composant coché d'office sauf quand plusieurs versions sont proposées, sélection placée dans le formulaire sans clic supplémentaire. (2) Fiche des autres vélos : liste « Taille du cadre » (XS à XXL) comme pour le CUBE, enregistrée dans « Mes réglages vélo » du vélo actif (`/api/mes-reglages`, `taille_cadre`). Pas de changement serveur. Test navigateur du CI mis à jour.
- CI : succès sur les deux branches (runs `41180639107`, `41180636276`, `41181098486`, `41181095559`). Le CI ne tourne pas sur `main` : après fusion, Claude a seulement revérifié la syntaxe Python et JavaScript et les tests d'extraction sur pages reconstituées (le test navigateur n'a pas été relancé sur la fusion des deux PR).
- Limites : pages testées reconstituées, le HTML réel est inaccessible depuis l'environnement de Claude ; Render et téléphone non testés. **Déploiement Render non vérifié : ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon, aucune donnée modifiée.
- Étape suivante (demandée par Math, PAS commencée) : la fiche technique des autres vélos doit suivre ce qui est trouvé au lieu de lignes fixes. Proposition faite à Math : une carte par composant trouvé (même style que la fiche du CUBE), lignes sans information masquées au lieu de « À confirmer » ; attention : le test navigateur du CI dépend des ids `ficheAutreFreins`, `ficheAutreMoteurLigne`, `ficheComposantsTechniques`, etc. ; accord de Math sur le principe à confirmer avant de coder.

---

# Mise à jour du relais — 31/10/2026 — PR #17 fusionnée (lien collé dans le champ de recherche)

- Retour de Math après la PR #16 : « Aucune fiche trouvée » en tapant le nom du vélo. Le code de recherche DuckDuckGo/Bing n'a pas changé ; cause probable (NON vérifiée) : les moteurs ne rendent aucun résultat exploitable au serveur Render.
- Défaut réel trouvé : le champ « Modèle du vélo ou lien constructeur » envoyait un lien collé comme texte de recherche (le serveur ne lisait un lien que dans le champ `url`).
- PR #17 : **fusionnée** avec l'accord explicite de Math le 31/10/2026. Commit de fusion sur `main` : `0ac4e367fe8eadf55e5ae87269b6c525c21028a3`. Un lien (http, https ou www) collé dans le champ est maintenant lu directement. Fichiers : `main.py`, `.github/workflows/maillons-check.yml` (test ajouté). CI de la branche en succès (runs `41179779266`, `41179781866`).
- **Render : déploiement non vérifié, ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon, aucune donnée modifiée.
- Étape suivante : Math teste en collant le lien `https://shop.roulezjeunesse.com/products/trek-fuel-exe-9-7-2025` et dit ce qui s'affiche. Si la recherche par nom échoue toujours, envisager un autre moyen de trouver les fiches que DuckDuckGo/Bing.

---

# Mise à jour du relais — 31/10/2026 — PR #16 fusionnée (lecture des vraies fiches)

- Retour de Math après la PR #15 : la recherche répond, mais seule la batterie ressort (« 800 W », au lieu de 360 Wh). Il clique sur les 2 premiers liens proposés, dont le titre ne lui dit rien.
- PR #16 « Mieux lire les vraies fiches » : **fusionnée** avec l'accord explicite de Math le 31/10/2026. Commit de fusion sur `main` : `775bcc2738177d1cfa3e83c1769969dcc565e9c0`. Fichiers : `main.py`, `.github/workflows/maillons-check.yml`.
- Constats (WebFetch sur Roulez Jeunesse et Culture Vélo, résumés, pas le HTML brut) : moteur TQ HPR50 inconnu du programme ; batterie lue au premier « Wh » de la page ; « Marque » et « Modèle » sur deux lignes sous des sous-titres ; fourche et amortisseur seulement dans une phrase.
- Changements : moteurs TQ/Fazua/Specialized/Giant/DJI reconnus ; moteur et batterie lus sous leur titre en priorité ; Marque + Modèle assemblés ; phrases « fourche/amortisseur + marque connue » ; nom du site affiché à côté de chaque fiche proposée (seul changement d'apparence).
- Tests : CI de la branche en succès (runs `41178710272`, `41178713251`). Les tests utilisent des pages RECONSTITUÉES d'après ces fiches ; le HTML réel est inaccessible depuis l'environnement de Claude (accès bloqué). Selle et tige de selle absentes de ces fiches.
- **Render : déploiement non vérifié, ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon, aucune donnée modifiée.
- Étape suivante : Math refait la recherche du Trek Fuel EXe 9.7 et dit quels champs sont corrects ou manquants. Si ça échoue encore, il faudra le HTML réel d'une page (enregistrée depuis son navigateur) pour tester sur la vraie structure.

---

# Mise à jour du relais — 31/10/2026 — PR #15 fusionnée (recherche de fiche trop lente)

- PR #15 « Réparer la recherche de fiche » : **fusionnée** avec l'accord explicite de Math le 31/10/2026. Commit de fusion sur `main` : `838cf07d57e68c166c1f0ad359bc0fc3c0f80c66`. Commit du correctif : `128e54cf704f69e630f7315cfd7bda5ab1389c9a`.
- Cause mesurée en local (page de test synthétique) : le motif HTML libellé/valeur par classes, ajouté par les PR #13/#14, était quadratique (260 Ko = 10 s ; 530 Ko = 42 s) et la 1re page était analysée deux fois. Pas confirmé sur de vraies pages ni sur Render.
- Correctif : motif borné (530 Ko = 0,03 s ; mêmes composants trouvés sur les pages de test) ; 1re page analysée une seule fois ; test de vitesse ajouté à `.github/workflows/maillons-check.yml`. Fichiers : `main.py`, workflow.
- CI de la branche : succès (run `41174032219`). Aucune opération Neon, aucune donnée modifiée.
- **Render : déploiement non vérifié, ne pas l'annoncer comme terminé avant statut `live`.**
- Étape suivante : Math refait la recherche du Trek Fuel EXe 9.7 et dit quels composants (dont moteur et batterie) reviennent. Ne pas toucher aux altitudes, survols 3D, filtres.

---

# Mise à jour du relais — 30/10/2026 — régression de la recherche de fiche (diagnostic, voir PR #15 ci-dessus)

- Retour de Math (30/10/2026, ~15h10) après le déploiement de la PR #14 : la recherche du Trek Fuel EXe 9.7 ne retrouve AUCUN composant, et il a PERDU le nom du moteur et la capacité de la batterie (champs qui étaient remplis avant).
- Objectif : redonner une recherche qui répond, sans toucher à ce qui est validé (altitudes, survols 3D, filtres).
- Diagnostic (mesuré en local, pas encore confirmé sur Render) : depuis les PR #13/#14, le motif HTML « libellé / valeur par classes » de `composants_techniques_de_page` est quadratique. Mesure sur une page de test synthétique : 65 Ko = 0,7 s ; 130 Ko = 2,3 s ; 260 Ko = 10 s, alors que l'ancien code (commit `cf4d8f3`) faisait 0,0 s. Une vraie page de boutique fait souvent plusieurs centaines de Ko : la recherche, qui analyse jusqu'à 6 pages (et la 1re deux fois), peut donc durer des minutes et ne jamais répondre, d'où l'absence de moteur/batterie (même réponse).
- Plan : (1) branche `reprise/2026-10-30-recherche-trop-lente` ; (2) borner ce motif pour qu'il reste rapide ; (3) ne plus analyser deux fois la 1re page ; (4) tests de vitesse et de résultat (mêmes composants trouvés qu'avant sur les pages de test) ; (5) PR, puis accord de Math avant toute fusion.
- État : rien n'est encore corrigé ni enregistré sur `main` en dehors de cette note. Aucun déploiement, aucune opération Neon, aucune donnée modifiée.
- Non testé : vraies pages Opticycles/Décathlon (inaccessibles depuis l'environnement de Claude), Render, téléphone.

---

# Mise à jour du relais — 30/10/2026 — fusion PR #14

- Après le test utilisateur, le problème persistait : les fiches affichaient les catégories génériques « Suspension », « Fourche » et « Amortisseur arrière » sans les noms précis.
- Diagnostic : l'extracteur ne rattachait pas les valeurs du sous-bloc « Modèle » aux titres de sections de composants.
- PR #14 « Mieux extraire les composants des fiches présentées par sections » : **fusionnée** avec l'accord explicite de Math le 30/10/2026.
- Commit de fusion `main` : `7ebe65e7ded63ef8323d717790e8cf8527d9ea04`.
- Commit de la correction : `7bd6e8babd24f07c458f90cb472e37c405a5ed7a`.
- Fichiers modifiés : `main.py`, `.github/workflows/maillons-check.yml`, `RELAIS_MAILLONS.md`.
- CI complet réussi sur le push (run 208, `41067096997`) et sur la PR (run 210, `41067217577`). Le test dédié confirme l'extraction de la fourche, de l'amortisseur arrière et de la selle depuis une structure HTML par sections. La page Opticycles réelle n'a pas pu être téléchargée par le serveur (403) : le test reproduit la structure HTML, il ne valide pas encore l'extraction réelle de cette page en production.
- Vérification Render après fusion : le service `VTT-entretien` a bien démarré le déploiement automatique du commit `7ebe65e7ded63ef8323d717790e8cf8527d9ea04` (`build_in_progress` à 14:01:59 UTC). **Ne pas annoncer le déploiement terminé avant vérification de son statut `live`.**
- Aucun changement de données, aucune opération Neon et aucun déploiement manuel.
- Étape suivante : vérifier le statut Render jusqu'à `live`, puis demander à Math de refaire une recherche du Trek Fuel EXe 9.7. Ne pas modifier les altitudes, survols 3D ou filtres qui sont validés.

---

# Mise à jour du relais — 30/10/2026 — extraction des sections de composants (en cours)

- Retour de Math après PR #13 : sur l'application, la fiche affiche toujours les catégories génériques (« Suspension », « Fourche », « Amortisseur arrière ») sans les noms des composants.
- Vérification Render : le service de production `VTT-entretien` suit `main`, auto-déploiement activé. Le déploiement du commit `2d8d9fb53d1ace6cf56a323667213578c2fef978` est `live`; il inclut le merge de la PR #13 (`c304757993423d2b906ce6a7be9375ce9e4d3e00`). Le problème ne vient donc pas d'un déploiement manquant.
- Diagnostic du code : l'extracteur couvre tableaux, paragraphes/listes, classes label/value et JSON-LD, mais ne rattache pas le sous-bloc « Modèle » au titre de section « Fourche » / « Suspension arrière ». Le workflow précédent testait ces autres formats mais pas cette structure réelle.
- Source de test identifiée : Opticycles, Trek Fuel EXe 9.7 2025. La page présente les composants sous des titres de section, puis « Modèle » et « Débattement ». La récupération directe Opticycles a déjà été signalée comme refusée (403) depuis Render/serveur ; la recherche secondaire doit donc rester en mesure d'extraire les pages de secours.
- Branche de correction : `reprise/2026-10-30-extraction-sections-composants`.
- Changements en cours : ajout d'une extraction par sections HTML titrées (titres de composant et sous-titre « Modèle ») ; ajout de « freinage » comme synonyme de catégorie ; test CI ciblé pour fourche, amortisseur et selle.
- Fichiers touchés : `main.py`, `.github/workflows/maillons-check.yml`.
- CI push run `41066930011` (n° 208) en cours au moment de cette note. Aucun résultat de test annoncé avant la fin du run.
- Aucun changement sur `main`, aucune fusion, aucun déploiement Render, aucune modification Neon ou des données. PR à ouvrir après vérification du CI.
- Étape suivante : lire le résultat complet du CI ; corriger si nécessaire ; ouvrir une PR pour revue. Demander l'accord de Math avant toute fusion.

---

# Mise à jour du relais — 30/10/2026 — fusion PR #13

- PR #13 « Améliorer l’extraction des composants des fiches vélo » : **fusionnée** le 30/10/2026.
- Commit de fusion sur `main` : `c304757993423d2b906ce6a7be9375ce9e4d3e00`.
- Vérification GitHub : PR fermée avec `merged=true`; `main.py` contient désormais les modifications fusionnées (blob `22b37789906c7cb2abaca6a2080957799a9fd8b3`).
- CI avant fusion : run `41045877610`, n° 203, terminé avec succès. Le test d'extraction HTML ciblant fourche, amortisseur, tige de selle, selle et freins est réussi.
- Changements livrés : extraction de plusieurs paires libellé/valeur par ligne de tableau, extraction de listes/paragraphes et paires HTML label/value ; recherche secondaire portée de 3 à 6 pages.
- Limite restante : les tests automatiques utilisent des fragments HTML simulés. La recherche réelle sur le Trek Fuel EXe 9.7 doit encore être testée par Math dans l'application.
- Aucun changement Neon ou opération sur les données. Aucun déploiement manuel Render. L'éventuel déploiement automatique après le merge n'a pas encore été confirmé.
- Prochaine étape : Math teste la recherche de fiche du Trek Fuel EXe 9.7 sur Maillons et indique quels composants sont retrouvés ou manquants. Ne pas annoncer la correction validée en production avant ce test.

---

# Mise à jour du relais — 30/10/2026 — PR #13, extraction des composants

- Dernier commit de `main` avant cette note : `a6e759ea782a4d40974b2c7d85f1230a81d5e46a` (mise à jour du relais après correction et CI).
- Branche isolée créée : `reprise/2026-10-30-composants-fiche-velo`.
- PR #13 ouverte en brouillon : https://github.com/bigone1212/VTT-entretien/pull/13 — non fusionnée.
- Tête actuelle de la branche de la PR : `11fa8fe7f46820e731f2855ca3eada26ff42d8ad` (4 commits au-dessus du point de départ).
- Fichiers modifiés : `main.py` et `.github/workflows/maillons-check.yml`.
- Modifications : lecture de plusieurs couples par ligne de tableau ; extraction de libellés/valeurs dans les listes et paragraphes ; prise en charge de paires d'éléments HTML avec classes label/value ; augmentation de 3 à 6 pages secondaires maximum.
- Tests ajoutés pour la fourche, l'amortisseur, la tige de selle, la selle et les freins dans plusieurs structures HTML.
- Contrôle GitHub Actions : le run initial `41045716587` (n° 201) a échoué à la compilation Python à cause d'une chaîne de motif HTML mal délimitée. La cause a été corrigée sur la branche. Le nouveau run `41045877610` (n° 203) est terminé avec succès ; le job complet et le test ciblé d'extraction sont verts.
- Aucun changement sur `main.py` de production, aucune donnée modifiée, aucune opération Neon, aucun déploiement Render et aucune fusion.
- Le modèle de test est le Trek Fuel EXe 9.7. L'année 2025 est celle mentionnée dans l'historique du test, à reconfirmer si l'on doit valider les références d'équipement exactes.

---


## 2026-11-13 (16h20) — Galerie : « Supprimer cette photo » dans le menu (plus de croix), PR #58 FUSIONNÉE

- Plus de croix sur les photos de la galerie (CSS `.galerie-suppr` retiré). Menu de la galerie : « Ajouter des photos » + « Supprimer cette photo » (photo affichée ; grisé sur la photo principale, qui se supprime dans l'onglet Entretien). Le défilement automatique s'arrête menu ouvert ; le menu se met à jour à chaque changement de photo.
- Testé : tests navigateur adaptés (aucune croix, états grisé/actif, suppression par le menu), contrôle GitHub vert (run 43448822030).
- NON vérifié : Render, vrai téléphone. (Un envoi Git a échoué une fois sur une erreur 503 de GitHub, refait sans souci.)

## 2026-11-13 (13h20) — Photo principale gérée dans Entretien, Mon vélo = autres photos seulement, PR #56 FUSIONNÉE

- Menu Entretien (`actionsPhotoPrincipale`) : Ajouter/Changer la photo principale, Photo depuis un lien…, Supprimer la photo principale, Replacer les repères (droite/gauche).
- Menu galerie Mon vélo (`actionsGalerieVelo`) : seulement « Ajouter des photos » (grisé sans photo principale). Croix de suppression seulement sur les photos non principales. `ajouterPhotoGalerie` ne crée plus jamais la photo principale (message « Ajoute d'abord la photo principale dans l'onglet Entretien »). Texte de la galerie vide et texte d'aide mis à jour.
- Testé : nouveaux tests navigateur (menus, galerie sans principale, croix), anciens tests adaptés, contrôle GitHub vert (run 43414017174).
- NON vérifié : Render, vrai téléphone.

## 2026-11-13 (11h55) — Menu de la photo en haut à droite de la photo, PR #55 FUSIONNÉE

- Nouveau menu trois points sur la photo : onglet Entretien (`#menuPhotoEntretien`, avant `.bike-container`) et galerie de l'onglet Mon vélo (`.menu-photo-zone` en tête de `#galerieVelo`). Fonctions `actionsPhotoVelo()` / `monterMenuPhoto()`. Contenu : Ajouter une photo/des photos, Changer la photo principale, Photo depuis un lien…, Supprimer la photo, Replacer les repères (droite/gauche).
- Menu du vélo (liste) réduit à : Modifier la fiche, Supprimer le vélo. Texte d'aide mis à jour. Croix de suppression de la galerie passée à gauche (`.galerie-suppr { left: 8px }`).
- Testé : captures, nouveau test navigateur (position, menu non coupé, contenus), anciens tests adaptés, contrôle GitHub vert (run 43407582786).
- NON vérifié : Render, vrai téléphone.

## 2026-11-12 (22h35) — Photos : tout par le menu des trois petits points, PR #54 FUSIONNÉE

- Retirés de la page : boutons de l'image vide (`btnAjouterPhotoVelo`, `btnPhotoVeloLien`) et « + Ajouter une photo » de la galerie (reste le message « 6 photos maximum »).
- Menu (8 entrées) : « Ajouter une photo » / « Ajouter des photos » (galerie ; la 1re devient la principale), « Changer la photo principale » (grisé sans photo), « Photo depuis un lien… ». Nouvelle fonction `choisirPhotosGalerie`.
- Testé : anciens tests adaptés (envois de photo par le menu, 8 entrées), test des doublons, contrôle GitHub vert (run 43265412763).
- NON vérifié : Render, vrai téléphone.

## 2026-11-12 (17h45) — Doublons fiche du vélo / menu trois petits points, PR #53 FUSIONNÉE

- Retirés de la fiche : boutons « Modifier cette fiche » (`btnModifierFicheCube`, `btnModifierFicheVelo`) et « Depuis un lien » de la galerie (le style de la PR #52 pour ce bouton disparaît donc). Gardés : « + Ajouter une photo » de la galerie, et les 2 boutons de l'espace « Pas encore de photo ».
- Menu : « Changer/Ajouter la photo principale » (ex « Changer/Ajouter une photo »). Message « Aucun composant renseigné » renvoie vers le menu.
- Testé : nouveau test navigateur + anciens tests adaptés, contrôle GitHub vert (run 43252708752).
- NON vérifié : Render, vrai téléphone.

## 2026-11-12 (16h50) — Bouton « Modifier cette fiche » au style « Ajouter une photo », PR #52 FUSIONNÉE

- Apparence seulement (CSS) : `#btnModifierFicheCube` et `#btnModifierFicheVelo` en pilule à contour turquoise (comme `.photo-velo-bouton`), 44 px de haut.
- Testé : capture + test navigateur sombre/clair (bouton du CUBE mesuré ; celui des autres vélos non affiché dans le test, style seul vérifié), contrôle GitHub vert (run 43247976277).
- NON vérifié : Render, vrai téléphone.

## 2026-11-12 (11h50) — Design de la fenêtre « Ajouter un vélo », PR #51 FUSIONNÉE

- Apparence seulement (CSS `dialog.fenetre-velo …`) : boutons en pilule avec dégradé turquoise (Rechercher, Envoyer à mon IA, Créer), « Remplir la fiche » en contour, champs au fond uniforme (autofill neutralisé), bloc « Chercher avec mon IA » en encadré, libellés plus nets. Aucun changement de fonctionnement.
- Testé : captures sombre et clair à 390 px, test navigateur (hauteurs, dégradés, fond des champs), contrôle GitHub vert (run 43191431369).
- NON vérifié : Render, vrai téléphone.
- Suite possible : le reste de l'onglet « Mon vélo » (liste des vélos, fiche technique, réglages) — Math dira ce qui le gêne.

## 2026-11-12 (10h05) — Bouton « Envoyer à mon IA » (copie + partage), PR #50 FUSIONNÉE

- `copierDemandeIA` copie la demande ET ouvre `navigator.share` ; repli : copie seule (ordinateur, partage annulé), texte mis dans la zone de réponse si la copie échoue. Textes des 3 étapes réécrits. Id du bouton inchangé (`boutonCopierDemandeIA`).
- Testé : navigateur avec faux partage (4 cas), contrôle GitHub vert (run 43186591482).
- NON vérifié : Render, vrai menu de partage d'un téléphone.
- Étape 2 prévue (pas commencée) : refonte du DESIGN de l'onglet « Mon vélo » sans toucher au fonctionnement (règle 4).
- À faire par Math : attendre Render, rouvrir l'appli, tester le bouton sur le téléphone.

## 2026-11-12 (09h20) — Fiche technique : adresses qui dépassaient sur téléphone, PR #49 FUSIONNÉE

- Correction d'apparence seulement (CSS) : `.ftv-libelle` et ses liens passent à la ligne (overflow-wrap / word-break).
- Testé : navigateur à 320, 360 et 390 px avec une adresse très longue (reproduit avant, corrigé après), contrôle GitHub vert (run 43179784043).
- NON vérifié : Render, vrai téléphone.
- À faire par Math : attendre Render, rouvrir l'appli, regarder la fiche technique.

## 2026-11-12 (06h40) — Suspension : encadré sans pression + demande IA plus insistante, PR #48 FUSIONNÉE

- Réglages du vélo : si l'IA donne SAG/débattement/source mais aucun tableau de pressions, un encadré « Pas de pression trouvée · SAG visé … » s'affiche avec « Voir la source » (cas réel Trek Powerfly 7, réponse ChatGPT sans tableau).
- « Copier la demande » insiste sur les tableaux de pressions du constructeur (60 à 110 kg), null si introuvable.
- Testé : navigateur (cas réel Trek, anciens cas), contrôle GitHub vert (run 43161583322).
- NON vérifié : Render, téléphone, qu'une IA trouve réellement les tableaux.
- À faire par Math : attendre Render, rouvrir l'appli, refaire « Copier la demande » pour le Trek puis coller la réponse et enregistrer.

## 2026-11-11 (18h15) — Suspension de TOUS les vélos : PR #45 FUSIONNÉE (merge 3ed8183)

- Pressions fourche/amortisseur au poids de la personne (85 kg par défaut + sac 2,5 kg), SAG en mm, champ « Débattement (mm) » à la main (prioritaire).
- La demande « Copier la demande » réclame aussi `reglages_suspension` ; la réponse est contrôlée par le serveur (`PUT /api/velos/{id}/suspension`, colonne `velos.suspension_infos`) et gardée à l'enregistrement du vélo. Le CUBE garde ses tableaux Fox lus à la main.
- Testé : validation serveur, test navigateur complet (demande IA, réponse collée, enregistrement, calculs, 85 kg par défaut, source), contrôle GitHub vert (run 43064568453).
- NON vérifié : Render (déploiement), téléphone, vraie réponse d'une IA, migration Neon (ajoute une colonne vide).
- À faire par Math : attendre Render, rouvrir l'appli, refaire « Copier la demande » pour les vélos déjà enregistrés.

## 2026-11-11 (13h30) — Suspension de TOUS les vélos (pressions + SAG en mm) : OBJECTIF, DÉCISIONS, DÉBUT DU CODE (rien sur main hors cette note)
- Demande de Math (11/11/2026) : étendre pressions et SAG en mm à tous les vélos. Il veut récupérer les données de suspension AU MOMENT où il ajoute un vélo (par « Copier la demande » à son IA, flux déjà en place : l'appli n'a PAS d'IA côté serveur) et partir sur 85 kg par défaut quand la personne n'a pas noté son poids. Méthode validée par Math (« Oui je suis ok »).
- Plan : (1) la demande à l'IA réclame aussi `reglages_suspension` par fourche/amortisseur : modèle, débattement (mm), SAG visé (% min/max), tableau [{kg, psi}] publié par la marque OU formule {psi_par_kg, psi_fixe}, source (adresse) ; null si introuvable ; (2) la réponse est contrôlée côté téléphone ET côté serveur (valeurs plausibles) puis rangée avec le vélo : nouvelle colonne `velos.suspension_infos` (TEXT JSON) via une route `PUT /api/velos/{id}/suspension`, rendue par `/api/velos` ; (3) conseil = interpolation du tableau au poids de la personne connectée (+ sac) ; hors tableau : pas de chiffre ; étiqueté « trouvé par ton IA » avec le lien de la source ; (4) poids absent : 85 kg par défaut, mention visible (vaut aussi pour le CUBE) ; (5) débattement : champ « Débattement (mm) » saisi à la main (nouvelles clés de réglages `fourche_debattement`, `amorto_debattement`) PRIORITAIRE, puis celui de l'IA, puis 140 mm du CUBE, puis un « NNN mm » écrit dans le nom du composant, sinon rien. Le CUBE garde les tableaux Fox lus à la main.
- Branche prévue : `reprise/2026-11-11-suspension-tous-velos`, fusion seulement avec l'accord explicite de Math. Rien déployé, aucune opération Neon (migration : ajout d'une colonne vide).

## 2026-11-11 (~13h05) — PR #44 FUSIONNÉE : SAG aussi en mm (CUBE)
- Fusion faite avec l'accord explicite de Math (11/11/2026, « Fusionne »). Commit de fusion sur `main` : `12ba4a2e64c5ebe62681e39df10008ac095608a0`. Après fusion, Claude a seulement revérifié que `main` contient le code (`debattementMm`) et que `main.py` compile ; le CI ne tourne pas sur `main`.
- **Déploiement Render NON vérifié : ne pas l'annoncer comme terminé avant statut `live`.** Aucune migration, aucune opération Neon (stockage inchangé).
- Étape suivante : Math rouvre l'appli après le déploiement et vérifie Mon vélo > Mes réglages vélo (SAG en mm et %, conseils avec mm). Autres vélos : débattement à ajouter plus tard, seulement si Math le demande.

## 2026-11-11 (~13h30) — SAG en mm : code prêt sur la branche (depuis fusionné, voir ci-dessus), EN ATTENTE de l'accord de Math pour fusionner
- Branche `reprise/2026-11-11-sag-mm` (tête `992e47e`), NON fusionnée, rien déployé. Fichiers : `main.py`, `.github/workflows/maillons-check.yml`.
- Fait (CUBE seulement, débattement 140 mm devant et derrière) : affichage « 20 (≈ 28 mm) » à côté du SAG en % ; en modification, ligne « SAG (mm) » liée au champ « SAG (%) » dans les deux sens ; encadrés de conseil « SAG visé 15 à 20 % (21 à 28 mm) » et « 25 à 30 % (35 à 42 mm) ». Stockage inchangé (%), champs en mm non enregistrés. Autres vélos : % seulement.
- Tests : CI GitHub de la branche en SUCCÈS (run `43014021493`), avec un nouveau test navigateur (affichage, liaison mm/%, enregistrement sans les champs mm, autre vélo sans mm) ; le test des conseils de pression a continué de passer. Essais locaux avec un faux serveur aussi.
- Non testé : Render, téléphone. Déploiement Render non vérifié.
- Étape suivante : Math dit s'il veut fusionner.

## 2026-11-11 (~13h) — SAG aussi en mm : OBJECTIF et DÉBUT DU CODE (rien sur main hors cette note)
- Demande de Math (11/11/2026) : le SAG « en mm et en % ». Choix confirmé : % ET mm. Plan retenu : stockage INCHANGÉ (le champ `fourche_sag` / `amorto_sag` reste en %, aucune migration) ; débattement connu seulement pour le CUBE (vélo n° 1 : 140 mm devant, 140 mm derrière, d'après sa fiche) ; encadrés de conseil : « SAG visé 15 à 20 % (21 à 28 mm) » et « 25 à 30 % (35 à 42 mm) » ; en affichage : « 25 (≈ 35 mm) » ; en modification : une ligne « SAG (mm) » liée au champ % dans les deux sens. Autres vélos : % seulement, rien d'inventé.
- Branche prévue : `reprise/2026-11-11-sag-mm`, fusion seulement avec l'accord explicite de Math. Rien déployé, aucune opération Neon.

## 2026-11-11 (~12h40) — PR #43 FUSIONNÉE : poids et pressions de suspension
- Fusion faite avec l'accord explicite de Math (11/11/2026, « Fusionne »). Commit de fusion sur `main` : `10838ceb85ae4cf56d8a494a57607058f0958bd5`. Après fusion, Claude a seulement revérifié que `main` contient le code (poids_sac_kg) et que `main.py` compile ; le CI ne tourne pas sur `main`.
- **Déploiement Render NON vérifié : ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon (la migration ajoute 2 colonnes vides au démarrage).
- Étape suivante : Math rouvre l'appli après le déploiement, saisit son poids dans Mon compte, regarde les conseils dans Mon vélo > Mes réglages vélo et les compare à son SAG réel ; dire ce qui est à ajuster. Autres vélos : à faire un modèle à la fois, seulement avec un tableau fiable.

## 2026-11-11 (~09h) — Poids et pressions : code prêt sur la branche (depuis fusionné, voir ci-dessus), EN ATTENTE de l'accord de Math pour fusionner
- Branche `reprise/2026-11-11-poids-pressions` (tête `03b2b86`), NON fusionnée, rien déployé. Fichiers : `main.py`, `.github/workflows/maillons-check.yml`.
- Fait : colonnes `personnes.poids_kg`, `poids_sac_kg` ; `/api/moi` les renvoie (sac par défaut 2,5) ; `PUT /api/moi/profil` : champ absent = inchangé, vide = effacé, poids 30–250 kg, sac 0–30 kg ; champs « Mon poids (kg) » et « Poids du sac (kg) » dans Mon compte ; sous Fourche et Amortisseur de « Mes réglages vélo », encadré « Conseil de départ » : fourche = tableau Fox 36 (colonne E-Bike+ si le type du vélo est électrique), amortisseur = règle Fox (psi = poids en livres) ; ex. 80 kg + 2,5 kg → 99 psi (6,8 bar) et 182 psi (12,5 bar). Affiché pour le CUBE (vélo n° 1 : Fox 36 Float AWL, Fox Float Rhythm RC) et pour les autres vélos seulement si leur fiche nomme une Fox 36 / Fox Float ; sinon rien. Sans poids : invitation à le renseigner dans Mon compte. Au-dessus ou au-dessous du tableau Fox (54 à 113 kg) : message « hors tableau », pas de chiffre pour la fourche.
- Tests : CI GitHub de la branche en SUCCÈS (run `42981137362`), avec un test serveur étendu et un nouveau test navigateur ; un premier run avait échoué sur un test, corrigé (un champ absent n'efface plus prénom et nom). Essais locaux avec un faux serveur aussi.
- Limites : ce sont des POINTS DE DÉPART génériques Fox, pas un tableau propre à Cube pour le ONE44 ; la règle de l'amortisseur est approximative. Non testé : Render, téléphone, base Neon existante (la migration ajoute 2 colonnes vides). Déploiement Render non vérifié.
- Étape suivante : Math dit s'il veut fusionner ; puis il saisit son poids, vérifie les valeurs avec son SAG réel et dit s'il faut ajuster.

## 2026-11-11 (08h35) — Mon compte : poids et pressions de suspension — OBJECTIF et DÉBUT DU CODE (rien sur main hors cette note)
- Demande de Math (11/11/2026) : dans Mon compte, poids de la personne et poids du sac (défaut 2,5 kg), pour donner des pressions de fourche et d'amortisseur selon ces deux équipements. Math choisit de COMMENCER PAR LE CUBE (Fox) ; les autres vélos plus tard, un modèle à la fois, aucun chiffre inventé pour un modèle sans tableau.
- Sources Fox lues (WebFetch, résumés) : manuel 36mm 2026 (tech.ridefox.com/bike/owners-manuals/3089) : tableau « Suggested Starting Points » par poids, colonnes standard et « E-Bike+ » (ex. 82-86 kg : 94 / 104 psi), SAG 15–20 %, ±10 psi permis, max 120 psi. Manuel amortisseur Float 2024 (…/2932) : PAS de tableau ; départ = psi égal au poids en livres, SAG 25–30 %, « varie beaucoup selon la marque du vélo ». Le tableau et la règle sont des POINTS DE DÉPART ; un tableau propre à Cube pour le ONE44 n'a pas été trouvé.
- Plan : colonnes `personnes.poids_kg`, `poids_sac_kg` ; `/api/moi` et `PUT /api/moi/profil` étendus (champs absents = inchangés) ; champs Poids et Poids du sac dans Mon compte ; ligne « Conseil de départ » sous Fourche et Amortisseur de « Mes réglages vélo » (CUBE : Fox 36 + Float ; autres vélos seulement si la fiche nomme une Fox 36 / Fox Float) ; sans poids : invitation à le renseigner.
- Branche prévue : `reprise/2026-11-11-poids-pressions`, fusion seulement avec l'accord explicite de Math. Rien déployé, aucune opération Neon.

## 2026-11-11 (~07h56) — Essai de Math confirmé : l'en-tête de Mon compte marche en ligne
- Math a confirmé (11/11/2026) : « C'est bon ça marche » après le déploiement de la PR #42 (détail non précisé ; Render non vérifié par Claude, mais le retour de Math indique que c'était déployé).
- Rien d'ouvert côté code. Prochaines pistes de Math pour Mon compte, à ne faire que s'il le demande : résumé de ses vélos et kilomètres, sécurité (appareils connectés, déconnexion partout).

## 2026-11-11 (~07h55) — PR #42 FUSIONNÉE : Mon compte, en-tête (photo, prénom, nom, e-mail, membre depuis, version)
- Fusion faite avec l'accord explicite de Math (11/11/2026, « Fusionne »). Commit de fusion sur `main` : `ab94689bdb9240817a973ea3a1cfedb9062a8e93`. Après fusion, Claude a seulement revérifié que `main` contient les routes `/api/moi/photo` et que `main.py` compile ; le CI ne tourne pas sur `main`.
- **Déploiement Render NON vérifié : ne pas l'annoncer comme terminé avant statut `live`.** Aucune opération Neon (la migration ajoute 3 colonnes vides au démarrage).
- Étape suivante : Math rouvre l'appli après le déploiement, ouvre Mon compte, essaie une vraie photo depuis son téléphone et dit ce qui est à ajuster. Puis, à son choix : résumé de ses vélos/kilomètres, sécurité et appareils connectés.

## 2026-11-11 (~07h50) — Mon compte, en-tête : code prêt sur la branche (depuis fusionné, voir ci-dessus)
- Branche `reprise/2026-11-10-mon-compte-en-tete` (tête `24b8736`), NON fusionnée, rien déployé. Fichiers : `main.py`, `.github/workflows/maillons-check.yml`.
- Fait : colonnes `personnes.prenom`, `nom_famille`, `photo` (migration automatique) ; `/api/moi` renvoie en plus prenom, nom_famille, email, cree_le, photo, version ; routes PUT `/api/moi/profil`, PUT et DELETE `/api/moi/photo` (propres à la personne connectée) ; `VERSION_APPLI = "2026-11-10"` (+ début du commit Render si la variable existe) ; page Mon compte : photo ronde, nom complet, « Connecté : nom d'utilisateur », e-mail, « Membre depuis le … », boutons Changer/Retirer la photo, champs Prénom et Nom, version en bas ; la photo remplace le bonhomme de l'en-tête (réduite à 256 px carrés sur le téléphone). Mot de passe, connexion, déconnexion, Personnes inchangés.
- Tests : CI GitHub de la branche en SUCCÈS (run `42974603426`), dont 2 nouveaux tests (serveur ; navigateur) ; 2 tests existants adaptés (liste des routes sans vélo ; /api/moi comparé sur id, nom, est_admin). Deux premiers runs échoués pour ces raisons-là, corrigées. Essai local aussi, avec un faux serveur (fastapi absent ici).
- Non testé : Render, téléphone, vraie photo prise au téléphone, base Neon existante (la migration ajoute 3 colonnes vides). Déploiement Render non vérifié.
- Étape suivante : Math regarde et dit s'il veut fusionner (puis rouvrir l'appli après le déploiement Render). Ensuite, au choix de Math : résumé de ses vélos/kilomètres, sécurité et appareils connectés.

## 2026-11-10 (18h30) — Mon compte : en-tête, DÉCISIONS DE MATH et DÉBUT DU CODE (rien d'enregistré sur main hors cette note)
- Accord de Math sur le périmètre de la première étape (en-tête de Mon compte) : photo de profil ronde (remplace aussi le bonhomme de l'en-tête), « nom d'utilisateur » = le champ `nom` actuel renommé (reste utilisé dans « Bienvenue » et la liste Personnes), PRÉNOM et NOM en plus (facultatifs, modifiables), e-mail affiché non modifiable, « membre depuis » (cree_le), version de l'appli en petit en bas de page. PAS d'adresse (décision : donnée inutile).
- Les personnes déjà inscrites gardent leur nom comme nom d'utilisateur ; prénom et nom vides au départ.
- Branche de code : `reprise/2026-11-10-mon-compte-en-tete` (fusion dans main seulement avec l'accord explicite de Math). Fichiers prévus : `main.py`, `.github/workflows/maillons-check.yml`.
- Plan technique : colonnes `personnes.prenom`, `personnes.nom_famille`, `personnes.photo` (petite image) ; `/api/moi` enrichi ; routes PUT `/api/moi/profil`, PUT/DELETE `/api/moi/photo` ; version = date + début du commit Render si connu. Aucun changement au mot de passe, à la connexion, à Personnes.
- Environnement de Claude : fastapi n'est pas installé ici (pas de réseau) : l'appli ne peut pas être lancée localement ; les tests complets passeront par le CI GitHub de la branche.
- Rien de déployé, aucune opération Neon.

## 2026-11-10 — PROCHAIN CHANTIER (à reprendre dans un NOUVEAU chat) : améliorer la page Mon compte (« onglet profil »)
- Demande de Math : discuter d'abord (rien de codé), dans une nouvelle conversation. « Profil » = la page Mon compte (icône bonhomme de l'en-tête, hash #compte). Contenu actuel : « Connecté : nom », changement de mot de passe, « Se déconnecter », et « Personnes » (administrateur seulement).
- Axes cochés par Math : (1) photo et identité (photo de profil, prénom/nom modifiables, e-mail affiché), (2) un résumé de lui (vélos, kilomètres, sorties, ancienneté), (3) sécurité et sessions (mot de passe, appareils connectés, déconnexion partout), (4) « autre chose » (pas encore précisé). Math cherche des idées sur d'autres sites et attend des propositions de Claude.
- Propositions faites à Math : en-tête du profil (photo ronde, prénom, e-mail, « membre depuis ») ; photo qui remplace le bonhomme de l'en-tête ; résumé (nombre de vélos, kilomètres de tous les vélos, nombre de sorties, km du mois et de l'année, dernier entretien, pièce la plus usée) ; préférences (vélo affiché au démarrage) ; sécurité (appareils connectés avec « déconnecter », supprimer mon compte, télécharger mes données — une sauvegarde JSON existe déjà) ; À propos (version de l'appli).
- Rien n'est décidé. Règles inchangées : une étape à la fois, accord de Math avant de coder, branche puis « fusionne ».

## 2026-11-10 — Pastilles rouges : pas pour mes propres actions (PR #41, fusionnée)
- Constaté en navigateur avant correction : mon propre entretien allumait la pastille Historique ; un vélo ajouté n'allumait rien.
- Maintenant : toute modification faite par moi dans l'appli (requête POST/PUT/DELETE sur /api/, hors connexion/inscription/déconnexion/mot de passe) met derniereModifLocale ; pendant 15 s actualiserPastilles met à jour la mémoire sans allumer de pastille ni marquer de sortie « Nouveau ».
- Nouveau : la liste des vélos est surveillée (mémoire globale maillons_velos_vus) → pastille sur l'onglet Mon vélo (id reglages) si un vélo apparaît ailleurs ; rien si aucun vélo en commun (autre personne sur le même téléphone).
- Nouveau : au retour dans l'appli (visibilitychange) après plus d'une minute et sans fenêtre ouverte, chargerEtat() est relancé pour détecter le nouveau sans recharger la page.
- Limite : un ajout externe dans les 15 s suivant une modification de ma part n'allume rien. Test navigateur ajouté (échoue sur l'ancien code). Déploiement Render non vérifié depuis ici.

## 2026-11-10 — Galerie : défilement automatique avec fondu (PR #40, fusionnée)
- Les photos de la galerie sont empilées (une seule visible, opacity 0,9 s) ; changement automatique toutes les 4,5 s (variable delaiDiaporama), arrêté sous la souris/le doigt, désactivé si l'appareil demande moins d'animations (prefers-reduced-motion).
- Flèches, points cliquables et glissement au doigt changent de photo et relancent le minuteur. Rien changé côté serveur. Test navigateur adapté. Déploiement Render non vérifié depuis ici.

## 2026-11-10 — Galerie de 6 photos par vélo + flèche Mes réglages (PR #39, fusionnée ; #38 fermée, son commit y est inclus)
- Chaque vélo : photo principale (colonne photo, inchangée, sert à l'onglet Entretien et aux repères) + jusqu'à 5 photos en plus (nouvelle colonne velos.photos_galerie, liste JSON). 6 au maximum.
- Routes : GET/POST /api/velos/{id}/photos, DELETE /api/velos/{id}/photos/{position} (toutes avec controle_acces).
- Interface : galerie #galerieVelo en premier dans le corps de la ligne dépliée de Mes vélos, avant la fiche technique ; défilement, flèches, points, compteur ; ajout multiple ou depuis un lien ; croix de suppression. Vélo sans photo : la première ajoutée devient la principale ; CUBE : photo d'origine = première.
- Flèche de « Mes réglages vélo » alignée sur celle de la fiche technique (la règle #blocAjouterVelo .mr-titre est devenue #blocAjouterVelo > .mr-titre).
- Tests CI : navigateur (galerie) + serveur (photos). Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Le CUBE se modifie comme les autres vélos (PR #37, fusionnée)
- « Modifier la fiche » n'est plus grisé pour le CUBE (menu de Mes vélos) ; bouton « Modifier cette fiche » ajouté dans sa fiche technique (#btnModifierFicheCube). Même fenêtre que les autres vélos (PUT /api/velos/1, déjà permis côté serveur).
- Sous-titre de la fiche CUBE (#ficheCubeSousTitre) repris de marque/modèle/année seulement s'ils diffèrent des valeurs d'origine. Suppression du CUBE toujours interdite.
- Tests CI adaptés. Déploiement Render non vérifié depuis ici.

## 2026-11-09 — IA : commande et écran + lien Fiche technique (PR #36, fusionnée)
- La demande IA connaît ecran (« Commande et écran »), guide_chaine et jantes (synonymes acceptés : display, afficheur, commande et écran…), avec libellés et icônes dans la fiche des autres vélos.
- Menu d'un composant : « Fiche technique » lance toujours la recherche Google (nom + libellé + fiche technique), comme pour le CUBE, au lieu d'ouvrir le site source (qui reste affiché sous la carte).
- Non fait : liste LIBELLES_COMPOSANTS_VELO côté serveur (recherche web automatique) pas étendue. Tests CI adaptés + nouveau test. Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Personnes (administrateur) dans Mon compte (PR #35, fusionnée)
- Le bloc « Personnes » (visible seulement pour l'administrateur) est passé de l'onglet Mon vélo à la page #compte, sous « Se déconnecter ».
- Fonctionnement inchangé ; deux tests CI adaptés (ouverture sur #compte). Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Icône Mon compte dans l'en-tête (PR #34, fusionnée)
- Icône (cercle, tête, épaules) entre le kilométrage et l'engrenage ; elle ouvre la page #compte (identité, mot de passe, déconnexion), avec flèche retour.
- Le bloc « Mon compte » a quitté l'onglet Mon vélo. Mot de passe provisoire : redirection vers #compte.
- Fonctionnement du compte inchangé ; tests CI adaptés. Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Mes vélos : fiche technique et réglages dans chaque vélo (PR #33, fusionnée)
- La fiche technique et « Mes réglages vélo » sont déplacées par le JS dans la ligne du vélo affiché (réserve cachée #reserveFicheVelo quand tout est replié).
- Chaque ligne a une flèche à côté des trois petits points : déplie/replie. Un seul vélo déplié à la fois ; la flèche d'un autre vélo l'affiche et le déplie. Vélo affiché déplié au départ.
- Fonctionnement des blocs inchangé ; test CI de la liste étendu. Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Mes vélos : liste avec un menu par vélo (PR #32, fusionnée)
- Mon vélo > Mes vélos : une ligne par vélo (nom, type, pastille « Affiché »), toucher la ligne affiche le vélo.
- Chaque ligne a ses trois petits points : fiche, photo (fichier/lien/supprimer), repères, suppression. Sur un vélo non affiché, le menu l'affiche d'abord. CUBE : fiche et suppression grisées.
- Le menu du haut de la carte ne garde que « Ajouter un vélo » (zone ajoutVeloMenuZone).
- Tests CI mis à jour + nouveau test de la liste. Déploiement Render non vérifié depuis ici.

## 2026-11-09 — Essai de Math confirmé : la réponse de ChatGPT est lue
- Math a confirmé en ligne (après avoir actualisé l'appli) que la recherche avec l'IA lit bien la réponse de ChatGPT (PR 30 et 31). Un premier « ça ne marche pas » venait d'une page non actualisée.

## 2026-11-09 — PR 31 fusionnée : réponse de ChatGPT copiée depuis le chat (texte « habillé »)
- Cause trouvée avec la vraie réponse de Math : copiée depuis le chat (pas depuis le bloc de code), elle contenait des espaces écrits &#x20;, des barres obliques inverses en fin de ligne et devant : / . *. Ces habillages sont défaits avant la lecture (essai sur sa vraie réponse : 23 composants lus, 3 tailles de tige de selle à choisir).
- Sur GitHub (main). Testé : navigateur local (vraie réponse + test synthétique ajouté au CI) et tests automatiques GitHub, passés.
- Non vérifié d'ici : Render, et l'essai de Math après mise à jour.

## 2026-11-09 — PR 30 fusionnée : réponse de ChatGPT lue plus tolérantement (recherche avec l'IA)
- Sur GitHub (main) : la réponse collée est nettoyée (renvois de sources ChatGPT, virgules en trop, commentaires, guillemets courbes), le bloc JSON est retrouvé même entouré de texte, les valeurs écrites autrement sont reconnues (année en texte, « VTT électrique », « Tige de selle »). La demande copiée dit à l'IA de ne pas mettre de renvois de sources. Aucun texte de la réponse n'est exécuté.
- Cause exacte de l'échec de Math avec ChatGPT : non connue (message d'erreur non transmis) ; les défauts habituels de ChatGPT ont été simulés en test.
- Fichier de tests : le test de mise à niveau d'une base prend maintenant comme « ancien code » le commit 14353c9 (avant la fusion de l'inscription sur invitation) au lieu de main.
- Testé : navigateur local et tests automatiques GitHub, passés. Non vérifié d'ici : Render et un vrai essai avec ChatGPT.

## 2026-11-04 — NOUVELLE TÂCHE (pas commencée côté code) : plusieurs personnes, chacune avec son profil et ses vélos
- **Confirmé par Math (04/11/2026, ~18h40) : c'est bien « un code secret par personne ».** L'entrée « compte Google » de 18h35 (juste en dessous) est annulée.
- Demande de Math (04/11/2026, ~15h09) : faire profiter 5 à 6 personnes de l'appli, chacune avec son profil et ses vélos. **Choix de Math : un code secret par personne** (options proposées : code par personne, nom + mot de passe, lien personnel).
- État constaté par Claude en lisant `main.py` et `db.py` : un seul code d'accès commun (`CODE_ACCES`, en-tête `X-Code-Acces`, vérifié par `verifier_auth`, appelée par une quarantaine de routes `/api/...`) ; les vélos sont dans la table `velos` mais sans propriétaire ; `composants` et `sorties` ont un `velo_id`, `historique` passe par `composant_id`, `mes_reglages_velo` par `velo_id` ; tables communes à tous : `reglages` et `mes_reglages` ; `sorties.debut` est UNIQUE pour toute la base (deux personnes ne pourraient pas importer la même sortie) ; `/api/sauvegarde` exporte tout ; les favoris sont gardés sur le téléphone.
- Plan proposé, à valider **une étape à la fois** avec Math :
  1. Base de données : table des personnes (nom, e-mail facultatif, administrateur), propriétaire sur chaque vélo (colonne `velos.personne_id`, par défaut 1), tout l'existant rattaché à Math (personne 1). **Ajouts seulement, rien ne change à l'écran ni dans les routes.** (Le code chiffré de chaque personne arrive à l'étape 2 ; `sorties.debut` unique par personne et réglages par personne passent à l'étape 3 : inutiles tant qu'il n'y a qu'une personne, et modifier une contrainte d'unicité demande de reconstruire la table, ce qu'on évite de faire sans besoin.)
  2. Connexion : le code saisi identifie la personne ; le code actuel devient celui de Math.
  3. Cloisonnement : chaque route ne lit et ne modifie que les vélos, composants, sorties, historique et photos de la personne connectée (sauvegarde, imports GPX/Strava inclus).
  4. Écran pour Math (dans Paramètres) : ajouter une personne, créer ou changer son code.
  5. Tests (dont un test où une personne ne voit jamais les données d'une autre), PR depuis une branche `reprise/2026-11-04-multi-utilisateurs`, accord de Math avant toute fusion. **Sauvegarde de la base Neon avant tout déploiement**, déploiement seulement avec son accord.
- À confirmer avec Math : que son code actuel devienne le sien (et qu'il soit le seul à créer les autres personnes) ; que les favoris restent sur chaque téléphone.
- Rien n'est commencé : aucune branche, aucun changement de code ni de données, aucune opération Neon.
- **05/11/2026 : ÉTAPE 1 TERMINÉE SUR LA BRANCHE, NON FUSIONNÉE.** Math a dit « ok » (~06h36) et a demandé que la connexion Google/e-mail reste possible plus tard (d'où la case e-mail facultative).
  - Enregistré sur GitHub : branche `reprise/2026-11-04-multi-utilisateurs`, commit `035b714b83aab8274e7a6ee7e1e4989f8454de23` (partie de `main` au commit `2aa6657`). Fichiers : `main.py` (+36 lignes, aucune supprimée, aucun backslash) et `.github/workflows/maillons-check.yml` (+93 lignes, nouveau test). Pas de PR ouverte, **rien fusionné dans `main`, rien déployé**.
  - Contenu : table `personnes` (id, nom, e-mail facultatif et unique, `est_admin`, `actif`, `cree_le`) ; personne 1 = Math, administrateur ; colonne `velos.personne_id` (défaut 1) ; tous les vélos existants et ceux créés par l'appli actuelle appartiennent à Math. Ajouts seulement, aucune route modifiée, rien de changé à l'écran. Seul effet visible : l'export `/api/sauvegarde` contiendra un champ `personne_id` de plus dans chaque vélo.
  - Testé : (1) CI GitHub de la branche, run `41975407032`, **succès** ; le nouveau test « table des personnes et propriétaire des vélos » a tourné et réussi sur **SQLite et sur PostgreSQL** (base neuve, simulation d'ancienne base avec comparaison de toutes les autres tables avant/après, deux redémarrages, nom conservé, e-mail unique, numérotation de la personne suivante). (2) Claude en local, SQLite seulement, avec de fausses coquilles FastAPI (FastAPI n'est pas installable dans son espace de travail) : base neuve, copie d'ancienne base fabriquée par la version de `main`, redémarrages répétés, tout est passé. Un premier essai local avait échoué à cause du test lui-même (mise à niveau d'un 2e vélo créé à la main, comportement déjà présent dans l'ancien code, confirmé par un témoin sans ma modification).
  - **Non testé** : l'appli complète dans un navigateur après cette étape (rien n'a changé à l'écran, mais non vérifié visuellement), Render, Neon réel, téléphone de Math.
  - **Avant toute mise en ligne** : la migration s'exécutera au démarrage sur la base Neon réelle ; Math doit faire une sauvegarde Neon avant. Accord explicite de Math requis pour fusionner dans `main` et pour déployer.
  - **Confirmé par Math (05/11/2026, ~06h47, « Ok »)** : son code actuel (`CODE_ACCES` dans Render) devient le sien ; lui seul crée les autres personnes ; les favoris restent sur le téléphone de chacun.
  - **ÉTAPE 2 TERMINÉE SUR LA BRANCHE, NON FUSIONNÉE (05/11/2026)**, sur la même branche `reprise/2026-11-04-multi-utilisateurs` (la PR unique viendra à la fin des étapes). Périmètre : `verifier_auth` (seul point de contrôle, 42 appels, résultat aujourd'hui ignoré) reconnaît la personne et renvoie son numéro ; le code de Math (`CODE_ACCES`) reste inchangé et vaut la personne 1 ; deux colonnes `personnes.code_sel` et `personnes.code_hash` pour les codes des autres (jamais en clair) ; fonction `definir_code_personne` (refuse un code déjà pris, ou égal à celui de Math, ou trop court). Choix technique : empreinte SHA-256 salée, pas PBKDF2, car le navigateur renvoie le code à CHAQUE requête (en-tête) : un calcul lent ralentirait toute l'appli ; c'est acceptable parce que les codes seront générés au hasard par l'appli (étape 4), pas choisis par les gens. **Aucune route ne change, rien ne change à l'écran, personne ne voit encore de séparation des données : ne créer aucun code pour une autre personne tant que l'étape 3 (cloisonnement) n'est pas en ligne.**
  - Enregistré sur GitHub : branche `reprise/2026-11-04-multi-utilisateurs`, commit `248208c0c17effdfd754eefa44e79376fe3402a4` (au-dessus de l'étape 1, `035b714`). Fichiers : `main.py` (+101 / −4 : les 4 lignes retirées sont l'ancien corps de `verifier_auth`, remplacé ; aucun backslash ajouté) et `.github/workflows/maillons-check.yml` (+131, nouveau test). Pas de PR, **rien fusionné dans `main`, rien déployé**.
  - Contenu : `verifier_auth` renvoie le numéro de la personne (1 avec `CODE_ACCES`, comportement identique pour Math, y compris 401 si faux et 503 si non réglé) ; `trouver_personne_par_code` ; `definir_code_personne` (refuse : personne 1, moins de 8 caractères, code de Math, code déjà pris, personne inconnue) ; colonnes `personnes.code_sel` et `personnes.code_hash` ; une personne désactivée (`actif = 0`) est refusée. Aucune route modifiée, rien à l'écran. **Aucun code n'est créé pour personne** (la création arrive à l'étape 4).
  - Testé : (1) CI GitHub, run `41976471307`, **succès** ; le nouveau test « le code identifie la personne » a réussi sur **SQLite et PostgreSQL** (bon et mauvais codes, code jamais en clair dans la base, refus des codes invalides ou déjà pris, personne désactivée, une vraie route `obtenir_velos` avec bon et mauvais code, redémarrage, mise à niveau d'une base de l'étape 1 sans les colonnes). (2) Claude en local, SQLite seulement, avec de fausses coquilles FastAPI : même test, réussi ; deux sabotages volontaires du code (reconnaissance des autres personnes retirée ; refus du code déjà pris retiré) ont bien fait échouer le test, donc il détecte les vrais défauts ; test de l'étape 1 relancé, toujours réussi.
  - **Non testé** : l'écran de connexion dans un navigateur avec cette version, Render, Neon réel, téléphone de Math. Les nouvelles colonnes s'ajouteront au démarrage sur la base Neon réelle : **sauvegarde Neon par Math avant toute mise en ligne**. Accord explicite de Math requis pour fusionner et déployer.
  - **Rappel de sécurité** : tant que l'étape 3 n'est pas faite, une personne qui aurait un code verrait TOUS les vélos et sorties. Ne pas déployer les étapes 1-2 puis créer des codes avant l'étape 3 ; idéalement tout est mis en ligne ensemble (étapes 1 à 4).
  - **Math a dit « Ok » pour l'étape 3 (05/11/2026, ~07h00).** Claude l'a découpée en 4 sous-étapes, testées et enregistrées une par une sur la même branche (pas de fusion, pas de déploiement) :
    - **3a (TERMINÉE SUR LA BRANCHE, NON FUSIONNÉE)** : tout vélo demandé doit appartenir à la personne connectée, sinon 404 « Vélo introuvable » (on ne révèle pas qu'il existe). Nouvelle fonction `controle_acces(x_code_acces, velo_id)` à la place de `verifier_auth` dans les routes qui reçoivent un `velo_id` (le reste du code limite déjà pièces, interventions et sorties au vélo : `WHERE id = ? AND velo_id = ?`). Aussi : liste des vélos et création (propriétaire = la personne ; retrouver le vélo créé par son id et non plus par son nom, risque de confusion entre deux personnes), sauvegarde limitée aux vélos de la personne, import de sortie (vélo choisi automatiquement parmi les siens ; détection de doublon limitée à la personne), « affecter la sortie à un autre vélo » (destination à elle). Garde-fou ajouté aux tests : toute nouvelle route doit soit contrôler le vélo, soit figurer sur une liste explicite ; et un test fait appeler chaque route par la personne 2 sur le vélo de Math : réponse attendue 404 partout. Les 10 tests existants qui remplacent `verifier_auth` par `lambda _code: None` passent à `lambda _code: 1` (la personne 1).
      - Résultat 3a (05/11/2026) : branche `reprise/2026-11-04-multi-utilisateurs`, commits `3e889fe1ceef2c638843250b988ab727af04a96f` (3a) et `f3bcaf678e3030e862864a4499d43b15b0899424` (adaptation d'un ancien test), au-dessus de l'étape 2 (`248208c`). Fichiers : `main.py` et `.github/workflows/maillons-check.yml`. Aucun backslash ajouté dans `main.py`. Pas de PR, **rien fusionné dans `main`, rien déployé**.
      - Reprise : la phase précédente (~07h04) avait laissé des modifications de `main.py` non enregistrées (les contrôles de vélo) et le relais ci-dessus ; Claude les a relues en entier avant de les garder, puis a terminé 3a : ajout de `controle_acces` à 35 routes ; 7 routes restent sur `verifier_auth` seul, volontairement (liste des vélos, création, sauvegarde, recherche de fiche, photo depuis un lien, réglages globaux `/api/reglages` en lecture et écriture = sous-étape 3b). Correction trouvée à la relecture : la sauvegarde retrouve aussi l'historique par la pièce (comme « ce qui serait effacé avec un vélo »), pour qu'une ligne d'historique sans `velo_id` ne disparaisse pas de la sauvegarde de Math.
      - Tests ajoutés : (1) garde-fou : le test lit `main.py` ; toute route sans `controle_acces` doit figurer sur la liste explicite `SANS_CONTROLE_DE_VELO` (avec sa raison), sinon il échoue ; (2) isolation : la personne 2 et la personne 3 (sans vélo) appellent chacune des 35 routes sur le vélo de Math, réponse attendue « Vélo introuvable. » (404) partout, et Math n'est jamais refusé sur son propre vélo ; (3) données réelles : deux vélos de même nom chez deux personnes, import automatique chez la bonne personne, listes de sorties, déplacement de sortie vers le vélo d'autrui refusé, sauvegarde et pastilles « à vérifier » limitées à la personne, suppression du vélo de l'un sans effet sur l'autre. Les 10 anciens tests qui remplacent `verifier_auth` renvoient maintenant la personne 1. Un ancien test de présence de texte dans `main.py` a été adapté (la règle de doublon d'import est « par personne », `WHERE s.debut = ? AND v.personne_id = ?`).
      - Testé : CI GitHub, run `42018500624` sur `f3bcaf6`, **succès, 36 étapes réussies, 0 ignorée** ; le test d'isolation a réussi sur **SQLite et PostgreSQL**. Un premier run (`42018048545`) avait échoué sur l'ancien test de présence, corrigé. En local (SQLite, fausses coquilles FastAPI) : mêmes tests réussis, et 5 sabotages volontaires (route sans contrôle ; contrôle sans propriétaire ; liste des vélos de tout le monde ; sauvegarde de toutes les sorties ; import automatique chez n'importe qui) sont tous détectés.
      - **Non testé** : l'écran dans un navigateur avec une personne autre que Math (3d), Render, Neon réel, téléphone. **Limites connues, à traiter dans les sous-étapes suivantes** : (3b, fait ensuite : voir ci-dessous) `/api/reglages` et le bloc `reglages` de la sauvegarde étaient communs à tous ; (3c) `sorties.debut` est encore UNIQUE dans toute la base, donc si deux personnes importent le même fichier GPX, la deuxième est bloquée par la base (le test ne le couvre pas) ; (3d) le navigateur part du vélo n° 1 : une personne autre que Math y recevrait « introuvable ». **Ne rien déployer ni créer de code pour une autre personne avant 3d.**
    - **3b (TERMINÉE SUR LA BRANCHE, NON FUSIONNÉE ; Math a dit « Ok » le 05/11/2026 ~12h32)** : réglages d'usure par personne (terrain route/mixte/chemin/sentier et poids du dénivelé). Nouvelle table `reglages_personne` (personne, clé, valeur) ; **Math garde la table `reglages` actuelle, rien n'est déplacé ni modifié**, donc ses valeurs ne changent pas. Une autre personne démarre avec les valeurs par défaut et enregistre les siennes. `lire_reglages(cursor, personne_id)` ne lit que les 5 réglages connus (jamais les marqueurs techniques de mise à niveau, qui restent dans `reglages` et ne sont à personne). Routes concernées : `GET/POST /api/reglages`, `/api/etat`, `/api/sorties` (liste) et le bloc `reglages` de `/api/sauvegarde`. Même branche, pas de fusion, pas de déploiement.
      - Résultat 3b : branche `reprise/2026-11-04-multi-utilisateurs`, commit `3e77f8f5cde4503c205772b38b33abb1bafa6344` (au-dessus de 3a, `f3bcaf6`). Fichiers : `main.py` (+42 / −16, aucun backslash ajouté) et `.github/workflows/maillons-check.yml`. Pas de PR, **rien fusionné dans `main`, rien déployé**. Contenu : table `reglages_personne` (personne, clé, valeur) ; `lire_reglages(cursor, personne_id=1)` : Math lit `reglages` comme avant, les autres lisent `reglages_personne` (défauts si rien d'enregistré) ; `POST /api/reglages` écrit dans la table de la personne ; `/api/etat`, la liste des sorties et le bloc `reglages` de la sauvegarde utilisent les réglages de la personne connectée.
      - Testé : CI GitHub, run `42020017397` sur `3e77f8f`, **succès, 42 étapes réussies, 0 ignorée** ; le test d'isolation étendu a réussi sur **SQLite et PostgreSQL** (valeurs par défaut pour une nouvelle personne ; l'écriture d'un ami ne touche ni les réglages de Math ni sa table `reglages` ; 5 lignes par personne sans doublon après réécriture ; aucun marqueur technique exposé ; effet réel : le coefficient d'usure des sorties de l'ami change, celui des sorties de Math non ; sauvegarde par personne). En local (SQLite, fausses coquilles FastAPI) : mêmes tests réussis ; 4 sabotages volontaires (tout le monde lit la table de Math ; l'écriture d'un ami modifie celle de Math ; liste des sorties sans la personne ; sauvegarde des réglages de Math) tous détectés ; tests des étapes 1 et 2 relancés, réussis.
      - **Non testé** : navigateur avec une autre personne que Math, Render, Neon réel, téléphone. Nouvelle table `reglages_personne` créée au démarrage sur Neon réel : **sauvegarde Neon par Math avant toute mise en ligne**. Reste : 3c (unicité des sorties) et 3d (écran). Ne rien déployer ni créer de code pour une autre personne avant 3d.
    - **3c (FAIT sur la branche, 05/11/2026, NON fusionné, Math avait dit « Ok »)** : l'heure de départ d'une sortie n'est plus unique dans toute la base mais par vélo : index unique (`velo_id`, `debut`) nommé `sorties_velo_debut`. Le doublon d'import reste refusé par personne par la route (`WHERE s.debut = ? AND v.personne_id = ?`, 409). **PostgreSQL** : le vrai nom de l'ancienne contrainte est lu dans `pg_constraint` (pas supposé) puis supprimé. **SQLite** : reconstruction de la table `sorties` (lignes, numéros et suite automatique conservés). **Base neuve** : table sans `UNIQUE` sur `debut`. Fonction `unicite_sorties_par_velo` appelée dans `init_db`.
      - Branche `reprise/2026-11-04-multi-utilisateurs`, commits `86e5daf` (code + tests) et `5a4825e` (correction du test PostgreSQL : un refus peut sauter un numéro automatique ; ce n'était pas un défaut du code). **Tests GitHub Actions réussis : run `42091284861`, 43 étapes réussies, 0 ignorée**, dont « heure de départ unique par vélo » sur SQLite ET PostgreSQL (mise à niveau d'une ancienne base avec lignes et numéros inchangés, deux personnes qui importent le même fichier, même personne deux fois refusée) et le cloisonnement (35 routes) sur les deux moteurs. Un premier run `42090845830` avait échoué uniquement sur ce point de test PostgreSQL.
      - **Non testé** : Render, Neon réel (aucune opération de Claude sur Neon), téléphone, navigateur avec une autre personne que Math. **Sauvegarde Neon par Math OBLIGATOIRE avant toute mise en ligne** : c'est la seule sous-étape qui modifie une règle d'une table existante en production. Reste : 3d (écran : le navigateur part du vélo n° 1), 4 (écran d'administration des codes), 5 (tests complets, fusion et déploiement seulement avec l'accord explicite de Math). Ne rien déployer ni créer de code pour une autre personne avant 3d.
    - **3d (FAIT sur la branche, 05/11/2026, NON fusionné, Math avait dit « Ok »)** : écran adapté à chaque personne, apparence inchangée. (1) La vérification du code à l'ouverture (bouton Valider et réouverture avec code en mémoire) utilise `/api/velos` au lieu de `/api/etat?velo_id=1` qui répondait « introuvable » (donc « Code incorrect ») à toute personne autre que Math. (2) Le serveur refuse de supprimer le dernier vélo d'une personne (400 « C'est ton dernier vélo… »). (3) Sans changement : `chargerVelos` choisit déjà le premier vélo de la personne si le vélo mémorisé n'est pas le sien.
      - Branche `reprise/2026-11-04-multi-utilisateurs`, commit `7c269c6` (`main.py` +14/−2, workflow +89). **Tests GitHub Actions réussis : run `42101213659`, 44 étapes réussies, 0 ignorée.** Nouveau test en vrai navigateur (Chromium, serveur simulé) : une personne autre que Math saisit son code et arrive sur son vélo ; réouverture avec code en mémoire et vélo n° 1 mémorisé ; mauvais code refusé. Vérifié en local qu'il ÉCHOUE sur l'ancien code. Test serveur : le dernier vélo d'une personne n'est pas supprimable (vérifié en local par altération volontaire du code).
      - **Non testé** : vraie appli sur Render/Neon, téléphone, navigateur avec un vrai serveur et une vraie autre personne (le serveur est simulé dans le test navigateur). Aucun backslash ajouté dans `main.py`. **Reste** : étape 4 (écran d'administration pour Math : ajouter une personne, générer/changer/désactiver son code ; création d'un premier vélo en même temps ; afficher le nom de la personne connectée), étape 5 (tests complets, sauvegarde Neon par Math, fusion et déploiement SEULEMENT avec son accord explicite). Ne rien déployer ni créer de code pour une autre personne avant l'étape 4.
    - **4 (FAIT sur la branche, 06/11/2026, NON fusionné, Math avait dit « Ok »)** : écran d'administration, visible seulement pour Math, dans Réglages (bloc « Personnes »). Serveur (réservé à l'administrateur, sinon 403) : `GET /api/personnes`, `POST /api/personnes` (ajoute une personne ET son premier vélo ; code aléatoire lisible `xxxx-xxxx-xxxx` affiché UNE SEULE FOIS ; nom en double refusé 409), `POST /api/personnes/{id}/nouveau-code`, `POST /api/personnes/{id}/actif` (le code d'une personne désactivée cesse de marcher aussitôt, ses données sont gardées). Math (n° 1) ne peut être ni désactivé ni avoir son code changé ici (il se règle dans Render). `GET /api/moi` (nom + administrateur ou non). Le code n'est gardé que sous forme d'empreinte. `creer_velo` découpé : `inserer_velo` sert aussi au premier vélo d'une nouvelle personne.
      - Branche `reprise/2026-11-04-multi-utilisateurs`, commit `635217c` (`main.py` env. +460, workflow env. +265). **Tests GitHub Actions réussis : run `42177199891`, 46 étapes réussies, 0 ignorée**, dont : administration SQLite ET PostgreSQL (vérifiée en local par 3 altérations volontaires du code : contrôle administrateur retiré, désactivation ignorée, ancien code toujours valable), écran Personnes en vrai navigateur (serveur simulé), les 10 anciens tests navigateur relancés en local, garde-fou des routes mis à jour (nouvelles routes listées avec leur raison).
      - **Non testé** : vraie appli sur Render/Neon, téléphone, vrai serveur avec vrai navigateur (le serveur est simulé dans les tests navigateur). Aucun backslash ajouté dans `main.py`. Aucun code créé pour une vraie personne, rien déployé. **Reste : étape 5** (relecture d'ensemble, sauvegarde de Neon par Math, fusion dans `main` puis déploiement Render SEULEMENT avec son accord explicite ; ensuite il crée lui-même les personnes depuis Réglages > Personnes et essaie avec un vrai code sur son téléphone).
    - **5 (EN COURS, 06/11/2026 ~13h50, Math a dit « Ok »)** : relecture d'ensemble faite, mise en ligne PAS encore faite. Constats : (a) une fusion de la branche dans `main` se ferait sans conflit (testé sans valider) ; `main.py`, `db.py`, `gpx_import.py` n'ont pas été modifiés sur `main` depuis le début du chantier (seul ce fichier relais l'a été), donc rien n'a disparu côté ChatGPT ; (b) code d'accès : comparaison à durée constante, tous les codes examinés à chaque requête, codes aléatoires de 12 caractères, 0,5 s d'attente sur un code faux, aucune limite de tentatives (accepté : codes longs aléatoires) ; (c) les 48 routes passent toutes par le garde-fou automatique ; revérifié à la main : déplacement d'une sortie vers un autre vélo (vélo de destination obligatoirement à la même personne), sauvegarde (filtrée, repli sur l'ancienne table réservé à Math) ; (d) retour en arrière possible : les ajouts de base sont des ajouts (tables/colonnes) et la seule règle changée est assouplie, donc l'ancienne version de l'appli refonctionnerait sur la base migrée (les données des autres personnes lui seraient simplement invisibles) ; (e) ajout d'un test de bout en bout par le vrai serveur web (commit `18d8ff1`, **run `42219746722`, 47 étapes réussies, 0 ignorée**, SQLite ET PostgreSQL) : Math crée Julie, Julie entre avec son code, ne voit que ses vélos, ne peut rien administrer, nouveau code, désactivation, réactivation.
      - **Reste, dans cet ordre** : 1) Math sauvegarde Neon (branche Neon = copie instantanée) et le confirme ; 2) accord explicite de Math pour fusionner dans `main` (Render redéploie ensuite depuis GitHub) ; 3) Math attend la fin du déploiement, rouvre l'appli, vérifie que ses vélos et sorties sont là, puis crée une personne dans Réglages > Personnes. **Non testé** : Render, Neon réel, téléphone.
    - **MISE EN LIGNE (06/11/2026 ~14h05, accord explicite de Math « ok fusionne » à 13h55)** : sauvegarde Neon faite par Math à 13h53 (branche Neon `sauvegarde-avant-profils-2026-11-06`, copie de `production`, qui EXPIRE le 07/11/2026 à 13h53 sauf si Math retire l'expiration). Branche `reprise/2026-11-04-multi-utilisateurs` fusionnée dans `main` (commit de fusion `323681e`, poussé). `main.py`, `db.py`, `gpx_import.py` et le workflow de `main` sont identiques, octet pour octet, à la branche testée au run `42219746722` (47 étapes réussies, 0 ignorée) ; vérifié par `git diff` vide + compilation. Les tests GitHub ne tournent pas sur `main` (seulement sur `reprise/**` et les demandes de fusion) : c'est normal. Render redéploie depuis `main`.
      - **À vérifier par Math, après la fin du déploiement Render** : (1) l'appli s'ouvre avec SON code, ses vélos, kilomètres, sorties et historique sont là ; (2) Réglages > bloc « Personnes » visible ; (3) création d'une première personne, test de son code sur un autre navigateur ou en navigation privée ; (4) la sortie GPX importée par deux personnes n'est plus refusée. **Non vérifié par Claude** : Render, Neon réel, téléphone. En cas de problème : ne rien supprimer ; l'ancienne version de l'appli refonctionne sur la base migrée ; la branche Neon de sauvegarde est la copie d'avant migration. Branche `reprise/2026-11-04-multi-utilisateurs` conservée sur GitHub.
    - **Vérification de Math après la mise en ligne (06/11 18h41 puis 07/11 07h15)** : « Pour le moment ça fonctionne » (son appli en ligne). Non détaillé : vélos, km, sorties.
    - **Suppression d'une personne (FAIT sur la branche `reprise/2026-11-06-supprimer-personne`, NON fusionnée, demande de Math « permets-moi de supprimer un compte »)** : `POST /api/personnes/{id}/supprimer`, réservé à l'administrateur ; efface la personne, ses vélos, pièces, historique, sorties, réglages (`effacer_donnees_velo`, fonction commune avec la suppression d'un vélo) ; refuse Math (n° 1), un administrateur et le vélo principal ; une personne désactivée peut être supprimée ; le prénom redevient libre. Bouton « Supprimer » avec confirmation « sans retour possible » dans Réglages > Personnes. Aucune migration de base : pas de nouvelle sauvegarde Neon obligatoire (la branche Neon de sauvegarde du 06/11 expire le 07/11 à 13h53).
      - Commit `e1784b4`. **Tests GitHub Actions réussis : run `42346242544`, 47 étapes réussies, 0 ignorée** (SQLite ET PostgreSQL pour le serveur et le vrai serveur web ; navigateur avec confirmation acceptée puis refusée ; garde-fou des routes mis à jour). Vérifié en local par 4 altérations volontaires du code (oubli des sorties, oubli des réglages de la personne, suppression de Math possible, suppression des vélos d'autres personnes) : toutes détectées. Les 10 anciens tests navigateur repassent. Aucun backslash ajouté. Le code serveur (route + `effacer_donnees_velo`) avait été écrit par une session précédente et laissé non enregistré dans le dossier de travail ; relu en entier, conservé.
      - **Reste** : accord explicite de Math pour fusionner dans `main` (Render redéploie ensuite) ; puis Math teste avec une personne « Test 1 » créée puis supprimée. **Non testé** : Render, Neon réel, téléphone.
    - **MISE EN LIGNE de la suppression d'une personne (07/11/2026 ~07h25, accord explicite de Math « ok » après « ok, fusionne » proposé)** : branche `reprise/2026-11-06-supprimer-personne` fusionnée dans `main` (commit `fb9ed0d`, poussé). Conflit uniquement sur ce fichier relais, résolu en gardant la version de `main`. `main.py` et le workflow identiques, octet pour octet, à la branche testée (run `42346242544`, 47 étapes réussies, 0 ignorée) ; compilation OK. Aucune migration de base, pas de sauvegarde Neon supplémentaire. Render redéploie depuis `main`. **À vérifier par Math après le déploiement** : bouton « Supprimer » visible dans Réglages > Personnes ; créer « Test 1», entrer avec son code, puis le supprimer et constater que son code ne marche plus. **Non vérifié par Claude** : Render, Neon réel, téléphone.
    - **Vérification de Math (07/11 07h34)** : la suppression d'une personne « ça marche » en ligne.
    - **Renommer une personne (FAIT sur la branche `reprise/2026-11-07-renommer-personne`, NON fusionnée, demande de Math)** : bouton « Renommer » sur chaque ligne de Réglages > Personnes (Math compris). `POST /api/personnes/{id}/renommer` {nom}, réservé à l'administrateur ; espaces nettoyés, 1 à 60 caractères, refus (409) d'un nom déjà pris par une AUTRE personne (majuscules ignorées, changer la casse de son propre nom est permis) ; ne change que le nom (code, vélos et données intacts). Aucune migration de base.
      - Commit `c6a3d28`. **Tests GitHub Actions réussis : run `42347865791`, 47 étapes réussies, 0 ignorée** (serveur SQLite ET PostgreSQL, vrai serveur web, navigateur : renommer, annuler, même nom, nom déjà pris, Math ; garde-fou des routes mis à jour). 3 altérations volontaires du code détectées en local (nom d'une autre personne accepté, tout le monde renommé, contrôle administrateur retiré). Les 10 anciens tests navigateur repassent. Aucun backslash ajouté. **Reste** : accord explicite de Math pour fusionner dans `main`. **Non testé** : Render, Neon réel, téléphone.
    - **MISE EN LIGNE de « Renommer une personne » (07/11/2026 ~07h45, accord explicite de Math « ok » après « ok, fusionne » proposé)** : branche `reprise/2026-11-07-renommer-personne` fusionnée dans `main`, sans conflit. `main.py` et le workflow identiques, octet pour octet, à la branche testée (run `42347865791`, 47 étapes réussies, 0 ignorée) ; compilation OK. Aucune migration de base. Render redéploie depuis `main`. **À vérifier par Math après le déploiement** : bouton « Renommer » sur chaque ligne de Réglages > Personnes ; renommer une personne de test, vérifier que son code marche toujours. **Non vérifié par Claude** : Render, Neon réel, téléphone.
    - **Message de bienvenue (FAIT sur la branche `reprise/2026-11-07-bienvenue`, NON fusionné, demande de Math)** : demande de graphisme, fonctionnement inchangé. Une ligne « Bienvenue <nom> » sous le titre « Maillons » (couleur d'accent, une seule ligne, coupée par « … » si le nom est long) ; le nom vient de `GET /api/moi` (existant), affiché avec `textContent` (jamais interprété comme du HTML) ; mis à jour tout de suite quand Math se renomme ; masqué tant qu'on n'est pas connecté. Aucune modification du serveur ni de la base. Rendu vérifié par captures d'écran (téléphone 390 px, nom court ; 320 px, nom très long : aucun débordement).
      - Commit `672a54d`. **Tests GitHub Actions réussis : run `42348665672`, 47 étapes réussies, 0 ignorée** (tests navigateur : nom court, nom long + HTML sur petit écran, mauvais code, renommage de Math). 3 altérations volontaires détectées en local (nom lu comme du HTML, message qui ne suit pas le renommage, plus de coupure « … »). Les 10 anciens tests navigateur repassent. Aucun backslash ajouté. **Reste** : accord explicite de Math pour fusionner dans `main`. **Non testé** : Render, Neon réel, vrai téléphone.
    - **MISE EN LIGNE du message de bienvenue (07/11/2026 ~19h, accord explicite de Math « ok fusionne »)** : branche `reprise/2026-11-07-bienvenue` fusionnée dans `main`, sans conflit. `main.py` et le workflow identiques, octet pour octet, à la branche testée (run `42348665672`, 47 étapes réussies, 0 ignorée) ; compilation OK. Apparence seulement, aucune migration de base. Render redéploie depuis `main`. **À vérifier par Math après le déploiement** : « Bienvenue <son nom> » sous « Maillons » en haut ; chez une personne de test, son propre prénom. **Non vérifié par Claude** : Render, Neon réel, vrai téléphone.
    - **Vérification de Math (08/11 09h23)** : le message de bienvenue « ça marche ».
    - **NOUVEAU CHANTIER : inscription et connexion par e-mail + mot de passe (PLAN, 08/11/2026 ~09h30, rien de codé)** : demande de Math : écran d'accueil façon applis courantes, « S'inscrire » (formulaire de création de profil) la première fois, « Se connecter » les fois suivantes. **Décisions de Math (réponses du 08/11)** : (1) inscription **sur invitation** : un code d'invitation donné par Math ouvre l'accès au formulaire ; (2) connexion **par e-mail + mot de passe choisi** ; (3) le formulaire demande : code d'invitation, prénom, e-mail, mot de passe + confirmation du mot de passe, type de vélo, nom du vélo, date d'achat. **Choix de Claude à confirmer avec Math** : code d'invitation à usage unique, valable 7 jours, généré par Math (Réglages > Personnes > Inviter), listé et annulable ; sessions = jeton aléatoire (empreinte en base) envoyé dans le même en-tête `x-code-acces` pour NE PAS toucher aux 48 routes cloisonnées ; ancien code d'accès (Math via Render, personnes déjà créées par Math) conservé, via un lien discret « Se connecter avec un code d'accès » ; mot de passe : 8 caractères minimum, stocké en PBKDF2 avec sel ; blocage temporaire après 5 échecs ; bouton « Se déconnecter » et « Changer mon mot de passe » ; « mot de passe oublié » : AUCUN envoi d'e-mail possible (pas de service d'envoi), Math réinitialise (mot de passe provisoire affiché une fois). Connexion Google : toujours possible plus tard.
      - **Étapes prévues (une à la fois, accord de Math avant chacune)** : A) serveur : tables/colonnes (invitations, sessions, mot de passe), inscription, connexion, déconnexion, changement et réinitialisation du mot de passe, limite d'essais ; tests SQLite + PostgreSQL + vrai serveur web. B) écran d'accueil : « S'inscrire » / « Se connecter », formulaire, déconnexion ; tests navigateur. C) administration : Inviter, liste/annuler les invitations, réinitialiser un mot de passe ; tests. D) tests d'ensemble, **sauvegarde Neon obligatoire par Math** (nouvelles tables et colonnes), fusion et déploiement SEULEMENT avec son accord. Branche de travail à créer : `reprise/2026-11-08-inscription`. Rien n'est déployé.
      - **Étape A (TERMINÉE ET TESTÉE sur GitHub, 08/11/2026 ~10h50)** : tout le SERVEUR, sans écran. Nouvelles colonnes sur `personnes` (mot de passe PBKDF2 avec sel, mot de passe provisoire, échecs de connexion, blocage), tables `sessions` (jeton aléatoire, seule l'empreinte est gardée, 90 jours) et `invitations` (code à usage unique, 7 jours, empreinte seule, annulable). Routes : `POST /api/inscription`, `POST /api/connexion`, `POST /api/deconnexion`, `POST /api/mot-de-passe`, administrateur : `POST/GET /api/invitations`, `POST /api/invitations/{id}/annuler`, `POST /api/personnes/{id}/reinitialiser-mot-de-passe`. `verifier_auth` accepte en plus les jetons de session (même en-tête `x-code-acces` : les 48 routes cloisonnées ne changent pas). Les écrans (étapes B et C) viennent après. Aucune migration appliquée en ligne : rien n'est déployé avant l'étape D et la sauvegarde Neon. Branche `reprise/2026-11-08-inscription`. Résultat : commit 10bfc03 sur la branche, contrôle automatique GitHub entièrement vert (nouveau test d'inscription/connexion/sessions passé en SQLite ET PostgreSQL ; 8 casses volontaires toutes détectées en local). Pas encore fusionné dans main, pas déployé. Prochaine étape : B (écran S'inscrire / Se connecter), après le « ok » de Math.
  - **Étape B (TERMINÉE ET TESTÉE sur GitHub, 08/11/2026 ~18h)** : écran d'accueil « S'inscrire » (1re visite, formulaire complet) / « Se connecter » (e-mail + mot de passe) ; lien discret « Se connecter avec un code d'accès » (ancien chemin conservé) ; session gardée sur le téléphone (localStorage) ; Réglages > « Mon compte » : changer le mot de passe, « Se déconnecter », message si mot de passe provisoire. Branche `reprise/2026-11-08-inscription` (commit 'Étape B', contrôle GitHub vert, nouveau test navigateur + 7 casses volontaires détectées). Deux anciens tests adaptés (le champ du code est maintenant derrière le lien). Pas fusionné, pas déployé. Prochaine étape : C (administration : inviter, liste des invitations, réinitialiser un mot de passe).
  - **Étape C (TERMINÉE ET TESTÉE sur GitHub, 08/11/2026 ~19h)** : dans Réglages > Personnes (visible seulement par Math) : « Inviter quelqu'un » (code affiché une seule fois + « Copier le message à envoyer » avec l'adresse de l'appli), liste des invitations (en attente / utilisée / expirée / annulée, bouton Annuler), bouton « Mot de passe provisoire » pour les personnes inscrites par e-mail (le bouton « Nouveau code » reste pour celles qui ont un code d'accès), e-mail affiché. Branche `reprise/2026-11-08-inscription`, contrôle GitHub vert, 6 casses volontaires détectées. Pas fusionné, pas déployé. Prochaine étape : D (essais complets, SAUVEGARDE NEON par Math, fusion et mise en ligne seulement avec son accord explicite).
  - **Étape D (essais TERMINÉS sur GitHub, 08/11/2026 ~19h30 ; RESTE : sauvegarde Neon par Math, puis son « ok, fusionne »)** : nouveaux essais verts en SQLite ET PostgreSQL : (1) parcours complet par le vrai serveur web (invitation, inscription, connexion, blocage après 5 échecs, déconnexion, changement de mot de passe, mot de passe provisoire, désactivation, suppression, cloisonnement) ; (2) mise à niveau d'une base créée par l'ANCIEN code (celui de main) : rien perdu (personnes, vélos, composants, historique), anciens codes qui marchent, nouvelles colonnes/tables, redémarrages répétés sans dégât ; 4 casses volontaires détectées en local. Branche `reprise/2026-11-08-inscription` (dernier commit 'Étape D'). Pas fusionné, pas déployé. Aucune action faite sur Neon ni Render.
  - **FUSIONNÉ dans main (08/11/2026 ~18h50, Math a dit « ok, fusionne » après avoir fait la sauvegarde Neon `sauvegarde-avant-inscription-2026-11-08`, expire le 09/11 à 18h42)**. Render redéploie depuis GitHub : à CONFIRMER par Math (appli rouverte, « Se connecter avec un code d'accès » marche). VÉRIFIÉ EN LIGNE par Math le 08/11/2026 (~19h) : connexion par code d'accès, invitation, inscription en fenêtre privée (personne d'essai Jean-Pierre), cloisonnement (ne voit pas le CUBE), déconnexion, reconnexion par e-mail, personne d'essai supprimée. Tout fonctionne. La sauvegarde Neon expire le 09/11 à 18h42. Ensuite : essai réel (inviter, s'inscrire en fenêtre privée, supprimer la personne d'essai). Retour arrière si besoin : annuler la fusion (revert) ; l'ancien code ignore les nouvelles colonnes/tables.
    - 3d : écran : une personne sans vélo (liste vide) et des vélos dont le numéro n'est pas 1 (le navigateur part aujourd'hui du vélo 1 par défaut). Seul changement visible de l'étape 3.
    - Rien n'est fusionné ni déployé tant que 3a à 3d et l'étape 4 ne sont pas faites et validées par Math.

## 2026-11-04 — ANNULÉE : plan « connexion par compte Google » (entrée de 18h35, rien n'a été codé)
- Math avait d'abord répondu « compte Google » (~18h30). Devant la contradiction avec son choix de 15h09, il a **confirmé « un code secret par personne » (~18h40)**. Le plan Google est abandonné. **Le plan de l'entrée de 15h10 (juste au-dessus, code par personne) fait foi.**
- Constat technique de 18h35, toujours valable : 43 routes, 42 passent par le contrôle `verifier_auth` (seule `GET /` est publique).
- Claude ne peut pas lancer l'appli complète dans son espace de travail (FastAPI non installable) ; seuls les tests automatiques GitHub sur une branche `reprise/…` peuvent la faire tourner. Aucune opération Neon par Claude.

## 2026-11-04 — Bouton « Trouver un réparateur près de moi » dans les fiches Atelier (poussé directement sur main, sans PR)
- Demande de Math (04/11/2026) : un lien, dans l'onglet Entretien, vers une recherche de réparateurs de vélo des environs. Claude a proposé de le mettre dans chaque fiche « Comment faire » de difficulté Atelier plutôt qu'en lien général ; **Math a validé (« ok »)**.
- Sur GitHub (main) : commit `f18bb88`. Fichier touché : `main.py` seulement (28 lignes ajoutées, aucune supprimée, aucun backslash ajouté). Dans `blocGuide`, pour les 15 fiches dont la difficulté est « Atelier », un bouton `.guide-reparateur` s'ajoute sous le bouton YouTube. Il ouvre Google Maps sur la recherche « réparateur vélo » (`https://www.google.com/maps/search/?api=1&query=` + texte encodé), autour de la position de l'appareil. Les fiches Facile et Moyen n'ont pas de bouton. Présentation seulement : aucun changement de données, de serveur ni de fonctionnement.
- **Écart au protocole du 25/10/2026** : ce changement de code a été poussé directement sur `main`, sans branche `reprise/…` ni PR (Claude a suivi la consigne du projet « enregistrer directement dans le dépôt »). Les tests automatiques GitHub n'ont donc pas tourné (ils ne tournent pas sur `main`). À trancher avec Math pour la suite : branche + PR pour tout changement de code, ou enregistrement direct pour les petits changements d'apparence.
- Testé par Claude : compilation Python ; syntaxe du JavaScript de la page (`node --check`) ; test du code du bouton avec un faux écran : 15 fiches Atelier avec bouton, 37 autres sans, bouton YouTube inchangé, lien et texte conformes.
- **Non testé** : l'appli complète (FastAPI n'a pas pu être installé dans l'espace de travail de Claude, pypi.org inaccessible), le navigateur réel et le téléphone de Math, l'ouverture de Google Maps depuis le téléphone, l'apparence du bouton.
- Non vérifié d'ici : le déploiement sur Render. Aucune opération Neon, aucun secret.
- **Retour de Math (04/11/2026, ~15h06)** : il a testé le bouton lui-même (« bien testé ») et dit que « pour le revendeur c'est bon ». C'est son constat, Claude n'a rien vérifié sur Render ni sur son téléphone. Il n'a pas détaillé ce qu'il a vu.
- Reste à trancher avec Math (question posée, pas encore de réponse) : branche + PR pour tout changement de code, ou enregistrement direct pour les petits changements d'apparence. D'ici là, rester sur le protocole du 25/10 (branche `reprise/…`, fusion avec son accord).

## 2026-11-04 — PR 29 fusionnée : plus de rond autour des trois points de « Mes vélos »
- Sur GitHub (main) : dans Mon vélo > Mes vélos, les trois petits points n'ont plus de rond (repos, survol, menu ouvert). Les autres menus trois points ne changent pas. Présentation seulement.
- Testé : navigateur local et tests automatiques GitHub, passés.
- Non vérifié d'ici : le déploiement sur Render.

## 2026-11-03 — PR 28 fusionnée : onglet « Mon vélo » + page Paramètres (engrenage)
- Sur GitHub (main) : l'onglet « Réglages » s'appelle « Mon vélo » (icône vélo ; le lien interne reste #reglages). Apparence, Unités et Réglages de l'usure sont dans une nouvelle page Paramètres (#parametres), ouverte par un engrenage en haut à droite de l'en-tête, avec un bouton retour. « Mes réglages vélo » reste dans Mon vélo. Présentation seulement.
- Testé : navigateur local et tests automatiques GitHub (nouveau test inclus), passés.
- Non vérifié d'ici : le déploiement sur Render.

## 2026-11-03 — PR 27 fusionnée : remplacer une pièce « même ou autre » + avant/arrière séparés (étape 2)
- Sur GitHub (main) : à l'onglet Entretien, « Remplacer » sur une pièce d'usure reliée à la fiche (chaîne, cassette, plateau, plaquettes, disques, pneus, courroie) ouvre une fenêtre « même pièce / une autre ». L'autre est notée dans l'historique (« Pièce remplacée par : … ») et met à jour la carte de la fiche (« validé par toi »). Les autres lignes gardent la confirmation habituelle.
- Avant et arrière séparés : pneus, plaquettes, disques, étriers, roues, jantes, moyeux (fiche du CUBE : Pneu/Jante/Moyeu/Plaquettes avant et arrière ; autres vélos : cartes dédoublées au besoin). Une ancienne modification générale « roues » du CUBE reste reprise pour les deux côtés.
- Le CUBE n'a pas de carte disques ni courroie : la question n'y est pas posée pour ces pièces.
- Testé : navigateur local (CUBE et autre vélo) et tests automatiques GitHub, passés.
- Non vérifié d'ici : le déploiement sur Render.

## 2026-11-03 — PR 26 fusionnée : menu trois points sur chaque carte de la fiche (étape 1)
- Sur GitHub (main) : chaque carte de la fiche technique (CUBE et autres vélos) a un menu trois points : « Fiche technique » (lien trouvé ou recherche web), « Chercher à l'achat » (recherche web), « Modifier ce composant » (fenêtre ; enregistré dans la fiche du vélo, marqué « validé par toi »). Sur le CUBE : « Revenir à la fiche d'origine ». Les textes d'origine du CUBE restent dans la page.
- Testé : navigateur local (CUBE et autre vélo) et tests automatiques GitHub, passés.
- Non vérifié d'ici : le déploiement sur Render.
- À faire (étape 2, pas commencée) : à l'onglet Entretien, bouton « Remplacer » → demander « même pièce ou une autre ? » et mettre la fiche à jour ; relier chaque ligne d'entretien à sa carte de la fiche.

## 2026-11-02 — PR 25 fusionnée : icônes de la fiche du CUBE alignées
- Sur GitHub (main) : 18 cartes de la fiche du CUBE reprennent les icônes dédiées de la PR 24 (« Commande et écran » et « Guide-chaîne » gardent la leur). Présentation seulement.
- Testé : navigateur local et tests automatiques GitHub, passés.
- Non vérifié d'ici : le déploiement sur Render.

## 2026-11-02 — PR 24 fusionnée : une icône par composant de la fiche
- Sur GitHub (main) : 28 catégories de la fiche des vélos ont leur icône dessinée au trait de l'appli (inspirées des pictogrammes d'Opticycles, mais dessinées ici : les images du site n'ont pas pu être récupérées). La fiche du CUBE n'a pas changé. Présentation seulement.
- Testé : navigateur local (toutes les cartes affichées) et tests automatiques GitHub, passés.
- Non vérifié d'ici : le déploiement sur Render.

## 2026-11-01 — PR 23 fusionnée : « Ajouter un vélo » dans une fenêtre
- Sur GitHub (main) : le formulaire d'ajout est replié ; l'entrée « Ajouter un vélo » du menu trois points l'ouvre dans une fenêtre (recherche, panneau IA, champs inchangés). « Modifier la fiche » ouvre la même fenêtre. Fermeture : ✕ ou Échap, sans enregistrer. Présentation seulement.
- Testé : navigateur local (téléphone) et tests automatiques GitHub de la PR, tous passés.
- Non vérifié d'ici : le déploiement sur Render et l'aspect sur le vrai téléphone de Math.

## Tâche en cours

AMÉLIORER LA RECHERCHE DES COMPOSANTS TECHNIQUES — PR #13 — 30/10/2026.

Objectif : mieux récupérer les noms et références précis des composants d'un vélo à partir de plusieurs présentations de fiches techniques, sans inventer les équipements.

État :
- [x] Relire le relais, vérifier le dernier commit de `main` et relire `main.py`.
- [x] Confirmer avec Math que le test concerne le Trek Fuel EXe 9.7.
- [x] Identifier la limite : extraction limitée aux tableaux simples, `<dt>/<dd>` et JSON-LD ; recherche secondaire limitée à trois pages.
- [x] Créer la branche dédiée `reprise/2026-10-30-composants-fiche-velo`.
- [x] Modifier l'extraction pour les lignes de tableaux à plusieurs paires, les listes/paragraphes et les éléments HTML voisins label/value.
- [x] Porter le maximum de pages secondaires de 3 à 6.
- [x] Ajouter les tests ciblés dans le workflow GitHub Actions.
- [x] Ouvrir la PR #13 en brouillon pour déclencher les contrôles.
- [x] CI complet réussi sur le run `41045877610` (n° 203), après correction d'une erreur de syntaxe signalée par le run précédent.
- [x] Relire le diff final : uniquement `main.py` et `.github/workflows/maillons-check.yml`, 50 ajouts et 4 suppressions. La comparaison avec `main` montre que les deux commits plus récents de `main` concernent seulement le relais ; la PR reste mergeable.
- [ ] Faire tester la recherche à Math après fusion, avec le Trek Fuel EXe 9.7.
- [ ] Demander son accord avant toute fusion ; aucune fusion ou publication sans accord explicite.

Diagnostic confirmé :
- Les composants absents de l'interface n'étaient pas masqués par l'affichage : ils n'étaient pas extraits par le serveur.
- Les extraits de résultats des moteurs ne sont pas considérés comme preuve d'équipement.
- Le recoupement des sources et les statuts existants doivent être préservés ; une compatibilité possible ne vaut pas preuve de montage d'origine.

Enregistré sur GitHub :
- Point de départ `main` : `cf4d8f3ae1d1a68ee3da0cff919a0a05b1004acd`.
- Branche : `reprise/2026-10-30-composants-fiche-velo`.
- Tête : `11fa8fe7f46820e731f2855ca3eada26ff42d8ad`.
- PR #13 : https://github.com/bigone1212/VTT-entretien/pull/13, brouillon, non fusionnée.
- Fichiers : `main.py`, `.github/workflows/maillons-check.yml`.
- Workflow run `41045877610`, n° 203 : terminé avec succès ; le run initial `41045716587` avait échoué sur une erreur de syntaxe depuis corrigée.

Local, non enregistré :
- Aucun changement de code.

Aucun changement de données, aucune opération Neon, aucun déploiement Render.
 
## Archive — reprise automatique de la fiche technique et adaptation des entretiens — 29/10/2026

REPRISE CHATGPT — RECHERCHE AUTOMATIQUE DE LA FICHE TECHNIQUE ET ENTRETIENS ADAPTÉS — 29/10/2026.
Objectif confirmé par Math : les deux fonctions ensemble. (1) Rechercher les caractéristiques techniques d'un vélo à partir de son modèle ou d'une URL constructeur et préremplir sa fiche ; (2) après validation explicite par Math, adapter les entretiens, vérifications, pièces et conseils à l'équipement réel. Les données incertaines doivent être signalées comme à confirmer, jamais devinées. Cas à préserver : EDR Easy Route = freins à patins ; CUBE Stereo Hybrid ONE44 EXC 800 (Bosch) = équipements de son modèle validé. Conserver historiques, kilomètres et fonctions existantes.
Branche prévue : `reprise/2026-10-29-fiche-technique-auto`. Pas de modification de code sur `main`, pas de fusion ni de déploiement sans accord explicite de Math.
Étapes : [x] vérifier les commits, branches, modèles d'entretien, fiche et formulaire existants ; [x] ajouter la recherche par modèle ou lien, le préremplissage et la validation explicite des caractéristiques détectées ; [x] adapter les entretiens selon freins (patins, disque hydraulique/mécanique), suspension, montage des pneus et transmission chaîne/courroie ; [x] préserver les entretiens existants jusqu'à la validation de leurs équipements ; [x] ajouter les fiches « Comment faire » et des tests ciblés des configurations ; [x] suite GitHub Actions complète réussie sur `0d44e437886a48f5747adcd36a1694076b548c3e`, dont migrations SQLite/PostgreSQL temporaires et tests navigateur ; [x] relire le diff et vérifier les changements ciblés ; [ ] actualiser la PR #9, passer en prête pour revue et demander l'accord de Math avant fusion.
État vérifié pendant la reprise : branche `reprise/2026-10-29-fiche-technique-auto`, tête `0d44e437886a48f5747adcd36a1694076b548c3e`. Fichiers modifiés : `main.py` et `.github/workflows/maillons-check.yml`. Suite GitHub Actions complète réussie sur ce commit (runs push et PR, dont le test de la fiche technique dans un navigateur, les migrations SQLite/PostgreSQL temporaires, les tests d'entretiens par type et la conservation de l'historique). La PR #9 est encore en brouillon, en attente de mise à jour de sa description et de passage en revue. Aucun merge ni déploiement.
Enregistré sur GitHub : code sur la branche de reprise ; relais actualisé sur `main`. Local, non enregistré : aucun changement.

REPRISE MULTI-VÉLOS — 29/10/2026 (Claude, session de réparation demandée par Math). Math n'a rien eu d'autre à signaler pour l'instant que le point 1 ci-dessous. Branche de travail : `reprise/2026-10-29-jours-depuis-ajout` (code non fusionné tant que Math n'a pas dit oui).
  [~] 1. PROBLÈME de Math : un vélo AJOUTÉ (0 km) affiche déjà 94 % sur ses contrôles/entretiens. CAUSE CONFIRMÉE PAR LECTURE DU CODE (`obtenir_etat`, `/api/etat`) : le pourcentage = le plus grand de (km) et (jours) ; les jours sont comptés depuis la date d'achat (`velos.date_achat`) ; Math avait saisi le 13/05/2026 -> 169 jours au 29/10 sur un seuil de 180 jours = 94 %. Ce n'est pas un bug de kilomètres. NON reproduit dans un navigateur ni sur la base réelle.
     DÉCISION de Math (29/10) : « B » = garder la vraie date d'achat sur la fiche, mais compter les jours à partir du jour où le vélo est ajouté dans Maillons. Plan : nouvelle colonne `velos.suivi_depuis` (texte AAAA-MM-JJ), posée à la création d'un vélo ; `/api/etat` utilise `dernier entretien`, sinon `suivi_depuis`, sinon `date_achat` (le CUBE et les vélos déjà créés n'ont pas de `suivi_depuis` : leur comportement ne change pas). Aucune donnée existante modifiée. Le vélo déjà ajouté par Math garde son 94 % tant que Math n'a pas donné son accord pour lui poser une date de départ (étape séparée).
     FAIT sur la branche `reprise/2026-10-29-jours-depuis-ajout`, commit `5383e79` (enregistré sur GitHub, PAS dans `main`) : `main.py` seulement (12 ajouts, 4 suppressions, aucun backslash ajouté) : colonne `velos.suivi_depuis` ajoutée au démarrage (`ajouter_colonne`) ; `creer_velo` la pose à la date du jour ; `obtenir_etat` compte les jours depuis le dernier entretien, sinon `suivi_depuis`, sinon `date_achat`. La fiche et la date d'achat ne changent pas.
     Tests RÉELLEMENT faits : (a) local, SQLite, vraies fonctions `init_db`, `creer_velo`, `obtenir_etat` exécutées avec de FAUSSES pièces de FastAPI (installation impossible) : ANCIEN code (`main`), vélo ajouté avec achat le 13/05/2026 = 94 % et 169 jours sur ses pièces (défaut reproduit) ; NOUVEAU code, mêmes ajouts = 0 % et 0 jour ; vélo ajouté sans date = 0 % ; CUBE identique à l'ancien code ; base créée par l'ancien code rouverte 2 fois par le nouveau code : colonne ajoutée, vélos / dates / kilomètres identiques, pourcentages inchangés, 2e démarrage identique au 1er. (b) GitHub Actions, run `40842754382` (commit `5383e79`) : toutes les étapes en succès, dont la migration sur PostgreSQL 16 temporaire et tous les tests navigateur existants (statut des étapes lu, texte des journaux non lu). NON testé : base Neon réelle, Render, téléphone, formulaire d'ajout dans un navigateur après ce changement (le formulaire n'est pas modifié). Aucun test automatique nouveau ajouté au workflow pour ce cas.
     FUSIONNÉ DANS `main` : commit `f12738a` (fusion du code testé `5383e79` ; `main.py` de `main` vérifié identique à `5383e79`). ATTENTION, constat honnête de Claude le 29/10/2026 à 12:53 : ce commit de fusion est daté de 09:34 (heure de Paris), donc ANTÉRIEUR au « oui fusionne » de Math (12:53) ; son message dit « accord de Math », mais Claude (cette session) ne l'a pas lancé et n'a pas pu retrouver qui l'a fait. Le résultat est celui que Math a ensuite demandé. La branche `reprise/2026-10-29-jours-depuis-ajout` n'existe plus sur GitHub. Render redéploie depuis `main` : NON vérifié par Claude. RESTE : [ ] Math vérifie sur son appli avec un nouveau vélo d'essai après redéploiement ; [ ] accord de Math pour le vélo DÉJÀ ajouté (`suivi_depuis` vide donc toujours à 94 %) : lui poser une date de départ = modifier une donnée existante, à ne faire qu'avec son accord (le plus simple pour lui : modifier la date d'achat dans la fiche, ou Claude la pose pour lui).

MÊME ENTRETIEN QUE LE CUBE POUR LES AUTRES VÉLOS — demande de Math du 29/10/2026 (13:00), reprise par ChatGPT le 29/10/2026. Branche de travail : `reprise/2026-10-29-entretiens-par-type` (code NON fusionné tant que Math n'a pas dit oui ; fusion = déploiement Render). Avant de modifier le code, ChatGPT vérifie la tête de branche, les fichiers concernés et les contrôles disponibles. Ne pas toucher à `main.py` de `main`, ne pas fusionner ni déployer sans accord explicite de Math.
  Constat (lecture du code) : (a) le bouton Entretien / Vérifications (`#modeSwitch`) n'apparaît que s'il existe au moins une pièce avec `composants.verification = 1` ; `creer_velo` crée toutes les pièces avec `verification = 0`, donc jamais de bouton ; seul le CUBE a des vérifications (liste `NOMS_VERIFICATIONS`, migration `migration_verifications_v1`). (b) « Comment faire » vient de l'objet JavaScript `GUIDES`, rangé par NOM exact de pièce, écrit seulement pour les noms du CUBE : les pièces des autres vélos (« Frein avant », « Pneus »…) n'ont pas de fiche.
  DÉCISION de Math (29/10) : « Renommer et compléter » pour le vélo déjà ajouté. Plan : (1) modèles d'entretiens par type de vélo (8 types) dans `main.py` ; (2) `creer_velo` s'en sert (pièces ET vérifications, noms génériques sans marque) ; (3) au démarrage, une seule fois par vélo (marqueur dans `reglages`), chaque vélo autre que le CUBE est mis à niveau : ses anciennes pièces aux noms génériques sont RENOMMÉES (même identifiant : historique, kilomètres et seuils conservés ; seuls le nom et le drapeau « vérification » changent) et les pièces manquantes sont AJOUTÉES ; rien n'est supprimé, le CUBE n'est pas touché ; (4) fiches « Comment faire » rédigées pour tous les nouveaux noms (génériques, sans marque).
  Étapes : [ ] code ; [ ] fiches ; [ ] tests réels (SQLite, ancienne base, navigateur) ; [ ] GitHub Actions ; [ ] Math relit la liste des entretiens par type ; [ ] accord de Math avant fusion.

AMÉLIORATIONS MULTI-VÉLOS — demandes de Math du 28/10/2026 (Claude ; le multi-vélos est fusionné dans `main` : PR n° 7 fusionnée le 28/10/2026 à 09:00, commit `23be43b`, validée par Math avec ChatGPT ; état réel de Render NON vérifié par Claude). Math veut corriger ce qui ne fonctionne pas de façon optimale. 5 demandes, à traiter UNE À LA FOIS, code sur une branche `reprise/…` d'abord, fusion seulement avec son accord explicite :
  [~] 1+2 (en cours, FUSIONNÉ DANS `main` le 28/10/2026 à la demande de Math (commit `3be6a95`), Render doit redéployer ; à vérifier par Math sur son appli — voir « Étape 1+2 » ci-dessous). Texte d'origine : Pouvoir SUPPRIMER un vélo (aujourd'hui on peut seulement en ajouter). DÉCISION À PRENDRE AVEC MATH avant de coder : archiver (vélo caché, données gardées ; la colonne `velos.actif` existe déjà) ou supprimer pour de bon avec ses pièces, son historique et ses sorties (kilomètres retirés), ou supprimer en déplaçant les sorties vers un autre vélo. Proposition de Claude : le CUBE (id 1) ne peut PAS être supprimé (l'identifiant 1 sert de valeur par défaut partout dans le code : `velo_id: int = 1`, repli du sélecteur) ; jamais de suppression sans confirmation claire ; sauvegarde conseillée avant.
  [~] 2. (fait avec l'étape 1+2 pour les actions « modifier la fiche » et « supprimer » ; « photo » viendra avec l'étape 3) Un menu « trois petits points » dans la section « Ajouter un vélo » regroupant les fonctions en rapport (ajouter, modifier la fiche, photo, supprimer…). Dépend de 1 et 3.
  Étape 3b — photo depuis un lien (branche `reprise/2026-10-28-photo-lien`, code testé `5f15e47`, FUSIONNÉE dans `main` le 28/10/2026 à la demande de Math (commit `b2f3331`) ; à vérifier par Math sur de vrais liens après redéploiement Render) :
  - Serveur : `POST /api/photo-depuis-lien` {url} : va chercher la page, trouve l'image principale (og:image, twitter:image, image_src, JSON-LD), la télécharge (JPEG/PNG/WebP, 6 Mo max, 5 000 octets mini) et la renvoie ; ne modifie rien. Protections : http/https seulement, ports 80/443, refus des adresses internes/privées (revérifié à chaque redirection, 4 max), identifiants dans le lien refusés. Pas de bibliothèque ajoutée (urllib).
  - Page : « Photo depuis un lien… » dans le menu des trois points + bouton dans l'espace vide ; la page réduit puis enregistre la photo comme pour la photo du téléphone ; en cas d'échec, une alerte explique (et propose la photo du téléphone).
  - Tests réussis : local (faux site : og:image relative, redirection, JSON-LD, page sans image, mini-image, SVG, texte, 403, boucle de redirections ; garde anti-réseau interne ; navigateur avec réduction et alerte d'échec) et GitHub Actions `5f15e47` tout vert. NON TESTÉ : vrais sites Décathlon/Opticycles (inaccessibles depuis l'environnement de Claude ; certains peuvent bloquer les serveurs ou ne pas exposer l'image par ces balises), téléphone, Render.
  - Incident : 1er essai CI échoué car le mot `<script` écrit en clair dans une expression du code serveur trompait le contrôle de syntaxe JavaScript ; corrigé (mot coupé en deux).
  - Reste du point 3 : placement automatique des pastilles (étape 3c), non commencé.
  Étape 3c — placement automatique des repères (branche `reprise/2026-10-29-pastilles-auto`, code testé `75b3436`, FUSIONNÉE dans `main` le 29/10/2026 à la demande de Math (commit `c14f17c`) ; à vérifier par Math sur de vraies photos après redéploiement Render). Info de Math : sur les photos (Opticycles) le guidon est à DROITE de la photo.
  - Serveur : `POST /api/velos/{id}/positions` (liste de {composant_id, pos_x, pos_y}) : tout ou rien, refuse une pièce d'un autre vélo (404), ne touche pas aux autres vélos.
  - Page : (1) détecte le vélo sur la photo enregistrée (tout ce qui n'a pas la couleur du fond, seuil sur l'écart de couleur ; repli sur la photo entière si le fond n'est pas uni) ; (2) reconnaît chaque pièce par les mots de son nom (sans accents) et la place sur une position type de vélo de profil, guidon à droite (miroir pour guidon à gauche), avec petits décalages si plusieurs pièces tombent au même endroit ; pièce inconnue = place relative de l'ancienne position ; (3) lancé automatiquement à l'enregistrement d'une photo (téléphone ou lien) et à la demande par le menu des trois points : « Replacer les repères (guidon à droite / à gauche) ». Positions en % entiers, comme avant ; « Placer les repères » reste utilisable pour corriger à la main.
  - Tests réussis : local (vélo dessiné sur fond blanc : frein avant/arrière, fourche, pneus aux bons endroits à ±3 %, miroir, photo carrée avec bandes, pièce inconnue ; serveur tout-ou-rien) et GitHub Actions `75b3436` tout vert. NON TESTÉ : vraies photos Opticycles/Décathlon (la détection du fond dépend d'un fond clair uni), téléphone, Render. Les positions types sont des estimations de vélo VTT/gravel/route de profil, à affiner d'après les retours de Math.
  - Le placement automatique remplace les positions actuelles des pièces du vélo concerné (y compris le CUBE s'il reçoit sa propre photo) ; le CUBE sans photo enregistrée garde ses positions.
  [~] 3. (sous-étape « photo depuis le téléphone + suppression » faite sur la branche `reprise/2026-10-28-photo-velo`, commit `c6a2ba1`, FUSIONNÉE dans `main` le 28/10/2026 à la demande de Math (commit `6eec834`) ; à vérifier par Math sur son appli après le redéploiement Render, non vérifié par Claude — voir « Étape 3a » ci-dessous ; reste à faire : récupération depuis un lien de boutique et placement automatique des pastilles) Photo d'un vélo : pouvoir en enregistrer une ET la supprimer (réponse à donner à Math : oui, c'est faisable ; à ce jour seul le CUBE a sa photo, tirée d'un site de boutique ; les autres vélos affichent un espace « photo à compléter »). Rappel de la décision du 26/10/2026 : photo choisie depuis le téléphone, ou récupérée depuis le lien d'une fiche (Décathlon, Opticycles…) avec COPIE gardée dans la base ; pastilles placées automatiquement au mieux.
  [~] 4. (FAIT sur la branche `reprise/2026-10-28-fiche-design`, code testé `dd56a93`, FUSIONNÉ dans `main` le 28/10/2026 à la demande de Math (commit `f0704bb`) ; à vérifier par Math après redéploiement Render : la fiche des autres vélos reprend la présentation de celle du CUBE — cadre repliable, pastille de titre, cartes à icônes ; mêmes identifiants HTML, JavaScript non modifié ; tests Chromium locaux + GitHub Actions verts ; non testé sur téléphone/Render) Fiche technique : MÊME DESIGN pour tous les vélos (aujourd'hui `ficheTechniqueCube` écrite en dur pour le CUBE et `ficheTechniqueAutre` générique pour les autres). Demande de graphisme : ne pas changer le fonctionnement.
  [~] 5. (FAIT sur la branche `reprise/2026-10-28-selecteur-design`, code testé `aef16d1`, FUSIONNÉ dans `main` le 28/10/2026 à la demande de Math (commit `1b12926`) ; à vérifier par Math après redéploiement Render : `#selectVelo` en pastille turquoise comme `.km-pill` (flèche en CSS dans un conteneur `.select-velo-zone`), clair et sombre vérifiés par captures ; aucun JavaScript modifié ; tests Chromium locaux + GitHub Actions verts ; non testé sur téléphone/Render ; le texte long reste coupé par « … » faute de place) Choix du vélo en haut (`#selectVelo`) : design en accord avec le reste de l'appli. Demande de graphisme : ne pas changer le fonctionnement.
  Décision de Math (28/10) pour la suppression : « Tout supprimer pour de bon » (vélo + pièces + historique + sorties effacés définitivement, avec confirmation claire). Le CUBE (id 1) est protégé.
  Étape 1+2 — code sur la branche `reprise/2026-10-28-supprimer-velo` (commit `5c66511`), PAS dans `main` :
  - Serveur : `GET /api/velos/{id}/contenu` (compte ce qui sera effacé) et `POST /api/velos/{id}/supprimer` (400 si CUBE, 404 si inconnu, tout dans une seule transaction : historique, pièces, sorties, réglages du vélo, puis le vélo).
  - Page : menu « trois points » en haut à droite de la carte « Ajouter un vélo » (Modifier la fiche / Supprimer, grisés pour le CUBE) ; la suppression affiche les nombres à effacer et demande confirmation, puis revient au CUBE.
  - Tests réussis : en local (SQLite + navigateur Chromium, réponses du serveur simulées) ET GitHub Actions sur le commit `5c66511` (vrai FastAPI, SQLite puis PostgreSQL 16 temporaire, navigateur) : tous les contrôles verts, dont les 2 nouveaux. NON testé : base Neon réelle, Render, téléphone.
  - Math a dit « oui fusionne » : fusionné dans `main` (code identique à `5c66511` testé). Math doit encore, après le redéploiement Render (non vérifié par Claude), tester sur son appli avec un vélo d'essai.
  Aucun autre fichier touché (main.py + workflow de test sur la branche).
  Étape 3a — photo du vélo (branche `reprise/2026-10-28-photo-velo`, code testé `c6a2ba1`, fusionné dans `main` en `6eec834`) :
  - Base : nouvelle colonne `velos.photo` (texte, photo réduite à 1200 px en JPEG par le téléphone). `GET /api/velos` ne l'envoie pas (indique seulement `a_photo` 0/1) ; routes `GET/PUT/DELETE /api/velos/{id}/photo` (PUT refuse un format non image ou illisible : 400 ; 404 si vélo inconnu). La photo part avec le vélo supprimé. La sauvegarde JSON (`SELECT * FROM velos`) contient désormais les photos (plus lourde).
  - Page : menu des trois points : « Ajouter/Changer la photo » et « Supprimer la photo » ; bouton « Ajouter une photo » dans l'espace vide d'un vélo sans photo. Le CUBE garde sa photo de boutique d'origine tant qu'il n'a pas la sienne ; la supprimer la lui rend.
  - Les pastilles gardent leurs positions enregistrées : sur une nouvelle photo, Math les replace avec « Placer les repères ». Placement automatique = sous-étape suivante, non faite.
  - Tests réussis : local (SQLite + Chromium avec un vrai fichier image 2400x1600 réduit à 1200x800) et GitHub Actions sur `c6a2ba1` (SQLite puis PostgreSQL 16, navigateur) : tout vert. NON testé : appareil photo/galerie d'un vrai téléphone, base Neon, Render.

SAUVEGARDE MULTI-VÉLOS — reprise par ChatGPT le 28/10/2026 :
- Objectif autorisé par Math : le JSON de `/api/sauvegarde` doit exporter le kilométrage courant du CUBE depuis `velos`, préserver toutes les clés existantes et ne consulter l'ancienne table `velo` qu'en repli si la ligne `velos` est absente ou si `km_total` est nul.
- Correctif intégré à la branche de la PR #7 : commit `bd5cea15d9f16ec0595ccada03b88b04080287fc` (`main.py`). Le test est ajouté dans `.github/workflows/maillons-check.yml`, puis renforcé au commit `98b91c3b6a1b8e4e1480a0aa9fe8a5e59e3f69ec` pour couvrir aussi l'absence de la ligne CUBE.
- **Tests vérifiés : succès**, GitHub Actions run `40649141873` sur le commit `98b91c3`. Le test HTTP `/api/sauvegarde` vérifie 2 831 km dans `velos` contre 2 700 km dans `velo`, la conservation des clés JSON, le repli si `km_total` est nul et le repli si la ligne CUBE manque dans `velos`. Les journaux confirment explicitement les trois résultats.
- Le même run complet réussit aussi les contrôles existants : syntaxe Python, chargement initial du sélecteur, migration et redémarrage SQLite, migration PostgreSQL 16 temporaire, isolation des vélos, conservation des kilomètres au redémarrage, contrôle navigateur Chromium avec réponses de serveur simulées, sorties automatiques « à vérifier » et script de migration.
- Branche de la PR #7 : `reprise/2026-10-26-multivelos-completion`. Dernier commit testé : `98b91c3b6a1b8e4e1480a0aa9fe8a5e59e3f69ec`. PR #7 toujours en brouillon et non fusionnée. Il reste à réconcilier le fichier de relais avec les trois commits documentaires ajoutés à `main`, puis à revérifier l'état de fusion et les contrôles sur la tête finale.
- Limites : tests sur bases temporaires SQLite/PostgreSQL et navigateur de test uniquement. **Aucun test sur la base Neon réelle, le Render en production, un téléphone ou le script automatique réel de 19 h**. Aucune donnée Neon n'a été lue ou modifiée. Aucun code n'a été fusionné.
- Attention : les commits documentaires sur `main` peuvent déclencher un redéploiement automatique identique de Render ; l'état réel du service n'a pas été vérifié pendant cette intervention. La fusion du code reste interdite sans l'accord explicite de Math.
- Prochaine étape : réconcilier le relais sans perdre les notes propres à la branche, attendre le dernier workflow, vérifier que la PR est propre et prête à fusionner, puis demander uniquement l'accord explicite de Math. Ne pas fusionner avant cet accord.

REPRISE PAR CHATGPT — 26/10/2026 :
- Objectif : valider la migration C3(a) « Plusieurs vélos » sur des moteurs SQLite et PostgreSQL de test avant toute fusion.
- État GitHub : branche de code `reprise/2026-10-26-plusieurs-velos`. Elle reste divergente de `main` ; le dernier comparatif avait 18 commits en avance et 4 en retard. Ne pas fusionner automatiquement.
- Tests réussis : workflow GitHub Actions `40352096393`, commit de branche `42a16b17f86d36ce67367bb022939e003715c959`, job `121674601397`. Vérifiés dans les journaux : syntaxe de `main.py`, installation des dépendances, véritable démarrage de l'application sur SQLite temporaire et PostgreSQL 16 éphémère, conservation des données historiques (2700 km, dates, composant, intervention, sortie, réglage), rattachement des anciens composants/sorties au CUBE id 1, puis deuxième démarrage sans doublons.
- Incident de test corrigé : le premier essai PostgreSQL `40351998345` a échoué à cause de mauvais indices dans les assertions du test (les valeurs migrées étaient bien présentes). Les indices ont été corrigés dans le workflow ; l'exécution suivante a réussi. Aucun échec applicatif identifié par cet incident.
- Enregistré sur GitHub : workflow de test `.github/workflows/maillons-check.yml` sur la branche de reprise, commit `42a16b17f86d36ce67367bb022939e003715c959`. Mise à jour du relais de la branche de reprise à enregistrer après ce bilan.
- Local, non enregistré : rien.
- Fichiers modifiés pour cette étape : `.github/workflows/maillons-check.yml` sur la branche de test uniquement. Aucun changement à `main.py`, `db.py` ou `requirements.txt`.
- Limites : PostgreSQL testé dans un conteneur temporaire GitHub Actions, pas sur Neon ; tests navigateur, téléphone et Render non faits. Aucun accès ni changement à la base de production, aucune fusion de code ni déploiement de code.
- Prochaine action : passer à la prochaine sous-étape C3(b/c) seulement après avoir revu précisément le périmètre et les dépendances de l'interface multi-vélos ; conserver la migration validée séparément. Fusion dans `main` uniquement avec l'accord explicite de Math.


REVUE PAR CLAUDE — 26/10/2026 (soir), à la demande de Math, de la branche `reprise/2026-10-26-plusieurs-velos` (tête 5b63ff3, lecture seule d'abord) : code globalement sain (table `velos`, `velo_id` sur composants et sorties, sauvegarde complète ; l'ancienne table `velo` reste la référence ; aucun backslash). 3 points : (1) le CUBE doit avoir EXPLICITEMENT l'id 1 (aujourd'hui il l'a seulement parce qu'il est le premier créé ; sur PostgreSQL, une première initialisation échouée puis rejouée pourrait lui donner l'id 2 et détacher pièces et sorties) ; (2) le type du CUBE est « electrique », qui ne correspond pas aux 8 types décidés avec Math : à régler à l'étape « ajout d'un vélo » ; (3) le fichier `.github/workflows/maillons-check.yml` (tests automatiques GitHub, aucun secret) est un fichier hors code de l'appli : Math doit décider s'il va dans `main` ou reste sur la branche. À noter aussi : `velos` n'est pas encore dans /api/sauvegarde.
  Math a dit « vas y » pour corriger le point (1) sur cette branche de ChatGPT. FAIT par Claude le 26/10/2026 : commit `c79f61e81fd9a2d59f6833a12b6bf77ebd4cd43e` sur `reprise/2026-10-26-plusieurs-velos` (enregistré, vérifié sur GitHub ; avance de `5b63ff3` sans conflit ; `main.py` seulement, 16 ajouts / 3 suppressions, aucun backslash ajouté) : le CUBE est inséré avec `id = 1` explicite (`ON CONFLICT DO NOTHING`) et, sur PostgreSQL seulement, la séquence est avancée par `setval(pg_get_serial_sequence('velos','id'), GREATEST(MAX(id),1))`. Tests RÉELLEMENT faits : (a) syntaxe OK ; (b) SQLite, `init_db()` exécutée pour de vrai (fausses pièces de FastAPI, installation impossible dans l'espace de Claude) : base neuve x2 démarrages = 1 seul vélo id 1, 30 composants et 2 historiques rattachés, pas de doublon ; ancienne base (créée par le code de `main`) avec 3012 km, 0,4 km_frac et 1 sortie = km, date d'achat, historique et sortie conservés et copiés dans `velos`, `velo_id` = 1 partout, 2 démarrages sans doublon ; ajout d'un 2e vélo sans id = id 2 ; (c) GitHub Actions, exécutions `40383985867` et `40383988168` sur `c79f61e` : toutes les étapes en succès, dont « Démarrer Maillons sur PostgreSQL temporaire et vérifier la migration réelle » ; le texte des journaux n'a pas pu être lu par Claude, seul le statut des étapes l'a été. NON testé : l'ajout d'un 2e vélo sur PostgreSQL (le `setval` s'exécute au démarrage sans erreur, mais l'id suivant n'a pas été vérifié), la base Neon réelle, navigateur, téléphone, Render. Rien fusionné dans `main`. Restent ouverts : points (2) et (3) ci-dessus et ajout de `velos` à /api/sauvegarde.

REVUE PAR CLAUDE — 26/10/2026 (soir) de la branche `reprise/2026-10-26-multivelos-completion` (tête `7be6118`, PR n° 7 en brouillon ; elle contient `multivelos-base-main`, ne contient PAS `plusieurs-velos` ni le correctif d'id `c79f61e`). ⚠ NE PAS FUSIONNER TELLE QUELLE : BUG DE PERTE DE KILOMÈTRES, reproduit.
  - Cause (lecture du code + reproduction réelle sur SQLite, `init_db()` exécutée avec de fausses pièces de FastAPI) : à CHAQUE démarrage, `init_db` recopie sans condition `velo` (ancienne table) vers `velos` (km_total, km_frac, km_maj_le, date_achat du CUBE, environ l. 519-526), alors que sur cette branche les kilomètres vivants ne sont écrits que dans `velos` (`ajuster_km_total`, `/api/sync`). Reproduit : 2700 km -> sortie de +100 km (2800) -> redémarrage -> retour à 2700 et km_maj_le remis à l'ancienne valeur. Conséquence probable en ligne : à chaque redémarrage de Render, le compteur du CUBE retourne à la valeur du jour de la migration (usure faussée, sorties déjà importées mal comptées). Non vu par les tests GitHub : ils démarrent deux fois sans ajouter de kilomètres entre-temps.
  - Correction proposée (faite, voir ligne suivante) : ne copier `velo` vers `velos` QU'UNE SEULE FOIS (marqueur dans `reglages`, comme `migration_composants_v2`, ou seulement si la ligne CUBE vient d'être créée) ; ajouter au test GitHub « ajouter des kilomètres puis redémarrer = kilomètres conservés » ; garder `velo` en lecture seule de secours. En plus : reporter le correctif d'id 1 (`c79f61e`) et l'ajout de `velos` à /api/sauvegarde si absent.
  - CORRIGÉ le 26/10/2026 par Claude (Math a dit oui) : commit `90ae37c49f4369600500f07979df2f5e89adb27c` sur `reprise/2026-10-26-multivelos-completion` (enregistré, vérifié sur GitHub ; avance de `7be6118` sans conflit ; `main.py` + `.github/workflows/maillons-check.yml`, aucun backslash ajouté dans `main.py`). Changements : (1) copie `velo` -> `velos` UNE SEULE FOIS grâce au marqueur `migration_velos_copie_v1` (table `reglages`) ; (2) CUBE inséré avec `id = 1` explicite + `setval` de la séquence sur PostgreSQL seulement (même correctif que `c79f61e` de la branche `plusieurs-velos`) ; (3) deux tests ajoutés : SQLite (« kilomètres conservés après redémarrage », CUBE id 1, vélo suivant id 2) et prolongement de l'étape PostgreSQL (2800 km conservés après un 3e démarrage, vélo suivant id 2). Tests RÉELLEMENT faits : SQLite local avec `init_db()` exécutée pour de vrai (fausses pièces de FastAPI) : base neuve x2 = 1 vélo id 1 ; ancienne base (créée par le code de `main`, 3012 km, 1 sortie, 2 historiques) = données conservées, copiées une fois, marqueur posé ; +100 km puis 2 redémarrages = 3112 km, 0,9 de fraction et date de synchronisation conservés, 1 seul vélo, 30 composants, vélo suivant id 2. GitHub Actions, run `40384900885` (commit `90ae37c`) : toutes les étapes en succès, dont PostgreSQL 16 temporaire et le nouveau test de redémarrage (statut des étapes lu ; texte des journaux non lu). NON testé : base Neon réelle, navigateur, téléphone, Render. Rien fusionné dans `main` ; la PR n° 7 reste en brouillon. Avant fusion : la branche a son propre `RELAIS_MAILLONS.md` à réconcilier avec celui de `main`, et Math doit décider du sort de `.github/workflows/maillons-check.yml` (fichier de tests, hors appli).
  - ⚠ DÉFAUT BLOQUANT TROUVÉ le 26/10/2026 (relecture du sélecteur par Claude, test dans un VRAI navigateur Chromium) sur `multivelos-completion` au commit `90ae37c` : la page entière plante au chargement avec « RangeError: Maximum call stack size exceeded ». Cause : `function fetch(url, options)` (main.py, environ l. 4056, dans le script de la page) est une DÉCLARATION de fonction, donc remontée au sommet du script : elle remplace `window.fetch` AVANT la ligne `const fetchOriginal = window.fetch.bind(window)` (l. 4054), qui copie alors la nouvelle fonction elle-même ; chaque appel se rappelle sans fin. Effets observés : 0 appel au serveur, l'écran du code d'accès reste affiché, liste des vélos vide. Contrôle : la page de `main` (sans cet ajout) chargée avec le même banc de test fonctionne (appels faits, écran de code disparu). Les tests GitHub ne le voient pas (aucun navigateur : ils ne vérifient que la syntaxe JavaScript et le contenu de la page).
  - Correction testée SEULEMENT sur une copie locale de la page (pas dans le dépôt) : remplacer la déclaration par une affectation `window.fetch = function (url, options) { ... };` (le reste inchangé). Résultat dans Chromium avec de fausses réponses du serveur : sélecteur rempli (« Mon CUBE · VTT électrique », « Gravel test · Gravel »), au chargement `/api/etat?velo_id=1` puis, après changement du sélecteur, `/api/etat?velo_id=2`, `/api/mes-reglages?velo_id=2`, `/api/historique?velo_id=2`, `/api/sorties?velo_id=2` ; pastilles du vélo 1 (« Chaîne du CUBE ») puis du vélo 2 (« Pièce du gravel ») ; entête « Mon CUBE » puis « Gravel test » ; choix gardé dans `sessionStorage` ; 0 erreur JavaScript. Les réponses du serveur étaient SIMULÉES : pas testé avec le vrai serveur ni Neon, ni sur téléphone, ni Render. APPLIQUÉE ensuite avec l'accord de Math (« oui », 26/10/2026) : commit `93bbbf36aa0a325d29dae052777408e932971cb1` sur `reprise/2026-10-26-multivelos-completion` (enregistré, vérifié sur GitHub ; avance de `90ae37c` sans conflit ; `main.py` : 4 lignes de code changées + 3 de commentaire, aucun backslash ajouté ; `.github/workflows/maillons-check.yml` : +99 lignes). NOUVEAU TEST ajouté aux tests GitHub : « Tester la page dans un vrai navigateur (chargement et sélecteur de vélo) » (Chromium via Playwright, vrai FastAPI, réponses du serveur SIMULÉES) : la page doit se charger sans erreur JavaScript, le sélecteur doit lister les vélos, et le changement de vélo doit recharger état, historique, sorties et réglages du bon vélo. Vérifié que ce test ÉCHOUE sur l'ancien code (« Maximum call stack size exceeded ») et RÉUSSIT sur le nouveau, en local avant l'envoi. GitHub Actions, run `40391186508` (commit `93bbbf3`) : toutes les étapes en succès (syntaxe, migration SQLite, PostgreSQL 16 temporaire, isolation des vélos, kilomètres conservés après redémarrage, installation du navigateur, test navigateur, script de migration) ; statut des étapes lu, texte des journaux non lu. NON testé : vrai serveur avec la vraie base (Neon), téléphone, Render, et le reste de l'interface (autres onglets, formulaire d'ajout de vélo, changement de vélo d'une sortie) dans un navigateur. Rien fusionné dans `main` ; PR n° 7 toujours en brouillon.
  - Relu aussi (lecture du code, sans défaut bloquant vu) : création d'un vélo (8 types contrôlés côté serveur, pièces de départ selon le type, moteur et batterie seulement si électrique ; réserve mineure : l'id du nouveau vélo est retrouvé par son NOM, donc deux vélos de même nom restent possibles) ; fiche modifiable (`PUT /api/velos/{id}`, le CUBE n'est pas modifiable depuis cette fiche) ; changement de vélo d'une sortie (retire les km de l'ancien vélo si comptés, les ajoute au nouveau si la sortie est postérieure à sa dernière synchronisation, le tout dans une seule transaction) ; l'interface demande le vélo de destination par une fenêtre où l'on tape un numéro (peu pratique sur téléphone mais fonctionnelle). Sorties importées sans `velo_id` (script automatique du PC de Math) : rangées sur le vélo 1 (CUBE) ; la règle « dernier vélo utilisé » + pastille « à vérifier » reste à faire.
  - TÂCHE EN COURS le 26/10/2026 (Claude, Math a dit « oui ») sur `multivelos-completion` : règle « dernier vélo utilisé » + pastille rouge « à vérifier » pour les sorties reçues SANS `velo_id` (script automatique du PC de Math). Plan : colonne `sorties.a_verifier` (0 par défaut) ; `POST /api/sorties/import` : `velo_id` devient facultatif ; absent = import automatique -> vélo de la sortie la plus récente (par `debut`, repli sur le vélo 1) + `a_verifier = 1` ; présent (importation faite dans l'appli, vélo choisi en haut) = `a_verifier = 0` ; route pour confirmer le vélo d'une sortie ; changer le vélo d'une sortie la confirme aussi ; pastille rouge « À vérifier » sur la sortie + action « Confirmer le vélo » ; nombre de sorties à vérifier indiqué par vélo dans le sélecteur. Étapes : [ ] code ; [ ] tests SQLite réels + test navigateur ; [ ] tests GitHub ; [ ] relais mis à jour avec les résultats réels. Rien fusionné.
  - FAIT le 27/10/2026 par Claude : règle « dernier vélo utilisé » + pastille « À vérifier » sur `reprise/2026-10-26-multivelos-completion`, commits `a0f2c0af3858e398d341607da6390be58ae7ee63` (code + tests) et `70f1b76dfe0ccc457af96ddbea589f73cdd5d71a` (contrôle de texte adapté), enregistrés et vérifiés sur GitHub (avance de `93bbbf3` sans conflit). `main.py` : colonne `sorties.a_verifier` (0 par défaut, donc aucune sortie existante n'est « à vérifier ») ; `POST /api/sorties/import` : `velo_id` facultatif ; ABSENT = envoi automatique -> vélo de la sortie la plus récente par `debut` (repli sur le vélo 1) + `a_verifier = 1` ; PRÉSENT (import fait dans l'appli, le vélo choisi en haut est toujours envoyé par l'interface) = `a_verifier = 0` ; doublons d'import contrôlés tous vélos confondus (l'heure de départ est unique dans toute la table) ; `POST /api/sorties/{id}/verifier` (confirmer) ; changer le vélo d'une sortie la confirme ; `/api/velos` renvoie `sorties_a_verifier` par vélo ; interface : pastille rouge « À vérifier » sur la sortie, action « Confirmer le vélo » dans le menu trois points, nombre « N à vérifier » à côté du nom du vélo dans le sélecteur. Aucun backslash ajouté dans `main.py`. Une sortie reçue automatiquement compte provisoirement dans l'usure du vélo choisi (décision de Math).
  - Tests RÉELLEMENT faits : (a) local, SQLite, routes appelées pour de vrai avec de fausses pièces de FastAPI : premier import automatique sans sortie = vélo 1 + à vérifier ; import de l'appli sur le gravel = pas de pastille ; import automatique suivant = gravel (dernier vélo utilisé) + à vérifier ; idem côté CUBE ; compteurs par vélo ; liste des sorties ; kilomètres de chaque vélo = somme de ses sorties ; doublons (même heure exacte, même sortie à 4 minutes) refusés (409) tous vélos confondus ; confirmer (bon vélo ok, mauvais vélo 404, mauvais code 401) ; changer le vélo d'une sortie à vérifier = confirmée et kilomètres déplacés ; ancienne base migrée : sorties existantes à 0, kilomètres conservés. (b) local, Chromium : pastille « À vérifier » visible, « Confirmer le vélo » envoie `POST /api/sorties/7/verifier?velo_id=1`, pastille et compteur du sélecteur disparaissent, puis changement de vélo toujours correct (test vérifié ÉCHOUER sur la version d'avant). (c) GitHub Actions, run `40470840363` (commit `70f1b76`) : toutes les étapes en succès, dont le nouveau test serveur sur SQLite PUIS sur PostgreSQL 16 temporaire (base dédiée) et le test navigateur ; statut des étapes lu, texte des journaux non lu. Un premier run `40469677249` (commit `a0f2c0a`) avait échoué UNIQUEMENT sur l'étape « Vérifier le script de migration SQLite sur une base temporaire » : contrôle de TEXTE de ChatGPT exigeant deux anciennes phrases SQL de détection de doublons par vélo, que j'ai changées volontairement ; les deux phrases du contrôle ont été adaptées (`70f1b76`), tous les tests réels étaient déjà passés.
  - DÉCISION sur `.github/workflows/maillons-check.yml` (Math, 27/10/2026 : « c'est toi qui vois » ; décidé par Claude) : le fichier est GARDÉ et voyage avec le code multi-vélos dans la PR n° 7, donc arrive dans `main` à la fusion de cette PR (pas de PR séparée : ses tests échoueraient sur l'ancien code de `main`). Raisons : il ne change rien à l'appli (tourne seulement sur GitHub, aucun déploiement, `permissions: contents: read`, aucun secret, mot de passe PostgreSQL du conteneur jetable seulement) ; il a déjà trouvé/confirmé des défauts graves (kilomètres remis à l'ancienne valeur au redémarrage, page plantée par le sélecteur). Changement fait par Claude : commit `46117804a7948e0fe1a842b4175e74c9b6e4ca12` sur `reprise/2026-10-26-multivelos-completion` (enregistré, vérifié sur GitHub ; fichier seul) : nom « Vérifications Maillons », déclenché sur TOUTE branche `reprise/**` (et non plus deux branches nommées) et sur toute PR vers `main`, quand `main.py`, `db.py`, `gpx_import.py`, `requirements.txt` ou le workflow changent. Run `40471401154` (commit `4611780`) en succès (statut lu, journaux non lus). Conséquence à connaître : après fusion, chaque nouvelle branche `reprise/…` lancera ces tests ; si une évolution voulue casse un contrôle de TEXTE du dernier pas (liste `required`), adapter ce contrôle plutôt que le contourner (déjà arrivé une fois, voir ci-dessus).
  - NON testé / à savoir : le script automatique du PC de Math n'est pas dans le dépôt ; on suppose qu'il appelle `POST /api/sorties/import` SANS `velo_id` (si un jour il en envoie un, ses sorties ne seront plus « à vérifier ») : à VÉRIFIER avec un premier envoi réel après déploiement. Pas testé : base Neon réelle, vrai serveur, téléphone, Render, réponse du serveur réelle dans le navigateur (simulée). La pastille n'existe que dans la liste des sorties du vélo affiché ; le sélecteur indique les sorties à vérifier des AUTRES vélos. Pas de pastille sur l'onglet Sorties lui-même. Rien fusionné dans `main` ; PR n° 7 toujours en brouillon.
  - Limites encore ouvertes sur cette branche : `/api/sauvegarde` renvoie `km_total` lu dans l'ancienne table `velo` (figée) ; les vrais kilomètres sont dans la liste `velos` de la même réponse ; sélecteur, création de vélo et réaffectation d'une sortie non relus en détail ni testés dans un navigateur ; « dernier vélo utilisé » et pastille « à vérifier » des sorties automatiques non faits ; photo des vélos non faite.
  - Aussi constaté : `main.py` de cette branche = syntaxe OK, un seul backslash (l. 68, Python, inchangé) ; dernier contrôle GitHub sur du code : run `40379653916` (commit `6330866`) en succès ; l'ancien run `40379448708` (commit `e45b99b`) avait échoué avant correction ; PR n° 7 non relue par Claude (GraphQL refusé). Non lu en détail par Claude : sélecteur et pages (JavaScript), création de vélo, réaffectation d'une sortie. Non testé : navigateur, téléphone, Neon, Render.

PRÉPARATION DE LA FUSION multi-vélos — 27/10/2026 (Claude, Math a dit « oui prépare la fusion »). ⚠ AUCUNE FUSION FAITE. Fusion dans `main` = déploiement automatique sur Render (auto-déploiement vérifié le 25/10) : seulement sur l'accord explicite de Math, donné APRÈS ses étapes 1 et 2 ci-dessous.
  - État : PR n° 7 (`reprise/2026-10-26-multivelos-completion` -> `main`), brouillon, tête `4fa1833`, 74 commits, 3 fichiers (`main.py`, `.github/workflows/maillons-check.yml`, `RELAIS_MAILLONS.md`), GitHub : `mergeable: true`, `mergeable_state: clean`. Commit `4fa1833` = fusion de `main` (`ff6c0f1`) dans la branche : SEUL conflit = `RELAIS_MAILLONS.md`, résolu en gardant la version de `main` et en recopiant tel quel les 44 lignes propres à la branche (section « Historique ChatGPT du chantier multi-vélos » et sections reprises à la fin) ; vérifié : aucune ligne de la branche perdue, code (`main.py`, `db.py`, `gpx_import.py`, `requirements.txt`, workflow) strictement IDENTIQUE à `4611780`. Dernière exécution de tests sur ce code : run `40471401154` (commit `4611780`) en succès ; aucun nouveau run sur `4fa1833` (rien de plus à tester : relais seul). Pour fusionner un brouillon : le passer en « prêt » (route `POST /repos/bigone1212/VTT-entretien/pulls/7/ccr/ready_for_review`, GraphQL indisponible dans les sessions Claude) puis fusionner par COMMIT DE FUSION (garde l'historique ; pas de squash).
  - Ordre pour Math (une étape à la fois) : (1) sauvegarde COMPLÈTE de la base sur Neon : projet VTT-entretien > page « Backup & restore » (activer « Enhanced view » si les options n'apparaissent pas) > branche racine (souvent `production`) > « Create snapshot » ; d'après la documentation Neon lue le 27/10/2026 les snapshots existent aussi en offre gratuite, MAIS 1 seul snapshot manuel y est permis (en supprimer un ancien si besoin) ; restauration : snapshot > « Restore » > « One-step restore » (l'état d'avant est gardé sous `<branche> (old)`). Libellés non vérifiés dans l'interface réelle de Math. EN PLUS, dans l'appli actuelle : bouton « 💾 Télécharger ma sauvegarde » (fichier JSON ; ATTENTION : la version en ligne actuelle est l'ancienne, elle n'exporte pas la fiche technique ni la date d'achat). (2) noter AVANT la fusion : kilométrage total affiché, nombre de sorties, nombre de lignes d'historique, valeurs de la fiche technique du CUBE (taille, pressions…). (3) Math dit « fusionne » ; Claude passe la PR en prêt et fusionne (commit de fusion), puis relève le commit de fusion et l'état du déploiement si possible (Render non accessible à Claude : Math regarde). (4) attendre la fin du déploiement Render (quelques minutes, la première requête peut être lente), ouvrir l'appli, entrer le code. (5) Vérifications de Math : entête « Mon CUBE » et sélecteur avec un seul vélo ; mêmes kilométrage total, sorties, historique et fiche technique qu'à l'étape 2 ; une pièce se remplace/s'ouvre comme avant ; onglet Sorties normal. (6) Pour essayer la création : créer directement un VRAI vélo (pas de vélo « test » : AUCUNE route ne permet de supprimer ou désactiver un vélo — `actif` existe en base mais n'est pas utilisé dans l'interface). (7) Après l'envoi automatique de 19h : la sortie doit arriver avec la pastille rouge « À vérifier » sur le dernier vélo utilisé ; sinon (pas de pastille) le script du PC envoie sans doute un `velo_id` : à regarder avec Claude. Claude/ChatGPT notent ensuite le résultat ici.
  - RETOUR ARRIÈRE (à dire clairement à Math) : la migration est ADDITIVE (tables `velos`, `mes_reglages_velo`, colonnes `velo_id`, `a_verifier`, moteur, batterie ; marqueurs dans `reglages` ; rien supprimé, anciennes tables `velo` et `mes_reglages` gardées). Mais après la fusion les kilomètres vivent dans `velos` : l'ANCIENNE table `velo` n'est plus mise à jour. Revenir au code précédent sur Render (« rollback ») n'est donc sûr QUE tout de suite après la fusion, avant tout nouveau kilomètre compté, nouveau vélo ou nouvelle sortie ; l'ancien code afficherait sinon des kilomètres figés et mélangerait les pièces de tous les vélos. Passé ce moment, la voie de secours est la restauration du snapshot Neon de l'étape 1 (les données saisies depuis la fusion seraient perdues) puis, si besoin, retour du code. Aucun rollback n'a été essayé.
  - Ce qui n'est PAS prouvé avant fusion (à répéter à Math) : tests faits sur bases de test (SQLite locale, SQLite et PostgreSQL 16 temporaires de GitHub, Chromium avec réponses du serveur simulées) ; PAS testé : base Neon réelle, vrai Render, téléphone, vraies données, script automatique de 19h, import GPX/Strava réel dans l'interface, onglets non couverts par le test navigateur. L'ajout d'un 2e vélo sur PostgreSQL n'est testé que par les tests GitHub (séquence). Premier démarrage sur Neon : la migration s'exécute au démarrage sous verrou PostgreSQL (`pg_advisory_xact_lock`).

NOUVELLE DEMANDE de Math — 26/10/2026, par Claude (3 demandes, traitées une par une ; les quatre premières demandes du 25/10 sont terminées et fusionnées) :
  [x] A. Survol 3D : le message « Appuie sur Lecture pour lancer le survol… » était au centre et cachait le circuit. Branche `reprise/2026-10-26-message-3d` (CSS de `.v3d-message` seulement, 2 règles ; fonctionnement inchangé) : le message est en haut, à droite de la légende des pentes, plus compact ; en paysage, même principe. Test sur page HTML générée avec fausse carte (la vraie carte 3D n'est pas testable chez Claude) : 3 tailles d'écran (390x800, 360x640, 844x390 paysage) x légende pentes et terrain : le message ne chevauche plus ni la légende ni la zone du circuit (avant : il chevauchait dans les 6 cas) ; 0 erreur JS. Non testé : vraie carte 3D, téléphone, Render. Fusionné dans `main` le 26/10/2026 avec l'accord explicite de Math (commit `0f8d0a8`, fusion sans conflit). À vérifier par Math après redéploiement Render : message en haut dans le vrai survol 3D. Déploiement Render non vérifié par Claude.
  [x] B. Réglages : « Apparence » et « Unités » sont repliables (fermées au départ), comme « Mes réglages vélo » et « Réglages de l'usure ». Branche `reprise/2026-10-26-cartes-repliables`, `main.py` seulement (même mécanisme `mr-repliable` que les cartes existantes, contenu inchangé). Tests sur page HTML générée : 4 cartes fermées au départ ; ouverture/fermeture OK ; choix de thème, de couleur et d'unité fonctionnent toujours et sont mémorisés ; 0 erreur JS ; aucun backslash ajouté. Non testé : téléphone, Render. Fusionné dans `main` le 26/10/2026 avec l'accord explicite de Math (commit `65efb80`, fusion sans conflit). À vérifier par Math après redéploiement Render : cartes Apparence et Unités repliables.
  [~] C. PLUSIEURS VÉLOS — discussion avec Math le 26/10/2026 (Claude) : les 5 points à décider sont TRANCHÉS. Aucun code écrit ; rien d'enregistré hors ce fichier. Décisions :
      1. Vélos : Math en a plusieurs et veut TOUS les cas prévus dès le départ. 8 types : VTT électrique (le CUBE actuel), VTT sans moteur, enduro, descente, gravel, gravel électrique, route, route électrique.
      2. Onglet Entretien : un sélecteur « Mon vélo » en haut de l'appli ; Entretien, Historique et composants suivent le vélo choisi (pas un onglet par vélo). Math a dit oui.
      3. Historique existant : rattaché au CUBE, sans rien supprimer.
      4. Sorties : un champ « vélo » par sortie. Chez Math, Strava met toujours le même vélo par défaut : l'équipement Strava n'est PAS fiable, il sert seulement d'indice. Import manuel (GPX ou archive) : Math choisit le vélo pour tout le lot. Envoi automatique de 19h (script sur le PC de Math, hors dépôt, on ignore s'il transmet le vélo) : la sortie est rangée d'office sur le DERNIER VÉLO UTILISÉ avec une pastille rouge « à vérifier » (choix de Math, Claude avait conseillé « Vélo à choisir ») ; elle compte provisoirement dans l'usure de ce vélo ; si Math change le vélo, l'usure des deux vélos est recalculée. Constaté dans le code : l'import de l'archive Strava lit déjà l'équipement Strava (main.py, environ lignes 3683, 10573, 10655) mais seulement pour filtrer ; il n'est pas gardé dans la sortie.
      5. Ajout d'un vélo : Math donne un nom et choisit un type parmi les 8 ; Maillons propose la liste de pièces habituelle pour ce type (batterie et moteur seulement si électrique), modifiable (ajouter, retirer) ; la fiche technique devient modifiable par vélo (marque, modèle, année, taille…). Le CUBE garde sa fiche actuelle (aujourd'hui écrite en dur pour le CUBE 2025). Math a dit oui.
      Étapes prévues (à valider par Math, une à la fois ; AUCUN code avant) :
      [x] C1. Code actuel lu le 26/10/2026 (lecture seule, commit b2541fd) : constats et plan ci-dessous. Rien n'a été exécuté ni modifié dans le code.
      [~] C2. EN COURS le 26/10/2026 : sur `reprise/2026-10-26-plusieurs-velos`, `/api/sauvegarde` exporte désormais la ligne complète `velo` et les lignes de `mes_reglages`, tout en conservant les clés déjà présentes. Commit de code : `7dd6a695446e675b5a3bbfaafa7d85651c925066`. Diff relu sur GitHub : seul `main.py` modifié (7 ajouts, 2 suppressions). Tests d'exécution et syntaxe non effectués ; ne pas fusionner. Math devra télécharger une sauvegarde avant toute migration ; aucune suppression ni migration sans son accord. Enregistré sur GitHub : code sur la branche de reprise ; point de relais `main` mis à jour. Local, non enregistré : rien. Fusion dans `main` seulement avec l'accord explicite de Math.
      [ ] C3. Branche `reprise/AAAA-MM-JJ-plusieurs-velos`, petites étapes testées : (a) table des vélos + CUBE créé avec l'existant rattaché ; (b) sélecteur « Mon vélo » ; (c) fiche technique par vélo ; (d) ajout d'un vélo par type ; (e) vélo sur chaque sortie + pastille « à vérifier » ; (f) recalcul de l'usure.
      [ ] C4. Fusion dans `main` seulement avec l'accord explicite de Math ; Render se met à jour à partir de `main`.
      Rappel : changement de fonctionnement et de base de données, donc prudence maximale ; ne pas toucher à db.py (initialisation) sans nécessité (voir section 7).
      CONSTATS C1 (numéros de ligne de main.py au commit b2541fd, approximatifs) :
      - Table `velo` (l.327) : UNE seule ligne (id = 1, contrainte CHECK id = 1) avec km_total, date_achat, km_maj_le, km_frac. Le code lit `WHERE id = 1` à une quinzaine d'endroits : /api/etat, /api/sync, remplacement de pièce, ajout/modification d'historique, import et suppression de sortie, sauvegarde.
      - Table `composants` (l.340) : pas de colonne vélo ; chaque pièce a son km_depart. `historique` est rattaché par composant_id : il suivra donc le vélo dès que les composants auront un vélo.
      - Table `sorties` (l.378) : pas de colonne vélo ; `debut` est UNIQUE. Une sortie postérieure à km_maj_le a km_compte = 1 et s'ajoute au km_total (ajuster_km_total, l.11671). Le calcul d'usure (/api/etat, l.11063) prend TOUTES les sorties : il faudra filtrer par vélo.
      - Fiche technique : table clé/valeur `mes_reglages`, globale, clés fixes MES_REGLAGES_CLES (l.549 : taille_cadre, pneus, pressions et réglages fourche/amortisseur, notes) ; texte « modèle CUBE 2025 » écrit en dur dans le HTML (l.3435).
      - Schéma du vélo : photo du CUBE tirée d'un site de boutique (l.3196) avec pastilles numérotées placées en pourcentage (pos_x, pos_y) ; ces positions n'ont de sens que pour CETTE photo.
      - Pièces du CUBE écrites en dur (COMPOSANTS_V2/V3, l.213-241 : Fox, Bosch, PowerTube…) : il n'existe aucun modèle de pièces par type de vélo.
      - `famille_de(nom)` (l.100) déduit la famille d'usure (freins, suspension, pneu, transmission) d'un MOT du nom de la pièce : les pièces des nouveaux vélos devront garder ces mots, sinon l'usure liée au terrain ne s'applique pas.
      - `reglages` (coefficients de terrain, poids du dénivelé) : globaux. Proposition : les garder communs à tous les vélos (à confirmer par Math).
      - /api/sauvegarde (l.12573) est INCOMPLÈTE : elle n'exporte ni `mes_reglages`, ni date_achat / km_frac / km_maj_le. À compléter AVANT toute migration.
      - init_db (l.315) : migrations par `ajouter_colonne` + marqueurs dans `reglages`, verrou PostgreSQL ; à ne pas casser. 28 appels fetch('/api/…') côté page.
      PLAN PROPOSÉ (petites étapes réversibles, sur la branche de reprise ; rien n'est supprimé) :
      a. Compléter /api/sauvegarde (velo, mes_reglages) ; Math télécharge une sauvegarde AVANT la migration.
      b. Nouvelle table `velos` (id, nom, type parmi les 8, électrique oui/non, km_total, km_frac, km_maj_le, date_achat…). Le CUBE y est créé avec id = 1 en copiant la ligne actuelle ; l'ancienne table `velo` reste en place, intacte.
      c. Colonne `velo_id` (défaut 1 = CUBE) ajoutée à composants et sorties ; fiche technique par vélo (nouvelle table ou colonne). Rien n'est supprimé ni déplacé.
      d. Toutes les lectures filtrent par velo_id ; sans précision, c'est le vélo 1 : l'appli reste utilisable pendant la transition.
      e. Ensuite seulement : sélecteur « Mon vélo » (vélo choisi gardé sur l'appareil, clé maillons_velo_actif), ajout d'un vélo par type avec pièces modèles, fiche technique par vélo, vélo sur chaque sortie + pastille « à vérifier », recalcul de l'usure.
      QUESTIONS Q2 et Q3 RÉSOLUES le 26/10/2026. Q2 : « dernier vélo utilisé » = vélo de la sortie la plus récente (validé par Math). Q3 : Math REFUSE de figer des coefficients de terrain communs à tous les vélos : il veut améliorer ce point plus tard. Conséquence : aujourd'hui les coefficients (table `reglages`) restent tels quels, sans aucun changement de comportement, mais le code doit les lire par une SEULE fonction (lire_reglages, l.87) pour qu'on puisse ajouter plus tard des coefficients propres à chaque vélo (avec repli sur les valeurs communes) sans tout réécrire. Ne pas décider à sa place de la forme future de ces coefficients.
      DÉCISION Q1 (Math, 26/10/2026) : photo des autres vélos = DERNIÈRE ÉTAPE du chantier, après sélecteur, fiche technique et sorties. À l'ajout d'un vélo, Math colle le lien de sa fiche (Décathlon, Opticycles ou autre) ; l'APPLI (sur Render, pas l'espace de Claude qui n'a pas accès à ces sites) lit la page, repère la photo principale et en garde une COPIE dans la base. Repli si la photo n'est pas trouvée ou si le site refuse : dessin simple fourni par l'appli selon le type, ou photo choisie par Math depuis son téléphone. Le CUBE garde sa photo actuelle (l.3196).
      Pastilles (demande de Math) : placer au mieux AUTOMATIQUEMENT les pastilles sur la photo, en partant de positions par défaut (en %) pour chaque type de vélo, car les photos Opticycles sont prises avec le même angle de profil et le même cadrage. Approximation, pas une garantie : Math ajuste ensuite avec le mode de placement existant (placementActif, route /api/composants/{id}/position). À tester sur de vraies photos avec Math ; non testable dans l'espace de Claude.

SUITE du temps 4 — 26/10/2026, par Claude : Math a vérifié sur l'appli en ligne. Verdict : profil correct dans les fenêtres qui s'ouvrent, mais encore trop écrasé dans la liste de l'onglet Sorties. Cause mesurée sur une fausse sortie de 80 km : dans la liste, le profil est dessiné en 600 x 235 puis réduit à environ 134 px de haut sur téléphone (la fenêtre agrandie fait 250 px), et l'échelle verticale minimale `total / 40` laisse les sommets à environ 30 % de la hauteur. Correction prévue sur la branche `reprise/2026-10-26-profil-liste` : échelle `total / 50` et hauteur de dessin 235 -> 270 en portrait (paysage inchangé), dans `dessinerProfil` / `construireProfil` seulement. Fusion dans `main` seulement avec l'accord de Math.

Fait sur la branche `reprise/2026-10-26-profil-liste` (2 lignes de `main.py`) : échelle `total / 50` et hauteur de dessin 270 en portrait. Tests sur une fausse sortie (page HTML générée, appli complète non démarrable chez Claude) : hauteur des sommets dans la liste 37 -> 53 px (80 km) et 70 -> 101 px (40 km), contre 55 et 102 px dans la fenêtre agrandie ; 0 erreur JavaScript ; syntaxe OK ; aucun backslash ajouté. Non testé : téléphone, vraie sortie, Render. Fusionné dans `main` le 26/10/2026 avec l'accord explicite de Math (commit `45ebacf`, fusion sans conflit). À vérifier par Math après redéploiement Render : sommets assez hauts sur une longue sortie dans la liste Sorties. Déploiement Render non vérifié par Claude.

Statut : EN COURS — fusion effectuée, validation visuelle utilisateur en attente
Objectif : temps 4 de la demande en quatre temps de Math : améliorer légèrement la hauteur du profil d'altitude dans l'onglet Sorties pour que les pics restent lisibles sur les longues distances, sans modifier les données GPX ni les autres fonctions.
Démarrée : 25/10/2026 — par : ChatGPT
Étapes prévues :
  [x] 1. Lire ce fichier de relais et vérifier les derniers commits de `main` : le code de l'application est à jour après le commit `1b1d4847808ac0bd2028cb5ce612b40eeb7132a5`.
  [x] 2. Examiner le code actuel de `main.py` : le profil est construit par `construireProfil(s, profil, largeur, hauteur, grand)`, autour de la ligne 6477 ; le profil dans la liste Sorties passe par `dessinerProfil(s)`.
  [x] 3. Ajustement ciblé enregistré sur la branche de reprise : seule l'échelle verticale du profil dans la liste Sorties est assouplie pour les longues distances. Les autres usages de `construireProfil` conservent leur échelle.
  [~] 4. Vérifier le diff et la syntaxe ; vérifications statiques faites, tests d'exécution et navigateur/téléphone non disponibles dans cette session.
  [x] 5. PR #6 fusionnée avec l'accord explicite de Math le 25/10/2026 ; commit de fusion `9a0ad76e6ca01487a06dfb7cf743b34ef67d5b3f`.
Enregistré sur GitHub :
- `main` : point de reprise `1d29868089a6b39675f4014e704402fe94e65467`.
- Branche `reprise/2026-10-25-profil-altitude-v2` : modification `main.py`, commit `286fcfa0b0d9e940117f4f835fa1a3987680e3dc`, fusionnée dans `main` par le commit `9a0ad76e6ca01487a06dfb7cf743b34ef67d5b3f`.
Local, non enregistré : rien
Fichiers modifiés pour cette étape : `main.py` uniquement pour le code de l'application ; ce fichier de relais pour le suivi.
Tests : diff GitHub relu ; seul `main.py` a été modifié (3 insertions, 3 suppressions). Tests navigateur/téléphone non faits. PR #6 fusionnée : https://github.com/bigone1212/VTT-entretien/pull/6. Déploiement Render déclenché automatiquement et en cours de construction au dernier contrôle ; attendre le déploiement, puis demander à Math de vérifier une longue sortie. L'ancienne PR #5 a été fermée comme remplacée.
Problèmes rencontrés : aucun à ce stade.
Prochaine action : attendre la fin du déploiement Render, puis demander à Math de vérifier le rendu sur une longue sortie, sur ordinateur et téléphone si possible.
Dernier commit de `main` avant la mise à jour de ce relais : `1d29868089a6b39675f4014e704402fe94e65467`.

À remplir dès qu'une tâche significative démarre, puis à effacer (en reportant l'essentiel en sections 2 à 8) quand elle est **terminée et vérifiée**. Modèle :

```
Statut : EN COURS / BLOQUÉE / TERMINÉE
Objectif : …
Démarrée : date et heure — par : Claude ou ChatGPT
Étapes prévues :
  [ ] 1. …
  [~] 2. … (commencée, non vérifiée)
  [x] 3. … (terminée et vérifiée)
Enregistré sur GitHub : étape → commit (vérifié le … )
Local, non enregistré : fichiers et nature des changements (ou « rien »)
Fichiers modifiés : …
Tests : fait / résultat — non fait
Problèmes rencontrés : …
Prochaine action : …
Dernier commit de main connu : …    Branche de reprise éventuelle : …
```

## 1. État du projet

**Maillons** : appli personnelle de suivi d'entretien du VTTAE de Math (CUBE Stereo Hybrid ONE44).

*Vérifié dans le code le 25/10/2026 :*
- Technique : FastAPI. Fichiers : `main.py` (≈ 12 400 lignes, ≈ 530 Ko, contient aussi tout le HTML/CSS/JS), `db.py` (107 lignes), `gpx_import.py` (482 lignes), `requirements.txt` (`fastapi`, `uvicorn`, `pydantic`, `psycopg[binary]`, **sans numéros de version**).
- Base de données (`db.py`) : PostgreSQL si la variable `DATABASE_URL` commence par `postgres://` ou `postgresql://` (Neon en ligne), sinon SQLite (fichier défini par `SQLITE_PATH`, par défaut `vtt_entretien_v3.db`).
- Accès protégé par un code : variable d'environnement `CODE_ACCES`, réglée côté Render. Si elle n'est pas définie, le serveur répond « Code d'accès non réglé » (erreur 503).
- 4 onglets présents dans le code : **Entretien**, **Historique**, **Réglages**, **Sorties**.
- Routes `/api/…` présentes : état, historique (ajout, modification, suppression, suppression multiple), synchronisation, remplacement/seuils/coefficients/position/suppression de composants, « mes réglages » (fiche technique), réglages, sorties (import, liste, suppression, terrain, modification, nom, surfaces, vidéos, photos), sauvegarde.
- Services externes appelés par l'appli : fonds de carte OpenStreetMap et Esri (satellite), Open-Meteo (météo), Overpass (plusieurs serveurs, noms de lieux 3D), Nominatim (nom de commune des zones).
- Stockage sur le téléphone (localStorage), clés : `maillons_favoris`, `maillons_vus`, `maillons_zones_noms`, `maillon_theme`, `maillon_mode`.

*Fonctions décrites par Math et visibles dans l'historique des commits (non re-testées lors de la création de ce fichier) :* Historique (filtre, calendrier), Réglages (fiche technique du vélo, apparence), Sorties (import GPX et Strava via le menu trois points ; filtres période / distance / favoris / zone géographique), pastilles rouges de nouveautés, fiche de sortie (carte satellite, profil, météo), vue 3D avec noms de lieux et panneaux de pente, favoris, partage d'une image de la sortie, export GPX.

## 2. Dernière intervention

**Contrôle — 26/10/2026 (Claude) : vérification de `main` au commit `e62c807` après les ajouts de ChatGPT (unités, profil d'altitude)**
- Comparaison avec `8a6ed0a` (couleurs fusionnées) : aucune fonction JS ni Python, aucun élément (id), aucune route supprimés ; ajouts seulement (unités : `lireUnites`, `fmtDistance`, `fmtAltitude`, `fmtVitesse`, `fmtTemperature`, `formaterHeure`, `appliquerUnites`, 5 listes dans Réglages + 1 pour le filtre de distance). Palettes de couleurs intactes.
- Précision : l'intervention 6 ci-dessous est intitulée « en cours / non fusionnée » mais elle est bien dans `main` (PR #6, fusion `9a0ad76`), de même que les unités (PR #3 et #4).
- Tests faits sur la page HTML générée (l'appli complète ne peut pas être démarrée dans l'espace de travail de Claude) : syntaxe OK, 0 erreur JavaScript, aucun backslash ajouté (3 caractères, inchangés, hors HTML/CSS/JS), listes d'unités et mémorisation (`maillon_unites`) OK, conversions justes (10 km = 6,21 mi ; 20 °C = 68 °F), couleurs et unités fonctionnent ensemble. Non testé : téléphone, Render, rendu du profil d'altitude sur une vraie longue sortie.

**Intervention 6 — 25/10/2026 : profil d'altitude un peu plus haut sur les longues sorties (en cours)**
- Code préparé sur la branche `reprise/2026-10-25-profil-altitude-v2`, commit `286fcfa0b0d9e940117f4f835fa1a3987680e3dc`, fichier `main.py) uniquement.
- Modification ciblée : le profil compact de la liste Sorties utilise désormais `total / 40` au lieu de `total / 30` comme borne de l'échelle verticale liée à la distance, seulement hors mode paysage et uniquement dans la liste. Cela devrait rendre les pics un peu plus hauts sur les longues sorties. La fenêtre agrandie et les autres profils ne changent pas.
- Vérification GitHub : comparaison de branche effectuée ; 1 commit sur la branche, 0 en retard au moment de la vérification, uniquement `main.py` modifié (3 insertions, 3 suppressions).
- Pas de test navigateur/téléphone ni de test visuel réel effectué. La modification n'est pas fusionnée et n'est pas déployée.
- Prochaine action : ouvrir et vérifier la PR, puis attendre l'accord explicite de Math avant la fusion.

**Intervention 5 — 25/10/2026 : reprise des unités d'affichage sur branche de test**
- Branche : `reprise/2026-10-25-unites`. Code de l'application modifié uniquement dans `main.py`, dernier commit de code `7c9ff2086de8c82ff25b306e736f0b77a20c57b2`.
- Ajout des réglages d'unités distance (km/mi), altitude/dénivelé (m/ft), vitesse (km/h/mph), température (°C/°F) et heure (24 h/12 h), conservés dans `localStorage` (`maillon_unites`). Conversions d'affichage ; données d'entretien conservées dans les unités internes existantes.
- Vérifications statiques et calculs de conversion simples effectués. Tests Python/JavaScript en exécution, navigateur, téléphone et rendu visuel non effectués ; le code ne doit pas être considéré comme validé.
- Math a accepté la fusion et le déploiement automatique Render le 25/10/2026. PR #2 créée ; fusion en attente de résolution du conflit de relais.
- Temps 4 (profil d'altitude plus haut pour les longues distances) non commencé, à traiter après validation des unités.
- Temps 1 : pastille rouge des onglets plus petite (`67e6a92`, dans `main`). Temps 2 : choix des couleurs de l'appli (`41f2129`), fusionné dans `main` avec l'accord de Math.

**Intervention 3 — 25/10/2026 : règle de publication**
- Math a validé : modifications de code sur branche `reprise/…` d'abord, fusion dans `main` seulement avec son accord (détail en section 0 bis). ChatGPT a confirmé le même jour avoir accès au dépôt et avoir lu ce fichier (déclaration de Math, non vérifiée par Claude).
- Fichier modifié : `RELAIS_MAILLONS.md` uniquement. Aucun code de l'appli modifié. Aucun déploiement déclenché volontairement.
- État des branches constaté sur GitHub : `main` et `feature/fiche-technique-velo` (**non examinée** ; contenu et utilité inconnus). Aucune branche `reprise/…`.

**Intervention 2 — 25/10/2026 (après la création du fichier) : protocole de reprise après interruption**
- Objectif : permettre la reprise du travail même si une session s'arrête en pleine tâche (limite d'utilisation).
- Fichier modifié : `RELAIS_MAILLONS.md` uniquement (ajout des sections « 0 bis » et « Tâche en cours », mise à jour des sections 0, 2, 6, 8). **Aucun autre fichier. Aucun déploiement déclenché volontairement.**
- Vérifié avant modification : dépôt local et GitHub identiques au commit `6ac4728`, aucune modification locale en attente.
- Décision à signaler : le code non testé, en cas de limite proche, va sur une branche `reprise/AAAA-MM-JJ` et non sur `main` (voir 0 bis, point 5). Choix fait pour ne pas risquer de publier du code non testé ; Math peut le modifier.
- Aucune branche `reprise/…` n'existe à ce jour.

**Intervention 1 — 25/10/2026 : création du fichier de relais (commit `6ac4728`)**
- Objectif : mettre en place ce fichier de relais.
- Fichier créé : `RELAIS_MAILLONS.md` (racine). **Aucun autre fichier modifié. Aucun déploiement déclenché.**
- Méthode : lecture du dépôt (clone, historique des 40 derniers commits, code), vérifications de la section 4.
- Limite : ce fichier est reconstruit **à partir du dépôt** (code et messages de commit), pas à partir des conversations passées avec Claude ou ChatGPT, auxquelles cette session n'a pas eu accès.

**Dernières interventions sur l'appli (d'après l'historique git ; seul `main.py` est modifié dans ces 40 commits, 39 d'entre eux le touchant)**

| Date | Auteur du commit | Résumé |
|---|---|---|
| 25/10, 19:44 | Claude | Pastille rouge des onglets un peu plus petite (`67e6a92`) |
| 25/10, 13:42 | Claude | Menus trois points : ouverture vers le haut en bas d'écran ; sélecteur d'apparence : texte blanc sur l'élément actif (`1dfff95`) |
| 25/10, 08:46 → 09:23 | Claude | Favoris (cœur, filtre) ; partage en image façon Komoot ; export GPX corrigé (altitude et heure) ; partage par lien secret **ajouté puis retiré** (`4264ffc` → `4c973ac`) |
| 24/10, 21:08 → 21:53 | Claude | Filtre distance ; imports GPX/Strava dans le menu trois points ; filtre par zone (carrés de 0,25°, puis nom de commune via Nominatim) ; cercle d'attente en 3D ; serveurs de secours pour les noms de lieux ; **restauration de la fiche de sortie** (`1fccd8c`) |
| 24/10, 18:07 → 18:59 | bigone1212 (compte du propriétaire du dépôt ; très probablement les modifications faites avec ChatGPT) | Nombreux ajustements des noms de lieux et du survol 3D, terminés par `08af933` : retour exact à la version `7bd9fe4` de la recherche de lieux |
| 24/10, 13:54 → 15:07 | bigone1212 | Fiche technique du vélo (composants CUBE 2025, icônes), repères de pente et noms de lieux en 3D, fusion fiche vélo + repères 3D |

*Le lien auteur ↔ outil est une déduction : les commits signés « Claude » que j'ai ouverts portent la mention Co-Authored-By Claude ; le commit « bigone1212 » que j'ai ouvert (`08af933`) n'en porte pas. Les messages de commit disent ce qui a été voulu, pas que cela a été testé.*

## 3. Décisions techniques

À ne pas remettre en cause sans raison.

1. **Architecture en un seul fichier** (`main.py` contient HTML, CSS et JavaScript). Choix de Math ; ne pas découper sans demande. Conséquence : tout changement visuel touche `main.py`.
2. **Pas de backslash dans le HTML/CSS/JS de `main.py`.** Vérifié le 25/10/2026 : une seule occurrence dans tout le fichier, ligne 68, dans du code Python (`b"\xff\xd8\xff"`, reconnaissance d'une image JPEG). À conserver tel quel.
3. **Base à deux modes** (SQLite en local, PostgreSQL en ligne selon `DATABASE_URL`) via `db.py`. Un commit antérieur (`b99b5f1`) évite des « deadlocks » à l'initialisation PostgreSQL : ne pas modifier l'initialisation sans nécessité.
4. **Partage = image uniquement.** Un partage par lien secret (page publique) a été développé puis **volontairement retiré** (`4264ffc` puis `4c973ac`, message : « le partage reste une image »). La raison exacte n'est pas écrite dans le dépôt. Ne pas le réintroduire sans demande explicite de Math.
5. **Noms de lieux en 3D : zone fragile.** Plusieurs essais successifs ont eu lieu le 24/10 (commits `7bd9fe4` à `08af933`), terminés par un retour exact à `7bd9fe4`, puis ajout de serveurs de secours (`30537f4`). La version actuelle fonctionne d'après les derniers commits, mais **je n'ai pas pu le vérifier**. Ne pas retoucher sans raison.
6. **Zones géographiques** : recherche par carrés de 0,25° ; nom de la commune via Nominatim, avec cadence limitée (le code rappelle que Nominatim demande au plus une requête par seconde) ; noms gardés sur l'appareil (`maillons_zones_noms`). Choisi parce que plus rapide qu'Overpass (message de `fce5735`).
7. **Favoris gardés sur le téléphone** (`maillons_favoris`), pas dans la base. Conséquence : non synchronisés entre appareils.
8. **Leçon de l'assemblage perdu** : la fiche de sortie (carte, profil, statistiques, météo) a disparu lors d'un assemblage de versions et a dû être remise (`1fccd8c`, +544 lignes). Avant et après tout assemblage, vérifier qu'aucune fonction n'a disparu.

## 4. Tests

**Réellement effectués le 25/10/2026, sur le commit `67e6a92`**
- Syntaxe Python de `main.py`, `db.py`, `gpx_import.py` : **OK** (analyse de la syntaxe sans exécution).
- Recherche de backslash dans `main.py` : 1 occurrence, hors HTML/CSS/JS (voir section 3).
- Recherche simple de secrets écrits en dur dans les fichiers `.py` (motifs mot de passe / jeton / clé / secret suivis d'une valeur) : **aucun trouvé**. Limites : ne couvre ni l'historique git ni tous les motifs possibles.
- Fichiers modifiés dans les 40 derniers commits : `main.py` uniquement.

**Non effectués (et donc à ne pas supposer réussis)**
- **Démarrage de l'appli** : impossible dans l'environnement de cette session (installation de FastAPI impossible, pas d'accès au réseau pour les paquets).
- Tests dans un navigateur, sur téléphone, et sur Render.
- Test des fonctions décrites en section 1 (import GPX/Strava, 3D, partage d'image, filtres, favoris…).
- Les tests faits lors des interventions précédentes **ne sont pas consignés** dans le dépôt : on ne peut ni les confirmer ni les infirmer.
- Il n'existe **aucun test automatique** dans le dépôt.

## 5. Problèmes connus

| Sujet | État | Statut de la cause |
|---|---|---|
| Noms de lieux 3D (Overpass) | Nombreuses retouches le 24/10 ; état actuel non vérifié ici | Cause suspectée, **non confirmée** : indisponibilité ou lenteur des serveurs Overpass publics (c'est ce que disent les messages de commit, ex. « éviter les échecs Overpass ») |
| Cadence Nominatim pour les zones | Liste construite progressivement ; peut être lente avec beaucoup de sorties | Limite du service (1 requête/seconde, indiquée dans le code), **confirmée par le code** |
| `requirements.txt` sans versions | Un déploiement peut installer des versions plus récentes que celles utilisées jusqu'ici | **Constat vérifié** ; aucun incident connu lié à cela |
| Pas de `.gitignore` | Si l'appli est lancée en local dans le dossier du dépôt, le fichier SQLite pourrait être ajouté par erreur à un commit | **Constat vérifié** ; ne pas faire `git add .` sans contrôle |
| Aucun problème en cours signalé dans le dépôt | — | Les problèmes constatés par Math dans les conversations ne sont pas visibles ici : **les ajouter dans ce tableau** |

## 6. Travail restant

- **En cours** : temps 4, profil d'altitude un peu plus haut pour les longues sorties ; code préparé sur `reprise/2026-10-25-profil-altitude-v2`, commit `286fcfa0b0d9e940117f4f835fa1a3987680e3dc`, non fusionné.
- **Terminé** : temps 3, choix des unités d'affichage fusionné dans `main` avec les corrections du carnet d'entretien et du compteur total ; Math a confirmé que l'affichage fonctionne.
- **Prochaine étape** : ouvrir et vérifier la PR du temps 4. Fusion dans `main` seulement après accord explicite de Math.
- **À faire (sans urgence, non commencé)** : examiner la branche `feature/fiche-technique-velo` par rapport à `main` (lecture seule) et consigner ici ce qu'elle contient, avant toute décision.
- **Prochaine étape recommandée** : à la prochaine modification, démarrer l'appli (ou la tester sur Render) et consigner en section 4 ce qui a été réellement vérifié.

## 7. Précautions

**Fonctionnalités à préserver** (d'après la liste de Math) : onglets Entretien, Historique (filtre, calendrier), Réglages (fiche technique, apparence), Sorties (import GPX et Strava, filtres période / distance / favoris / zone), pastilles rouges de nouveautés, fiche de sortie (carte satellite, profil, météo), vue 3D (noms de lieux, panneaux de pente), favoris, partage d'image, export GPX, code d'accès, sauvegarde (`/api/sauvegarde`).

**Zones à ne pas modifier sans nécessité**
- Recherche des noms de lieux en 3D (voir section 3, point 5).
- Initialisation de la base et `db.py` (deadlocks PostgreSQL déjà rencontrés).
- Contrôle du code d'accès (`verifier_auth`).
- Données existantes : ne jamais supprimer ni migrer sans accord de Math (la base en ligne contient son historique d'entretien et ses sorties).

**Règles de sécurité**
- Ne jamais écrire dans le dépôt de clé, mot de passe, jeton, `DATABASE_URL` ni valeur de `CODE_ACCES`.
- Risque de régression principal : fichier unique de plus de 12 000 lignes ; une réécriture complète peut faire disparaître des fonctions sans erreur visible (déjà arrivé).
- Une demande de graphisme ne doit pas changer le fonctionnement.

## 8. État GitHub / Render

- **Dernier commit de `main` vérifié avant la présente mise à jour : `00c7371dd72ae910882552750b5a18f0089c1c41`** (26/10/2026).
- Commits de relais : `6ac4728` (création du fichier) et `b8ef78e` (protocole de reprise), tous deux vérifiés sur GitHub le 25/10/2026. Le commit de l'intervention 3 (règle de publication) vient **après** : son numéro n'est pas connu au moment de l'écriture, consulter l'historique de `main` sur GitHub.
- Dernier commit de **l'appli** (code) : `67e6a92`. Les commits de relais ne modifient que ce fichier.
- Branches vérifiées lors de la reprise : `main`, `feature/fiche-technique-velo` (non examinée), `reprise/2026-10-25-couleurs` et `reprise/2026-10-25-unites`. La branche unités n'est pas fusionnée dans `main`.
- Chaque envoi sur `main` peut déclencher une mise à jour de Render si la mise à jour automatique est active (non vérifié) : un commit qui ne modifie que ce fichier ne change pas l'appli, mais peut provoquer un redéploiement identique.
- **Render : vérifié via la connexion Render le 25/10/2026**. Service `VTT-entretien`, branche `main`, auto-déploiement activé à chaque commit. URL : `https://vtt-entretien.onrender.com`. La fusion déclenchera donc un déploiement automatique ; le résultat du déploiement après fusion reste à vérifier.

## Point de reprise ChatGPT — 26/10/2026, mise à jour après l'étape de lecture multi-vélos

- Branche de code de test active : `reprise/2026-10-26-multivelos-base-main`, basée sur le commit `a3926efcd33e44090faba18c174b1f2deef46e4a`. Ne pas fusionner dans `main` ni déployer sans accord explicite de Math.
- Contrôle antérieur confirmé : workflow `40363163830`, commit `8943ba1ca670e3e91c8fa42db47963bc2bcc4b60`, terminé avec succès. Il vérifie les filtres de lecture de `/api/historique` et `/api/sorties`.
- [~] Nouvelle étape : `POST /api/historique` accepte maintenant `velo_id` (défaut 1 pour préserver le fonctionnement actuel), vérifie que le vélo est actif et que le composant appartient à ce vélo, utilise le kilométrage du registre `velos`, et enregistre `velo_id` dans `historique`. La mise à jour de `km_depart` est également limitée au composant de ce vélo.
- Enregistré sur GitHub, branche de test : `main.py`, commit `815b759345b45ad9c1800e566f86ed3f85c650bf`.
- Contrôle GitHub Actions déclenché pour ce commit : run `40363637688`, état `in_progress` au dernier contrôle. Lien : https://github.com/bigone1212/VTT-entretien/actions/runs/40363637688
- Tests réellement effectués : inspection du diff et vérification de la cohérence des requêtes SQL par lecture. Syntaxe complète et workflow en attente au moment de cette note ; aucun test d'API réel, navigateur, téléphone, Neon ou Render effectué.
- Local, non enregistré : rien.
- Fichiers de l'application modifiés : `main.py` uniquement. Le présent fichier de relais est mis à jour sur `main` pour conserver le point de reprise ; aucun changement de code n'est fait sur `main`.
- Risque restant : les opérations de suppression et de modification de l'historique, ainsi que les écritures de sorties et les réglages/kilométrages, ne sont pas encore toutes isolées par vélo. Ne pas afficher le sélecteur multi-vélos avant d'avoir sécurisé l'ensemble des opérations concernées.
- Prochaine action : vérifier le résultat du run `40363637688`. S'il réussit, étendre les contrôles automatiques pour couvrir cette route d'écriture avant de poursuivre avec une seule route à la fois.

---

## Archives conservées de la branche multi-vélos

### Historique ChatGPT du chantier multi-vélos — repris tel quel de la branche `reprise/2026-10-26-multivelos-completion` lors de la préparation de la fusion (27/10/2026, Claude). Ces lignes datent du 26/10/2026 ; elles sont antérieures aux corrections de Claude ci-dessus (kilomètres au redémarrage, plantage du sélecteur, règle « dernier vélo utilisé »), qui font foi quand elles diffèrent.

REPRISE PAR CHATGPT — 26/10/2026 : préparation de la fonctionnalité multi-vélos avant validation utilisateur.
- Branche dédiée : `reprise/2026-10-26-multivelos-completion`. Aucune modification de `main`, aucune fusion et aucun déploiement effectués.
- Objectif : créer et sélectionner plusieurs vélos, isoler les données et réglages personnels, préserver l'historique du CUBE, et permettre de réaffecter une sortie sans fausser les compteurs.
- Modifications enregistrées dans `main.py` :
  - Sélecteur « Mon vélo » et création de vélos parmi les huit types.
  - Composants de départ adaptés au type, avec moteur/batterie seulement pour les vélos électriques.
  - Champs moteur/batterie ajoutés au registre ; fiche technique des nouveaux vélos affichée et modifiable.
  - Réglages personnels stockés dans `mes_reglages_velo`; anciens réglages copiés vers le CUBE sans supprimer la table historique.
  - Appels API liés au vélo sélectionné ; kilomètres, composants, interventions, sorties et coefficients de pièces filtrés par vélo.
  - Pastilles de nouveauté séparées par vélo, sauvegarde étendue au registre et aux réglages personnels.
  - Réaffectation d'une sortie vers un autre vélo avec correction des kilomètres comptabilisés sur l'ancien et le nouveau vélo.
  - Un nouveau vélo commence sans date de synchronisation kilométrique ; ses sorties importées peuvent donc alimenter son compteur. Les coefficients de terrain restent globaux et inchangés.
- Modifications de `.github/workflows/maillons-check.yml` : déclenchement sur la branche de reprise et sur PR ; tests migration SQLite/PostgreSQL et test d'intégration SQLite pour création, composants selon type, réglages séparés, modification de fiche et transfert d'une sortie.
- **Tests GitHub Actions vérifiés : run `40373004664`, commit `3c265ee64c93e9eef82627612243fd35bb586ca2`, conclusion `success`.** Étapes réussies : syntaxe Python, migration SQLite avec données historiques, démarrage/migration PostgreSQL 16 temporaire, relance idempotente, test d'intégration multi-vélos et vérification statique du script. Un premier run `40372847935` a échoué car PostgreSQL refuse `WHERE 1`; correction enregistrée en `WHERE TRUE`, puis le run `40373004664` a réussi.
- Limites restantes : test navigateur/téléphone non réalisé ; photo personnalisée des nouveaux vélos à faire à l'étape prévue ; affectation des futures sorties automatiques « à vérifier » non intégrée, car le mécanisme d'import automatique correspondant n'est pas présent dans les routes actuelles. Ne pas considérer la fonctionnalité entièrement validée.
- Pull request de brouillon : [PR #7](https://github.com/bigone1212/VTT-entretien/pull/7). Elle n'est pas fusionnée. La comparaison avec `main` est divergente ; le relais a été réconcilié avec la version récente de `main` et la PR est actuellement signalée comme fusionnable. Recontrôler son état avant toute fusion.
- Local, non enregistré : rien.
- Prochaine étape : relire la PR et vérifier le statut des contrôles les plus récents ; corriger si nécessaire, puis demander à Math s'il souhaite fusionner. Ne pas fusionner sans son accord explicite.

### Historique précédent — état de main au démarrage



REPRISE PAR CHATGPT — 26/10/2026 :
- Objectif : valider la migration C3(a) « Plusieurs vélos » sur des moteurs SQLite et PostgreSQL de test avant toute fusion.
- État GitHub : branche de code `reprise/2026-10-26-plusieurs-velos`. Elle reste divergente de `main` ; le dernier comparatif avait 18 commits en avance et 4 en retard. Ne pas fusionner automatiquement.
- Tests réussis : workflow GitHub Actions `40352096393`, commit de branche `42a16b17f86d36ce67367bb022939e003715c959`, job `121674601397`. Vérifiés dans les journaux : syntaxe de `main.py`, installation des dépendances, véritable démarrage de l'application sur SQLite temporaire et PostgreSQL 16 éphémère, conservation des données historiques (2700 km, dates, composant, intervention, sortie, réglage), rattachement des anciens composants/sorties au CUBE id 1, puis deuxième démarrage sans doublons.
- Incident de test corrigé : le premier essai PostgreSQL `40351998345` a échoué à cause de mauvais indices dans les assertions du test (les valeurs migrées étaient bien présentes). Les indices ont été corrigés dans le workflow ; l'exécution suivante a réussi. Aucun échec applicatif identifié par cet incident.
- Enregistré sur GitHub : workflow de test `.github/workflows/maillons-check.yml` sur la branche de reprise, commit `42a16b17f86d36ce67367bb022939e003715c959`. Mise à jour du relais de la branche de reprise à enregistrer après ce bilan.
- Local, non enregistré : rien.
- Fichiers modifiés pour cette étape : `.github/workflows/maillons-check.yml` sur la branche de test uniquement. Aucun changement à `main.py`, `db.py` ou `requirements.txt`.
- Limites : PostgreSQL testé dans un conteneur temporaire GitHub Actions, pas sur Neon ; tests navigateur, téléphone et Render non faits. Aucun accès ni changement à la base de production, aucune fusion de code ni déploiement de code.
- Prochaine action : passer à la prochaine sous-étape C3(b/c) seulement après avoir revu précisément le périmètre et les dépendances de l'interface multi-vélos ; conserver la migration validée séparément. Fusion dans `main` uniquement avec l'accord explicite de Math.



## Reprise ChatGPT — 26/10/2026, suite après accord de poursuivre sans fusion

- Consigne confirmée par Math : **ne pas fusionner la PR #7**, continuer uniquement sur `reprise/2026-10-26-multivelos-completion`, ne pas modifier `main`, ne pas déployer.
- État vérifié avant cette étape : PR #7 ouverte, brouillon, non fusionnée ; `main.py` de la branche contient déjà les routes de lecture/écriture par vélo, dont ajout/modification/suppression des interventions, réglages personnels, composants, import et gestion des sorties.
- Modification enregistrée sur la branche de test : `.github/workflows/maillons-check.yml`, commit `69b8d72499e9ad0ba8bdfc4b100479eb0edc091c`. Ajout de contrôles d'intégration qui vérifient qu'un vélo ne peut pas modifier les seuils d'un composant d'un autre vélo, ni modifier/supprimer une intervention qui lui appartient pas ; le test vérifie aussi que l'intervention reste intacte et peut ensuite être supprimée par le bon vélo.
- Workflow GitHub Actions `40374860008` sur le commit `69b8d72499e9ad0ba8bdfc4b100479eb0edc091c` : **terminé avec succès**. La syntaxe, les migrations SQLite/PostgreSQL et les tests d'isolation des interventions/seuils sont passés : https://github.com/bigone1212/VTT-entretien/actions/runs/40374860008
- Étape suivante également enregistrée : commit `1c9dd627bb6c3e16ae3d5861806f2b3c28b24544`, fichier `.github/workflows/maillons-check.yml`, ajoute un test d'import d'activité simulée afin de vérifier que la sortie est affectée au vélo demandé, que ses kilomètres sont incrémentés uniquement sur ce vélo et que la suppression par un autre vélo est refusée.
- Aucun fichier de l'application (`main.py`) modifié dans cette étape ; aucune opération sur `main`, aucune fusion, aucun déploiement, aucune connexion à la base de production.
- Limites toujours ouvertes : test visuel sur navigateur/téléphone non réalisé ; photos personnalisées des vélos non encore ajoutées ; affectation automatique des futures sorties importées avec statut « à vérifier » non intégrée car aucun mécanisme d'import automatique n'a été trouvé dans les routes actuelles. Les coefficients de terrain restent globaux conformément à la décision de Math.
- Le run GitHub Actions `40375125354` sur le commit `1c9dd627bb6c3e16ae3d5861806f2b3c28b24544` a **réussi** : syntaxe, migrations SQLite/PostgreSQL et test d'import (analyse GPX simulée), kilométrage isolé et refus de suppression d'une sortie depuis un autre vélo : https://github.com/bigone1212/VTT-entretien/actions/runs/40375125354
- Le run GitHub Actions `40375622265` sur le commit `aa47a3edc9468c1d6812e0899ef433ede614b24e` a **réussi** : les lectures de l'état d'entretien, du carnet et des sorties sont maintenant vérifiées pour s'assurer qu'elles restent propres au vélo sélectionné : https://github.com/bigone1212/VTT-entretien/actions/runs/40375622265
- Les tests d'import simulent la sortie déjà analysée par `gpx_import`; ils ne valident pas le parseur GPX lui-même. Aucun test visuel navigateur/téléphone ni test Render/Neon n'a été effectué.
- Suite proposée : une vérification visuelle sur navigateur/téléphone reste nécessaire avant fusion. Les photos personnalisées sont réservées à une étape ultérieure. L'affectation automatique des sorties « à vérifier » ne peut pas être intégrée sans définir/ajouter le mécanisme d'import automatique; ne pas modifier les zones 3D ni les filtres.


## Mise à jour de reprise — 26/10/2026, tests de lecture complétés

- Commit de tests : `aa47a3edc9468c1d6812e0899ef433ede614b24e`, fichier `.github/workflows/maillons-check.yml`. Le test vérifie aussi que `GET /api/etat` ne renvoie pas les composants d'un autre vélo, en plus des vérifications du carnet et des sorties.
- GitHub Actions `40375622265` : **succès**. Syntaxe Python, migrations SQLite et PostgreSQL temporaires, création/fiche/réglages/composants par vélo, transfert de sortie, import simulé, calcul et suppression de kilomètres, refus d'accès croisé entre vélos et lectures filtrées : https://github.com/bigone1212/VTT-entretien/actions/runs/40375622265
- Le test d'import simule le résultat du parseur `gpx_import`; il ne remplace pas un test du parseur sur un véritable fichier GPX. Aucun test visuel navigateur/téléphone ni test sur Neon/Render.
- État de publication vérifié : `main` reste au SHA `69142d7f095b350c4393965e093d7c9c7a37140e`; PR #7 toujours ouverte, brouillon et non fusionnée. GitHub signale actuellement `mergeable_state: dirty`; la branche de test et `main` ont divergé, avec un commit supplémentaire sur `main` qui ne modifie que `RELAIS_MAILLONS.md`. Réconcilier le relais avant toute fusion future. Ne pas résoudre cela en modifiant `main` maintenant.
- Prochain travail utile : vérification visuelle de la sélection et du changement de vélo sur navigateur et téléphone. Photos personnalisées et import automatique restent des étapes séparées ; l'import automatique nécessite de définir l'intégration/source avant de pouvoir attribuer les futures sorties avec le statut « à vérifier ».


## Vérification de l’interface — 26/10/2026

- Inspection du JavaScript de main.py : un défaut a été repéré dans la reconnexion automatique quand le code d'accès était déjà conservé en session. Le démarrage appelait /api/etat mais n'appelait pas chargerVelos(), donc le sélecteur « Mon vélo » pouvait rester vide jusqu'à une nouvelle connexion manuelle.
- Correction ciblée enregistrée sur la branche de test dans main.py, commit 86c3ebf043a06008c378a18acda77ea6739c8e86 : au démarrage/reconnexion automatique, charger d'abord la liste des vélos, puis charger l'état et les données associées.
- Contrôle ajouté dans .github/workflows/maillons-check.yml : vérifier que le sélecteur est chargé avant l'état et vérifier la syntaxe de chaque script JavaScript intégré avec Node.
- Workflow 40379653916, commit 6330866a9b09120f31f59730367be3d35ef0b440 : **succès**. Syntaxe Python, contrôle du démarrage et syntaxe JavaScript, migrations SQLite/PostgreSQL temporaires et tests d'intégration multi-vélos passés : https://github.com/bigone1212/VTT-entretien/actions/runs/40379653916
- Le premier essai du nouveau contrôle JavaScript (40379448708) a échoué à cause d'une expression de recherche trop échappée dans le test, avant d'atteindre les tests d'application. Le contrôle a été corrigé et le run final 40379653916 passe entièrement.
- Vérification visuelle réelle dans un navigateur sur ordinateur/téléphone : **non réalisée** faute d'outil navigateur disponible dans cette session. La validation actuelle reste statique et automatique; elle ne prouve pas le rendu visuel ni les interactions en situation réelle.
- Aucun déploiement déclenché. Ne pas toucher à main. La PR #7 reste brouillon et non fusionnée; GitHub signalait encore un état de fusion dirty car main a une mise à jour distincte du fichier de relais. Réconcilier ce fichier avant toute fusion future, avec l'accord explicite de Math.


# Reprise — 13/11/2026 — lecture 3D bloquée pendant la recherche des lieux

- Retour de Math : après le dernier déploiement, le bouton Lecture ne lance plus le survol.
- Cause identifiée dans `main.py` : le gestionnaire de chargement de la carte attendait (`await`) la fin de `poserReperesV3d()`, qui lance les requêtes IGN / OpenStreetMap, avant de passer `v3d.prete` à vrai. Si les services géographiques tardent, la lecture reste bloquée.
- Correctif enregistré sur la branche `reprise/2026-11-13-maillons-complet-test`, commit applicatif `00ec26c5a0e2fe842b1e3f39fcdc5b2ba76e76f8` : la lecture est maintenant autorisée dès que la carte est chargée ; la préparation des pentes, de la Vmax et des noms de lieux continue en arrière-plan.
- Aucun changement sur `main`, aucune fusion, aucune opération Neon et aucune modification de données.
- Render `maillons-test-2026` a `autoDeploy=no` : le code n'est pas encore déployé. **Tâche en cours : déclencher le déploiement manuel sur le service de test uniquement, puis vérifier son statut Live et les journaux.**
- Tests navigateur réels non effectués à ce stade ; ne pas annoncer le correctif validé avant l'essai de Math.


# Mise à jour — 13/11/2026 — enrichissement des noms du fond CARTO / OpenStreetMap

- Commit applicatif : `60f43fc3a547810dca03563d168fb000d521af8a`, uniquement dans `main.py`.
- La deuxième carte utilise des tuiles raster CARTO Voyager, dont les noms proviennent notamment des données OpenStreetMap. Les inscriptions des images ne sont pas directement lisibles comme des données ; le serveur interroge donc les objets OSM correspondants.
- Recherche OSM élargie aux cours d'eau, plans d'eau, forêts/bois, zones humides, plages, falaises, parcs, réserves, zones protégées, sites historiques et attractions/musées, en plus des villages, lieux-dits, sommets, cols et points de vue déjà recherchés.
- Les coordonnées OSM d'origine sont conservées ; les lieux sont toujours filtrés selon leur distance réelle au tracé et enregistrés dans la bibliothèque géographique partagée.
- Limite : les noms de rues et tous les libellés visuels de CARTO ne sont pas extraits automatiquement. La recherche OSM enrichie couvre les principaux objets géographiques nommés, pas une lecture OCR des tuiles.
- Vérifications automatiques GitHub à attendre ; aucun test navigateur réel effectué à ce stade. Aucun changement sur `main`, aucun déploiement Render déclenché dans cette étape, aucune opération Neon.
- Tâche en cours : vérifier le workflow GitHub, puis déployer uniquement sur Render test après validation automatique.

- Résultat du workflow GitHub `43511103831` sur le commit applicatif `60f43fc3a547810dca03563d168fb000d521af8a` : échec dans l'étape de test multi-vélos, avec `TypeError: importer_sortie() missing 1 required positional argument: 'background_tasks'`. Le même échec exact est présent sur le commit de base `688d637` (workflow `43509325125`) : il est antérieur à cet enrichissement OSM et ne vient pas de la modification géographique. La syntaxe Python, le chargement initial, l'installation et les étapes précédentes sont passés. Ne pas déployer tant que ce blocage n'est pas traité ou explicitement accepté.


## 13/11/2026 — correction du test d'import GPX

- Le test d'intégration appelait `importer_sortie()` sans fournir le paramètre obligatoire `background_tasks`. Les journaux ont confirmé que le même défaut était présent avant l'enrichissement OSM.
- Correction limitée à `.github/workflows/maillons-check.yml` : le test fournit maintenant `main.BackgroundTasks()`, sans modifier le fonctionnement de l'application.
- Commit : `089126d8c72d8a1ee71c4223149443fe80428e0c`. Vérification GitHub Actions en cours.
- Render test toujours configuré sur cette branche avec auto-déploiement désactivé. Ne déclencher le déploiement test qu'après succès du workflow. Aucun changement sur `main`, aucune opération Neon ni base de production.
- Tâche en cours : attendre et examiner le résultat du workflow, puis déployer uniquement sur `maillons-test-2026` si les contrôles passent.

- Après correction du paramètre `background_tasks`, le test d'import GPX passe. Le run `43511512397` a ensuite révélé un deuxième défaut ancien du contrôle statique : le gestionnaire `@app.on_event("startup")` était compté à tort comme une route HTTP et réclamait un contrôle de vélo. Correction limitée au workflow : les événements `on_event` sont exclus du recensement des routes. Commit `2e2125ffdaaf5a39bf451a39e925f8710411c836`; nouveau contrôle en cours. Aucune modification du code applicatif dans ces corrections de tests.

- Le run `43511732071` a passé la correction du recensement des routes, puis a révélé que le test générique de cloisonnement n'acceptait pas non plus le paramètre `background_tasks` de `importer_sortie`. Ajout de sa création dans le générateur d'arguments du test (`main.BackgroundTasks()`), toujours sans changer `main.py`. Commit `6932d37779d84300dc9198a36d6fb734c99752f9`; nouveau workflow en attente.

- Le run `43511929360` a confirmé que le contrôle statique était corrigé, puis a trouvé deux autres helpers de tests GPX qui appelaient encore `importer_sortie` sans `background_tasks`. Ils fournissent maintenant `main.BackgroundTasks()` eux aussi. Commit `a96d440df0d67ad39f063970a95a19b10b0ba7db`; nouvelle vérification en cours. Aucun changement applicatif.


## 13/11/2026 — correction et vérification des couches WFS IGN

- Commit applicatif : `017e40734bb39fdfdf3a5f7ad967844027d25b4e`, sur la branche de test existante uniquement.
- BD TOPO : conservation de la couche `BDTOPO_V3:lieu_dit_non_habite`, dont le nom est référencé dans le catalogue IGN.
- BD CARTO : correction vers `BDCARTOV5_BDD_WLD_WGS84G_223:lieu_dit_non_habite`. La couche erronée `BDCARTO_V5:lieu_dit_non_habite` a été retirée.
- Lecture des noms rendue tolérante aux noms de propriétés en minuscules ou majuscules. Les réponses OGC d'erreur en JSON ne sont plus considérées comme des réponses valides.
- Les objets restent filtrés à 200 m du tracé et leurs coordonnées sources sont conservées.
- Sources de vérification : documentation WFS Géoplateforme et catalogue IGN ; le catalogue référence explicitement la couche BD CARTO versionnée. La requête WFS réelle sur un parcours GPX n'a pas encore été exécutée depuis Render.
- Workflow GitHub à contrôler après ce commit. Aucun déploiement déclenché, aucune modification de `main`, aucune opération Neon ou base de production.
- Tâche en cours : vérifier le workflow et contrôler les réponses réelles des deux couches avant de demander le déploiement de test.


## Tâche en cours — 14/11/2026 — Préparation de tous les parcours géographiques
- Branche : `reprise/2026-11-13-maillons-complet-test`.
- Commit : `97cb0790d5143c802a69aab6c6cda74b8147dda6`.
- Dans `main.py`, au démarrage, chaque sortie GPX sans entrée dans `recherche_lieux_gpx` est ajoutée à la file avec `ON CONFLICT DO NOTHING` : les résultats déjà traités ne sont pas écrasés.
- La file est ensuite traitée en arrière-plan, une sortie après l'autre, via un thread daemon ; le serveur reste disponible.
- Les nouveaux imports conservent leur déclenchement existant.
- Aucun déploiement effectué ; aucune modification de `main`, de la production ou de la base Neon.
- Vérifications locales/CI et comportement en production non confirmés à ce stade.


# Mise à jour — 14/11/2026 — affichage immédiat depuis la bibliothèque géographique

- Sur la branche de test existante, ajout d'une route rapide `/api/sorties/{sortie_id}/lieux/bibliotheque` : elle lit directement la bibliothèque partagée, filtre les villes, villages, hameaux, rivières, cols et sommets situés à 200 m maximum du tracé, conserve leurs coordonnées exactes et calcule leur distance le long du GPX.
- La lecture 3D affiche d'abord ces noms connus sans attendre les appels IGN / OpenStreetMap. Une recherche complémentaire est ensuite lancée en arrière-plan ; ses résultats remplacent la première liste lorsqu'ils sont prêts. Le cache local ne bloque plus cet enrichissement.
- Aucun autre fichier applicatif modifié. Aucun changement de branche, aucun changement de `main`, aucune opération sur Neon, aucun déploiement Render effectué pour ce correctif.
- Commit applicatif : `0ed1ecfd0d5ee818eb5c73aa6c411bc9d42a296c`.
- À faire avant déploiement : vérifier la syntaxe Python, les scripts JavaScript intégrés et les tests GitHub Actions. Puis demander l'accord explicite de Math pour le serveur de test.


# Mise à jour — 14/11/2026 — diagnostic détaillé des recherches IGN et OSM

- Sur la branche existante `reprise/2026-11-13-maillons-complet-test`, ajout dans `main.py` d'un journal unique `[Maillons lieux]` après chaque recherche de noms.
- Le journal indique : identifiant de sortie, nombre de points GPX, appels IGN reverse réussis et nombre de features reçues, noms IGN acceptés, appels WFS réussis et features reçues, noms WFS acceptés, tronçons OSM interrogés, réponses OSM valides, éléments OSM reçus (points et rivières), noms OSM acceptés, nombre final de noms affichables, numéro de tentative et statut.
- Aucun changement aux requêtes, catégories, rayons (500 m villes/villages ; 200 m hameaux/rivières/cols/sommets), filtres d'affichage, bibliothèque ou interface. Il s'agit uniquement de mesures de diagnostic dans les journaux Render.
- Commit diagnostic : `16df94d52c673692948f7cacab81c1e094643500`.
- Aucun nouveau branchement, aucun changement de `main`, aucune modification Neon et aucun déploiement Render déclenché. Attendre le feu vert explicite de Math avant déploiement.
- Petit contrôle complémentaire : les compteurs sont initialisés même si une trace GPX contient moins de deux points, afin que le journal ne provoque pas lui-même d'erreur. Correctif de robustesse : `ad60242b9fdb4e3e4a10efb2795ac748545e9a60`.


# Mise à jour — 14/11/2026 — relance manuelle des recherches géographiques

- Ajout d'un bouton « Relancer les noms » dans les commandes du survol 3D.
- Le bouton appelle une nouvelle route POST `/api/sorties/{sortie_id}/lieux/rechercher`, vérifie l'accès au vélo et relance le traitement IGN / WFS / OpenStreetMap en arrière-plan.
- Les résultats précédents dans `lieux_json` et toute la bibliothèque géographique sont conservés pendant la relance ; le compteur d'essais est réinitialisé pour permettre un nouveau cycle de recherche.
- Le bouton suit l'état de la recherche, puis recharge les repères quand le serveur indique « terminé ». Il invalide également le cache local de cette sortie.
- Travail limité à `main.py`, sur la branche existante. Aucun changement de `main`, aucune opération Neon, aucune nouvelle branche.
- Commit applicatif : `a859b0d94a675210dfbdc754bb2f8a3c9c42dd07`.
- À faire avant déploiement : vérifier le workflow GitHub, puis déployer uniquement sur le service Render de test `srv-dbfm8r0ae00c738k4840` (déploiement manuel).

- Correctif de suivi avant déploiement : ajout d'une route de lecture d'état sans effet secondaire (`/lieux/etat`) afin que le bouton ne déclenche pas de nouvelles tâches lors du contrôle périodique. Le suivi s'arrête aussi sur une erreur remontée par le serveur.
- Dernier commit applicatif : `79ef34b13e06b2f4f758f5bb0767b9c4dcf79002`.


# Mise à jour — 14/11/2026 — correction du rayon IGN rejeté

- Après le test sur Render, les journaux ont révélé trois erreurs HTTP 400 identiques : l'API IGN impose un rayon compris entre 0 et 500 m.
- Le code envoyait pourtant un rayon calculé entre 1 200 et 3 500 m. La correction précédente n'avait donc pas résolu le vrai blocage.
- Dans `main.py`, le rayon est maintenant fixé à 500 m et le nombre de points de recherche est augmenté (un point tous les 700 m, avec un maximum de 60) pour mieux couvrir le tracé.
- Commit : `3994a65337bc4c72b1121e28ba609677dce51222`, branche de test existante uniquement.
- Le changement est enregistré sur GitHub. Il n'a pas encore été vérifié par un nouveau test Render et n'a pas été redéployé.
- Aucun changement de branche, de `main`, de production ou de Neon. Les autres sources (WFS et OSM), les filtres et l'affichage 3D n'ont pas été modifiés.
- Tâche en cours : vérifier le changement, puis déployer uniquement sur le service Render de test et contrôler les nouveaux journaux avant de conclure.

- Déploiement Render de test effectué après cette mise à jour : `dep-dbs3qvgn74is738p81tg`, statut `live` le 14/11/2026 à 10:53:31 UTC. Le build est réussi.
- Le parcours doit maintenant être retesté avec « Relancer les noms ». Contrôler les journaux de cette nouvelle tentative : disparition des HTTP 400 IGN, réponses WFS/OSM et nombre final de noms. Ne pas conclure que l'affichage est réparé avant cette vérification.


# Suite — 14/11/2026 — couche IGN Toponymie et réduction des appels

- Le test après correction du rayon montre que l'IGN ne renvoie plus HTTP 400 ; une requête reverse a cependant expiré. Les journaux précédents montraient également qu'OpenStreetMap était inaccessible depuis le service Render (réseau inaccessible, délais dépassés et HTTP 504).
- La documentation officielle BD TOPO 3.5 décrit une couche dédiée `toponymie`, ponctuelle, avec les champs `graphie_du_toponyme`, `classe_de_l_objet` et `nature_de_l_objet`. Cette couche manquait dans les requêtes et son champ de nom n'était pas lu.
- `main.py` interroge désormais `BDTOPO_V3:toponymie` et classe les points nommés pertinents : cours d'eau, zones d'habitation, communes, cols et sommets. Les autres toponymes restent conservés dans la bibliothèque sans affichage automatique.
- Le reverse IGN est limité à 8 points de contrôle maximum et utilise uniquement l'index POI, car l'index adresse BAN ne correspond pas à la recherche de toponymes. Rayon fixé à 500 m.
- Commits applicatifs : `a80cd425de1988434c9874f175997b736eac5896` et `973c4a71c8f268feebca99f1459e59f7683f4dcc`.
- Aucun autre fichier applicatif modifié ; filtres, affichage 3D et bibliothèque existants préservés.
- Cette correction doit être déployée uniquement sur le service Render de test, puis contrôlée dans les journaux. Ne pas conclure avant d'avoir un diagnostic complet avec des noms retenus.

- Déploiement du correctif Toponymie sur Render test : `dep-dbs3tp6i0phs73c24jsg`, commit déployé `4c0e209c38741542f3cbbdd688f7818db791d989`, statut `live` le 14/11/2026 à 10:59:30 UTC. Build réussi.
- Le code a été relu après modification. Le test fonctionnel de la nouvelle couche `BDTOPO_V3:toponymie` reste à faire ; vérifier les journaux et les noms retenus avant toute conclusion.

## 03/12/2026 — Niveau de charge estimé de la batterie Bosch (branche test)
- Demande de Math : estimer le % restant avec l'énergie totale délivrée et les cycles (pas de ConnectModule ; relevés Flow : 77 % puis 60 %, Turbo 12, eMTB+ 12, Tour+ 17, Eco+ 26 km). Son vélo est en logiciel 21.
- Fait (main.py + tests/test_niveau_batterie.py) : tables `bosch_batterie_releves` (compteurs à chaque synchro où ils changent, 400 max) et `bosch_batterie_repere` ; routes GET/POST `/api/bosch/niveau?velo_id=` ; capacité lue dans le nom de la batterie (PowerTube 800 = 800 Wh) ; capacité utile = capacité x santé (1 - 0,0002 x cycles) ; niveau = repère + 100 x cycles rechargés - 100 x Wh délivrés / Wh utiles ; consommation réelle Wh/km sur les relevés (20 km mini) sinon sur toute la vie ; encadré Batterie Bosch : % estimé, km restants à sa consommation, champ « % de Flow » (Démarrer / Corriger), liste repliable des relevés.
- À vérifier avec Math : si Bosch donne les cycles avec décimales (charges partielles) ; sinon la charge n'est comptée qu'à la charge entière et il faudra corriger le % après une charge.
- Piste suivante : boîtier ESP32 + pont ESPHome de la Live Data Interface Bosch (battery_soc exact, chargeur branché), testé sur CX logiciel 19.54.
- Pas déployé, pas sur main.

## 03/12/2026 (soir) — Sorties Bosch sans GPS (branche test)
- Constat sur la vraie version (journaux Render, 22h02) : la sortie du jour avait été lue chez Bosch mais jamais envoyée à Sorties : pas de position GPS (localisation du téléphone de Math coupée). L'ancienne règle la marquait « traitée » et l'abandonnait.
- Choix de Math : « A » = l'ajouter quand même, sans carte, avec les chiffres Bosch.
- Fait (main.py + tests/test_sortie_sans_gps.py) : route `POST /api/sorties/import-sans-gps?velo_id=` (trace vide, note « sans GPS », doublons refusés à 10 min près) ; côté page `boschImporterSansGps` : attend 3 h après la fin de la sortie (le tracé peut arriver plus tard), puis ajoute sans carte ; rattrapage unique par appareil (clé `maillons_bosch_sans_gps_v1`) des sorties des 14 derniers jours laissées de côté, uniquement si elles n'ont pas de GPS ; « Tout importer » compte aussi les sorties en attente du GPS.
- Vérifié dans un navigateur local : la fiche s'ouvre sans erreur (chiffres, pas de profil, Survol 3D grisé) ; la vignette de la liste reste un carré gris vide.
- Pas déployé, pas sur main.

## 04/12/2026 — Km de chaque jour d'après le compteur Bosch (branche test)
- Constat de Math : semaine à 36,6 km mais barres de 12 km mardi et jeudi seulement. Vérifié dans Neon (lecture seule) : le total est juste (compteur 3 228,1 km le 03/12 moins 3 191,5 km le 30/11) ; les barres ne comptaient que les sorties enregistrées (celle de jeudi sans GPS manquait).
- Fait (main.py) : `bilanKmCompteur` utilise aussi les relevés quotidiens `bosch_odometre_jours` ; dans « Mon activité » (Accueil), avec Bosch, km d'un jour = compteur à la fin du jour moins compteur à la fin de la veille (mois pour la vue Année). Vérifié en navigateur avec les vrais chiffres : mardi 11,9, mercredi 0,3, jeudi 24,4, total 36,6 km.
- Pas déployé, pas sur main.

## 04/12/2026 — Suivi du compteur au jour le jour (branche test)
- Constat de Math : il a fait 12,2 km le mercredi 02/12 (eBike Flow a mal marché ce jour-là), mais ils tombaient sur jeudi : le relevé du jour était celui de la dernière ouverture de l'appli, avant la sortie.
- Fait (main.py, tests/test_releve_nuit.py, .github/workflows/releve-nuit.yml) :
  - mise à jour Bosch d'un vélo regroupée dans `bosch_mettre_a_jour_velos` (synchro de l'appli et relevé du soir) ;
  - `POST /api/bosch/releve-nuit` (sans code, au plus une fois par 20 min, ne renvoie aucune donnée personnelle) relit le compteur de tous les vélos reliés ;
  - tâche planifiée GitHub à 21h40 et 22h40 UTC (23h40 à Paris été comme hiver) qui appelle les deux versions. ATTENTION : GitHub ne lance les tâches planifiées que depuis la branche main, donc elle ne tournera qu'après « Envoie » ;
  - `POST /api/bosch/odometre-jour?velo_id=` + dans « Mon activité », jour choisi : champ « km » et bouton « Mettre sur la veille » (pour les km transmis en retard à Bosch). Vérifié en navigateur : 12,2 km remis de jeudi sur mercredi → mercredi 12,5, jeudi 12,2.
- Limite : si eBike Flow n'a rien transmis à Bosch le jour même, seul le bouton permet de corriger.
- Pas déployé, pas sur main.


## 05/12/2026 — Démarrage plus rapide + relevé du soir corrigé (test + main, envoyé le 05/12)
- /api/sorties : le tracé est renvoyé tel qu'il est enregistré (plus relu ni réécrit) et le coefficient de terrain est gardé dans la nouvelle table sorties_coef (recalculé seulement si terrain, surfaces ou réglages changent). Essai local : 2 s → 0,03 s, contenu identique.
- Compression GZip de toutes les réponses (GZipMiddleware, à partir de 1 Ko).
- Bilan Bosch : copie gardée dans la nouvelle table bosch_bilan_cache (identifiants Bosch + résumés). Après un réveil du serveur, seule la première page est relue chez Bosch ; relecture complète une fois par jour ou si le total annoncé ne correspond pas. Bosch en panne : la copie sert quand même.
- Au démarrage de l'appli, le bilan Bosch (km par jour) et /api/moi (photo du compte) partent tout de suite au lieu d'attendre l'affichage des sorties (prechargerBilanBosch).
- Relevé du soir : fait entre minuit et 6h (heure de Paris), il compte pour la veille (jour_du_releve_du_soir). Tâche GitHub lancée à 20h13, 21h13 et 22h13 UTC ; ne prendra effet qu'une fois dans main.
- Attention PostgreSQL : « analyse » est un mot réservé (1er déploiement refusé). Colonne renommée est_analyse. Avant d'envoyer une nouvelle table, vérifier les requêtes avec pglast (analyseur PostgreSQL).

## 05/12/2026 (soir) — Watts Bosch ajoutés aux sorties importées d'abord depuis Strava (branche test)
- Cas réel : sortie du 04/12 après-midi importée d'abord par Strava (donnees_bosch vide) ; l'import Bosch l'a jugée « déjà importée » (409) et l'a sautée, donc pas de watts sur la vraie version.
- bosch_completer_sorties_sans_chiffres : à chaque lecture du bilan Bosch (première page ou relecture complète), une sortie sans donnees_bosch dont le départ est à 10 min près et la distance proche d'une sortie Bosch reçoit les chiffres Bosch (chiffres_bosch_activite = même calcul que boschChiffresSortie côté appli).

## 06/12/2026 — Vérifications GitHub réparées (branche test)
- « Vérifications Maillons » échouait depuis le 20/11 : l'appli était bonne, ce sont les tests du contrôle qui n'avaient pas suivi (aucun changement dans main.py).
- Mises à jour du contrôle (.github/workflows/maillons-check.yml) : colonne seuil_heures dans la fausse table composants ; /api/sorties renvoie maintenant une Response (json.loads(...body)) ; liste des routes sans contrôle de vélo complétée (Bosch, notifications, statistiques, manifeste, etc.) et construction des demandes avec velo_id ; réglages d'usure comptés avec len(REGLAGES_PAR_DEFAUT) ; onglets Accueil/Entretien/Historique/Mon vélo/Sorties ; blocs repliables ouverts avant de remplir les champs ; code d'accès gardé sur le téléphone ; message de photo = #messagePhoto ; nouvelle étape qui marque la fenêtre « Quoi de neuf » comme déjà vue (fichier .pth Playwright) pour qu'elle ne bloque pas les clics.
- Rejoué en local avec une vraie base PostgreSQL 16 : toutes les étapes passent. À confirmer sur GitHub après l'enregistrement.
- Pas encore envoyé dans main (le contrôle ne tourne que sur les branches reprise/ et les demandes vers main).

## 09/12/2026 — Batterie : capacité utile réglée à 85 % (branche test)
- Relevés Flow : 37 % (04/12 soir) et 26 % (09/12 avant charge). Le calcul à 800 Wh donnait 40 % et ~30 % (trop haut de 3-4 points). Bosch compte l'énergie délivrée au moteur, la batterie en fournit un peu plus.
- RENDEMENT_ENERGIE_DELIVREE = 0,85 dans estimer_niveau_batterie : capacité utile ≈ 676 Wh. Résultat sur les vrais relevés : 38 % (Flow 37) ; 26 % (Flow 26) ; la charge de la nuit (+0,7 cycle) donne ~96-100 %. La portée (km) utilise la même capacité utile et la consommation en Wh délivrés/km : cohérent.
- Portées par mode = km possibles dans un mode (pas l'autonomie) : gardées comme vérification seulement.
- Relevés d'autonomie de Math (pour mémoire) : 26 % → 6/6/9/14 km ; 100 % → 25/25/35/54 km (Turbo/eMTB+/Tour+/Eco+).

## 09/12/2026 (suite) — Batterie : % d'après les portées par mode (branche test, pas déployé)
- Idée de Math : quand les portées valent 25 / 25 / 35 / 54 km (Turbo / eMTB+ / Tour+ / Eco+), c'est 100 %. L'abaque n'est pas une droite.
- pourcentage_depuis_portees : portée de chaque mode ÷ portée à 100 % (PORTEES_BATTERIE_PLEINE), moyenne, puis abaque ABAQUE_PORTEES_FLOW (ratio % → % Flow) : 25→26, 40→37, 48→60, 68→77, 100→100 (relevés de Math), interpolation entre les points.
- Affiché sous le niveau estimé (« D'après les portées par mode : environ X % »), en indicatif. Le calcul principal reste l'énergie délivrée + cycles (capacité utile 85 %).

## 12/12/2026 — Onglet Administration (branche test, pas déployé)
- Demande de Math : un onglet administrateur pour lui seul, ouvert en glissant 2 doigts du bas vers le haut (départ dans la moitié basse ; un zoom à 2 doigts est ignoré ; pas sur les cartes).
- Secours : bouton « Administration » dans Mon compte, visible par l'administrateur seulement.
- Page `#admin` : État de l'appli (nouvelle route `GET /api/admin/etat`, réservée à l'admin), Personnes et invitations (déplacées de Mon compte), Réglages d'usure proposés et Message à tous (déplacés des Paramètres), Noms des lieux (choix d'une sortie du vélo affiché, Relancer, Diagnostic).
- Contrôle GitHub adapté (les tests « administration » ouvrent `#admin`).
- Testé en navigateur avec de fausses données (geste simulé). À essayer sur un vrai téléphone.
- 12/12/2026 : « Deploie » → onglet Administration en ligne sur maillons-test-2026 (commit e59eb03). Pas sur main. À essayer sur téléphone (geste à 2 doigts).

## 12/12/2026 — Santé de la batterie + explications derrière un « i » (branche test, pas déployé)
- Santé (estimée d'après les cycles, ou mesurée si un vélociste l'a mesurée) affichée aussi : Entretien > Vérifications (sous les pastilles et dans le détail de « Batterie »), Mon vélo (sous la photo et dans la carte Batterie de la fiche technique), Accueil (bloc Autonomie).
- Explications : bouton « i » rond qui ouvre la fenêtre `#fenetreInfo` (style `fenetre-velo`, donc suit les thèmes). Balise fixe : attribut `data-explication="Titre"` ; en JavaScript : `boutonInfo(titre, source)`. Les messages d'état, avertissements et modes d'emploi pas à pas restent affichés.
- 12/12/2026 19h : « Deploie » → santé de la batterie et « i » en ligne sur maillons-test-2026 (commit 18e6213). Pas sur main.
- 12/12/2026 (soir) : retour de Math : libellé « Santé de la batterie » partout ; dans Mon vélo, la santé (valeur, jauge, i) est dans la carte Batterie de la fiche, plus sous les photos. Pas encore déployé.
- 12/12/2026 : dans la carte Batterie de Mon vélo, le libellé est simplement « Santé ». Pas encore déployé.
- 12/12/2026 19h45 : « Deploie » → en ligne sur maillons-test-2026 (commit 2b5731c). Pas sur main.
- 12/12/2026 : bouton « i » plus petit (19 px, zone tactile élargie). Pas encore déployé.
- 12/12/2026 21h10 : « Deploie » → petit « i » en ligne sur maillons-test-2026 (commit 3b067db). Pas sur main.
- 12/12/2026 : Accueil thème Maillons : santé de la batterie et km par mode dans le cadre des cadrans (classes accueil-santebat, accueil-modes), déplaçables par appui de 2 s comme les cadrans ; le bloc Autonomie séparé disparaît dans ce thème. Positions déjà enregistrées : « Ordre et disposition d’origine » si chevauchement. Pas encore déployé.
- 12/12/2026 21h37 : « Deploie » → santé et modes dans le cadre de l'Accueil en ligne sur maillons-test-2026 (commit 55ff5ac). Pas sur main.
- 13/12/2026 : Accueil thème Maillons : la santé de la batterie est écrite dans le cadran Batterie (classe bat-sante), sous l’axe de l’aiguille ; l’ancienne barre santé du panneau est retirée. Testé en local. Sur la branche de test, pas encore déployé, pas sur main. Cette disposition n’existe que dans le thème Maillons.
- 13/12/2026 : Math choisit l’option A (anneau intérieur) pour la santé dans le cadran Batterie (classes bat-anneau et bat-sante). Testé en local, sur la branche de test, pas encore déployé, pas sur main.
- 13/12/2026 : vérifié : vraie version « live » (commit main 48a6fa0, dep-dcf4qo15efls73eamskg), version test « live » (480ede4). Aucune erreur dans les journaux juste après la mise en ligne.
- 13/12/2026 : la partie Batterie Bosch passe de l’onglet Entretien à l’onglet Administration (elle n’est donc plus visible des autres personnes) ; le cadran Batterie y mène pour l’administrateur. Testé en local. Sur la branche de test, pas encore déployé, pas sur main.
- 13/12/2026 : la barre de santé n’est plus en bas de l’encart Vérifications (onglet Entretien). Le détail de la vérification « Batterie » la montre toujours. Testé en local. Sur la branche de test, pas encore déployé, pas sur main.
- 13/12/2026 : envoi (2) vérifié : vraie version « live » (main 810121c, dep-dcf594ou01pc73av0teg), test « live » (005d6a0).
- 13/12/2026 : la saisie du kilométrage et « Télécharger ma sauvegarde » passent de l’onglet Entretien à Mon compte, avec un message après l’enregistrement des km. Testé en local. Sur la branche de test, pas encore déployé, pas sur main.
- 13/12/2026 : envoi (3) vérifié : vraie version « live » (main 086e256, dep-dcf5faou01pc73av6ctg), test « live » (3b28934).

## 13/12/2026 — Affichage des données plus rapide (branche test, pas déployé)
- Demande de Math : données lentes à arriver (3 s pour les premières, 5 à 6 s pour les dernières).
- Causes trouvées : serveur Render gratuit limité à 0,15 processeur ; historique, sorties et réglages demandés l’un après l’autre ; liste des vélos demandée deux fois à l’ouverture ; répartition route/chemin/sentier recalculée à chaque /api/etat (204 sorties, environ 117 000 points).
- Corrections (main.py) : les quatre lectures partent ensemble ; une seule demande des vélos à l’ouverture ; la répartition du terrain est gardée en mémoire par le serveur. Contrôle GitHub adapté.
- Essai en local avec des données factices et 0,6 s de délai ajouté par demande : dernières données à 2,3 s au lieu de 5 s. Pas mesuré sur Render.
- Pistes non faites : afficher tout de suite les dernières données gardées sur le téléphone ; réutiliser la connexion à la base (db.py, accord nécessaire) ; formule Render payante.
- 13/12/2026 18h27 : « Deploie » → en ligne sur maillons-test-2026 (commit dd1fa11, dep-dcfda9eq1p3s73db1au0 « live »). Pas sur main. Gain à confirmer par Math sur son téléphone.

## 13/12/2026 (soir) — Données gardées sur le téléphone (branche test, pas déployé)
- Math : « Un peu plus vite, y a pas moyen de faire mieux ».
- À l’ouverture, l’appli affiche d’abord les dernières données gardées sur le téléphone (Cache « maillons-donnees », clé propre à la personne connectée), puis les remplace par les données à jour. Effacé à la déconnexion. La page n’est retéléchargée que si elle a changé (ETag, réponse 304).
- Essai local, données factices, 1,5 s de délai par demande : 2e ouverture affichée en 0,4 s au lieu de 5,4 s ; les nouvelles valeurs remplacent bien les anciennes. Pas mesuré sur Render ni sur téléphone.
- 13/12/2026 18h44 : « Deploie » → données gardées sur le téléphone en ligne sur maillons-test-2026 (commit b698243, dep-dcfdifom7kps73e1t4mg « live »). Pas sur main. À confirmer par Math.
- 13/12/2026 (soir) : retour de Math : « Cette semaine » et le coût des interventions encore lents. Corrigé sur la branche test : accueil redessiné dès que l’historique arrive ; semaine et interventions lues sur le téléphone avant le premier dessin. Délai non reproduit à la 2e ouverture en local (données factices). Pas encore déployé.
- 13/12/2026 19h04 : « Deploie » → correction semaine / interventions en ligne sur maillons-test-2026 (commit abf82ae, dep-dcfdrft6e07s73ce8cm0 « live »). Pas sur main. À confirmer par Math.
- 13/12/2026 19h35 : « Envoie » → affichage plus rapide envoyé sur main (commit 89d9f61, dep-dcfe9mt9el5s73aagud0 « live »).

## 13/12/2026 — Connexions à la base réutilisées (branche test, pas déployé)
- Accord de Math (« Oui ») pour modifier db.py.
- db.py : en PostgreSQL, close() annule ce qui n’est pas validé puis garde la connexion (4 au plus) pour la demande suivante ; vérifiée après 5 s de repos, rouverte après 240 s ou si elle est coupée. SQLite inchangé. Aucune donnée modifiée.
- Essais : test ajouté tests/test_reutilisation_connexion.py ; avec un PostgreSQL 16 local : 0 nouvelle connexion pour 70 demandes, 280 demandes simultanées sans erreur, reprise après coupure par le serveur, aucune transaction laissée ouverte. Gain non mesuré sur Render/Neon.
- 13/12/2026 20h01 : « Deploie » → connexions réutilisées en ligne sur maillons-test-2026 (commit 9873c2c, dep-dcfem9mq1p3s73depvjg « live »). Pas sur main. À essayer par Math.

## 13/12/2026 — Compteur sans 0000 à l’ouverture (branche test, pas déployé)
- Retour de Math : le kilométrage total affiche 0000 pendant 2 à 3 s.
- Cause : les rouleaux partaient de zéro à l’ouverture, et le téléphone occupé retardait leur animation.
- compteurAccueil : à l’ouverture la valeur s’affiche directement ; les rouleaux tournent seulement quand la valeur change, depuis les anciens chiffres. Testé en navigateur (données factices).
- 13/12/2026 20h58 : « Deploie » → compteur sans 0000 en ligne sur maillons-test-2026 (commit 6ae49db, dep-dcffguo473hc73aghq80 « live »). Pas sur main. À confirmer par Math.

## 14/12/2026 — Cadran Batterie affiché avec les autres (branche test, pas déployé)
- Retour de Math : le cadran Batterie met 2 à 3 s à s’afficher.
- lireNiveauAccueil() : niveau lu sur le téléphone avant le premier dessin de l’accueil, et demandé au serveur sans attendre l’état.
- Essai en navigateur ralenti, données factices : 2e ouverture, cadran à 1,1 s en même temps que les autres (avant : 2,8 s contre 1,3 s). Pas mesuré sur téléphone.
- 14/12/2026 19h12 : « Deploie » → cadran Batterie en ligne sur maillons-test-2026 (commit 7cb12cf, dep-dcg32c2fngtc73bfu3i0 « live »). Pas sur main. À confirmer par Math.
- 15/12/2026 07h33 : « Envoie » → connexions réutilisées, compteur sans 0000 et cadran Batterie envoyés sur main (commit 59e4504, dep-dcgdthflot8c73eteh5g « live »).
