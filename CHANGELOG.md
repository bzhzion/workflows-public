# Changelog

Toutes les évolutions notables de ce dépôt sont documentées ici.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Ce dépôt n'a pas de
versions : les appelants épinglent `@main`.

## [Unreleased]

### Ajouté

- **`publish-apt.yml` et `publish-pacman.yml`**, déplacés depuis un dépôt privé de
  l'organisation : un dépôt public ne peut pas appeler un workflow réutilisable privé, et
  GitHub refuse alors le fichier appelant tout entier (« workflow was not found ») sans lancer
  la release. Contenu identique, commentaires sans nom de projet privé.
