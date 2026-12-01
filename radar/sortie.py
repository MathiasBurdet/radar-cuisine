"""Date de sortie d'un produit, seulement quand un texte collecté la donne clairement.

Règle d'or : on ne devine jamais. Une date n'est gardée que si la même phrase contient un mot
de sortie (« ships », « disponible », « livraison », « release »…) près de la date.
La date du jour d'un article, une date de fin de campagne ou une date sans mot de sortie sont ignorées.

Résultat : {"texte": "mars 2027", "precision": "mois", "tri": "2027-03-15", "source": lien, "extrait": phrase}
précisions possibles : jour, mois, periode, annee, disponible.
"""
from __future__ import annotations

import datetime as dt
import re

MOIS = {
    # anglais
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    # français
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
    # allemand, espagnol, italien (formes différentes seulement)
    "januar": 1, "februar": 2, "märz": 3, "juni": 6, "juli": 7, "oktober": 10, "dezember": 12,
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    "gennaio": 1, "febbraio": 2, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "settembre": 9, "ottobre": 10, "dicembre": 12,
}
NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

# périodes : (motif, libellé français, mois du milieu pour le tri)
PERIODES = [
    (r"(?:early|début(?: de)?|anfang|inicios de|inizio)", "début", 2),
    (r"(?:mid|mid-|milieu(?: de)?|mitte|mediados de|metà)", "milieu", 6),
    (r"(?:late|end of|fin(?: de)?|ende|finales de|fine)", "fin", 11),
    (r"(?:spring|printemps|frühling|frühjahr|primavera)", "printemps", 4),
    (r"(?:summer|été|ete|sommer|verano|estate)", "été", 7),
    (r"(?:fall|autumn|automne|herbst|otoño|autunno)", "automne", 10),
    (r"(?:winter|hiver|invierno|inverno)", "hiver", 12),
    (r"(?:holiday season|the holidays|fêtes de fin d'année|noël|christmas)", "fêtes de fin d'année", 12),
]
# mots qui annoncent une sortie : forts (le produit arrive chez les gens), faibles (annonce, lancement)
FORTS = (r"ship(?:s|ping|ped|ment)?|deliver(?:y|ies|s|ed)?|release[sd]?|on sale|in stores|hits? (?:stores|shelves)"
         r"|available|availability|retail(?:s|ing)? (?:in|from|on)|go(?:es)? on sale|arriv(?:e|es|ing)"
         r"|sortie|sortira|disponible|disponibilité|livraison|livré|commercialis|en vente|en magasin|arrivera"
         r"|erhältlich|verfügbar|marktstart|auslieferung|lieferung|erscheint"
         r"|disponibile|uscita|spedizion|consegn|lanzamiento|envío|envíos|a la venta")
FAIBLES = r"launch(?:es|ing|ed)?|coming|expected|planned|slated|scheduled|pre-?orders?|lancement|prévu|attendu|précommande"
RE_MOT = re.compile(rf"\b(?:{FORTS}|{FAIBLES})", re.I)
RE_FORT = re.compile(rf"\b(?:{FORTS})", re.I)
# ce qui parle de la campagne et non du produit : on ne prend pas ces dates
RE_CAMPAGNE = re.compile(r"campaign (?:ends|closes|runs)|ends on|deadline|fin de (?:la )?campagne|se termine|launch(?:es|ed)? on (?:kickstarter|indiegogo)|live on (?:kickstarter|indiegogo)", re.I)
DEJA_DISPO = re.compile(
    r"\b(?:(?:is |are )?(?:now available|out now)|available now|(?:is|are) now out|on sale now|now on sale|in stock now|available today"
    r"|(?:est |sont )?(?:déjà |dès maintenant |dès aujourd'hui |désormais |maintenant )disponibles?|disponibles? dès (?:maintenant|aujourd'hui)"
    r"|ab sofort (?:erhältlich|verfügbar)|ya (?:está )?disponible|già disponibile|ora disponibile)\b", re.I)
RE_SUITE_CAMPAGNE = re.compile(r"^\W{0,3}(?:to )?(?:pre-?order|on (?:kickstarter|indiegogo|backerkit|ulule|makuake)|for (?:pre-?order|backers)|via (?:kickstarter|indiegogo))", re.I)

M = "(" + "|".join(sorted(MOIS, key=len, reverse=True)) + r")\.?"
AN = r"(20\d\d)"
MOTIFS = [
    # 12 mars 2027 / 12. März 2027 / 12 de marzo de 2027
    ("jour", re.compile(rf"\b(\d{{1,2}})(?:er|st|nd|rd|th)?\.?\s+(?:de\s+)?{M}\s+(?:de\s+)?{AN}\b", re.I), "jma"),
    # March 12, 2027
    ("jour", re.compile(rf"\b{M}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+{AN}\b", re.I), "mja"),
    # 2027-03-12
    ("jour", re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b"), "iso"),
    # Q2 2027 / T2 2027 / 2Q 2027
    ("periode", re.compile(rf"\b(?:Q|T)([1-4])\s*(?:of\s+)?{AN}\b|\b([1-4])Q\s*{AN}\b"), "trim"),
    # mars 2027 / March 2027
    ("mois", re.compile(rf"\b(?:in |en |im |a |di |de )?{M}\s+(?:de\s+|of\s+)?{AN}\b", re.I), "ma"),
    # printemps 2027 / early 2027
    ("periode", re.compile(r"\b(" + "|".join(p for p, _, _ in PERIODES) + rf")\s+(?:de\s+|of\s+|del\s+)?{AN}\b", re.I), "per"),
    # in 2027 / en 2027 (année seule, seulement avec une préposition)
    ("annee", re.compile(rf"\b(?:in|en|im|nel|by|d'ici|from|à partir de|dès)\s+{AN}\b", re.I), "an"),
]
RANG = {"jour": 4, "mois": 3, "periode": 2, "annee": 1}


def _phrases(texte: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?。])\s+|\s*[\n•|]\s*", texte) if 10 <= len(p.strip()) <= 600]


