# Modèles et protocole TXO

## Question et échantillons

L’expérience évalue le prix de puts européens TXO de séance régulière, avec un à cinq jours de bourse prévus jusqu’à l’échéance et un strike compris entre 93 % inclus et 100 % exclus du forward. La cible est le milieu du dernier bid et du dernier ask. L’erreur est exprimée en points d’indice. Une ligne correspond à une date, une série et un strike. La RMSE donne le même poids à chaque ligne. L’écart au spread et le risque de couverture sont des mesures différentes.

| Étape | Dates | Données utilisées |
|---|---|---|
| Estimation historique initiale | 2020–2023 | Rendements de clôture TAIEX, avec plusieurs initialisations de la vraisemblance Heston–Nandi |
| Ajustement des prix et de la forme de la distribution | 2022–2023 | Puts admissibles sur les strikes de calibration |
| Sélection des configurations finalistes | 2024 | RMSE en points sur les strikes de calibration, filtres mis à jour dans l’ordre chronologique |
| Évaluation gelée | 2025 T1 à T4 | Tous les puts admissibles sur les strikes réservés, avec paramètres fixes sur les quatre trimestres |

La partition utilise le SHA-256 de la chaîne ASCII « better-garch-txo-v1|K », où K est le strike entier en base 10. Un résidu nul modulo quatre des quatre premiers octets, lus dans l’ordre big-endian, réserve le strike pour toutes les dates, tous les contrats et les deux sens. Le choix des paramètres utilise uniquement les rendements et les strikes de calibration. Le forward du jour dépend des seuls strikes de calibration. Il en va de même du score quotidien. Les évaluations de 2025 portent sur un transfert simultané dans le temps et vers des strikes exclus.

Les cinq modèles reçoivent la même clôture TAIEX, le même historique de cotations autorisées, le même forward, le même taux et le même calendrier. Heston–Nandi exploite les options pour ajuster ses paramètres fixes. Les filtres Hansen–Tong et Better-GARCH exploitent aussi les surprises de prix passées. Le rendement du jour t est disponible avant la valorisation en clôture des options. Les cotations de t actualisent le risque de la séance suivante, après toutes les évaluations de t. Le test évalue des prix de clôture conditionnels au forward courant.

## Marché et conventions

Pour une série et une date, les parités candidates valent F = K + (Cmid − Pmid)/D. Le calcul utilise jusqu’aux neuf strikes admissibles les plus proches de la clôture de l’indice, à moins de 3,5 % de cette clôture. Il exige au moins trois paires avec des bid et ask positifs et ordonnés. La somme des deux spreads doit rester sous 0,30 % de l’indice. F est la médiane des parités. Les puts cibles ont un spread au plus égal au maximum de deux points et de 35 % du milieu. Ce dernier critère définit la population évaluée. Le manifeste conserve le nombre de carnets éliminés faute de paires pour le forward.

Le taux annuel commun vaut 1 % en capitalisation continue, avec D calculé en ACT/365. La série d’options et le calendrier annuel TWSE donnent la date prévue de livraison et le nombre de séances restantes. La date réalisée de règlement sert de contrôle. Le calendrier prévu évite d’anticiper les fermetures exceptionnelles de juillet et octobre 2024. Les identifiants et les dates de règlement proviennent du calendrier TAIFEX. La suite de l’étude utilise exclusivement les cotations de fin de séance et les prix des options, avec leurs spreads observés.

