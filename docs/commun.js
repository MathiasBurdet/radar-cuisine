// Fonctions partagées par le tableau de bord et la fiche produit.
const STATUTS = ["À trier", "À étudier", "Intéressant", "Marque contactée", "Boutique intéressée", "Accord signé", "Écarté"];
const CLE_SUIVI = "radar-cuisine-suivi";
const CLE_REGLAGES = "radar-cuisine-reglages";
const CLE_TRAD = "radar-cuisine-traductions";
const SOUS_NOTES = [["taille", "Taille de la marque"], ["france", "Absente de France"], ["boutique", "Potentiel en boutique"], ["interet", "Intérêt du public"], ["pret", "Prête à démarcher"]];

const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
// lien sûr : seulement http(s) ou mailto (un flux piégé ne peut pas glisser un lien « javascript: »)
const escLien = u => esc(/^(https?:\/\/|mailto:)/i.test(String(u ?? "").trim()) ? u : "#");
const fmtDate = s => s ? new Date(s).toLocaleDateString("fr-FR", {day: "numeric", month: "short"}) : "";
const euros = n => n == null ? "" : Math.round(n).toLocaleString("fr-FR") + " €";
const lireJSON = (cle, defaut) => { try { return JSON.parse(localStorage.getItem(cle)) ?? defaut } catch { return defaut } };
let suivi = lireJSON(CLE_SUIVI, {});
let reglages = lireJSON(CLE_REGLAGES, {});

async function chargerDonnees(fichier, defaut) {
  try { const r = await fetch("data/" + fichier + "?v=" + Date.now()); return r.ok ? await r.json() : defaut } catch { return defaut }
}

function nonLatin(t) { return /[぀-ヿ㐀-鿿가-힯]/.test(t || "") }
function langue(t) { return /[぀-ヿ]/.test(t) ? "ja" : /[가-힯]/.test(t) ? "ko" : "zh-TW" }

// Traduction automatique (service gratuit MyMemory, appelé depuis ton navigateur ; résultat gardé en mémoire)
async function traduire(texte) {
  const cache = lireJSON(CLE_TRAD, {});
  if (cache[texte]) return cache[texte];
  try {
    const r = await fetch(`https://api.mymemory.translated.net/get?q=${encodeURIComponent(texte.slice(0, 450))}&langpair=${langue(texte)}|fr`);
    const d = await r.json();
    const t = d?.responseData?.translatedText;
    if (t && !/MYMEMORY WARNING|QUERY LENGTH/i.test(t)) { cache[texte] = t; localStorage.setItem(CLE_TRAD, JSON.stringify(cache)); return t }
  } catch {}
  return null;
}

// ---- suivi de prospection (dans le navigateur, et dans Google Sheets si l'adresse est réglée)
function sauverSuivi() { localStorage.setItem(CLE_SUIVI, JSON.stringify(suivi)) }

// Chaque changement est marqué « en attente » jusqu'à ce qu'on le RELISE dans la feuille : le navigateur ne peut pas voir
// la réponse de Google à un envoi, donc on ne dit « Synchronisé » qu'après vérification. Ce qui n'est pas parti
// (pas de réseau, feuille injoignable) est renvoyé automatiquement à la prochaine ouverture du tableau de bord.
const adresseSync = () => reglages.sync + (reglages.cle ? "?cle=" + encodeURIComponent(reglages.cle) : "");
async function lireFeuille() {
  const d = await (await fetch(adresseSync())).json();
  if (!Array.isArray(d)) throw new Error(d?.erreur || "réponse inattendue");
  return d;
}

async function majSuivi(p, champs) {
  const s = suivi[p.id] ||= {};
  Object.assign(s, champs, {maj: new Date().toISOString(), titre: p.titre, lien: p.lien, attente: true});
  sauverSuivi();
  await envoyerAttente();
}

async function envoyerAttente() {
  const enAttente = Object.entries(suivi).filter(([, s]) => s.attente);
  if (!reglages.sync || !enAttente.length) return;
  for (const [id, s] of enAttente) {
    const {attente, ...ligne} = s;
    await fetch(reglages.sync, {method: "POST", mode: "no-cors", headers: {"Content-Type": "text/plain"}, body: JSON.stringify({id, ...ligne, cle: reglages.cle || ""})}).catch(() => {});
  }
  try {
    const feuille = Object.fromEntries((await lireFeuille()).map(l => [l.id, l]));
    for (const [id, s] of enAttente) if (feuille[id] && feuille[id].maj === s.maj) delete suivi[id].attente;
    sauverSuivi();
  } catch {}
  const reste = Object.values(suivi).filter(s => s.attente).length;
  etatSync(reste ? `⚠ ${reste} modification${reste > 1 ? "s" : ""} pas encore enregistrée${reste > 1 ? "s" : ""} dans Google Sheets (gardée${reste > 1 ? "s" : ""} ici, nouvel essai à la prochaine ouverture).` : "✓ Synchronisé avec Google Sheets (vérifié).");
}

