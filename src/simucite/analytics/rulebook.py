"""Generate the human tabletop rulebook from validated master data."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from simucite.domain.effects import (
    ChoiceOption,
    ConditionSpec,
    EffectSpec,
    NeighborEffect,
    ResourceCost,
    ResourceValues,
)
from simucite.domain.enums import (
    BuildingCategory,
    ComparisonOperator,
    ConditionId,
    EffectId,
    NeighborFilter,
    Resource,
)
from simucite.domain.models import BuildingDefinition, MasterData

RESOURCE_LABELS = {
    Resource.POPULATION: "Population",
    Resource.MONEY: "Argent",
    Resource.HAPPINESS: "Bonheur",
    Resource.POLLUTION: "Pollution",
    Resource.CRIME: "Criminalité",
    Resource.EMPLOYMENT: "Emploi",
}
CATEGORY_LABELS = {
    BuildingCategory.RESIDENTIAL: "Résidentiel",
    BuildingCategory.COMMERCIAL: "Commercial",
    BuildingCategory.INDUSTRIAL: "Industriel",
    BuildingCategory.UNIQUE: "Unique",
}
FILTER_LABELS = {
    NeighborFilter.RESIDENTIAL: "résidentiels",
    NeighborFilter.COMMERCIAL: "commerciaux",
    NeighborFilter.INDUSTRIAL: "industriels",
    NeighborFilter.RESIDENTIAL_OR_COMMERCIAL: "résidentiels ou commerciaux",
}
OPERATOR_LABELS = {
    ComparisonOperator.EQUAL: "=",
    ComparisonOperator.GREATER_THAN: ">",
    ComparisonOperator.GREATER_THAN_OR_EQUAL: "≥",
    ComparisonOperator.LESS_THAN: "<",
    ComparisonOperator.LESS_THAN_OR_EQUAL: "≤",
}


def _escape(value: object) -> str:
    return str(value).replace("|", r"\|").replace("\n", " ")


def _resources(values: ResourceValues | ResourceCost, *, cost: bool) -> str:
    parts = []
    for resource in Resource:
        amount = getattr(values, resource.value)
        if not amount:
            continue
        label = RESOURCE_LABELS[resource]
        if cost:
            parts.append(f"{amount} {label}")
        else:
            parts.append(f"{amount:+d} {label}")
    return ", ".join(parts) if parts else "Aucun"


def _effect(effect: EffectSpec | ChoiceOption) -> str:
    resource = RESOURCE_LABELS[effect.resource] if effect.resource is not None else None
    amount = effect.amount
    if effect.effect_id is EffectId.RESOURCE_CHANGE:
        return f"{amount:+d} {resource}" if amount else f"0 {resource}"
    if effect.effect_id is EffectId.PAY_RESOURCE:
        return f"Payer {amount} {resource}"
    if effect.effect_id is EffectId.RESOURCE_PER_BUILDING:
        return f"{amount:+d} {resource} par bâtiment ({effect.parameter})"
    if effect.effect_id is EffectId.RESOURCE_PER_NEIGHBORHOOD_WITH_CATEGORY:
        return f"{amount:+d} {resource} par quartier ({effect.parameter})"
    if effect.effect_id is EffectId.RESOURCE_PER_SPECIALIZED_NEIGHBORHOOD:
        return f"{amount:+d} {resource} par quartier spécialisé"
    if effect.effect_id is EffectId.DISABLE_BUILDING:
        return "Désactiver un bâtiment temporairement"
    if effect.effect_id is EffectId.DISABLE_NEIGHBOR_EFFECTS_BY_LEVEL:
        return f"Désactiver les effets de voisinage ({effect.parameter})"
    if effect.effect_id is EffectId.DISABLE_BUILDING_BY_LEVEL:
        return f"Désactiver un bâtiment ({effect.parameter})"
    if effect.effect_id is EffectId.IGNORE_POPULATION_COST:
        return "Ignorer les coûts en Population"
    if effect.effect_id is EffectId.IGNORE_EMPLOYMENT_COST:
        return "Ignorer les coûts en Emploi"
    if effect.effect_id is EffectId.IGNORE_EVENTS:
        return f"Ignorer des événements ({effect.parameter})"
    if effect.effect_id is EffectId.IGNORE_RESOURCE_INCREASE_ONCE_PER_TURN:
        return f"Ignorer une hausse de ressource ({effect.parameter})"
    if effect.effect_id is EffectId.OBJECTIVE_REWARD:
        return f"Récompense lors d’un objectif ({effect.parameter})"
    if effect.effect_id is EffectId.SET_MAX_DRAWS_PER_TURN:
        return f"Fixer le maximum de tirages à {effect.parameter}"
    return effect.effect_id.value


def _choice(option: ChoiceOption) -> str:
    return f"{option.label} — {_effect(option)}"


def _neighbor(effect: NeighborEffect) -> str:
    filtered = (
        FILTER_LABELS[effect.category_filter]
        if effect.category_filter is not None
        else "tous"
    )
    return (
        f"{effect.amount_per_building:+d} "
        f"{RESOURCE_LABELS[effect.resource]} par voisin {filtered}"
    )


def _condition(condition: ConditionSpec) -> str:
    operator = (
        OPERATOR_LABELS[condition.operator] if condition.operator is not None else None
    )
    resource = (
        RESOURCE_LABELS[condition.resource] if condition.resource is not None else None
    )
    other = (
        RESOURCE_LABELS[condition.other_resource]
        if condition.other_resource is not None
        else None
    )
    if condition.condition_id is ConditionId.RESOURCE_THRESHOLD:
        return f"{resource} {operator} {condition.value}"
    if condition.condition_id is ConditionId.RESOURCE_COMPARISON:
        comparison = f"{resource} {operator} {other}"
        return (
            f"{comparison} et {resource} {operator} {condition.value}"
            if condition.value is not None
            else comparison
        )
    if condition.condition_id is ConditionId.FULL_NEIGHBORHOOD_COUNT:
        count = condition.count or condition.value
        return f"Au moins {count} quartiers remplis"
    if condition.condition_id is ConditionId.BUILDING_LEVEL_COUNT:
        level = condition.level.value if condition.level is not None else "indiqué"
        count = condition.count or condition.value
        return f"Au moins {count} bâtiments de niveau {level}"
    if condition.condition_id is ConditionId.BUILDING_CATEGORY_COMPARISON:
        return f"Comparaison des catégories : {condition.parameter}"
    if condition.condition_id is ConditionId.BUILDING_CATEGORY_LEVEL_SET:
        return f"Posséder l’ensemble : {condition.parameter}"
    if condition.condition_id is ConditionId.SAME_CATEGORY_IN_NEIGHBORHOOD:
        return (
            f"{condition.parameter or 1} quartiers contenant chacun "
            f"{condition.count} bâtiments de leur catégorie"
        )
    if condition.condition_id is ConditionId.SPECIALIZED_NEIGHBORHOOD_SET:
        return (
            f"{condition.count} quartiers spécialisés de chaque catégorie "
            f"({condition.parameter}), avec {condition.value} bâtiments"
        )
    if condition.condition_id is ConditionId.BUILDING_COUNT:
        return f"Au moins {condition.count} bâtiments"
    if condition.condition_id is ConditionId.RESOURCE_PAIR_THRESHOLD:
        return f"Seuils combinés : {condition.parameter}"
    if condition.condition_id is ConditionId.UNIQUE_BUILDING_COUNT:
        return f"Au moins {condition.count} bâtiments uniques"
    return condition.condition_id.value


def _building_rows(data: MasterData) -> str:
    rows = [
        "| Bâtiment | Catégorie | Niveau | Copies | Coût | Effet immédiat | "
        "Voisinage | Choix / capacité |",
        "|---|---|---:|---:|---|---|---|---|",
    ]
    for building in data.buildings:
        rows.append(
            "| "
            + " | ".join(
                _escape(value)
                for value in (
                    building.name,
                    CATEGORY_LABELS[building.category],
                    building.level.value,
                    building.copies,
                    _resources(building.cost, cost=True),
                    _resources(building.immediate, cost=False),
                    "; ".join(_neighbor(effect) for effect in building.neighbor_effects)
                    or "Aucun",
                    _building_special_text(building),
                )
            )
            + " |"
        )
    return "\n".join(rows)


def _building_special_text(building: BuildingDefinition) -> str:
    parts = [
        f"A — {_choice(building.choices[0])}; B — {_choice(building.choices[1])}"
        if len(building.choices) == 2
        else ""
    ]
    parts.extend(
        f"Arrondissement : {_effect(effect)}" for effect in building.district_effects
    )
    parts.extend(f"Unique : {_effect(effect)}" for effect in building.unique_effects)
    return "; ".join(part for part in parts if part) or "Aucun"


def _event_rows(data: MasterData) -> str:
    rows = [
        "| Événement | Effet général | Malus de base | Aggravation | Choix A | "
        "Choix B |",
        "|---|---|---|---|---|---|",
    ]
    for event in data.events:
        rows.append(
            "| "
            + " | ".join(
                _escape(value)
                for value in (
                    event.name,
                    _effect(event.general_effect),
                    _effect(event.base_penalty),
                    (
                        f"Si {_condition(event.aggravation_condition)} : "
                        f"{_effect(event.aggravated_effect)}"
                    ),
                    _choice(event.choice_a),
                    _choice(event.choice_b),
                )
            )
            + " |"
        )
    return "\n".join(rows)


def _objective_rows(data: MasterData) -> str:
    rows = [
        "| Objectif | Condition de jeu | Formulation de la carte |",
        "|---|---|---|",
    ]
    for objective in data.objectives:
        rows.append(
            "| "
            + " | ".join(
                _escape(value)
                for value in (
                    objective.name,
                    _condition(objective.condition),
                    objective.description,
                )
            )
            + " |"
        )
    return "\n".join(rows)


def generate_rulebook(data: MasterData) -> str:
    """Return the complete French tabletop rulebook."""
    settings = data.settings
    building_cards = sum(
        building.copies for building in data.buildings if building.enabled
    )
    event_cards = sum(event.copies for event in data.events if event.enabled)
    objective_cards = sum(
        objective.copies for objective in data.objectives if objective.enabled
    )
    body = f"""
