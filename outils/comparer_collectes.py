"""Compare deux bases produits.json (avant / après un changement de réglages) et écrit un résumé lisible."""
import json, sys

def charger(chemin):
    return {i["id"]: i for i in json.load(open(chemin, encoding="utf-8"))}

def visible(i):
    return not (i["exclu"] or i["grand_groupe"] or i["deja_cite"])

avant, apres, sortie = charger(sys.argv[1]), charger(sys.argv[2]), sys.argv[3]
va = {k for k, i in avant.items() if visible(i)}
vb = {k for k, i in apres.items() if visible(i)}
titres_a = {avant[k]["titre"] for k in va}
lignes = [f"# Comparaison avant / après", "",
          f"- Fiches : {len(avant)} avant, {len(apres)} après",
          f"- Visibles : {len(va)} avant, {len(vb)} après",
          f"- Écartées : {sum(i['exclu'] for i in avant.values())} avant, {sum(i['exclu'] for i in apres.values())} après", "",
          "## Visibles seulement après", ""]
for k in sorted(vb - va, key=lambda k: -apres[k].get("potentiel", 0)):
    i = apres[k]
    if i["titre"] in titres_a:
        continue
    lignes.append(f"- {i.get('potentiel')}/100 · {i['titre']} · {i['source']} · {i['lien']}")
lignes += ["", "## Visibles seulement avant", ""]
titres_b = {apres[k]["titre"] for k in vb}
for k in sorted(va - vb):
    i = avant[k]
    if i["titre"] in titres_b:
        continue
    j = next((x for x in apres.values() if x["titre"] == i["titre"]), None)
    raison = "absente" if not j else ("écartée : " + ", ".join(j.get("raisons_exclusion", []))) if j["exclu"] else ("marque connue " + j["grand_groupe"]) if j["grand_groupe"] else "déjà cité"
    lignes.append(f"- {i['titre']} ({raison}) · {i['lien']}")
lignes += ["", "## Notes qui changent de plus de 5 points", ""]
par_titre = {i["titre"]: i for i in apres.values()}
for i in avant.values():
    j = par_titre.get(i["titre"])
    if j and visible(j) and abs((j.get("potentiel") or 0) - (i.get("potentiel") or 0)) > 5:
        lignes.append(f"- {i['titre']} : {i.get('potentiel')} → {j.get('potentiel')} ({j.get('raisons', {}).get('pret', '')})")
lignes += ["", "## Écartées après, avec la raison", ""]
for j in sorted(apres.values(), key=lambda j: j["titre"]):
    if j["exclu"]:
        lignes.append(f"- {j['titre']} : {', '.join(j.get('raisons_exclusion', []))}")
open(sortie, "w", encoding="utf-8").write("\n".join(lignes) + "\n")
print("\n".join(lignes))
