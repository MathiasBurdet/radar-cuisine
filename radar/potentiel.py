"""Note « potentiel agent » : 5 sous-notes sur 20, chacune avec sa raison.

1. Taille de la marque  2. Absence en France  3. Potentiel en boutique  4. Intérêt du public  5. Prête à démarcher
Les vérifications du rapport du lundi (docs/data/verifications.json) priment sur les estimations automatiques.
"""
from __future__ import annotations

import re

SYMBOLES = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "円": "JPY", "₩": "KRW", "원": "KRW", "EUR": "EUR", "USD": "USD", "euro": "EUR", "euros": "EUR", "dollars": "USD"}
CONSOMMABLES = r"\b(honey|sauce|snack|chocolate bar|beans?|roast(?:ed)? coffee|cookbook|book|magazine|subscription|box(?:es)?|restaurant|caf[eé] opening|bakery|brewery|pizzeria|spice blend|tea blend|food truck|miel|livre|épicerie|hojicha|matcha of|loose leaf|bread|protein|umami|single origin|jerky|cookies?|candy)\b"
# Mots qui contiennent un mot « consommable » mais désignent un objet (« knock box », « bean-to-cup », « bread maker »)
OBJETS_TROMPEURS = r"\b(?:knock|lunch|bento|bread|spice|storage|ice|tea|coffee|tool|gift|cutlery|knife|pizza|smoker|cooler)[- ]box(?:es)?\b|\bbeans?[- ]to[- ]cup\b|\bbread[- ](?:maker|machine|knife|box|oven|bin|slicer)s?\b|\bbook[- ](?:stand|holder)s?\b|\bcookbook (?:stand|holder)s?\b"
JEUNE = r"\b(startup|start-up|founder|co-founder|independent|family[- ]run|small team|first product|debut|self-funded|bootstrapped|fondateur|jeune marque|indépendant)\b"


FINANCEMENT_MOTS = r"kickstarter|indiegogo|backerkit|ulule|makuake|wadiz|green funding|campfire|crowdfund|クラウドファンディング|応援購入|支援総額|펀딩|와디즈"
ETATS_ECHEC = {"canceled", "cancelled", "failed", "suspended"}


def montant_asiatique(texte: str) -> tuple[float, str] | None:
    """Montant collecté écrit en japonais ou en coréen : « 1億900万円 », « 3,500万円 », « 2억 원 », « 5,000만 원 »."""
    meilleur = None
    for m in re.finditer(r"(?:(\d[\d,]*)億)?\s?(?:(\d[\d,]*)万)?\s?円", texte):
        oku, man = m.group(1), m.group(2)
        if not (oku or man):
            continue
        v = int((oku or "0").replace(",", "")) * 100_000_000 + int((man or "0").replace(",", "")) * 10_000
        meilleur = max(meilleur or (0, "JPY"), (v, "JPY"))
    for m in re.finditer(r"(?:(\d[\d,]*)억)?\s?(?:(\d[\d,]*)만)?\s?원", texte):
        eok, man = m.group(1), m.group(2)
        if not (eok or man):
            continue
        v = int((eok or "0").replace(",", "")) * 100_000_000 + int((man or "0").replace(",", "")) * 10_000
        if not meilleur or meilleur[1] == "KRW":
            meilleur = max(meilleur or (0, "KRW"), (v, "KRW"))
    return meilleur if meilleur and meilleur[0] else None


def etat_campagne(fonds: dict, maintenant: str = "") -> str:
    """'echec' (annulée, échouée, suspendue), 'a_venir' (pas encore lancée sur Kickstarter), 'difficile' (en cours mais loin de l'objectif) ou ''."""
    if not fonds:
        return ""
    etat = (fonds.get("etat") or "").lower()
    if etat in ETATS_ECHEC:
        return "echec"
    if etat == "submitted" and not fonds.get("contributeurs") and not fonds.get("collecte"):
        return "a_venir"
    pct, debut = fonds.get("pourcentage"), (fonds.get("debut") or "")[:10]
    if etat == "live" and pct is not None and pct < 25 and (fonds.get("contributeurs") or 0) < 20 and debut and maintenant and debut <= maintenant:
        import datetime as dt
        try:
            jours = (dt.date.fromisoformat(maintenant[:10]) - dt.date.fromisoformat(debut)).days
        except ValueError:
            jours = 0
        if jours >= 3:
            return "difficile"
    return ""