# SimuCité — Règles du jeu

Ce livret décrit l’adaptation en jeu de plateau du prototype d’équilibrage
SimuCité. Les valeurs de cartes figurant en annexe proviennent directement du
classeur maître `{data.source.name}`.

## 1. Présentation du jeu

SimuCité est un jeu de construction et de gestion urbaine pour 1 à 4 joueurs.
Chaque joueur développe un arrondissement composé de quartiers résidentiels,
commerciaux ou industriels. Il doit construire, maintenir ses ressources et
réaliser des objectifs communs avant ses adversaires, sans laisser sa ville
s’effondrer sous la Pollution ou la Criminalité.

Une partie est compétitive. Les joueurs utilisent une pioche commune, mais
gèrent chacun leur arrondissement, leurs bâtiments, leurs ressources et les
objectifs qu’ils ont remportés.

## 2. But du jeu

Un joueur gagne immédiatement lorsqu’il remporte son troisième objectif ou
lorsqu’il remplit les 21 emplacements de son arrondissement.

Un joueur peut être éliminé si sa ville cumule un risque maximal et une
ressource vitale à zéro, ou si un événement ne lui laisse aucun choix payable.
Le dernier joueur non éliminé gagne également la partie.

## 3. Matériel

Pour une adaptation physique complète, prévoir :

