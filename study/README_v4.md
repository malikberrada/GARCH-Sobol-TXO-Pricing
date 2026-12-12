# Better-GARCH 0.4.0

La version 0.4 estime deux composantes de variance pour les puts européens TXO hors de la monnaie. Elle combine un levier asymétrique, une loi de baisse sous Q donnant un smile dès la première séance et un ratio de variance dont les innovations sont indépendantes des innovations de l’indice dans la simulation. Les deux composantes ont des demi-vies sous P de 9,84 et 138,28 séances.

## Construire les roues à partir des sources

Cette distribution fournit le code Python, les trois sources natives, les données ouvertes et les résultats de référence. Le script de construction part d’un dossier neuf pour chaque cible. Il sélectionne explicitement les fichiers sources, les données, les licences et les métadonnées. La compilation C++17 produit la bibliothèque du système cible. NVRTC compile le CUDA en PTX, puis ptxas assemble le cubin sm_86 de la RTX 3090. Le script vérifie les formats de fichier, les symboles CPU et les trois noyaux sur les deux images GPU.

Le chemin testé utilise Python 3.12 x64 et pip. Les versions des outils sont fixées dans `requirements-build.txt`. L’installation télécharge les compilateurs Zig 0.13.0 et NVIDIA 12.6.85. Une connexion est nécessaire pour obtenir ces dépendances. La construction fonctionne sur CPU, sans carte graphique ni CMake. Les outils ne sont requis que pour compiler. Le moteur d’exécution charge le pilote NVIDIA pour le mode CUDA. Les données et les paramètres s’installent avec la roue.

### Windows x64, PowerShell

Ouvrir PowerShell dans le dossier extrait, au même niveau que `build_wheels.py`. Les commandes utilisent directement l’interpréteur du nouvel environnement virtuel.

~~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt -r requirements-reproduction.txt
.\.venv\Scripts\python.exe build_wheels.py --target both
.\.venv\Scripts\python.exe -m pip install --no-deps --force-reinstall .\dist\better_garch-0.4.0-py3-none-win_amd64.whl
.\.venv\Scripts\python.exe -m better_garch doctor --backend auto
.\.venv\Scripts\python.exe -m better_garch selftest --backend cpu
~~~~

`--target windows` génère seulement la roue Windows, `--target linux` celle de Linux et `--target native` celle de l’hôte. Les deux cibles sont x86-64. `--verbose` montre les journaux détaillés de pip. La toute première compilation Zig peut durer plusieurs minutes. Le script affiche un compteur pendant la compilation et les empreintes des roues à la fin. Les répertoires de construction sont temporaires. Les fichiers nommés `dist/better_garch-0.4.0-*.whl` contiennent les produits compilés.

### Linux x86-64 avec glibc

~~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt -r requirements-reproduction.txt
.venv/bin/python build_wheels.py --target both
.venv/bin/python -m pip install --no-deps --force-reinstall ./dist/better_garch-0.4.0-py3-none-linux_x86_64.whl
.venv/bin/python -m better_garch selftest --backend cpu
~~~~

Sur Linux, g++ compile la version native s’il est disponible. Zig assure la compilation croisée Windows et prend le relais pour Linux à défaut de g++. Les contrôles de prix publiés ont utilisé g++ 14.2.0, glibc 2.41, Python 3.12.16 et les trois dépendances de calcul épinglées. La commande PEP 517 `python -m pip wheel . --no-deps --no-cache-dir -v -w dist` produit aussi une roue pour l’hôte en installant les outils dans un environnement de construction isolé.

### Organisation des fichiers

- `native/engine.cpp` contient l’intégration CPU et les filtres.
- `native/model.hpp` contient les transitions historiques et risque-neutres communes aux deux moteurs.
- `native/engine.cu` contient les noyaux de préparation et de réduction des prix.
- `native_build.py` choisit le compilateur et charge NVRTC et sa bibliothèque de fonctions intégrées depuis la même installation pip.
- `setup.py` invoque la compilation lors de la construction de la roue. `build_wheels.py` orchestre les deux cibles.
- `src/better_garch/` contient la bibliothèque et ses données. Cette disposition permet de tester la roue installée depuis la racine de l’archive.

Les deux roues ont été construites depuis un hôte Linux. La roue Windows a fait l’objet d’une installation pip pour cible Windows x64 et d’un contrôle des symboles exportés. La validation sur un hôte Windows et une carte NVIDIA physique reste à effectuer. Des différences d’arrondi peuvent apparaître selon le compilateur, le système et la carte. L’horodatage PE peut modifier l’empreinte de la DLL Windows entre deux constructions.

## Résultats sur les clôtures régulières TXO

