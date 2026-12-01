"""Sources de financement participatif autorisées par leurs règles d'accès.

- PledgeBox (suivi public des projets Kickstarter, robots.txt : tout autorisé) :
  on lit les listes par catégorie, puis la page de chaque projet qui parle de cuisine.
  Chaque page donne le montant collecté, l'objectif et le nombre de contributeurs : c'est ce qui
  permet de suivre l'évolution d'une campagne jour après jour.
- Ulule (API publique) : projets récents en cuisine, café, ustensiles.

Kickstarter, Indiegogo et Kicktraq ne sont PAS lus : leurs règles l'interdisent ou ils bloquent les programmes.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
import urllib.parse

PB = "https://www.pledgebox.com"
RE_SLUG = re.compile(r'href="/projects/([a-z0-9\-]+)"')


def _json_objet(texte: str, debut: int) -> dict | None:
    """Extrait l'objet JSON qui commence à la position `debut` (accolade ouvrante)."""
    profondeur, dans_chaine, echap = 0, False, False
    for i in range(debut, min(len(texte), debut + 400_000)):
        c = texte[i]
        if dans_chaine:
            if echap:
                echap = False
            elif c == "\\":
                echap = True
            elif c == '"':
                dans_chaine = False
        elif c == '"':
            dans_chaine = True
        elif c == "{":
            profondeur += 1
        elif c == "}":
            profondeur -= 1
            if profondeur == 0:
                brut = texte[debut : i + 1]
                for essai in (brut, brut.replace("\\'", "'")):
                    try:
                        return json.loads(essai)
                    except json.JSONDecodeError:
                        continue
                return None
    return None


def lire_projet_pledgebox(telecharger, slug: str) -> dict | None:
    page = telecharger(f"{PB}/projects/{slug}", essais=1).decode("utf-8", "replace")
    m = re.search(r"const projectData\s*=\s*\{", page)
    if not m:
        return None
    d = _json_objet(page, m.end() - 1)
    if not d:
        return None
    lien_ks = ""
    k = re.search(r'https://www\.kickstarter\.com/projects/[^"?\s]+', page)
    if k:
        lien_ks = k.group(0)

    def nombre(x):
        try:
            return round(float(x), 2)
        except (TypeError, ValueError):
            return None

    def date(x):
        if isinstance(x, (int, float)) and x > 10**9:
            return dt.datetime.fromtimestamp(x, dt.timezone.utc).isoformat(timespec="seconds")
        if isinstance(x, str) and re.match(r"\d{4}-\d{2}-\d{2}", x):
            return x
        return None

    livraisons = []

    def chercher_livraison(x, cle=""):
        if isinstance(x, dict):
            for k, v in x.items():
                chercher_livraison(v, str(k))
        elif isinstance(x, list):
            for v in x[:50]:
                chercher_livraison(v, cle)
        elif "deliver" in cle.lower() and x:
            v = x
            if isinstance(v, (int, float)) and v > 10**9:
                v = dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%B %Y")
            if isinstance(v, str) and re.match(r"\d{4}-\d{2}", v):
                v = dt.datetime.strptime(v[:7], "%Y-%m").strftime("%B %Y")
            livraisons.append(f"Estimated delivery: {v}.")

    chercher_livraison(d)
    objectif, collecte = nombre(d.get("goal")), nombre(d.get("pledged"))
    return {
        "slug": slug,
        "nom": html.unescape(str(d.get("name") or "")).replace("\\'", "'"),
        "accroche": html.unescape(str(d.get("blurb") or "")),
        "image": d.get("image") or "",
        "categorie": d.get("category") or "",
        "createur": d.get("creator_name") or "",
        "pays": d.get("country") or d.get("location_country") or "",
        "devise": d.get("currency") or "",
        "objectif": objectif,
        "collecte": collecte,
        "collecte_usd": nombre(d.get("usd_pledged")),
        "contributeurs": d.get("backers_count"),
        "pourcentage": round(100 * collecte / objectif) if objectif and collecte is not None else None,
        "etat": d.get("state") or "",
        "debut": date(d.get("launched_at")),
        "fin": date(d.get("deadline")),
        "lien": lien_ks or f"{PB}/projects/{slug}",
        "lien_pledgebox": f"{PB}/projects/{slug}",
        "site": (d.get("websites") or "") if isinstance(d.get("websites"), str) else "",
        "livraison": " ".join(dict.fromkeys(livraisons))[:600],
    }


