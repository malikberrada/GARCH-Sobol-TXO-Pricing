## Réduction de la RMSE numérique à 16 384 trajectoires

| Échéance | Série initiale | Série supplémentaire |
|---|---:|---:|
| 2 séances | +35,23 % | −15,61 % |
| 3 séances | +43,50 % | +51,15 % |
| 5 séances | +45,40 % | +51,92 % |
| **Ensemble** | **+45,38 %** | **+51,86 %** |

À trois et cinq séances, le réseau complet réduit la RMSE dans les deux séries. À deux séances, le signe du gain varie. Les deux séries ont servi au développement.

Chaque ligne par échéance agrège 2 états × 6 strikes × 12 brouillages. La ligne d’ensemble utilise les 432 erreurs de chaque série. Le gain vaut 100 × (1 − RMSE de la 0.7 / RMSE de la 0.6). La référence historique est simulée.
