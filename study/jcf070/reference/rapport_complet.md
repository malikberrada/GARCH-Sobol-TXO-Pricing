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

---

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

---

# Réseaux de Sobol complets et appariement gaussien dans Better-GARCH

## Question et travaux antérieurs

À allocation identique dans chaque strate de stress, faut-il employer la seconde moitié du budget à prolonger le réseau de Sobol ou à inverser les chocs gaussiens des premiers points ? Les deux estimateurs utilisent la même dynamique à deux composantes, la même loi risque-neutre, le même prix conditionnel du dernier mouvement et les mêmes probabilités de stress. Le test porte sur l’intégration à état fixé.

| Travaux | Apport pertinent | Comparaison effectuée ici |
|---|---|---|
| Owen (2008) [1] | L’auteur distingue la réflexion ordinaire d’une réflexion locale dans des cellules du réseau. Le résultat de taux pour le repliement local suppose une régularité de l’intégrande. | La 0.6 inverse globalement les coordonnées gaussiennes, à indicateurs identiques. La 0.7 complète le réseau dans chaque strate. Le protocole ne met pas en œuvre le repliement local d’Owen. |
| Goda (2016) [2] | L’auteur étudie les constructions antithétiques numériques en base arbitraire et leur erreur d’intégration. | L’inversion du signe des chocs après transformation par la fonction quantile conserve les indicateurs de stress. Les résultats sur les réseaux numériques d’ordre supérieur ne donnent pas de garantie pour ce code. |
| Xiao et Wang (2018) [3] | Les auteurs combinent conditionnement et réduction de dimension pour des fonctions financières discontinues. | Les deux versions intègrent le dernier mouvement analytiquement et conditionnent les premiers indicateurs. Cette partie est commune aux deux estimations. |

L’apport étudié est la comparaison appariée dans ce GARCH à mélange, avec mesure directe de la contribution des covariances. La construction de Sobol, la stratification, le conditionnement et les variables antithétiques sont connus. Cette expérience ne démontre ni priorité historique ni amélioration d’un taux asymptotique. Le code 0.7.0 utilise le brouillage matriciel linéaire suivi d’un décalage numérique de SciPy, avec des tailles dyadiques [4].

## Prix conditionnel et allocation

Soient $T$ le nombre de séances et $m=\min(4,T-1)$. Pour chaque motif $b$ de $m$ indicateurs, sa probabilité est $\pi_b=p^{|b|}(1-p)^{m-|b|}$, où $|b|$ compte les jours de stress. Le moteur affecte $n_b$ points à ce motif, avec $\sum_b n_b=N$. La probabilité de construction de 10 % guide les effectifs. La pondération finale conserve la probabilité $p$ du scénario.

Pour un prix donné, $f_b(z,u)$ désigne le prix conditionnel en points après intégration analytique de la dernière innovation. Les variables $z$ contiennent les chocs gaussiens de rendement et de volatilité. Les $u$ tirent les indicateurs restants lorsque $T>5$. La grille native attribue à une ligne de la strate le poids $N\pi_b/n_b$ avant la division par $N$. Ainsi

$$
\widehat P=\sum_b\frac{\pi_b}{n_b}\sum_{i=1}^{n_b}f_b(z_{bi},u_{bi}).
$$

Dans chaque strate de taille paire, la 0.6 évalue $f_b(z,u)$ et $f_b(-z,u)$ sur le premier demi-réseau. L’appariement annule la partie impaire de $f_b$ en $z$. Les termes pairs, notamment ceux qui apparaissent dans les mises à jour quadratiques de la variance, subsistent. Un prix conditionnel convexe et des transitions non linéaires peuvent donner des contributions similaires pour les deux signes. Le gain dépend de la dépendance entre **moyennes de demi-réseaux** et ne se déduit pas de la seule corrélation entre deux trajectoires.

## Identité vérifiable sur chaque prix

À 16 384 trajectoires, chaque $n_b$ est pair. Pour un même brouillage, définissons trois prix agrégés avec les vrais poids $\pi_b$. Chacun utilise $n_b/2$ trajectoires par strate.

