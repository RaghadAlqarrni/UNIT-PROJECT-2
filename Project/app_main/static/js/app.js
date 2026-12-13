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
  var typeInputs = document.querySelectorAll("input[name=user_type]");
  if (typeInputs.length) {
    var sections = document.querySelectorAll("[data-account-type]");
    var toggle = function () {
      var checked = document.querySelector("input[name=user_type]:checked");
      var value = checked ? checked.value : "";
      sections.forEach(function (section) {
        var active = section.dataset.accountType === value;
        section.hidden = !active;
        section.querySelectorAll("input, select, textarea").forEach(function (field) {
          field.disabled = !active;
        });
      });
    };
    typeInputs.forEach(function (input) { input.addEventListener("change", toggle); });
    toggle();
  }
});

// Selects marked data-autosubmit submit their form when changed.
document.addEventListener("change", function (event) {
  if (event.target.matches("select[data-autosubmit]")) event.target.form.submit();
});
