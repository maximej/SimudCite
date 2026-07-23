# SimuCité — Prototype de test et d’équilibrage

Prototype local du jeu de plateau **SimuCité**. Cette application sert à tester les règles, modifier les cartes depuis un tableur maître et lancer des séries de simulations. Elle n’a pas vocation à remplacer une future adaptation Unreal Engine.

## Finalité

Le prototype doit permettre de répondre rapidement à des questions de game design :

- Combien de tours dure une partie ?
- Quels bâtiments sont trop forts ou rarement joués ?
- Quels objectifs sont trop faciles ou impossibles ?
- Quels événements provoquent des spirales négatives excessives ?
- Quelle quantité de cartes faut-il piocher par tour ?
- Quelles stratégies dominent ?
- Les six variables restent-elles lisibles et équilibrées ?

## Stack

- Python
- NiceGUI
- Pydantic
- pandas
- openpyxl
- pytest
- Ruff

L’interface s’exécute localement dans un navigateur. Les règles restent indépendantes de l’interface afin de permettre les simulations automatiques.

## Structure cible

```text
simucite/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── src/
│   └── simucite/
│       ├── domain/
│       │   ├── enums.py
│       │   ├── models.py
│       │   └── effects.py
│       ├── data/
│       │   ├── workbook_loader.py
│       │   ├── workbook_schema.py
│       │   └── validation.py
│       ├── engine/
│       │   ├── game.py
│       │   ├── actions.py
│       │   ├── resolver.py
│       │   ├── objectives.py
│       │   └── events.py
│       ├── analytics/
│       │   ├── logger.py
│       │   ├── metrics.py
│       │   └── batch_simulation.py
│       ├── persistence/
│       │   └── savegame.py
│       ├── ui/
│       │   ├── app.py
│       │   ├── board.py
│       │   └── widgets.py
│       └── cli.py
├── data/
│   └── master_simucite.xlsx
├── saves/
├── exports/
└── tests/
```

## Source de vérité : `master_simucite.xlsx`

Le tableur maître contient les cartes et paramètres éditoriaux. Le code ne doit contenir aucune carte en dur.

### Feuille `Settings`

| key | value | type | description |
|---|---:|---|---|
| starting_money | 10 | int | Argent initial |
| hand_size | 3 | int | Taille de la main |
| objectives_to_win | 3 | int | Objectifs nécessaires |
| max_turns | 30 | int | Limite de sécurité |
| population_syncs_employment | TRUE | bool | Synchronisation active |
| population_cost_syncs_employment | FALSE | bool | Synchronisation sur les coûts |

### Feuille `Buildings`

Colonnes recommandées :

```text
id
name
category
level
copies
cost_population
cost_money
cost_happiness
cost_pollution
cost_crime
cost_employment
immediate_population
immediate_money
immediate_happiness
immediate_pollution
immediate_crime
immediate_employment
neighbor_filter
neighbor_scope
neighbor_multiplier_population
neighbor_multiplier_money
neighbor_multiplier_happiness
neighbor_multiplier_pollution
neighbor_multiplier_crime
neighbor_multiplier_employment
choice_a_effect_id
choice_a_parameter
choice_b_effect_id
choice_b_parameter
district_effect_id
district_effect_parameter
preferred_neighborhood
is_unique
enabled
notes
```

Les valeurs autorisées doivent être documentées et validées. Les identifiants restent stables même si le nom affiché change.

### Feuille `Events`

```text
id
name
copies
general_effect_id
general_parameter
aggravation_condition_id
aggravation_condition_parameter
aggravated_effect_id
aggravated_parameter
choice_a_label
choice_a_effect_id
choice_a_parameter
choice_b_label
choice_b_effect_id
choice_b_parameter
enabled
notes
```

### Feuille `Objectives`

```text
id
name
copies
condition_id
parameter_1
parameter_2
description
enabled
notes
```

### Feuille `Neighborhoods`

Cette feuille décrit les 7 quartiers, les 6 emplacements de chacun et leurs relations de voisinage.

