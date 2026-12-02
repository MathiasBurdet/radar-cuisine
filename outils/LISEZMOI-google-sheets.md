# Retrouver ton suivi sur tous tes appareils (Google Sheets, gratuit, 5 minutes)

Sans ce réglage, les statuts (« Intéressant », « Marque contactée »…) et tes notes restent sur l'appareil où tu les as saisis.
Avec, ils sont enregistrés dans une feuille Google Sheets à toi, que tu peux aussi ouvrir et trier comme un tableur.

1. Crée une feuille vide sur [sheets.new](https://sheets.new) et nomme-la « Suivi radar cuisine ».
2. Menu **Extensions > Apps Script**. Efface le contenu, colle tout le fichier [`suivi-google-sheets.gs`](suivi-google-sheets.gs), puis clique sur l'icône disquette.
   Ligne `const CLE = "";` : invente un code secret (par exemple 4 mots au hasard) et écris-le entre les guillemets.
3. Bouton **Déployer > Nouveau déploiement**. Roue dentée > **Application Web**.
   - Exécuter en tant que : **Moi**
   - Qui peut accéder : **Tout le monde**
   - Clique sur **Déployer**, puis **Autoriser l'accès** et choisis ton compte Google. Si Google affiche « application non validée », clique sur « Paramètres avancés » puis « Accéder au projet ».
4. Copie l'**URL de l'application Web** (elle se termine par `/exec`).
5. Sur le tableau de bord, onglet **⚙︎**, colle l'adresse, écris le même code secret et touche **Enregistrer**. Refais l'étape 5 sur ton téléphone.

À savoir : grâce au code secret, une personne qui connaîtrait l'adresse ne peut ni lire ni modifier ton suivi. L'adresse et le code ne sont enregistrés que dans ton navigateur, jamais dans le dépôt public.

**Tu avais déjà installé le script ?** Remplace son contenu par la nouvelle version (avec ton code secret), puis **Déployer > Gérer les déploiements > ✏️ > Version : Nouvelle version > Déployer** (l'adresse ne change pas), et ajoute le code dans ⚙︎ sur chaque appareil.
