# Comparaison des trois modèles sur les puts courts du TAIEX

## Observation et information disponible

Une observation est un put TXO de strike K compris entre 93 % inclus et 100 % exclus de son forward. L’échéance est de une à cinq séances. Tous les prix et toutes les erreurs sont exprimés en points de l’indice. Le prix cible est la moyenne du dernier bid et du dernier ask de la séance. Un bid strictement positif, un ask au moins égal au bid, un ask inférieur à la valeur actualisée du strike et un spread au plus égal au maximum de deux points et de 35 % du milieu définissent l’échantillon. La RMSE donne un poids égal à chaque contrat-date. Les indications de clôture peuvent être asynchrones.

Le hash SHA-256 de `better-garch-txo-v1|K` détermine l’ensemble réservé. Les quatre premiers octets, lus comme un entier non signé en ordre réseau, donnent un reste nul modulo quatre pour les strikes réservés. Ce choix vaut pour toutes les dates et toutes les séries et écarte également les calls associés. La parité, les corrections de courbe, le filtre des options et le choix des poids utilisent exclusivement les strikes visibles. L’admissibilité d’un strike réservé intervient uniquement dans le calcul des scores.

Le forward est la médiane de K + (C − P) / D sur les neuf paires call-put admissibles les plus proches de la dernière clôture TAIEX disponible. Il faut au moins trois paires à moins de 3,5 % du spot et une somme des spreads au plus égale à 0,3 % du spot. L’actualisation applique la convention de 1 % en ACT/365 commune à tous les modèles. Les échéances découlent des codes de série et du calendrier TWSE. Le règlement sur une moyenne de l’indice en fin de séance est représenté par une variable terminale au forward estimé. [Contrat TXO](https://www.taifex.com.tw/enl/eng2/tXO)

## Trois estimations du prix

| Mode | Entrées et construction |
|---|---|
| `prior` | Rendements connus, forward courant et état du ratio de variance. Les scores historiques d’options s’arrêtent à la clôture précédente en séance régulière. |
| `local` | Même état, puis recalibration des paramètres de niveau et de forme sur les puts visibles du carnet. Les trois modèles disposent des mêmes observations, de la même perte en prix et du même budget maximal de formes. |
| `smile` | Ajustement de la marginale terminale issue de la calibration locale flexible à l’aide des strikes voisins visibles. Deux politiques de pondération sont enregistrées et évaluées. |

Heston–Nandi fournit le filtre de variance physique et le levier. Hansen–Tong ajoute un ratio de variance stochastique. Nous reprenons son mécanisme à une vitesse et adaptons la mesure du score et la calibration à la RMSE en points des puts TXO. Better-GARCH conserve un seul état de prime de variance. Sa loi de rendement sous Q mélange un choc ordinaire et un choc de baisse. La compensation par le logarithme de la fonction génératrice assure la condition de martingale. Une seule séance admet une somme explicite de deux puts lognormaux. La dernière transition est intégrée analytiquement aux maturités plus longues. Une autre vitesse de retour à la moyenne exigerait une autre dynamique. Les paramètres historiques chiffrés, le score et la sélection du modèle local sont décrits dans le protocole antérieur. [Heston & Nandi, 2000](https://doi.org/10.1093/rfs/13.3.585) · [Hansen & Tong, 2026](https://doi.org/10.1093/rfs/hhaf063) · [Protocole du filtre et du modèle local](protocole_0.2.md)

Dans le mode smile, les deux groupes gaussiens comme le mélange bénéficient de la même correction. Le premier guide est la courbe souple du modèle, renormalisée par son premier moment numérique. Le second permet à chaque modèle de combiner ses propres variantes de courbure avec poids positifs. Les deux modèles gaussiens ont une unique forme lognormale à une séance avant correction. Les formes paramétriques admissibles peuvent ainsi coïncider. Chaque guide utilise les mêmes observations de clôture. Les candidats comprennent la régression locale d’erreurs, l’ajustement d’une densité à partir des covariances des payoffs, des processus gaussiens de Matérn et une base de splines. Des versions utilisent les seuls puts visibles et d’autres utilisent les calls visibles transformés en puts par parité avec une pénalisation pour l’incertitude du forward. Le catalogue complet compte 302 règles par modèle. Il inclut les deux guides seuls.

La combinaison convexe dépend de l’échéance, du spread visible et de la région de moneyness. Les trois centres de moneyness K/F valent 0,943, 0,972 et 0,995. La grille est construite à partir du carnet visible avant l’arrivée des strikes à valoriser. Une projection convexe impose des pentes croissantes entre zéro et un pour chaque échéance. L’espérance normalisée est unitaire. Les calls s’obtiennent par parité. L’évaluation porte sur les prix de clôture. La cohérence calendaire entre séries et les performances de couverture demandent des tests distincts.

## Sélection chronologique

Le second hash `BG2-development|K` partage les strikes visibles en quatre groupes. À tour de rôle un groupe devient la cible de développement et est retiré des entrées de la date, y compris de la construction du forward et des surprises du filtre. Les groupes 0 et 1 estiment les poids par minimisation de l’erreur quadratique en prix sous contrainte de positivité. Le groupe 2 départage les familles de correction et le degré de mise en commun. Le groupe 3 détermine le poids du correctif régional après projection, aux intensités 0, 0,35, 0,70 et 1. Les quatre groupes proviennent de strikes autorisés de la génération précédente. La cible permanente dispose de son hash indépendant.

Douze jeux de poids sont gelés. Janvier 2026 utilise 2024 et 2025. Les millésimes suivants utilisent les dix-huit mois précédant le début du mois évalué. Les paramètres de base de la version 0.2, déjà estimés avant le test de 2026, valent pour toute l’étude. La recherche méthodologique connaissait les résultats anciens des séances régulières de janvier à novembre 2026. Ces mois constituent une relecture rétrospective. Le fichier `results_v3/pretest_v3.json` conserve les empreintes locales enregistrées avant le calcul des erreurs des deux nouveaux échantillons. Il s’agit d’un gel local sans horodatage tiers.

Les colonnes suffixées `_common` utilisent littéralement les mêmes poids des candidats, les mêmes poids par région et la même intensité régionale pour HN, HT et Better au sein d’un carnet. L’entrée paramétrique et les réalisations des règles dépendent de la dynamique de chaque modèle. Les colonnes `_smile` laissent chacun optimiser ses poids avec exactement la même information, les mêmes 302 règles et les mêmes options de sélection. C’est le critère principal. Chacun des 16 prix exportés utilise la même ligne de marché.

## Deux contrôles nouveaux

La période régulière suivante va du 1ᵉʳ au 10 décembre 2026. Ses huit dates sont postérieures à toutes les dates d’estimation et au test déjà publié avec la version 0.2. Les cotations de décembre ont servi une fois à évaluer les réglages gelés. Les règles de la période apparaissent dans le manifeste. L’échantillon secondaire utilise les rapports après clôture de janvier à novembre 2026. Ces enregistrements proviennent du même sous-jacent et couvrent des dates présentes dans la relecture. Il s’agit d’un test de transfert entre séances.

TAIFEX attribue la séance de nuit à la date de négociation de la séance régulière suivante. On conserve les jours civils consécutifs. Le dernier spot et le dernier score utilisables proviennent ainsi de la clôture régulière précédente. Le forward vient des quotes visibles de nuit. Le décompte de l’échéance inclut la séance régulière restant à courir. Pour l’actualisation, la convention de durée résiduelle jusqu’à la clôture vaut 8,5 heures pour le jour courant. Dans le noyau journalier cette fraction garde le poids d’une transition entière de variance. Les options de nuit à double cotation valide composent donc un échantillon distinct avec un autre profil de liquidité. [Horaires et spécification TAIFEX](https://www.taifex.com.tw/enl/eng2/tXO)

## Précision, incertitude et reproductibilité

| Réglage Sobol | Graine | Filtre | Recalibration locale | Guide de courbe | Prix paramétrique |
|---|---:|---:|---:|---:|---:|
| Élevée, principale | 7841 | 512 | 512 | 2 048 | 8 192 |
| Référence, sensibilité | 1069 | 128 | 128 | 512 | 2 048 |
| Construction des candidats de développement | 7841 | 256 | 256 | 1 024 | sans objet |

Les métriques comprennent la RMSE, la MAE, le biais, la fréquence des prix dans le spread, les scores trimestriels et les sous-échantillons par échéance. Les intervalles appariés à 95 % rééchantillonnent 5 000 fois les dates cotées en blocs circulaires, toutes les observations d’une date restant groupées. Les blocs couvrent cinq dates, ou deux lorsque l’échantillon compte moins de vingt dates. Une différence en points positive indique que Better-GARCH réduit la RMSE. Les intervalles sont conditionnels aux modèles gelés et la précision de leur estimation est limitée sur huit dates.

Les évolutions et payoffs conditionnels utilisent du C++ et du CUDA natif en double précision. Les noyaux CUDA évaluent les chemins en parallèle et réduisent les payoffs par strike. SciPy et NumPy exécutent l’ajustement des poids et de la marginale sur CPU. Les archives enregistrent les courbes sous des réglages numériques identiques pour tous les modèles. Le module `tools/audit_v3.py` recalcule les scores directement depuis les lignes exportées, contrôle le masque permanent et compare tous les prix hérités sur les 3 206 cotations au calcul de la version 0.2.

Les empreintes d’origine des trois modules dont l’interface a ensuite évolué sont vérifiables sur les copies compressées dans `results_v3/at_freeze`. Les évolutions portent sur les barres de progression, la préparation facultative des quatre masques en processus séparés et le rejet des requêtes publiques de smile antérieures au premier millésime. Les prédictions de référence servent au contrôle indépendant de ces chemins d’exécution.