- {building_cards} cartes Bâtiment, dont les bâtiments uniques ;
- {event_cards} cartes Événement ;
- {objective_cards} cartes Objectif ;
- 1 paquet commun mélangeant Bâtiments et Événements ;
- 1 plateau Arrondissement par joueur ;
- 7 tuiles Quartier par joueur, chacune plaçable en orientation Haut ou Bas ;
- 21 emplacements de bâtiment par arrondissement ;
- 6 marqueurs de ressources par joueur ;
- 6 pistes numérotées de 0 à {settings.resource_max} par joueur ;
- une défausse commune et un espace pour les trois objectifs révélés ;
- un moyen de désigner le premier joueur.

## 4. Mise en place

1. Chaque joueur prend un arrondissement vide et ses marqueurs.
2. Placez ses ressources à : Argent {settings.starting_money}, Bonheur
   {settings.starting_happiness}, Population {settings.starting_population},
   Emploi {settings.starting_employment}, Criminalité
   {settings.starting_crime}, Pollution {settings.starting_pollution}.
3. Mélangez les {building_cards} cartes Bâtiment et les {event_cards} cartes
   Événement pour former la pioche commune.
4. Mélangez séparément les {objective_cards} objectifs.
5. Révélez trois objectifs communs à tous les joueurs.
6. Choisissez le premier joueur. Le jeu se poursuit dans le sens horaire.

