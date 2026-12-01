# Radar des nouveautés cuisine

Outil de veille gratuit qui repère chaque jour les nouveaux produits de cuisine et de petit électroménager lancés par de petites marques dans le monde (financement participatif, presse design et tech, communiqués de lancement, actualités en anglais, allemand, japonais, coréen et français).

**Tableau de bord :** `https://<votre-compte>.github.io/radar-cuisine/`

## Comment ça marche

1. **Collecte (toutes les 4 heures, gratuite).** GitHub lance `radar/collecte.py`. Le programme lit une cinquantaine de flux : sites spécialisés (Yanko Design, Gadget Flow, The Kitchn, The Spoon, Daily Coffee News, Sprudge…), communiqués (PR Newswire, Business Wire, PR TIMES au Japon) et une trentaine de recherches Google Actualités (« kickstarter kitchen », « Küchengerät Startup neu », « キッチン家電 新発売 », « 주방가전 신제품 출시 »…).
2. **Tri et notation.** Chaque article est gardé s'il parle d'un produit de cuisine, puis noté sur 100 : pertinence, signal de lancement, financement participatif, signaux d'intérêt (« funded », « backers », prix de design…). Les articles de recettes et de promotions sont écartés. Les grands groupes (SEB, Philips, De'Longhi…) et les produits déjà cités dans un rapport sont signalés.
3. **Fusion des doublons.** Un même produit vu dans plusieurs articles devient une seule fiche, et chaque source en plus fait monter sa note : un produit dont tout le monde parle remonte.
4. **Base.** Tout est enregistré dans `docs/data/` (180 jours d'historique). `docs/data/semaine.md` résume les 7 derniers jours : c'est ce que lit le rapport IA du lundi.
5. **Tableau de bord.** `docs/index.html` affiche les produits, filtres, graphique, état des sources et un onglet « Mon suivi » pour la prospection (statut, notes, export tableur).

## Modifier l'outil sans coder

- **Ajouter une source ou une recherche :** `config/sources.json`.
- **Changer les mots qui servent à trier :** `config/mots-cles.json` (catégories, grands groupes à signaler, mots à exclure).
- **Produits déjà cités :** `config/deja-vus.txt`, un nom par ligne.
- **Lancer une collecte tout de suite :** onglet *Actions* > *Collecte* > *Run workflow*.

## Limites connues

- Les sources sont lues par leurs flux publics. Kickstarter n'en a pas, et ses conditions d'utilisation interdisent la collecte automatique : la lecture directe est donc désactivée (`kickstarter_direct` dans `config/sources.json`). Les projets Kickstarter sont repérés quand la presse ou Google Actualités en parlent.
- La note est calculée par des règles simples ; la vérification fine (présence en France, prix, contact) est faite par le rapport IA du lundi puis par vous.
- Votre suivi (« Mon suivi ») est enregistré dans votre navigateur : utilisez « Sauvegarder mon suivi » de temps en temps.

## Coût

0 €. GitHub Actions et GitHub Pages sont gratuits pour un dépôt public. Le code n'utilise que Python, sans bibliothèque à installer.
