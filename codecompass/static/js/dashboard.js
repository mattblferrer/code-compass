// The dashboard shows one list at a time: Coding, Quant, or Security (app.css does the showing).
// This keeps the one chosen, in this browser, so it is still open on the next visit.
(function () {
  var KEY = "codecompass-list";
  var choices = document.querySelectorAll('.segmented input[name="list"]');

  var kept = null;
  try { kept = localStorage.getItem(KEY); } catch (e) { /* Storage may be unavailable: the first list shows. */ }
  choices.forEach(function (choice) {
    if (choice.value === kept) choice.checked = true;
    choice.addEventListener("change", function () {
      try { localStorage.setItem(KEY, choice.value); } catch (e) { /* Ignore. */ }
    });
  });
})();
