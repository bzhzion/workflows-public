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
image publiée. Ne publie rien, ne modifie rien sur le runner. Rapport dans le résumé du job.

| Entrée | Défaut | Rôle |
|---|---|---|
| `runner` | `"ubuntu-latest"` | JSON pour `runs-on` ; dépôt privé : `["self-hosted","Linux","X64","docker"]` |
| `dossier` | `.` | dossier analysé |
| `image` | vide | image à analyser ; privée sur ghcr.io : accorder `packages: read` |
| `severites` | `CRITICAL,HIGH` | sévérités rapportées |
| `seuil_echec` | `CRITICAL` | sévérités qui font échouer ; vide = rapport seul |

- ⛔ **Trivy est épinglé par empreinte, en conteneur, jamais par `trivy-action`** : en mars 2026,
  76 tags sur 77 de `trivy-action` ont été détournés pour voler les secrets des CI
  (CVE-2026-33634). Monter la version, c'est relire l'empreinte sur deux registres.
- ⛔ **Les fichiers entrent par `docker cp`, jamais par un montage** : sur un runner conteneurisé,
  un montage ne montre aucun fichier, et un scanner qui ne voit rien rend « 0 faille ».
- Une panne de Trivy fait échouer le job comme une panne, et un manifeste présent mais non
  analysé est nommé dans le rapport.
- Les identifiants GitHub ne partent que vers ghcr.io : ils valent pour tous les registres.
- **Brancher un dépôt en `seuil_echec: ''`**, relever, puis passer bloquant une fois à zéro.
- `test-security-scan.yml` (manuel) prouve le contrôle : `sain` vert, `vulnerable` ROUGE,
  `image` vert. À relancer après toute modification.

```yaml
on:
  push:
    branches: [main]
  schedule:
    - cron: '23 5 * * 1'
  workflow_dispatch:
permissions:
  contents: read
  packages: read
jobs:
  trivy:
    uses: bzhzion/workflows-public/.github/workflows/security-scan.yml@main
    with:
      runner: '["self-hosted","Linux","X64","docker"]'
      image: ghcr.io/bzhzion/<produit>:latest
      seuil_echec: ''
```

## Appel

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
