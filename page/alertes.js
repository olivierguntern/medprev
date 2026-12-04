/* Quelles alertes donner ? Calcul commun à la page et à la tâche de fond (sw.js), fait sur l'appareil du visiteur.
   suivis : [{ cis, c }], cis = "*" pour tous les médicaments. vu : { cis: [alertes déjà connues] }. */
function situation(suivi, liste, possibles) {
  const tous = suivi.cis === "*";
  return [
    ...liste.filter(x => tous ? x.s !== "Remise" : x.c && x.c === suivi.c).map(x => ({ k: x.s + "|" + x.n, s: x.s, n: x.n })),
    ...possibles.filter(x => tous || x.t.includes(suivi.cis)).map(x => ({ k: "Possible|" + x.n, s: "Possible", n: x.n })),
  ];
}
function nouveautes(suivis, vu, liste, possibles) {
  const alertes = [], garde = {};
  for (const m of suivis) {
    const s = situation(m, liste, possibles), connu = vu[m.cis];
    // premier passage : la situation du moment sert de point de départ
    garde[m.cis] = s.map(x => x.k).filter(k => !connu || connu.includes(k));
    if (connu) alertes.push(...s.filter(x => !connu.includes(x.k)).map(x => ({ ...x, cis: m.cis })));
  }
  return { alertes, vu: garde };
}
