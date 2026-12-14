# Carnet de suivi du radar cuisine

Ce fichier est la mémoire du projet. Il dit ce que fait le radar, où se règle chaque chose, ce qui a changé et comment reprendre le travail sans l'historique d'une conversation.

**Dernière mise à jour : 14 décembre 2026.** Règle : chaque fois que le radar, ses réglages ou la tâche du lundi changent, on met à jour ce fichier dans la même modification.

## Reprendre le travail avec un nouveau Claude

Ouvre une nouvelle conversation Claude (avec accès au dépôt GitHub `MathiasBurdet/radar-cuisine`) et écris :

> Lis SUIVI.md dans le dépôt radar-cuisine, puis aide-moi à continuer.

Ce fichier suffit pour comprendre l'outil. Le détail technique est dans `README.md`, le code dans `radar/` et `outils/`.

## Avoir une copie sur ton ordinateur

- **Le plus simple** : installe l'application gratuite **GitHub Desktop**, connecte-toi avec ton compte GitHub, puis *File > Clone repository* et choisis `radar-cuisine`. Plus tard, un clic sur **Fetch origin** puis **Pull origin** récupère la dernière version (ce fichier compris).
- **Sans installer** : page https://github.com/MathiasBurdet/radar-cuisine, bouton vert **Code**, puis **Download ZIP**. C'est une photo du moment : refais-le de temps en temps.

## Ce que fait le radar (en bref)

1. **Toutes les 4 heures**, GitHub lance gratuitement le programme (`.github/workflows/collecte.yml`). Il lit environ 55 sites et flux de presse, une trentaine de recherches Google Actualités dans 26 éditions (pays et langues), PledgeBox (Kickstarter), Ulule, CAMPFIRE (Japon) et flyingV (Taïwan).
2. Il garde seulement les nouveaux objets de cuisine et de petit électroménager, écarte le bruit (recettes, promotions, aliments, grands groupes…), lit l'article d'origine et le site de la marque (prix, photo, contact, revendeurs).
3. Il donne à chaque produit une **note « potentiel agent » sur 100** (5 sous-notes sur 20 : taille de la marque, absence en France, potentiel en boutique, intérêt du public, prête à démarcher).
4. **Alertes sur le téléphone** (application GitHub) : produit à 60/100 ou plus, source en panne, collecte en échec.
5. Le **tableau de bord** est ici : https://mathiasburdet.github.io/radar-cuisine/ (nouveautés, fiche prête à démarcher, ton suivi, état des sources).
6. **Chaque lundi à 7 h 47 (heure de Paris)**, une tâche planifiée Claude écrit le rapport de la semaine : elle lit ce que le radar a trouvé, cherche elle-même sur les plateformes que le radar ne peut pas lire (Kickstarter, Makuake, Wadiz…), vérifie les meilleurs produits, ajoute au plus 5 réglages au radar, met à jour le bureau et t'envoie un message. Son texte complet est plus bas.

## Où se règle chaque chose

| Je veux… | Où |
| --- | --- |
| ajouter ou couper une source, une recherche Google, un salon | `config/sources.json` |
| changer les mots qui servent à garder ou écarter | `config/mots-cles.json` |
| signaler une marque déjà installée en France | `config/marques-connues.txt` |
| ne plus voir un produit déjà cité dans un rapport | `config/deja-vus.txt` (marque + modèle, jamais un seul mot) |
| changer le seuil des alertes (60/100), les traductions | `config/reglages.json` |
| lancer une collecte tout de suite | GitHub, onglet *Actions* > *Collecte* > *Run workflow* |
| voir ce que le lundi a ajouté au radar, et pourquoi | `docs/data/journal-ameliorations.md` |
| voir les vérifications faites par le lundi | `docs/data/verifications.json` |
| synchroniser ton suivi entre ordinateur et téléphone | `outils/LISEZMOI-google-sheets.md` |
| changer le texte de la tâche du lundi | sur claude.ai, dans les tâches planifiées du projet « Création d'entreprise » (puis recopier le texte ici) |

