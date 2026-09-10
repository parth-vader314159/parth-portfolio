/* Admin enhancements: destructive-action confirmation and upload feedback.
   Everything still works with JavaScript disabled. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    // Any form carrying data-confirm asks before it submits.
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
      });
    });

    // Uploads can take a moment on a large file — say so and block a double post.
    document.querySelectorAll("form[data-upload-form]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var btn = form.querySelector('button[type="submit"]');
        if (!btn) return;
        btn.disabled = true;
        btn.textContent = "Uploading…";
      });
    });

    // Dismiss the flash notice without leaving ?notice= in the address bar.
    if (window.history.replaceState && location.search) {
      var params = new URLSearchParams(location.search);
      if (params.has("notice") || params.has("error")) {
        params.delete("notice");
        params.delete("error");
        var rest = params.toString();
        history.replaceState({}, "", location.pathname + (rest ? "?" + rest : ""));
      }
    }
  });
})();
