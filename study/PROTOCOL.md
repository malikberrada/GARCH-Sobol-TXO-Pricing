# Better-GARCH à deux composantes pour les puts TXO courts

## Quatre mécanismes contrôlables

| Limite | Modification | Vérification directe |
|---|---|---|
| Smile plat à une séance | Mélange asymétrique de deux lois normales sous Q avec compensation exacte de la dérive | À l’état stationnaire, les volatilités implicites annualisées valent 30,21 %, 20,89 % et 18,20 % pour K/F égal à 0,97, 0,99 et 1. Le témoin gaussien donne 20,29 % aux trois strikes. |
| Symétrie de la variance | Levier de Heston–Nandi dans chaque composante | À partir du même état, la variance suivante vaut 0,00020533 après −3 % de rendement logarithmique excédentaire et 0,00012268 après +3 %. |
| Une vitesse de retour | Deux récurrences de variance positives, soumises au même rendement standardisé | Demi-vies sous P de 9,84 et 138,28 séances. En imposant les taux du parent et des états initiaux égaux, l’écart de prix maximal vaut 3,5 × 10⁻¹⁸ par unité de forward sur le test CPU. |
| Variance pilotée par les seuls rendements | Score des options antérieures dans le filtre, innovation autonome de la prime simulée sous Q | À état initial identique, retirer les innovations futures du ratio change le prix à cinq séances. À une séance, la prime déjà filtrée fixe le niveau. |

Ces nombres sont des tests du moteur à paramètres gelés. La table des pertes de marché plus bas quantifie les contributions sur les observations réelles. Les demi-vies caractérisent la dynamique historique du modèle. Leur interprétation au-delà de dix séances demanderait d’autres maturités.

## Filtre historique

Avec \(p=(\omega,\beta,\alpha,\gamma,\lambda)\) hérité de la version à une vitesse, poser \(\rho_0=\beta+\alpha\gamma^2\), \(\bar h=(\omega+\alpha)/(1-\rho_0)\) et \(q_j=(1-\rho_j)/(1-\rho_0)\). Le rendement \(R_t\) est logarithmique, net de la convention de financement. Avant observation du rendement, les deux composantes déterminent

\[
 h_t=(1-w)x_{f,t}+w x_{s,t},\qquad z_t=\frac{R_t-(\lambda-1/2)h_t}{\sqrt{h_t}}.
\]

La mise à jour commune au filtre et aux trajectoires de prix est

\[
 x_{j,t+1}=q_j\omega+[1-q_j(1-\beta)]x_{j,t}
       +q_j\alpha(z_t-\gamma\sqrt{x_{j,t}})^2 .
\]