Chaque prix cible est le milieu du dernier bid–ask. Le test principal couvre 3 377 observations contrat-date sur 207 dates du 2 janvier au 10 décembre 2026, de une à cinq séances, avec 0,93 ≤ K/F < 1. Les strikes réservés sont exclus des entrées pour toutes les séries, dates et options associées. Les résultats de cette population avec la version précédente étaient connus. Il s’agit d’une comparaison de conservation de performance sur strikes exclus.

| RMSE en points de TAIEX | 0.4 | 0.3 publiée | Une vitesse avec le nouvel ajustement | Heston–Nandi | Hansen–Tong adapté aux TXO |
|---|---:|---:|---:|---:|---:|
| Filtre et forward courant | 52,9341 | 52,8154 | 52,8154 | 91,4179 | 57,2165 |
| Paramètres recalibrés à la clôture | 7,1234 | 9,0301 | 7,1709 | 13,9907 | 13,2594 |
| Smile à poids strictement communs | 5,9479 | 5,9689 | 5,9576 | 5,9646 | 5,9658 |
| Smile à poids propres | 5,9462 | 5,9704 | 5,9585 | 5,9631 | 5,9607 |

J’ai retenu une tolérance de 1 % de RMSE par mode pour le diagnostic de conservation. Les bornes basses à 95 % du gain face à la 0.3 sont −0,55 %, +15,08 %, +0,04 % et +0,06 %. La RMSE ponctuelle du filtre augmente de 0,22 %. Pour les seules huit dates de décembre, elle augmente de 1,14 %. La baisse de 21,12 % après recalibration sur l’ensemble vient en grande partie du nouvel ajustement commun à toutes les familles. À ajustement identique, le gain sur la version à une vitesse est de 0,66 % [−1,01 %, +2,28 %].

En smile à poids propres, la 0.4 réduit la RMSE de 0,28 % face à Heston–Nandi et de 0,24 % face à Hansen–Tong. Les intervalles appariés à 95 % contiennent zéro. La MAE de la 0.4 vaut 2,2444 points et 90,97 % des prix sont dans la fourchette. Les deux horizons donnent respectivement 4,5392 points de RMSE à une séance et 6,4678 points à deux à cinq séances.

## Autres observations

| Smile à poids propres, en points | Nombre | 0.4 | 0.3 | Heston–Nandi | Hansen–Tong |
|---|---:|---:|---:|---:|---:|
| Janvier à novembre, régulières | 3 206 | 5,8467 | 5,8610 | 5,8515 | 5,8500 |
| 1ᵉʳ au 10 décembre, régulières | 171 | 7,5731 | 7,7394 | 7,7638 | 7,7495 |
| Nuits déjà évaluées | 974 | 4,5008 | 4,5006 | 4,5370 | 4,5460 |
| Puts plus éloignés, 0,88 ≤ K/F < 0,93 | 892 | 1,2323 | 1,1003 | 1,5479 | 1,4529 |
| Nuits avant interruption du calendrier | 199 | 8,9417 | 8,9877 | 9,0670 | 9,0599 |
| Nuit de décembre, une seule date | 6 | 7,7229 | 7,5586 | 7,3774 | 7,3774 |
| Six à dix séances régulières | 1 378 | 7,1878 | 7,1955 | 7,1806 | 7,1814 |

Les trois groupes supplémentaires de une à cinq séances totalisent 1 097 observations. La RMSE du smile de la 0.4 s’établit à 4,0081 contre 3,9938 en 0.3, 4,1424 pour Heston–Nandi et 4,1115 pour Hansen–Tong. La hausse de 11,99 % face à la 0.3 sur les 892 puts les plus éloignés se concentre au quatrième trimestre. Les dates recoupent le test principal. Le transfert sur ces groupes présente une incertitude supérieure à la tolérance choisie. Le second budget numérique modifie certains écarts. Les deux versions du calcul sont livrées. [Protocole et tests par mécanisme](PROTOCOL.md) · [Cotations et licences](DATA_NOTICE.md)

## Reproduire l’étude

Les commandes suivantes s’exécutent depuis le dossier extrait, après installation de la roue. Le premier appel reproduit les deux budgets numériques à partir des données et des paramètres fournis. Le second réestime les paramètres propres à la 0.4 sur les masques de développement puis refait les deux calculs. Chaque commande peut se lancer séparément.

~~~~powershell
.\.venv\Scripts\python.exe tools\reproduce.py --backend cpu --workers 5 --precision both --out .\reproduction
.\.venv\Scripts\python.exe tools\reproduce.py --backend cpu --workers 5 --precision both --refit --out .\avec-fit
~~~~

Sur Linux, la commande suivante rend obligatoire l’identité des sept fichiers CSV compressés et du résumé JSON par budget, ainsi que du tableau comparatif des deux budgets.