- $X$ utilise le premier demi-réseau commun aux deux versions.
- $Y$ utilise la seconde moitié du réseau complet.
- $R$ reprend la première moitié en remplaçant $z$ par $-z$ et en gardant $u$.

Le code vérifie l’égalité des points communs et des indicateurs, puis revalorise les trois grilles séparément. Les deux prix complets satisfont

$$
A=\widehat P_{0.6}=(X+R)/2,\qquad B=\widehat P_{0.7}=(X+Y)/2.
$$

Le développement de leurs variances donne l’identité exacte

$$
\operatorname{Var}(A)-\operatorname{Var}(B)
=\frac{\operatorname{Var}(R)-\operatorname{Var}(Y)}{4}
+\frac{\operatorname{Cov}(X,R)-\operatorname{Cov}(X,Y)}{2}.
$$

La variance du réseau complet est plus faible si et seulement si le membre de droite est positif. Quand $R$ et $Y$ ont la même variance, il suffit que la covariance de $X$ avec $Y$ soit plus faible que celle de $X$ avec $R$. La formule générale reste valable si les variances diffèrent. Elle tient compte de la dépendance des points d’un même réseau et n’exige pas l’indépendance des strates.

Pour $L$ brouillages et une cible numérique fixe $q$, définissons $V_L$ avec le diviseur $L$ et $\bar A,\bar B$ comme les moyennes des deux prix. On a également

$$
\operatorname{MSE}_q(A)-\operatorname{MSE}_q(B)=
V_L(A)-V_L(B)+(\bar A-q)^2-(\bar B-q)^2.
$$

Le calcul se fait d’abord séparément pour chaque prix, puis on moyenne les quantités obtenues. Les différences de niveau des prix entre strikes ne contaminent donc pas les covariances. Les écarts de centrage comprennent le bruit des moyennes et de la référence. Le calcul en précision finie, la troncature des quantiles et la référence simulée interdisent de déduire une absence de biais de cette identité.

## Lecture du premier calcul CPU

Sur les 96 prix principaux à 16 384 trajectoires, les covariances moyennes de $X$ avec $Y$ et $R$ valent respectivement −0,081566 et +0,011151 point carré. Les deux moitiés consécutives compensent donc davantage leurs erreurs sur ce panneau. L’écart de variance de 0,046470 point carré provient pour 0,046358 de la différence de covariances et pour 0,000112 de la différence des variances marginales. L’écart de centrage ajoute 0,000932. L’erreur quadratique moyenne baisse de 0,047402 point carré.

À deux séances, la variance de $R$ est assez faible pour renverser le résultat. À huit séances, la covariance avec $R$ est plus négative que celle avec $Y$. Trois indicateurs de stress restent alors simulés après les quatre indicateurs stratifiés. Ces observations ne permettent pas d’attribuer ce renversement à la seule dimension. Les conclusions à 4 096 et à 16 384 trajectoires diffèrent aussi à huit séances. Les deux budgets sont conservés.

## Validation numérique sur des entrées nouvelles

Le protocole BG070-JCF-1 a été fixé localement avant la première exécution. Les états, les ratios $K/F$, les graines, le comparateur principal et les règles d’agrégation figurent dans protocol.json. L’empreinte permet de contrôler le fichier distribué. Elle ne constitue pas un préenregistrement auprès d’un tiers. L’indépendance concerne les entrées et les brouillages par rapport aux essais de développement connus. Le même code de valorisation et les mêmes paramètres structurels interviennent dans les comparaisons. Une nouvelle exécution avec ces graines est une réplication.

| État | Variance rapide / long terme | Variance lente / long terme | État du risque | Probabilité de stress | Échelle de stress |
|---|---:|---:|---:|---:|---:|
| Faible | 0,68 | 0,84 | −0,18 | 1,6 % | 1,22 |
| Inversé | 0,81 | 1,73 | +0,11 | 5,8 % | 1,68 |
| Pic | 4,35 | 1,18 | +0,47 | 12,7 % | 2,62 |
| Persistant | 1,87 | 2,41 | −0,055 | 7,4 % | 1,98 |

