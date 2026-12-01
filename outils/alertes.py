"""Crée une « issue » GitHub pour chaque alerte : GitHub l'envoie ensuite sur ton téléphone (application GitHub)."""
import json
import os
import subprocess
import sys

chemin = sys.argv[1]
if not os.path.exists(chemin):
    sys.exit(0)
d = json.load(open(chemin, encoding="utf-8"))
site = f"https://{os.environ.get('GITHUB_REPOSITORY_OWNER', '').lower()}.github.io/radar-cuisine"


def issue(titre, corps, etiquette):
    subprocess.run(["gh", "label", "create", etiquette, "--force", "--color", "c2410c" if etiquette == "alerte" else "6b7280"], check=False, capture_output=True)
    subprocess.run(["gh", "issue", "create", "--title", titre, "--body", corps, "--label", etiquette], check=True)


for p in d.get("produits", [])[:10]:
    r = p.get("raisons") or {}
    f = p.get("fonds") or {}
    lignes = [
        f"**Note « potentiel agent » : {p['potentiel']}/100**",
        "",
        f"- Taille : {r.get('taille', '')}",
        f"- France : {r.get('france', '')}",
        f"- Boutique : {r.get('boutique', '')}",
        f"- Intérêt : {r.get('interet', '')}",
        f"- Prête à démarcher : {r.get('pret', '')}",
        "",
        f"Article : {p['lien']}",
    ]
    if p.get("financement"):
        lignes.append(f"Campagne : {p['financement'][0]}")
    if f.get("collecte"):
        lignes.append(f"Collecte : {f['collecte']} {f.get('devise', '')} ({f.get('pourcentage')} % de l'objectif)")
    lignes += ["", f"Fiche prête à démarcher : {site}/fiche.html?id={p['id']}", f"Tableau de bord : {site}/"]
    if p.get("image"):
        lignes += ["", f"![]({p['image']})"]
    issue(f"🔔 {p['titre'][:90]} ({p['potentiel']}/100)", "\n".join(lignes), "alerte")

for nom in d.get("pannes", []):
    issue(f"⚠️ Source en panne : {nom}",
          f"La source « {nom} » a échoué 3 collectes de suite. Détail dans l'onglet Sources du tableau de bord : {site}/\n\n"
          "Rien à faire si elle revient d'elle-même ; sinon, demande à Claude de la réparer ou de la remplacer.", "panne")
