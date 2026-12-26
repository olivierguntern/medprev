/* Fiabilité mesurée chaque mois sur trois années de test (resultats/qualite.json, recopié dans le site). */
fetch("qualite.json").then(r => r.json()).then(l => {
  document.getElementById("qualite").replaceChildren(...l.map(x => {
    const tr = document.createElement("tr");
    for (const v of [x.annee, Math.round(200 * x.justes), Math.max(1, Math.round(200 * x.hasard)), Math.round(100 * x.vues) + " %"]) {
      const td = document.createElement("td"); td.textContent = v; tr.append(td);
    }
    return tr;
  }));
}).catch(() => { document.getElementById("qualite").textContent = "Mesures indisponibles." });
