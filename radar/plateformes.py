"""Plateformes de financement participatif asiatiques lues directement.

Seules celles qui l'autorisent (robots.txt vérifié le 1er décembre 2026) et qui répondent depuis GitHub :
- CAMPFIRE (Japon) : listes « nouveaux projets » des catégories choisies (titre, montant, contributeurs dans la page).
- flyingV (Taïwan) : liste des nouveaux projets (titre et image).

Wadiz (Corée) n'est pas lu : son plan du site est public, mais les pages des campagnes refusent les programmes
(erreur 403 depuis GitHub). Makuake, Zeczec, Indiegogo, BackerKit : voir le rapport du lundi.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse

RE_CARTE_CF = re.compile(r'<a data_project_id="(\d+)"[^>]*?data-gtm-data-name="([^"]*)".*?</a>', re.S)
RE_CARTE_FV = re.compile(r'<a href="(https://www\.flyingv\.cc/projects/(\d+))" class="projectUrl" data-id="\d+" data-title="([^"]*)"[^>]*>(.*?)</a>', re.S)


def _nombre(texte: str | None):
    if not texte:
        return None
    try:
        return float(texte.replace(",", ""))
    except ValueError:
        return None


def lire_campfire(telecharger, categories: list[str], pages: int) -> tuple[list[dict], list[dict]]:
    projets, etat, vus = [], [], set()
    for cat in categories:
        for page in range(1, pages + 1):
            url = f"https://camp-fire.jp/projects/search?category={urllib.parse.quote(cat)}&sort=fresh" + (f"&page={page}" if page > 1 else "")
            nom = f"CAMPFIRE « {cat} », nouveaux projets (page {page})"
            try:
                texte = telecharger(url, essais=1).decode("utf-8", "replace")
                n = 0
                for m in RE_CARTE_CF.finditer(texte):
                    ident, titre, carte = m.group(1), html.unescape(m.group(2)), m.group(0)
                    if ident in vus:
                        continue
                    vus.add(ident)
                    n += 1
                    img = re.search(r'<img[^>]+src="([^"]+)"', carte)
                    pourcent = re.search(r'success-rate[^>]*>(\d+)<', carte)
                    collecte = re.search(r'現在</small>\s*([\d,]+)', carte)
                    soutiens = re.search(r'支援者</small>\s*([\d,]+)', carte)
                    projets.append({
                        "nom": titre, "accroche": "", "lien": f"https://camp-fire.jp/projects/{ident}/view",
                        "pays": "JP", "devise": "JPY", "collecte": _nombre(collecte and collecte.group(1)), "objectif": None,
                        "contributeurs": _nombre(soutiens and soutiens.group(1)), "pourcentage": _nombre(pourcent and pourcent.group(1)),
                        "debut": None, "fin": None, "image": html.unescape(img.group(1)) if img else "", "createur": "",
                        "editeur": "CAMPFIRE", "source": "CAMPFIRE (Japon)",
                    })
                etat.append({"nom": nom, "url": url, "ok": True, "articles": n, "retenus": None})
            except Exception as exc:  # noqa: BLE001
                etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
            time.sleep(3)
            if etat[-1]["ok"] and not etat[-1]["articles"]:
                break
    return projets, etat


def lire_flyingv(telecharger, pages: int) -> tuple[list[dict], list[dict]]:
    projets, etat, vus = [], [], set()
    for page in range(1, pages + 1):
        url = "https://www.flyingv.cc/projects?filter=all&sort=new" + (f"&page={page}" if page > 1 else "")
        nom = f"flyingV (Taïwan), nouveaux projets (page {page})"
        try:
            texte = telecharger(url, essais=1).decode("utf-8", "replace")
            n = 0
            for m in RE_CARTE_FV.finditer(texte):
                lien, ident, titre, carte = m.group(1), m.group(2), html.unescape(m.group(3)), m.group(4)
                if ident in vus:
                    continue
                vus.add(ident)
                n += 1
                img = re.search(r'<img[^>]+src="([^"]+)"', carte) or re.search(r'(https://static\.flyingv\.asia/[^"\s]*/projects/' + ident + r'/[^"\s]+\.(?:jpe?g|png|webp))', texte)
                projets.append({
                    "nom": titre, "accroche": "", "lien": lien, "pays": "TW", "devise": "TWD", "collecte": None, "objectif": None,
                    "contributeurs": None, "pourcentage": None, "debut": None, "fin": None,
                    "image": html.unescape(img.group(1)) if img else "", "createur": "", "editeur": "flyingV", "source": "flyingV (Taïwan)",
                })
            etat.append({"nom": nom, "url": url, "ok": True, "articles": n, "retenus": None})
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "url": url, "ok": False, "erreur": str(exc)[:200]})
        time.sleep(3)
        if etat[-1]["ok"] and not etat[-1]["articles"]:
            break
    return projets, etat
