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
