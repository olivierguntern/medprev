/* Tâche de fond : lit la liste du jour et la compare, sur l'appareil, aux médicaments suivis. N'envoie rien. */
importScripts("alertes.js");
const MOTS = { Rupture: "Rupture", Tension: "Tension", "Arrêt": "Arrêt de vente", Remise: "De retour", Possible: "Pénurie possible" };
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
addEventListener("install", () => skipWaiting());
addEventListener("activate", e => e.waitUntil(clients.claim()));
addEventListener("periodicsync", e => { if (e.tag === "alertes") e.waitUntil(verifier()) });
addEventListener("message", e => { if (e.data === "verifier") e.waitUntil(verifier()) });
addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil(clients.openWindow("./#alertes"));
});
