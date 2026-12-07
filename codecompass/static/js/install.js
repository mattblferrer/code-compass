// Register the service worker that lets CodeCompass be installed as an app and show a page
// when it cannot be reached (R-63). Browsers allow it only over HTTPS or on the computer
// itself, so a phone opening local mode over Wi-Fi simply goes without it.
if ("serviceWorker" in navigator) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/service-worker.js").catch(function () { /* The app works without it. */ });
  });
}
