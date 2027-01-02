// Réveillé par une notification vide : il va lire le texte sur le PC, par Tailscale. S'il ne l'atteint pas, il dit seulement qu'il y a quelque chose.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("push", e => e.waitUntil((async () => {
  let nom = "{{nom}}", texte = "J'ai quelque chose pour toi. Touche pour voir.";
  try {
    const arret = new AbortController(); setTimeout(() => arret.abort(), 3000);  // Apple veut la voir tout de suite
    const r = await fetch("/avis", {signal: arret.signal, cache: "no-store"});
    if (r.ok) { const avis = await r.json(); texte = avis.texte || texte; }
  } catch { }
  await self.registration.showNotification(nom, {body: texte, icon: "/icone-180.png", badge: "/icone-180.png", tag: "loupiot", renotify: true});
})()));
self.addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil((async () => { const ouverts = await self.clients.matchAll({type: "window", includeUncontrolled: true}); return ouverts[0] ? ouverts[0].focus() : self.clients.openWindow("/"); })());
});
