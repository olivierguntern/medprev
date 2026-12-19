const $ = id => document.getElementById(id);
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x) e.textContent = x; return e };
const norme = s => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9%]+/g, " ").trim();
const pct = r => (r * 100).toLocaleString("fr-FR", { maximumFractionDigits: r < .1 ? 1 : 0 }) + " %";
/* Appli (Android, ou site installé) : elle s'ouvre sur « Vos médicaments à surveiller ». */
const APPLI = (() => {
  try {
    if (new URLSearchParams(location.search).has("appli")) sessionStorage.setItem("medprev-appli", "1");
    return !!sessionStorage.getItem("medprev-appli") || matchMedia("(display-mode: standalone)").matches;
  } catch { return false }
})();
/* Étiquette, couleur, mot court (dans une phrase), nom du filtre */
const ETATS = { Rupture: ["Rupture : introuvable ou presque", "rouge", "en rupture", "Ruptures"], Tension: ["Difficile à trouver", "ambre", "difficile à trouver", "Difficiles à trouver"],
  "Arrêt": ["Arrêt de vente", "gris", "arrêt de vente", "Arrêts de vente"], Remise: ["De nouveau disponible", "vert", "de nouveau disponible", "De retour"] };
const POSSIBLE = "Peut-être difficile à trouver";
const surN = r => "environ 1 chance sur " + Math.max(2, Math.round(1 / r)).toLocaleString("fr-FR");
let possibles = [], meds = [], liste = [], infos = {}, filtre = "", nRisque = 0;

function ligne(etat, couleur, nom, details, lien) {
  const li = el("li"), corps = el("div", "corps"), n = el("div", "nom");
  if (lien && lien.startsWith("/disponibilites")) {
    const a = el("a", "", nom); a.href = "https://ansm.sante.fr" + lien; n.append(a);
  } else n.textContent = nom;
  corps.append(n, ...details.filter(Boolean).map(d => typeof d === "string" ? el("div", "doux", d) : d));
  li.append(el("span", "etat " + couleur, etat), corps);
  return li;
}
/* Quand un médicament manque, le geste utile est d'appeler les pharmacies proches. */
function versPharmacies(s) {
  if (!/^(Rupture|Tension)/.test(s || "")) return "";
  const a = el("a", "appel", "Appeler une pharmacie près de chez moi"); a.href = "#pharmacies";
  a.onclick = e => {
    e.preventDefault(); onglet = "pharmacies"; try { history.replaceState(null, "", "#pharmacies") } catch {}
    $("q").value = ""; voir(); $("pharmacies").scrollIntoView(); $("ph-q").focus();
  };
  return a;
}
const jours = (a, b) => { const d = s => new Date(s.split("/").reverse().join("-")); return Math.round((d(b) - d(a)) / 864e5) };
function ligneListe(x) {
  const inconnu = /^(indéterminée|non prévue|non connue|inconnue)$/.test(x.rt);
  const retour = !x.rt ? "" : x.s === "Remise" ? (x.rt.startsWith("depuis") ? "D" + x.rt.slice(1) + "." : "")
    : inconnu ? "Date de retour inconnue." : "Retour prévu par le laboratoire : " + x.rt + ".";
  const lieux = [x.vi && "en pharmacie : " + x.vi, x.ho && "à l'hôpital : " + x.ho].filter(Boolean).join(" ; ");
  const retard = x.dd && x.dp ? jours(x.dd, x.dp) : 0;
  const dates = x.dd ? "Début : " + x.dd + (x.dp ? ". Publié par l'ANSM le " + x.dp + (retard > 7 ? ", " + retard + " jours plus tard" : "") : "") + "." : "";
  return ligne(...(ETATS[x.s] || [x.s, "gris"]).slice(0, 2), x.n, [x.u && "Usage : " + x.u, retour, lieux && lieux[0].toUpperCase() + lieux.slice(1) + ".",
    x.ca && "Cause : " + x.ca + ".", dates || "Mis à jour le " + x.d + ".", versPharmacies(x.s)], x.l);
}
function ligneMed(m) {
  const u = m.u && "Usage : " + m.u;
  if (m.s) return ligne(...ETATS[m.s.replace("*", "")].slice(0, 2), m.n, [u, "Déclaré à l'ANSM" + (m.s.endsWith("*") ? ", pour certaines boîtes seulement." : "."), versPharmacies(m.s)]);
  const s = possibles.find(x => x.t.includes(m.i));
  if (m.r === null && !s) return ligne("Sans prévision", "gris", m.n, [u, "Pas de calcul pour ce médicament en ce moment."]);
  const meme = liste.find(x => x.s !== "Remise" && x.c && x.c === m.c);
  // un indice d'aujourd'hui passe avant la prévision ; « aucun problème » seulement s'il n'y a vraiment rien
  const epi = m.e && infos.epi, x = m.r / infos.moyenne, [mot, c] = s ? [POSSIBLE, "ambre"] : x >= 3 ? ["Risque de manquer dans les 3 mois", "ambre"]
    : x >= 1.2 || meme || epi ? ["À surveiller", "gris"] : ["Aucun problème connu", "gris"];
  const chance = x >= 1.2 && "Calcul : " + surN(m.r) + " d'être déclaré en rupture ou difficile à trouver d'ici " + infos.fin + ".";
  return ligne(mot, c, m.n, [u, meme && "Attention, même molécule sur la liste de l'ANSM (" + ETATS[meme.s][2] + ") : " + meme.n, chance, x >= 1.2 && m.p && "Pourquoi : " + m.p,
    epi && "Épidémie en cours" + (chance ? " : le calcul ci-dessus n'en tient pas compte. L" : " : l") + "ors des hausses passées, les médicaments de ce type sont entrés sur la liste environ " + epi.x + " fois plus souvent dans les 3 mois suivants.",
    ...(s ? ["Non déclaré à l'ANSM.", ...s.r] : [])]);
}
const lignePossible = x => ligne(POSSIBLE, x.v ? "rouge" : "ambre", x.n, ["Non déclaré à l'ANSM.", x.u && "Usage : " + x.u, ...x.r]);
function remplir(ul, bouton, lignes, faire, n) {
  ul.replaceChildren(...lignes.slice(0, n).map(faire));
  bouton.hidden = lignes.length <= n;
  bouton.textContent = "Afficher les " + (lignes.length - n) + " autres";
  bouton.onclick = () => remplir(ul, bouton, lignes, faire, lignes.length);
}

