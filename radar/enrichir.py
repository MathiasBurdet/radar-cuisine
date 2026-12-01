"""Lecture de l'article d'origine : photo, description, prix, liens de campagne, site de la marque.

Les liens Google Actualités ne sont pas suivis (Google bloque les programmes sur ces liens).
"""
from __future__ import annotations

import datetime as dt
import html
import re
import urllib.parse

import sortie

RE_META = re.compile(r'<meta\s+[^>]*?(?:property|name)=["\']([^"\']+)["\'][^>]*?content=["\']([^"\']*)["\']', re.I)
RE_META_INV = re.compile(r'<meta\s+[^>]*?content=["\']([^"\']*)["\'][^>]*?(?:property|name)=["\']([^"\']+)["\']', re.I)
RE_LIEN = re.compile(r'<a\s[^>]*href=["\'](https?://[^"\'#]+)["\']', re.I)
RE_PRIX = re.compile(
    r"(?:(?:US)?\$|€|£|¥|₩|EUR\s?|USD\s?)\s?\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?(?!\d)"
    r"|\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?\s?(?:€|euros?|dollars|円|원)",
    re.I,
)
RE_FINANCEMENT = re.compile(
    r"https?://(?:www\.)?(?:kickstarter\.com/projects/[\w\-]+/[\w\-]+|indiegogo\.com/projects/[\w\-]+"
    r"|backerkit\.com/(?:c/)?projects/[\w\-]+/[\w\-]+|ulule\.com/[\w\-]+|makuake\.com/project/[\w\-]+"
    r"|wadiz\.kr/web/campaign/detail/\d+|pledgebox\.com/projects/[\w\-]+)",
    re.I,
)
DOMAINES_IGNORES = (
    "facebook.", "twitter.", "x.com", "instagram.", "youtube.", "youtu.be", "pinterest.", "linkedin.", "tiktok.",
    "amazon.", "google.", "apple.com", "wikipedia.", "reddit.", "doubleclick.", "bit.ly", "t.co", "wp.com",
    "gravatar.", "kickstarter.", "indiegogo.", "backerkit.", "ulule.", "makuake.", "wadiz.", "pledgebox.",
    "shareasale.", "awin", "skimlinks", "geni.us", "amzn.", "ebay.", "walmart.", "bestbuy.", "target.com",
)
MOTS_PRETS = {
    "revendeurs": r"wholesale|retailers?|stockists?|distributors?|b2b|dealer|revendeur|grossiste|händler|代理店|卸",
    "europe": r"ships? (?:to )?(?:europe|eu\b|worldwide|internationally)|worldwide shipping|livraison (?:en )?(?:europe|france)|eu warehouse|ce certified|ce mark",
}


def texte_visible(page: str) -> str:
    page = re.sub(r"<(script|style|noscript|svg)\b.*?</\1>", " ", page, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def metas(page: str) -> dict:
    d = {}
    for k, v in RE_META.findall(page):
        d.setdefault(k.lower(), html.unescape(v))
    for v, k in RE_META_INV.findall(page):
        d.setdefault(k.lower(), html.unescape(v))
    return d


def mots_marque(titre: str) -> list[str]:
    premier = re.split(r"[:–—|,(]| - ", titre)[0]
    return [m.lower() for m in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{3,}", premier)]


def nom_produit(titre: str) -> str:
    """Devine le nom du produit : le début du titre s'il est court (« Lefty, A Left-Hand… » → « Lefty »)."""
    premier = re.split(r"[:–—|,(]| - ", titre)[0].strip()
    if 0 < len(premier.split()) <= 4:
        return premier
    m = re.match(r"^(?:meet |introducing |the )?([A-Z][\w\-]+(?:\s[A-Z0-9][\w\-]+){0,2})", titre)
    return m.group(1) if m else ""


def enrichir_article(telecharger, item: dict) -> dict:
    """Lit la page de l'article et renvoie les champs trouvés."""
    lien = item["lien"]
    if "news.google." in lien:
        return {}
    page = telecharger(lien, essais=1)[:1_500_000].decode("utf-8", "replace")
    m = metas(page)
    texte = texte_visible(page)
    corps = texte[:40_000]
    domaine_article = urllib.parse.urlsplit(lien).netloc.lower().removeprefix("www.")
    liens = [l for l in RE_LIEN.findall(page)]
    financement = sorted({x.split("?")[0] for x in RE_FINANCEMENT.findall(page)})
    marque = mots_marque(item["titre"])
    site = ""
    for l in liens:
        dom = urllib.parse.urlsplit(l).netloc.lower().removeprefix("www.")
        if not dom or dom == domaine_article or any(x in dom for x in DOMAINES_IGNORES):
            continue
        if any(mm in dom.replace("-", "") for mm in marque):
            site = f"https://{dom}"
            break
    prix = []
    for p in RE_PRIX.findall(corps):
        p = p.strip().rstrip(".,")
        if p not in prix:
            prix.append(p)
    signaux = [cle for cle, motif in MOTS_PRETS.items() if re.search(motif, corps, re.I)]
    return {
        "image": m.get("og:image") or m.get("twitter:image") or "",
        "description": (m.get("og:description") or m.get("description") or "")[:500],
        "financement": financement,
        "site_marque": site,
        "prix": prix[:6],
        "signaux_prets": signaux,
        "sortie_page": sortie.chercher([(m.get("og:description") or "", lien), (corps[:25_000], lien)], dt.datetime.now(dt.timezone.utc)),
    }
