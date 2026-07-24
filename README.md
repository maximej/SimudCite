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

## Règles confirmées

### Valeurs initiales

Chaque arrondissement commence avec :

| Variable | Valeur |
|---|---:|
| Argent | 6 |
| Bonheur | 4 |
| Population | 1 |
| Emploi | 0 |
| Criminalité | 0 |
| Pollution | 0 |

Les six variables sont bornées entre 0 et 20. Toute variation qui dépasserait
20 s’arrête à 20 : les points excédentaires sont perdus et ne comptent pour
aucun effet ni objectif.

### Déroulement d’un tour

Un tour suit cet ordre :

1. construire gratuitement au maximum un quartier ;
2. tirer et résoudre jusqu’à trois cartes ;
3. gagner 1 Argent par paire complète de bâtiments dans l’arrondissement ;
4. appliquer les pressions de Criminalité, Pollution, Bonheur, Emploi et
   croissance ;
5. vérifier les objectifs et le remplissage complet du plateau ;
6. vérifier la défaite si la victoire n’a pas été obtenue.

Il n’existe pas de main. Pour chaque carte tirée :

- un bâtiment peut être construit immédiatement ou défaussé ;
- un événement est résolu immédiatement et compte parmi les trois cartes tirées ;
- construire un bâtiment termine immédiatement la phase de pioche ;
- après une défausse ou un événement, le joueur peut tirer la carte suivante ;
- si aucune des trois cartes n’est construite, le tour passe au joueur suivant.

Le premier prototype étant solo, « joueur suivant » signifie commencer le tour
solo suivant.

### Pioche et événements

La fréquence des événements ne repose pas sur un jet séparé. Elle découle de la
composition de la pioche : 18 cartes Événement parmi 72 cartes Bâtiment et
18 cartes Événement, soit `18 / (72 + 18)`, donc 20 % au début d’une pioche
complète.

Une carte Événement résolue, un bâtiment défaussé ou un bâtiment standard
construit rejoint la défausse. Lorsque la pioche est vide, toute la défausse est
mélangée pour former une nouvelle pioche. Un bâtiment unique construit est
retiré de la partie et ne rejoint jamais la défausse.

La partie n’a pas de limite de tours. Elle continue jusqu’à une victoire ou une
défaite naturelle, notamment jusqu’au remplissage des 42 emplacements.

### Défaite

La défaite est vérifiée à la fin de chaque tour, après la vérification et
l’acquisition éventuelle des objectifs. La victoire au troisième objectif est
donc résolue avant la défaite.

La partie est perdue lorsqu’au moins une variable de risque atteint son maximum
et qu’au moins une variable vitale atteint son minimum :

```text
(Pollution >= 15 ou Criminalité >= 15)
et
(Argent == 0 ou Population == 0)
```

Le maximum de Pollution et de Criminalité est fixé à 15. Le minimum d’Argent et
de Population est fixé à 0.

Lorsqu’un événement demande un choix, une option dont le coût ne peut pas être
payé n’est pas sélectionnable. Si aucune des deux options ne peut être payée,
la partie est immédiatement perdue.

### Revenus et spécialisation des quartiers

À chaque fin de tour, avant la vérification des objectifs, l’arrondissement
gagne 1 Argent par paire complète de bâtiments construits. Le revenu est donc
`nombre_de_bâtiments // 2` : 0 pour un bâtiment, 1 pour deux ou trois, 2 pour
quatre ou cinq, etc.

Un bâtiment résidentiel, commercial ou industriel coûte 1 Argent de moins
(sans jamais descendre sous zéro) lorsqu’il est construit dans un quartier de
la même catégorie. Cette remise ne concerne pas les bâtiments uniques.

Les pressions de fin de tour sont calculées sur les valeurs présentes après le
revenu :

- une Criminalité égale à 0 fait gagner 1 Bonheur ;
- chaque point de Criminalité au-dessus de 10 fait perdre 1 Argent ;
- une Criminalité strictement supérieure à 5 fait perdre 1 Bonheur ;
- une Pollution strictement supérieure à 10 fait perdre 1 Population ;
- une Pollution strictement supérieure à 5 fait perdre 1 Bonheur ;
- un Bonheur égal à 0 fait perdre 1 Population ;
- un Emploi strictement supérieur à 5 **ou** un Bonheur strictement supérieur
  à 5 fait gagner 1 Population, une seule fois même si les deux conditions
  sont remplies.