## 5. Éléments du jeu

L’arrondissement personnel indique les quartiers construits, leur catégorie,
leur orientation et leurs bâtiments. Les six pistes représentent l’état de la
ville. La pioche commune apporte les projets de construction et les crises.
Les objectifs révélés sont des opportunités accessibles à tous : le premier
joueur qui en remplit un le conserve.

Les textes de cartes ne sont jamais interprétés librement : appliquez les
valeurs, catégories, niveaux, coûts, effets et conditions imprimés.

## 6. Structure du plateau

Un arrondissement contient sept quartiers. Chaque quartier possède trois
emplacements de bâtiment, soit 21 emplacements au total.

Lorsqu’un quartier est construit, son propriétaire choisit :

- sa catégorie : Résidentiel, Commercial ou Industriel ;
- son orientation : Haut ou Bas.

Cette orientation détermine quels emplacements font face aux quartiers
adjacents. Les éléments gris du plan sont décoratifs et ne créent aucun
voisinage. Une orientation choisie est définitive.

## 7. Ressources et pistes

Toutes les pistes vont de 0 à {settings.resource_max}. Un gain au-dessus de
{settings.resource_max} est perdu ; une perte sous 0 s’arrête à 0.

- **Argent** : paie principalement les constructions et certains événements.
- **Bonheur** : mesure la stabilité sociale et soutient la croissance.
- **Population** : représente les habitants et peut produire du revenu.
- **Emploi** : soutient la Population et le Bonheur, mais sert aussi de coût.
- **Criminalité** : piste de risque, dangereuse à {settings.crime_limit}.
- **Pollution** : piste de risque, dangereuse à {settings.pollution_limit}.

Toute variation de Population entraîne normalement la même variation d’Emploi,
sauf lorsqu’une Population est payée comme coût. Les pistes restent toujours
bornées entre 0 et {settings.resource_max}.

## 8. Types de bâtiments

- **Résidentiel — vert** : favorise Population et Bonheur.
- **Commercial — bleu** : favorise Argent, mais augmente généralement la
  Criminalité.
- **Industriel — rouge** : favorise Argent et Emploi, mais augmente
  généralement la Pollution.
- **Unique — blanc ou gris** : possède un seul exemplaire et une capacité
  spéciale durable ou déclenchée.

Les bâtiments standards existent aux niveaux I, II et III. Le niveau indique
leur puissance générale et contribue à certains objectifs ou événements.
Quelques projets écologiques retirent de la Pollution : le Pavillon, les
Logements sociaux, le Café, le Marché, la Ferme et le Centre de recyclage.

## 9. Types de cartes

La pioche commune contient deux types :

- une carte Bâtiment peut être construite immédiatement ou défaussée ;
- une carte Événement est résolue immédiatement.

