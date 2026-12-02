/**
 * Synchronisation du suivi de prospection du Radar cuisine avec Google Sheets.
 * À coller dans Extensions > Apps Script d'une feuille Google Sheets (mode d'emploi : LISEZMOI-google-sheets.md).
 * La feuille « Suivi » contient une ligne par produit : id, statut, note, titre, lien, maj.
 */

// Code secret : invente un mot de passe (par exemple 4 mots au hasard) et mets-le entre les guillemets,
// puis le même dans ⚙︎ du tableau de bord. Sans lui, personne ne peut lire ni modifier ton suivi, même avec l'adresse.
const CLE = "";

const COLONNES = ["id", "statut", "note", "titre", "lien", "maj"];

function feuille_() {
  const classeur = SpreadsheetApp.getActiveSpreadsheet();
  let f = classeur.getSheetByName("Suivi");
  if (!f) {
    f = classeur.insertSheet("Suivi");
    f.appendRow(COLONNES);
    f.setFrozenRows(1);
  }
  return f;
}

function json_(d) {
  return ContentService.createTextOutput(JSON.stringify(d)).setMimeType(ContentService.MimeType.JSON);
}

// Un texte qui commence par = + - @ serait pris pour une formule par Google Sheets : l'apostrophe le garde en texte.
function texte_(v) {
  const t = String(v ?? "");
  return /^[=+\-@]/.test(t) ? "'" + t : t;
}

function doGet(e) {
  if (CLE && (e.parameter.cle || "") !== CLE) return json_({erreur: "code secret incorrect"});
  const valeurs = feuille_().getDataRange().getValues();
  const lignes = valeurs.slice(1).map(l => Object.fromEntries(COLONNES.map((c, i) => [c, String(l[i] ?? "")])));
  return json_(lignes);
}

function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (CLE && (d.cle || "") !== CLE) return json_({erreur: "code secret incorrect"});
  if (!d.id) return json_({erreur: "id manquant"});
  const verrou = LockService.getScriptLock();
  verrou.waitLock(10000);
  try {
    const f = feuille_();
    const ids = f.getRange(1, 1, f.getLastRow(), 1).getValues().map(l => String(l[0]));
    const ligne = COLONNES.map(c => texte_(d[c]));
    const n = ids.indexOf(String(d.id));
    if (n > 0) f.getRange(n + 1, 1, 1, COLONNES.length).setValues([ligne]);
    else f.appendRow(ligne);
  } finally {
    verrou.releaseLock();
  }
  return json_({ok: true});
}
