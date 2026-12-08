// Loaded only by browsers without JavaScript module support (they ignore type="module" and run "nomodule").
(function () {
  var p = document.createElement("p");
  p.className = "legacy-note";
  p.setAttribute("role", "alert");
  p.appendChild(document.createTextNode("This browser is too old to run BriefReady. Please use a current version of Chrome, Edge, Firefox or Safari."));
  document.body.insertBefore(p, document.body.firstChild);
})();
