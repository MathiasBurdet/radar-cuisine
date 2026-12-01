/**
 * Synchronisation du suivi de prospection du Radar cuisine avec Google Sheets.
 * À coller dans Extensions > Apps Script d'une feuille Google Sheets (mode d'emploi : LISEZMOI-google-sheets.md).
 * La feuille « Suivi » contient une ligne par produit : id, statut, note, titre, lien, maj.
 */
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

function doGet() {
  const valeurs = feuille_().getDataRange().getValues();
  const lignes = valeurs.slice(1).map(l => Object.fromEntries(COLONNES.map((c, i) => [c, String(l[i] ?? "")])));
  return ContentService.createTextOutput(JSON.stringify(lignes)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (!d.id) return ContentService.createTextOutput("id manquant");
  const verrou = LockService.getScriptLock();
  verrou.waitLock(10000);
  try {
    const f = feuille_();
    const ids = f.getRange(1, 1, f.getLastRow(), 1).getValues().map(l => String(l[0]));
    const ligne = COLONNES.map(c => d[c] ?? "");
    const n = ids.indexOf(String(d.id));
    if (n > 0) f.getRange(n + 1, 1, 1, COLONNES.length).setValues([ligne]);
    else f.appendRow(ligne);
  } finally {
    verrou.releaseLock();
  }
  return ContentService.createTextOutput("ok");
}
