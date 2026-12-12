# Ce que gagne Better-GARCH

> L’amélioration la mieux étayée concerne la valorisation paramétrique des options TXO courtes. Sur 3 377 puts, la RMSE passe de 7,1234 à 6,9437 points. L’apport propre de la deuxième vitesse reste incertain et la correction par les strikes voisins efface l’avantage face aux références.

## Quatre niveaux d’information et de traitement

Du 2 janvier au 10 décembre 2026, 305 carnets de clôture sur 207 dates offrent des puts à une à cinq séances avec 0,93 ≤ K/F < 1. Chaque contrat-date compte une fois. L’erreur mesure la distance au milieu du dernier bid–ask en points de TAIEX. Les strikes de test sont masqués sur toutes les dates. **La conception a utilisé des résultats de 2026. Cette étude est rétrospective.**

| RMSE | 0.5 | 0.4 | Une vitesse | HN | HT adapté |
|---|---:|---:|---:|---:|---:|
| Filtre + forward | 52,6503 | 52,9341 | 52,5333 | 91,4179 | 57,2165 |
| Recalibration | 6,9437 | 7,1234 | 7,0294 | 13,9907 | 13,2594 |
| Smile commun | 5,9663 | 5,9479 | 5,9684 | 5,9646 | 5,9658 |
| Smile par famille | 5,9673 | 5,9462 | 5,9696 | 5,9631 | 5,9607 |

HN désigne Heston–Nandi et HT une adaptation TXO du modèle de Hansen–Tong. Le filtre utilise les rendements et les cotations visibles antérieures, avec le forward courant. La recalibration ajoute les puts visibles de l’échéance. Les deux corrections de smile utilisent ensuite les strikes voisins, à poids communs ou propres à la famille.

## Gain recalibré de la 0.5 avec deux vitesses

| Référence | Gain de RMSE | IC simultané à 95 % | p ajusté |
|---|---:|---:|---:|
| Heston–Nandi | +50,37 % | [+33,49 %, +62,97 %] | 0,0001 |
| Hansen–Tong adapté | +47,63 % | [+30,24 %, +60,69 %] | 0,0001 |
| Une vitesse | +1,22 % | [−1,00 %, +3,39 %] | 0,6154 |
| Transition unique à état égal | +0,69 % | [−0,33 %, +1,69 %] | 0,3653 |

Le gain vaut 100 × (1 − RMSE du modèle / RMSE du témoin). Les intervalles portent sur 16 comparaisons par blocs de cinq dates. Contre la 0.4, les 2,52 % gagnés en recalibration donnent [−0,13 %, +5,10 %] dans la famille distincte des 12 comparaisons de versions. Le smile commun perd 0,31 % et le smile par famille perd 0,35 % face à la 0.4.

La MAE recalibrée descend à 3,7362 points contre 3,8274 à une vitesse. Les prix tombent dans la fourchette dans 52,77 % et 51,67 % des cas. Avec un poids égal par date, la RMSE s’inverse de peu, à 8,3059 contre 8,3003.

---

# Le résultat tient-il ailleurs ?

Six groupes disjoints couvrent les 9 921 observations. Les mêmes dates sont tirées ensemble pour les six groupes et leur réunion. Le test élargi protège simultanément 28 comparaisons de RMSE recalibrée contre quatre témoins. Cette analyse complémentaire a été définie après examen de la première comparaison.

| Groupe | Cotations | Dates | Deux vit. | Une vit. | HN | HT adapté |
|---|---:|---:|---:|---:|---:|---:|
| Puts à 1 séance | 1 030 | 93 | 5,3246 | 5,3249 | 12,1982 | 12,1991 |
| Puts à 2–5 séances | 2 347 | 162 | 7,5453 | 7,6586 | 14,7085 | 13,6988 |
| Puts plus éloignés | 892 | 180 | 6,8575 | 6,8709 | 20,0198 | 18,8225 |
| Puts de nuit | 1 179 | 151 | 6,3186 | 6,3220 | 8,4903 | 8,4992 |
| Puts à 6–10 séances | 1 378 | 78 | 10,1105 | 10,6724 | 11,8359 | 15,5159 |
| Calls à 1–5 séances | 3 095 | 207 | 15,3067 | 15,7393 | 27,0971 | 25,2170 |
| Ensemble | 9 921 | 221 | 10,6148 | 10,9048 | 18,9670 | 18,2236 |

