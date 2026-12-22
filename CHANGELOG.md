# Changelog

Toutes les évolutions notables de ce dépôt sont documentées ici.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Ce dépôt n'a pas de
versions : les appelants épinglent `@main`.

## [Unreleased]

### Modifié

- Adresse du siège de l'association : 2 rue Maria Casarès, 69100 Villeurbanne (nouveau SIRET 488 930 819 00047).

### Corrigé

- `publish_ios.py` : la relecture des captures après envoi réessaie pendant 2 minutes au plus, car Apple traite les fichiers après la confirmation (Carriole 1.19.2 échouait alors que la fiche était conforme), et le message d'échec donne les empreintes lues et attendues.

### Ajouté

- `publish_ios.py` : un dossier à `null` dans `captures.json` vide l'emplacement de captures (supprimé puis relu), pour qu'un changement de taille d'iPhone ne laisse pas l'ancien en ligne.
- **`mobile-publish-ios.yml` et `mobile/publish_ios.py`** : la publication App Store des apps
  mobiles, jusqu'ici copiée dans chaque dépôt d'app (16 copies, toutes différentes). Réunit la
  base commune, les deux correctifs de première publication (version en préparation renumérotée,
  pas de notes de version) et l'envoi des captures décrit par `store-listing/captures.json`,
  relu par MD5. Mode `essai` sans écriture. Une version déjà en vente s'arrête sans rien faire.

- **`security-scan.yml`** : failles connues et corrigeables des dépendances et d'une image, par
  Trivy 0.77.0 épinglé par empreinte et lancé en conteneur (`docker cp`, pas de montage). Échoue
  sur une panne de l'outil comme sur une faille au seuil. **`test-security-scan.yml`** le prouve
  rouge et vert (run du 2026-12-14 : `sain` vert, `vulnerable` rouge sur PyYAML 5.3, `image`
  vert). Pilote sur un dépôt privé, runner self-hosted conteneurisé : vert, manifeste et image
  privée lus.

- **`security-scan.yml` prévient par ntfy** (topic `mon-securite`, secret `NTFY_TOKEN` requis) :
  état des lieux à la première exécution, puis seulement les failles nouvelles et les pannes.
  Mémoire des failles vues dans le cache Actions. Entrée `image` remplacée par `images`
  (plusieurs images), `seuil_echec` vide par défaut. Prouvé sur `test-security-scan.yml`
  (runs 49640053045, 49640293270, 49640590016), déployé sur 77 dépôts du parc sur `mon-test`
  (77 runs verts), puis défaut passé à `mon-securite`.

- **`publish-apt.yml` et `publish-pacman.yml`**, déplacés depuis un dépôt privé de
  l'organisation : un dépôt public ne peut pas appeler un workflow réutilisable privé, et
  GitHub refuse alors le fichier appelant tout entier (« workflow was not found ») sans lancer
  la release. Contenu identique, commentaires sans nom de projet privé.
