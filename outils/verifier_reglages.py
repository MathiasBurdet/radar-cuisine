"""Garde-fou des améliorations automatiques du lundi.

Compare les réglages actuels (config/) avec une version de référence (par défaut origin/main, ou REF=<commit>) et vérifie que :
- chaque fichier JSON reste lisible et garde sa forme ;
- rien n'a été supprimé ni modifié (seulement des ajouts), y compris les réglages d'une source existante
  (« actif », « filtre », « type », « pages ») ;
- il y a au plus 5 ajouts au total ;
- chaque nouvelle source répond et renvoie bien des articles (sauf HORS_LIGNE=1) ;
- les ajouts ne cachent pas de bons produits : la base actuelle est re-notée avec les anciens puis les nouveaux réglages ;
  un produit visible noté 40 ou plus ne doit pas disparaître à cause d'une exclusion, et un nom ajouté à deja-vus.txt
  ou une marque ajoutée ne doivent pas en cacher plusieurs (au plus 1 pour un nom de produit, 3 pour une marque).

Utilisation : python3 outils/verifier_reglages.py   (code de sortie 0 = tout va bien)
Avec FICHIERS_FAUTIFS=<fichier>, la liste des fichiers de réglage en faute y est écrite (pour les annuler).
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "radar"))
MAX_AJOUTS = 5
NOTE_PROTEGEE = 40
MAX_PAR_NOM, MAX_PAR_MARQUE = 1, 3
FICHIERS_JSON = ["config/sources.json", "config/mots-cles.json", "config/reglages.json"]
FICHIERS_TEXTE = ["config/marques-connues.txt", "config/deja-vus.txt"]
REF = os.environ.get("REF") or "origin/main"


def ancien(chemin: str) -> str:
    try:
        return subprocess.run(["git", "show", f"{REF}:{chemin}"], cwd=RACINE, capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return ""


def lignes(texte: str) -> list[str]:
    return [l.strip() for l in texte.splitlines() if l.strip() and not l.strip().startswith("#")]


def elements(d) -> set[str]:
    """Toutes les valeurs simples d'un JSON, repérées par leur chemin (pour voir ajouts et suppressions).
    Une source (« flux ») compte comme un seul élément, avec TOUS ses réglages : en changer un est une modification."""
    out = set()

    def parcourir(x, chemin):
        if isinstance(x, dict):
            for k, v in x.items():
                if not str(k).startswith("_"):
                    parcourir(v, f"{chemin}/{k}")
        elif isinstance(x, list):
            for v in x:
                parcourir(v, chemin) if isinstance(v, (dict, list)) else out.add(f"{chemin} = {v}")
        else:
            out.add(f"{chemin} = {x}")

    if isinstance(d, dict) and isinstance(d.get("flux"), list):
        for f in d["flux"]:
            out.add("flux = " + json.dumps(f, ensure_ascii=False, sort_keys=True))
        d = {k: v for k, v in d.items() if k != "flux"}
    parcourir(d, "")
    return out


def tester_source(url: str) -> str:
    """Renvoie un message d'erreur, ou "" si la source répond avec des articles."""
    import collecte as C
    try:
        n = len(C.analyser_flux(C.telecharger(url, essais=2)))
    except Exception as exc:  # noqa: BLE001
        return f"la nouvelle source {url} ne répond pas ({str(exc)[:100]})"
    return "" if n else f"la nouvelle source {url} répond mais ne contient aucun article (pas un flux RSS ?)"


def visibles(config_dir: Path, base: list[dict]) -> dict[str, dict]:
    """Re-note une copie de la base avec les réglages du dossier donné ; renvoie les fiches visibles par identifiant."""
    import collecte as C
    garde = C.CONFIG
    C.CONFIG = config_dir
    try:
        mots = json.loads((config_dir / "mots-cles.json").read_text(encoding="utf-8"))
        noteur = C.Noteur(mots)
        copie = copy.deepcopy(base)
        C.renoter(copie, noteur, C.charger_deja_vus())
    finally:
        C.CONFIG = garde
    return {i["id"]: i for i in copie if not (i["exclu"] or i["grand_groupe"] or i["deja_cite"])}


