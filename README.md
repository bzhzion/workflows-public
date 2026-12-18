# workflows-public

Workflows GitHub Actions **réutilisables** de BREIZHZION, appelés par les dépôts via `uses:` :
publication des applications de bureau sur `apt.breizhzion.com` et `pacman.breizhzion.com`, et
analyse de sécurité des dépendances et des images.

## Pourquoi un dépôt public

⛔ **Un dépôt public ne peut pas appeler un workflow réutilisable rangé dans un dépôt privé.**
GitHub ne le dit pas en ces termes : il refuse le fichier appelant tout entier, sans lancer un
seul job, avec `error parsing called workflow ... workflow was not found`. Vu le 2026-12-05 sur
le tag d'une application publique : la release n'est jamais partie, et l'échec apparaît comme
un « push » sur `main` et pas comme une exécution sur le tag.

Ces deux workflows sont donc ici, en public, pour être appelables par tous les dépôts, publics
comme privés. Ils ne contiennent **aucun secret** : les clés, l'hôte et l'utilisateur arrivent
de l'appelant par `secrets: inherit`, et un appel depuis un dépôt extérieur tourne avec les
secrets et les runners de cet appelant, jamais avec les nôtres.

## Ce qui protège la publication

Chaque produit a sa **propre clé SSH, restreinte côté serveur par une commande forcée** qui ne
sait faire qu'une chose : publier le paquet de ce produit. Pas de shell, pas de lecture de
fichier, pas de redirection de port. Une clé qui fuite ne publie que son propre paquet.

## `publish-apt.yml`

Publie tous les `.deb` d'une Release GitHub existante.

| Entrée | Défaut | Rôle |
|---|---|---|
| `tag` | requis | tag de la release, passé explicitement et jamais dérivé de `github.ref_name` |
| `runner` | `"ubuntu-latest"` | JSON pour `runs-on` |

Secrets : `AXOLOTL_APT_KEY`, `AXOLOTL_HOST`, `AXOLOTL_USER`.

## `publish-pacman.yml`

Extrait le binaire du `.deb` amd64 de la release, construit le paquet dans un conteneur Arch à
partir du `packaging/pacman/<produit>-bin/PKGBUILD` **du dépôt appelant** (préparé par son
`scripts/preparer-pkgbuild.py --version --binaire --destination`), puis le publie.

| Entrée | Défaut | Rôle |
|---|---|---|
| `tag` | requis | tag de la release |
| `produit` | requis | nom du produit, qui nomme le PKGBUILD attendu |
| `runner` | `"ubuntu-latest"` | JSON pour `runs-on` |

Secrets : `AXOLOTL_PACMAN_KEY`, `AXOLOTL_HOST`, `AXOLOTL_USER`.

## `security-scan.yml`

Cherche par Trivy les failles **connues et corrigeables** dans les dépendances déclarées du
dépôt appelant (fichiers de verrouillage, `requirements.txt`…) et, si on le lui donne, dans une
des images publiées. Ne publie rien, ne modifie rien sur le runner. Rapport dans le résumé du
job, et **notification ntfy** de ce qui est nouveau : rien à surveiller dans GitHub.

| Entrée | Défaut | Rôle |
|---|---|---|
| `runner` | `"ubuntu-latest"` | JSON pour `runs-on` ; dépôt privé : `["self-hosted","Linux","X64","docker"]` |
| `dossier` | `.` | dossier analysé |
| `images` | vide | images à analyser, séparées par des espaces ; privées sur ghcr.io : `packages: read` |
| `severites` | `CRITICAL,HIGH` | sévérités rapportées |
| `seuil_echec` | vide | sévérités qui font échouer ; vide = rapport et notification seuls |
| `topic` | `mon-securite` | topic ntfy ; `mon-test` pour un essai |
| `memoire` | `principale` | nom de la mémoire, à changer seulement pour plusieurs appels dans un dépôt |

Secret requis : `NTFY_TOKEN` (compte ntfy `monitoring`, écriture sur `mon-*`), posé **par
dépôt** : sur une organisation gratuite, un secret d'organisation n'atteint pas un dépôt privé.

Notification :

- **Première exécution** : « état des lieux », priorité 2 (basse).
- **Faille nouvelle** : priorité 4 s'il y a une critique, sinon 3. Rien de nouveau : silence.
- **Panne** (image illisible, Trivy en échec) : priorité 4, à **chaque** exécution.
- La mémoire des failles déjà vues vit dans le cache Actions (clé par topic et par `memoire`).
  ⚠️ Un cache non lu 7 jours est purgé par GitHub : d'où une exécution programmée **deux fois
  par semaine**. Mémoire perdue = un nouvel état des lieux, pas une avalanche d'alertes.
- La mémoire n'est pas enregistrée après une panne ou un envoi raté : la faille sera redite.

