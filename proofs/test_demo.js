// Run with node --test proofs/test_demo.js. No browser, timers or network required.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const code = fs.readFileSync(path.join(__dirname, "../site/assets/site.js"), "utf8");

function mount({ hidden = false, reduced = false, observer = true } = {}) {
  const events = () => ({
    addEventListener(name, fn) { this[name] = fn; }
  });
  const button = { ...events(), setAttribute() {}, querySelector: () => ({}) };
  const demo = { ...events(), querySelectorAll: () => [], querySelector: events };
  const document = {
    ...events(), hidden, documentElement: { classList: { add() {}, remove() {} } },
    querySelectorAll: () => [],
    getElementById: id => ({ demo, "demo-toggle": button })[id]
  };
  const motion = { ...events(), matches: reduced };
  let intersect, next = 0;
  const frames = new Set();
  const context = {
    document, matchMedia: () => motion,
    requestAnimationFrame() { frames.add(++next); return next; },
    cancelAnimationFrame(id) { frames.delete(id); }
  };
  context.window = context;
  if (observer) {
    context.IntersectionObserver = class {
      constructor(fn) { this.fn = fn; }
      observe(el) { if (el === demo) intersect = this.fn; }
    };
  }
  vm.runInNewContext(code, context);
  return {
    button, frames,
    view(...states) { intersect(states.map(isIntersecting => ({ isIntersecting }))); },
    hide(value) { document.hidden = value; document.visibilitychange(); },
    reduce(value) { motion.matches = value; motion.change(); }
  };
}

test("returning to an offscreen demo does not restart the clock", () => {
  const d = mount();
  d.view(true, false);
  assert.equal(d.frames.size, 0);
  d.hide(true);
  d.hide(false);
  assert.equal(d.frames.size, 0);
  d.view(true);
  assert.equal(d.frames.size, 1);
  d.hide(true);
  d.view(true);
  assert.equal(d.frames.size, 0);
  d.hide(false);
  assert.equal(d.frames.size, 1);
});

test("hidden startup and manual pause survive tab switches without an observer", () => {
  const d = mount({ hidden: true, observer: false });
  assert.equal(d.frames.size, 0);
  d.hide(false);
  assert.equal(d.frames.size, 1);
  d.button.click();
  d.hide(true);
  d.hide(false);
  assert.equal(d.frames.size, 0);
});

test("motion preferences can change after reduced-motion startup", () => {
  const d = mount({ reduced: true });
  assert.equal(d.frames.size, 0);
  d.reduce(false);
  d.view(true);
  assert.equal(d.frames.size, 1);
  assert.equal(d.button.hidden, false);
  d.reduce(true);
  assert.equal(d.frames.size, 0);
  assert.equal(d.button.hidden, true);
});
