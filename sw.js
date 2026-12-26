/* Tâche de fond : lit la liste du jour et la compare, sur l'appareil, aux médicaments suivis. N'envoie rien. */
importScripts("alertes.js");
const MOTS = { Rupture: "En rupture", Tension: "Difficile à trouver", "Arrêt": "Arrêt de vente", Remise: "De nouveau disponible", Possible: "Peut-être difficile à trouver" };
async function verifier() {
  const cache = await caches.open("medprev-suivi"), r = await cache.match("suivi");
  if (!r) return;
  const { suivis, vu } = await r.json();
  const [liste, possibles] = await Promise.all(["liste.json", "possibles.json"].map(async f => {
    const x = await fetch(f, { cache: "no-cache" });
    if (!x.ok) throw Error(f);
    return x.json();
  }));
  const n = nouveautes(suivis, vu, liste, possibles), textes = [...new Set(n.alertes.map(a => MOTS[a.s] + " : " + a.n))];
  if (textes.length) {
    await registration.showNotification(textes.length > 1 ? textes.length + " nouvelles alertes" : "Nouvelle alerte", {
      body: textes.slice(0, 4).join("\n") + (textes.length > 4 ? "\n…" : ""), icon: "icone-192.png", badge: "icone-192.png", tag: "medprev", renotify: true,
    });
  }
  for (const a of n.alertes) n.vu[a.cis].push(a.k);
  await cache.put("suivi", new Response(JSON.stringify({ suivis, vu: n.vu })));
}
/* Hors connexion : chaque fichier du site est pris sur le réseau, et sa dernière version est gardée sur l'appareil.
   Sans réseau, on sert cette copie. Ce sont les fichiers publics du site, les mêmes pour tout le monde. */
const COPIE = "medprev-hors-ligne";
const ESSENTIEL = ["./", "app.js", "alertes.js", "style.css", "manifest.json", "icone-192.png", "polices/atkinson-hyperlegible-400.woff2",
  "polices/atkinson-hyperlegible-700.woff2", "polices/bricolage-grotesque-600.woff2", "liste.json", "medicaments.json", "infos.json",
  "possibles.json", "mode-d-emploi.html", "methode.html", "methode.js", "qualite.json", "mentions-legales.html"];
addEventListener("install", e => { skipWaiting(); e.waitUntil(caches.open(COPIE).then(c => c.addAll(ESSENTIEL)).catch(() => {})) });
addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET" || new URL(r.url).origin !== location.origin) return;
  e.respondWith(fetch(r).then(rep => {
    if (rep.status === 200 && rep.type === "basic") { const copie = rep.clone(); e.waitUntil(caches.open(COPIE).then(c => c.put(r, copie)).catch(() => {})) }
    return rep;
  }).catch(async () => (await caches.match(r, { ignoreSearch: true })) || (r.mode === "navigate" && await caches.match("./")) || Response.error()));
});
addEventListener("activate", e => e.waitUntil(clients.claim()));
addEventListener("periodicsync", e => { if (e.tag === "alertes") e.waitUntil(verifier()) });
addEventListener("message", e => { if (e.data === "verifier") e.waitUntil(verifier()) });
addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil(clients.openWindow("./#alertes"));
});
