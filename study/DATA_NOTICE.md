# Attribution des données

This package contains modified public data provided by the Taiwan Futures Exchange (TAIFEX) and Taiwan Stock Exchange (TWSE), published through the Securities and Futures Bureau, Financial Supervisory Commission, Taiwan. The source data and these projections are made available under the Taiwan Open Government Data License, version 1.0. Retain this attribution when redistributing the datasets or their derivatives. [Official licence](https://data.gov.tw/en/license)

| Fournisseur | Données et millésimes utilisés | Catalogue officiel |
|---|---|---|
| TAIFEX | Derniers bid et ask TXO en séance régulière de janvier 2022 au 10 décembre 2026 et après la clôture de janvier au 10 décembre 2026 | [Options daily trading information, 11320](https://data.gov.tw/en/datasets/11320) |
| TWSE | Clôtures quotidiennes de l’indice TAIEX, janvier 2020 au 10 décembre 2026 | [Weighted Stock Price Index Historical Data, 11755](https://data.gov.tw/en/datasets/11755) |
| TWSE | Calendriers annuels de jours fériés pour le décompte des séances | [Market opening and closing dates, 11761](https://data.gov.tw/en/datasets/11761) |
| TAIFEX | Identifiants et contrôle des dates de livraison historiques | [Option final settlement, 22654](https://data.gov.tw/en/datasets/22654) · [Index option settlement calendar](https://www.taifex.com.tw/enl/eng5/optIndxFSP) |

Better-GARCH a sélectionné les séances et les champs, calculé les forwards par parité, appliqué les filtres de liquidité et de moneyness et attribué les strikes aux échantillons. Les prix de modèles, les découpages et les statistiques ont été produits pour cette étude. Le manifeste book_sources.json répertorie les 189 réponses avec leurs URL et leurs empreintes SHA-256, ainsi que les empreintes des deux projections distribuées. Le carnet contient 134 946 combinaisons distinctes de date, série et strike. Les données techniques et les prix d’options simulés sont des dérivés produits pour cette étude. L’ancien manifeste sources.json identifie les observations de la version 0.1.

La projection supplémentaire de décembre contient 2 425 couples de jour, série et strike avec au moins un côté du marché d’options. Les huit dates et trois réponses officielles figurent dans `december_sources.json`. La projection après clôture contient 36 080 lignes. Les 32 fragments TAIFEX dont elle provient, également utilisés pour extraire les séances régulières, figurent dans `night_sources.json`. Les cotations de nuit et celles de la séance régulière sont des enregistrements distincts dans les mêmes archives publiques. Le calendrier employé pour ce décompte provient du fichier `holiday_2026` référencé dans les manifestes. Les CSV et les manifests des empreintes sont inclus dans les roues. Les API officielles peuvent enrichir les réponses mensuelles après le 10 décembre. La commande de vérification compare les projections bornées à cette date.


## Extension à deux composantes

La projection `component_extra.csv.gz` contient 49 405 combinaisons de séance, date, série et strike avant filtrage des cibles. Elle couvre les carnets de six à dix séances et les séances de nuit supplémentaires. Le fichier `component_sources.json` identifie les 33 fragments TAIFEX correspondants et conserve les empreintes SHA-256 des contenus d’origine, du calendrier et de la projection. Les puts sous 93 % du forward proviennent des fichiers réguliers antérieurs. Tous les calculs s’arrêtent au 10 décembre 2026 inclus. L’installation fournit les six projections nécessaires au benchmark hors ligne.

## Périmètre de la version 0.5

Les 3 095 calls réservés réutilisent exclusivement les mêmes projections régulières de TAIFEX. Le fichier supplémentaire `pilot_night.csv.gz` est une transformation, effectuée par Better-GARCH, des derniers bid et ask de la séance de nuit rattachée au 11 décembre 2026, publiée par TAIFEX, Taiwan Open Government Data License 1.0. Le fichier `pilot_sources.json` donne l’URL et les empreintes de la réponse et des 233 lignes transformées. Cette date n’entre dans aucune perte de marché. Les données futures du premier semestre 2027 ne sont pas distribuées.
## Better-GARCH 0.6 et séance du 11 décembre 2026

Données transformées de la Taiwan Futures Exchange (TAIFEX) et de la Taiwan Stock Exchange (TWSE), publiées sous la [Taiwan Open Government Data License 1.0](https://data.gov.tw/en/license). Conserver cette attribution et celle du fichier NOTICE.md pour toute réutilisation. [Catalogue des options TAIFEX](https://data.gov.tw/en/datasets/11320) et [catalogue du TAIEX](https://data.gov.tw/en/datasets/11755).

Le fichier regular11.csv.gz regroupe les cotations par série et strike de la séance régulière du 11 décembre 2026 pour les maturités retenues. Le fichier regular11.json donne les adresses de téléchargement, les empreintes SHA-256 et la clôture du TAIEX. La projection conserve 243 lignes avant filtrage du test. La comparaison ne retient que neuf puts. Ce contrôle est distinct du fichier de nuit de la version 0.5 et de l’évaluation principale. La période prospective de 2027 reste absente des données distribuées.
