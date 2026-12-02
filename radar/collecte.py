#!/usr/bin/env python3
"""Radar des nouveautés cuisine : collecte quotidienne.

Lit les flux RSS listés dans config/sources.json et les recherches Google Actualités,
garde les articles qui parlent de nouveautés cuisine, les note, fusionne les doublons
et écrit la base dans docs/data/. N'utilise que la bibliothèque standard de Python.

Lancement :  python radar/collecte.py
"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrichir  # noqa: E402
import financement  # noqa: E402
import plateformes  # noqa: E402
import potentiel  # noqa: E402
import description  # noqa: E402
import sortie  # noqa: E402
from enrichir import nom_produit  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
CONFIG = RACINE / "config"
DATA = RACINE / "docs" / "data"

AGENT = "Mozilla/5.0 (compatible; RadarCuisine/1.0; veille produits personnelle)"
CONSERVATION_JOURS = 180
FENETRE_DOUBLON_JOURS = 21
SEUIL_SCORE = 20
RE_LEVEE = re.compile(r"\b(raises?|raised|secures?|closes?)\s+(an?\s+)?(\$|€|£|us\$)?\s?[\d.,]+\s?(m|mn|million|b|bn|billion)\b|\bseries [a-e]\b|\bseed round\b|\bfunding round\b|\blève\s+[\d.,]+\s?millions?")
RE_CROWD = re.compile(r"kickstarter|indiegogo|backerkit|ulule|makuake|wadiz|crowdfund|campfire|green funding|zeczec|flyingv|startnext|kisskissbankbank"
                      r"|eppela|verkami|catarse|tumblbug|pozible|hithit|headstart|finanziamento collettivo|micromecenazgo|financiamento coletivo"
                      r"|マクアケ|クラウドファンディング|クラファン|応援購入|キャンプファイヤー|와디즈|텀블벅|펀딩|嘖嘖|募資|众筹|眾籌|集資")
BONUS_SOURCE = {"media design": 12, "media gadgets": 12, "media cuisine": 6, "media café": 6, "lancements": 10, "media tendances": 12, "financement participatif": 15, "recherche locale": 8}
MAINTENANT = dt.datetime.now(dt.timezone.utc)
DIAGNOSTIC = [d.strip() for d in os.environ.get("DIAGNOSTIC", "").split(",") if d.strip()]

# éditions de Google Actualités connues d'office ; les autres se règlent dans sources.json (« _editions »)
GOOGLE_NEWS_LANGUES = {
    "en": ("en-US", "US", "US:en"),
    "de": ("de", "DE", "DE:de"),
    "ja": ("ja", "JP", "JP:ja"),
    "ko": ("ko", "KR", "KR:ko"),
    "fr": ("fr", "FR", "FR:fr"),
    "it": ("it", "IT", "IT:it"),
    "es": ("es", "ES", "ES:es"),
    "zh-TW": ("zh-TW", "TW", "TW:zh-Hant"),
}

RE_FINANCEMENT = re.compile(
    r"https?://(?:www\.)?(?:kickstarter\.com/projects/[\w\-]+/[\w\-]+|indiegogo\.com/projects/[\w\-]+"
    r"|backerkit\.com/(?:c/)?projects/[\w\-]+/[\w\-]+|ulule\.com/[\w\-]+|makuake\.com/project/[\w\-]+"
    r"|wadiz\.(?:kr|io)/(?:web/campaign/detail|funding)/\d+|camp-fire\.jp/projects/(?:view/)?\d+|greenfunding\.jp/[\w\-]+/projects/\d+"
    r"|zeczec\.com/projects/[\w\-]+|flyingv\.cc/projects/\d+|startnext\.com/[\w\-]+|kisskissbankbank\.com/(?:fr/|en/)?projects/[\w\-]+"
    r"|eppela\.com/projects/\d+[\w\-]*|verkami\.com/projects/\d+[\w\-]*|catarse\.me/[\w\-]+|tumblbug\.com/[\w\-]+|pledgebox\.com/projects/[\w\-]+)",
    re.I,
)
# Article de recherche Google sans annonce de produit (test, avis, prix reçu, ouverture d'un café…) : il faut au moins
# un signe de lancement, de financement participatif ou de création d'un objet.
RE_CREATION = re.compile(r"\b(?:created?|invent(?:s|ed|or|ó|a|e)?|designed|to market|creó|crea|ideó|inventato|ha creato|erfunden|entwickelt)\b"
                         r"|開発|考案|登場|発売|販売開始|개발|선보|출시")
RE_PRIX = re.compile(r"(?:[$€£]\s?\d[\d,.]*|\d[\d,.]*\s?(?:€|eur|euros|usd|dollars))", re.I)
RE_BALISE = re.compile(r"<[^>]+>")
RE_IMG = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)
RE_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")


# ---------------------------------------------------------------- outils


def lire_json(chemin: Path, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return defaut


def ecrire_json(chemin: Path, donnees) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def telecharger(url: str, essais: int = 2) -> bytes:
    derniere = None
    for essai in range(essais):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=30) as rep:
                return rep.read()
        except Exception as exc:  # noqa: BLE001 - on veut tout attraper et continuer
            derniere = exc
            time.sleep(2 + 3 * essai)
    raise RuntimeError(f"{type(derniere).__name__}: {derniere}")


def texte_brut(valeur: str | None) -> str:
    if not valeur:
        return ""
    valeur = html.unescape(RE_BALISE.sub(" ", valeur))
    return re.sub(r"\s+", " ", valeur).strip()


def date_iso(valeur: str | None) -> str | None:
    if not valeur:
        return None
    valeur = valeur.strip()
    try:
        d = email.utils.parsedate_to_datetime(valeur)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(valeur.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def nettoyer_lien(lien: str) -> str:
    lien = (lien or "").strip()
    if "news.google." in lien:
        return lien
    p = urllib.parse.urlsplit(lien)
    requete = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith(("utm_", "ref", "fbclid", "gclid"))]
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower().removeprefix("www."), p.path.rstrip("/"), urllib.parse.urlencode(requete), ""))


def mots_titre(titre: str) -> set[str]:
    titre = titre.lower()
    if RE_CJK.search(titre):
        propre = re.sub(r"\s+", "", titre)
        return {propre[i : i + 2] for i in range(len(propre) - 1)}
    return {m for m in re.findall(r"[a-z0-9àâäéèêëîïôöùûüç']{3,}", titre) if m not in MOTS_VIDES}


MOTS_VIDES = {
    "the", "and", "for", "with", "this", "that", "your", "from", "new", "you", "are", "its", "into", "how",
    "les", "des", "une", "pour", "avec", "sur", "dans", "der", "die", "das", "und", "mit",
}


def meme_sujet(a: set[str], b: set[str], mots_courants: set[str]) -> bool:
    """Deux titres parlent du même produit s'ils partagent au moins 3 mots, dont un mot rare
    (un nom de marque ou de produit, absent des listes de mots-clés)."""
    if not a or not b:
        return False
    communs = a & b
    # titres japonais, coréens, chinois : comparés par paires de caractères, et souvent écrits très différemment
    # d'un site à l'autre (« ニトリとToffyのコラボ家電が登場 » / « ニトリ、キッチン家電ブランド「Toffy」とのコラボ家電を発売 ») :
    # il suffit d'un tiers de paires communes, à condition d'en avoir beaucoup
    if any(RE_CJK.search(x) for x in a) and any(RE_CJK.search(x) for x in b):
        return len(communs) >= 10 and len(communs) / min(len(a), len(b)) >= 0.35 and bool(communs - mots_courants)
    if len(communs) < 3 or len(communs) / min(len(a), len(b)) < 0.6:
        return False
    return bool(communs - mots_courants)


# ---------------------------------------------------------------- lecture des flux


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _enfant(elem, *noms):
    for e in elem:
        if _local(e.tag) in noms:
            return e
    return None


def analyser_flux(brut: bytes) -> list[dict]:
    """Lit un flux RSS ou Atom. Tolère les flux coupés ou mal formés."""
    try:
        racine = ET.fromstring(brut)
        elements = [e for e in racine.iter() if _local(e.tag) in ("item", "entry")]
    except ET.ParseError:
        texte = brut.decode("utf-8", "replace")
        elements = []
        for m in re.finditer(r"<(item|entry)\b.*?</\1>", texte, re.S):
            try:
                elements.append(ET.fromstring(m.group(0).replace("&nbsp;", " ")))
            except ET.ParseError:
                continue
    articles = []
    for e in elements:
        titre = _enfant(e, "title")
        lien = _enfant(e, "link")
        lien_txt = ""
        if lien is not None:
            lien_txt = (lien.text or "").strip() or lien.attrib.get("href", "")
        if not lien_txt:
            guid = _enfant(e, "guid", "id")
            lien_txt = (guid.text or "").strip() if guid is not None else ""
        desc_el = _enfant(e, "description", "summary", "content", "encoded")
        desc_brut = desc_el.text if desc_el is not None and desc_el.text else ""
        date_el = _enfant(e, "pubdate", "published", "updated", "date")
        image = ""
        for x in e.iter():
            nom = _local(x.tag)
            if nom in ("content", "thumbnail", "enclosure") and x.attrib.get("url") and re.search(r"\.(jpe?g|png|webp)", x.attrib["url"], re.I):
                image = x.attrib["url"]
                break
        if not image:
            m = RE_IMG.search(desc_brut or "")
            image = m.group(1) if m else ""
        source_el = _enfant(e, "source")
        articles.append({
            "titre": texte_brut(titre.text if titre is not None else ""),
            "lien": lien_txt,
            "resume_html": desc_brut or "",
            "resume": texte_brut(desc_brut)[:600],
            "date": date_iso(date_el.text if date_el is not None else None),
            "image": image,
            "editeur": texte_brut(source_el.text) if source_el is not None else "",
        })
    return [a for a in articles if a["titre"] and a["lien"]]


def flux_google_news(requete: str, langue: str, fenetre: str = "7d", editions: dict | None = None) -> str:
    """Adresse du flux d'une recherche. Lève KeyError si l'édition (langue/pays) est inconnue."""
    hl, gl, ceid = (editions or {}).get(langue) or GOOGLE_NEWS_LANGUES[langue]
    q = urllib.parse.quote(f"{requete} when:{fenetre}")
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"


# ---------------------------------------------------------------- notation


# mots dont le pluriel veut dire autre chose (« scales up », « sets », « presses » d'imprimerie)
SANS_PLURIEL = {"scale", "set", "press", "brand", "system", "station", "device"}


class MotExclu:
    """Un mot de la liste « a_exclure » et son motif de recherche (garde le mot pour expliquer l'exclusion)."""

    def __init__(self, mot: str, motif: re.Pattern):
        self.mot, self.motif, self.pattern = mot, motif, motif.pattern

    def search(self, texte: str):
        return self.motif.search(texte)


class Noteur:
    def __init__(self, mots: dict):
        self.categories = {c: [self._motif(m, pluriel=True) for m in l] for c, l in mots["categories"].items()}
        self.contexte = [self._motif(m, pluriel=True) for m in mots["contexte_cuisine"]]
        self.lancement = [self._motif(m) for m in mots["signaux_lancement"]]
        self.interet = [self._motif(m) for m in mots["signaux_interet"]]
        self.exclure = [MotExclu(m.strip(), self._motif(m)) for m in mots["a_exclure"]]
        connues = []
        chemin = CONFIG / "marques-connues.txt"
        if chemin.exists():
            connues = [l.strip() for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
        self.groupes = [(g, self._motif(g)) for g in mots["grands_groupes"]]
        # marques connues : respect des majuscules (« Global », « Tiger », « Niche » sont aussi des mots courants)
        ambigus = {"Global", "Tiger", "Niche", "Sage", "Kai", "Ember", "Buck", "Princess", "Eureka", "Fellow", "Lodge", "Weber", "Niche", "Graef", "Shun", "Thermos", "Peugeot", "Sistema", "Taurus", "Solac"}
        # (noms japonais, coréens, chinois : pas d'espace entre les mots, donc pas de limite de mot)
        self.connues = [(g, re.compile(re.escape(g)) if RE_CJK.search(g) else
                         re.compile(r"(?<![\w])" + re.escape(g) + r"(?![\w])", 0 if g in ambigus else re.I)) for g in connues]
        self.couteaux = [self._motif(m) for m in ("knife", "knives", "couteau", "messer", "包丁", "칼")]
        self.couteaux_ctx = [self._motif(m) for m in mots.get("couteaux_contexte", [])]
        self.objets = [self._motif(m, pluriel=True) for m in mots.get("objets", [])]
        generiques = {g.lower() for g in mots.get("objets_generiques", [])}
        self.objets_precis = [self._motif(m, pluriel=True) for m in mots.get("objets", []) if m.lower() not in generiques]
        self.aliments = [self._motif(m) for m in mots.get("aliments", [])]
        self.mots_bruts = [*mots["categories"].values(), mots.get("objets", [])]

    @staticmethod
    def _motif(mot: str, pluriel: bool = False):
        """pluriel=True : « tool » reconnaît aussi « tools », « pan » aussi « pans » (mots de cuisine et objets seulement)."""
        mot = mot.lower().strip()
        if RE_CJK.search(mot):
            return re.compile(re.escape(mot))
        fin = "(?:s|es)?" if pluriel and re.search(r"[a-z]$", mot) and mot not in SANS_PLURIEL else ""
        return re.compile(r"(?<![a-z0-9])" + re.escape(mot) + fin + (r"(?![a-z0-9])" if not mot.endswith(("carbonat", "brew")) else ""))

    @staticmethod
    def _compte(motifs, texte) -> int:
        return sum(1 for m in motifs if m.search(texte))

    def noter(self, art: dict, filtre: bool, type_source: str = "") -> dict | None:
        titre = art["titre"].lower()
        tout = f"{titre} {art['resume'].lower()}"
        cats = {c: self._compte(m, titre) * 2 + self._compte(m, tout) for c, m in self.categories.items()}
        cats = {c: n for c, n in cats.items() if n}
        pertinence = sum(cats.values()) + 2 * self._compte(self.contexte, titre) + self._compte(self.contexte, tout)
        if filtre and not cats:
            return None
        if filtre and pertinence < 3:
            return None
        financement = sorted({m.group(0) for m in RE_FINANCEMENT.finditer(art["resume_html"] + " " + art["lien"])})
        lancement = self._compte(self.lancement, tout)
        interet = self._compte(self.interet, tout)
        exclusions = [f"mot exclu « {m.mot} »" for m in self.exclure if m.search(titre)]
        if re.search(r"\$\d+ off|\d+\s?% off|\bdeal\b|\bsave \$|walmart|costco", titre):
            exclusions.append("promotion")
        if re.search(r"\bpage \d+\s*$", titre) or re.match(r"^(\d+|top \d+|ten|five|seven)\s", titre):
            exclusions.append("liste ou fil de forum")
        if cats.get("Ustensiles") and self._compte(self.couteaux, titre) and not self._compte(self.couteaux_ctx, tout):
            exclusions.append("couteau hors cuisine")
        # un aliment ou une boisson (thé, pain, miel…) sans objet nommé dans le titre : pas un ustensile
        if self._compte(self.aliments, titre) and not self._compte(self.objets_precis, titre):
            exclusions.append("aliment ou boisson")
        # levée de fonds d'entreprise (et non campagne de financement participatif)
        if RE_LEVEE.search(titre) and not RE_CROWD.search(tout):
            exclusions.append("levée de fonds d'entreprise")
        if type_source.startswith("recherche") and not lancement and not financement and not RE_CROWD.search(tout) and not RE_CREATION.search(tout):
            exclusions.append("aucune annonce de produit (article de recherche Google)")
        groupe = next((g for g, m in self.groupes if m.search(titre)), "") or next((g for g, m in self.connues if m.search(art["titre"])), "")
        score = min(pertinence, 8) * 4 + min(lancement, 4) * 6 + min(interet, 3) * 5 + BONUS_SOURCE.get(type_source, 0)
        if financement or RE_CROWD.search(tout):
            score += 18
        if exclusions:
            score -= 35
        if self.objets and not financement and not self._compte(self.objets, tout):
            score -= 25
        if groupe:
            score -= 25
        score = max(0, min(100, score))
        return {
            "score": score,
            "categories": sorted(cats, key=cats.get, reverse=True),
            "financement": financement,
            "grand_groupe": groupe,
            "exclu": bool(exclusions),
            "raisons_exclusion": exclusions,
            "prix": sorted(set(p.strip().rstrip(".,") for p in RE_PRIX.findall(art["resume"] + " " + art["titre"])))[:5],
        }


# ---------------------------------------------------------------- base


def charger_deja_vus() -> list[str]:
    chemin = CONFIG / "deja-vus.txt"
    if not chemin.exists():
        return []
    noms = []
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and len(ligne) >= 4:
            noms.append(ligne.lower())
    return noms


MOTS_COURANTS: set[str] = set()


CHAMPS_EN_PLUS = ("nom_produit", "marque", "pays", "fonds", "pledgebox", "description", "site_marque", "signaux_prets", "enrichi", "prix_eur",
                  "sortie_page", "livraison", "contacts", "lien_reel")
VERSION_LECTURE = 4  # passer à 3 pour relire toutes les pages quand on ajoute une information à chercher


def mention(nouveau: dict) -> dict:
    return {"source": nouveau["source"], "editeur": nouveau["editeur"], "titre": nouveau["titre"], "lien": nouveau["lien"], "date": nouveau["date"]}


def norm_financement(liens: list[str]) -> list[str]:
    return sorted({l.split("?")[0].rstrip("/").lower().replace("://www.", "://") for l in liens})


def fusionner(base: list[dict], nouveau: dict) -> bool:
    """Ajoute l'article à la base. Renvoie True si c'est une nouveauté, False si doublon."""
    lien = nettoyer_lien(nouveau["lien"])
    cle = mots_titre(nouveau["titre"])
    nouveau["financement"] = norm_financement(nouveau.get("financement", []))
    limite = (MAINTENANT - dt.timedelta(days=FENETRE_DOUBLON_JOURS)).isoformat()
    for item in base:
        meme_lien = lien in item["liens"]
        sujet = item["vu_le"] >= limite and meme_sujet(cle, set(item["cle"]), MOTS_COURANTS)
        meme_financement = bool(set(nouveau["financement"]) & set(item.get("financement", [])))
        if meme_lien or sujet or meme_financement:
            if not meme_lien:
                item["liens"].append(lien)
                item["mentions"].append(mention(nouveau))
            item["vu_dernier"] = MAINTENANT.isoformat(timespec="seconds")
            item["financement"] = sorted(set(item.get("financement", [])) | set(nouveau["financement"]))
            item["categories"] = item["categories"] or nouveau["categories"]
            item["image"] = item.get("image") or nouveau["image"]
            for k in CHAMPS_EN_PLUS:
                if nouveau.get(k) and not item.get(k):
                    item[k] = nouveau[k]
            if nouveau.get("fonds"):
                item["fonds"] = nouveau["fonds"]
            sources = {m["editeur"] or m["source"] for m in item["mentions"]}
            item["nb_sources"] = len(sources)
            item["score"] = min(100, max(item["score_base"], nouveau["score"]) + 6 * (len(sources) - 1))
            return False
    ident = hashlib.sha1(lien.encode()).hexdigest()[:12]
    item = {
        "id": ident,
        "titre": nouveau["titre"],
        "resume": nouveau["resume"],
        "lien": nouveau["lien"],
        "liens": [lien],
        "image": nouveau["image"],
        "source": nouveau["source"],
        "type_source": nouveau["type_source"],
        "editeur": nouveau["editeur"],
        "date_publication": nouveau["date"],
        "vu_le": MAINTENANT.isoformat(timespec="seconds"),
        "vu_dernier": MAINTENANT.isoformat(timespec="seconds"),
        "categories": nouveau["categories"],
        "financement": nouveau["financement"],
        "prix": nouveau["prix"],
        "grand_groupe": nouveau["grand_groupe"],
        "exclu": nouveau["exclu"],
        "raisons_exclusion": nouveau.get("raisons_exclusion", []),
        "deja_cite": nouveau["deja_cite"],
        "score_base": nouveau["score"],
        "score": nouveau["score"],
        "nb_sources": 1,
        "mentions": [mention(nouveau)],
        "cle": sorted(cle),
    }
    for k in CHAMPS_EN_PLUS:
        if nouveau.get(k):
            item[k] = nouveau[k]
    item.setdefault("nom_produit", nom_produit(nouveau["titre"]))
    base.append(item)
    return True


# ---------------------------------------------------------------- Kickstarter (optionnel)


def collecter_kickstarter(conf: dict, etat: list) -> None:
    if not conf.get("actif"):
        return
    chemin = DATA / "kickstarter.json"
    projets = lire_json(chemin, {})
    aujourd_hui = MAINTENANT.date().isoformat()
    for terme in conf.get("termes", []):
        url = f"https://www.kickstarter.com/discover/advanced.json?term={urllib.parse.quote(terme)}&state=live&sort=newest&page=1"
        nom = f"Kickstarter « {terme} »"
        try:
            donnees = json.loads(telecharger(url, essais=1))
            n = 0
            for p in donnees.get("projects", []):
                cle = str(p["id"])
                fiche = projets.setdefault(cle, {"historique": {}})
                fiche.update({
                    "nom": p.get("name"), "accroche": p.get("blurb"), "pays": p.get("country"),
                    "devise": p.get("currency"), "objectif": p.get("goal"), "lien": p.get("urls", {}).get("web", {}).get("project"),
                    "createur": (p.get("creator") or {}).get("name"), "fin": p.get("deadline"), "debut": p.get("launched_at"),
                    "categorie": (p.get("category") or {}).get("name"), "image": ((p.get("photo") or {}).get("med")),
                })
                fiche["historique"][aujourd_hui] = {"collecte": p.get("pledged"), "contributeurs": p.get("backers_count"), "usd": p.get("usd_pledged")}
                n += 1
            etat.append({"nom": nom, "ok": True, "articles": n, "retenus": n})
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "ok": False, "erreur": str(exc)[:200]})
        time.sleep(4)
    ecrire_json(chemin, projets)