Les puts éloignés vérifient 0,88 ≤ K/F < 0,93. Les calls réservés vérifient 1 < K/F ≤ 1,07. Leurs prix de modèle découlent de la parité put–call et sont comparés aux cotations directes des calls. Les trajectoires de nuit partent de la dernière clôture régulière et du forward nocturne visible.

## Où la conclusion résiste

Pour l’ensemble des cotations, le gain atteint **44,04 %** [23,14 %, 59,25 %] sur HN et **41,75 %** [18,88 %, 58,18 %] sur HT. Il s’établit à 2,66 % [−0,99 %, 6,18 %] sur une vitesse. Les cotations les plus chères ou les plus dispersées peuvent peser davantage dans la RMSE en points.

À chacune des quatre longueurs de blocs, les bornes restent positives contre HN et HT sur les puts réguliers à une séance et à deux à cinq séances, les puts plus éloignés et les calls. La nuit, seul le gain sur HT satisfait ce critère. À six à dix séances, les deux intervalles couvrent zéro. Sur les calls, la correction commune donne 5,8130 contre 5,7751 pour HN et 5,7190 pour HT.

## Influence des dates

Sur le groupe principal, deux vitesses gagne 179 dates sur 207 contre HN et 173 contre HT. Le gain mensuel est positif sur 12 mois sur 12 face à chacun, décembre étant partiel. Le retrait de n’importe quel mois laisse au moins 44,37 % sur HN et 41,39 % sur HT. Face à une vitesse, le signe est favorable sur 118 dates, mais seulement cinq mois. Le gain minimal après retrait d’un mois est de 0,65 %.

> Ces tests élargissent la couverture sur un seul sous-jacent. La calibration emploie les autres strikes de la même clôture. Les résultats mesurent donc un prix conditionnel à l’information disponible, sans établir de performance de prévision à la séance suivante.

---

# La deuxième vitesse à l’épreuve

## Trois façons de traiter la persistance

| Comparaison recalibrée | Deux vit. | Une vit. | Gain | IC simultané à 95 % |
|---|---:|---:|---:|---:|
| Paramètres hérités | 6,9437 | 7,0294 | +1,22 % | [−1,00 %, +3,39 %] |
| Réglage séparé sur 2025 | 7,0931 | 6,8175 | −4,04 % | [−7,95 %, −0,27 %] |
| Même persistance, 4 graines | 6,7548 | 6,7965 | +0,61 % | [−0,84 %, +2,05 %] |

La première ligne conserve les persistances héritées. Le gain ponctuel de la 0.4 était de 0,66 % [−1,01 %, +2,28 %]. L’intervalle ponctuel comparable en 0.5 devient [−0,08 %, +2,85 %]. La table emploie une correction simultanée dans chaque expérience, respectivement 16, 8 et 20 comparaisons.

La seconde ligne donne aux deux architectures les mêmes huit persistances candidates, deux masques et deux graines de développement sur les puts à deux à cinq séances de 2025. La perte de sélection pondère à 75 % la RMSE globale et à 25 % la pire cellule. Une vitesse choisit 0,975. Deux vitesses choisit 0,915 en pondérant les composantes 0,68 et 0,995. **Le classement s’inverse avec ce réglage.**

La troisième ligne, exploratoire, fixe 0,975 aux deux architectures après examen de la seconde ligne. À paramètres partagés, deux vitesses gagne sur chacune des quatre graines à haute précision. La RMSE est calculée sur la moyenne des quatre prix par contrat. Cette variante reste séparée du test principal.

## Contribution de la transition à état initial identique

Le témoin C agrège les composantes au départ et utilise une seule récurrence. T conserve les deux. On recalcule les quatre prix possibles en croisant la transition (première lettre) et les paramètres de risque ajustés sur les strikes visibles (seconde lettre). Pour les sommes d’erreurs quadratiques S, la contribution de la transition au gain de RMSE se mesure en points de pourcentage.

$$
G_{dyn} = 50\,\frac{(S_{CC}-S_{TC})+(S_{CT}-S_{TT})}{S_{CC}+\sqrt{S_{CC}S_{TT}}}
$$

