// The sidebar: what the reader folded and where it was scrolled stay as they are from page to page. Runs right after the
// sidebar, before anything is painted. Without it the sidebar still folds, and is at its top on each page.
(function () {
  var side = document.querySelector("nav.side");
  if (!side) return;
  var key = "docpub-side:" + location.pathname.replace(/[^/]*$/, ""), state = {};
  try { state = JSON.parse(sessionStorage.getItem(key)) || {}; } catch (e) {}
  state.folds = state.folds || {};
  var folds = Array.prototype.slice.call(side.querySelectorAll("details[data-key]"));
  var links = Array.prototype.slice.call(side.querySelectorAll("a"));
  function top(element) { return element.getBoundingClientRect().top - side.getBoundingClientRect().top; }
  function save() {
    state.scroll = side.scrollTop;
    try { sessionStorage.setItem(key, JSON.stringify(state)); } catch (e) {}
  }

  folds.forEach(function (fold) {
    var chosen = state.folds[fold.dataset.key];
    if (chosen !== undefined) fold.open = chosen;
  });
  var current = side.querySelector("[aria-current=page]");
  for (var up = current && current.parentElement; up && up !== side; up = up.parentElement) if (up.tagName === "DETAILS") up.open = true;

  side.scrollTop = state.scroll || 0;
  // The entry that was clicked is again where it was, even if something above it is folded now.
  var clicked = state.clicked && links.filter(function (a) { return a.getAttribute("href") === state.clicked.href; })[0];
  if (clicked) side.scrollTop += top(clicked) - state.clicked.top;
  // Coming from elsewhere, such as "next": the entry of this page has to be in sight.
  if (current && (top(current) < 70 || top(current) > side.clientHeight - 40)) side.scrollTop += top(current) - side.clientHeight / 3;
  delete state.clicked;
  save();

  side.addEventListener("click", function (event) {
    var link = event.target.closest("a"), summary = event.target.closest("summary");
    if (link) state.clicked = { href: link.getAttribute("href"), top: top(link) };
    else if (summary && summary.parentElement.dataset.key) state.folds[summary.parentElement.dataset.key] = !summary.parentElement.open;
    save();
    if (link) setTimeout(function () { delete state.clicked; }, 0);
  });
  window.addEventListener("pagehide", function () {
    var before = {};
    try { before = JSON.parse(sessionStorage.getItem(key)) || {}; } catch (e) {}
    if (before.clicked) return;  // saved by the click, with the place of the entry
    save();
  });
  // A link within this page, or one opened in another tab, leaves the page as it is.
  window.addEventListener("hashchange", save);
  side.addEventListener("scroll", save, { passive: true });

  function all(open) {
    folds.forEach(function (fold) { fold.open = open; state.folds[fold.dataset.key] = open; });
    if (!open) side.scrollTop = 0;
    save();
  }
  var tools = side.querySelector(".side-tools");
  if (tools && folds.length) {
    tools.hidden = false;
    tools.querySelector("[data-fold=all]").onclick = function () { all(false); };
    tools.querySelector("[data-fold=none]").onclick = function () { all(true); };
  }
  var menu = document.getElementById("menu");
  if (menu) menu.onclick = function () { menu.setAttribute("aria-expanded", String(side.classList.toggle("shown"))); };
})();