Il n’existe aucune main. Un bâtiment construit quitte définitivement la pioche
et reste chez son propriétaire. Un bâtiment refusé et un événement résolu vont
dans la défausse. Si la pioche est vide, mélangez toute la défausse pour
former une nouvelle pioche. Les cartes construites ne reviennent jamais.

## 10. Déroulement d’une manche

Une manche correspond à un tour de chaque joueur encore en jeu, dans l’ordre.
Lorsqu’un joueur est éliminé, ignorez sa place pendant les manches suivantes.
Si une victoire survient, terminez immédiatement la partie sans finir la
manche.

## 11. Déroulement d’un tour

Le joueur actif résout dans cet ordre :

1. construire gratuitement au maximum un quartier ;
2. tirer et résoudre jusqu’à {settings.max_draws_per_turn} cartes ;
3. calculer les revenus ;
4. appliquer les pressions de fin de tour ;
5. vérifier et acquérir les objectifs ;
6. vérifier le plateau complet ;
7. si aucune victoire n’a eu lieu, vérifier la défaite ;
8. passer au joueur suivant.

## 12. Actions possibles

Au début du tour, construire un quartier est facultatif. Pendant la pioche, le
joueur peut construire le bâtiment révélé s’il possède une place et peut payer,
ou le défausser. Après une défausse ou un événement entièrement résolu, il peut
piocher de nouveau tant que sa limite n’est pas atteinte.

Construire un bâtiment termine immédiatement la phase de pioche. Si le joueur
ne construit aucune carte après son dernier tirage autorisé, il passe à la
résolution de fin de tour.

## 13. Construction

Pour construire un bâtiment :

1. choisir un quartier déjà construit ;
2. choisir l’un de ses emplacements vides et actif ;
3. vérifier qu’un bâtiment unique identique n’est pas déjà présent ;
4. payer intégralement le coût, après une éventuelle exonération ;
5. poser la carte ou le marqueur sur l’emplacement ;
6. appliquer son effet immédiat ;
7. appliquer ses effets de voisinage et d’arrondissement ;
8. résoudre son éventuel choix A/B.

Si aucun emplacement valide ou aucun paiement n’est possible, la carte doit
être défaussée.

## 14. Paiement des coûts

Un coût est toujours payé avant les effets. Toutes ses composantes doivent être
payables en même temps. Il est interdit de descendre volontairement une
ressource sous 0.

Dans un quartier de même catégorie que le bâtiment standard, le joueur choisit
une des ressources dont le coût est positif : cette composante entière devient
gratuite. Les autres composantes sont payées normalement. Les bâtiments
uniques ne bénéficient pas de cette exonération, sauf capacité particulière.

Un coût n’est pas un effet : une perte de Population due à un coût ne modifie
pas automatiquement l’Emploi.

## 15. Résolution des effets

Les effets d’un bâtiment sont résolus après son paiement, dans cet ordre :

1. effet immédiat ;
2. effet de voisinage ;
3. effet d’arrondissement ;
4. choix A/B ;
5. la capacité unique, active dès la pose, s’applique chaque fois que son
   déclencheur se présente.

Les gains et pertes sont appliqués même s’ils atteignent une borne de piste.
Une capacité qui ignore un effet doit être annoncée au moment où cet effet
devrait s’appliquer. Si plusieurs effets modifient une même piste, résolvez-les
dans l’ordre de la carte.

## 16. Voisinage

Le bâtiment nouvellement posé n’est jamais son propre voisin. Pour son effet,
comptez :

- les deux autres emplacements de son quartier ;
- les trois emplacements de chacun des quartiers auxquels sa position fait
  face, au maximum deux quartiers ;
- la tuile de base de son quartier ;
- la tuile de base de chaque quartier faisant face, si elle est construite.

Une tuile de base compte comme un bâtiment de la catégorie de son quartier.
Le maximum est donc 11 voisins : `2 + 3 + 3 + 1 + 1 + 1`. Ne comptez que les
catégories autorisées par l’effet. Les bâtiments désactivés restent présents,
mais leurs effets désactivés ne s’appliquent pas.

## 17. Spécialisation des quartiers