L’autre contribution échange TC et CT. Leur somme donne le gain total sur C. La moyenne des deux ordres partage l’interaction. Cette décomposition comptable dépend du témoin retenu.

| Horizon | Transition | Recalibration | Total |
|---|---:|---:|---:|
| 1 séance | 0,000 | 0,000 | 0,000 |
| 2 séances | −0,222 | +0,370 | +0,147 |
| 3–5 séances | +0,327 | +1,036 | +1,363 |
| 1–5 séances | +0,073 | +0,614 | +0,686 |

Sur une à cinq séances, l’intervalle simultané de la transition est [−2,236, +2,381] points et celui de la recalibration [−1,127, +2,354]. Les écarts de somme dans la table viennent des arrondis. Les prix croisés figurent dans `mechanism/swaps.csv.gz`.

---

# Ce que deux vitesses peuvent changer

On note x₁ et x₂ les variances rapide et lente, de poids 1 − w et w. Elles partent de la même moyenne historique. Le choc de rendement z est commun. Pour la variance agrégée h et le rendement excédentaire R, on pose

$$
h=\sum_j w_j x_j,\quad z=\frac{R-(\lambda-1/2)h}{\sqrt{h}},\quad \rho=\beta+\alpha\gamma^2,\quad q_j=\frac{1-\rho_j}{1-\rho}.
$$

La récurrence garde le levier de Heston–Nandi. La positivité résulte de q positif, de coefficients ω et α positifs et du coefficient non négatif de chaque variance passée.

$$
x'_j=q_j\omega+[1-q_j(1-\beta)]x_j+q_j\alpha(z-\gamma\sqrt{x_j})^2 .
$$

Sous P, si z est conditionnellement centré et réduit, l’espérance de l’écart de chaque composante à (ω + α)/(1 − ρ) est multipliée par sa propre persistance. Pour une perturbation égale des deux niveaux, la réponse à deux pas dépasse celle de la persistance moyenne de w(1 − w)(ρ₂ − ρ₁)². Cette identité de moments ne démontre aucune hiérarchie de prix ni l’ergodicité stricte.

## Proposition 1 · Écart exact de transition

Le témoin C démarre à h et applique la récurrence avec le coefficient moyen q. En développant les carrés, les termes constants et quadratiques en z s’annulent entre les modèles. Il reste

$$
h'_T-h'_C=-(1-\rho)A-2\alpha\gamma z B,
$$

$$
A=\sum_j w_jq_j(x_j-h),\qquad B=\sum_j w_jq_j(\sqrt{x_j}-\sqrt{h}).
$$

À même loi de risque, même h et même forward, **les prix à une séance sont identiques**. Si x₁ = x₂, alors A = B = 0. Les variances agrégées sont égales après le premier rendement pour toute trajectoire. Les prix à deux séances coïncident également à paramètres de risque communs. Des composantes initiales différentes rétablissent la sensibilité dès deux séances.

## Proposition 2 · Une borne indépendante du strike

Soit κ le logarithme de la fonction génératrice des moments du choc standardisé sous Q. Conditionnellement au premier rendement R et au prochain multiplicateur de risque η′, posons a = √(η′h′T), b = √(η′h′C). Le prix normalisé par le forward actualisé vérifie, pour toute échéance à deux séances,

$$
|P_T-P_C| \leq \frac{1}{2} E^Q\!\left[e^R |a-b|\sup_{u\in [a\wedge b,a\vee b]}\sqrt{\kappa''(u)}\right].
$$

En effet, la dérivée du multiplicateur exp(uY − κ(u)) vaut ce multiplicateur fois Y − κ′(u). Sous la loi inclinée, cette différence est centrée et de variance κ″(u). Sa moyenne sur l’événement d’exercice est bornée en valeur absolue par la moitié de son écart-type, par Cauchy–Schwarz appliqué à l’indicatrice centrée. L’intégration entre a et b puis l’espérance donnent l’inégalité pour le mélange gaussien à moments finis.

---

# Du rendement historique au prix

## Une loi de valorisation explicite

Sous Q, X suit une normale standard avec probabilité 1 − p et une normale de moyenne −d et d’écart-type s avec probabilité p. Le mélange est centré et réduit. Pour le forward normalisé, la variation logarithmique et son multiplicateur de risque sont