```text
neighborhood_id
neighborhood_category
slot_index
adjacent_neighborhood_id
adjacent_slot_index
x
y
```

Les coordonnées servent uniquement à l’affichage. Le moteur utilise les identifiants de voisinage explicites.

## Principes métier

### Coûts et effets

Un coût doit être intégralement payable. Une construction est refusée si une ressource requise manque.

Un effet s’applique toujours. Une variable ne descend jamais sous 0.

### Synchronisation

Par défaut, toute variation de Population entraîne la même variation d’Emploi, sauf lorsqu’il s’agit d’un coût. Ce comportement est configurable dans `Settings`.

### Voisinage

Un bâtiment examine :

- les bâtiments de son quartier ;
- les bâtiments du quartier adjacent défini pour son emplacement.

Le moteur ne doit pas déduire cette relation à partir de la position graphique.

### Victoire

Trois objectifs sont visibles. Un objectif réalisé est acquis et remplacé. La partie est gagnée au troisième objectif.

## Installation prévue

```bash
git clone <url-du-depot>
cd simucite
python -m venv .venv
```

Activation sous Windows :

```powershell
.venv\Scripts\activate
```

Activation sous macOS ou Linux :

```bash
source .venv/bin/activate
```

Installation :

```bash
pip install -e ".[dev]"
```

## Commandes prévues

Lancer l’interface :

```bash
python -m simucite
```

Valider le tableur :

```bash
python -m simucite validate-data data/master_simucite.xlsx
```

Lancer les tests :

```bash
pytest
```

Vérifier le code :

```bash
ruff check .
ruff format --check .
```

Lancer 100 simulations :

```bash
python -m simucite simulate --games 100 --seed 1000 --output exports/batch_100.csv
```

## Workflow conseillé avec Codex

1. Copier `PROMPT_INITIAL_CODEX.md` dans la première tâche.
2. Laisser Codex proposer son plan avant d’écrire le code.
3. Faire réaliser un jalon à la fois.
4. Exiger les tests et leur résultat à chaque jalon.
5. Mettre à jour `README.md` et `AGENTS.md` avec toute décision durable.
6. Ne pas demander plusieurs fonctionnalités majeures dans une même tâche.
7. Conserver le tableur comme seule source de vérité des cartes.

Exemple de tâche suivante :

```text
Implémente uniquement le chargement et la validation de la feuille Buildings.
Ajoute les modèles Pydantic, les messages d’erreur feuille/ligne/colonne,
un fichier Excel minimal valide et les tests correspondants.
Ne crée pas encore l’interface.
```

## Jalons

### J0 — Initialisation

- arborescence ;
- environnement Python ;
- configuration Ruff et pytest ;
- README et AGENTS.md.

### J1 — Données

- tableur exemple ;
- modèles Pydantic ;
- validation complète ;
- rapport d’erreurs exploitable.

### J2 — Moteur minimal

- état de partie ;
- plateau ;
- coûts ;
- effets ;
- voisinage ;
- tours ;
- tests.

### J3 — Partie solo jouable

- main ;
- objectifs ;
- événements ;
- choix ;
- victoire et fin de partie.

### J4 — Interface NiceGUI

- plateau ;
- cartes ;
- variables ;
- journal ;
- commandes de tour.

### J5 — Analyse

- sauvegardes ;
- exports ;
- simulations automatiques ;
- indicateurs d’équilibrage.

## Hors périmètre initial

- multijoueur réseau ;
- 3D ;
- animations avancées ;
- circulation simulée ;
- habitants ;
- économie en temps réel ;
- IA stratégique ;
- authentification ;
- serveur public ;
- adaptation mobile.

## Décisions à confirmer avant intégration complète des cartes

- nombre exact de cartes piochées par tour ;
- valeurs initiales des six variables ;
- coût de construction d’un quartier ;
- condition de défaite solo ;
- nombre maximal de tours ;
- portée exacte des effets de voisinage ;
- comportement des bâtiments uniques ;
- fréquence des événements ;
- règle finale de synchronisation Population–Emploi.