Un quartier est spécialisé lorsqu’il est rempli et que ses trois bâtiments
correspondent à sa catégorie. Sa tuile de base appartient également à cette
catégorie pour les effets de voisinage.

La spécialisation sert aux exonérations de coût, aux objectifs et à certains
effets par quartier. Un bâtiment unique peut occuper un quartier, mais ne
correspond à aucune des trois catégories standards et peut donc empêcher sa
spécialisation complète.

## 18. Bâtiments uniques

Chaque bâtiment unique ne possède qu’un exemplaire dans la pioche. Il est
acquis comme tout autre bâtiment, mais ne bénéficie pas de l’exonération
automatique des quartiers.

Ses capacités peuvent ignorer certains coûts, annuler des événements, protéger
contre une hausse de ressource, récompenser les objectifs ou modifier la limite
de tirages. Une capacité durable reste active tant que le bâtiment n’est pas
désactivé, selon la formulation de la carte.

## 19. Événements

Un événement compte comme un tirage et se résout immédiatement :

1. appliquer son effet général ;
2. appliquer son malus de base ;
3. vérifier sa condition d’aggravation avec les valeurs maintenant présentes ;
4. appliquer l’effet aggravé si la condition est vraie ;
5. choisir A ou B parmi les options payables ;
6. placer l’événement dans la défausse.

Une option impayable ne peut pas être choisie. Si aucune option n’est payable,
le joueur est immédiatement éliminé. Si une capacité ignore l’événement,
appliquez cette capacité avant ses effets puis défaussez la carte.

## 20. Objectifs

Trois objectifs sont révélés et communs. À la fin de son tour, le joueur actif
vérifie les trois avec son propre arrondissement et ses propres ressources.

Tous les objectifs remplis lors de cette vérification sont remportés par ce
joueur, l’un après l’autre. Après chaque acquisition, révélez un remplacement
commun depuis la pioche d’objectifs. Les autres joueurs conservent seulement
les objectifs qu’ils ont eux-mêmes remportés. Le troisième objectif personnel
déclenche immédiatement la victoire.

Après chaque remplacement, vérifiez aussi le nouvel objectif immédiatement.
Un joueur peut donc enchaîner plusieurs acquisitions pendant la même fin de
tour si chacune de leurs conditions est déjà remplie.

## 21. Fin de partie

Victoire immédiate si le joueur actif :

- remporte son troisième objectif ; ou
- occupe les 21 emplacements de son arrondissement.

La victoire est vérifiée avant la défaite. Sinon, le joueur est éliminé si :

`(Pollution ≥ {settings.pollution_limit} ou Criminalité ≥ {settings.crime_limit})`
et `(Argent = 0 ou Population = 0)`.

Il est également éliminé si un événement ne lui laisse aucun choix payable.
S’il ne reste qu’un joueur, celui-ci gagne immédiatement.

## 22. Égalités

Il n’y a normalement pas d’égalité : les tours sont successifs et toute
victoire est immédiate. Si plusieurs objectifs sont remplis par le joueur
actif, il les acquiert dans l’ordre où ils sont disposés parmi les objectifs
révélés. Dès que son troisième objectif est acquis, la partie s’arrête.

Pour un tournoi limité extérieurement en temps, utilisez successivement comme
départage : objectifs remportés, bâtiments construits, somme des quatre
ressources positives, puis plus faible somme Pollution + Criminalité. Ce
départage de tournoi n’intervient jamais dans une partie normale.

## 23. Cas particuliers

- **Bornes** : aucune piste ne descend sous 0 ni ne dépasse
  {settings.resource_max}.
- **Population et Emploi** : toute variation de Population synchronise
  l’Emploi, sauf un paiement de coût.
- **Carte construite** : elle est retirée définitivement de la circulation.
- **Pioche vide** : remélangez uniquement la défausse.
- **Troisième tirage** : s’il n’est pas construit, terminez la pioche du tour.
- **Choix obligatoire** : une carte avec choix doit être résolue avant toute
  autre action.
