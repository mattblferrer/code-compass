// Columns that stay in view while the page scrolls on wide screens (app.css).
//
// [data-sticky]: the side cards on a pattern's page and the Progress page. When one is taller
// than the window, its top moves up by the difference, so it scrolls until its end shows and
// then stays put. Without JavaScript it keeps the offset set in app.css.
//
// [data-scroll]: the dashboard's Practice next and pattern map, which each scroll on their
// own. Each sits just below the header and fills the rest of the window; app.css assumes a
// one-line header, and this fits them to the header's real height when it wraps.
(function () {
  var sticky = document.querySelectorAll("[data-sticky]");
  var scrolling = document.querySelectorAll("[data-scroll]");
  if (!(sticky.length || scrolling.length) || !window.ResizeObserver) return;
  var header = document.querySelector(".site-header");
  var wide = window.matchMedia("(min-width: 64rem)");
  var GAP = 16;

  function offset() {
    return (header ? header.offsetHeight : 0) + GAP;
  }

  function place(column) {
    column.style.top = Math.min(offset(), window.innerHeight - column.offsetHeight - GAP) + "px";
  }

  function fit(column) {
    if (!wide.matches) {
      column.style.top = column.style.maxHeight = "";
      return;
    }
    column.style.top = offset() + "px";
    column.style.maxHeight = window.innerHeight - offset() - GAP + "px";
  }

  sticky.forEach(function (column) {
    new ResizeObserver(function () { place(column); }).observe(column);
    window.addEventListener("resize", function () { place(column); });
    place(column);
  });
  scrolling.forEach(function (column) {
    if (header) new ResizeObserver(function () { fit(column); }).observe(header);
    window.addEventListener("resize", function () { fit(column); });
    fit(column);
  });
})();
