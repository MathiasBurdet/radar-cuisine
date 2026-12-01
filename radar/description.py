"""Description courte en français (1 à 2 phrases, environ 25 mots), tirée uniquement des textes collectés.

1. On prend le meilleur texte disponible : accroche de la campagne, description de la page, résumé de l'article.
2. On enlève ce qui est publicitaire ou hors sujet (réductions, « soutenez-nous », liens, émojis, points d'exclamation).
3. On garde 1 ou 2 phrases, 30 mots au plus.
4. Si le texte n'est pas déjà en français, on le traduit avec MyMemory (service gratuit, sans compte).
   Le service limite le nombre de traductions par jour : on en fait au plus 20 par collecte, et on garde
   les traductions déjà faites. Si la traduction échoue, on n'affiche rien plutôt qu'un texte faux.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.parse

from enrichir import nom_produit

MAX_MOTS = 30
PUB = re.compile(
    r"\b(?:back (?:us|now|the project)|pledge|early ?bird|super early|limited (?:time|offer|quantit)|discount|% off|off msrp|save \d+"
    r"|shop now|buy now|order now|click|subscribe|sign up|newsletter|join (?:us|the waitlist|our)|follow us|don't miss|link in bio"
    r"|soutenez|contribuez|précommandez|commandez|offre|promo|réduction|inscrivez|abonnez"
    r"|cookies?|javascript|all rights reserved|copyright|privacy|terms of)\b|\d+\s?%", re.I)
RE_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
MOTS_LANGUE = {
    "fr": r"\b(?:le|la|les|des|une|est|pour|avec|dans|qui|du|et)\b",
    "en": r"\b(?:the|and|with|for|your|that|this|is|of|to)\b",
    "de": r"\b(?:der|die|das|und|mit|für|ist|ein|eine|nicht)\b",
    "es": r"\b(?:el|los|las|con|para|una|que|del|por|y)\b",
    "it": r"\b(?:il|gli|della|con|per|una|che|del|è|di)\b",
    "nl": r"\b(?:het|een|van|met|voor|zijn|niet|ook|en)\b",
}


def nettoyer(texte: str) -> str:
    texte = html.unescape(re.sub(r"<[^>]+>", " ", texte or ""))
    texte = re.sub(r"https?://\S+|www\.\S+|#\w+|@\w+", " ", texte)
    texte = RE_EMOJI.sub(" ", texte)
    texte = re.sub(r"\[[^\]]*\]|\s*(?:\.\.\.|…)\s*$", " ", texte)  # « [...] » des flux, points de suite finaux
    texte = re.sub(r"(?i)^(?:the post|continue reading|read more).*$", " ", texte)
    texte = re.sub(r"^[A-Z][A-Z .,'-]+--\([^)]*\)--\s*", "", texte.strip())  # « DUBLIN--(BUSINESS WIRE)-- »
    return re.sub(r"\s+", " ", texte).strip(" -–—:|")


RE_CJK = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]")


def nb_mots(p: str) -> int:
    """Nombre de mots ; en japonais, chinois ou coréen (sans espaces), environ 2 caractères par mot."""
    return max(len(p.split()), len(RE_CJK.findall(p)) // 2)


def courte(texte: str, nom: str = "") -> str:
    """1 ou 2 phrases utiles, 30 mots au plus, sans phrase publicitaire."""
    texte = re.sub(r"【[^】]*】", " ", texte or "")  # titres japonais : « 【pub】 » en tête
    phrases = [p.strip() for p in re.split(r"(?<=[.!?])\s+|(?<=[。！？])\s*", nettoyer(texte)) if p.strip()]
    if len(phrases) > 1 and phrases[-1][-1] not in ".!?。！？":
        phrases = phrases[:-1]  # dernière phrase coupée par la source
    if nom:
        # on commence à la première phrase qui nomme le produit (les articles ouvrent souvent par une anecdote)
        debut = next((k for k, p in enumerate(phrases) if re.search(r"(?<!\w)" + re.escape(nom) + r"(?!\w)", p, re.I)), 0)
        phrases = phrases[debut:]
    garde, mots = [], 0
    for p in phrases:
        if PUB.search(p) or p[-1] in "!?！？" or nb_mots(p) < 4:
            continue
        n = nb_mots(p)
        if garde and mots + n > MAX_MOTS:
            break
        if n > MAX_MOTS:
            if garde:
                break
            # phrase trop longue : on la coupe proprement et on le signale par « … »
            if RE_CJK.search(p):
                p = p[: 2 * MAX_MOTS].rstrip("、，,") + "…"
            else:
                p = " ".join(p.split()[:MAX_MOTS - 2]).rstrip(",;:–—-") + "…"
            n = nb_mots(p)
        garde.append(p)
        mots += n
        if len(garde) == 2:
            break
    resultat = " ".join(garde).strip()
    if resultat and resultat[-1] not in ".。！？!?…":
        resultat += "."
    return resultat


def langue(texte: str) -> str:
    if re.search(r"[぀-ヿ]", texte):
        return "ja"
    if re.search(r"[가-힯]", texte):
        return "ko"
    if re.search(r"[一-鿿]", texte):
        return "zh-TW" if re.search(r"[們這個來為與說]", texte) else "zh-CN"
    t = texte.lower()
    scores = {code: len(re.findall(m, t)) for code, m in MOTS_LANGUE.items()}
    meilleure = max(scores, key=scores.get)
    return meilleure if scores[meilleure] else "en"


def texte_source(item: dict) -> str:
    """Le texte d'origine le plus descriptif parmi ceux déjà collectés."""
    candidats = [item.get("description"), item.get("resume"), item.get("titre")]
    editeur = (item.get("editeur") or "").strip()
    nom = (item.get("nom_produit") or nom_produit(item.get("titre") or "")).split()
    nom = nom[0].lower() if nom and nom[0].lower() not in ("the", "a", "an", "le", "la", "les") else (nom[1].lower() if len(nom) > 1 else "")
    if nom and item.get("type_source") != "financement participatif":
        # article de presse : on préfère un texte qui nomme le produit (évite les phrases d'accroche hors sujet)
        candidats.sort(key=lambda c: not re.search(r"(?<!\w)" + re.escape(nom) + r"(?!\w)", c or "", re.I))
    for c in candidats:
        c = (c or "").strip()
        if editeur and c.endswith(editeur):  # résumés Google Actualités : « titre  Nom du journal »
            c = c[: -len(editeur)]
        c = courte(c, nom if c is not item.get("titre") else "")
        if nb_mots(c) >= 6:
            return c
    return ""