VARIANTES = {"": "en cours", "&sort=most_backers": "plus de contributeurs", "&sort=most_funded": "plus financés", "&type=upcoming": "bientôt lancés"}


def lister_pledgebox(telecharger, categories: list[str], pages: int) -> tuple[list[tuple[str, str, str]], list[dict]]:
    """Renvoie les (identifiant, catégorie, liste) des projets listés, et l'état de chaque page lue.
    liste = « en cours », « plus de contributeurs », « plus financés » ou « bientôt lancés »."""
    slugs, etat = [], []
    for cat in categories:
      for variante, libelle in VARIANTES.items():
        for page in range(1, pages + 1):
            url = f"{PB}/tracker-list?category={urllib.parse.quote(cat)}{variante}" + (f"&page={page}" if page > 1 else "")
            nom = f"PledgeBox / Kickstarter « {cat} », {libelle} (page {page})"
            try:
                texte = telecharger(url, essais=1).decode("utf-8", "replace")
                trouves = list(dict.fromkeys(RE_SLUG.findall(texte)))
                deja = {s for s, _, _ in slugs}
                slugs += [(s, cat, libelle) for s in trouves if s not in deja]
                etat.append({"nom": nom, "url": url, "ok": True, "articles": len(trouves), "retenus": None})
            except Exception as exc:  # noqa: BLE001
                etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
            time.sleep(2)
            if etat[-1]["ok"] and not etat[-1]["articles"]:
                break
    return slugs, etat


def lire_ulule(telecharger, requetes: list[str], jours: int = 45) -> tuple[list[dict], list[dict]]:
    projets, etat = [], []
    limite = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=jours)).isoformat()
    for q in requetes:
        url = f"https://api.ulule.com/v1/search/projects?q={urllib.parse.quote(q)}&sort=new&limit=40"
        nom = f"Ulule « {q} »"
        try:
            d = json.loads(telecharger(url, essais=1))
            n = 0
            for p in d.get("projects", []):
                if (p.get("date_online") or "") < limite:
                    continue
                titre = p.get("name") or ""
                if isinstance(titre, dict):
                    titre = titre.get("en") or titre.get("fr") or next(iter(titre.values()), "")
                sous = p.get("subtitle") or ""
                if isinstance(sous, dict):
                    sous = sous.get("en") or sous.get("fr") or next(iter(sous.values()), "")
                image = ""
                for cle in ("main_image", "image"):
                    v = p.get(cle)
                    if isinstance(v, dict):
                        image = v.get("url") or next((x.get("url") for x in v.values() if isinstance(x, dict) and x.get("url")), "")
                    elif isinstance(v, str):
                        image = v
                    if image:
                        break
                objectif = p.get("goal") or p.get("goal_raised") or None
                projets.append({
                    "nom": html.unescape(titre), "accroche": html.unescape(sous), "lien": p.get("absolute_url", ""),
                    "pays": p.get("country", ""), "devise": p.get("currency", "EUR"), "collecte": p.get("amount_raised"),
                    "objectif": objectif, "contributeurs": p.get("supporters_count") or p.get("nb_supporters"),
                    "pourcentage": p.get("percent"), "debut": p.get("date_online"), "fin": p.get("date_end"),
                    "image": image, "createur": (p.get("owner") or {}).get("name", "") if isinstance(p.get("owner"), dict) else "",
                })
                n += 1
            etat.append({"nom": nom, "url": url, "ok": True, "articles": len(d.get("projects", [])), "retenus": n})
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
        time.sleep(1)
    return projets, etat
