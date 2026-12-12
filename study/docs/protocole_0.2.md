# Optimisation de Better-GARCH à une vitesse

## Ce que mesure le test

L’observation est le dernier bid et le dernier ask d’un put TXO en séance régulière. La cible est leur moyenne. Toutes les erreurs sont en points de TAIEX. L’objectif de sélection est l’erreur quadratique en prix, sans pondération par le vega ou le spread. La RMSE, la MAE, le biais signé, l’erreur absolue médiane et le pourcentage de prix compris dans le spread sont calculés sur exactement les mêmes lignes pour tous les modèles.

Les puts ont un strike K entre 93 % inclus et 100 % exclus du forward F et entre une et cinq séances prévues jusqu’à l’échéance. Il faut un bid positif, un ask supérieur ou égal au bid et une fourchette au plus égale au maximum de deux points et de 35 % du milieu. Le filtre de spread de la cible définit la population de test. Les modèles ignorent les deux prix de la cible.

Le forward de chaque carnet est la médiane de K + (Cmid − Pmid) / D parmi les neuf paires admises les plus proches du spot, avec au moins trois paires et des strikes à moins de 3,5 % du spot. La somme des spreads de chaque paire doit rester sous 0,3 % du spot. D utilise un taux conventionnel commun de 1 % en ACT/365. Le calendrier TWSE détermine les séances prévues et les codes TAIFEX déterminent les dates nominales de livraison. Les dernières cotations quotidiennes peuvent être asynchrones. Les échéances TXO sont réglées sur la moyenne des trente dernières minutes de l’indice. Nos modèles représentent cette moyenne par une variable terminale unique au forward estimé par parité. [Spécification du TXO](https://www.taifex.com.tw/enl/eng2/tXO)

## Partition chronologique et exclusion des strikes

| Étape | Observations et utilisation |
|---|---|
| Point de départ historique | Coefficients physiques et paramètres de la version 0.1 calibrés sur les observations autorisées jusqu’en 2024. Les rendements TAIEX commencent en 2020. |
| Recherche dynamique | Perte sur des puts visibles de 2022 à 2024. Sélection des finalistes sur des strikes masqués en 2025. Les réglages de stress et de mise à jour près de la monnaie sont aussi évalués en 2025. |
| Calibration des corrections de smile | Sur deux masques artificiels distincts en 2024–2025, ajustement de 57 règles pour chaque famille et deux tranches d’échéance. |
| Sélection de la règle et du nombre de paramètres locaux | Troisième masque artificiel en 2025. Les trois masques utilisent uniquement des strikes autorisés. |
| Test final | Janvier à novembre 2026. Les 125 strikes de test sont exclus du calcul des forwards, de toutes les innovations du filtre et de toute calibration de forme à toutes les dates. |

Le hash de la chaîne ASCII « better-garch-txo-v1|K » détermine le groupe permanent, où K est le strike entier en base dix. Les quatre premiers octets du SHA-256 lus en big-endian donnent un strike réservé si le résidu modulo quatre vaut zéro. Le second hash « BG2-development|K » détermine les masques artificiels parmi les seuls strikes autorisés. Un strike et son call associé suivent toujours le même sort. Les données de marché sont préparées en amont. L’optimisation charge uniquement les observations antérieures à 2026 et exclut physiquement les strikes permanents du jeu de développement.

Le test de 2025 de la version précédente était connu avant cette optimisation. Les nouveaux résultats confirmatoires portent sur 2026. Les pertes des masques artificiels décrivent la mise au point. Quelques strikes de ces masques étaient accessibles à la calibration initiale de la version 0.1. Le modèle est gelé localement avant le calcul des erreurs de 2026. Les fichiers design.json et pretest.json contiennent les empreintes des paramètres, des sources et du programme au moment du gel. La commande ajoute désormais un raccourci pour le contrôle numérique préspécifié. L’archive conserve la version de cette interface au gel.

## Un modèle à une vitesse sous Q

Le noyau physique est Heston–Nandi. Pour un rendement excédentaire R et une innovation normale z,

~~~~text
R = (λ − 1/2) h + √h z
h_suivant = ω + β h + α (z − γ √h)²
~~~~

Le levier γ autorise une réaction asymétrique de la variance. Sous Q, Hansen–Tong relie la variance de rendement à la variance physique par v = h exp(L + f). Le niveau de long terme L est constant et f a une unique persistance φ. Dans la simulation, f_suivant = φ f + σ u avec une innovation indépendante du bruit de rendement. Le cas Heston–Nandi utilise un ratio de variance unité. Dans le filtre de clôture, la surprise des log-volatilités implicites visibles jusqu’à cinq strikes de l’échéance la plus proche donne le score de la séance suivante. Le code chiffre les dérivées avec les mêmes tirages de Sobol. La référence Hansen–Tong est adaptée aux observations de puts TXO et à la perte en points. L’étude publiée porte sur le S&P 500. [Heston et Nandi](https://doi.org/10.1093/rfs/13.3.585) · [Hansen et Tong](https://doi.org/10.1093/rfs/hhaf063)

Better-GARCH remplace l’innovation de rendement gaussienne sous Q par un mélange. Le choc brut suit une normale standard en régime ordinaire et une normale de moyenne −d et d’écart-type a avec probabilité p. Le moteur centre et réduit le choc Y et calcule R = √v Y − log E[exp(√v Y)]. Ce compensateur maintient le forward sous Q. À une séance, la somme de deux prix lognormaux donne un smile. Aux échéances plus longues, le moteur intègre le dernier pas analytiquement et simule les premiers pas par Sobol brouillé. Le prix détermine le poids des baisses sous Q. Les seuls rendements sous P laissent ce choix ouvert.

Le réglage structurel sélectionné garde φ = 0,90 et σ = 0,15. Il déplace p de 4 % à 3,5 % et d de 3,0 à 4,5. Le paramètre a vaut 1. Les amplitudes sont celles du choc brut avant centrage et réduction. Les paramètres de persistance et de bruit de la seconde composante sont exactement nuls dans chaque configuration évaluée. Le filtre explorait aussi les nouvelles de variance physique, le rendement signé et la révision du niveau par les options près de la monnaie. La validation a retenu le score causal initial. Les niveaux, paramètres du noyau et finalistes de chaque comparateur figurent dans frozen_v2.json.

## Trois ensembles d’observations au moment de valoriser

| Colonne du fichier de prix | Données et méthode |
|---|---|
| prior | Clôture et forward courants. L’état de variance sous Q utilise les rendements disponibles à la clôture. Les surprises d’options utilisées pour l’état s’arrêtent la veille. |
| local | Même historique, plus les cotations courantes sur les puts OTM visibles de la série. Calibration en prix d’un niveau de variance et de dials de forme. Les primes sont les espérances du modèle paramétrique. |
| smile | Même carnet courant. Le modèle paramétrique conditionné fournit une courbe initiale. Les cotations visibles, y compris des strikes de part et d’autre du forward, corrigent la courbe avant une projection convexe dans la dimension strike. |

La calibration locale minimise la somme des carrés des écarts à un maximum de 19 milieux OTM visibles répartis sur les strikes. La recherche scalaire ajuste le niveau initial de variance Heston–Nandi ou le niveau courant de prime de risque chez Hansen–Tong et Better-GARCH. Si le carnet compte au moins cinq puts de calibration, le réglage intermédiaire explore trois valeurs du levier ou du déplacement de stress. Le réglage flexible explore neuf couples de leviers et de coefficients de réaction α chez les modèles gaussiens, ou de déplacements et de probabilités de stress chez les mélanges. À une séance, les témoins gaussiens restent lognormaux pour tout réglage. Toutes les familles disposent des mêmes observations, de la même perte et du même budget maximal de formes. Le nombre de paramètres utilisables à une séance dépend de leur dynamique. La calibration locale est renouvelée par série, à paramètres de filtre historiques gelés.

La correction exploite les puts visibles dont K/F est compris entre 0,87 et 1,052 et qui satisfont aux filtres de liquidité. Un call visible peut fournir un point supérieur au forward par parité si le put correspondant est indisponible ou trop écarté. Pour chaque modèle, la courbe paramétrique souple fournit un a priori indépendant du strike demandé. On interpole l’écart aux observations en prix, en log-prix, en volatilité totale ou en log-volatilité totale. La correction peut être linéaire, cubique naturelle, une combinaison de ces deux interpolations, ou cubique de Hermite PCHIP. Une pénalisation des différences de pentes entre strikes irrégulièrement espacés dépend du bid–ask. Au-delà de la plage observée, l’écart décroît vers l’a priori.

On compare la meilleure règle isolée, la moyenne des quatre meilleures règles et une combinaison à poids positifs des douze meilleures. Les poids somment à un et sont estimés sur les masques de développement. Chaque contrôle reçoit sa propre sélection. Le contrôle Quotes_linear interpole linéairement la volatilité totale avec projection convexe. Quotes_tuned applique toute la recherche à une volatilité initiale plate estimée sur les cotations proches du forward.

La grille dépend du carnet visible, jamais des strikes à valoriser. Une enveloppe convexe inférieure et les bornes terminales imposent des pentes entre zéro et un et une espérance unitaire au terminal normalisé. Les mélanges de courbes conservent ces propriétés. Au-delà de trois fois le forward la prolongation est intrinsèque. Cette construction protège chaque échéance des arbitrages papillon. Les ajustements locaux par échéance ne fournissent pas une dynamique commune de couverture ni une contrainte d’arbitrage calendaire entre échéances. La couverture, les exécutions et les coûts de transaction restent hors du test.

## Incertitude et contrôle numérique

La RMSE agrégée est la racine de la moyenne des carrés sur toutes les cotations. Le bootstrap apparié rééchantillonne 3 000 fois des blocs circulaires de cinq séances cotées. Toutes les options d’une date restent ensemble. Les intervalles sont conditionnels à cette période et aux paramètres gelés. Les sous-périodes sont les trois premiers trimestres et octobre–novembre 2026.

| Réglage Sobol | Graine | Mise à jour de l’état | Calibration de clôture | Courbe initiale du smile | Prix paramétriques de test |
|---|---:|---:|---:|---:|---:|
| Référence | 1069 | 128 | 128 | 512 | 2 048 |
| Précision élevée | 7841 | 512 | 512 | 2 048 | 8 192 |

Le second jeu de réglages a été fixé avant le premier calcul de l’erreur de test. Il change à la fois le brouillage et les budgets. L’écart entre les deux exécutions quantifie leur sensibilité conjointe. La calibration paramétrique en coupe est particulièrement sensible au petit budget par ajustement. L’intégration à une séance est analytique pour un jeu de paramètres donné. Le moteur, la graine et chaque budget sont inscrits dans les résultats. Les calculs C++ tournent sur CPU. En mode CUDA, l’intégration conditionnelle et la réduction des espérances passent sur le GPU. Le filtre de rendements, la calibration SciPy, les splines et la projection convexe utilisent le CPU.

## Recompiler et vérifier

Une installation locale depuis les sources utilise setuptools. Pour forcer la reconstruction de la bibliothèque C++ avec un compilateur système, exporter BETTER_GARCH_BUILD_NATIVE=1 avant python -m pip wheel . --no-deps. Sur Windows, installer les outils de compilation C++ de Visual Studio si l’on choisit cette reconstruction. Le script tools/build_ptx.py accepte le chemin de la bibliothèque NVRTC et une option --ptxas pour assembler le binaire sm_86.

L’audit des cotations relit le CSV sans utiliser le code de pricing. Il vérifie la clé unique, le hash de chaque strike et les agrégats des 14 colonnes. L’audit des tranches vérifie les pentes, la masse et l’espérance sur les 290 couples séance–série évalués. Il modifie aussi les puts et calls réservés avant le calcul du forward d’un carnet témoin et vérifie l’identité des observations qui entrent dans le filtre.

~~~~bash
python -m unittest discover -s tests
python tools/audit_accuracy.py results_v2
python tools/audit_slices.py --out controle-tranches.json
~~~~

Depuis une installation Linux neuve de la roue, l’optimisation complète a reproduit à l’octet près les paramètres gelés, les 3 206 lignes de prix et le résumé. Une seconde exécution sur les données reconstruites a reproduit à l’octet près les prix de haute précision. Les empreintes et les contrôles numériques figurent dans results_v2/verification.json.
