// Hebt in der Seitenleiste das Kapitel hervor, das gerade zu sehen ist. Der Text selbst steht fest in der Seite
// (erzeugt von tools/website_seiten.py aus den Markdown-Dateien), die Seite geht also auch ohne JavaScript.
(function () {
  "use strict";

  if (!("IntersectionObserver" in window)) { return; }
  var links = document.querySelectorAll(".inhalt-navi ol a");
  var beobachter = new IntersectionObserver(function (eintraege) {
    eintraege.forEach(function (e) {
      if (!e.isIntersecting) { return; }
      links.forEach(function (a) {
        a.classList.toggle("aktiv", decodeURIComponent(a.hash.slice(1)) === e.target.id);
      });
    });
  }, { rootMargin: "-10% 0px -75% 0px" });
  document.querySelectorAll(".doku h2").forEach(function (h) { beobachter.observe(h); });
})();
