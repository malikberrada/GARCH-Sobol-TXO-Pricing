# Better-GARCH 0.7.0 | Complément numérique

Protocole BG070-JCF-1 sur C++ CPU x86_64, Python 3.12.16. Les erreurs portent sur l’intégration de prix synthétiques, en points d’indice. Le forward vaut 40 000.

Sur les 96 prix de deux à cinq séances, le réseau complet réduit la RMSE de 45,59 % à 16 384 trajectoires. Les résultats varient selon l’échéance. Au même budget de temps, le gain observé est de +11,17 %. L’intervalle inclut zéro.

## Réduction de la RMSE numérique à 16 384 trajectoires

| Échéance | Série initiale | Série supplémentaire |
|---|---:|---:|
| 2 séances | +35,23 % | −15,61 % |
| 3 séances | +43,50 % | +51,15 % |
| 5 séances | +45,40 % | +51,92 % |
| **Ensemble** | **+45,38 %** | **+51,86 %** |

À trois et cinq séances, le réseau complet réduit la RMSE dans les deux séries. À deux séances, le signe du gain varie. Les deux séries ont servi au développement.

Chaque ligne par échéance agrège 2 états × 6 strikes × 12 brouillages. La ligne d’ensemble utilise les 432 erreurs de chaque série. Le gain vaut 100 × (1 − RMSE de la 0.7 / RMSE de la 0.6). La référence historique est simulée.

## Validation sur de nouveaux états

Les 96 prix principaux combinent quatre états, six strikes et quatre échéances. Les 24 prix à huit séances forment une extension distincte. Chaque brouillage porte sur tout le panneau. Les quatre méthodes partagent les mêmes graines de test.

### 16 384 trajectoires par prix

| Séances | RMSE 0.6 | RMSE 0.7 | Gain | IC 95 % conditionnel | Gain, réf. Sobol |
|---|---:|---:|---:|---:|---:|
| 2 | 0,010976 | 0,012957 | −18,04 % | [−74,39 % à +12,51 %] | −19,21 % |
| 3 | 0,032788 | 0,020239 | +38,27 % | [+15,05 % à +53,79 %] | +31,79 % |
| 4 | 0,073447 | 0,062429 | +15,00 % | [−2,91 % à +30,05 %] | +12,33 % |
| 5 | 0,512598 | 0,274344 | +46,48 % | [+35,44 % à +56,71 %] | +46,74 % |
| **2 à 5** | 0,259493 | 0,141191 | +45,59 % | [+34,89 % à +55,29 %] | +45,63 % |
| 8 (extension) | 1,444228 | 1,754086 | −21,45 % | [−48,70 % à +0,84 %] | −21,13 % |

Le gain principal atteint +45,59 %. La borne basse est positive. Ce critère s’applique uniquement au panneau et à la référence fixés. Les autres intervalles sont descriptifs.

Dans ce diagnostic exploratoire, les prix à cinq séances représentent 98,88 % de la baisse de l’erreur quadratique moyenne (MSE). En les retirant, la réduction de RMSE atteint +17,60 %. Le résultat agrégé ne décrit donc pas chaque échéance.

### 4 096 trajectoires par prix

| Séances | RMSE 0.6 | RMSE 0.7 | Gain | IC 95 % conditionnel | Gain, réf. Sobol |
|---|---:|---:|---:|---:|---:|
| 2 | 0,051121 | 0,052834 | −3,35 % | [−70,78 % à +58,16 %] | −4,41 % |
| 3 | 0,130400 | 0,109611 | +15,94 % | [−12,45 % à +38,41 %] | +16,39 % |
| 4 | 0,393393 | 0,246622 | +37,31 % | [+22,55 % à +50,15 %] | +36,94 % |
| 5 | 1,597194 | 1,407309 | +11,89 % | [−27,62 % à +38,65 %] | +12,03 % |
| **2 à 5** | 0,825440 | 0,716963 | +13,14 % | [−23,57 % à +38,29 %] | +13,26 % |
| 8 (extension) | 6,502772 | 3,510785 | +46,01 % | [+36,02 % à +54,06 %] | +46,09 % |

La cible principale utilise une quadrature à deux séances et la moyenne de deux références stratifiées à plus long terme. La dernière colonne remplace la cible par une troisième référence, obtenue par Sobol ordinaire. Les intervalles utilisent 10 000 rééchantillonnages appariés des 24 brouillages. Ils laissent la référence et les états fixes.

