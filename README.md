# workflows-public

Workflows GitHub Actions **réutilisables** de BREIZHZION pour publier les applications de bureau
sur les dépôts de paquets `apt.breizhzion.com` et `pacman.breizhzion.com`, appelés par les
dépôts d'applications via `uses:`.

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
