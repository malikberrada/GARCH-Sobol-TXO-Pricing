# Better-GARCH 0.7.0

Cette version intègre des réseaux de Sobol brouillés complets dans chaque strate de stress. Le filtre, la calibration et le calcul des prix utilisent le même moteur. Pour une option à une séance, le dernier mouvement est toujours intégré analytiquement. Pour les contrôles gaussiens, la règle originale reste identique.

La version 0.7.0 apporte un nouveau module `better_garch.v07`. Les études gelées antérieures restent accessibles. Le numéro de la distribution se lit avec `importlib.metadata.version("better-garch")`. Les attributs historiques du paquet racine et de `better_garch.v06` sont conservés pour respecter les empreintes antérieures.

## Windows x64 avec Python 3.12

Utiliser un chemin court, par exemple C:\BG7. Ouvrir PowerShell dans le dossier extrait qui contient build_wheels.py. Pour lancer la compilation, les tests et les contrôles CPU, utiliser la commande suivante.

```powershell
.\reproduce.ps1
```

Si la politique PowerShell locale bloque le script, les commandes détaillées suivantes fonctionnent séparément. Aucun changement de politique n’est nécessaire.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-build.txt -r requirements-reproduction.txt
& $py tools/verify_freeze.py
& $py build_wheels.py --target both
& $py -m pip install --force-reinstall --no-deps .\dist\better_garch-0.7.0-py3-none-win_amd64.whl
& $py -m better_garch.v07 verify
& $py -m unittest discover -s tests -v
& $py -m better_garch.v07 all --backend cpu --workers 5 --out replay7
& $py tools/compare_v7.py replay7
```

Le calcul CPU est la référence. Sur une RTX 3090, utiliser un seul processus pour le contrôle supplémentaire. Une erreur de chargement CUDA interrompt le test demandé.

```powershell
& $py -m better_garch.v07 all --backend cuda --workers 1 --out replay7-gpu
& $py tools/compare_v7.py replay7-gpu
```

## Linux x86-64 avec glibc et Python 3.12

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-build.txt -r requirements-reproduction.txt
python tools/verify_freeze.py
python build_wheels.py --target both
python -m pip install --force-reinstall --no-deps dist/better_garch-0.7.0-py3-none-linux_x86_64.whl
python -m better_garch.v07 verify
python -m unittest discover -s tests -v
python -m better_garch.v07 all --backend cpu --workers 5 --out replay7
python tools/compare_v7.py replay7
```

## Construction et provenance

Le constructeur crée un dossier temporaire vide par plateforme. Il copie uniquement les sources Python, les déclarations de construction, les données et les trois fichiers natifs. Il compile engine.cpp et model.hpp en bibliothèque CPU C++17 avec Zig ou g++ sous Linux. NVRTC compile engine.cu et model.hpp en PTX. ptxas assemble ensuite le code machine sm_86. Les trois fichiers natifs sont vérifiés dans chaque wheel. Les résultats, les répertoires bin et dist et les anciens wheels sont exclus des entrées. L’installation initiale des compilateurs par pip exige une connexion ou un cache. Aucun GPU ni SDK CUDA système n’est requis pour la compilation. Le pilote NVIDIA est nécessaire pour l’exécution CUDA.

Pour produire un seul wheel, les cibles sont `native`, `windows` et `linux`. Le wheel Linux cible glibc. La compilation avec g++ utilise la glibc de l’hôte. Pour une distribution Linux précise, construire sur un environnement compatible.

## Validation

- `selftest` vérifie la masse de probabilité, la quadrature de Gauss–Hermite à deux séances, les limites emboîtées et les contrôles inchangés.
- `numerics` reconstruit les deux références de haute précision et évalue quatre méthodes à quatre budgets, sur deux séries de douze graines. La colonne rmse utilise la référence historique stratifiée avec appariement. La colonne rmse_ordinary_ref emploie le second estimateur Sobol. Les temps dépendent du matériel.
- `benchmark` recalcule les deux versions sur les 3 377 puts TXO réservés et, séparément, les neuf observations du 11 décembre 2026. Les deux références gaussiennes sont communes. Les prix bruts sont déjà calibrés aux cotations visibles. La correction commune est ensuite appliquée.
- `stability` reprend le benchmark du même dossier et réestime les deux versions à deux vitesses sous trois graines additionnelles. La moyenne est prise sur les prix avant le calcul de la RMSE.
- `all` enchaîne ces quatre étapes. L’option `--refit` vérifie en plus les poids historiques du lisseur de la 0.6 sur les données de 2024 et 2025. Le test de changement d’intégrateur garde les poids de la 0.6 dans les deux branches pour isoler l’effet numérique. Les paramètres de clôture et les états sont toujours recalculés.
- `report` régénère les statistiques depuis les prix du dossier choisi et vérifie leurs empreintes. La comparaison stricte utilise une tolérance absolue de 0,000001. Les décisions de calibration discrètes peuvent changer sur d’autres plateformes. Un écart doit être examiné.

Choisir un dossier de sortie dédié à chaque backend. Les réexécutions remplacent les sorties du dossier choisi. Conserver les résultats de référence dans results_v7. Les commandes de reproduction du test sont hors ligne après installation. Les résultats sont rétrospectifs. Les critères 2027 des deux études historiques restent inchangés.

## Exemple

```python
from better_garch.v07 import price7, Stratified

with Stratified("cpu") as engine:
    print(price7(engine, "2026-01-02", "202601F2", [27550, 27700]))
```

La documentation de la 0.6 se trouve dans README_v6.md. Les conditions des données TAIFEX et TWSE figurent dans DATA_NOTICE.md. Le dossier results_v7 contient les contrôles chiffrés.
