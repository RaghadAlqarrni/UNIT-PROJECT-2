// Small progressive enhancements. Kept in a static file so the
// Content-Security-Policy can forbid inline scripts.
document.addEventListener("DOMContentLoaded", function () {
  // Forms with data-busy-text disable their button while submitting,
  // so a slow request cannot be sent twice.
  document.querySelectorAll("form[data-busy-text], form[data-prevent-double]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type=submit], button:not([type])");
      if (!button) return;
      window.setTimeout(function () {
        button.disabled = true;
        if (form.dataset.busyText) button.textContent = form.dataset.busyText;
      }, 0);
    });
  });

  // Sign-up: show the fields for the chosen account type.
  var userType = document.getElementById("id_user_type");
  if (userType) {
    var sections = document.querySelectorAll("[data-account-type]");
    var toggle = function () {
      sections.forEach(function (section) {
        var active = section.dataset.accountType === userType.value;
        section.hidden = !active;
        section.querySelectorAll("input, select, textarea").forEach(function (field) {
          field.disabled = !active;
        });
      });
    };
    userType.addEventListener("change", toggle);
    toggle();
  }
});
