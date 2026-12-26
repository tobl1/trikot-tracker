// Service Worker der App (Tobis Trikot Tracker, TTT): zeigt Pushes an und öffnet beim Antippen den passenden Link.
// Bewusst ohne Zwischenspeicher (Cache), damit Änderungen am Dashboard sofort ankommen.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = {title: "TTT", body: e.data ? e.data.text() : ""}; }
  // Zeitpunkt merken: die App vergleicht ihn mit dem letzten Versand und merkt so, wenn Pushes hier nicht mehr ankommen
  e.waitUntil(caches.open("ttt-push").then(c => c.put("empfangen", new Response(JSON.stringify({at: Date.now()})))).catch(() => {}));
  e.waitUntil(self.registration.showNotification(d.title || "TTT", {
    body: d.body || "",
    icon: "icon-192.png",
    badge: "icon-192.png",
    data: {url: d.url || "./#eingaenge"},
  }));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || "./#eingaenge", self.registration.scope).href;
  e.waitUntil((async () => {
    // Ziel zusätzlich ablegen: das iPhone holt die schon offene App oft nur nach vorn, ohne navigate() auszuführen.
    // Die App liest das Ziel beim Sichtbarwerden selbst (Nutzer 15.10.2026: Push landete in der Übersicht)
    try {
      const c = await caches.open("ttt-push");
      await c.put("ziel", new Response(JSON.stringify({url, at: Date.now()})));
    } catch (err) {}
    const wins = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    try {   // für die Technik-Zeile in den Einstellungen
      const c = await caches.open("ttt-push");
      await c.put("zuletzt", new Response(JSON.stringify({url, at: Date.now(), fenster: wins.length})));
    } catch (err) {}
    for (const w of wins) {
      if (w.url.startsWith(self.registration.scope) && url.startsWith(self.registration.scope)) {
        w.postMessage({typ: "push-ziel", url});
        try { await w.focus(); } catch (err) {}
        try { await w.navigate(url); } catch (err) {}
        return;
      }
    }
    return self.clients.openWindow(url);
  })());
});
