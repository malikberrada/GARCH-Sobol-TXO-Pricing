# Better-GARCH 0.7.0 | Validation numérique et prix TXO

Le réseau de Sobol complet réduit l’erreur d’intégration face au même estimateur avec appariement antithétique. Sur les puts réservés, les écarts de prix face au marché changent peu. La baisse de RMSE après correction atteint 0,0257 % sur la graine principale. Son intervalle simultané à 95 % contient zéro.

## Ce qui change

À l’intérieur de chaque strate de stress, la version 0.6 générait la moitié des points et obtenait les autres par inversion des chocs gaussiens. La 0.7 génère directement autant de points de Sobol brouillés que de trajectoires demandées. Elle conserve les effectifs par strate, les probabilités de stress du modèle, la compensation de martingale et l’intégration analytique du dernier mouvement. Pour plus de cinq séances, seuls les quatre premiers indicateurs sont stratifiés et les autres restent simulés. L’étude de prix porte sur une à cinq séances.

Le code Python construit la grille utilisée par le C++ et le CUDA. L’interface native et les procédures gelées 0.5 et 0.6 restent inchangées. À état fixé, les deux versions coïncident exactement à une séance et pour les lois gaussiennes. Sur les cotations réelles, le filtre des séances précédentes peut conduire à des états différents, même pour une option à une séance.

## Précision à paramètres fixes

Deux régimes de marché, trois horizons de 2, 3 et 5 séances et six ratios strike/forward de 0,93 à 1 donnent 36 cas. Pour chaque budget, chacune des deux séries comporte douze brouillages indépendants sur les mêmes cas. La RMSE en points est calculée sur les 432 erreurs de chaque série, pour un forward de 40 000. Chaque référence de haute précision utilise huit brouillages distincts de 131 072 trajectoires. Les références sont des approximations.

| Trajectoires | 0.6, série initiale | 0.7, série initiale | 0.6, série supplémentaire | 0.7, série supplémentaire |
|---:|---:|---:|---:|---:|
| 256 | 5,90489 | 4,53099 | 5,85221 | 4,51482 |
| 1 024 | 2,59137 | 1,87981 | 1,96610 | 1,98080 |
| 4 096 | 0,84016 | 0,49884 | 0,64931 | 0,47300 |
| 16 384 | 0,23186 | 0,12663 | 0,23130 | 0,11135 |

Avec la référence historique stratifiée, les deux réductions d’erreur à 16 384 trajectoires sont de 45,38 % et 51,86 %. Avec la seconde référence, calculée par Sobol ordinaire, elles atteignent 43,22 % et 51,03 %. À 1 024 trajectoires, la seconde série favorise légèrement la 0.6. Les deux séries ont été examinées pendant le développement.

La masse des strates s’écarte au maximum de 1 de 4,44 × 10⁻¹⁶. À deux séances, la moyenne de quatre calculs de 32 768 trajectoires diffère de la quadrature de Gauss–Hermite d’ordre 96 d’au plus 1,172 × 10⁻⁷ par unité de forward. Les ordres 64 et 96 diffèrent au maximum de 1,92 × 10⁻¹³. Ces contrôles sont limités aux scénarios évalués.

Les coûts de calcul à chaud dépendent de l’hôte et de sa charge. Les temps sont descriptifs et ne participent pas au test de réplication. Le nombre de trajectoires est le même pour chaque comparaison.

## Prix de marché

L’échantillon principal comprend 3 377 puts TXO réservés, répartis sur 305 couples date–échéance et 207 séances du 2 janvier au 10 décembre 2026. Le ratio du strike au forward est compris entre 0,93 inclus et 1 exclu. La cible est le milieu de la fourchette de clôture. Les cours du put et du call réservés sont exclus de la calibration et du forward. La comparaison est rétrospective. Les choix de la version 0.6 ont utilisé des résultats de 2026.

Les paramètres de marché sont recalibrés à chaque date dans les deux versions. Les estimations du filtre et les prix sont recalculés. La règle commune de correction du smile reste fixée à 75 % de la correction 0.5 et 25 % du lisseur 0.6. La réestimation séparée de ses deux vecteurs de 106 poids sur 10 454 observations de 2024 et 2025 a reproduit les coefficients à l’identique sur CPU. Les deux branches utilisent les mêmes poids distribués. La graine principale est 7841. Les budgets sont de 512 trajectoires pour le filtre et la calibration, 2 048 pour la surface et 8 192 pour le prix paramétrique.

| Mode | RMSE 0.6 | RMSE 0.7 | Baisse relative | IC simultané à 95 % |
|---|---:|---:|---:|---:|
| Après calibration, avant correction | 6,945257 | 6,944397 | 0,0124 % | [−0,6090 %, 0,6299 %] |
| Après correction commune | 5,960838 | 5,959309 | 0,0257 % | [−0,0387 %, 0,0900 %] |

Le gain est égal à 100 × (1 − RMSE 0.7 / RMSE 0.6). La méthode rééchantillonne les dates par blocs circulaires de cinq séances en maintenant tous les contrats et les deux versions appariés. Les 10 000 répétitions donnent des intervalles simultanés pour les deux modes. Les blocs de 2, 10 et 20 séances ne modifient pas la conclusion. La supériorité sur les prix de marché reste incertaine.

Après correction, la 0.7 place 91,53 % des prix dans la fourchette. Heston–Nandi, Hansen–Tong adapté et la variante 0.7 à une vitesse obtiennent respectivement 5,964964, 5,965281 et 5,961133 points. Les cinq comparaisons de la 0.7 avec ses contrôles ont des intervalles simultanés incluant zéro. Retirer le 17 mars suffit à inverser le classement face aux deux modèles gaussiens.

### Sensibilité aux tirages

| Graine | Gain avant correction | Gain après correction |
|---:|---:|---:|
| 7841 | 0,0124 % | 0,0257 % |
| 1069 | 0,3559 % | −0,0155 % |
| 15217 | 0,1999 % | 0,0355 % |
| 45053 | 1,4029 % | 0,0192 % |
| Moyenne des quatre prix | 0,1117 % | 0,0154 % |

La dernière ligne calcule d’abord la moyenne des quatre prix pour chaque option. Elle réutilise les mêmes observations et consomme quatre fois le budget d’un prix individuel. Les résultats de la date du 11 décembre restent séparés. Sur neuf puts, la RMSE avant correction passe de 2,7712 à 2,6173 et la RMSE corrigée de 2,5213 à 2,5242. Une seule séance ne permet aucune inférence par blocs.

## Éléments de réplication

Le dossier results_v7 contient les contrôles de quadrature, les estimations par scénario et par graine, les prix appariés, les résultats par horizon et les intervalles. Les colonnes raw et common identifient les prix après calibration avant et après correction commune. Les deux témoins gaussiens empruntent exactement le même algorithme, ils sont calculés une fois puis utilisés dans les deux branches. Les commandes CPU et CUDA sont documentées dans README.md.

La compilation des deux plateformes a été vérifiée sur Linux x86-64. Les tests numériques ont utilisé le CPU Linux. L’exécution Windows, le script PowerShell et l’exécution GPU n’ont pas été testés sur cet hôte. Les sorties de 2027 restent réservées aux protocoles antérieurs.