## Origine de la différence de variance

Pour chaque prix, X désigne la première moitié partagée, Y la seconde moitié du réseau complet et R le reflet gaussien de X. Les variances et covariances se calculent entre brouillages, puis se moyennent sur les prix. Les écarts sont orientés 0.6 moins 0.7, en points carrés.

| Séances | Part marginale | Part des covariances | Écart de variance | Écart de centrage | Écart de MSE |
|---|---:|---:|---:|---:|---:|
| 2 à 5 | 0,000111877 | 0,046358319 | 0,046470196 | 0,000931572 | 0,047401768 |
| 2 | -0,000095406 | 0,000067732 | -0,000027673 | -0,000019720 | -0,000047393 |
| 3 | -0,000053074 | 0,000649084 | 0,000596010 | 0,000069421 | 0,000665431 |
| 4 | -0,000456738 | 0,001599204 | 0,001142466 | 0,000354664 | 0,001497130 |
| 5 | 0,001052728 | 0,183117255 | 0,184169983 | 0,003321923 | 0,187491906 |
| 8 | 0,248077622 | -1,004854302 | -0,756776680 | -0,234246423 | -0,991023102 |

Sur les échéances principales, la covariance moyenne de X avec R vaut 0,01115070 et celle de X avec Y vaut -0,08156594. L’écart de centrage mesure les écarts quadratiques des moyennes empiriques à la cible. Il ne permet pas de conclure à un biais de l’estimateur. La note méthodologique détaille les identités.

## Comparaison à temps égal

Budget prévu au protocole de 250 ms par méthode, par échéance et par tour. Chaque prix est la moyenne des estimations terminées avant la limite. Un lot réunit les 24 prix d’une échéance et 4 096 trajectoires par prix. Les IC descriptifs rééchantillonnent les 16 tours appariés.

| Séances | RMSE 0.6 | RMSE 0.7 | Gain | IC 95 % conditionnel | Gain, réf. Sobol |
|---|---:|---:|---:|---:|---:|
| 2 | 0,011542 | 0,007732 | +33,01 % | [+10,25 % à +51,87 %] | +34,47 % |
| 3 | 0,030498 | 0,024382 | +20,05 % | [−22,94 % à +45,53 %] | +16,23 % |
| 4 | 0,122502 | 0,060694 | +50,45 % | [+30,95 % à +63,36 %] | +46,25 % |
| 5 | 0,355013 | 0,328317 | +7,52 % | [−30,16 % à +33,59 %] | +7,89 % |
| **2 à 5** | 0,188484 | 0,167429 | +11,17 % | [−19,48 % à +34,34 %] | +11,42 % |
| 8 (extension) | 2,041539 | 1,258001 | +38,38 % | [+16,74 % à +52,56 %] | +38,46 % |

| Séances | Lots médians 0.6 | Lots médians 0.7 | Temps utile médian 0.6 (ms) | Temps utile médian 0.7 (ms) |
|---|---:|---:|---:|---:|
| 2 | 22,0 | 22,5 | 246,08 | 245,48 |
| 3 | 18,0 | 18,0 | 245,11 | 245,04 |
| 4 | 15,5 | 15,0 | 246,02 | 245,11 |
| 5 | 12,0 | 12,0 | 236,68 | 240,73 |
| 8 | 8,0 | 8,0 | 239,91 | 232,50 |

Le temps utile est celui du dernier lot accepté. Le premier lot tardif est écarté. Les performances dépendent de la machine et de sa charge. Les lots utilisent des graines réservées à cette expérience. Les résultats à temps égal ne constituent pas un test de vitesse GPU/CPU.

## Portée

Les scénarios supplémentaires sont synthétiques et ont été fixés localement avant le calcul. Le protocole ne dispose pas d’horodatage externe. Aucune donnée de marché future n’entre dans ces expériences. Le test de marché 2026 reste rétrospectif. La comparaison corrigée sur 3 377 puts donnait +0,0257 % avec un intervalle simultané de [−0,0387 %, +0,0900 %].

SHA-256 du protocole de373c1d379aef3aeb0f544e59ac3ca1d769b33974701d82135ad565a82bf3e9