Les deux états partent de \(\bar h\). Le code exige \(0<\rho_f<\rho_s<1\), \(0<w<1\) et des coefficients de variance non négatifs. Sous les hypothèses de moyenne nulle et variance unitaire de \(z_t\) sous P, \(E_t[x_{j,t+1}-\bar h]=\rho_j(x_{j,t}-\bar h)\), en conditionnant sur l’information avant le rendement. Le choix retenu vaut \((\rho_f,\rho_s,w)=(0.932,\,0.995,\,0.35)\). La composante lente pèse 35 % du niveau de variance et 3,81 % de l’impact initial d’une même surprise quadratique à l’équilibre. Il subsiste 71,36 % de l’impulsion moyenne après cinq séances. Le mécanisme de composantes s’inspire des travaux sur la structure par terme. Les deux récurrences positives définissent ici une spécification propre. [Christoffersen et al.](https://repec.econ.au.dk/repec/creates/rp/08/rp08_11.pdf) · [Heston et Nandi](https://doi.org/10.1093/rfs/13.3.585)

## Passage à Q

Le modèle choisit une loi de prix conditionnelle. La variance du rendement sous Q est \(v_t=h_t\exp(L+f_t)\). Le filtre du ratio assimile les écarts de log-volatilité implicite des options visibles jusqu’à la séance régulière précédente. Le score normalisé tient compte d’une corrélation d’erreur de 0,55 et d’un écart-type de mesure de 0,24. Lors de la projection sous Q, \(f_{t+1}=0,9f_t+0,15u_{t+1}\), où \(u\) est une normale standard indépendante des chocs du sous-jacent. Les paramètres du ratio et de la loi de baisse sont des hypothèses de prix calibrées. Les rendements historiques seuls laissent plusieurs lois Q possibles. Le contrôle HT reprend le ratio de variance stochastique de Hansen et Tong avec estimation du score et critère de prix adaptés aux TXO. [Hansen et Tong](https://doi.org/10.1093/rfs/hhaf063) · [Texte des auteurs](https://arxiv.org/abs/2204.06943)

Avant recalibration, l’innovation \(Y\) est le mélange de deux normales de moyennes brutes 0 et −4,5 et d’écarts-types 1, avec une probabilité de stress de 3,5 %. Le mélange est ensuite centré et réduit. Le log-rendement du forward normalisé vaut

\[
 \sqrt{v_t}Y_{t+1}-\log E^Q[\exp(\sqrt{v_t}Y_{t+1})\mid\mathcal F_t].
\]

Cette compensation donne une espérance conditionnelle unitaire au facteur multiplicatif. Le moteur simule les premières transitions par Sobol brouillé et intègre analytiquement la dernière. Le guide de smile renormalise aussi le premier moment numérique. La projection de chaque tranche impose des pentes de puts croissantes entre zéro et un en unités normalisées. Le contrôle d’arbitrage concerne chaque échéance séparément.

## Sélection et conservation du niveau

La sélection commence par 135 couples de vitesses, poids et décalages du ratio, plus le modèle parent. Le premier masque de développement sert à noter les prix historiques de 2023–2024. Neuf spécifications à deux vitesses et le parent passent sur les deux masques suivants de 2025. La perte utilise les ratios de RMSE par rapport au parent, avec une pénalisation de la pire cellule. Les poids des modes sont un tiers pour le filtre, un tiers pour la recalibration et un sixième pour chaque smile. Les colonnes de `frozen_v4.json` permettent de refaire le classement.

Un premier contrôle rétrospectif de décembre avec les états bruts donnait une RMSE historique de 76,9638 contre 71,1321 en 0.3. Ce constat a motivé le réglage du niveau. Dix-neuf règles sont départagées sur les masques 1 et 2 de 2025. Le 90ᵉ percentile du déplacement quadratique quotidien, divisé par le maximum de 1 point et de la RMSE quotidienne du parent, doit rester au plus égal à 5 %. La règle retenue donne 4,36 %. Elle transfère le niveau initial historique du parent en conservant la moitié de l’écart relatif de chaque composante à leur moyenne pondérée. Le prix historique à une séance rejoint donc celui du parent. La projection sur plusieurs séances suit les deux composantes. Le filtre à deux composantes sans ce transfert est disponible sous `raw-prior`.

Les modes de clôture repartent des états à deux composantes bruts. La première recherche ajuste niveau et forme sur au plus 19 puts visibles, sélectionnés de façon identique pour toutes les familles. Deux pas de moindres carrés régularisés avec bornes et recherche linéaire affinent les paramètres de niveau et de forme. Les intensités sont choisies conjointement sur le quatrième masque de 2025 pour HN, HT, une et deux vitesses, en combinant 65 % de moyenne et 35 % de pire ratio. Le mode paramétrique garde tout l’ajustement. Le smile en garde la totalité à une séance puis la moitié. `raw-local` donne le prix avant ces deux pas supplémentaires.

Le calcul reprend les douze millésimes de poids de la 0.3. Janvier 2026 exploite les observations autorisées de 2024–2025. Chaque mois suivant utilise les dix-huit mois précédents. Les courbes `common` appliquent les mêmes poids aux modèles. Les courbes `smile` utilisent les poids propres à la famille, parmi les mêmes 302 règles. Les variantes du mélange partagent les poids estimés pour la famille à une vitesse. Les modèles gaussiens ne disposent que d’une forme paramétrique à une séance avant correction. [Détail des courbes et de la chronologie](docs/protocole_0.3.md) · [Filtre et recalibration d’origine](docs/protocole_0.2.md)

## Données et masques

Les fichiers reprennent les derniers bid et ask publiés par TAIFEX. Les prix cibles sont les milieux des fourchettes. Les quatre premiers octets du SHA-256 de `better-garch-txo-v1|K` lus en ordre réseau doivent donner un entier divisible par quatre pour réserver K. La règle porte sur toute l’histoire des puts et des calls. Les autres strikes sont partagés en quatre masques de développement avec `BG2-development|K`. Le forward est la médiane de \(K+(C-P)/D\) sur les neuf paires admissibles les plus proches du spot, avec un minimum de trois. L’actualisation emploie 1 % en ACT/365. Le calendrier est celui de TWSE. La cible vérifie \(0<b\le a<DK\) et \(a-b\le\max(2,\,0.35(a+b)/2)\). Les derniers prix peuvent avoir des heures de mise à jour différentes. Le moteur représente la moyenne de règlement par une variable terminale au forward estimé. [Contrat TXO](https://www.taifex.com.tw/enl/eng2/tXO) · [Attribution et données ouvertes](DATA_NOTICE.md)

Les sept groupes élémentaires totalisent 6 826 cotations distinctes. Les agrégats `regular_combined` et `additional_short` réutilisent ces groupes. Les 3 377 puts réguliers et les 974 puts de nuit sont des relectures. Après le gel local des réglages, quatre autres groupes ont été valorisés pour la première fois dans cette étude. Ce sont les 892 puts plus éloignés, 199 puts de nuit avant une interruption du calendrier, six autres puts de nuit en décembre et 1 378 puts à six à dix séances. Les horizons de six à dix séances reprennent les poids de deux à cinq séances. Le calendrier de ces observations recoupe celui des anciennes évaluations.

TAIFEX affecte la nuit à la date de négociation de la séance régulière suivante. Le spot et le dernier score sont ceux de la précédente clôture régulière. Le forward utilise les seules paires de nuit visibles. Une nuit inclut une transition journalière entière jusqu’à la prochaine clôture. Le temps d’actualisation tient compte des 8,5 heures restantes et des jours d’interruption. Les observations supplémentaires de nuit et les observations régulières ont donc des conditions de liquidité différentes.

## Attribution des gains

`Legacy03` reproduit les prix publiés de la 0.3. `OneSpeed` applique le nouvel ajustement au parent. `Collapsed` part du même niveau et du même ratio que `TwoSpeed`. Il ramène les transitions à une récurrence unique de persistance \((1-w)\rho_f+w\rho_s=0,95405\) et conserve la sensibilité agrégée à une surprise quadratique pour des niveaux initiaux égaux. Sur les 3 377 clôtures, le prix recalibré gagne 0,81 % [0,11 %, 1,59 %] face à ce contrôle. Sur le smile à poids propres, le gain correspondant est de 0,04 % [−0,04 %, 0,15 %].

Le diagnostic `tools/mechanisms.py` retire un mécanisme à la fois de la projection historique à état initial fixé. Il s’agit d’un diagnostic supplémentaire sans réestimation. Les prix initiaux incluent donc les observations passées du modèle complet.

| RMSE des prix en points | 1 séance, 1 030 puts | 2 à 5 séances, 2 347 puts |
|---|---:|---:|
| Modèle complet | 43,0376 | 56,7349 |
| Innovation gaussienne | 43,9344 | 58,6242 |
| Transition symétrique à persistance conservée | 43,0376 | 57,1235 |
| Transition à une seule vitesse | 43,0376 | 56,5398 |
| Innovations futures du ratio supprimées | 43,0376 | 57,3544 |
| Ratio de variance fixé à un | 68,6897 | 121,3045 |

La transition à vitesse unique donne une erreur historique légèrement plus faible sur deux à cinq séances. Le gain du deuxième facteur est plus visible sur la structure par terme recalibrée. Pour chaque maturité admissible, deux strikes réservés encadrent 98 % du forward, chacun à moins de 1,5 point de moneyness. On interpole la variance totale, on annualise sur 252 séances, puis on soustrait la volatilité courte de la longue. Une date fournit au plus une paire par comparaison, en prenant les maturités admissibles extrêmes. La RMSE de cet écart est exprimée en points de volatilité annualisée.

| Modèle recalibré | 1 contre 2 à 5 séances, 36 dates | 1 à 5 contre 6 à 10 séances, 66 dates |
|---|---:|---:|
| Deux vitesses | 0,8036 | 0,6121 |
| Une vitesse avec même ajustement | 0,8332 | 0,6314 |
| Transition ramenée à une vitesse | 0,8244 | 0,6238 |
| Heston–Nandi | 2,5246 | 1,8217 |
| Hansen–Tong adapté | 2,5209 | 1,7644 |

Les gains du modèle recalibré par rapport à la version à une vitesse avec même ajustement sont de 3,55 % [0,07 %, 4,81 %] et de 3,06 % [−0,75 %, 12,81 %]. La comparaison en smile donne 0,5224 contre 0,5252 et 0,2860 contre 0,2894. L’horizon le plus long du test est de dix séances.

## Mesure des écarts et vérification

La RMSE pondère chaque contrat-date de façon égale. Le gain est \(100(1-\mathrm{RMSE}_{0.4}/\mathrm{RMSE}_{témoin})\). La marge de travail de 1 % a été choisie pour évaluer la conservation par mode sur `regular_combined`. Le seuil est franchi lorsque la borne inférieure à 95 % dépasse −1 %. Le bootstrap circulaire apparié groupe les dates par blocs de cinq dates cotées, ou deux en dessous de vingt dates. Il utilise 5 000 tirages, conserve toutes les observations d’une date et omet l’intervalle en dessous de trois dates. Les intervalles sont ponctuels et conditionnels aux modèles choisis. Les dates réutilisées et la sélection méthodologique limitent les conclusions sur de futures observations.

La précision `high` utilise 512 chemins pour le filtre et la calibration initiale, 2 048 pour le raffinement et le guide, 8 192 pour le prix, graine 7841. La sensibilité `reference` utilise 128, 512 et 2 048 chemins, graine 1069. Sur les 1 097 observations supplémentaires, la variation de RMSE du smile à poids propres face à la 0.3 passe d’une hausse de 0,36 % à une baisse de 0,50 % avec le second budget. Les résultats de la précision principale déterminent les chiffres du tableau de synthèse.

`results_v4/pretest.json` conserve les empreintes et les choix locaux avant calcul des nouveaux groupes. Le gel ne dispose pas d’horodatage tiers. Les trois fichiers de calcul d’origine conservés sous `results_v4/at_freeze` documentent les ajustements ultérieurs de progression et le traitement limite d’un put OTM de prix nul pour la conversion en volatilité. Les prix individuels et le résumé des deux budgets sont contrôlés depuis la roue installée. `tools/audit_v4.py` vérifie les clés, les prix historiques, la chronologie des nuits et les pertes à partir des CSV. `tools/comparison_v4.py` reconstruit le tableau de comparaison. Les colonnes d’intervalles sont vides pour les découpages descriptifs et les dates isolées.
