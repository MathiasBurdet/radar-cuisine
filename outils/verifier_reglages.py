"""Garde-fou des améliorations automatiques du lundi.

Compare les réglages actuels (config/) avec ceux de GitHub (origin/main) et vérifie que :
- chaque fichier JSON reste lisible et garde sa forme ;
- rien n'a été supprimé (seulement des ajouts) ;
- il y a au plus 5 ajouts au total.

Utilisation : python3 outils/verifier_reglages.py   (code de sortie 0 = tout va bien)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MAX_AJOUTS = 5
FICHIERS_TEXTE = ["config/marques-connues.txt", "config/deja-vus.txt"]


def ancien(chemin: str) -> str:
    try:
        return subprocess.run(["git", "show", f"origin/main:{chemin}"], cwd=RACINE, capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return ""


def lignes(texte: str) -> list[str]:
    return [l.strip() for l in texte.splitlines() if l.strip() and not l.strip().startswith("#")]


def elements(d) -> set[str]:
    """Toutes les valeurs simples d'un JSON, repérées par leur chemin (pour voir ajouts et suppressions)."""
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

    if isinstance(d, dict) and isinstance(d.get("flux"), list):  # sources : un flux = un élément, repéré par son adresse
        for f in d["flux"]:
            out.add(f"flux = {f.get('url')}")
        d = {k: v for k, v in d.items() if k != "flux"}
    parcourir(d, "")
    return out


def main() -> int:
    erreurs, ajouts = [], []
    for chemin in ["config/sources.json", "config/mots-cles.json", "config/reglages.json"]:
        try:
            nouveau = json.loads((RACINE / chemin).read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            erreurs.append(f"{chemin} n'est plus un JSON valide : {exc}")
            continue
        vieux = json.loads(ancien(chemin) or "{}")
        if chemin.endswith("sources.json"):
            for f in nouveau.get("flux", []):
                if not (f.get("nom") and str(f.get("url", "")).startswith("http")):
                    erreurs.append(f"flux incomplet dans {chemin} : {f}")
        if chemin.endswith("reglages.json"):
            if nouveau != vieux:
                erreurs.append("config/reglages.json ne doit pas être modifié automatiquement")
            continue
        a, v = elements(nouveau), elements(vieux)
        if v - a:
            erreurs.append(f"suppression ou modification interdite dans {chemin} : {sorted(v - a)[:5]}")
        ajouts += [f"{chemin} : {x}" for x in sorted(a - v)]
    for chemin in FICHIERS_TEXTE:
        n, v = lignes((RACINE / chemin).read_text(encoding="utf-8")), lignes(ancien(chemin))
        if set(v) - set(n):
            erreurs.append(f"suppression interdite dans {chemin} : {sorted(set(v) - set(n))[:5]}")
        if chemin.endswith("marques-connues.txt"):
            ajouts += [f"{chemin} : {x}" for x in n if x not in v]
    # deja-vus.txt n'est pas compté : la tâche y ajoute les produits retenus chaque semaine
    if len(ajouts) > MAX_AJOUTS:
        erreurs.append(f"{len(ajouts)} ajouts aux réglages, {MAX_AJOUTS} au maximum par semaine")
    print("Ajouts aux réglages :" if ajouts else "Aucun ajout aux réglages.")
    for x in ajouts:
        print("  +", x)
    for e in erreurs:
        print("ERREUR :", e)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