Les variations de Population continuent de synchroniser l’Emploi selon le
paramètre du classeur.

### Profils des bâtiments

Le rééquilibrage du classeur applique les conventions suivantes :

- les bâtiments de niveau I coûtent 1–2 Argent et ceux de niveau II coûtent
  5–6 Argent avant remise de quartier ;
- les résidentiels de niveau II coûtent également 1 Bonheur ;
- les commerciaux et industriels coûtent 1 Emploi au niveau I, puis 2 Emploi
  et 1 Bonheur au niveau II ;
- tout bâtiment résidentiel accueille au moins autant de Population que son
  niveau et ne coûte jamais de Population ;
- tout bâtiment commercial coûte de l’Emploi, rapporte de l’Argent et augmente
  la Criminalité, avec une intensité minimale de 1, 2 ou 3 selon son niveau ;
- tout bâtiment industriel coûte de l’Emploi, rapporte de l’Argent et augmente
  la Pollution, avec la même progression par niveau ;
- les récompenses optionnelles en Argent ont été réduites ou remplacées par de
  la Population.

### Difficulté des événements et objectifs

Chaque événement applique désormais, dans cet ordre :

1. son effet général ;
2. un malus de base de `+1 Pollution`, `+1 Criminalité` ou `−1 Bonheur` ;
3. son éventuelle aggravation, évaluée après ces deux effets ;
4. son choix A/B.

Les trois événements auparavant les plus meurtriers sont adoucis :

- `Récession` retire 2 Argent, puis propose une perte de 2 Argent ou 1 Emploi ;
- `Crise du logement` retire 1 Bonheur, puis propose 3 Argent ou 1 Bonheur ;
- `Embouteillages` retire 1 Bonheur, puis propose 2 Argent ou 1 Bonheur.

Les objectifs les moins accessibles sont également ajustés : `Premier quartier`
demande un quartier complet, `Quartier modèle` demande quatre bâtiments de même
catégorie dans un quartier, `Ville équilibrée` exige Pollution ≤ 4,
Criminalité ≤ 4, Argent ≥ 8 et Bonheur ≥ 6. Le plafond commun rend
`Prospérité` réalisable à 18 Argent. `Plein emploi` exige toujours un Emploi
strictement supérieur à la Population.

### Bâtiments uniques

Les bâtiments uniques et leurs règles sont définis dans le classeur éditorial.
Ils ne sont pas codés directement dans le moteur. Ils sont acquis exactement
comme les autres bâtiments, par la pioche, et chaque bâtiment unique possède un
exemplaire.

## Stack

- Python
- NiceGUI
- Pydantic
- pandas
- openpyxl
- odfpy
- pytest
- Ruff

L’interface s’exécute localement dans un navigateur. Les règles restent indépendantes de l’interface afin de permettre les simulations automatiques.

