# Better-GARCH 0.6 | Correction commune du smile sur les puts TXO

Étude rétrospective du 11 décembre 2026. Les prix sont exprimés en points d’indice. Les simulations sont conduites sur CPU. Les cotations correspondent aux derniers bid et ask de la séance régulière, sans garantie de simultanéité des marchés. Il s’agit de reconstituer des prix à la clôture, et non de prévoir le rendement du lendemain.

## Résultat principal

La RMSE des deux vitesses après correction commune passe de 5,966253 à 5,960838. Le gain par rapport à la version 0.5 atteint 0,09075 %. L’erreur absolue moyenne passe de 2,244111 à 2,241006 et le taux de prix dans la fourchette de 91,03 % à 91,53 %. La comparaison de RMSE à la version antérieure a un intervalle simultané de [−0,478 %, +0,656 %] dans l’analyse élargie de 37 contrastes. La nouvelle version prend la première place en moyenne. Les différences restent trop petites par rapport à l’incertitude pour conclure à la supériorité statistique.

Le test principal compare 3 377 puts répartis sur 305 couples de dates et d’échéances, pendant 207 séances du 2 janvier au 10 décembre 2026. On retient 1 à 5 séances résiduelles, un strike K tel que 0,93 ≤ K/F < 1 et un écart bid–ask au plus égal au maximum de 2 points et de 35 % du milieu. Les autres filtres de la 0.5 sont conservés. Chaque option pèse autant dans la RMSE. Le forward par parité exclut les strikes réservés des puts et calls. Les poids des méthodes et les traitements sont communs. Les paramètres et les sensibilités dépendent du modèle.

| Courbe | RMSE | Gain de deux vitesses | IC simultané 95 % du gain | p ajustée |
|---|---:|---:|---:|---:|
| Better-GARCH à deux vitesses | 5,960838 | — | — | — |
| Heston–Nandi | 5,964964 | +0,0692 % | [−0,4245 %, +0,5604 %] | 0,995 |
| Hansen–Tong adapté aux TXO | 5,965281 | +0,0745 % | [−0,3663 %, +0,5133 %] | 0,988 |
| Better-GARCH à une vitesse | 5,963091 | +0,0378 % | [−0,0244 %, +0,0999 %] | 0,348 |
| Réduction avant recalibrage | 5,961362 | +0,0088 % | [−0,0114 %, +0,0290 %] | 0,677 |
| Réduction après recalibrage | 5,961296 | +0,0077 % | [−0,0090 %, +0,0243 %] | 0,625 |

Heston–Nandi passe de 5,964624 à 5,964964 et Hansen–Tong de 5,965813 à 5,965281. Better-GARCH devance également chacune de ces deux anciennes valeurs. Toutefois il ne gagne que 5 des 12 mois contre Heston–Nandi, 4 contre Hansen–Tong et 9 contre une vitesse. Décembre s’arrête au 10. En retirant tour à tour chacune des 207 dates, le gain face aux deux références disparaît dans un cas, le retrait du 17 mars. Les trois contrôles des vitesses restent derrière lors des 207 suppressions individuelles. Ces contrôles de sensibilité ne remplacent pas l’inférence.

## Ce qui a changé

1. Le noyau C++/CUDA et les paramètres historiques de la 0.5 sont conservés. Les persistances physiques des deux composantes valent 0,932 et 0,995. La composante lente pèse 35 %. La persistance moyenne à niveaux égaux vaut 0,95405. Les deux variances partagent l’innovation de rendement. Le choc indépendant correspond au risque de volatilité. La relation entre probabilités historique et risque-neutre reste paramétrée. Les prix d’options contribuent à sa calibration.
2. Le nouveau lisseur combine 106 courbes sur une grille de strikes. Il comprend une référence paramétrique et 35 courbes pour chacun de trois jeux de cotations visibles. Ceux-ci privilégient respectivement les puts, une estimation par parité et les ancrages plus stricts. L’algorithme estime la volatilité implicite ou les résidus de prix, éventuellement divisés par le véga, avec une régression locale ou un noyau de mouvement brownien intégré. Le spread des voisins visibles mesure leur précision relative. Le bid et l’ask du put masqué déterminent son admissibilité et sa perte finale. Ils ne servent pas d’entrée au calcul de son prix.
3. Les 106 poids non négatifs, de somme un, sont estimés séparément pour une séance et pour deux à cinq séances. Sur les quatre masques de développement de 2024–2025, les 2 458 et 7 996 cibles sont distinctes et excluent la réserve permanente. Le critère est la moyenne des erreurs quadratiques en points, empilées pour les cinq modèles initiaux, normalisée par la plus petite MSE individuelle et augmentée de 0,008 fois la somme des carrés des poids. Les contrôles supplémentaires réutilisent les mêmes coefficients. Le réajustement des 212 coefficients sur CPU a reproduit exactement les valeurs distribuées.
4. Pour toute courbe, le prix final est 0,75 fois l’ancien prix corrigé plus 0,25 fois le nouveau prix lissé. La combinaison sur l’union des grilles préserve la convexité et la monotonie en strike de chaque coupe. Elle n’impose aucune contrainte inter-échéances. Le résultat est un estimateur de prix par coupe, sans construction d’un processus risque-neutre unique compatible avec toute la surface.

