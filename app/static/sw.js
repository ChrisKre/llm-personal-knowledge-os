/* Service worker: receives what is shared from Android's share menu, keeps it
   safe on the phone, and shows a page when there is no connection. */
"use strict";

importScripts("/static/outbox.js");

const CACHE = "shell-1";
const SHELL = ["/offline", "/static/style.css", "/static/outbox.js", "/static/app.js",
  "/static/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
    await self.clients.claim();
  })());
});

self.addEventListener("sync", (event) => {
  if (event.tag === "outbox") {
    event.waitUntil(Outbox.flush().then((result) => {
      if (result.state === "offline") throw new Error("still offline"); // the browser tries again
    }));
  }
});

async function receiveShare(request) {
  try {
    await Outbox.add(await request.formData());
  } catch {
    return Response.redirect("/?problem=1", 303);
  }
  try {
    await self.registration.sync?.register("outbox");
  } catch { /* not available: the page sends it */ }
  return Response.redirect("/", 303);
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.method === "POST" && url.pathname === "/share") {
    event.respondWith(receiveShare(request));
  } else if (request.method === "GET" && request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/offline")));
  } else if (request.method === "GET" && url.pathname.startsWith("/static/")) {
    event.respondWith(fetch(request).catch(() => caches.match(request)));
  }
});