`odfpy` est nécessaire parce que la source éditoriale fournie est au format
OpenDocument. `openpyxl` reste prévu pour les éventuels imports et exports
Excel.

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
│   └── Simulation de cités - Cartes.ods
├── saves/
├── exports/
└── tests/
```

## Source de vérité : `Simulation de cités - Cartes.ods`

Le fichier `data/Simulation de cités - Cartes.ods` contient les cartes et
paramètres éditoriaux. Le code ne doit contenir aucune carte en dur.

Les feuilles originales `Batiments`, `Batiments Uniques`, `Evenements` et
`Objectifs` sont conservées comme référence éditoriale. Le moteur charge
exclusivement les feuilles structurées `Settings`, `Buildings`, `Events`,
`Objectives` et `Neighborhoods`.

Les règles structurées utilisent des identifiants, enums, paramètres et valeurs
numériques explicites. Le moteur ne tente jamais d’interpréter les descriptions
en langage naturel.

### Feuille `Settings`

| key | value | type | description |
|---|---:|---|---|
| starting_money | 6 | int | Argent initial |
| starting_happiness | 4 | int | Bonheur initial |
| starting_population | 1 | int | Population initiale |
| starting_employment | 0 | int | Emploi initial |
| starting_crime | 0 | int | Criminalité initiale |
| starting_pollution | 0 | int | Pollution initiale |
| max_draws_per_turn | 3 | int | Nombre maximal de cartes tirées par tour |
| pollution_limit | 15 | int | Maximum de Pollution |
| crime_limit | 15 | int | Maximum de Criminalité |
| resource_max | 20 | int | Maximum commun des six pistes |
| objectives_to_win | 3 | int | Objectifs nécessaires |
| population_syncs_employment | TRUE | bool | Synchronisation active |
| population_cost_syncs_employment | FALSE | bool | Synchronisation sur les coûts |
| crime_money_penalty_threshold | 10 | int | Seuil de perte d’Argent |
| crime_happiness_penalty_threshold | 5 | int | Seuil de perte de Bonheur |
| pollution_population_penalty_threshold | 10 | int | Seuil de perte de Population |
| pollution_happiness_penalty_threshold | 5 | int | Seuil de perte de Bonheur |
| population_growth_employment_threshold | 5 | int | Seuil de croissance par l’Emploi |
| population_growth_happiness_threshold | 5 | int | Seuil de croissance par le Bonheur |

### Feuille `Buildings`

Chaque ligne définit un bâtiment. Les coûts et effets immédiats utilisent une
colonne entière par ressource, préfixée par `cost_` ou `immediate_`.

Les effets de voisinage utilisent :

```text
neighbor_resource
neighbor_amount
neighbor_filter
neighbor_scope
```

`neighbor_filter` accepte `residential`, `commercial`, `industrial`,
`residential_or_commercial` ou une cellule vide pour toutes les catégories.
`neighbor_scope` vaut actuellement `linked` : le moteur utilisera le graphe
explicite des emplacements.

Chaque option de choix utilise un groupe `choice_a_*` ou `choice_b_*` contenant
un libellé, un `effect_id`, une ressource, une valeur et un paramètre éventuel.
Les bonus d’arrondissement et capacités uniques utilisent respectivement les
groupes `district_*` et `unique_*`.

Les identifiants sont en `snake_case`, uniques et stables même si le nom
français change. Les 27 bâtiments standards représentent 66 cartes et les
6 bâtiments uniques ont chacun `copies = 1`. La pioche contient donc
72 bâtiments.

### Feuille `Events`

Chaque événement possède un effet général structuré, une condition
d’aggravation, un effet aggravé et deux choix. Chaque groupe comprend un
identifiant explicite et, selon le cas, une ressource, un opérateur, une valeur
ou un paramètre. Les colonnes `base_penalty_resource` et
`base_penalty_amount` décrivent le malus supplémentaire obligatoire. Les 18
événements ont chacun `copies = 1`.

### Feuille `Objectives`

Chaque objectif contient un `condition_id` et des paramètres typés : ressource,
opérateur, seuil, autre ressource, catégorie, niveau, quantité ou paramètre
spécialisé. La description française est uniquement destinée à l’affichage.

### Feuille `Neighborhoods`

Cette feuille décrit les 7 quartiers, les 6 emplacements de chacun et leurs relations de voisinage.

```text
neighborhood_id
category
slot_index
adjacent_neighborhood_id
adjacent_slot_index
x
y
```

Les coordonnées servent uniquement à l’affichage. Le moteur utilise les
identifiants de voisinage explicites et vérifie que chaque relation est
réciproque. Le classeur contient exactement 7 quartiers et 6 emplacements par
quartier.

La catégorie est actuellement vide dans le gabarit : elle sera affectée à
l’état du quartier lors de sa construction au jalon J2.

### Ajouter une carte

Pour ajouter une carte sans modifier le moteur :

1. ajouter une ligne dans la feuille structurée correspondante ;
2. choisir un identifiant `snake_case` stable et unique ;
3. renseigner les ressources dans leurs colonnes numériques ;
4. utiliser un `effect_id` ou `condition_id` pris en charge, avec ses paramètres
   explicites ;
5. définir `copies` et `enabled` ;
6. lancer la validation du classeur.

Une valeur invalide bloque le chargement et produit une erreur indiquant la
feuille, la ligne, la colonne et la valeur concernées.

## Principes métier

### Coûts et effets

Un coût doit être intégralement payable. Une construction est refusée si une ressource requise manque.

Un effet s’applique toujours. Une variable ne descend jamais sous 0.

### Synchronisation

Par défaut, toute variation de Population entraîne la même variation d’Emploi, sauf lorsqu’il s’agit d’un coût. Ce comportement est configurable dans `Settings`.

### Voisinage

Pour son effet de voisinage, un bâtiment examine :

- les cinq autres emplacements de son quartier ;
- les six emplacements du quartier adjacent défini pour son emplacement ;
- la tuile de base de chacun de ces deux quartiers construits, qui compte comme
  un bâtiment de sa catégorie.

Le bâtiment qui vient d’être posé n’est jamais compté. Le maximum est donc de
13 voisins : `5 + 6 + 1 + 1`. Le moteur utilise le lien explicite du classeur
pour choisir le quartier adjacent et ne déduit rien de la position graphique.

### Moteur minimal

Le moteur J2 :

- crée un état reproductible à partir d’une graine ;
- construit gratuitement au maximum un quartier par tour ;
- attribue sa catégorie au quartier lors de sa construction ;
- refuse un coût qui ne peut pas être payé intégralement ;
- applique les effets même lorsqu’ils dépassent zéro, puis ramène la ressource
  à zéro ;
- synchronise Population et Emploi selon `Settings` ;
- compte les cinq autres bâtiments locaux, les six bâtiments du quartier
  explicitement lié et les deux tuiles de base, soit au maximum 13 ;
- applique les effets immédiats, de voisinage et d’arrondissement ;
- empêche de construire deux fois le même bâtiment unique ;
- retourne un journal structuré de chaque variation.

Les choix, la pioche effective, les événements et les objectifs sont ajoutés par
le jalon J3.

### Partie solo

Le moteur J3 construit une pioche reproductible de 90 cartes :

- 72 bâtiments, bâtiments uniques compris ;
- 18 événements.

À chaque tirage, un bâtiment reste en attente de construction ou de défausse.
Un événement applique immédiatement son effet général, vérifie son aggravation,
puis demande un choix A/B. Une option payante n’est proposée que si son coût
peut être payé.

Construire un bâtiment termine la pioche du tour après la résolution de son
éventuel choix. Défausser ou résoudre un événement permet de continuer jusqu’à
la limite de trois cartes, ou quatre lorsque l’Hôtel de Ville est actif.
Après construction, une carte Bâtiment standard rejoint elle aussi la défausse.
Une carte unique construite est retirée de la circulation. Lorsque la pioche est
vide, le moteur mélange la défausse avec le générateur aléatoire de la partie.

Trois objectifs sont visibles. Chaque objectif réalisé est acquis et remplacé
immédiatement. Plusieurs objectifs peuvent être acquis pendant la même
vérification. Le troisième déclenche la victoire avant l’évaluation de la
défaite.

Les capacités structurées des bâtiments uniques sont actives : exemptions de
coûts, événements ignorés, première augmentation de Criminalité ignorée,
récompense d’objectif et modification du nombre de tirages.

Pour les événements qui désactivent un bâtiment sans autre instruction de
ciblage, le prototype solo choisit actuellement une cible valide avec le
générateur aléatoire de la partie. Ce ciblage est donc reproductible par graine.

### Victoire

Trois objectifs sont visibles. Un objectif réalisé est acquis et remplacé.
La partie est gagnée dès que l’une de ces conditions est remplie :

- le troisième objectif est remporté ;
- les 42 emplacements du plateau contiennent un bâtiment.

Les objectifs sont évalués avant la victoire par plateau complet, puis la
défaite est évaluée uniquement si aucune victoire n’a été obtenue.

## Installation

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

## Commandes

Lancer l’interface :

```bash
python -m simucite
```

Cette commande démarre l’interface NiceGUI sur
`http://127.0.0.1:8080/` et ouvre normalement le navigateur.

