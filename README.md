# SimuCité

SimuCité est un prototype jouable et un outil d’équilibrage pour un jeu de
plateau de construction urbaine. Il privilégie la fidélité des règles, la
reproductibilité des parties et l’analyse statistique plutôt qu’une finition de
jeu vidéo.

[Lire les règles complètes](regles.md) ·
[Découvrir la ludothèque Le COG](https://ludotheque.lecog.fr/)

## Le jeu en bref

De 1 à 4 joueurs développent chacun un arrondissement de sept quartiers.
Chaque décision fait évoluer six pistes : Argent, Bonheur, Population, Emploi,
Criminalité et Pollution.

Pour gagner, il faut être le premier à :

- remporter trois objectifs parmi les objectifs communs révélés ;
- ou construire les 21 bâtiments de son arrondissement.

Un joueur est éliminé si Pollution ou Criminalité atteint son seuil critique
alors qu’Argent ou Population est à zéro. Il perd aussi si un événement ne lui
laisse aucun choix payable.

### Un tour

1. Construire gratuitement jusqu’à un quartier, en choisissant sa catégorie et
   son orientation.
2. Tirer jusqu’à trois cartes de la pioche commune.
3. Construire le premier bâtiment accepté, ou défausser les bâtiments refusés.
   Les événements sont résolus immédiatement.
4. Recevoir les revenus de la ville.
5. Appliquer les pressions liées aux six pistes.
6. Vérifier les objectifs, la victoire, puis la défaite.

Il n’y a pas de main. Construire un bâtiment termine la pioche du tour et
retire sa carte de la circulation. Les événements résolus et les bâtiments
refusés rejoignent la défausse, remélangée lorsque la pioche est vide.

### Construire sa ville

Un arrondissement comprend sept quartiers de trois emplacements, orientés
Haut ou Bas. Les bâtiments sont résidentiels (verts), commerciaux (bleus),
industriels (rouges) ou uniques (blancs et gris).

Construire un bâtiment standard dans un quartier de même catégorie permet
d’annuler entièrement une composante positive de son coût. La géographie et
l’orientation déterminent les voisins pris en compte par les effets. Un
quartier rempli de trois bâtiments de sa catégorie devient spécialisé.

Les bâtiments commerciaux produisent notamment de l’Argent au prix d’une
pression sur la Criminalité. Les bâtiments industriels soutiennent l’Argent et
l’Emploi, mais peuvent augmenter la Pollution. Les bâtiments résidentiels
favorisent la Population et le Bonheur. Les bâtiments uniques possèdent des
capacités particulières et un seul exemplaire.

Les règles détaillées, l’ordre exact des pressions, les cas particuliers et les
tableaux de toutes les cartes se trouvent dans [regles.md](regles.md).

## Contenu du prototype

- interface jouable dans un navigateur avec mode debug détaillé ;
- mode solo et multijoueur local de 2 à 4 joueurs ;
- pioche, objectifs et ordre de jeu partagés ;
- plateau V2 avec sept quartiers orientables et 21 emplacements ;
- cinq profils IA : aléatoire, équilibré, prudent, croissance et spécialiste ;
- moteur déterministe piloté par une graine ;
- sauvegardes versionnées et journal de résolution structuré ;
- simulations en série et télémétrie par carte pour l’équilibrage ;
- génération du livret de règles depuis le classeur maître.

Le multijoueur est actuellement local et à tours successifs. Il ne synchronise
pas plusieurs navigateurs sur un serveur distant.

## Installation

Le projet nécessite Python 3.10 ou une version ultérieure.

```bash
git clone https://github.com/maximej/SimudCite.git
cd SimudCite
python -m venv .venv
```

Sous Windows :

```powershell
.venv\Scripts\activate
pip install -e ".[dev]"
```

Sous macOS ou Linux :

```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

Lancer l’interface :

```bash
python -m simucite
```

L’application est alors disponible sur <http://127.0.0.1:8080/>.

## Commandes utiles

Valider le classeur maître :

```bash
python -m simucite validate-data "data/Simulation de cités - Cartes.ods"
```

Régénérer le livret de règles :

```bash
python -m simucite generate-rules --output regles.md
```

Lancer des simulations reproductibles :

```bash
python -m simucite simulate --games 200 --seed 1000
python -m simucite simulate-multiplayer --games 200 --seed 1000 --players 2
python -m simucite simulate-strategies --games-per-lineup 250 --seed 1000
```

Vérifier le projet :

```bash
ruff check .
ruff format --check .
pytest
```

## Données et règles

Le fichier
[`data/Simulation de cités - Cartes.ods`](data/Simulation%20de%20cités%20-%20Cartes.ods)
est la source de vérité éditoriale. Il décrit les paramètres, bâtiments,
événements, objectifs et données de géographie. Aucune carte n’est codée
directement dans le moteur ou l’interface.

Le chargement valide les types, identifiants et références. Une donnée invalide
signale sa feuille, sa ligne, sa colonne et sa valeur. Après toute modification
du classeur, il faut le valider, régénérer `regles.md`, puis exécuter les tests.

## Architecture

```text
data/                         classeur maître
src/simucite/domain/          modèles métier typés
src/simucite/data/            chargement et validation
src/simucite/engine/          règles et résolution
src/simucite/analytics/       simulations, IA et rapports
src/simucite/persistence/     sauvegardes versionnées
src/simucite/ui/              interface NiceGUI
tests/                        tests automatisés
regles.md                     livret du jeu de plateau
ArrondissementHexa_v2.svg     référence graphique du plateau
```

Le domaine, les données, le moteur et l’interface restent séparés afin de
permettre des ajustements rapides et traçables.

## État du développement

Les jalons J0 à J7 couvrent désormais la donnée structurée, le moteur, la partie
jouable, l’interface, l’analyse d’équilibrage, le multijoueur local et les
profils IA. Le prototype sert actuellement à mesurer la fréquence de
construction, la durée des parties, les conditions de fin et la jouabilité de
chaque carte.

Le réseau temps réel, la 3D et une IA avancée restent hors du périmètre actuel.