def impact(anciens_textes: dict[str, str], nouveaux_noms: list[str], nouvelles_marques: list[str]) -> list[tuple[str, str]]:
    """Produits notés NOTE_PROTEGEE ou plus que les nouveaux réglages cacheraient. Renvoie (fichier fautif, message)."""
    base = json.loads((RACINE / "docs/data/produits.json").read_text(encoding="utf-8")) if (RACINE / "docs/data/produits.json").exists() else []
    base = [i for i in base if i.get("potentiel", 0) >= NOTE_PROTEGEE]
    if not base:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        vieux = Path(tmp)
        for chemin, texte in anciens_textes.items():
            (vieux / Path(chemin).name).write_text(texte, encoding="utf-8")
        avant = visibles(vieux, base)
    apres = visibles(RACINE / "config", base)
    perdus = [avant[i] for i in avant if i not in apres]
    erreurs, par_nom, par_marque = [], {}, {}
    for p in perdus:
        titre = p["titre"]
        nom = next((n for n in nouveaux_noms if re.search(r"(?<!\w)" + re.escape(n.lower()) + r"(?!\w)", titre.lower())), None)
        marque = next((m for m in nouvelles_marques if m.lower() in titre.lower()), None)
        if nom:
            par_nom.setdefault(nom, []).append(titre)
        elif marque:
            par_marque.setdefault(marque, []).append(titre)
        else:
            erreurs.append(("config/mots-cles.json", f"un ajout cacherait « {titre[:80]} » ({p.get('potentiel')}/100)"))
    for nom, titres in par_nom.items():
        if len(titres) > MAX_PAR_NOM:
            erreurs.append(("config/deja-vus.txt", f"le nom « {nom} » est trop général : il cacherait {len(titres)} produits ({' ; '.join(t[:50] for t in titres[:3])}). Écrire marque + modèle."))
    for marque, titres in par_marque.items():
        if len(titres) > MAX_PAR_MARQUE:
            erreurs.append(("config/marques-connues.txt", f"la marque « {marque} » cacherait {len(titres)} produits : nom trop général ?"))
    return erreurs


def main() -> int:
    erreurs, ajouts, fautifs = [], [], set()

    def erreur(fichier, message):
        erreurs.append(message)
        fautifs.add(fichier)

    anciens_textes = {c: ancien(c) for c in FICHIERS_JSON + FICHIERS_TEXTE}
    nouvelles_sources, nouvelles_marques = [], []
    for chemin in FICHIERS_JSON:
        try:
            nouveau = json.loads((RACINE / chemin).read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            erreur(chemin, f"{chemin} n'est plus un JSON valide : {exc}")
            continue
        vieux = json.loads(anciens_textes[chemin] or "{}")
        if chemin.endswith("sources.json"):
            urls_avant = {f.get("url") for f in vieux.get("flux", [])}
            for f in nouveau.get("flux", []):
                if not (f.get("nom") and str(f.get("url", "")).startswith("http")):
                    erreur(chemin, f"flux incomplet dans {chemin} : {f}")
                elif f["url"] not in urls_avant:
                    nouvelles_sources.append(f["url"])
        if chemin.endswith("reglages.json"):
            if nouveau != vieux:
                erreur(chemin, "config/reglages.json ne doit pas être modifié automatiquement")
            continue
        if chemin.endswith("mots-cles.json"):
            nouvelles_marques += [g for g in nouveau.get("grands_groupes", []) if g not in vieux.get("grands_groupes", [])]
        a, v = elements(nouveau), elements(vieux)
        if v - a:
            erreur(chemin, f"suppression ou modification interdite dans {chemin} : {sorted(v - a)[:5]}")
        ajouts += [f"{chemin} : {x}" for x in sorted(a - v)]
    nouveaux_noms = []
    for chemin in FICHIERS_TEXTE:
        n, v = lignes((RACINE / chemin).read_text(encoding="utf-8")), lignes(anciens_textes[chemin])
        if set(v) - set(n):
            erreur(chemin, f"suppression interdite dans {chemin} : {sorted(set(v) - set(n))[:5]}")
        nouveaux = [x for x in n if x not in v]
        if chemin.endswith("marques-connues.txt"):
            ajouts += [f"{chemin} : {x}" for x in nouveaux]
            nouvelles_marques += nouveaux
        else:
            nouveaux_noms += nouveaux
    # deja-vus.txt n'est pas compté : la tâche y ajoute les produits retenus chaque semaine
    if len(ajouts) > MAX_AJOUTS:
        erreur("config/sources.json", f"{len(ajouts)} ajouts aux réglages, {MAX_AJOUTS} au maximum par semaine")
        fautifs.update(["config/mots-cles.json", "config/marques-connues.txt"])
    if os.environ.get("HORS_LIGNE") != "1":
        for url in nouvelles_sources:
            if (m := tester_source(url)):
                erreur("config/sources.json", m)
    if not erreurs:
        try:
            for fichier, m in impact(anciens_textes, nouveaux_noms, nouvelles_marques):
                erreur(fichier, m)
        except Exception as exc:  # noqa: BLE001
            erreur("config/mots-cles.json", f"impossible de mesurer l'effet des ajouts : {exc}")
    print("Ajouts aux réglages :" if ajouts else "Aucun ajout aux réglages.")
    for x in ajouts:
        print("  +", x)
    for e in erreurs:
        print("ERREUR :", e)
    if os.environ.get("FICHIERS_FAUTIFS"):
        Path(os.environ["FICHIERS_FAUTIFS"]).write_text("\n".join(sorted(fautifs)), encoding="utf-8")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