- **Bâtiment désactivé** : il occupe toujours son emplacement ; seules les
  fonctions désignées sont suspendues pendant la durée indiquée.
- **Plusieurs objectifs** : ils peuvent être acquis pendant la même
  vérification.
- **Valeurs excédentaires** : les points au-dessus de
  {settings.resource_max} ne comptent ni pour un effet ni pour un objectif.

## 24. Exemple de tour

Élodie commence avec un quartier résidentiel et décide de construire
gratuitement un second quartier commercial, orientation Bas.

Elle tire un événement. Elle applique l’effet général, le malus de base, puis
constate que la condition d’aggravation est fausse. Parmi A et B, elle choisit
la seule option qu’elle peut payer. L’événement rejoint la défausse : c’était
son premier tirage.

Elle tire ensuite un bâtiment commercial de niveau I. Elle choisit un
emplacement vide dans son quartier commercial. Comme les catégories
correspondent, elle annule une composante positive du coût, paie le reste, puis
pose le bâtiment. Elle applique ses gains et son retrait de 1 Pollution. La
construction met fin à sa pioche, même s’il ne s’agissait que de son deuxième
tirage.

En fin de tour, elle compte ses bâtiments et quartiers construits, gagne
1 Argent par paire complète, puis ajoute son éventuel revenu de Population.
Elle applique ensuite toutes les pressions dans l’ordre de l’aide de jeu,
vérifie les trois objectifs communs, puis sa condition de défaite.

## 25. Aide de jeu / résumé des règles

### Tour

`Quartier facultatif → jusqu’à 3 tirages → revenu → pressions → objectifs → défaite`

### Pioche

- Événement : résoudre puis continuer.
- Bâtiment défaussé : continuer.
- Bâtiment construit : arrêter de piocher.
- Pioche vide : remélanger la défausse sans les bâtiments construits.

### Revenu

1. Argent gagné : `(bâtiments + quartiers construits) // 2`.
2. Ajouter 1 Argent par point de Population strictement supérieur à
   {settings.population_money_bonus_threshold}.

### Pressions de fin de tour, dans l’ordre

1. Chaque Argent au-dessus de {settings.money_crime_growth_threshold} :
   +1 Criminalité.
2. Criminalité = 0 : +1 Bonheur.
3. Criminalité > {settings.crime_money_penalty_threshold} : perte d’Argent
   égale au dépassement.
4. Criminalité > {settings.crime_happiness_penalty_threshold} :
   −1 Bonheur.
5. Pollution > {settings.pollution_population_penalty_threshold} :
   −1 Population.
6. Pollution > {settings.pollution_happiness_penalty_threshold} :
   −1 Bonheur.
7. Emploi > {settings.employment_happiness_bonus_threshold} :
   +1 Bonheur.
8. Emploi ≤ {settings.employment_happiness_penalty_threshold} :
   −1 Bonheur.
9. Population ≥ {settings.population_happiness_bonus_threshold} :
   +1 Bonheur.
10. Bonheur ≤ {settings.happiness_population_penalty_threshold} :
    −1 Population.
11. Emploi > {settings.population_growth_employment_threshold} :
    +1 Population.
12. Bonheur > {settings.population_growth_happiness_threshold} :
    +1 Population.

Les deux derniers gains de Population sont cumulables.

### Victoire et défaite

- 3 objectifs personnels ou 21 bâtiments : victoire.
- Risque maximal + ressource vitale à 0 : élimination.
- Aucun choix d’événement payable : élimination.

# Annexes — Cartes du classeur maître

## A. Bâtiments

{_building_rows(data)}

## B. Événements

{_event_rows(data)}

## C. Objectifs

{_objective_rows(data)}
"""
    return dedent(body).strip() + "\n"


def write_rulebook(data: MasterData, path: str | Path) -> Path:
    """Atomically write the generated Markdown rulebook."""
    target = Path(path)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(generate_rulebook(data), encoding="utf-8")
    temporary.replace(target)
    return target