def _lire(type_motif: str, m: re.Match) -> tuple[str, str, int, int, int] | None:
    """Renvoie (texte français, précision, année, mois, jour) ou None si la date est impossible."""
    g = m.groups()
    try:
        if type_motif == "jma":
            j, mo, a = int(g[0]), MOIS[g[1].lower()], int(g[2])
        elif type_motif == "mja":
            mo, j, a = MOIS[g[0].lower()], int(g[1]), int(g[2])
        elif type_motif == "iso":
            a, mo, j = int(g[0]), int(g[1]), int(g[2])
        elif type_motif == "trim":
            t, a = (int(g[0]), int(g[1])) if g[0] else (int(g[2]), int(g[3]))
            return f"T{t} {a}", "periode", a, 3 * t - 1, 15
        elif type_motif == "ma":
            mo, a = MOIS[g[0].lower()], int(g[1])
            return f"{NOMS_MOIS[mo - 1]} {a}", "mois", a, mo, 15
        elif type_motif == "per":
            mot, a = g[0].lower(), int(g[1])
            for motif, libelle, mois in PERIODES:
                if re.fullmatch(motif, mot, re.I):
                    texte = f"{libelle} {a}" if libelle in ("printemps", "été", "automne", "hiver") else (
                        f"fêtes de fin d'année {a}" if libelle.startswith("fêtes") else f"{libelle} {a}")
                    return texte, "periode", a, mois, 15
            return None
        else:
            a = int(g[0])
            return str(a), "annee", a, 7, 1
        dt.date(a, mo, j)
    except (ValueError, KeyError, IndexError):
        return None
    return f"{j}{'er' if j == 1 else ''} {NOMS_MOIS[mo - 1]} {a}", "jour", a, mo, j


def chercher(textes: list[tuple[str, str]], maintenant: dt.datetime) -> dict | None:
    """textes : liste de (texte, lien source). Renvoie la date de sortie la plus sûre, ou None."""
    annee = maintenant.year
    meilleurs = []
    for texte, source in textes:
        if not texte:
            continue
        for ordre, phrase in enumerate(_phrases(texte)):
            if RE_CAMPAGNE.search(phrase):
                continue
            phrase = re.sub(r"(?i)press[- ]releases?|communiqués? de presse|pressemitteilung(?:en)?", "communiqué", phrase)
            dispo = DEJA_DISPO.search(phrase)
            if dispo and not RE_SUITE_CAMPAGNE.search(phrase[dispo.end():]) and not re.search(
                    r"kickstarter|indiegogo|backerkit|pre-?order|précommande|campaign|campagne", phrase, re.I):
                meilleurs.append(((True, 5, -ordre), {"texte": "Déjà disponible", "precision": "disponible",
                                                      "tri": maintenant.date().isoformat(), "source": source, "extrait": phrase[:300]}))
            mots = [mm for mm in RE_MOT.finditer(phrase)]
            if not mots:
                continue
            deja_pris = []
            for precision, motif, type_motif in MOTIFS:
                for m in motif.finditer(phrase):
                    if any(m.start() < f and m.end() > d for d, f in deja_pris):
                        continue  # « mars 2027 » déjà compris dans « 12 mars 2027 »
                    lu = _lire(type_motif, m)
                    if not lu:
                        continue
                    libelle, prec, a, mo, j = lu
                    if not (annee - 1 <= a <= annee + 3):
                        continue
                    # le mot de sortie doit être proche de la date (moins de 70 caractères)
                    proches = [mm for mm in mots if abs(mm.start() - m.start()) <= 70]
                    if not proches:
                        continue
                    if prec == "annee" and a < annee:
                        continue
                    proche = min(proches, key=lambda mm: abs(mm.start() - m.start()))
                    fort = bool(RE_FORT.fullmatch(proche.group(0)))
                    avant = phrase[max(0, m.start() - 45):m.start()]
                    if not fort and re.search(r"kickstarter|indiegogo|backerkit|ulule|makuake|campaign|campagne", avant, re.I):
                        continue  # date de lancement de la campagne, pas du produit
                    deja_pris.append((m.start(), m.end()))
                    tri = f"{a:04d}-{mo:02d}-{j:02d}"
                    # une date passée de plus de 6 mois n'est probablement pas celle de ce produit
                    if tri < (maintenant - dt.timedelta(days=183)).date().isoformat():
                        continue
                    meilleurs.append(((fort, RANG[prec], -ordre), {"texte": libelle, "precision": prec, "tri": tri,
                                                                    "source": source, "extrait": phrase[:300]}))
    if not meilleurs:
        return None
    meilleurs.sort(key=lambda x: x[0], reverse=True)
    return meilleurs[0][1]


def meilleure(*resultats: dict | None) -> dict | None:
    """La plus précise de plusieurs dates trouvées (« déjà disponible » d'abord, puis jour, mois, période, année)."""
    rang = {"disponible": 5, **RANG}
    valides = [r for r in resultats if r]
    return max(valides, key=lambda r: rang.get(r["precision"], 0)) if valides else None


def affichage(sortie: dict | None) -> str:
    if not sortie:
        return ""
    return sortie["texte"] if sortie["precision"] == "disponible" else f"Sortie : {sortie['texte']}"