def renoter(base: list[dict], noteur: "Noteur", deja_vus: list[str]) -> None:
    """Recalcule la note des fiches déjà en base avec les règles actuelles (utile quand on change les mots-clés)."""
    for item in base:
        art = {"titre": item["titre"], "resume": item.get("resume", ""), "resume_html": " ".join(item.get("financement", [])), "lien": item["lien"]}
        note = noteur.noter(art, False, item.get("type_source", ""))
        if not note:
            continue
        sources = {m["editeur"] or m["source"] for m in item["mentions"]}
        item["score_base"] = note["score"]
        item["score"] = min(100, note["score"] + 6 * (len(sources) - 1))
        item["grand_groupe"] = note["grand_groupe"]
        raisons = list(note["raisons_exclusion"])
        if note["score"] < SEUIL_SCORE:
            raisons.append(f"note trop basse ({note['score']} sur 100, minimum {SEUIL_SCORE})")
        if potentiel.etat_campagne(item.get("fonds") or {}) == "echec":
            raisons.append("campagne annulée ou échouée")
        item["exclu"] = bool(raisons)
        item["raisons_exclusion"] = raisons
        item["categories"] = note["categories"] or item["categories"]
        titre_min = item["titre"].lower()
        item["deja_cite"] = any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", titre_min) for n in deja_vus)