Le lisseur seul obtenait 6,017201 contre 6,037740 et 6,035087 pour les références. Un essai avec réestimation mensuelle donnait environ 6,0073. D’autres regroupements de liquidité et de maturité ont été explorés. L’ancienne correction donnait 5,966253. Le mélange conservateur de 75 % et 25 % a été retenu après inspection de 2026. L’estimation de ses poids internes est antérieure à 2026, mais le choix final de l’architecture et du mélange reste rétrospectif. Les intervalles sont conditionnels à ces choix et ne couvrent pas la totalité de la recherche menée.

## Quelle part revient aux deux vitesses ?

Une vitesse utilise son propre filtre. Le contrôle Collapsed part de la variance agrégée des deux composantes et de leur exposition agrégée à un choc commun à niveaux égaux. Il applique ensuite la même procédure de recalibrage avec une transition unique. Le contrôle AfterFit attend la fin du calibrage paramétrique pour effectuer cette réduction. Il conserve donc les paramètres de clôture, y compris ceux du mélange et de la prime de risque. Le guide du smile est ensuite ajusté par la même règle sur les observations visibles. Cette dernière comparaison isole le changement de transition et sa propagation dans la correction commune.

| Séances restantes | Nombre de puts | Écart absolu moyen entre deux vitesses et AfterFit | Maximum |
|---|---:|---:|---:|
| 1 | 1 030 | 0,0000 | 0,0000 |
| 2 | 928 | 0,0030 | 0,0505 |
| 3 | 605 | 0,0077 | 0,2045 |
| 4 | 451 | 0,0151 | 0,2709 |
| 5 | 363 | 0,0166 | 0,1674 |

À une séance, l’intégration du dernier choc ne fait intervenir aucune transition future de variance. À état et paramètres identiques, ce canal ne peut donc créer aucun écart. Le smile commun atténue fortement les différences restantes. Au niveau de précision observé, il faudrait franchir environ 0,0622 % contre une vitesse, 0,0202 % contre Collapsed et 0,0167 % contre AfterFit pour que les bornes inférieures deviennent positives à cinq dates par bloc. Ces seuils sont calculés à erreur-type constante. Ils ne définissent ni un objectif de sélection ni un plan d’arrêt. Le fichier precision.csv contient les calculs.

## Quatre partitions supplémentaires

Les quatre groupes de strikes de développement ont été masqués successivement, hors réserve permanente, du 2 janvier au 30 novembre 2026. Le marché visible exclut la partition évaluée pendant la reconstruction du filtre et du forward. Les paramètres de correction hérités peuvent utiliser les observations des mois antérieurs. La limite du 30 novembre est celle du constructeur de masques archivé. Les 7 939 observations sur 199 dates chevauchent la période principale. Les deux panels sont analysés séparément.

| Courbe | RMSE | Gain des deux vitesses | IC simultané 95 % |
|---|---:|---:|---:|
| Deux vitesses | 5,660273 | — | — |
| Heston–Nandi | 5,715306 | +0,9629 % | [−0,1735 %, +2,0864 %] |
| Hansen–Tong adapté | 5,713706 | +0,9352 % | [−0,1969 %, +2,0545 %] |
| Une vitesse | 5,664933 | +0,0823 % | [−0,1004 %, +0,2645 %] |
| Réduction avant recalibrage | 5,660306 | +0,0006 % | [−0,0180 %, +0,0191 %] |
| Réduction après recalibrage | 5,660798 | +0,0093 % | [−0,0028 %, +0,0214 %] |

Les deux références sont devancées dans chacune des quatre partitions et après chacun des 199 retraits d’une date. Les deux vitesses gagnent dans trois partitions contre une vitesse, dans deux contre Collapsed et dans quatre contre AfterFit. La dernière séance régulière disponible, le 11 décembre 2026, a été examinée séparément après le choix de la combinaison. Les neuf puts éligibles donnent 2,5213 pour deux vitesses, 2,8220 pour Heston–Nandi, 2,8363 pour Hansen–Tong et 2,8315 pour une vitesse. Aucun intervalle n’est calculé sur cette unique date.