Le lundi n'a le droit que d'**ajouter** (5 réglages au plus). Un contrôle automatique (`garde-fou.yml`) annule tout ajout qui supprime, modifie ou cache de bons produits, et t'envoie une alerte. Tes propres modifications ne sont pas contrôlées.

## Où vit chaque chose

| Quoi | Où | Sauvegardé dans ce dépôt ? |
| --- | --- | --- |
| Code, réglages, base des produits, vérifications | ce dépôt GitHub | oui |
| Tableau de bord | GitHub Pages (dossier `docs/`) | oui |
| Tâche planifiée du lundi | claude.ai, projet « Création d'entreprise » | copie dans ce fichier |
| Rapports du lundi | Claude Docs sur claude.ai (liens plus bas) | liens seulement |
| Bureau des agents (bloc « Radar cuisine ») | page claude.ai : https://claude.ai/artifact/9L4tEw3LwVhTMYmxZYdZ1Y | non |
| Liste détaillée des produits déjà cités (`deja-vus.md`) et liste des rapports (`editions.md`) | `veille-cuisine/` de ce dépôt (copie du 14 déc.). Jusqu'à la bascule de la tâche du lundi, celle-ci écrit encore dans les fichiers du projet claude.ai : c'est eux qui font foi | oui |
| Historique des versions de la tâche, audits | fichiers du projet claude.ai (`radar-cuisine-audit/`), recopiés dans l'espace Jarvis le 11 déc. | non |
| Ton suivi de prospection (statuts, notes) | ton navigateur, et ta feuille Google Sheets si tu l'as installée | non (volontairement : il est privé) |

## Comptes et accès

Aucun mot de passe, code ni clé n'est écrit ici, et il ne faut jamais en mettre : **le dépôt est public**.