$$
Y=\frac{X+pd}{\sqrt{1-p+ps^2+p(1-p)d^2}},\quad \eta=e^{L+f},\quad R=\sqrt{\eta h}\,Y-\kappa(\sqrt{\eta h}).
$$

La compensation donne exactement E sous Q de exp(R) égal à un, conditionnellement à l’état. La somme de deux espérances lognormales donne le prix terminal à une séance. Les deux composantes du mélange créent une asymétrie même à cet horizon. La dynamique physique reste sensible au signe du choc par γ.

Le filtre historique de la prime utilise le score issu des options visibles des séances antérieures. Dans les projections, f′ = 0,90 f + 0,15 U avec U normal standard indépendant du choc du rendement. La variance peut donc évoluer à rendement donné. Le filtre historique à deux vitesses ancre le niveau sur une vitesse et conserve la moitié de la séparation relative entre composantes. L’expérience recalibrée part des états physiques propres.

## Quel changement de mesure est établi ?

Si, à état fixé, le rendement sous P est gaussien de moyenne (λ − 1/2)h et de variance h, un rapport conditionnel de densités compatible avec la loi de rendement choisie est

$$
\ell(r)=\frac{g_Y((r+\kappa(\sqrt{\eta h}))/\sqrt{\eta h})}{\sqrt{\eta h}}\;\frac{\sqrt{h}}{\varphi((r-(\lambda-1/2)h)/\sqrt{h})}.
$$

Ici g est la densité du mélange standardisé et φ la densité normale standard. Les deux sont strictement positives pour les paramètres retenus. L’intégrale du rapport sous P vaut un. Avec une loi commune du choc auxiliaire sous les deux mesures, ce rapport donne une construction conditionnelle possible sur un horizon fini à paramètres fixes.

La calibration par échéance ne détermine ni une prime unique à partir des rendements ni un noyau intertemporel commun à toutes les tranches. Les corrections du smile contraignent les prix par strike sur chaque échéance. La cohérence calendaire globale demanderait une vérification distincte.

## Vérification numérique de la borne

Pour les deux composantes de moyennes m et d’écarts-types σ après normalisation, la variance inclinée est majorée par max σ² augmenté du quart du carré de l’écart des moyennes inclinées m + uσ². Le maximum de cet écart absolu se trouve à une extrémité de l’intervalle.

Sur 84 carnets à deux séances et deux jeux de paramètres par carnet, l’écart maximal entre les prix aux strikes étudiés a une médiane de **0,456 point**, contre 3,418 pour le majorant numérique. Le passage de 48 à 80 nœuds de Gauss–Hermite déplace le majorant d’au plus 0,088 point. Le majorant calculé par quadrature reste une approximation. Le résidu absolu de l’identité de transition reste inférieur à 8,1 × 10⁻¹⁸.

---

# Où se situe la contribution ?

## Ce qui existe déjà dans la littérature