async function recupererSuivi() {
  if (!reglages.sync) return;
  try {
    for (const l of await lireFeuille()) {
      if (!l.id) continue;
      const local = suivi[l.id];
      if (local?.attente) continue;  // une modification pas encore envoyée passe avant la feuille
      if (!local || (l.maj || "") > (local.maj || "")) suivi[l.id] = {statut: l.statut, note: l.note, maj: l.maj, titre: l.titre, lien: l.lien};
    }
    sauverSuivi();
    etatSync("✓ Synchronisé avec Google Sheets");
  } catch (e) { etatSync(/secret/i.test(e.message) ? "✕ Code secret refusé par ta feuille Google : vérifie-le dans ⚙︎." : "Google Sheets injoignable : suivi de cet appareil affiché") }
  await envoyerAttente();
}
// Teste l'adresse Google Sheets et renvoie un message clair (affiché dans ⚙︎ après « Enregistrer »)
async function testerSync(url) {
  if (!url) return "Adresse vide : le suivi reste sur cet appareil.";
  if (!/^https:\/\/script\.google\.com\/macros\/s\/[^/]+\/exec$/.test(url))
    return "✕ Adresse incorrecte : elle doit commencer par https://script.google.com/macros/s/ et finir par /exec (copie l'« URL de l'application Web », pas l'ID de déploiement ni l'adresse de l'éditeur).";
  try {
    const r = await fetch(adresseSync());
    const t = await r.text();
    try { const l = JSON.parse(t); if (l?.erreur) return "✕ Ta feuille refuse le code secret : mets dans ⚙︎ exactement le même code que dans le script (ligne CLE)."; if (Array.isArray(l)) return `✓ Connexion à Google Sheets réussie (${l.length} produit${l.length > 1 ? "s" : ""} dans ta feuille).`; } catch {}
    return "✕ Google répond, mais pas avec ton suivi. Vérifie que tu as collé tout le programme puis refait « Déployer > Nouveau déploiement ».";
  } catch {
    return "✕ Google Sheets refuse la connexion. Le plus souvent : « Qui peut accéder » n'est pas réglé sur « Tout le monde » (pas « Tout utilisateur disposant d'un compte Google »). Refais « Déployer > Nouveau déploiement » avec ce réglage et colle la nouvelle adresse.";
  }
}
function etatSync(t) { const e = document.getElementById("etatSync"); if (e) e.textContent = t }

function sparkline(points, largeur = 140, hauteur = 34) {
  if (points.length < 2) return "";
  const max = Math.max(...points), min = Math.min(...points), dx = largeur / (points.length - 1);
  const y = v => hauteur - 3 - (max === min ? 0.5 : (v - min) / (max - min)) * (hauteur - 6);
  const d = points.map((v, i) => `${i ? "L" : "M"}${(i * dx).toFixed(1)},${y(v).toFixed(1)}`).join("");
  return `<svg class="spark" viewBox="0 0 ${largeur} ${hauteur}" width="${largeur}" height="${hauteur}" aria-hidden="true"><path d="${d}" fill="none" stroke="var(--acc)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${((points.length - 1) * dx).toFixed(1)}" cy="${y(points.at(-1)).toFixed(1)}" r="3" fill="var(--acc)"/></svg>`;
}

function serieCollecte(p) {
  const h = p.historique || {};
  return Object.keys(h).sort().map(d => h[d].collecte_eur).filter(v => v != null);
}

// Date de sortie (seulement si trouvée dans un texte collecté) et description courte en français
const PRECISIONS = {jour: "date exacte", mois: "mois", periode: "période", annee: "année", disponible: "déjà en vente"};
// une date ou une description vérifiée par le rapport du lundi (verifications.json) passe avant celle trouvée automatiquement
function infosSortie(p) {
  const v = p.verif || {};
  if (v.sortie) return {texte: v.sortie, precision: /dispo/i.test(v.sortie) ? "disponible" : "", source: v.sortie_source || p.lien, extrait: "vérifié par le rapport du lundi"};
  return p.sortie;
}
function sortieTexte(p) { const s = infosSortie(p); return !s ? "" : s.precision === "disponible" ? "Déjà disponible" : "Sortie : " + s.texte }
function sortieTag(p) {
  const s = infosSortie(p); if (!s) return "";
  return `<a class="tag sortie" href="${escLien(s.source)}" target="_blank" rel="noopener" title="Précision : ${PRECISIONS[s.precision] || s.precision}. Phrase trouvée : « ${esc(s.extrait)} »">📅 ${esc(sortieTexte(p))}</a>`;
}
function descriptionFr(p) { return p.verif?.description_fr || p.description_fr?.texte || "" }
