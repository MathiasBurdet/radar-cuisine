# Radar des nouveautés cuisine

Outil de veille gratuit qui repère les nouveaux produits de cuisine et de petit électroménager lancés par de petites marques dans le monde, et les classe selon leur potentiel pour un agent commercial en France.

**Tableau de bord :** https://mathiasburdet.github.io/radar-cuisine/

**Carnet de suivi (historique, tâche du lundi, comment reprendre) :** [SUIVI.md](SUIVI.md)

## Ce que fait le logiciel, toutes les 4 heures

1. **Collecte** (`radar/collecte.py`) :
   - 54 sites et flux de presse : design, gadgets, café, cuisine, communiqués de lancement, dans une quinzaine de pays (États-Unis, Japon, Chine, Taïwan, Corée, Italie, Espagne, France, Allemagne, Pays-Bas, Scandinavie, Australie…) ;
   - environ 50 recherches Google Actualités dans 26 éditions (pays et langues), lues une fois par jour (elles couvrent 14 jours), plus des recherches « salons » qui s'activent seules le mois de chaque salon (Ambiente, IFA, Foire de Canton, Tokyo Gift Show…) ;
   - **CAMPFIRE** (Japon) et **flyingV** (Taïwan) (`radar/plateformes.py`) : nouveaux projets dont le titre parle de cuisine ;
   - **PledgeBox** (`radar/financement.py`) : environ 240 projets Kickstarter par jour (en cours, les plus soutenus, les plus financés, bientôt lancés), dont on ouvre seulement ceux qui parlent de cuisine ;
   - **Ulule** (API publique) : projets européens récents en cuisine et café.
2. **Tri** : ne garde que les objets de cuisine ; écarte recettes, promotions, forums, listes, lieux (cafés, restaurants), couteaux de poche, aliments et boissons (liste `aliments` de `config/mots-cles.json`), levées de fonds d'entreprise, campagnes annulées ; lit les montants de financement écrits en japonais ou en coréen (« 1億900万円 », « 2억 원 ») ; retire les points d'intérêt d'une campagne en difficulté (moins de 25 % de l'objectif après 3 jours) ; signale les marques déjà installées en France (`config/marques-connues.txt`) et les produits déjà cités dans un rapport (`config/deja-vus.txt`).
3. **Lecture de l'article d'origine** (`radar/enrichir.py`) : photo, description, prix, lien de campagne, site de la marque, mots « revendeurs » ou « livraison en Europe ». Les liens Google Actualités sont d'abord traduits en adresse réelle de l'article. Sur le site de la marque (si son robots.txt l'autorise) : e-mail public, page contact, page revendeurs, Instagram, LinkedIn.
4. **Regroupement** : un même produit vu dans plusieurs articles ou campagnes devient une seule fiche.
5. **Note « potentiel agent »** (`radar/potentiel.py`) sur 100, en 5 sous-notes sur 20 : taille de la marque, absence en France, potentiel en boutique (prix 30 à 400 €), intérêt du public (montants collectés, presse), prête à démarcher (site, contact, revendeurs, campagne réussie).
6. **Suivi dans le temps** : chaque jour, nombre de sources et montant collecté ; une fiche passe « en hausse » si elle gagne des sources ou 20 % de collecte en une semaine.
7. **Alertes** (`outils/alertes.py`) : un produit qui atteint 60/100 crée une « issue » GitHub, envoyée sur ton téléphone par l'application GitHub. Une source en panne 3 fois de suite crée aussi une alerte, de même qu'une collecte qui échoue (l'alerte se ferme seule à la collecte réussie suivante). Si deux collectes se chevauchent, la seconde est refaite sur la dernière version au lieu d'être perdue.
8. **Résumé de la semaine** (`docs/data/semaine.md`) : lu chaque lundi par le rapport IA, qui vérifie la présence en France, la taille, le contact et le prix, puis renvoie ses vérifications dans `docs/data/verifications.json`.

## Garde-fou des réglages du lundi

Le rapport du lundi peut ajouter au plus 5 réglages, sans rien supprimer ni modifier. `outils/verifier_reglages.py` le contrôle : sources existantes inchangées (y compris « actif » et « filtre »), nouvelles sources qui répondent, et aucun bon produit (40/100 ou plus) caché par un ajout. Ce contrôle tourne aussi sur GitHub à chaque enregistrement du rapport (`garde-fou.yml`) : en cas de problème, les fichiers fautifs reviennent à leur version précédente et une alerte arrive sur le téléphone. Tes propres modifications et les pull requests ne sont pas contrôlées.

## Le tableau de bord

- **Nouveautés** : classées par potentiel, avec les 5 sous-notes, la raison de chacune, la courbe de collecte, la traduction automatique des titres japonais, coréens et chinois. Boutons « ★ Intéressant », « ✉ Contactée », « ✕ Écarter ».
- **Fiche prête à démarcher** (`docs/fiche.html`) : une page par produit, imprimable ou en PDF, avec les informations vérifiées et celles qui restent à vérifier.
- **Suivi** : ta prospection, exportable en tableur ; synchronisable entre appareils par Google Sheets (`outils/LISEZMOI-google-sheets.md`).
- **Sources** : l'état de chaque source à la dernière collecte, et le bilan sur 30 jours (articles lus, gardés, nouveautés) pour repérer les sources inutiles.

## Modifier l'outil sans coder

| Je veux… | Fichier |
| --- | --- |
| ajouter une source ou une recherche | `config/sources.json` |
| ajouter un pays à Google Actualités | `config/sources.json`, « _editions » puis ses recherches |
| ajouter un salon | `config/sources.json`, « salons » |
| changer les mots qui servent à trier | `config/mots-cles.json` |
| signaler une marque déjà présente en France | `config/marques-connues.txt` |
| changer le seuil des alertes | `config/reglages.json` |
| mettre à jour les taux de change | `config/taux-de-change.json` |
| lancer une collecte tout de suite | onglet *Actions* > *Collecte* > *Run workflow* |

## Règles des sites

Le radar ne lit que des sources qui l'autorisent : flux RSS, API publique d'Ulule, pages de PledgeBox, CAMPFIRE et flyingV (autorisées par leur robots.txt), avec des pauses entre les requêtes. Kickstarter, Indiegogo, BackerKit, Zeczec, Wadiz, Kicktraq et Amazon ne sont pas lus : leurs règles l'interdisent ou ils bloquent les programmes. Le rapport du lundi les consulte à la main.

## Coût

0 €. GitHub Actions et GitHub Pages sont gratuits pour un dépôt public. Le code n'utilise que Python, sans bibliothèque à installer.