def en_euros(montant, devise: str, taux: dict) -> float | None:
    if montant is None:
        return None
    t = taux.get((devise or "").upper())
    return round(float(montant) * t) if t else None


def prix_en_euros(textes: list[str], taux: dict) -> list[int]:
    resultats = []
    for p in textes:
        m = re.search(r"(US\$|\$|€|£|¥|₩|EUR|USD)?\s?(\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?)\s?(€|euros?|dollars|円|원)?", p, re.I)
        if not m:
            continue
        symbole = (m.group(1) or m.group(3) or "").strip()
        devise = SYMBOLES.get(symbole, SYMBOLES.get(symbole.lower(), ""))
        brut = m.group(2).replace(" ", "")
        if devise in ("JPY", "KRW"):
            brut = brut.replace(",", "").replace(".", "")
        elif re.search(r"[.,]\d{3}$", brut) or re.search(r"[.,]\d{3}[.,]", brut):
            brut = re.sub(r"[.,](?=\d{3})", "", brut).replace(",", ".")
        else:
            brut = brut.replace(",", ".")
        try:
            val = en_euros(float(brut), devise, taux)
        except ValueError:
            continue
        if val and 3 <= val <= 5000:
            resultats.append(val)
    return resultats


def calculer(item: dict, taux: dict, maintenant: str = "") -> dict:
    v = item.get("verif") or {}
    texte = f"{item['titre']} {item.get('resume', '')} {item.get('description', '')}".lower()
    fonds = item.get("fonds") or {}
    campagne = etat_campagne(fonds, maintenant)
    asiatique = None if fonds.get("collecte") else montant_asiatique(f"{item['titre']} {item.get('resume', '')}")
    financement_cite = bool(re.search(FINANCEMENT_MOTS, texte))
    raisons = {}

    # 1. Taille de la marque
    if item.get("grand_groupe"):
        taille, raisons["taille"] = 0, f"marque connue ou grand groupe ({item['grand_groupe']})"
    elif v.get("salaries"):
        n = int(re.sub(r"\D", "", str(v["salaries"])) or 0)
        taille = 20 if n and n <= 20 else 16 if n and n <= 100 else 4
        raisons["taille"] = f"environ {v['salaries']} salariés (vérifié lundi)"
    elif item.get("financement") or fonds or financement_cite:
        taille, raisons["taille"] = 16, "campagne de financement participatif : marque jeune"
    elif re.search(JEUNE, texte):
        taille, raisons["taille"] = 14, "l'article parle d'une jeune marque ou d'un fondateur"
    else:
        taille, raisons["taille"] = 10, "taille inconnue"

    # 2. Absence en France
    fr = (v.get("france") or "").lower()
    if fr.startswith("abs"):
        france, raisons["france"] = 20, "absente de France (vérifié lundi)"
    elif fr.startswith("lim"):
        france, raisons["france"] = 10, "présence limitée en France (vérifié lundi)"
    elif fr.startswith("pr"):
        france, raisons["france"] = 0, "déjà vendue en France (vérifié lundi)"
    elif (item.get("pays") or "").upper() == "FR":
        france, raisons["france"] = 2, "marque française"
    elif item.get("grand_groupe"):
        france, raisons["france"] = 2, "marque probablement déjà distribuée en France"
    else:
        france, raisons["france"] = 10, "non vérifié"

    # 3. Potentiel en boutique
    prix = [v["prix_eur"]] if v.get("prix_eur") else prix_en_euros(item.get("prix", []), taux)
    if re.search(CONSOMMABLES, re.sub(OBJETS_TROMPEURS, " ", texte)):
        boutique, raisons["boutique"] = 4, "produit alimentaire, livre ou lieu : pas un objet à distribuer"
    elif prix:
        p = sorted(prix)[len(prix) // 2]
        if 30 <= p <= 400:
            boutique = 20 if 40 <= p <= 200 else 16
            raisons["boutique"] = f"prix d'environ {p} € : dans la cible 30 à 400 €"
        else:
            boutique = 6
            raisons["boutique"] = f"prix d'environ {p} € : hors de la cible 30 à 400 €"
    else:
        boutique, raisons["boutique"] = 10, "prix inconnu"

    # 4. Intérêt du public
    interet, details = 0, []
    eur = en_euros(fonds.get("collecte"), fonds.get("devise", ""), taux)
    if not eur and asiatique and financement_cite:
        eur = en_euros(asiatique[0], asiatique[1], taux)
    if eur:
        interet += 20 if eur >= 200_000 else 15 if eur >= 50_000 else 11 if eur >= 10_000 else 6
        details.append(f"{eur:,} € collectés".replace(",", " "))
    if fonds.get("pourcentage") and fonds["pourcentage"] >= 100:
        interet += 4
        details.append(f"objectif atteint à {fonds['pourcentage']} %")
    if item.get("nb_sources", 1) > 1:
        interet += 4 * (item["nb_sources"] - 1)
        details.append(f"vu dans {item['nb_sources']} sources")
    if re.search(r"\b(award|winner|red dot|if design|sold out|waitlist|best of)\b", texte):
        interet += 4
        details.append("prix de design ou rupture de stock")
    if item.get("tendance") == "hausse":
        interet += 3
        details.append("en hausse cette semaine")
    interet = min(20, interet or 4)
    raisons["interet"] = ", ".join(details) or "pas encore de signal mesuré"
    if campagne == "a_venir":
        raisons["interet"] = (raisons["interet"] + " ; " if details else "") + "campagne pas encore lancée : intérêt à mesurer au lancement"
    elif campagne:
        interet = 0
        raisons["interet"] = {
            "echec": "campagne annulée, échouée ou suspendue",
            "difficile": f"campagne en difficulté : {fonds.get('pourcentage')} % de l'objectif, {fonds.get('contributeurs') or 0} contributeurs",
        }[campagne]

    # 5. Prête à démarcher
    pret, details = 2, []
    if item.get("site_marque") or v.get("site"):
        pret += 5
        details.append("site de la marque trouvé")
    auto = item.get("contacts") or {}
    if v.get("contact"):
        pret += 6
        details.append("contact public trouvé")
    elif auto.get("email"):
        pret += 6
        details.append("e-mail de la marque trouvé automatiquement")
    elif auto.get("page_contact") or auto.get("instagram") or auto.get("linkedin"):
        pret += 3
        details.append("page contact ou réseau social de la marque trouvé")
    if "revendeurs" in item.get("signaux_prets", []):
        pret += 5
        details.append("cherche des revendeurs")
    if "europe" in item.get("signaux_prets", []):
        pret += 3
        details.append("livre en Europe")
    if fonds.get("pourcentage") and fonds["pourcentage"] >= 100:
        pret += 4
        details.append("campagne réussie : production probable")
    elif not fonds and asiatique and financement_cite:
        pret += 4
        details.append("financement participatif réussi au Japon ou en Corée")
    if campagne == "a_venir":
        pret += 4
        details.append("lancement prochain : bon moment pour contacter la marque")
    pret = min(20, pret)
    raisons["pret"] = ", ".join(details) or "aucune information pour l'instant"
    if campagne in ("echec", "difficile"):
        pret = 0
        raisons["pret"] = "campagne annulée ou en difficulté : rien à démarcher pour l'instant"

    return {
        "potentiel": taille + france + boutique + interet + pret,
        "sous_notes": {"taille": taille, "france": france, "boutique": boutique, "interet": interet, "pret": pret},
        "raisons": raisons,
        "prix_eur": sorted(prix)[len(prix) // 2] if prix else None,
    }
