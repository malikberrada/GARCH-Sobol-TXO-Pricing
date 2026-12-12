# Better-GARCH 0.5.0

Valorisation d’options européennes sur le TAIEX. Le moteur C++17 et CUDA natif intègre une loi de mélange avec des suites de Sobol brouillées, stratifiées sur les chocs discrets. Python pilote le filtrage, les calibrations et les tests appariés. Les observations de TAIFEX et de TWSE nécessaires à l’étude rétrospective sont incluses.

Sur 3 377 puts réservés du 2 janvier au 10 décembre 2026, la RMSE recalibrée en points atteint 6,9437 pour deux vitesses, 7,0294 pour une vitesse, 13,9907 pour Heston–Nandi et 13,2594 pour l’adaptation TXO de Hansen–Tong. L’effet spécifique des deux vitesses reste incertain. L’année 2026 a influencé la méthode. La confirmation porte sur le premier semestre 2027.

[Rapport, théorie et résultats](docs/Better-GARCH-0.5.0-Rapport.md) · [Protocole prospectif](src/better_garch/data/prospective_lock.json) · [Données et licence](DATA_NOTICE.md) · [Méthode 0.4](PROTOCOL.md)

## Reconstruction sous Windows x64

Extraire le ZIP dans un chemin court. Ouvrir PowerShell dans le dossier contenant ce fichier. Les commandes emploient Python 3.12 et les versions utilisées pour la reproduction. Le script de construction prépare un répertoire propre en copiant uniquement les sources, informations de distribution et données. Il exclut tout dossier de binaires. La compilation utilise Zig ou G++, NVRTC et ptxas. CMake et le SDK CUDA système sont inutiles. La RTX 3090 utilise le code compilé pour sm_86. Un pilote NVIDIA compatible est nécessaire pour exécuter CUDA.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py tools/verify_freeze.py
& $py -m pip install -r requirements-build.txt -r requirements-reproduction.txt
& $py build_wheels.py --target both
& $py -m pip install --force-reinstall --no-deps .\dist\better_garch-0.5.0-py3-none-win_amd64.whl
& $py -m better_garch v05 verify
& $py -m unittest discover -s tests -v
```

Une roue déjà construite s’installe directement via `py -3.12 -m pip install .\better_garch-0.5.0-py3-none-win_amd64.whl`. Dans cet environnement, `better-garch-study` est équivalent à `python -m better_garch v05`. Si seules les sources sont disponibles, `python -m pip install .` compile pour la plateforme courante. L’ancienne commande sans `v05` conserve le comportement 0.4 pour les études archivées.

## Reproduire les résultats sous Windows

```powershell
& $py -m better_garch v05 benchmark --backend cpu --workers 7 --out replay
& $py tools/compare_v5.py replay
& $py -m better_garch v05 hardware --backend both --out comparaison
& $py -m better_garch v05 all --refit --backend cuda --workers 1 --out replay-cuda
& $py tools/compare_v5.py replay-cuda
```

La première commande reconstruit les prix et l’inférence principale. La commande `all` reconstruit également les analyses complémentaires, les résultats par graine, la décomposition de la dynamique, la convergence et la latence du moteur choisi. Le choix `--refit` vérifie les deux sélections de 2025 de la version 0.5, à partir des paramètres hérités déjà fournis. Tout changement des paramètres sélectionnés arrête la réplication avant la lecture des cibles d’évaluation. Les procédures 0.2 à 0.4 restent dans leurs [fichiers d’origine](README_v4.md). Les durées fluctuent selon le matériel et les autres processus. La commande `hardware --backend both` exécute CPU et GPU sur la même machine, refuse de basculer en silence sur CPU et produit `both/hardware.json` et `both/latency.csv`.

## Linux x86-64 avec glibc

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python tools/verify_freeze.py
python -m pip install -r requirements-build.txt -r requirements-reproduction.txt
python build_wheels.py --target both
python -m pip install --force-reinstall --no-deps dist/better_garch-0.5.0-py3-none-linux_x86_64.whl
python -m unittest discover -s tests -v
python -m better_garch v05 all --backend cpu --workers 7 --refit --out reproduction
python tools/compare_v5.py reproduction
```

## Commandes séparées

Chaque commande affiche le nombre d’éléments traités, le temps écoulé et une estimation du temps restant. Utiliser `--quiet` pour limiter la sortie aux résultats. Avec plusieurs processus, les barres des tâches peuvent s’entrelacer. Une redirection de la sortie d’erreur conserve des points d’avancement espacés. Sur CPU, limiter les threads BLAS à un par processus peut accélérer le calcul. Les commandes suivantes utilisent le Python de l’environnement activé.

```bash
python -m better_garch v05 selftest --backend cpu --out replay
python -m better_garch v05 fit --backend cpu --workers 6 --out replay
python -m better_garch v05 benchmark --backend cpu --workers 6 --out replay
python -m better_garch v05 seeds --backend cpu --workers 6 --out replay
python -m better_garch v05 rates --backend cpu --workers 6 --out replay
python -m better_garch v05 shared --backend cpu --workers 6 --out replay
python -m better_garch v05 mechanism --backend cpu --out replay
python -m better_garch v05 convergence --backend cpu --out replay
python -m better_garch v05 hardware --backend cpu --out replay
python -m better_garch v05 pilot --backend cpu --out replay
python -m better_garch v05 report --out replay
python -m better_garch v05 price --day 2026-01-02 --series 202601F2 --strikes 27550 --mode local
```

La commande `report` recalcule les statistiques sur les prix enregistrés et réécrit les tableaux du dossier indiqué. Utiliser un nouveau dossier pour les reproductions. L’attribution à la version 0.4 nécessite `results_v4/high`, fourni dans le ZIP. En dehors du dossier des sources, préciser ce chemin par `--legacy`.

## Prix à la clôture et choix de la variante

```python
from better_garch import Stratified, price5, shared_price

with Stratified("cpu") as engine:
    x = ("2026-01-02", "202601F2", [27550])
    print(price5(engine, *x, model="TwoSpeed", mode="local"))
    print(shared_price(engine, *x, model="SharedTwo"))
```

Les modèles `HN`, `HT`, `OneSpeed`, `TwoSpeed`, `Collapsed`, `FixedOne`, `FixedTwo` sont accessibles en modes `prior`, `local`, `common` et `smile`. Les variantes exploratoires `SharedOne`, `SharedTwo`, `SharedCollapsed` utilisent la même persistance agrégée de 0,975 et la moyenne des prix de quatre graines, en mode local uniquement. `--side call` utilise la parité. Ces interfaces servent les carnets réguliers courts inclus. Pour évaluer hors calibration, employer des strikes réservés. Les prix sur des strikes visibles peuvent avoir utilisé leurs propres cotations.

## Fenêtre prospective

Dès le 1er juillet 2027, heure de Taipei, exécuter une seule fois dans un dossier neuf avec accès aux sources officielles.

```bash
python -m better_garch v05 confirm --backend cpu --workers 6 --out confirmation-2027-S1
```

Le programme vérifie les empreintes du paquet, la date locale de Taipei, les séances, les sources et les règles de l’étude. Il archive les données brutes et leur projection, les prix et les résultats. Un calendrier exceptionnel ou une évolution du format de TAIFEX peut nécessiter une vérification documentée. Le gel est local. Pour établir son antériorité, archiver publiquement l’empreinte du protocole et le ZIP exact avant le début du test. Aucune publication externe n’est déclenchée par le logiciel.
