/*
 * Small progressive enhancement: while a form is submitting, ignore repeat
 * submissions and show that work is in progress. Pages are server-rendered, so
 * every submission is a full page load; this only covers the gap in between.
 */
(function () {
  "use strict";

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || form.tagName !== "FORM") {
      return;
    }

    if (form.dataset.submitting === "true") {
      event.preventDefault();
      return;
    }

    form.dataset.submitting = "true";
    form.setAttribute("aria-busy", "true");

    var button = form.querySelector('button[type="submit"]');
    if (button) {
      button.dataset.label = button.textContent;
      button.textContent = "Working…";
      button.setAttribute("aria-disabled", "true");
    }
  }, true);

  // Restoring from the back/forward cache must not leave a form stuck.
  window.addEventListener("pageshow", function () {
    var forms = document.querySelectorAll("form[data-submitting]");
    Array.prototype.forEach.call(forms, function (form) {
      delete form.dataset.submitting;
      form.removeAttribute("aria-busy");

      var button = form.querySelector('button[type="submit"]');
      if (button && button.dataset.label) {
        button.textContent = button.dataset.label;
        button.removeAttribute("aria-disabled");
      }
    });
  });
})();
