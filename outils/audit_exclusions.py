#!/usr/bin/env python3
"""Audit des exclusions (lecture seule) : relance une collecte complète SANS rien enregistrer
et note, pour chaque article ou projet lu, quelle règle l'a gardé, écarté, masqué ou pénalisé.

- Fenêtre élargie à 30 jours (Google Actualités « when:30d », articles jusqu'à 30 jours).
- PledgeBox : ouvre TOUS les projets listés, y compris ceux que le radar n'ouvre pas
  (nom sans mot de cuisine), pour mesurer ce que ce tri fait perdre.
- Écrit audit/audit.json et audit/audit.csv. Ne touche ni à docs/data ni à config.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "radar"))
import collecte as C  # noqa: E402
import financement  # noqa: E402
import potentiel  # noqa: E402

SORTIE = RACINE / "audit"
JOURS = int(os.environ.get("JOURS", "30"))
LIMITE = (C.MAINTENANT - dt.timedelta(days=JOURS)).isoformat()


def detail(noteur: C.Noteur, art: dict, filtre: bool, type_source: str) -> dict:
    """Même calcul que Noteur.noter, mais garde le détail de chaque règle."""
    titre = art["titre"].lower()
    tout = f"{titre} {art['resume'].lower()}"
    cats = {c: noteur._compte(m, titre) * 2 + noteur._compte(m, tout) for c, m in noteur.categories.items()}
    cats = {c: n for c, n in cats.items() if n}
    pertinence = sum(cats.values()) + 2 * noteur._compte(noteur.contexte, titre) + noteur._compte(noteur.contexte, tout)
    r = {"categories": sorted(cats), "pertinence": pertinence, "regles": []}
    if filtre and not cats:
        r["regles"].append("filtre: aucun mot de catégorie")
    elif filtre and pertinence < 3:
        r["regles"].append("filtre: pertinence < 3")
    financement_l = sorted({m.group(0) for m in C.RE_FINANCEMENT.finditer(art["resume_html"] + " " + art["lien"])})
    for m in noteur.exclure:
        if m.search(titre):
            r["regles"].append(f"mot exclu: {m.pattern.replace('(?<![a-z0-9])', '').replace('(?![a-z0-9])', '')}")
    if re.search(r"\$\d+ off|\d+\s?% off|\bdeal\b|\bsave \$|walmart|costco", titre):
        r["regles"].append("promotion")
    if re.search(r"\bpage \d+\s*$", titre) or re.match(r"^(\d+|top \d+|ten|five|seven)\s", titre):
        r["regles"].append("liste ou fil de forum")
    if cats.get("Ustensiles") and noteur._compte(noteur.couteaux, titre) and not noteur._compte(noteur.couteaux_ctx, tout):
        r["regles"].append("couteau hors cuisine")
    if noteur._compte(noteur.aliments, titre) and not noteur._compte(noteur.objets_precis, titre):
        r["regles"].append("aliment ou boisson")
    if C.RE_LEVEE.search(titre) and not re.search(r"kickstarter|indiegogo|backerkit|ulule|makuake|wadiz|crowdfund", tout):
        r["regles"].append("levée de fonds")
    if noteur.objets and not financement_l and not noteur._compte(noteur.objets, tout):
        r["regles"].append("pénalité: aucun nom d'objet (-25)")
    groupe = next((g for g, m in noteur.groupes if m.search(titre)), "") or next((g for g, m in noteur.connues if m.search(art["titre"])), "")
    if groupe:
        r["regles"].append(f"grand groupe / marque connue: {groupe}")
    note = noteur.noter(art, filtre, type_source)
    r["score"] = note["score"] if note else None
    r["exclu"] = bool(note and note["exclu"])
    r["grand_groupe"] = groupe
    if note and note["score"] < C.SEUIL_SCORE:
        r["regles"].append(f"note {note['score']} < {C.SEUIL_SCORE} (jamais enregistré)")
    # issue finale telle que le radar la verrait
    if note is None:
        r["issue"] = "jeté (filtre)"
    elif note["score"] < C.SEUIL_SCORE:
        r["issue"] = "jeté (note trop basse)"
    elif note["exclu"]:
        r["issue"] = "enregistré mais écarté (invisible)"
    elif groupe:
        r["issue"] = "masqué (marque connue)"
    else:
        r["issue"] = "gardé"
    return r


def main() -> int:
    sources = C.lire_json(C.CONFIG / "sources.json", {})
    mots = C.lire_json(C.CONFIG / "mots-cles.json", {})
    noteur = C.Noteur(mots)
    deja_vus = C.charger_deja_vus()
    for liste in [*mots["categories"].values(), mots["contexte_cuisine"], mots["signaux_lancement"], mots["signaux_interet"]]:
        for m in liste:
            C.MOTS_COURANTS.update(C.mots_titre(m))
    C.MOTS_COURANTS.update({"kickstarter", "indiegogo", "smart", "home", "world", "world's", "first", "goal", "raises", "launches", "unveils", "maker", "machine", "portable", "design"})
    lignes, etat = [], []

    def ajouter(art, source, type_source, filtre, extra=None):
        d = detail(noteur, art, filtre, type_source)
        titre_min = art["titre"].lower()
        d["deja_cite"] = any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", titre_min) for n in deja_vus)
        if d["deja_cite"]:
            d["regles"].append("déjà cité")
            if d["issue"] == "gardé":
                d["issue"] = "masqué (déjà cité)"
        lignes.append({"source": source, "type_source": type_source, "titre": art["titre"], "lien": art["lien"],
                       "date": art.get("date"), "resume": art.get("resume", "")[:400], **d, **(extra or {})})

    # 1. flux RSS et Google Actualités (fenêtre 30 jours)
    a_lire = []
    for f in sources.get("flux", []):
        if not f.get("actif", True):
            continue
        a_lire.append((f["nom"], f["url"].replace("when:14d", f"when:{JOURS}d"), f.get("type", ""), f.get("filtre", True)))
        for page in range(2, int(f.get("pages", 1)) + 1):
            sep = "&" if "?" in f["url"] else "?"
            a_lire.append((f"{f['nom']} (page {page})", f"{f['url']}{sep}paged={page}", f.get("type", ""), f.get("filtre", True)))
    for langue, requetes in sources.get("recherches_google_news", {}).items():
        if langue.startswith("_"):
            continue
        for r in requetes:
            try:
                url = C.flux_google_news(r, langue, f"{JOURS}d", sources["recherches_google_news"].get("_editions", {}))
            except KeyError:
                continue
            a_lire.append((f"Google Actualités ({langue}) « {r} »", url, "recherche" if langue.startswith("en") else "recherche locale", True))
    for nom, url, type_source, filtre in a_lire:
        try:
            articles = C.analyser_flux(C.telecharger(url))
        except Exception as exc:  # noqa: BLE001
            etat.append({"nom": nom, "ok": False, "erreur": str(exc)[:200]})
            continue
        n = 0
        for art in articles:
            if art["date"] and art["date"] < LIMITE:
                continue
            if "news.google." in url and " - " in art["titre"]:
                art["titre"], editeur = art["titre"].rsplit(" - ", 1)
                art["editeur"] = art["editeur"] or editeur
            ajouter(art, nom, type_source, filtre, {"trop_vieux_pour_radar": bool(art["date"] and art["date"] < (C.MAINTENANT - dt.timedelta(days=21)).isoformat())})
            n += 1
        etat.append({"nom": nom, "ok": True, "articles": len(articles), "dans_fenetre": n})
        print(f"[ok] {nom}: {n}")
        time.sleep(1.5 if "news.google." in url else 0.5)

    # 2. PledgeBox : toutes les pages de projets, y compris celles que le radar n'ouvre pas
    conf = sources.get("pledgebox", {})
    slugs, etat_l = financement.lister_pledgebox(C.telecharger, conf.get("categories", ["food", "design", "technology"]), int(conf.get("pages", 2)))
    etat += etat_l
    mots_slug = sorted({m.lower().replace(" ", "-") for l in noteur.mots_bruts for m in l if len(m) >= 4 and not C.RE_CJK.search(m)}, key=len, reverse=True)
    motif_cuisine = re.compile("|".join(re.escape(m) for m in mots_slug))
    print(f"PledgeBox : {len(slugs)} projets listés")
    for slug, cat, liste in slugs:
        ouvert_par_radar = liste in set(conf.get("lire_toute_la_liste", ["bientôt lancés"])) or bool(motif_cuisine.search(slug))
        try:
            p = financement.lire_projet_pledgebox(C.telecharger, slug)
        except Exception as exc:  # noqa: BLE001
            lignes.append({"source": "PledgeBox", "titre": slug, "lien": f"{financement.PB}/projects/{slug}", "issue": "erreur de lecture", "regles": [str(exc)[:100]]})
            continue
        finally:
            time.sleep(1.2)
        if not p:
            continue
        art = {"titre": p["nom"], "resume": p["accroche"], "resume_html": p["lien"], "lien": p["lien"], "date": p["debut"], "image": p["image"]}
        fonds = {k: p[k] for k in ("devise", "collecte", "objectif", "contributeurs", "pourcentage", "etat", "debut", "fin")}
        ajouter(art, f"PledgeBox ({cat})", "financement participatif", True,
                {"slug": slug, "ouvert_par_radar": ouvert_par_radar, "categorie_ks": p.get("categorie"), "pays": p.get("pays"), "fonds": fonds,
                 "etat_campagne": potentiel.etat_campagne(fonds, C.MAINTENANT.isoformat())})
        if not ouvert_par_radar:
            lignes[-1]["regles"].insert(0, "PledgeBox: nom de projet sans mot de cuisine (page jamais ouverte)")
            lignes[-1]["issue"] = "jamais ouvert (nom sans mot de cuisine)"

    # 3. Ulule
    projets, etat_u = financement.lire_ulule(C.telecharger, sources.get("ulule", {}).get("requetes", []))
    etat += etat_u
    for p in projets:
        art = {"titre": p["nom"], "resume": p["accroche"], "resume_html": p["lien"], "lien": p["lien"], "date": p["debut"], "image": p["image"]}
        ajouter(art, "Ulule", "financement participatif", True, {"pays": p.get("pays")})

    # 4. doublons : paires de titres que le radar fusionnerait
    gardes = [l for l in lignes if l.get("issue") in ("gardé", "masqué (déjà cité)", "masqué (marque connue)", "enregistré mais écarté (invisible)")]
    paires = []
    cles = [(l, C.mots_titre(l["titre"])) for l in gardes]
    for i, (a, ka) in enumerate(cles):
        for b, kb in cles[i + 1:]:
            if a["lien"] != b["lien"] and C.meme_sujet(ka, kb, C.MOTS_COURANTS):
                paires.append({"a": a["titre"], "lien_a": a["lien"], "b": b["titre"], "lien_b": b["lien"], "communs": sorted(ka & kb)})

    SORTIE.mkdir(exist_ok=True)
    (SORTIE / "audit.json").write_text(json.dumps({"date": C.MAINTENANT.isoformat(), "jours": JOURS, "lignes": lignes, "paires_doublons": paires, "etat": etat},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    with (SORTIE / "audit.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["issue", "score", "règles", "titre", "lien", "source", "date"])
        for l in lignes:
            w.writerow([l.get("issue"), l.get("score"), " | ".join(l.get("regles", [])), l["titre"], l["lien"], l["source"], l.get("date")])
    from collections import Counter
    print("\nIssues :", Counter(l.get("issue") for l in lignes))
    print("Règles :", Counter(r.split(":")[0] if not r.startswith("mot exclu") else r for l in lignes for r in l.get("regles", [])).most_common(60))
    print("Paires de doublons :", len(paires))
    return 0


if __name__ == "__main__":
    sys.exit(main())
