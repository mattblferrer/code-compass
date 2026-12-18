// The installed app's service worker (R-63), served at /service-worker.js so it covers every page.
//
// Pages always come from the network, as before: they hold one account's data and are never
// cached (auth.py). When a page cannot be reached, the offline page shows instead. The app's
// own static files (styles, scripts, icons) come from the network too, and the last copy of
// each is kept, so the offline page has its look and a slow connection still gets them. They are
// kept by path alone: a file's address also carries a version (static_files.py), and only the
// latest copy is wanted.
// Change CACHE when the offline page or the files listed below change.
var CACHE = "codecompass-v2";
var KEEP = [
  "/offline",
  "/static/css/app.css",
  "/static/js/theme_early.js",
  "/static/favicon.svg",
  "/static/icons/icon-192.png",
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE)
      .then(function (cache) { return cache.addAll(KEEP); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (names) {
        return Promise.all(names.filter(function (name) { return name !== CACHE; })
          .map(function (name) { return caches.delete(name); }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") return;
  var url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(function () { return caches.match("/offline"); }));
    return;
  }
  if (url.pathname.indexOf("/static/") === 0) {
    event.respondWith(
      fetch(request)
        .then(function (response) {
          if (response.ok) {
            var copy = response.clone();
            caches.open(CACHE).then(function (cache) { cache.put(url.pathname, copy); });
          }
          return response;
        })
        .catch(function () { return caches.match(url.pathname); })
    );
  }
  // Anything else, such as the page parts that "Not now" swaps in, goes to the network as usual.
});