Le fichier `ArrondissementHexa.svg` sert de plan : le grand hexagone
représente l’arrondissement, les 7 petits hexagones représentent les quartiers
et leurs 6 emplacements circulaires accueillent les bâtiments. Le plan est
affiché à 150 % avec défilement afin de garder les emplacements lisibles.

NiceGUI démarre un serveur web local pour afficher l’application, mais cela ne
constitue pas un mode multijoueur. Un multijoueur simultané demanderait un
serveur autoritaire, des salons de partie et une synchronisation temps réel ; il
reste hors du périmètre du prototype actuel.

### Interface et mode debug

La page J4 contient :

- un en-tête compact et fixe qui regroupe les commandes de partie et de tour ;
- le plan de l’arrondissement et la carte courante en tête de l’espace de jeu ;
- six pistes de ressources composées de cases numérotées de 0 à 20 ;
- les trois objectifs visibles et les objectifs remportés ;
- le plan SVG de l’arrondissement ;
- les sept quartiers constructibles avec choix de catégorie ;
- les 42 emplacements interactifs ;
- la carte courante, son coût et ses effets ;
- les actions autorisées par la phase ;
- les choix A/B ;
- le journal de résolution.

Les pistes s’arrêtent réellement à 20. Leurs cases colorées montrent les zones
d’action des règles : vert pour un bonus, jaune pour un premier malus, rouge
pour un danger ou une valeur vitale à zéro. Le panneau `Règles de l’algorithme`
est affiché et ouvert par défaut. Il reprend l’ordre de résolution, les seuils
chargés depuis le classeur, les deux conditions de victoire, la défaite et le
comptage de voisinage.