Le forward est fixé à 40 000. Les six ratios $K/F$ valent 0,905, 0,9425, 0,9625, 0,9825, 0,995 et 1,015. Les prix à deux, trois, quatre et cinq séances forment le critère principal. L’extension à huit séances est rapportée séparément. Aucun scénario n’est supprimé. Le tableau historique réutilise les deux séries déjà observées pendant le développement.

- À deux séances, la cible utilise la quadrature de Gauss–Hermite d’ordre 128 contrôlée à l’ordre 96. L’écart maximal observé est de 2,25 × 10⁻⁹ point au plus sur les 24 prix.
- Au-delà, chaque référence stratifiée moyenne huit brouillages de 131 072 trajectoires. La cible principale pondère les deux méthodes à 50 % chacune. Une troisième référence utilise huit autres brouillages de Sobol ordinaire. Les trois ensembles de graines sont disjoints et séparés des 24 graines de test.
- Les colonnes de targets.csv indiquent les deux moyennes, leurs agrégats, les erreurs types des moyennes de référence et le contrôle de quadrature. Sur les 96 prix, la racine de la moyenne des écarts quadratiques entre cibles principale et ordinaire vaut 0,021365 point. La réduction de RMSE passe de 45,59 % à 45,63 % avec la seconde cible.
- Le bootstrap percentile à 95 % rééchantillonne 10 000 fois les 24 panneaux appariés de brouillage en conservant la dépendance entre les prix et les deux méthodes. Il conditionne sur la référence et les scénarios. Seul le gain agrégé de deux à cinq séances à 16 384 trajectoires est principal. Les autres intervalles ne sont pas corrigés pour comparaisons multiples. Le retrait d’une échéance à la fois est un diagnostic exploratoire ajouté après lecture des résultats.

## Temps de calcul

Chaque tour attribue à chacune des quatre méthodes le même délai par échéance. L’ordre tourne sur quatre positions, chacune occupée quatre fois en seize tours. Une première évaluation par méthode et par échéance chauffe le moteur avec des graines distinctes. Chaque lot chronométré tire ensuite une grille fraîche de 4 096 trajectoires et évalue les six strikes pour les quatre états. Les méthodes partagent un préfixe de graines par tour. Le nombre de lots qui tiennent dans le budget peut différer.

Le chronomètre inclut la création de la grille, la transformation des tirages, les appels natifs, la mise à jour de la moyenne et, sous CUDA, les transferts synchrones nécessaires. Le chargement du moteur, les cibles et l’écriture des fichiers sont exclus. Pour chaque méthode, la moyenne retenue utilise uniquement les lots disponibles avant ou à la limite de 250 ms. La première tentative tardive sert à constater le dépassement. Son prix ne participe pas au résultat. Le temps de processus réel dépasse donc le délai utile. Le journal donne les deux durées et le nombre de lots. Aucun prix ne sert à décider de l’arrêt.

Le nombre de lots dépend du matériel et de sa charge. Un lien éventuel entre coût d’une évaluation et prix calculé peut aussi affecter une règle à délai fixe. Le bootstrap par tour reste descriptif et ne capture pas toute la variabilité d’une machine à l’autre. Le premier essai CPU Linux donne un gain de 11,17 % avec un intervalle de −19,48 % à +34,34 %. Cet essai ne suffit pas à établir un avantage à temps égal.

## Références

1. Owen, A. B. (2008). [Local antithetic sampling with scrambled nets](https://doi.org/10.1214/07-AOS548). *The Annals of Statistics*, 36(5), 2319–2343.
2. Goda, T. (2016). [Quasi-Monte Carlo integration using digital nets with antithetics](https://doi.org/10.1016/j.cam.2016.02.048). *Journal of Computational and Applied Mathematics*, 304, 26–42.
3. Xiao, Y. et Wang, X. (2018). [Conditional quasi-Monte Carlo methods and dimension reduction for option pricing and hedging with discontinuous functions](https://doi.org/10.1016/j.cam.2018.05.004). *Journal of Computational and Applied Mathematics*, 343, 289–308.
4. SciPy 1.17.0. [Documentation de scipy.stats.qmc.Sobol](https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.qmc.Sobol.html).
