/* Tabs (install console, report viewer) and click-to-copy commands. */
(function () {
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  /* Tabs: roving tabindex, arrows / Home / End move and select */
  document.querySelectorAll("[role=tablist]").forEach(function (list) {
    var tabs = Array.prototype.slice.call(list.querySelectorAll("[role=tab]"));
    function select(tab, focus, initial) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var panel = document.getElementById(t.getAttribute("aria-controls"));
        if (panel) panel.hidden = !on;
        if (on && panel && !initial) {
          var frame = panel.querySelector("iframe[data-src]");
          if (frame && !frame.getAttribute("src")) frame.setAttribute("src", frame.getAttribute("data-src"));
        }
      });
      if (focus) tab.focus();
    }
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { select(tab, false); });
      tab.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
        else if (e.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (e.key === "Home") next = tabs[0];
        else if (e.key === "End") next = tabs[tabs.length - 1];
        if (next) { e.preventDefault(); select(next, true); }
      });
    });
    var current = tabs.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0] || tabs[0];
    select(current, false, true);
  });

  /* Lazy-load the report frame when it scrolls near */
  var frames = document.querySelectorAll("iframe[data-src]");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        var f = en.target;
        if (!f.closest("[hidden]") && !f.getAttribute("src")) f.setAttribute("src", f.getAttribute("data-src"));
        io.unobserve(f);
      });
    }, { rootMargin: "400px 0px" });
    frames.forEach(function (f) { io.observe(f); });
  } else {
    frames.forEach(function (f) { if (!f.closest("[hidden]")) f.setAttribute("src", f.getAttribute("data-src")); });
  }

  /* Copy: a visible status that clears itself; a fallback hint stays longer */
  var visible = document.getElementById("copy-status");
  var spoken = document.getElementById("copy-status-sr");
  var timer = null;
  function say(text, ms) {
    if (visible) visible.textContent = text;
    if (spoken) spoken.textContent = text;
    clearTimeout(timer);
    timer = setTimeout(function () {
      if (visible) visible.textContent = "";
      if (spoken) spoken.textContent = "";
    }, ms);
  }
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  document.querySelectorAll(".install-command[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy");
      function done() {
        btn.classList.add("is-copied");
        say(btn.getAttribute("data-copied") || "Copied", 2500);
        setTimeout(function () { btn.classList.remove("is-copied"); }, 2500);
      }
      function fail() {
        if (fallbackCopy(text)) { done(); return; }
        var range = document.createRange();
        range.selectNodeContents(btn.querySelector(".cmd") || btn);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        say("Selected: press Ctrl+C or Cmd+C to copy", 6000);
      }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, fail);
      } else {
        fail();
      }
    });
  });
})();
