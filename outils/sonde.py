"""Sonde : teste des adresses depuis GitHub et affiche le début de la réponse (outil de mise au point)."""
import os, sys, urllib.request, re
AG = "Mozilla/5.0 (compatible; RadarCuisine/1.0; veille produits personnelle)"
for url in (sys.argv[1:] or os.environ.get("URLS", "").split()):
    try:
        corps = None
        if url.startswith("POST:"):
            url, _, brut = url[5:].partition("#")
            corps = brut.encode()
        req = urllib.request.Request(url, data=corps, headers={"User-Agent": AG, "Accept": "*/*", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read(); final = r.geturl(); code = r.status
        t = b.decode("utf-8", "replace")
        print(f"\n===== {url}\n-> {code} {len(b)} octets, final={final}")
        print(re.sub(r"\s+", " ", t[:1500]))
        filtre = os.environ.get("FILTRE")
        if filtre:
            trouves = re.findall(filtre, t)
            print(f"   {len(trouves)} correspondances pour {filtre!r}")
            for x in trouves[:25] + ["..."] + trouves[-10:]:
                print("   >", x)
        for m in re.findall(r'href="([^"]*(?:projects|project)/[^"]+)"', t)[:15]:
            print("   lien:", m)
    except Exception as e:
        print(f"\n===== {url}\n-> ERREUR {e}")