- **GitHub** (compte `MathiasBurdet`) : le dépôt, les collectes automatiques (GitHub Actions), le tableau de bord (GitHub Pages) et les alertes. Gratuit tant que le dépôt est public.
- **Application GitHub sur le téléphone** : reçoit les alertes.
- **claude.ai** (projet « Création d'entreprise ») : la tâche du lundi, les rapports, le bureau, les fichiers du projet.
- **Google** (facultatif) : la feuille « Suivi radar cuisine » et son script. L'adresse du script et le code secret ne sont enregistrés que dans ton navigateur (onglet ⚙︎ du tableau de bord).
- **Services gratuits sans compte** : MyMemory (traductions, limité par jour), Banque centrale européenne (taux de change).

## Historique des modifications

| Date | Changement |
| --- | --- |
| 1er déc. 2026 | Création du radar : collecte, tri, base et tableau de bord. Dans la journée : collecte toutes les 4 heures, lecture des articles, PledgeBox et Ulule, note « potentiel agent », alertes GitHub, suivi dans le temps, taux de change de la BCE, synchro Google Sheets. |
| 1er déc. 2026 | PR 6 : aliments, levées de fonds et campagnes ratées écartés ; montants japonais et coréens lus. |
| 1er déc. 2026 | Garde-fou et journal pour les ajouts automatiques du lundi. |
| 1er déc. 2026 | PR 8 : audit sur 30 jours, moins de bons produits écartés à tort (10 retrouvés). |
| 1er déc. 2026 | PR 9 : sources de tous les pays (26 éditions Google Actualités, CAMPFIRE, flyingV, 30 flux, salons). La tâche du lundi passe en version 7. |
| 1er déc. 2026 | 1er rapport du lundi : https://claude.ai/artifact/UXzYDvxt7x8yBufuA2mHB2 |
| 2 déc. 2026 | Audit des failles (24 constats). PR 12 corrige les points critiques et importants : collecte jamais perdue, alerte si échec, garde-fou automatique sur GitHub, liens Google Actualités lus, doublons regroupés, contacts des marques, bouton « Écrire à la marque ». |
| 7 déc. 2026 | 2e rapport : https://claude.ai/artifact/9A9PeWDFhnVq8mYW3KQM8M. Premiers ajouts automatiques (une recherche GREEN FUNDING, le mot シェイカー, les grands groupes Nitori et Lidl). |
| 8 déc. 2026 | Tâche du lundi : nouvelle étape 4, qui met à jour le bloc « Radar cuisine » du bureau. Création de ce carnet de suivi. |
| 14 déc. 2026 | 3e rapport : https://claude.ai/artifact/7f7s1sV6zbco7LeWVRYjhG. Ajouts automatiques : grands groupes Tetra Pak, Iwatani, KitchenAid (coréen), exclusion « (reg. $ », marque connue Govee. |
| 14 déc. 2026 | Migration vers Jarvis : `deja-vus.md` et `editions.md` recopiés depuis les fichiers du projet claude.ai dans `veille-cuisine/`. La tâche du lundi les lira ici après la bascule (prévue avant le 21 déc.). |

Les ajouts automatiques du lundi sont détaillés semaine par semaine dans `docs/data/journal-ameliorations.md`.

## Points fragiles à connaître

- **Dépôt public** : n'importe qui peut lire les produits, les vérifications et les argumentaires du lundi. Ton suivi de prospection, lui, reste privé. Passer en privé coûterait environ 4 $ par mois (pour garder le tableau de bord).
- **Ton adresse e-mail** apparaît dans quelques anciens enregistrements du dépôt. Pour la masquer à l'avenir : GitHub > *Settings* > *Emails* > cocher « Keep my email address private ».
- **Sources en panne** : Barista Magazine, Crowdfund Insider, Trend Hunter et Perfect Daily Grind ont des alertes ouvertes (au 8 déc.). Les alertes de panne ne se ferment pas toutes seules : ferme-les à la main sur GitHub quand elles ne servent plus.
- **Ce que le radar ne lit pas** (règles des sites) : Kickstarter, Indiegogo, BackerKit, Wadiz, Zeczec, Amazon… C'est pour ça que la recherche du lundi est indispensable.
- **Notes automatiques** : les articles Google Actualités sans prix ni site ont souvent la même note. La note aide à trier, elle ne remplace pas le jugement.
- **Traductions** gratuites et limitées par jour : certaines descriptions peuvent manquer.
- **Ce qui n'est pas dans ce dépôt** (voir « Où vit chaque chose ») : les rapports restent sur claude.ai. La liste détaillée des produits déjà cités est copiée dans `veille-cuisine/` depuis le 14 déc. ; d'ici la bascule, la tâche du lundi complète encore la version claude.ai, à recopier ici si un lundi passe avant la bascule.
- **La tâche du lundi** vit sur claude.ai : si tu la changes là-bas, pense à recopier le nouveau texte ci-dessous (ou demande à Claude de le faire).

## Texte actuel de la tâche planifiée du lundi

Nom : « Radar hebdo cuisine et électroménager (v7, plateformes de tous les pays) ». Chaque lundi à 7 h 47, heure de Paris. Texte en vigueur au 8 décembre 2026 :

~~~text
Édition hebdomadaire du « Radar hebdo cuisine et petit électroménager » pour Mathias (projet « Création d'entreprise »). Réponds en français simple.

ÉTAPE 0 : OUVRIR LE DÉPÔT EN ÉCRITURE (avant tout le reste)
- Le dépôt MathiasBurdet/radar-cuisine est normalement déjà dans la session (dans /home/user/radar-cuisine). Sinon, attache-le avec l'outil mcp__claude-code-remote__add_repo (charge-le avec ToolSearch si besoin), puis clone-le.
- Fais git pull origin main pour partir de la dernière collecte.

ÉTAPE 1 : LIRE CE QUE LE RADAR A DÉJÀ COLLECTÉ (point de départ obligatoire)
- Le logiciel « radar-cuisine » collecte les nouveautés toutes les 4 heures dans ce dépôt.
- Lis docs/data/semaine.md et docs/data/produits.json (à défaut : https://raw.githubusercontent.com/MathiasBurdet/radar-cuisine/main/docs/data/semaine.md).
- Si ce fichier est inaccessible, dis-le dans le message final et continue avec l'étape 2 seulement.
- Les candidates sont classées par note « potentiel agent » sur 100 (5 sous-notes sur 20 : taille de la marque, absence en France, potentiel en boutique, intérêt du public, prête à démarcher). Chaque candidate a un identifiant entre crochets, par exemple [c918e0c4b974].
- Pour chaque candidate, le radar peut donner une « Description (traduite automatiquement) » et une date de sortie (« Sortie : … » ou « Déjà disponible ») avec sa source. Ce sont des aides automatiques : relis-les et corrige-les si besoin.
- Examine chaque candidate : garde-la, ou écarte-la avec une raison courte (liste « Écartées cette semaine » en fin de rapport). Les notes du radar sont des règles automatiques : c'est à toi de juger.
- Pour les 15 premières candidates (retenues ou écartées), vérifie au minimum : présence en France (Amazon.fr, Fnac, Darty, Google France), taille approximative de la marque (LinkedIn, site, presse), site officiel, contact public, prix public, date de sortie. Ces vérifications serviront à l'étape « Après la recherche ».

ÉTAPE 2 : COMPLÉTER PAR TA PROPRE RECHERCHE (obligatoire : l'audit du 1er décembre a montré que près de la moitié des bonnes nouveautés n'arrivent jamais dans le radar)
Le radar ne lit pas Kickstarter ni Indiegogo directement. Consulte donc toi-même, comme le ferait une personne :
- Kickstarter, pages « les plus récents » : https://www.kickstarter.com/discover/advanced?term=<mot>&sort=newest pour au moins ces mots : kitchen, coffee, espresso, grinder, cooking, cookware, pan, knife, grill, oven, kettle, tea, cocktail, bottle, food storage. Garde les projets lancés dans les 7 derniers jours ou à venir, en catégorie design de produits, gadgets, matériel ou artisanat.
- Makuake (catégorie cuisine et nouveautés), Wadiz (주방, 커피), Indiegogo et BackerKit (kitchen, coffee).
- Plateformes que le radar ne peut pas lire lui-même (elles refusent les programmes), à consulter aussi : Zeczec 嘖嘖 (Taïwan : 廚房, 咖啡, 鍋), GREEN FUNDING (Japon : キッチン, コーヒー), Tumblbug (Corée : 주방, 커피), Startnext (Allemagne : Küche, Kaffee), KissKissBankBank (France : cuisine, café).
- Le radar lit déjà lui-même PledgeBox (Kickstarter), Ulule, CAMPFIRE (Japon) et flyingV (Taïwan) : inutile de les fouiller, sauf pour vérifier un produit.
Pour chaque bon produit trouvé ainsi, note dans la partie « Qualité du radar » si le radar l'avait vu (cherche son nom dans docs/data/produits.json, y compris les fiches « exclu ») ou non, et pourquoi d'après toi (source absente, mot manquant, mot exclu).

AVANT DE RETENIR UN PRODUIT : lis /mnt/project-files/veille-cuisine/deja-vus.md. Tout produit qui y figure est exclu.

Tu es analyste en veille produits pour un agent commercial qui veut faire
arriver en France des nouveautés de petites marques étrangères.

CATÉGORIE : cuisine et petit électroménager (machines à café, moulins,
appareils de cuisson, ustensiles innovants, conservation, boissons).

PÉRIODE : produits lancés ou annoncés dans les 7 derniers jours, ou en
précommande / financement participatif en cours.

CRITÈRES DE SÉLECTION (garder seulement si tout est vrai) :
1. Marque indépendante de moins de 100 salariés, pas un grand groupe
2. Produit absent ou introuvable en France (vérifie Amazon.fr, Fnac, Darty, Google France)
3. Prix de vente entre 30 et 400 €
4. Un signal d'intérêt : financement réussi, liste d'attente, couverture presse ou avis

POUR CHAQUE PRODUIT RETENU (10 maximum, classés du plus prometteur au moins prometteur) :
- Nom, marque, pays, lien officiel
- Description courte en français : 1 à 2 phrases (environ 25 mots), ce qu'est le produit et ce qui le rend nouveau, sans jargon ni texte publicitaire, uniquement à partir de sources lues
- Date de sortie, SEULEMENT si une source la donne, avec la précision la plus juste : « Sortie : 12 mars 2027 » (date exacte), « Sortie : mars 2027 » (mois), « Sortie : printemps 2027 » ou « Sortie : T2 2027 » (période), « Sortie : 2027 » (année), « Déjà disponible » (déjà en vente), suivie du lien de la source. Si aucune source ne la donne, n'écris RIEN pour la date : ne devine jamais.
- Prix
- Signal d'intérêt (chiffres précis ; indique aussi dans combien d'articles le radar l'a vu)
- Disponibilité en France : absente / limitée / déjà présente, avec la preuve
- Contraintes pour la France : marquage CE, contact alimentaire, prise électrique, éco-contribution
- Contact de la marque (site, e-mail, LinkedIn du fondateur si public)
- Note sur 10 et la raison en une phrase
- Origine : « radar » ou « recherche complémentaire »

RÈGLES :
- Cite une source pour chaque information. Si tu n'as pas pu vérifier, écris « non vérifié » (sauf pour la date de sortie : rien du tout).
- N'invente jamais un chiffre, un prix, une date ou un contact.
- Exclus tout produit déjà présent dans les rapports précédents.

FORMAT : un tableau récapitulatif (avec une colonne « Sortie », vide si inconnue), puis une fiche par produit, puis 3 lignes sur les tendances de la semaine, puis la liste « Écartées cette semaine » (une ligne par candidate du radar écartée, avec la raison), puis une partie « Qualité du radar » : combien de produits retenus venaient du radar, combien de ta recherche complémentaire, les réglages que tu as ajoutés (étape 3c) avec leur raison, et ceux que tu proposes sans les avoir ajoutés.

APRÈS LA RECHERCHE :
1. Publie le rapport comme Claude Doc intitulé « Radar cuisine – semaine du <date du lundi> ».
2. Ajoute chaque produit retenu en bas de /mnt/project-files/veille-cuisine/deja-vus.md, sous « Éditions hebdomadaires » (format : Produit | Marque | Pays | Édition du <date> | Lien), puis relis le fichier pour vérifier l'écriture. Ajoute aussi une ligne dans /mnt/project-files/veille-cuisine/editions.md avec la date et le lien du rapport.
3. Écris dans le dépôt MathiasBurdet/radar-cuisine (obligatoire, ne saute pas cette étape) :
   a. Ajoute le nom de chaque produit retenu (un par ligne) à la fin de config/deja-vus.txt.
   b. Dans docs/data/verifications.json, ajoute ou mets à jour une entrée par candidate vérifiée, avec son identifiant comme clé (garde l'entrée « _aide » et les entrées existantes). Champs : nom, marque, pays, france (« absente », « limitée » ou « présente »), preuve_france (lien), salaries (nombre approximatif, sans texte), site, contact, prix_eur (nombre), contraintes (une phrase), argumentaire (2 phrases en français pour convaincre une boutique), description_fr (1 à 2 phrases, environ 25 mots), sortie (texte exact de l'échelle, par exemple « mars 2027 » ou « Déjà disponible », SEULEMENT si une source la donne), sortie_source (lien), note_ia (sur 10), date (AAAA-MM-JJ). Laisse vide tout champ non vérifié : n'invente rien. Vérifie avec python3 -m json.tool que le fichier reste un JSON valide.
   c. AMÉLIORER LE RADAR (garde-fous obligatoires) : à partir de ce que tu as constaté cette semaine, ajoute au plus 5 réglages au total, et seulement s'ils sont justifiés par un exemple concret de la semaine :
      - une source manquée : un flux RSS dans config/sources.json (liste « flux », format {"nom": …, "url": …, "type": …, "filtre": true, "actif": true}), seulement après avoir vérifié avec curl que l'adresse renvoie bien du RSS ou de l'Atom ;
      - une recherche Google Actualités (config/sources.json, « recherches_google_news », sous le code d'une édition qui existe déjà dans « _editions », par exemple « it », « sv » ou « zh-TW ») ;
      - un mot-clé dans config/mots-cles.json : « objets » pour un type d'ustensile manqué, « a_exclure » pour un bruit écarté plusieurs fois (toujours une expression précise comme « market size » ou « wine bar », jamais un mot seul comme « market » ou « bar » qui écarterait aussi des lancements), « grands_groupes » pour un grand groupe ;
      - une marque déjà installée en France dans config/marques-connues.txt (un nom par ligne).
      Règles : n'enlève et ne modifie jamais rien d'existant, ne touche pas à config/reglages.json ni au code, n'ajoute rien de douteux (dans le doute, propose-le seulement dans le rapport).
      Ensuite fais git fetch origin main puis lance python3 outils/verifier_reglages.py. S'il affiche une ERREUR, annule tes changements de réglages avec git checkout -- config/sources.json config/mots-cles.json config/marques-connues.txt et signale-le dans le rapport.
      Note chaque ajout à la fin de docs/data/journal-ameliorations.md : « - <date> : <fichier> : <ajout> : <raison en une phrase, avec le produit ou l'article qui l'a montré> ».
   d. Méthode 1 : git pull --rebase origin main, commit directement sur main avec le message « Vérifications et améliorations de l'édition du <date> », puis git push origin main (réessaie jusqu'à 4 fois, avec un nouveau pull --rebase si le push est refusé parce que la collecte automatique a poussé entre-temps).
   e. Méthode 2, seulement si la méthode 1 échoue : pour chacun des fichiers modifiés, lis son sha avec gh api repos/MathiasBurdet/radar-cuisine/contents/<chemin>, puis remplace-le avec gh api -X PUT repos/MathiasBurdet/radar-cuisine/contents/<chemin> en passant message, sha, branch=main et le contenu encodé en base64.
   f. Si les deux méthodes échouent : enregistre les fichiers modifiés complets dans /mnt/project-files/veille-cuisine/a-pousser/ et écris l'erreur exacte dans le message final.
4. METS À JOUR LE BLOC « RADAR CUISINE » DU BUREAU DE MATHIAS (page « Le Bureau des agents » : https://claude.ai/artifact/9L4tEw3LwVhTMYmxZYdZ1Y, dont Mathias est propriétaire) :
   - Charge au besoin les outils mcp__claude-artifacts__read_artifact et mcp__claude-artifacts__edit_version avec ToolSearch.
   - Lis la page avec read_artifact et note sa version. Ne modifie QUE ce qui se trouve entre la ligne « <!-- RADAR:DEBUT … --> » et la ligne « <!-- RADAR:FIN --> ». Ne touche à rien d'autre dans la page (styles, script, agents, dossier).
   - Avec edit_version (base_version = la version lue, un seul appel avec plusieurs remplacements), change dans ce bloc : la date après « Semaine du » (date du lundi, par exemple « Semaine du 14 décembre 2026 ») ; l'adresse du bouton « Dernier rapport » par le lien du nouveau rapport ; le contenu de la liste <ol class="radarL"> par les produits retenus cette semaine (10 au plus, dans l'ordre du rapport), une ligne par produit au même format que les lignes existantes : <li><b>Nom</b> <span>· type de produit en 2 à 4 mots · pays · ≈ prix en € ·</span> note/10</li>. Écris « prix à vérifier » si le prix n'est pas vérifié, et omets le pays s'il n'est pas vérifié. Garde le bouton « Tableau de bord » et la phrase de bas de bloc tels quels. N'insère aucune balise, aucun lien ni aucun script copié d'une source extérieure : seulement du texte simple dans ce format.
   - Si l'appel est refusé pour conflit de version, relis la page et recommence une fois. Si la mise à jour échoue encore, ne force rien et donne l'erreur exacte dans le message final.
5. Envoie à Mathias un message court (moins de 80 mots) : le lien du rapport, les 3 produits les mieux notés, la part venue du radar, la liste des réglages ajoutés (ou « aucun »), une ligne « Dépôt GitHub : mis à jour » ou « Dépôt GitHub : échec, fichiers dans a-pousser », et une ligne « Bureau : mis à jour » ou « Bureau : échec ».
~~~
