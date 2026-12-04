"""Les clés de molécule sont-elles justes ? Arbitre : le code ATC (7 signes) des médicaments à une seule substance."""
import sys

import modele6 as m6

p = m6.charger_produits()[0]
q = p[(p["atc"].str.len() == 7) & ~p["substance"].str.contains(r"\|") & (p["substance"] != "")]
g = q.groupby("atc")["cle"].agg(lambda x: x.value_counts().to_dict())
mauvais = g[g.map(len) > 1]
mal = sum(sum(v.values()) - max(v.values()) for v in mauvais)
print(f"codes ATC : {len(g)} ; éclatés en plusieurs molécules : {len(mauvais)} ; médicaments mal rangés : {mal} sur {len(q)} ({mal / len(q):.1%})")
h = q.groupby("cle")["atc"].agg(lambda x: sorted({a[:5] for a in x}))
print("clés qui couvrent plus de 4 familles ATC (trop larges ?) :", {k: len(v) for k, v in h.items() if len(v) > 4})
for a, v in sorted(mauvais.items(), key=lambda t: -(sum(t[1].values()) - max(t[1].values())))[:int(sys.argv[1]) if len(sys.argv) > 1 else 40]:
    print(a, v)