~~~~bash
.venv/bin/python tools/reproduce.py --backend cpu --workers 5 --precision both --exact --out reproduction
~~~~

`--precision high` calcule le résultat principal avec 8 192 chemins pour le prix paramétrique. `--precision reference` calcule la sensibilité avec 2 048 chemins. `--precision both` produit également le tableau comparatif complet de 456 lignes. Le script contrôle les populations, le masque des strikes et les erreurs des 26 colonnes de prix. Il compare les résultats neufs aux prix de référence et écrit `verification.json` et `comparaison.csv` dans la destination. Les sous-dossiers `high` et `reference` contiennent les nouvelles prédictions et leurs résumés. `--check-only` vérifie à nouveau ces fichiers. `--exact` arrête la commande avec un statut d’erreur si les fichiers diffèrent. La ligne de résumé des 3 377 puts est `regular_combined`, segment `all`.

### RTX 3090

~~~~powershell
.\.venv\Scripts\python.exe -m better_garch selftest --backend cuda
.\.venv\Scripts\python.exe tools\reproduce.py --backend cuda --workers 1 --precision high --out .\reproduction-cuda
~~~~

La commande `selftest` vérifie le prix de référence analytique, la parité, les deux composantes et la cohérence CPU/GPU quand CUDA est sélectionné. La graine des tirages est identique pour un même budget numérique. Les différences entre compilateurs et l’ordre des réductions GPU peuvent modifier les prix. La comparaison par défaut indique les écarts maximaux de prix et de RMSE. La comparaison binaire exacte concerne les exécutions CPU dans les mêmes conditions numériques.

### Commandes individuelles

~~~~powershell
.\.venv\Scripts\python.exe -m better_garch benchmark --backend cpu --workers 5 --precision high --out .\manuel\high
.\.venv\Scripts\python.exe -m better_garch benchmark --backend cpu --workers 5 --precision reference --out .\manuel\reference
.\.venv\Scripts\python.exe tools\reproduce.py --check-only --precision both --out .\manuel
.\.venv\Scripts\python.exe -m better_garch fit --backend cpu --workers 5 --out .\calibrage
.\.venv\Scripts\python.exe -m better_garch benchmark --backend cpu --workers 5 --precision high --params .\calibrage\frozen_v4.json --out .\apres-fit\high
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m better_garch price --date 2026-12-01 --series 202612F1 --strikes 38550 --mode smile --backend cpu
~~~~

`fit` réestime les deux persistances, le poids lent, le niveau et les intensités de recalibration de la 0.4. Il s’appuie sur les paramètres historiques et les millésimes du smile des générations précédentes, inclus en JSON. `optimize` enchaîne `fit` puis le benchmark d’un budget. Les poids de surface de la 0.3 sont reproductibles séparément avec `.\.venv\Scripts\python.exe -m better_garch v03 fit --backend cpu --workers 4 --out .\poids`. Les commandes `v03`, `v02` et `legacy` donnent accès aux protocoles antérieurs.

Les étapes longues affichent le travail réalisé, le total, la durée et une estimation du temps restant. Sur CPU, de un à cinq processus répartissent les candidats puis les modèles. Sur une seule carte, employer un processus. `--quiet` masque les barres des commandes individuelles. `benchmark --cohort` accepte `regular_replay`, `december_replay`, `night_replay`, `deep_regular`, `night_gap`, `night_december` et `regular_6_10`. La reproduction complète requiert les sept groupes. Le benchmark fonctionne hors ligne. La commande optionnelle `.\.venv\Scripts\python.exe -m better_garch download --cache .\cache --out .\donnees --verify-reference` reconstruit les six projections depuis les archives publiques. Les fichiers du dossier `results_v4` proviennent de la publication initiale. Les nouvelles exécutions écrivent dans leurs propres dossiers.

## Interface Python

~~~~python
from better_garch import Engine, closing_slice, price_at_close

with Engine("auto") as engine:
    section = closing_slice(engine, "2026-12-01", "202612F1", model="Better")
    puts = section.puts([38550, 38900])
    calls = section.calls([38550, 38900])
    local = price_at_close(engine, "2026-12-01", "202612F1", [38550], mode="local")
~~~~

Pour le strike 38 550, la clôture donne un bid–ask de 120 à 132. Sur CPU, le put après recalibration vaut 123,01888058 et le smile 126,93077016. `--shared` ou `common=True` donne 126,91163803. Les autres modes sont `prior`, `raw-prior` et `raw-local`. Les noms `Better` et `TwoSpeed` sélectionnent la 0.4. `OneSpeed` applique la nouvelle recalibration au parent. `Collapsed` conserve le même état initial avec une unique vitesse dans les transitions. `HN` et `HT` désignent les références. `v03 price` reproduit l’ancienne chaîne de calcul.
