"""Lecture de l'article d'origine : photo, description, prix, liens de campagne, site de la marque.

Les liens Google Actualités sont d'abord traduits en adresse réelle de l'article (même méthode que le site
de Google Actualités), puis l'article est lu comme les autres. Sur le site de la marque, on cherche un contact public
(e-mail, page contact, page revendeurs, Instagram, LinkedIn), en respectant son fichier robots.txt.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
import urllib.robotparser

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


AGENT = "Mozilla/5.0 (compatible; RadarCuisine/1.0; veille produits personnelle)"
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
EMAILS_IGNORES = re.compile(r"\.(png|jpe?g|gif|webp|svg)$|example\.|sentry|wixpress|noreply|no-reply|privacy|gdpr|abuse|webmaster", re.I)
RE_PAGE_CONTACT = re.compile(r"contact|お問い合わせ|問い合わせ|문의|聯絡|联系")
RE_PAGE_REVENDEURS = re.compile(r"wholesale|retailers?|stockists?|distributors?|dealers?|b2b|revendeurs?|grossiste|händler|卸|代理店|取扱店|販売店|입점|도매|經銷|批發")


def decoder_google_news(lien: str) -> str:
    """Adresse réelle d'un article derrière un lien news.google.com/rss/articles/… ("" si Google refuse)."""
    m = re.search(r"/articles/([A-Za-z0-9_\-]+)", lien)
    if not m:
        return ""
    ident = m.group(1)
    req = urllib.request.Request(f"https://news.google.com/rss/articles/{ident}", headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=20) as r:
        page = r.read().decode("utf-8", "replace")
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    if not (sg and ts):
        return ""
    demande = ["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1], "X", "X", 1,
                              [1, 1, 1], 1, 1, None, 0, 0, None, 0], ident, int(ts.group(1)), sg.group(1)]
    corps = urllib.parse.urlencode({"f.req": json.dumps([[["Fbv4je", json.dumps(demande), None, "generic"]]])}).encode()
    req = urllib.request.Request("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=corps,
                                 headers={"User-Agent": AGENT, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
    with urllib.request.urlopen(req, timeout=20) as r:
        reponse = r.read().decode("utf-8", "replace")
    try:
        bloc = json.loads(reponse.split("\n\n", 1)[1])[0][2]
        adresse = json.loads(bloc)[1]
    except (IndexError, ValueError, TypeError):
        return ""
    return adresse if isinstance(adresse, str) and adresse.startswith("http") else ""


def autorise(url: str) -> bool:
    """Le site autorise-t-il les programmes sur cette page (robots.txt) ? Sans robots.txt lisible : oui."""
    p = urllib.parse.urlsplit(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        req = urllib.request.Request(f"{p.scheme}://{p.netloc}/robots.txt", headers={"User-Agent": AGENT})
        with urllib.request.urlopen(req, timeout=15) as r:
            rp.parse(r.read().decode("utf-8", "replace").splitlines())
    except Exception:  # noqa: BLE001 - pas de robots.txt : pas d'interdiction
        return True
    return rp.can_fetch(AGENT, url)


def racine(domaine: str) -> str:
    """« shop.marque.co.jp » → « marque.co.jp », « www.marque.com » → « marque.com »."""
    parts = domaine.lower().removeprefix("www.").split(".")
    n = 3 if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "ne", "or", "ac", "org", "net"} else 2
    return ".".join(parts[-n:])


def emails(page: str, domaine: str = "") -> list[str]:
    """E-mails publics d'une page ; avec domaine, seulement ceux de ce domaine (pas ceux du journal)."""
    trouves = re.findall(r'mailto:([^"\'?>\s]+)', page, re.I) + RE_EMAIL.findall(texte_visible(page))
    out = []
    for e in trouves:
        e = urllib.parse.unquote(e).strip().strip(".").lower()
        if not RE_EMAIL.fullmatch(e) or EMAILS_IGNORES.search(e) or e in out:
            continue
        if domaine and racine(e.split("@")[1]) != racine(domaine):
            continue
        out.append(e)
    return out[:3]


def contacts_marque(telecharger, site: str) -> dict:
    """Contact public sur le site de la marque : page d'accueil, puis page contact si l'e-mail n'y est pas."""
    if not site or not autorise(site):
        return {}
    page = telecharger(site, essais=1)[:1_500_000].decode("utf-8", "replace")
    domaine = urllib.parse.urlsplit(site).netloc.lower().removeprefix("www.")
    c = {"email": emails(page, domaine)}
    liens = re.findall(r'<a\s[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', page, re.I | re.S)
    for href, texte in liens:
        url = urllib.parse.urljoin(site + "/", html.unescape(href))
        if not url.startswith("http"):
            continue
        cible = (href + " " + re.sub(r"<[^>]+>", " ", texte)).lower()
        if "instagram.com/" in url and not c.get("instagram") and not re.search(r"instagram\.com/(p|reel|explore)/", url):
            c["instagram"] = url.split("?")[0]
        elif "linkedin.com/company/" in url and not c.get("linkedin"):
            c["linkedin"] = url.split("?")[0]
        elif domaine in urllib.parse.urlsplit(url).netloc.lower():
            if not c.get("page_revendeurs") and RE_PAGE_REVENDEURS.search(cible):
                c["page_revendeurs"] = url
            elif not c.get("page_contact") and RE_PAGE_CONTACT.search(cible):
                c["page_contact"] = url
    if not c["email"] and c.get("page_contact") and autorise(c["page_contact"]):
        try:
            c["email"] = emails(telecharger(c["page_contact"], essais=1)[:1_500_000].decode("utf-8", "replace"), domaine)
        except Exception:  # noqa: BLE001
            pass
    return {k: v for k, v in c.items() if v}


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
    lien_reel = ""
    if "news.google." in lien:
        lien_reel = item.get("lien_reel") or decoder_google_news(lien)
        if not lien_reel:
            raise RuntimeError("adresse réelle introuvable derrière le lien Google Actualités")
        lien = lien_reel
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
    contacts = {}
    if site:
        try:
            contacts = contacts_marque(telecharger, site)
        except Exception:  # noqa: BLE001 - site injoignable : pas de contact, sans bloquer le reste
            contacts = {}
        if contacts.get("page_revendeurs") and "revendeurs" not in signaux:
            signaux.append("revendeurs")
    return {
        "lien_reel": lien_reel,
        "contacts": contacts,
        "image": m.get("og:image") or m.get("twitter:image") or "",
        "description": (m.get("og:description") or m.get("description") or "")[:500],
        "financement": financement,
        "site_marque": site,
        "prix": prix[:6],
        "signaux_prets": signaux,
        "sortie_page": sortie.chercher([(m.get("og:description") or "", lien), (corps[:25_000], lien)], dt.datetime.now(dt.timezone.utc)),
    }