def traduire(telecharger, texte: str, source: str) -> str:
    url = "https://api.mymemory.translated.net/get?" + urllib.parse.urlencode({"q": texte[:480], "langpair": f"{source}|fr"})
    d = json.loads(telecharger(url, essais=1))
    t = (d.get("responseData") or {}).get("translatedText") or ""
    if d.get("responseStatus") not in (200, "200") or not t or "MYMEMORY" in t.upper() or "QUERY LENGTH" in t.upper():
        raise RuntimeError(str(d.get("responseDetails") or t)[:150])
    return html.unescape(t).strip()


def empreinte(texte: str) -> str:
    return hashlib.sha1(texte.encode()).hexdigest()[:10]


def decrire_base(base: list[dict], telecharger, maximum: int = 20) -> tuple[int, str]:
    """Ajoute « description_fr » aux fiches qui n'en ont pas (ou dont le texte d'origine a changé).

    Renvoie (nombre de traductions faites, erreur éventuelle)."""
    faites, erreur = 0, ""
    a_faire = [i for i in base if not i.get("exclu") and not i.get("grand_groupe")]
    a_faire.sort(key=lambda i: -(i.get("potentiel") or i.get("score") or 0))
    for item in a_faire:
        src = texte_source(item)
        if not src:
            item.pop("description_fr", None)
            continue
        e = empreinte(src)
        if item.get("description_fr", {}).get("empreinte") == e:
            continue
        lg = langue(src)
        if lg == "fr":
            item["description_fr"] = {"texte": src, "empreinte": e, "traduit": False}
            continue
        if erreur or faites >= maximum:
            continue
        try:
            t = traduire(telecharger, src, lg)
        except Exception as exc:  # noqa: BLE001
            erreur = str(exc)[:150]
            continue
        faites += 1
        item["description_fr"] = {"texte": t, "empreinte": e, "traduit": True, "langue": lg}
    return faites, erreur
