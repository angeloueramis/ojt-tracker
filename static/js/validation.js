// Client-side validation layer (HTML5 constraint API + Bootstrap feedback).
// Server-side validation in Django still runs on every request.
(function () {
  "use strict";
  document.querySelectorAll("form.needs-validation").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
        var firstBad = form.querySelector(":invalid");
        if (firstBad) firstBad.focus();
      }
      form.classList.add("was-validated");
    });
  });
})();