- ⛔ **Trivy est épinglé par empreinte, en conteneur, jamais par `trivy-action`** : en mars 2026,
  76 tags sur 77 de `trivy-action` ont été détournés pour voler les secrets des CI
  (CVE-2026-33634). Monter la version, c'est relire l'empreinte sur deux registres.
- ⛔ **Les fichiers entrent par `docker cp`, jamais par un montage** : sur un runner conteneurisé,
  un montage ne montre aucun fichier, et un scanner qui ne voit rien rend « 0 faille ».
- Une panne de Trivy fait échouer le job comme une panne, et un manifeste présent mais non
  analysé est nommé dans le rapport.
- Les identifiants GitHub ne partent que vers ghcr.io : ils valent pour tous les registres.
- `seuil_echec` ne se pose qu'une fois le dépôt à zéro pour ces sévérités.
- `test-security-scan.yml` (manuel, topic `mon-test`) prouve le contrôle : `sain` vert,
  `vulnerable` ROUGE, `image` vert, `panne` ROUGE et notifiée, `evolution` notifie une faille
  nouvelle puis se tait. À relancer après toute modification.
- ⛔ **Les appelants du parc ne s'écrivent pas à la main** : `admin/scripts/brancher-securite.py`
  les génère (runner, images, horaire) et pose le secret ; `--verifier` relève les écarts.

```yaml
on:
  push:
    branches: [main]
  schedule:
    - cron: '23 1 * * 1,4'
  workflow_dispatch:
permissions:
  contents: read
  packages: read
jobs:
  trivy:
    uses: bzhzion/workflows-public/.github/workflows/security-scan.yml@main
    with:
      runner: '["self-hosted","Linux","X64","docker"]'
      images: 'ghcr.io/bzhzion/<produit>:latest'
    secrets:
      NTFY_TOKEN: ${{ secrets.NTFY_TOKEN }}
```

## `mobile-publish-ios.yml`

Soumet en review App Store le dernier build d'une version d'une app mobile, par le script
`mobile/publish_ios.py` de ce dépôt (une seule copie pour toutes les apps). Rattache le build,
écrit les notes de version (sauf à la première publication, où Apple les refuse), renumérote une
version encore en préparation, remplace les captures, puis soumet. Une version déjà en vente
s'arrête sans rien faire.

| Entrée | Défaut | Rôle |
|---|---|---|
| `bundle-id` | requis | identifiant de l'app |
| `version` | requis | version à publier, son build déjà sur TestFlight |
| `notes` | `''` | notes de version, contrôlées par le `scripts/garde_notes.py` de l'app |
| `essai` | `false` | lit tout et dit ce qui serait fait, sans rien écrire chez Apple |
| `environnement` | `''` | environnement GitHub qui porte les secrets, quand l'app les y range |

Secrets : `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_PRIVATE_KEY`.

**Captures** : seulement si l'app a `store-listing/captures.json`, qui dit quel dossier donne
quel type d'écran dans quelle langue :

```json
{"ios": {"APP_IPHONE_67": {"fr-FR": "store-listing/ios"},
         "APP_IPAD_PRO_3GEN_129": {"fr-FR": "store-listing/ios/ipad"}}}
```

Un dossier à `null` VIDE l'emplacement (`"APP_IPHONE_61": {"fr-FR": null}`) : à poser quand une
app change de taille d'iPhone, car Apple recopie tous les emplacements d'une version à l'autre.

Chaque dossier donne des PNG nommés `NN-nom.png` (l'ordre de la fiche), en RGB sans alpha. Le
script compare les MD5 et l'ordre à ceux en ligne : un jeu déjà à jour n'est pas touché, un jeu
différent est remplacé puis relu. ⛔ **Sans ce fichier, les captures ne sont pas touchées**, et
c'est voulu : Apple recopie dans chaque nouvelle version celles de la précédente, et une app dont
les captures en ligne ne sont pas dans son dépôt les perdrait.

## Appel

```yaml
jobs:
  publier:
    uses: bzhzion/workflows-public/.github/workflows/mobile-publish-ios.yml@main
    with:
      bundle-id: org.exemple.app
      version: ${{ inputs.version }}
      notes: ${{ inputs.notes }}
      essai: ${{ inputs.essai }}
    secrets: inherit
```

```yaml
jobs:
  apt:
    needs: publish
    uses: bzhzion/workflows-public/.github/workflows/publish-apt.yml@main
    with:
      tag: ${{ github.ref_name }}
    secrets: inherit
```

⛔ **Un workflow réutilisable ne peut pas vivre dans un sous-répertoire** de `.github/workflows`
(HTTP 422) : le préfixe du nom de fichier tient lieu de répertoire.

⚠️ Épingler `@main` fait profiter tous les appelants d'une correction immédiatement, et les
expose aussi tous à une régression.

## Licence

[BZ-1.1](LICENSE.md), © BREIZHZION.