La palette du plateau est stable : résidentiel vert, commercial bleu,
industriel rouge, emplacements génériques blancs ou gris. Les boutons A/B
restent affichés en mode simple ; une option impayable est désactivée.

Le mode `Debug abondant` est activé par défaut. Il ajoute :

- le tour, la phase, la graine et la raison de chaque action attendue ;
- les compteurs de pioche et de défausse ;
- les quinze prochaines cartes de la pioche ;
- les définitions JSON de la carte courante ;
- les champs détaillés de chaque entrée du journal ;
- l’historique des commandes réussies ou refusées ;
- le graphe de voisinage de chaque emplacement ;
- l’état intégral sérialisé en JSON.

Le bouton `Recharger le classeur` recharge et valide le fichier ODS sans
redémarrer le serveur, puis recommence la partie avec la même graine.

Les boutons `Sauvegarder`, `Charger` et `Exporter` écrivent respectivement
`saves/current_game.json`, rechargent cette sauvegarde versionnée et exportent
le résumé courant vers `exports/last_game.json`. Une sauvegarde restaure aussi
l’état du générateur aléatoire, donc la suite de la partie reste reproductible.

Valider le tableur :

```bash
python -m simucite validate-data "data/Simulation de cités - Cartes.ods"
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

Lancer 200 simulations :

```bash
python -m simucite simulate --games 200 --seed 1000 --output exports/batch_200_rebalanced.csv
```

La commande joue des parties avec un bot aléatoire reproductible et produit une
ligne CSV par graine : résultat, durée, objectifs, ressources finales,
bâtiments, événements et raison de fin. Par défaut, aucune limite de tours
artificielle n’est appliquée. L’option `--max-turns` reste disponible uniquement
pour les diagnostics ciblés. La sortie console agrège les moyennes utiles à
l’équilibrage et écrit un rapport portant le même nom avec le suffixe
`.metrics.json`.

### Références d’équilibrage

Le dernier lot utilise les graines 1000 à 1199 sans limite de tours. Le bot est
aléatoire : ces chiffres comparent les versions, mais ne représentent pas le
niveau d’un joueur humain.

| Indicateur | Initiale | Révision J5 | Révision J6 | Règles actuelles |
|---|---:|---:|---:|---:|
| Victoires | 87 % | 53 % | 16 % | 62,5 % |
| Défaites | 9 % | 35 % | 76 % | 37,5 % |
| Limites de tours | 4 % | 12 % | 8 % | 0 % |
| Tours moyens | 13,90 | 13,75 | 9,43 | 17,04 |
| Objectifs moyens | 2,72 | 1,77 | 0,68 | 1,92 |
| Bâtiments moyens | — | 11,96 | 6,09 | 13,82 |
| Argent final moyen | 95,10 | 101,66 | 14,69 | 10,89 |
| Bonheur final moyen | 11,90 | 9,23 | 3,50 | 4,71 |
| Pollution finale moyenne | 1,49 | 4,65 | 3,00 | 8,02 |
| Criminalité finale moyenne | 0,71 | 3,60 | 2,86 | 7,55 |

Sur les 200 parties actuelles, `Premier quartier` et `Ville équilibrée` sont
remportés 23 fois chacun, `Quartier modèle` 15 fois et `Prospérité` 44 fois.
Deux parties remplissent les 42 emplacements. La moyenne de 13,82 bâtiments se
situe dans la cible de 10 à 15 bâtiments par partie.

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

- tableur structuré — terminé ;
- modèles Pydantic immuables — terminé ;
- validation complète — terminé ;
- rapport d’erreurs exploitable — terminé.

### J2 — Moteur minimal

- état de partie — terminé ;
- plateau — terminé ;
- coûts — terminé ;
- effets immédiats, de voisinage et d’arrondissement — terminé ;
- voisinage explicite — terminé ;
- tours — terminé ;
- tests — terminé.

### J3 — Partie solo jouable

- pioche de trois cartes maximum par tour — terminé ;
- pioche commune des bâtiments et événements — terminé ;
- objectifs visibles et remplacement — terminé ;
- événements et aggravations — terminé ;
- choix A/B et paiements — terminé ;
- capacités des bâtiments uniques — terminé ;
- victoire et défaite — terminé.

### J4 — Interface NiceGUI

- plateau SVG interactif — terminé ;
- cartes, coûts et effets — terminé ;
- variables et objectifs — terminé ;
- journal structuré — terminé ;
- commandes de tour — terminé ;
- mode debug abondant — terminé.

### J5 — Analyse et équilibrage

- sauvegardes versionnées et reproductibles — terminé ;
- export JSON d’une partie — terminé ;
- export CSV d’un lot — terminé ;
- simulations automatiques reproductibles — terminé ;
- indicateurs d’équilibrage — terminé ;
- premier rééquilibrage systémique des cartes et objectifs — terminé ;
- pressions de fin de tour et voisinage étendu — terminé ;
- revenu par paire de bâtiments — terminé ;
- second réglage des coûts I/II — terminé ;
- fréquence de réalisation de chaque objectif — terminé ;
- fréquence de construction de chaque bâtiment — terminé ;
- fréquence de rencontre de chaque événement — terminé ;
- ventilation des raisons de fin — terminé ;
- rapport JSON automatique associé à chaque CSV — terminé ;
- pistes de variables 0–20 et règles visibles — terminé ;
- victoire alternative par plateau complet — terminé.

### J6 — Plusieurs joueurs

- introduire un `PlayerState` typé contenant arrondissement, ressources,
  objectifs et état personnel ;
- permettre de créer une partie locale de deux à quatre joueurs ;
- conserver une pioche Bâtiment/Événement et une défausse communes ;
- faire tourner explicitement le joueur actif après la fin complète de son tour ;
- isoler les journaux, choix, constructions, victoires et défaites par joueur ;
- afficher tous les joueurs et leur état synthétique dans l’interface ;
- commencer par un mode local à tours successifs dans le même navigateur ;
- versionner les sauvegardes multijoueurs et garantir la reproductibilité ;
- ajouter des tests de rotation, de pioche commune et d’isolation des plateaux ;
- reporter le serveur simultané et la synchronisation réseau à un jalon ultérieur.

### J7 — Intelligences artificielles

- définir une interface de stratégie indépendante du moteur et de NiceGUI ;
- remplacer les décisions aléatoires des joueurs automatisés par des décisions
  évaluant coûts, risques, objectifs, catégories et emplacements ;
- couvrir la construction de quartier, le choix construire/défausser, le
  placement d’un bâtiment et les choix A/B ;
- proposer plusieurs profils déterministes : prudent, équilibré et spécialisé ;
- conserver le bot aléatoire comme référence statistique ;
- utiliser les mêmes graines pour comparer les stratégies sans biais de pioche ;
- permettre aux tests et simulations de mélanger humains et IA ;
- exporter les résultats par joueur, stratégie et position dans l’ordre du tour ;
- tester la légalité de toutes les actions proposées et la reproductibilité.

## Hors périmètre initial

- multijoueur réseau ;
- 3D ;
- animations avancées ;
- circulation simulée ;
- habitants ;
- économie en temps réel ;
- authentification ;
- serveur public ;
- adaptation mobile.

## Décisions à confirmer avant les jalons multijoueurs

- nombre de joueurs minimal et maximal définitif ;
- objectifs personnels ou communs en J6 ;
- élimination immédiate d’un joueur vaincu ou poursuite jusqu’à la fin de ronde ;
- règle finale de synchronisation Population–Emploi.
