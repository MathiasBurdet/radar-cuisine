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
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CONFIG = RACINE / "config"
DATA = RACINE / "docs" / "data"

AGENT = "Mozilla/5.0 (compatible; RadarCuisine/1.0; veille produits personnelle)"
CONSERVATION_JOURS = 180
FENETRE_DOUBLON_JOURS = 21
SEUIL_SCORE = 20
BONUS_SOURCE = {"media design": 12, "media gadgets": 12, "media cuisine": 6, "media café": 6, "lancements": 10, "media tendances": 12, "financement participatif": 15}
MAINTENANT = dt.datetime.now(dt.timezone.utc)
DIAGNOSTIC = [d.strip() for d in __import__("os").environ.get("DIAGNOSTIC", "").split(",") if d.strip()]

GOOGLE_NEWS_LANGUES = {
    "en": ("en-US", "US", "US:en"),
    "de": ("de", "DE", "DE:de"),
    "ja": ("ja", "JP", "JP:ja"),
    "ko": ("ko", "KR", "KR:ko"),
    "fr": ("fr", "FR", "FR:fr"),
}

RE_FINANCEMENT = re.compile(
    r"https?://(?:www\.)?(?:kickstarter\.com/projects/[\w\-]+/[\w\-]+|indiegogo\.com/projects/[\w\-]+"
    r"|backerkit\.com/(?:c/)?projects/[\w\-]+/[\w\-]+|ulule\.com/[\w\-]+|makuake\.com/project/[\w\-]+"
    r"|wadiz\.kr/web/campaign/detail/\d+)",
    re.I,
)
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


def flux_google_news(requete: str, langue: str) -> str:
    hl, gl, ceid = GOOGLE_NEWS_LANGUES[langue]
    q = urllib.parse.quote(f"{requete} when:7d")
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"


# ---------------------------------------------------------------- notation


