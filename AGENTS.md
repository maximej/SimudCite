# AGENTS.md — Instructions persistantes pour Codex

## Mission

Développer un prototype de test et d’équilibrage pour le jeu de plateau SimuCité. Priorité à la justesse des règles, à la vitesse d’itération et à la traçabilité. Ne pas rechercher une finition de jeu vidéo.

## Règles de travail

- Lire `README.md` avant toute modification.
- Proposer un plan bref avant une modification structurelle.
- Réaliser une seule responsabilité majeure par tâche.
- Ne jamais coder une carte directement dans le moteur ou l’interface.
- Considérer `data/master_simucite.xlsx` comme source de vérité.
- Maintenir une séparation stricte entre domaine, données, moteur et interface.
- Ne pas importer NiceGUI dans `domain/`, `engine/` ou `data/`.
- Utiliser des types explicites, des enums et des modèles Pydantic.
- Éviter les dictionnaires non typés pour les objets métier.
- Toute nouvelle règle doit être testée.
- Toute décision durable doit être ajoutée au README.
- Toute donnée invalide doit produire une erreur indiquant feuille, ligne, colonne et valeur.
- Le moteur doit être reproductible avec une graine.
- Les sauvegardes doivent inclure un numéro de version de schéma.
- Ne pas ajouter de dépendance sans justification.
- Ne pas développer de réseau, 3D ou IA avancée sans demande explicite.

## Vérifications obligatoires

Avant de terminer une tâche :

```bash
ruff check .
ruff format --check .
pytest
```

Indiquer dans le compte rendu :

- fichiers créés ou modifiés ;
- tests exécutés ;
- résultat des tests ;
- limites ou décisions restant à prendre.

## Conventions

- Code et identifiants techniques en anglais.
- Interface et contenu éditorial en français.
- Identifiants de cartes en `snake_case`, stables et uniques.
- Argent et autres variables représentés par des entiers.
- Aucun effet de carte ne doit dépendre de l’analyse d’un texte descriptif.
- Les fonctions de résolution retournent un journal structuré exploitable par l’interface et les exports.