**Heston et Nandi (2000)** font dépendre la variance de la surprise du rendement et de son signe. La distinction entre les deux vitesses se superpose à ce levier. Le pricing gaussien à une séance reste conditionnellement lognormal. [A Closed-Form GARCH Option Valuation Model](https://doi.org/10.1093/rfs/13.3.585)

**Christoffersen, Jacobs, Ornthanalai et Wang (2008)** proposent une construction affine à composantes longue et courte, dont la longue peut être pleinement persistante. Ici, deux récurrences positives de persistance strictement inférieure à un reçoivent le même rendement standardisé. Leur espérance de long terme est commune. [Option Valuation with Long-Run and Short-Run Volatility Components](https://doi.org/10.1016/j.jfineco.2007.12.003)

**Rombouts et Stentoft (2015)** emploient des mélanges normaux hétéroscédastiques asymétriques en valorisation. Notre mélange est spécifié sous Q, centré et réduit avant la compensation de martingale. La présence d’un mélange ou d’une queue asymétrique a donc des antécédents directs. [Option Pricing with Asymmetric Heteroskedastic Normal Mixture Models](https://doi.org/10.1016/j.ijforecast.2014.09.002)

**Hansen et Tong (2026)** introduisent une aversion au risque de volatilité variable dans un noyau de valorisation. Leur théorème 1 relie le ratio de variance au coefficient ξ via η = (1 − 2αξ)⁻¹. La version HT ici utilise une dynamique gaussienne avec prime filtrée et estimation adaptée aux TXO. L’échantillon et le critère diffèrent de ceux de leur étude sur le S&P 500. [Article, RFS 39, 875–924](https://doi.org/10.1093/rfs/hhaf063) · [Texte des auteurs](https://arxiv.org/abs/2204.06943)

**Ballestra, D’Innocenzo et Tezza (2026)** introduisent GARCH2F, avec deux composantes, des facteurs indépendants et une fonction caractéristique quasi fermée. Ici, le second choc indépendant porte sur la prime simulée, tandis que les deux composantes physiques partagent le choc de rendement. [A GARCH Model with Two Volatility Components and Two Driving Factors](https://doi.org/10.1016/j.jempfin.2025.101671)

## Ce que l’étude permet de défendre

La contribution précise à examiner est le rapprochement entre le témoin à même état initial, l’identité de transition, la borne à deux séances et une évaluation numérique qui sépare la transition de la recalibration. Cette combinaison explique une difficulté empirique concrète. À une séance, une expérience bien appariée ne peut révéler aucun avantage de la transition future.

La stratification et le conditionnement ont également des antécédents en calcul d’options, notamment [Glasserman, Heidelberger et Shahabuddin (1999)](https://doi.org/10.1111/1467-9965.00065). L’implémentation proposée réutilise les trajectoires en faisant varier les probabilités exactes des configurations de stress pendant la calibration.

> La nouveauté bibliographique de cet assemblage reste à évaluer par les pairs. GARCH2F et le modèle de 2008 sont des références théoriques dans cette étude. Aucune comparaison numérique directe avec eux n’a été effectuée.

---

# Précision numérique et coût

## Stratifier les événements rares

Pour T séances, le moteur intègre le dernier mouvement analytiquement. Il énumère les configurations de stress des m = min(4, T − 1) mouvements précédents à partir du début du chemin. Pour T ≤ 5, tous les indicateurs simulés sont traités de cette façon. Pour chaque configuration b, des points de Sobol brouillés avec appariement antithétique sont réutilisés pendant l’ajustement.

$$
\widehat{P}=\sum_{b\in\{0,1\}^m} p^{|b|}(1-p)^{m-|b|}\frac{1}{n_b}\sum_{i=1}^{n_b} V_{bi}.
$$

Les effectifs dyadiques reposent sur une probabilité de construction de 10 %. Les poids utilisent p effectif à chaque évaluation. Les configurations rares restent représentées lorsque p varie. Le gain empirique dépend du scénario. Le contrôle de masse des poids donne un écart maximal de 4,45 × 10⁻¹⁶.

## Convergence sur 36 prix simulés

Deux régimes, trois horizons (2, 3, 5 séances), six strikes et douze graines par budget. Les RMSE sont exprimées en points sur un forward de 40 000. La référence est la moyenne stratifiée de huit autres graines de 131 072 chemins. Son erreur-type quadratique moyenne est estimée à 0,0068 point. L’écart avec la référence ordinaire de même budget est de 0,0294 point.

| Chemins | RMSE initiale | Stratifiée | Écart-type¹ | CPU p50 | CPU p90 |
|---|---:|---:|---:|---:|---:|
| 256 | 10,2374 | 5,9049 | 6,0049 | 0,177 ms | 0,213 ms |
| 1 024 | 3,0373 | 2,5914 | 2,5289 | 0,695 ms | 0,828 ms |
| 4 096 | 1,0606 | 0,8402 | 0,8481 | 2,826 ms | 3,450 ms |
| 16 384 | 0,3614 | 0,2319 | 0,2293 | 11,606 ms | 13,779 ms |

¹ Racine de la moyenne des variances inter-graines de la règle stratifiée. Les temps mesurent un calcul de six strikes, à chaud, sur 72 cas par budget et cinq appels par cas. À 16 384 chemins, l’erreur numérique diminue de 35,85 %. Le contrôle de prix à deux séances face à une quadrature indépendante donne un écart maximal de 3,81 × 10⁻⁸ par unité de forward sur les cas de contrôle.

## Stabilité sur les prix de marché

Avec 8 192 chemins et quatre graines, la RMSE de deux vitesses varie de 6,8983 à 7,0141. Elle gagne quatre fois face à une vitesse, et trois fois à 2 048 chemins. Elle gagne huit fois sur huit face aux deux références. La moyenne des quatre prix à haute précision donne 6,8942 contre 6,9710 à une vitesse. La réplication des graines mesure la sensibilité numérique sur les mêmes cotations.

Le test complet des sept modèles et quatre modes prend 137,6 s puis 129,6 s avec sept processus sur AMD EPYC 9V74. Les journaux 0.4 donnent 97 et 99 s sur RTX 3090 contre 651 s sur CPU à un processus à haute précision. Au budget réduit, on observe 90 et 102 s contre 182 s. Hôtes, charges et versions diffèrent. Le temps GPU 0.5 reste à mesurer avec `hardware --backend both`.

---

# Validation et décision prospective

## Construction de la version 0.5

Le nouveau réglage intervient sur la dispersion relative s du stress dans la calibration locale et son guide de smile. Les six valeurs candidates vont de 0,75 à 4,50. Pour chaque famille, deux groupes d’échéances et deux régimes, la recherche combine deux masques de développement et deux graines sur 2025. Elle retient **s = 1,50 partout**. La perte combine le ratio global de RMSE à la référence s = 1 (70 %), le pire semestre (30 %) et une pénalité de 0,0025 si s varie entre régimes.

L’ablation qui conserve s = 1 avec la nouvelle stratification donne 6,9375 points, soit 2,61 % [0,53 %, 4,65 %] de mieux que la 0.4, avec une MAE de 3,8943. La contribution de s = 1,50 par rapport à cette ablation vaut −0,09 % [−1,80 %, 1,59 %] en RMSE. La stratification explique l’essentiel du progrès observé. Le réglage choisi sur 2025 est conservé pour la confirmation.

## Protéger les observations et l’inférence

Le quart des strikes environ est réservé par hachage permanent, calls compris. Le forward provient d’au moins trois paires visibles, par médiane des neuf admissibles les plus proches du spot. Les filtres de fourchette, le financement de 1 % et les dates sont communs. Les derniers bid et ask peuvent être asynchrones. Les projections modifiées de [TAIFEX](https://data.gov.tw/en/datasets/11320) et [TWSE](https://data.gov.tw/en/datasets/11755) relèvent de la [licence publique taïwanaise 1.0](https://data.gov.tw/en/license). L’attribution et les empreintes figurent dans l’archive.

Les erreurs quadratiques sont additionnées par date. Chaque tirage circulaire conserve tous les contrats d’une date et les mêmes blocs pour les modèles appariés. Les 10 000 réplications déterminent le quantile à 95 % du maximum absolu des écarts centrés et standardisés des logarithmes de ratios de RMSE. Les intervalles sont retranscrits en gains. Le bloc principal contient cinq dates. Les sensibilités en contiennent 2, 10 et 20. Chaque famille est corrigée séparément. L’inférence reste conditionnelle aux choix et aux données déjà consultées.

## Du 1er janvier au 30 juin 2027

Le fichier `prospective_lock.json` fixe le modèle principal, la graine 7841, les sources, les règles, les empreintes et les comparaisons. Le 11–31 décembre 2026 sert au filtre, sans notation. Un essai de nuit du 11 décembre a donné deux paires admissibles au mieux, sous le minimum de trois. Aucune perte de marché n’en est tirée. Les poids de smile de décembre restent fixes.

Le programme de confirmation attend le 1er juillet 2027 à Taipei. La deuxième vitesse devra dépasser une vitesse et la transition agrégée en recalibration, avec les deux bornes simultanées strictement positives aux quatre tailles de blocs. Généraliser aux quatre modes requiert le même résultat contre HN et HT dans chaque mode. Le gel local ne fournit aucun horodatage indépendant.

> À variabilité inchangée, l’approximation normale à 80 % de puissance donne un gain détectable d’environ 3,70 % contre une vitesse sur 120 dates. L’ordre de grandeur pour 1 % est de 1 690 dates. Il convient de publier le résultat du semestre, y compris s’il reste indécis, et de définir tout test ultérieur séparément.

