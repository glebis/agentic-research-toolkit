/* Tabs (install console, report viewer), click-to-copy commands, hero demo. */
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
  if (typeof window.IntersectionObserver === "function") {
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

  /* Demo: a replay driven by one clock. render(t) is a pure function of the
     time in the loop, so pausing just stops the clock. Without JS, or with
     reduced motion, the markup already shows the final frame. */
  (function () {
    var demo = document.getElementById("demo");
    if (!demo) return;
    var toggle = document.getElementById("demo-toggle");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
    var LOOP = 15500;
    var timed = Array.prototype.slice.call(demo.querySelectorAll("[data-at]"));
    var typed = Array.prototype.slice.call(demo.querySelectorAll("[data-type]"));
    var t = 0, last = null, raf = null;
    var userPaused = false, hovered = false, focused = false;
    var onScreen = typeof window.IntersectionObserver !== "function";

    function render(time) {
      timed.forEach(function (el) {
        el.classList.toggle("is-off", time < +el.getAttribute("data-at"));
      });
      typed.forEach(function (el) {
        var text = el.getAttribute("data-type");
        var from = +el.getAttribute("data-from"), to = +el.getAttribute("data-to");
        var n = time <= from ? 0 : time >= to ? text.length : Math.round(text.length * (time - from) / (to - from));
        var shown = text.slice(0, n);
        if (el.textContent !== shown) el.textContent = shown;
        el.classList.toggle("is-typing", time > from - 300 && time < to + 300);
      });
    }
    function showFinal() {
      timed.forEach(function (el) { el.classList.remove("is-off"); });
      typed.forEach(function (el) { el.textContent = el.getAttribute("data-type"); el.classList.remove("is-typing"); });
    }
    function running() { return !userPaused && !hovered && !focused && onScreen && !document.hidden && !(reduce && reduce.matches); }
    function frame(now) {
      if (last !== null) t = (t + Math.min(now - last, 100)) % LOOP;
      last = now;
      render(t);
      raf = window.requestAnimationFrame(frame);
    }
    function update() {
      if (running()) {
        if (raf === null) { last = null; raf = window.requestAnimationFrame(frame); }
      } else if (raf !== null) {
        window.cancelAnimationFrame(raf); raf = null;
      }
    }
    function setLabel() {
      toggle.setAttribute("aria-pressed", userPaused ? "true" : "false");
      toggle.querySelector(".demo-toggle-label").textContent = userPaused ? "Play" : "Pause";
    }

    if (reduce && reduce.matches) {
      showFinal();
      toggle.hidden = true;
    }
    if (reduce && reduce.addEventListener) {
      reduce.addEventListener("change", function () {
        if (reduce.matches) { showFinal(); toggle.hidden = true; } else { toggle.hidden = false; }
        update();
      });
    }

    toggle.addEventListener("click", function () {
      userPaused = !userPaused;
      if (userPaused) showFinal(); else { t = 0; render(t); }
      setLabel();
      update();
    });
    var stage = demo.querySelector(".demo-stage");
    stage.addEventListener("mouseenter", function () { hovered = true; update(); });
    stage.addEventListener("mouseleave", function () { hovered = false; update(); });
    demo.addEventListener("focusin", function (e) { focused = e.target !== toggle; update(); });
    demo.addEventListener("focusout", function (e) { if (!demo.contains(e.relatedTarget) || e.relatedTarget === toggle) { focused = false; update(); } });
    document.addEventListener("visibilitychange", update);
    if (typeof window.IntersectionObserver === "function") {
      new IntersectionObserver(function (entries) {
        onScreen = entries[entries.length - 1].isIntersecting;
        update();
      }, { threshold: 0.15 }).observe(demo);
    }
    setLabel();
    if (!(reduce && reduce.matches)) render(0);
    update();
  })();
})();