/* Les listes de médicaments sont des données de santé : elles restent dans le navigateur du visiteur. */
const CLE = "ruptures-listes";
let patients = [];
function lireListes() {
  try {
    const l = JSON.parse(localStorage.getItem(CLE) || "[]");
    return Array.isArray(l) ? l.filter(p => p && typeof p.nom === "string" && Array.isArray(p.meds)) : [];
  } catch { return [] }
}
function demander(q) {
  patients = modifier(patients, q);
  suivre();
  try { localStorage.setItem(CLE, JSON.stringify(patients)); $("pa-erreur").textContent = "" }
  catch { $("pa-erreur").textContent = "Ce navigateur refuse d'enregistrer la liste. Elle disparaîtra à la fermeture de la page." }
  afficherPatients();
}
function modifier(listes, q) {
  if (q.action === "ajouter_patient") return [...listes, { id: String(Date.now()), nom: q.nom.slice(0, 60), meds: [] }];
  if (q.action === "supprimer_patient") return listes.filter(p => p.id !== q.id);
  return listes.map(p => p.id !== q.id ? p : { ...p, meds: q.action === "retirer_med" ? p.meds.filter(m => m.cis !== q.cis)
    : p.meds.some(m => m.cis === q.cis) ? p.meds : [...p.meds, { cis: q.cis, nom: q.nom }] });
}
function proposer(inp, choix, choisir) {   // médicaments proposés pendant la frappe
  inp.oninput = () => {
    const mots = norme(inp.value).split(" ").filter(Boolean);
    let r = norme(inp.value).length < 3 ? [] : trouver(mots);
    if (!r.length && norme(inp.value).length >= 5) { const c = mots.map(proche); if (c.every(Boolean)) r = trouver(c) }
    choix.replaceChildren(...r.slice().sort((a, b) => a.n.localeCompare(b.n, "fr", { numeric: true })).slice(0, 12).map(m => {
      const b = el("button", "", m.n); b.type = "button"; b.onclick = () => choisir(m); return b;
    }));
  };
}
function afficherPatients() {
  if (APPLI) { $("pa-accueil").hidden = patients.length > 0; $("pa-form").hidden = !patients.length }
  alerteAppli();
  const rang = x => { const m = meds.find(m => m.i === x.cis); return m?.s ? -1 : -(m?.r ?? 0) };   // ce qui manque d'abord
  $("pa-liste").replaceChildren(...patients.map(p => {
    const carte = el("div", "patient"), tete = el("div", "tete"), ul = el("ul"), sup = el("button", "", "Supprimer");
    sup.onclick = () => sup.dataset.sur ? demander({ action: "supprimer_patient", id: p.id })
      : (sup.dataset.sur = 1, sup.textContent = "Confirmer la suppression");
    tete.append(el("h3", "", p.nom), sup);
    for (const x of [...p.meds].sort((a, b) => rang(a) - rang(b))) {
      const m = meds.find(m => m.i === x.cis), li = m ? ligneMed(m) : ligne("Inconnu", "gris", x.nom, ["Ce médicament n'est plus dans le catalogue."]);
      const corps = li.querySelector(".corps"), b = el("button", "", "Retirer");
      if (m) liste.filter(l => l.c === m.c).forEach(l => corps.append(el("div", "doux", "Liste de l'ANSM, " + (ETATS[l.s] || [, , l.s])[2] + " : " + l.n)));
      b.onclick = () => demander({ action: "retirer_med", id: p.id, cis: x.cis });
      corps.append(b); ul.append(li);
    }
    const aj = el("div", "ajout"), lab = el("label", "", "Ajouter un médicament"), inp = el("input"), choix = el("div", "choix");
    inp.id = lab.htmlFor = "med-" + p.id; inp.autocomplete = "off"; inp.placeholder = "Doliprane 1000";
    proposer(inp, choix, m => demander({ action: "ajouter_med", id: p.id, cis: m.i, nom: m.n }));
    aj.append(lab, inp, choix);
    carte.append(tete, ...(p.meds.length ? [ul] : []), aj);
    return carte;
  }));
}
let pharmacies = null;
const ville = s => norme(s).replace(/\bsaint(e?)\b/g, "st$1");
function lignePharmacie(p) {
  const tel = p.t.length === 10 ? p.t.replace(/(..)(?=.)/g, "$1 ") : p.t;
  const li = ligne(p.km === undefined ? "Sur place" : "à " + p.km + " km", p.km === undefined ? "vert" : "gris", p.n, [p.a + ", " + p.v, p.h && "Horaires : " + p.h]);
  const corps = li.querySelector(".corps"), liens = el("div", "filtres");
  if (tel) { const a = el("a", "", tel); a.href = "tel:" + p.t; liens.append(a) }
  if (/^https?:\/\//.test(p.w)) { const a = el("a", "", "Site web"); a.href = p.w; a.target = "_blank"; a.rel = "noopener noreferrer"; liens.append(a) }
  corps.append(liens);
  return li;
}
async function chercherPharmacies() {
  const mots = ville($("ph-q").value).split(" ").filter(Boolean), court = mots.join("").length < 3;
  if (!court && !pharmacies) {
    $("ph-note").textContent = "Chargement de la liste…";
    try {
      pharmacies = await (await fetch("pharmacies.json")).json();
      for (const p of pharmacies) p.nv = " " + ville(p.v);
    } catch { pharmacies = null; $("ph-note").textContent = "La liste n'a pas pu être chargée. Rechargez la page."; return }
    return chercherPharmacies();
  }
  let r = court ? [] : pharmacies.filter(p => mots.every(m => p.nv.includes(" " + m)));
  // « Nantes » avant « Nantes-en-Ratier »
  const exact = r.filter(p => p.nv.replace(/^ \d+/, "").trim() === mots.join(" "));
  if (exact.length) r = exact;
  const g = r.filter(p => p.x), trouvees = r.length;
  if (g.length && r.length < 15) {
    const cx = g.reduce((s, p) => s + p.x, 0) / g.length, cy = g.reduce((s, p) => s + p.y, 0) / g.length, dep = r[0].v.slice(0, 2);
    const outre = v => v.startsWith("97") || v.startsWith("98"), ici = new Set(r);
    r = r.concat(pharmacies.filter(p => p.x && !ici.has(p) && (outre(dep) ? p.v.slice(0, 3) === r[0].v.slice(0, 3) : !outre(p.v)))
      .map(p => ({ ...p, km: Math.round(Math.hypot(p.x - cx, p.y - cy)) })).filter(p => p.km <= 30).sort((a, b) => a.km - b.km).slice(0, 15 - r.length));
  }
  $("ph-note").textContent = court ? "" : trouvees ? trouvees + (trouvees > 1 ? " pharmacies trouvées" : " pharmacie trouvée") + (r.length > trouvees ? ", puis les plus proches." : ".")
    : "Aucune pharmacie trouvée. Essayez le code postal, ou la ville voisine.";
  $("ph-liste").hidden = !r.length;
  remplir($("ph-liste"), $("ph-plus"), r, lignePharmacie, 15);
}
$("ph-q").addEventListener("input", chercherPharmacies);
/* Droit à l'effacement : tout ce que le site a gardé dans ce navigateur disparaît en un geste. */
async function effacerTout() {
  patients = []; reglages = { vu: {}, tout: false, notif: false };
  afficherPatients(); suivre();
  try { localStorage.removeItem(CLE); localStorage.removeItem(CLE_ALERTES) } catch {}
  try { await (await navigator.serviceWorker?.getRegistration())?.unregister() } catch {}
  try { await caches?.delete("medprev-suivi"); await caches?.delete("medprev-hors-ligne") } catch {}
  fond = false; afficherEtat();
  $("pa-efface").textContent = "Vos données ont été effacées de ce navigateur.";
}
$("pa-effacer").onclick = () => {
  const b = $("pa-effacer");
  if (!b.dataset.sur) { b.dataset.sur = 1; b.textContent = "Confirmer : tout effacer"; return }
  delete b.dataset.sur; b.textContent = "Effacer mes données"; effacerTout();
};
$("pa-form").addEventListener("submit", e => {
  e.preventDefault();
  const nom = $("pa-nom").value.trim();
  if (nom) { $("pa-nom").value = ""; demander({ action: "ajouter_patient", nom }) }
});

function trouver(mots) {
  for (const [champ, fin] of [["nn", " "], ["nt", " "], ["nt", ""]]) {
    const r = meds.filter(m => mots.every(w => (" " + m[champ] + " ").includes(" " + w + fin)));
    if (r.length) return r;
  }
  return [];
}
const paires = w => new Set([...w].slice(1).map((c, i) => w[i] + c));
function proche(mot) {
  if (mot.length < 5) return mot;
  const a = paires(mot); let best = "", score = .5;
  for (const v of vocabulaire) {
    const b = paires(v); let k = 0; for (const p of a) if (b.has(p)) k++;
    const s = 2 * k / (a.size + b.size);
    if (s > score) { score = s; best = v }
  }
  return best;
}
let vocabulaire = [];
function chercher() {
  const q = $("q").value.trim(), actif = norme(q).length >= 3;
  voir();
  if (!actif || !meds.length) return;
  // la liste officielle d'abord : elle contient aussi des médicaments sortis du catalogue
  const officiels = m => liste.filter(x => m.every(w => (" " + x.nn).includes(" " + w)));
  let mots = norme(q).split(" ").filter(Boolean), r = trouver(mots), off = officiels(mots), corrige = "";
  if (!r.length && !off.length) {
    mots = mots.map(proche);
    if (mots.every(Boolean)) { r = trouver(mots); off = officiels(mots); corrige = mots.join(" ") }
  }
  $("r-note").textContent = !r.length && !off.length
    ? "Aucun médicament trouvé pour « " + q + " ». Essayez le nom de la molécule, écrit sur la boîte sous le nom de la marque."
    : corrige ? "« " + q + " » n'existe pas, voici « " + corrige + " »." : "";
  $("r-off-titre").hidden = !off.length;
  remplir($("r-off"), $("r-off-plus"), off, ligneListe, 6);
  $("r-titre").hidden = $("r-moyenne").hidden = !r.length;
  $("r-titre").textContent = "Risque de manquer, " + infos.periode;
  $("r-moyenne").textContent = "« Risque de manquer » : au moins 3 fois plus de risque que la moyenne des médicaments. « À surveiller » : au moins 1,2 fois plus.";
  remplir($("r-liste"), $("r-plus"), r.slice().sort((a, b) => !!b.s - !!a.s || (b.r ?? 0) - (a.r ?? 0)), ligneMed, 15);
  const cles = new Set(r.map(m => m.c)), fam = new Set(r.map(m => m.f).filter(f => f.length === 4)), deja = new Set(off);
  const autour = cles.size <= 5 ? liste.filter(x => x.s !== "Remise" && !deja.has(x) && (cles.has(x.c) || fam.has(famille.get(x.c)))) : [];
  $("r-autour-titre").hidden = !autour.length;
  $("r-autour").replaceChildren(...autour.map(ligneListe));
}
let onglet = location.hash.slice(1);
function voir() {   // une rubrique à la fois ; la recherche passe devant
  const actif = norme($("q").value).length >= 3;
  const o = [["manquent", "Manquent", liste.filter(x => x.s !== "Remise").length], ["possibles", "Non déclarés", possibles.length],
    ["risque", "À risque", nRisque], ["pharmacies", "Pharmacies"], ["patients", APPLI ? "Mes médicaments" : "Patients"], ["alertes", "Alertes", new Set(nouvelles.map(a => a.k)).size]];
  const ordre = ["patients", "alertes", "manquent", "risque", "pharmacies", "possibles"];
  if (APPLI) o.sort((a, b) => ordre.indexOf(a[0]) - ordre.indexOf(b[0]));
  const choisi = o.some(x => x[0] === onglet) ? onglet : APPLI ? "patients" : "manquent";
  $("resultats").hidden = !actif;
  document.querySelectorAll("[data-o]").forEach(s => s.hidden = actif || s.dataset.o !== choisi);
  const place = document.activeElement?.dataset.k;
  $("onglets").replaceChildren(...o.map(([k, nom, n]) => {
    const b = el("button", "", nom); b.type = "button"; b.dataset.k = k; b.setAttribute("aria-pressed", !actif && k === choisi);
    if (n) b.append(el("span", "", n));
    b.onclick = () => { onglet = k; try { history.replaceState(null, "", "#" + k) } catch {} $("q").value = ""; voir() };
    return b;
  }));
  if (place) $("onglets").querySelector(`[data-k="${place}"]`)?.focus();
}
/* Alertes : on compare la liste du jour à ce que le visiteur a déjà vu, gardé dans son navigateur. */
const CLE_ALERTES = "medprev-alertes";
let nouvelles = [], reglages = { vu: {}, tout: false, notif: false };
try { reglages = { ...reglages, ...JSON.parse(localStorage.getItem(CLE_ALERTES) || "{}") } } catch {}
const garder = () => { try { localStorage.setItem(CLE_ALERTES, JSON.stringify(reglages)) } catch {} };
function suivre() {
  const suivis = [...new Set(patients.flatMap(p => p.meds.map(m => m.cis)))].map(cis => ({ cis, c: meds.find(m => m.i === cis)?.c || "" }));
  if (reglages.tout) suivis.push({ cis: "*" });
  const r = nouveautes(suivis, reglages.vu, liste, possibles);
  nouvelles = r.alertes; reglages.vu = r.vu; garder();
  // la tâche de fond ne doit pas répéter ce que la page montre déjà
  const vu = Object.fromEntries(suivis.map(m => [m.cis, situation(m, liste, possibles).map(x => x.k)]));
  if (reglages.notif && "caches" in window) caches.open("medprev-suivi").then(c => c.put("suivi", new Response(JSON.stringify({ suivis, vu })))).catch(() => {});
  afficherAlertes(suivis.length); voir();
}
function afficherAlertes(n) {
  $("al-texte").textContent = nouvelles.length ? "Changements depuis la dernière fois que vous avez tout marqué comme lu."
    : n ? "Rien de nouveau pour les médicaments suivis." : "Ajoutez un patient et ses médicaments, ou cochez « Toutes les nouvelles pénuries » ci-dessous.";
  const vues = new Set();
  $("al-liste").replaceChildren(...nouvelles.filter(a => !vues.has(a.k) && vues.add(a.k)).map(a => {
    const noms = patients.filter(p => p.meds.some(m => nouvelles.some(b => b.k === a.k && b.cis === m.cis))).map(p => p.nom);
    return ligne(...(ETATS[a.s] || [POSSIBLE, "ambre"]).slice(0, 2), a.n, [noms.length && "Concerne : " + noms.join(", "), versPharmacies(a.s)]);
  }));
  $("al-lu").hidden = !nouvelles.length;
  $("al-tout").checked = reglages.tout;
}
$("al-lu").onclick = () => { for (const a of nouvelles) reglages.vu[a.cis].push(a.k); suivre() };
$("al-tout").onchange = () => { reglages.tout = $("al-tout").checked; suivre() };
let fond = false;   // vérification possible site fermé
async function activer(demande) {
  if (!("Notification" in window) || !("serviceWorker" in navigator)) return;
  if (demande && await Notification.requestPermission() !== "granted") return afficherEtat();
  if (Notification.permission !== "granted") return;
  reglages.notif = true; suivre();
  try {
    await navigator.serviceWorker.register("sw.js");
    const sw = await navigator.serviceWorker.ready;
    if (demande) sw.showNotification("MedPrev", { body: "Les notifications sont activées.", icon: "icone-192.png" });
    await sw.periodicSync?.register("alertes", { minInterval: 12 * 3600 * 1000 });
    fond = !!sw.periodicSync;
  } catch { fond = false }   // refusé tant que le site n'est pas installé
  afficherEtat();
}
async function desactiver() {
  reglages.notif = false; garder();
  const sw = await navigator.serviceWorker.getRegistration();
  try { await sw?.periodicSync?.unregister("alertes") } catch {}   // le service reste, pour le hors connexion
  await caches.delete("medprev-suivi");
  fond = false; afficherEtat();
}
function alerteAppli() {   // dans l'appli, proposer les alertes dès le premier médicament
  const n = "Notification" in window ? Notification.permission : "denied";
  $("pa-alertes").hidden = !APPLI || n === "denied" || (reglages.notif && n === "granted") || !patients.some(p => p.meds.length);
}
function afficherEtat() {
  alerteAppli();
  const gere = "Notification" in window && "serviceWorker" in navigator, refus = gere && Notification.permission === "denied";
  const actif = gere && reglages.notif && Notification.permission === "granted";
  $("al-notif").hidden = !gere || refus;
  $("al-notif").textContent = actif ? "Désactiver les notifications" : "Activer les notifications";
  $("al-notif").onclick = () => actif ? desactiver() : activer(true);
  $("al-etat").textContent = !gere ? "Ce navigateur ne gère pas les notifications. Vos alertes s'affichent ici à chaque visite."
    : refus ? "Les notifications sont bloquées pour ce site. Autorisez-les dans les réglages du navigateur."
    : !actif ? "Sans notification, vos alertes s'affichent ici à chaque visite."
    : fond ? "Notifications activées. Le navigateur vérifie de temps en temps, même site fermé."
    : "Notifications activées tant que le site reste ouvert. Pour être prévenu site fermé : ouvrez-le dans Chrome ou Edge et installez-le avec le menu du navigateur.";
}
setInterval(() => { if (reglages.notif) navigator.serviceWorker?.controller?.postMessage("verifier") }, 6 * 3600 * 1000);
const famille = new Map();
function alertes() {
  const compte = s => liste.filter(x => x.s === s).length;
  $("filtres").replaceChildren(...[["", "Tout", liste.filter(x => x.s !== "Remise").length],
    ...Object.entries(ETATS).map(([k, v]) => [k, v[3], compte(k)])].map(([k, nom, n]) => {
      const b = el("button", "", nom + " (" + n + ")"); b.setAttribute("aria-pressed", k === filtre);
      b.onclick = () => { filtre = k; alertes() }; return b;
    }));
  remplir($("a-liste"), $("a-plus"), liste.filter(x => filtre ? x.s === filtre : x.s !== "Remise"), ligneListe, 12);
}

Promise.all(["medicaments", "liste", "infos", "possibles"].map(f => fetch(f + ".json").then(r => { if (!r.ok) throw 0; return r.json() })))
  .then(([m, l, i, po]) => {
    meds = m; possibles = po; liste = l; infos = i[0];
    const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
    const f = (infos.periode || "").match(/(\d\d)\/(\d{4})$/);
    infos.fin = f ? "fin " + MOIS[f[1] - 1] + " " + f[2] : "trois mois";
    for (const x of meds) { x.nn = norme(x.n); x.nt = norme(x.n + " " + x.m); if (x.f) famille.set(x.c, x.f) }
    for (const x of liste) x.nn = norme(x.n + " " + x.c);
    vocabulaire = [...new Set([...meds.map(x => x.nt), ...liste.map(x => x.nn)].flatMap(t => t.split(" ")).filter(w => w.length > 4 && !/\d/.test(w)))];
    $("date").textContent = "Surveillance et prévision des pénuries de médicaments en France. Dernière vérification le " + infos.releve + ". ";
    if (infos.epi) {
      const e = infos.epi, sem = new Date(e.semaine + "T12:00:00").toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
      $("epi-texte").textContent = "Grippe, Covid et autres virus respiratoires : " + e.recent + "\u00a0cas pour 100\u00a0000 habitants par semaine en moyenne sur les 4 dernières semaines, contre "
        + e.avant + " les 4 semaines d'avant (réseau Sentinelles, semaine du " + sem + "). Lors des hausses aussi rapides depuis 2021, 1\u00a0médicament respiratoire sur\u00a0" + e.n
        + " est entré sur la liste des ruptures dans les 3 mois suivants, contre 1\u00a0sur\u00a0" + e.n0 + " le reste du temps : antibiotiques courants, Tamiflu, paracétamol, ibuprofène, Ventoline, sirops contre la toux, cortisone. Ne faites pas de réserves : cela aggrave les pénuries.";
      $("epidemie").hidden = false;
    }
    if (infos.q) $("fiabilite").textContent = "Les prévisions repèrent à l'avance " + infos.q[2] + " à " + infos.q[3] + " % des entrées sur la liste de l'ANSM, selon l'année.";
    const jours = Math.floor((Date.now() - new Date(infos.lu)) / 864e5);
    const hors = !navigator.onLine;
    $("perime").hidden = jours < 2 && !hors;
    $("perime").textContent = hors ? "Hors connexion : données relevées le " + infos.releve + (jours >= 2 ? ", il y a " + jours + " jours. Vérifiez dès que possible sur le site de l'ANSM." : ".")
      : "Attention : les données n'ont pas été mises à jour depuis " + jours + " jours. Vérifiez sur le site de l'ANSM.";
    const vus = new Set(), haut = meds.filter(x => !x.s && x.r >= infos.seuil).sort((a, b) => b.r - a.r)
      .filter(x => !vus.has(x.c) && vus.add(x.c));
    $("p-note").textContent = "Prévision pour " + infos.periode + (infos.calcul ? ", calculée le " + infos.calcul : "") + " : " + haut.length + " molécules ont au moins 1 chance sur " + Math.round(1 / infos.seuil)
      + " d'être déclarées en rupture ou difficiles à trouver. Ce calcul se trompe souvent" + (infos.q ? " : sur 200 médicaments jugés à risque, " + infos.q[0] + " à " + infos.q[1]
      + " sont entrés sur la liste de l'ANSM lors de nos tests, contre 1 à 2 au hasard" : "") + ". Ne faites pas de réserves, cela aggrave les pénuries.";
    nRisque = haut.length;
    remplir($("p-liste"), $("p-plus"), haut, ligneMed, 12);
    remplir($("po-liste"), $("po-plus"), possibles, lignePossible, 12);
    alertes(); chercher();
    patients = lireListes(); afficherPatients();
    suivre(); if (reglages.notif) activer(false); afficherEtat();
  })
  .catch(() => { $("date").textContent = "Les données n'ont pas pu être chargées. Rechargez la page." });
if (APPLI) {
  $("pa-titre").textContent = "Vos médicaments à surveiller";
  $("pa-intro").textContent = "MedPrev vérifie plusieurs fois par jour s'ils manquent ou risquent de manquer. Ils restent sur cet appareil : rien n'est envoyé.";
  $("pa-form").querySelector("label").textContent = "Suivre aussi un proche";
  $("pa-form").querySelector("button").textContent = "Ajouter";
  $("pa-commencer").onclick = () => { demander({ action: "ajouter_patient", nom: "Moi" }); document.querySelector(".patient input")?.focus() };
  $("pa-notif").onclick = () => activer(true);
}
/* Hors connexion : le service de fond garde une copie des fichiers publics du site (voir sw.js). */
navigator.serviceWorker?.register("sw.js").catch(() => {});
$("q").addEventListener("input", chercher);