class Noteur:
    def __init__(self, mots: dict):
        self.categories = {c: [self._motif(m) for m in l] for c, l in mots["categories"].items()}
        self.contexte = [self._motif(m) for m in mots["contexte_cuisine"]]
        self.lancement = [self._motif(m) for m in mots["signaux_lancement"]]
        self.interet = [self._motif(m) for m in mots["signaux_interet"]]
        self.exclure = [self._motif(m) for m in mots["a_exclure"]]
        connues = []
        chemin = CONFIG / "marques-connues.txt"
        if chemin.exists():
            connues = [l.strip() for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
        self.groupes = [(g, self._motif(g)) for g in [*mots["grands_groupes"], *connues]]
        self.couteaux = [self._motif(m) for m in ("knife", "knives", "couteau", "messer", "包丁", "칼")]
        self.couteaux_ctx = [self._motif(m) for m in mots.get("couteaux_contexte", [])]
        self.objets = [self._motif(m) for m in mots.get("objets", [])]

    @staticmethod
    def _motif(mot: str):
        mot = mot.lower()
        if RE_CJK.search(mot):
            return re.compile(re.escape(mot))
        return re.compile(r"(?<![a-z0-9])" + re.escape(mot.strip()) + (r"(?![a-z0-9])" if not mot.endswith(("carbonat", "brew")) else ""))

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
        exclusions = [m.pattern for m in self.exclure if m.search(titre)]
        if re.search(r"\bpage \d+\s*$", titre) or re.match(r"^(\d+|top \d+|ten|five|seven)\s", titre):
            exclusions.append("liste ou fil de forum")
        if cats.get("Ustensiles") and self._compte(self.couteaux, titre) and not self._compte(self.couteaux_ctx, tout):
            exclusions.append("couteau hors cuisine")
        groupe = next((g for g, m in self.groupes if m.search(titre)), "")
        score = min(pertinence, 8) * 4 + min(lancement, 4) * 6 + min(interet, 3) * 5 + BONUS_SOURCE.get(type_source, 0)
        if financement or re.search(r"kickstarter|indiegogo|backerkit|ulule|makuake|wadiz|crowdfund", tout):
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


def fusionner(base: list[dict], nouveau: dict) -> bool:
    """Ajoute l'article à la base. Renvoie True si c'est une nouveauté, False si doublon."""
    lien = nettoyer_lien(nouveau["lien"])
    cle = mots_titre(nouveau["titre"])
    limite = (MAINTENANT - dt.timedelta(days=FENETRE_DOUBLON_JOURS)).isoformat()
    for item in base:
        meme_lien = lien in item["liens"]
        sujet = item["vu_le"] >= limite and meme_sujet(cle, set(item["cle"]), MOTS_COURANTS)
        meme_financement = bool(set(nouveau["financement"]) & set(item.get("financement", [])))
        if meme_lien or sujet or meme_financement:
            if not meme_lien:
                item["liens"].append(lien)
                item["mentions"].append({"source": nouveau["source"], "editeur": nouveau["editeur"], "titre": nouveau["titre"], "lien": nouveau["lien"], "date": nouveau["date"]})
            item["vu_dernier"] = MAINTENANT.isoformat(timespec="seconds")
            item["financement"] = sorted(set(item.get("financement", [])) | set(nouveau["financement"]))
            item["categories"] = item["categories"] or nouveau["categories"]
            item["image"] = item.get("image") or nouveau["image"]
            sources = {m["editeur"] or m["source"] for m in item["mentions"]}
            item["nb_sources"] = len(sources)
            item["score"] = min(100, max(item["score_base"], nouveau["score"]) + 6 * (len(sources) - 1))
            return False
    ident = hashlib.sha1(lien.encode()).hexdigest()[:12]
    base.append({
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
        "deja_cite": nouveau["deja_cite"],
        "score_base": nouveau["score"],
        "score": nouveau["score"],
        "nb_sources": 1,
        "mentions": [{"source": nouveau["source"], "editeur": nouveau["editeur"], "titre": nouveau["titre"], "lien": nouveau["lien"], "date": nouveau["date"]}],
        "cle": sorted(cle),
    })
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
        item["exclu"] = note["exclu"] or note["score"] < SEUIL_SCORE
        item["categories"] = note["categories"] or item["categories"]
        titre_min = item["titre"].lower()
        item["deja_cite"] = any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", titre_min) for n in deja_vus)


# ---------------------------------------------------------------- programme principal


def resume_semaine(base: list[dict]) -> None:
    depuis = (MAINTENANT - dt.timedelta(days=7)).isoformat()
    semaine = [i for i in base if i["vu_le"] >= depuis and not i["exclu"]]
    candidats = sorted((i for i in semaine if not i["grand_groupe"] and not i["deja_cite"]), key=lambda i: (-i["score"], i["vu_le"]))
    autres = [i for i in semaine if i["grand_groupe"] or i["deja_cite"]]
    lignes = [
        f"# Radar cuisine : base de la semaine (au {MAINTENANT:%d/%m/%Y})",
        "",
        f"{len(semaine)} nouveautés repérées en 7 jours, dont {len(candidats)} candidates (hors grands groupes et produits déjà cités).",
        "Classement par score automatique (pertinence cuisine, signal de lancement, financement participatif, nombre de sources).",
        "",
        "## Candidates",
        "",
    ]
    for n, i in enumerate(candidats[:80], 1):
        lignes.append(f"{n}. **{i['titre']}** (score {i['score']}, {i['nb_sources']} source(s), {', '.join(i['categories'][:2]) or 'catégorie ?'})")
        lignes.append(f"   - Lien : {i['lien']}")
        if i["financement"]:
            lignes.append(f"   - Financement participatif : {' ; '.join(i['financement'])}")
        if i["prix"]:
            lignes.append(f"   - Prix repérés dans le texte : {', '.join(i['prix'])}")
        if i["resume"]:
            lignes.append(f"   - Extrait : {i['resume'][:240]}")
        for m in i["mentions"][1:4]:
            lignes.append(f"   - Aussi dans : {m['editeur'] or m['source']} : {m['lien']}")
    lignes += ["", "## Écartées automatiquement (grand groupe ou déjà cité)", ""]
    for i in autres[:40]:
        raison = f"grand groupe : {i['grand_groupe']}" if i["grand_groupe"] else "déjà cité"
        lignes.append(f"- {i['titre']} ({raison}) : {i['lien']}")
    (DATA / "semaine.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def main() -> int:
    sources = lire_json(CONFIG / "sources.json", {})
    mots = lire_json(CONFIG / "mots-cles.json", {})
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
    for langue, requetes in sources.get("recherches_google_news", {}).items():
        if langue.startswith("_"):
            continue
        for r in requetes:
            a_lire.append((f"Google Actualités ({langue}) « {r} »", flux_google_news(r, langue), "recherche", True))

    etat, nouveautes = [], 0
    for nom, url, type_source, filtre in a_lire:
        try:
            articles = analyser_flux(telecharger(url))
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
            print(f"[erreur] {nom}: {exc}", file=sys.stderr)
            continue
        retenus = 0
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
            nouveautes += fusionner(base, art)
        etat.append({"nom": nom, "url": url, "ok": True, "articles": len(articles), "retenus": retenus})
        print(f"[ok] {nom}: {len(articles)} articles, {retenus} retenus")
        time.sleep(1.5 if "news.google." in url else 0.5)

    collecter_kickstarter(sources.get("kickstarter_direct", {}), etat)
    renoter(base, noteur, deja_vus)

    base.sort(key=lambda i: i["vu_le"], reverse=True)
    ecrire_json(DATA / "produits.json", base)

    historique = lire_json(DATA / "historique.json", {})
    jour = MAINTENANT.date().isoformat()
    historique[jour] = historique.get(jour, 0) + nouveautes
    ecrire_json(DATA / "historique.json", dict(sorted(historique.items())[-365:]))
    ecrire_json(DATA / "etat-sources.json", {"date": MAINTENANT.isoformat(timespec="seconds"), "nouveautes": nouveautes, "total": len(base), "sources": etat})
    resume_semaine(base)
    ko = sum(1 for e in etat if not e["ok"])
    print(f"\n{nouveautes} nouveautés ajoutées, {len(base)} dans la base, {ko} source(s) en erreur sur {len(etat)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