Les derniers bid et ask quotidiens agrègent les observations de la séance. Leurs horodatages intrajournaliers individuels sont indisponibles. Le fixing TXO est la moyenne de l’indice sur les 30 dernières minutes de l’échéance. Les trois familles de modèles représentent ce fixing par une valeur terminale unique au forward estimé par parité. Cette convention peut affecter davantage les options à une séance. [TAIFEX, spécifications TXO](https://www.taifex.com.tw/enl/eng2/tXO)

## Dynamique sous P et sous Q

Notons h la variance physique du prochain rendement, z une normale standard et R le log-rendement en excès du portage. Sous P,

\[
R=(\lambda-\tfrac12)h+\sqrt h\,z,\qquad
h'=\omega+\beta h+\alpha(z-\gamma\sqrt h)^2.
\]

L’asymétrie de réaction aux baisses de Heston–Nandi figure donc dans toutes les variantes. Les paramètres physiques estimés satisfont à la positivité et à la stationnarité de la variance sous P. L’initialisation utilise sa moyenne inconditionnelle. [Heston et Nandi, 2000](https://doi.org/10.1093/rfs/13.3.585)

Pour Hansen–Tong, la variance conditionnelle sous Q est \(v=\eta h\), avec \(\log\eta=\zeta+f\). Sous Q, \(R=-v/2+\sqrt v\,z^*\), puis le filtre physique est évalué sur ce rendement simulé. Cette mise à jour est algébriquement équivalente au théorème 1, y compris le ratio des variances successives et le levier variable. Le risque de variance évolue selon \(f'=\phi_f f+\sigma_f u\), où u est une normale standard indépendante du choc de rendement. À horizon supérieur à une séance, l’intégration porte sur les chocs futurs de rendement et de risque de variance. [Hansen et Tong, RFS, 2026](https://doi.org/10.1093/rfs/hhaf063)

Dans le filtre observable, le score de la date t remplace u pour la date suivante. L’observation correspond aux log-volatilités implicites de puts de calibration de l’échéance la plus proche. On conserve jusqu’à cinq strikes distincts proches de 97,8 %, 98,4 %, 99,0 %, 99,5 % et 99,9 % du forward. L’écart e est la log-volatilité de marché diminuée de celle du modèle. Si g désigne sa dérivée de modèle par rapport à la log-prime de variance et Ω la matrice d’équicorrélation des erreurs, le score standardisé vaut

\[
s_t=\frac{g^\top\Omega^{-1}e}{\sigma_e\sqrt{g^\top\Omega^{-1}g}}.
\]

La dérivée est évaluée par différence centrée de 0,012, avec les mêmes points de Sobol. Quand les observations de calibration manquent, l’innovation du filtre est fixée à son espérance, zéro. L’étude adapte la calibration au marché TXO et à la perte en prix. L’article original estime son application sur le S&P 500 et utilise une approximation analytique des prix. Ici les valorisations proviennent des équations du modèle par intégration numérique.

## Extension Better-GARCH

Le modèle complet utilise \(\log\eta=\zeta+f+s\). Les deux composantes évoluent selon \(f'=\phi_f f+\sigma_f u\) et \(s'=\phi_s s+\sigma_s u\). Elles réagissent au même choc de risque de volatilité, indépendant du choc de rendement. Les deux persistances permettent à une réévaluation des options de se dissiper à deux vitesses. Dans le filtre sur cotations, la dérivée du score déplace les deux états proportionnellement à leurs charges respectives. L’incertitude sur les prix de risque reste estimée à partir des cotations.

La loi risque-neutre du choc Y est un mélange de normales. Avec probabilité p, le choc brut suit une normale de moyenne −d et d’écart-type a. Dans l’autre composante, il suit une normale standard. Le mélange est recentré et réduit. En notant \(m_j,b_j,w_j\) les moyennes, écarts-types et poids après standardisation,

\[
R=\sqrt v\,Y-\kappa(\sqrt v),\qquad
\kappa(x)=\log\sum_jw_j\exp(x m_j+x^2 b_j^2/2).
\]

Cette correction impose exactement \(E_Q[\exp R\mid\mathcal F_t]=1\) à chaque pas et conserve \(\operatorname{Var}_Q(R)=\eta h\). Les densités conditionnelles sous P et Q sont positives sur la droite réelle. Leur rapport repondère explicitement les scénarios de rendement. Les cotations autorisées déterminent les paramètres du risque de baisse. Cette spécification donne une mesure de valorisation conditionnelle parmi les mesures compatibles avec les rendements observés.

À une séance, le prix est la somme pondérée de deux prix lognormaux avec forwards et variances propres à chaque composante. Cette formule donne un smile dès le dernier pas. Aux autres maturités, le moteur utilise des suites de Sobol brouillées pour les premiers pas et intègre le dernier pas analytiquement. Tous les modèles partagent le même brouillage. Les chemins, les compensateurs et les payoffs sont calculés en double précision. Les prix calculés à plusieurs pas comportent une erreur d’intégration.

## Optimisation et incertitude

L’estimation Heston–Nandi utilise trois départs pour la vraisemblance des rendements. Une recherche compare ensuite sept niveaux de variance et un raffinement de Powell portant sur les cinq paramètres, avec une fonction de perte en prix. Le contrôle Hansen–Tong combine une grille de persistance, de niveau, de volatilité de la prime et d’erreur de mesure avec un raffinement de Powell sur cinq paramètres. Les modèles partagent les mêmes observations, barrières chronologiques et objectif en points. Le nombre de paramètres varie selon la spécification. Les paramètres gelés et les pertes de sélection des finalistes se trouvent dans le fichier frozen.json.

Pour le mélange, 64 formes candidates sont ajustées sur les puts de calibration à une séance. Le niveau de variance auxiliaire de chaque date est ancré sur le put de calibration le plus proche de la monnaie pendant cette identification de forme. Le pricing de 2025 utilise le niveau fourni par le filtre causal. Le modèle complet hérite du noyau Heston–Nandi calibré et de la dynamique de prime du comparateur Hansen–Tong. Les variantes à une vitesse et à innovations gaussiennes isolent les effets des deux modifications.

La recherche de paramètres utilise 64 trajectoires pour les calculs à plusieurs pas. La validation utilise 256 trajectoires de prix et 128 trajectoires pour le score. Le test principal utilise respectivement 2 048 et 256 trajectoires. Le fichier de sensibilité répète le test avec deux autres graines et jusqu’à 32 768 trajectoires. Les simulations se font exclusivement pour l’intégration du prix. Les rendements et les cotations de l’expérience proviennent des Bourses.

Les intervalles à 95 % utilisent 2 000 rééchantillonnages circulaires appariés de blocs de cinq dates de cotation. Toutes les options d’une date restent ensemble. La statistique est 100 × (1 − RMSE de l’extension / RMSE de la référence). L’intervalle est conditionnel aux paramètres sélectionnés, à ce panel et à cette année de test. Le manifeste des empreintes des données, de la sélection et du code de calcul a été créé avant le premier scoring de 2025.
