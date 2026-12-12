# Better-GARCH 0.6.0

Valorisation de puts européens TXO hors de la monnaie à une à cinq séances. Le moteur C++17 et CUDA natif de la version 0.5 est conservé. La version 0.6 ajoute une correction de smile partagée, une comparaison des persistances et trois contrôles du rôle des deux vitesses.

## Résultat à reproduire

Pour les 3 377 puts réservés de 207 dates, la RMSE corrigée atteint 5,960838 points contre 5,964964 pour Heston–Nandi, 5,965281 pour l’adaptation TXO de Hansen–Tong et 5,963091 pour Better-GARCH à une vitesse. Le prix cible est le milieu bid–ask. La correction commune de la 0.5 donnait 5,966253 pour le modèle à deux vitesses. Les cinq intervalles simultanés à 95 % incluent zéro. Une rotation de masques sur 7 939 autres puts donne le même ordre face aux références, pour des gains de 0,96 % et 0,94 %. Les dates se recouvrent. Les résultats de 2026 ont influencé le choix de la combinaison. Les tests restent exploratoires.

[Rapport détaillé](docs/Better-GARCH-0.6.0-Rapport.md) · [Prix et tests](results_v6/) · [Données et attribution](DATA_NOTICE.md) · [Étude 0.5](README_v5.md)

## Installation rapide sous Windows 64 bits

Depuis le dossier du wheel, avec Python 3.12 et PowerShell, exécuter les commandes suivantes.

```powershell
py -3.12 -m pip install .\better_garch-0.6.0-py3-none-win_amd64.whl
py -3.12 -m better_garch.v06 verify
py -3.12 -m better_garch.v06 price --backend cpu --day 2026-01-02 --series 202601F2 --strikes 27550
py -3.12 -m better_garch.v06 benchmark --backend cpu --workers 5 --out replay6
```

Le put illustratif vaut 6,885631985 points avec les versions de référence. La commande `benchmark` recalcule les cinq modèles de base, l’ancienne correction, le nouveau lisseur, leur combinaison, les résultats avant correction et le contrôle isolé du 11 décembre. La commande `all` inclut la sixième courbe, les rotations et les persistances. Les entrées historiques sont intégrées au paquet. Les barres d’avancement affichent la date traitée et le temps restant estimé. Pour des sorties compactes, ajouter `--quiet`.

## Construire les wheels depuis les sources

Extraire le ZIP sous un chemin court. Le répertoire à ouvrir contient ce README et build_wheels.py. Les entrées natives sont engine.cpp, engine.cu et model.hpp. Le constructeur recopie exclusivement les sources autorisées dans un dossier vierge par plateforme. Zig, NVRTC et ptxas sont installés par pip, sans CMake. La compilation génère une bibliothèque CPU, un PTX et un cubin pour sm_86. CUDA requiert un pilote NVIDIA compatible pour l’exécution. Les opérations de filtrage de données, le lissage et les tests statistiques utilisent le CPU.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py tools/verify_freeze.py
& $py -m pip install -r requirements-build.txt -r requirements-reproduction.txt
& $py build_wheels.py --target both
& $py -m pip install --no-deps --force-reinstall .\dist\better_garch-0.6.0-py3-none-win_amd64.whl
& $py -m better_garch.v06 verify
& $py -m unittest discover -s tests -v
```

Pour Linux x86-64 avec glibc, on peut également utiliser le wheel livré. Dans le dossier extrait, la procédure complète depuis les sources est la suivante.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python tools/verify_freeze.py
python -m pip install -r requirements-build.txt -r requirements-reproduction.txt
python build_wheels.py --target both
python -m pip install --force-reinstall --no-deps dist/better_garch-0.6.0-py3-none-linux_x86_64.whl
python -m unittest discover -s tests -v
python -m better_garch.v06 all --refit --backend cpu --workers 5 --out replay6
python tools/compare_v6.py replay6 --full
```

Pour générer uniquement le paquet local, la commande `python -m pip install .` compile pour le système courant.

## Réplication sous Windows et RTX 3090

Dans le dossier extrait, après la création de la variable PowerShell `$py` ci-dessus, utiliser la première paire de commandes pour le CPU de référence. La seconde lance une expérience séparée sur CUDA, avec un seul processus. Une erreur de chargement CUDA interrompt la commande.

```powershell
& $py -m better_garch.v06 all --refit --backend cpu --workers 5 --out replay6
& $py tools/compare_v6.py replay6 --full
& $py -m better_garch.v06 all --refit --backend cuda --workers 1 --out replay6-gpu
& $py tools/compare_v6.py replay6-gpu --full
```

La tolérance absolue de comparaison est 0,000001. Le CPU Linux sert de référence. Des différences de calcul en virgule flottante peuvent changer des choix discrets de calibrage. Le script signale les écarts. Pour vérifier le panneau principal seul, lancer `benchmark` puis `python tools/compare_v6.py replay6`. La commande `report` recalcule les métriques et les intervalles principaux depuis les prix produits. La commande `fit` vérifie la reconstruction des deux vecteurs de poids de la 0.6 et conserve les paramètres hérités. L’évaluation utilise les poids distribués. Les autres étapes se lancent séparément avec `rotation` après `benchmark`, `rates` et `history`. Les fichiers intermédiaires restent sous le répertoire work choisi dans le dossier de sortie.

## API Python

```python
from better_garch.v06 import Stratified, price6, __version__
with Stratified("cpu") as engine:
    values = price6(engine, "2026-01-02", "202601F2", [27550, 27700],
                    model="TwoSpeed", side="put", mode="common")
    print(__version__, values)
```

Le module `better_garch.v06` et la commande `better-garch-smile` exposent la version 0.6. Le paquet installé est `better-garch` 0.6.0. L’attribut historique `better_garch.__version__` décrit toujours le moteur 0.5.0 afin de préserver les fichiers protégés. Les modes sont `common`, `legacy`, `smoother` et `raw`. L’API standard charge les séances archivées de 2026 jusqu’au 10 décembre. Le 11 décembre est un contrôle indépendant du fichier principal, produit par la commande benchmark. L’interface 0.5 et ses résultats sont conservés pour consultation.

## Confirmation future

L’étude principale de la 0.5 demeure définie par son archive d’origine. Les empreintes de ce moteur et des sources sont conservées, y compris la copie du pyproject d’origine dans docs. Le fichier `src/better_garch/data/smile_lock6.json` fixe séparément le protocole secondaire 0.6 du premier semestre 2027. Il s’agit d’une empreinte locale. Elle ne prouve aucune antériorité publique. À partir du 1er juillet 2027, heure de Taipei, la commande suivante télécharge les données puis applique automatiquement le protocole CPU.

```powershell
& $py -m better_garch.v06 confirm --out confirmation6
```

Les comparaisons prospectives exigent au moins 40 dates et des bornes inférieures simultanées positives pour les cinq contrôles et les quatre longueurs de bloc. Le dossier de résultats déjà calculés est protégé contre une réexécution. Les observations à venir et leur disponibilité ne sont pas garanties. Les études 0.5 et 0.6 portent sur les mêmes mois et ne constituent donc pas deux réplications indépendantes.