# ---------------------------------------------------------------- programme principal


def resume_semaine(base: list[dict]) -> None:
    depuis = (MAINTENANT - dt.timedelta(days=7)).isoformat()
    semaine = [i for i in base if i["vu_le"] >= depuis and not i["exclu"]]
    candidats = sorted((i for i in semaine if not i["grand_groupe"] and not i["deja_cite"]), key=lambda i: (-i.get("potentiel", 0), -i["score"]))
    autres = [i for i in semaine if i["grand_groupe"] or i["deja_cite"]]
    en_hausse = sorted((i for i in base if i.get("tendance") == "hausse" and not i["exclu"] and i["vu_le"] < depuis), key=lambda i: -i.get("potentiel", 0))
    lignes = [
        f"# Radar cuisine : base de la semaine (au {MAINTENANT:%d/%m/%Y})",
        "",
        f"{len(semaine)} nouveautés repérées en 7 jours, dont {len(candidats)} candidates (hors marques connues et produits déjà cités).",
        "Classement par note « potentiel agent » sur 100 : taille de la marque, absence en France, potentiel en boutique, intérêt du public, prête à démarcher (5 × 20).",
        "L'identifiant entre crochets sert à renvoyer les vérifications dans docs/data/verifications.json.",
        "",
        "## Candidates",
        "",
    ]
    for n, i in enumerate(candidats[:60], 1):
        sn = i.get("sous_notes", {})
        lignes.append(f"{n}. **{i['titre']}** [{i['id']}] : potentiel {i.get('potentiel', '?')}/100 "
                      f"(taille {sn.get('taille')}, France {sn.get('france')}, boutique {sn.get('boutique')}, intérêt {sn.get('interet')}, prête {sn.get('pret')})")
        lignes.append(f"   - Lien : {i['lien']}")
        if i.get("nom_produit") or i.get("marque"):
            lignes.append(f"   - Produit / marque devinés : {i.get('nom_produit', '')} / {i.get('marque', '')} {('(' + i['pays'] + ')') if i.get('pays') else ''}")
        if i.get("fonds"):
            f = i["fonds"]
            lignes.append(f"   - Campagne : {f.get('collecte')} {f.get('devise')} collectés sur {f.get('objectif')} ({f.get('pourcentage')} %), {f.get('contributeurs')} contributeurs, fin {str(f.get('fin') or '?')[:10]}")
        if i["financement"]:
            lignes.append(f"   - Financement participatif : {' ; '.join(i['financement'])}")
        if i.get("site_marque"):
            lignes.append(f"   - Site de la marque (deviné) : {i['site_marque']}")
        if i.get("prix_eur") or i["prix"]:
            lignes.append(f"   - Prix repérés : {', '.join(i['prix'][:4])} (environ {i.get('prix_eur')} €)")
        if i.get("description_fr"):
            lignes.append(f"   - Description (traduite automatiquement) : {i['description_fr']['texte']}")
        if i.get("sortie"):
            s = i["sortie"]
            lignes.append(f"   - {sortie.affichage(s)} (source : {s['source']} ; phrase : « {s['extrait'][:160]} »)")
        extrait = i.get("description") or i["resume"]
        if extrait:
            lignes.append(f"   - Extrait d'origine : {extrait[:240]}")
        for m in i["mentions"][1:4]:
            lignes.append(f"   - Aussi dans : {m['editeur'] or m['source']} : {m['lien']}")
    if en_hausse:
        lignes += ["", "## Produits plus anciens en hausse cette semaine", ""]
        for i in en_hausse[:15]:
            lignes.append(f"- {i['titre']} [{i['id']}] : potentiel {i.get('potentiel')}/100, {i['lien']}")
    lignes += ["", "## Écartées automatiquement (marque connue ou déjà cité)", ""]
    for i in autres[:40]:
        raison = f"marque connue : {i['grand_groupe']}" if i["grand_groupe"] else "déjà cité"
        lignes.append(f"- {i['titre']} ({raison}) : {i['lien']}")
    (DATA / "semaine.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def collecter_pledgebox(conf: dict, base: list[dict], noteur: "Noteur", deja_vus: list[str], etat: list) -> int:
    """Nouveaux projets Kickstarter via PledgeBox, et mise à jour quotidienne des montants des projets suivis."""
    if not conf.get("actif", True):
        return 0
    connus = lire_json(DATA / "pledgebox-vus.json", {})
    connus.pop("_derniere_liste", None)
    derniere = lire_json(DATA / "pledgebox-vus.json", {}).get("_derniere_liste")
    if derniere != MAINTENANT.date().isoformat():  # les listes sont lues une fois par jour
        slugs, etat_listes = financement.lister_pledgebox(telecharger, conf.get("categories", ["food", "design", "technology"]), int(conf.get("pages", 2)))
        etat += etat_listes
        derniere = MAINTENANT.date().isoformat()
    else:
        slugs = []
    mots = sorted({m.lower().replace(" ", "-") for l in noteur.mots_bruts for m in l if len(m) >= 4 and not RE_CJK.search(m)}, key=len, reverse=True)
    motif_cuisine = re.compile("|".join(re.escape(m) for m in mots))
    toute_la_categorie = set(conf.get("lire_toute_la_categorie", []))
    toute_la_liste = set(conf.get("lire_toute_la_liste", ["bientôt lancés"]))
    # Projets à ouvrir : nom qui parle de cuisine, ou catégorie/liste lue en entier (les projets « bientôt lancés »
    # ont souvent un nom de marque seul, comme « kagerou »). Ceux qu'on n'a pas le temps d'ouvrir aujourd'hui
    # restent « à lire » pour les collectes suivantes, au lieu d'être oubliés.
    for s, cat, liste in slugs:
        if s in connus:
            continue
        a_ouvrir = cat in toute_la_categorie or liste in toute_la_liste or bool(motif_cuisine.search(s))
        connus[s] = {"vu": MAINTENANT.date().isoformat(), "pertinent": None, **({"a_lire": True} if a_ouvrir else {})}
    a_lire = [s for s, v in connus.items() if isinstance(v, dict) and v.get("a_lire")]
    nouveautes, lus = 0, 0
    for slug in a_lire[: int(conf.get("max_par_collecte", 30))]:
        try:
            p = financement.lire_projet_pledgebox(telecharger, slug)
            connus[slug].pop("a_lire", None)
            connus[slug].pop("essais", None)
        except Exception as exc:  # noqa: BLE001
            # une coupure passagère ne doit pas faire perdre le projet : il reste « à lire », jusqu'à 3 essais
            connus[slug]["essais"] = connus[slug].get("essais", 0) + 1
            if connus[slug]["essais"] >= 3:
                connus[slug].pop("a_lire", None)
            print(f"[erreur] PledgeBox {slug} (essai {connus[slug]['essais']}/3): {exc}", file=sys.stderr)
            continue
        finally:
            time.sleep(2)
        lus += 1
        if not p:
            continue
        art = {"titre": p["nom"], "resume": p["accroche"], "resume_html": p["lien"], "lien": p["lien"], "date": p["debut"], "image": p["image"], "editeur": "Kickstarter (via PledgeBox)"}
        note = noteur.noter(art, True, "financement participatif")
        connus[slug]["pertinent"] = bool(note and note["score"] >= SEUIL_SCORE)
        if not connus[slug]["pertinent"]:
            continue
        art.update(note, source="PledgeBox (Kickstarter)", type_source="financement participatif",
                   deja_cite=any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", p["nom"].lower()) for n in deja_vus),
                   marque=p["createur"], pays=p["pays"], pledgebox=slug, nom_produit=nom_produit(p["nom"]), livraison=p.get("livraison", ""),
                   fonds={k: p[k] for k in ("devise", "collecte", "objectif", "contributeurs", "pourcentage", "etat", "debut", "fin", "collecte_usd")})
        art["financement"] = [p["lien"]]
        nouveautes += fusionner(base, art)
    # mise à jour des montants, une fois par jour, pour les campagnes suivies
    aujourd_hui = MAINTENANT.date().isoformat()
    suivis = [i for i in base if i.get("pledgebox") and not i["exclu"] and i.get("fonds", {}).get("maj") != aujourd_hui
              and (not i["fonds"].get("fin") or i["fonds"]["fin"] >= (MAINTENANT - dt.timedelta(days=2)).isoformat())]
    for item in suivis[: int(conf.get("max_mises_a_jour", 25))]:
        try:
            p = financement.lire_projet_pledgebox(telecharger, item["pledgebox"])
        except Exception:  # noqa: BLE001
            continue
        finally:
            time.sleep(2)
        if p:
            item["fonds"].update({k: p[k] for k in ("collecte", "objectif", "contributeurs", "pourcentage", "etat", "fin", "collecte_usd")})
            if p.get("livraison"):
                item["livraison"] = p["livraison"]
        item["fonds"]["maj"] = aujourd_hui
    connus["_derniere_liste"] = derniere
    ecrire_json(DATA / "pledgebox-vus.json", connus)
    etat.append({"nom": "PledgeBox : pages de projets lues", "ok": True, "articles": lus, "retenus": nouveautes})
    print(f"[ok] PledgeBox : {len(slugs)} projets listés, {lus} pages lues, {nouveautes} nouveautés, {len(suivis)} campagnes à mettre à jour")
    return nouveautes


def collecter_ulule(conf: dict, base: list[dict], noteur: "Noteur", deja_vus: list[str], etat: list) -> int:
    if not conf.get("actif", True):
        return 0
    projets, etat_u = financement.lire_ulule(telecharger, conf.get("requetes", []))
    etat += etat_u
    n = 0
    for p in projets:
        art = {"titre": p["nom"], "resume": p["accroche"], "resume_html": p["lien"], "lien": p["lien"], "date": p["debut"], "image": p["image"], "editeur": "Ulule"}
        note = noteur.noter(art, True, "financement participatif")
        if not note or note["score"] < SEUIL_SCORE:
            continue
        art.update(note, source="Ulule", type_source="financement participatif", marque=p["createur"], pays=p["pays"],
                   deja_cite=any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", p["nom"].lower()) for x in deja_vus),
                   nom_produit=nom_produit(p["nom"]),
                   fonds={k: p[k] for k in ("devise", "collecte", "objectif", "contributeurs", "pourcentage", "debut", "fin")})
        art["financement"] = [p["lien"]]
        n += fusionner(base, art)
    return n


def collecter_plateformes(conf: dict, base: list[dict], noteur: "Noteur", deja_vus: list[str], etat: list) -> int:
    """CAMPFIRE (Japon) et flyingV (Taïwan) : nouveaux projets dont le titre parle de cuisine."""
    projets = []
    cf = conf.get("campfire", {})
    if cf.get("actif"):
        p, e = plateformes.lire_campfire(telecharger, cf.get("categories", ["product", "technology"]), int(cf.get("pages", 2)))
        projets += p
        etat += e
    fv = conf.get("flyingv", {})
    if fv.get("actif"):
        p, e = plateformes.lire_flyingv(telecharger, int(fv.get("pages", 2)))
        projets += p
        etat += e
    n, gardes = 0, {}
    for p in projets:
        art = {"titre": p["nom"], "resume": p["accroche"], "resume_html": p["lien"], "lien": p["lien"], "date": p["debut"], "image": p["image"], "editeur": p["editeur"]}
        note = noteur.noter(art, True, "financement participatif")
        if not note or note["score"] < SEUIL_SCORE:
            continue
        gardes[p["source"]] = gardes.get(p["source"], 0) + 1
        fonds = {k: p[k] for k in ("devise", "collecte", "objectif", "contributeurs", "pourcentage", "debut", "fin") if p.get(k) is not None}
        art.update(note, source=p["source"], type_source="financement participatif", pays=p["pays"],
                   deja_cite=any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", p["nom"].lower()) for x in deja_vus),
                   nom_produit=nom_produit(p["nom"]), **({"fonds": fonds} if fonds.get("collecte") else {}))
        art["financement"] = [p["lien"]]
        n += fusionner(base, art)
    for nom, g in gardes.items():
        print(f"[ok] {nom} : {g} projets de cuisine gardés")
    return n


def enrichir_base(base: list[dict], conf: dict) -> None:
    """Lit la page d'origine des candidates encore jamais lues."""
    a_faire = [i for i in base if (not i.get("enrichi") or i.get("lecture_v", 1) < VERSION_LECTURE) and not i["exclu"] and not i["grand_groupe"]
               and i["score"] >= SEUIL_SCORE and not i.get("pledgebox")]
    a_faire.sort(key=lambda i: (bool(i.get("enrichi")), -i["score"]))  # les jamais lues d'abord
    for item in a_faire[: int(conf.get("max_par_collecte", 30))]:
        item["enrichi"] = MAINTENANT.date().isoformat()
        item["lecture_v"] = VERSION_LECTURE
        try:
            e = enrichir.enrichir_article(telecharger, item)
        except Exception as exc:  # noqa: BLE001
            print(f"[enrichissement impossible] {item['lien']}: {exc}", file=sys.stderr)
            continue
        finally:
            time.sleep(1)
        if e.get("image") and not item.get("image"):
            item["image"] = e["image"]
        if e.get("description"):
            item["description"] = e["description"]
        if e.get("financement"):
            item["financement"] = sorted(set(item.get("financement", [])) | set(norm_financement(e["financement"])))
        for k in ("site_marque", "signaux_prets", "contacts", "lien_reel"):
            if e.get(k):
                item[k] = e[k]
        item["sortie_page"] = e.get("sortie_page")
        if e.get("prix"):
            item["prix"] = list(dict.fromkeys(item.get("prix", []) + e["prix"]))[:8]


def dater_base(base: list[dict]) -> None:
    """Date de sortie : seulement si un texte collecté la donne (sinon le champ est retiré)."""
    for item in base:
        textes = [(item.get("livraison", ""), item["lien"]), (item["titre"], item["lien"]), (item.get("resume", ""), item["lien"]),
                  (item.get("description", ""), item["lien"])]
        textes += [(m["titre"], m["lien"]) for m in item.get("mentions", [])[1:]]
        trouve = sortie.meilleure(sortie.chercher(textes, MAINTENANT), item.get("sortie_page"))
        # une date égale au jour de publication d'un article est la date de l'article, pas celle du produit
        jours_articles = {str(m.get("date") or "")[:10] for m in item.get("mentions", [])} | {str(item.get("date_publication") or "")[:10]}
        if trouve and trouve["precision"] == "jour" and trouve["tri"] in jours_articles:
            trouve = None
        if trouve:
            item["sortie"] = trouve
        else:
            item.pop("sortie", None)


def fusionner_doublons(base: list[dict]) -> list[dict]:
    """Regroupe les fiches qui partagent un lien de campagne (découvert après lecture des articles)."""
    par_lien, garde = {}, []
    for item in sorted(base, key=lambda i: i["vu_le"]):
        cible = next((par_lien[l] for l in item.get("financement", []) if l in par_lien), None)
        if cible is None and RE_CJK.search(item["titre"]):
            # même annonce japonaise, coréenne ou chinoise reprise par plusieurs sites avec des titres différents
            cle = mots_titre(item["titre"])
            cible = next((g for g in garde if RE_CJK.search(g["titre"]) and abs(dt.datetime.fromisoformat(g["vu_le"]) - dt.datetime.fromisoformat(item["vu_le"])).days <= FENETRE_DOUBLON_JOURS
                          and meme_sujet(cle, mots_titre(g["titre"]), MOTS_COURANTS)), None)
        if cible is None:
            garde.append(item)
            for l in item.get("financement", []):
                par_lien[l] = item
            continue
        for m in item["mentions"]:
            if m["lien"] not in {x["lien"] for x in cible["mentions"]}:
                cible["mentions"].append(m)
        cible["liens"] = list(dict.fromkeys(cible["liens"] + item["liens"]))
        cible["financement"] = sorted(set(cible["financement"]) | set(item["financement"]))
        for k in CHAMPS_EN_PLUS + ("image",):
            if item.get(k) and not cible.get(k):
                cible[k] = item[k]
        cible["nb_sources"] = len({m["editeur"] or m["source"] for m in cible["mentions"]})
    return garde


def suivre_dans_le_temps(base: list[dict], taux: dict) -> None:
    jour = MAINTENANT.date().isoformat()
    il_y_a_7 = (MAINTENANT - dt.timedelta(days=7)).date().isoformat()
    for item in base:
        h = item.setdefault("historique", {})
        f = item.get("fonds") or {}
        h[jour] = {"sources": item["nb_sources"], "collecte_eur": potentiel.en_euros(f.get("collecte"), f.get("devise", ""), taux), "contributeurs": f.get("contributeurs")}
        if len(h) > 60:
            for d in sorted(h)[:-60]:
                del h[d]
        anciens = [d for d in sorted(h) if d <= il_y_a_7]
        ref = h[anciens[-1]] if anciens else h[sorted(h)[0]]
        maintenant = h[jour]
        hausse = maintenant["sources"] > ref["sources"]
        if maintenant.get("collecte_eur") and ref.get("collecte_eur"):
            hausse = hausse or maintenant["collecte_eur"] >= 1.2 * ref["collecte_eur"]
        item["tendance"] = "hausse" if hausse and ref is not maintenant else ""


def appliquer_verifications(base: list[dict]) -> None:
    verifs = lire_json(DATA / "verifications.json", {})
    if not isinstance(verifs, dict):
        return
    par_nom = {k.lower(): v for k, v in verifs.items() if not k.startswith("_")}
    for item in base:
        v = verifs.get(item["id"]) or par_nom.get((item.get("nom_produit") or "").lower())
        if isinstance(v, dict):
            item["verif"] = v
        else:
            item.pop("verif", None)


def bilan_sources(etat: list) -> None:
    """Bilan sur 30 jours : pour chaque source, articles lus, gardés et vraiment nouveaux, jour par jour.
    Sert à repérer les sources qui ne rapportent rien (tableau de bord, onglet Sources)."""
    chemin = DATA / "bilan-sources.json"
    bilan = lire_json(chemin, {})
    jour = MAINTENANT.date().isoformat()
    for e in etat:
        if e.get("pas_relu"):
            continue
        nom = re.sub(r" \(page \d+\)$", "", e["nom"])
        j = bilan.setdefault(nom, {}).setdefault(jour, {"lectures": 0, "echecs": 0, "articles": 0, "retenus": 0, "nouvelles": 0})
        j["lectures"] += 1
        j["echecs"] += 0 if e["ok"] else 1
        for k in ("articles", "retenus", "nouvelles"):
            j[k] += int(e.get(k) or 0)
    limite = (MAINTENANT - dt.timedelta(days=30)).date().isoformat()
    for nom in list(bilan):
        bilan[nom] = {d: v for d, v in bilan[nom].items() if d >= limite}
        if not bilan[nom]:
            del bilan[nom]
    ecrire_json(chemin, bilan)


def suivre_pannes(etat: list) -> list[str]:
    """Compte les échecs successifs de chaque source ; renvoie celles qui viennent d'atteindre 3 échecs."""
    precedent = {e["nom"]: e for e in lire_json(DATA / "etat-sources.json", {}).get("sources", [])}
    alertes = []
    for e in etat:
        avant = precedent.get(e["nom"], {})
        e["echecs"] = 0 if e["ok"] else avant.get("echecs", 0) + 1
        e["dernier_ok"] = MAINTENANT.isoformat(timespec="seconds") if e["ok"] else avant.get("dernier_ok")
        if e["echecs"] == 3:
            alertes.append(e["nom"])
    return alertes


def mettre_a_jour_taux(taux: dict, etat: list) -> dict:
    """Taux officiels de la Banque centrale européenne, une fois par jour (gratuit, sans compte).

    Les devises que la BCE ne publie pas (par exemple le dollar taïwanais) gardent leur valeur actuelle."""
    if taux.get("_maj") == MAINTENANT.date().isoformat():
        return taux
    url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
    try:
        xml = telecharger(url).decode("utf-8", "replace")
        jour = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})", xml)
        cours = {d: float(r) for d, r in re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([\d.]+)", xml)}
        if len(cours) < 10:
            raise ValueError(f"seulement {len(cours)} devises lues")
    except Exception as exc:  # noqa: BLE001
        etat.append({"nom": "Taux de change (Banque centrale européenne)", "url": url, "ok": False, "erreur": str(exc)[:200]})
        return taux
    nouveau = dict(taux)
    for devise, r in cours.items():
        if r > 0:
            nouveau[devise] = float(f"{1 / r:.6g}")  # la BCE donne « 1 € = r devise » ; on garde « 1 devise = x € »
    nouveau["EUR"] = 1
    nouveau["_maj"] = MAINTENANT.date().isoformat()
    nouveau["_aide"] = ("Taux pour convertir en euros (1 unité = x €). Mis à jour automatiquement chaque jour depuis la Banque centrale "
                        f"européenne (cours du {jour.group(1) if jour else '?'}). Les devises absentes de la BCE gardent leur valeur : à corriger à la main si besoin.")
    ecrire_json(CONFIG / "taux-de-change.json", nouveau)
    etat.append({"nom": "Taux de change (Banque centrale européenne)", "url": url, "ok": True, "articles": len(cours), "retenus": len(cours)})
    print(f"[ok] Taux de change : {len(cours)} devises mises à jour (cours du {jour.group(1) if jour else '?'})")
    return nouveau


def main() -> int:
    sources = lire_json(CONFIG / "sources.json", {})
    mots = lire_json(CONFIG / "mots-cles.json", {})
    reglages = lire_json(CONFIG / "reglages.json", {})
    taux = lire_json(CONFIG / "taux-de-change.json", {"EUR": 1})
    noteur = Noteur(mots)
    for liste in [*mots["categories"].values(), mots["contexte_cuisine"], mots["signaux_lancement"], mots["signaux_interet"]]:
        for m in liste:
            MOTS_COURANTS.update(mots_titre(m))
    MOTS_COURANTS.update({"kickstarter", "indiegogo", "smart", "home", "world", "world's", "first", "goal", "raises", "launches", "unveils", "maker", "machine", "portable", "design"})
    deja_vus = charger_deja_vus()
    base = lire_json(DATA / "produits.json", [])
    limite = (MAINTENANT - dt.timedelta(days=CONSERVATION_JOURS)).isoformat()
    base = [i for i in base if i["vu_dernier"] >= limite]

    a_lire = []
    for f in sources.get("flux", []):
        if not f.get("actif", True):
            continue
        a_lire.append((f["nom"], f["url"], f.get("type", ""), f.get("filtre", True)))
        for page in range(2, int(f.get("pages", 1)) + 1):
            sep = "&" if "?" in f["url"] else "?"
            a_lire.append((f"{f['nom']} (page {page})", f"{f['url']}{sep}paged={page}", f.get("type", ""), f.get("filtre", True)))
    etat, nouveautes = [], 0
    google = sources.get("recherches_google_news", {})
    fenetre = google.get("_fenetre", "7d")
    editions = google.get("_editions", {})
    # Les recherches couvrent 14 jours : on les lit une fois par jour (« _toutes_les_heures »), pas à chaque collecte,
    # pour pouvoir en lancer beaucoup plus sans être bloqué par Google.
    suivi_google = lire_json(DATA / "google-vus.json", {})
    delai = float(google.get("_toutes_les_heures", 0) or 0)
    derniere_google = suivi_google.get("derniere")
    lire_google = not derniere_google or not delai or MAINTENANT - dt.datetime.fromisoformat(derniere_google) >= dt.timedelta(hours=delai - 0.5)
    recherches = [(langue, r, "recherche") for langue, requetes in google.items() if not langue.startswith("_") for r in requetes]
    mois = MAINTENANT.month
    for salon in sources.get("salons", {}).get("liste", []):
        actifs = {m for m in salon.get("mois", [])} | {m % 12 + 1 for m in salon.get("mois", [])}  # le mois du salon et le suivant
        if mois in actifs:
            recherches.append((salon.get("langue", "en"), salon["requete"], f"salon : {salon['nom']}"))
    if lire_google:
        for langue, r, genre in recherches:
            nom = f"Google Actualités ({langue}) « {r} »" if genre == "recherche" else f"Google Actualités ({genre}) « {r} »"
            try:
                # hors anglais, la recherche elle-même garantit le sujet, mais les mots composés (« kaffekvarn ») rapportent
                # moins de mots-clés qu'en anglais : petit bonus pour ne pas les écarter à tort
                genre_source = "recherche" if langue.startswith("en") else "recherche locale"
                a_lire.append((nom, flux_google_news(r, langue, fenetre, editions), genre_source, True))
            except KeyError:
                etat.append({"nom": nom, "ok": False, "erreur": f"édition « {langue} » inconnue : l'ajouter dans « _editions » de sources.json"})
    else:
        print(f"[info] Recherches Google déjà lues le {derniere_google[:16]} : prochaine lecture dans moins de {delai:.0f} h")
    taux = mettre_a_jour_taux(taux, etat)
    for nom, url, type_source, filtre in a_lire:
        try:
            articles = analyser_flux(telecharger(url))
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
            print(f"[erreur] {nom}: {exc}", file=sys.stderr)
            continue
        retenus, nouvelles = 0, 0
        for art in articles:
            if art["date"] and art["date"] < (MAINTENANT - dt.timedelta(days=21)).isoformat():
                continue
            note = noteur.noter(art, filtre, type_source)
            if DIAGNOSTIC and any(d in nom for d in DIAGNOSTIC):
                print(f"   [diag] {art['titre'][:80]!r} -> {note and (note['score'], note['categories'], note['grand_groupe'], note['exclu'])}")
            if not note or note["score"] < SEUIL_SCORE:
                continue
            titre_min = art["titre"].lower()
            art.update(note, source=re.sub(r" \(page \d+\)$", "", nom), type_source=type_source,
                       deja_cite=any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", titre_min) for n in deja_vus))
            if "news.google." in url and " - " in art["titre"]:
                art["titre"], editeur = art["titre"].rsplit(" - ", 1)
                art["editeur"] = art["editeur"] or editeur
            retenus += 1
            nouvelle = fusionner(base, art)
            nouvelles += nouvelle
            nouveautes += nouvelle
        etat.append({"nom": nom, "url": url, "ok": True, "articles": len(articles), "retenus": retenus, "nouvelles": nouvelles})
        print(f"[ok] {nom}: {len(articles)} articles, {retenus} retenus")
        time.sleep(1.5 if "news.google." in url else 0.5)

    lus_google = [e for e in etat if e["nom"].startswith("Google Actualités")]
    if lire_google and sum(e["ok"] for e in lus_google) >= len(lus_google) / 2:  # si Google a bloqué, on réessaie à la collecte suivante
        suivi_google["derniere"] = MAINTENANT.isoformat(timespec="seconds")
        ecrire_json(DATA / "google-vus.json", suivi_google)
    else:  # garder dans l'état des sources le dernier résultat des recherches Google non relues cette fois
        for e in lire_json(DATA / "etat-sources.json", {}).get("sources", []):
            if e["nom"].startswith("Google Actualités"):
                etat.append({**e, "pas_relu": True})
    nouveautes += collecter_pledgebox(sources.get("pledgebox", {}), base, noteur, deja_vus, etat)
    nouveautes += collecter_ulule(sources.get("ulule", {}), base, noteur, deja_vus, etat)
    nouveautes += collecter_plateformes(sources.get("plateformes", {}), base, noteur, deja_vus, etat)
    collecter_kickstarter(sources.get("kickstarter_direct", {}), etat)
    renoter(base, noteur, deja_vus)
    enrichir_base(base, reglages.get("enrichissement", {}))
    base = fusionner_doublons(base)
    appliquer_verifications(base)
    suivre_dans_le_temps(base, taux)
    for item in base:
        item.update(potentiel.calculer(item, taux, MAINTENANT.isoformat()))
    dater_base(base)
    if reglages.get("description_fr", {}).get("actif", True):
        faites, erreur = description.decrire_base(base, telecharger, int(reglages.get("description_fr", {}).get("max_par_collecte", 20)))
        etat.append({"nom": "Traduction des descriptions (MyMemory)", "url": "https://mymemory.translated.net/", "ok": not erreur,
                     "articles": faites, "retenus": sum(1 for i in base if i.get("description_fr")), **({"erreur": erreur} if erreur else {})})
        print(f"[ok] Descriptions en français : {faites} traduites" + (f" (arrêt : {erreur})" if erreur else ""))

    # alertes : nouveaux produits très prometteurs
    seuil = int(reglages.get("seuil_alerte", 70))
    alertes = []
    for item in base:
        if item.get("potentiel", 0) >= seuil and not (item["exclu"] or item["grand_groupe"] or item["deja_cite"]) and not item.get("alerte"):
            item["alerte"] = MAINTENANT.isoformat(timespec="seconds")
            alertes.append({k: item.get(k) for k in ("id", "titre", "lien", "potentiel", "raisons", "image", "financement", "fonds", "prix_eur")})
    pannes = suivre_pannes([e for e in etat if not e.get("pas_relu")])
    bilan_sources(etat)
    fichier_alertes = os.environ.get("ALERTES")
    if fichier_alertes:
        Path(fichier_alertes).write_text(json.dumps({"produits": alertes, "pannes": pannes}, ensure_ascii=False), encoding="utf-8")

    base.sort(key=lambda i: i["vu_le"], reverse=True)
    ecrire_json(DATA / "produits.json", base)

    historique = lire_json(DATA / "historique.json", {})
    jour = MAINTENANT.date().isoformat()
    historique[jour] = historique.get(jour, 0) + nouveautes
    ecrire_json(DATA / "historique.json", dict(sorted(historique.items())[-365:]))
    ecrire_json(DATA / "etat-sources.json", {"date": MAINTENANT.isoformat(timespec="seconds"), "nouveautes": nouveautes, "total": len(base), "sources": etat})
    resume_semaine(base)
    ko = sum(1 for e in etat if not e["ok"])
    print(f"\n{nouveautes} nouveautés ajoutées, {len(base)} dans la base, {ko} source(s) en erreur sur {len(etat)}, {len(alertes)} alerte(s), {len(pannes)} panne(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