## Inférence et analyses secondaires

Le gain vaut 100 × (1 − RMSE à deux vitesses / RMSE du contrôle). Les 10 000 rééchantillonnages par blocs circulaires conservent ensemble tous les strikes, échéances et modèles d’une date. Le même ensemble de dates est réutilisé pour chaque contraste. Les intervalles sont obtenus sur le logarithme du rapport des RMSE, par le quantile à 95 % du maximum absolu des écarts bootstrap centrés et divisés par leur écart-type bootstrap. Le bloc principal couvre cinq dates observées. Les blocs de 2, 10 et 20 dates conduisent aux mêmes réserves sur la significativité.

La famille la plus complète pour le résultat corrigé comporte cinq contrôles dans ablation/reserve/intervals.csv et ablation/rotation/intervals.csv. Les familles à quatre contrôles de main/common_ci.csv et à 37 contrastes de main/simultaneous.csv documentent les étapes antérieures. Les p-valeurs de familles différentes ne sont pas interchangeables. L’inférence ne permet pas d’écarter un effet nul de la deuxième vitesse sur la RMSE corrigée.

Avant correction, le guide de prix recalibré et normalisé en martingale donne 6,9453 contre 13,9913, 13,2594 et 7,0311. La normalisation et l’interpolation expliquent la petite différence avec 6,9437 pour la mesure paramétrique de la 0.5. Le gain brut face aux deux modèles gaussiens est significatif dans cette comparaison. Sur la mesure secondaire qui divise chaque erreur par la racine de 1 plus le carré du spread en points, les gains avant correction atteignent 5,39 % face à une vitesse et 2,00 % face à Collapsed. Dans la famille de 37 contrastes, les intervalles à cinq dates valent [0,29 %, 10,24 %] et [0,29 %, 3,68 %]. Cette métrique réduit l’influence des cotations à fourchette large et change la grandeur estimée. Elle ne valide aucune supériorité des deux vitesses sur la RMSE en points après correction.

L’analyse de persistance avant correction évalue huit valeurs pour chacune des trois architectures, deux graines identiques 7841 et 1069, avec 8 192 trajectoires d’évaluation par graine. Pour deux facteurs, les persistances extrêmes sont 0,68 et 0,995 et le poids est calculé pour reproduire la persistance agrégée visée. Après moyenne des deux prix, une règle additionnelle combine les persistances selon les résidus visibles. Elle réduit le poids des grandes erreurs avec un plancher de variance 0,25 + spread²/12 et un exposant égal à la moitié du nombre de strikes visibles plafonné à 12. Elle produit des ensembles de modèles. Les RMSE des ensembles à deux vitesses, à une vitesse et à état réduit sont 6,6848, 6,7070 et 6,7209. Les intervalles simultanés des deux gains incluent zéro. Les résultats à chaque persistance individuelle sont conservés.

L’analyse antérieure de 2022 à 2025 fixe la persistance agrégée à 0,95290956 et la graine à 7841. Sur les 6 017 cibles de 956 dates, les deux vitesses gagnent en 2022 et 2023, puis perdent en 2024 et 2025 face à une vitesse. Les RMSE agrégées sont 2,1704 et 2,1024. Ces données de développement ne constituent pas un test chronologique indépendant.

## Prochaine vérification

Les deux règles prospectives restent séparées. La 0.5 garde son protocole et son archive d’origine. La 0.6 fixe un test secondaire pour janvier à juin 2027 avec l’ancienne correction de décembre et le nouveau lisseur de 2024–2025. Le pont de décembre est utilisé pour le filtre. La décision exige au moins 40 dates, les cinq bornes inférieures positives et la stabilité sur les quatre longueurs de bloc. Le verrou est local. Aucune date future n’a été observée. Un horodatage public demanderait une démarche distincte.

Les sources sont les [cotations TAIFEX](https://data.gov.tw/en/datasets/11320) et les [clôtures TWSE](https://data.gov.tw/en/datasets/11755). Le comparateur HT reprend une aversion au risque de volatilité variable adaptée aux TXO. Le protocole diffère de celui publié sur le S&P 500 par [Hansen et Tong, RFS 2026](https://doi.org/10.1093/rfs/hhaf063). Voir l’[étude 0.5](Better-GARCH-0.5.0-Rapport.md) pour la construction des deux composantes et les travaux antérieurs. Les commandes, les hypothèses numériques et les contrôles de reproduction figurent dans le [README](../README.md).
