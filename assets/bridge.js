/* The Bridge: shared page code. Each page sets <body data-page="...">. */
(function () {
  "use strict";

  // ---------- theme (runs before paint) ----------
  var saved = localStorage.getItem("bridge-theme");
  var theme = saved || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  document.documentElement.setAttribute("data-theme", theme);

  // ---------- helpers ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function fmtDate(iso, opts) {
    if (!iso) return "";
    var d = new Date(iso.length <= 10 ? iso + "T12:00:00" : iso);
    return d.toLocaleDateString("en-US", opts || { month: "short", day: "numeric", year: "numeric" });
  }
  function ago(iso) {
    if (!iso) return "";
    var mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 60) return mins <= 1 ? "just now" : mins + " minutes ago";
    var h = Math.round(mins / 60);
    if (h < 24) return h + (h === 1 ? " hour ago" : " hours ago");
    var d = Math.round(h / 24);
    return d + (d === 1 ? " day ago" : " days ago");
  }
  function authors(list) {
    if (!list || !list.length) return "";
    if (list.length <= 2) return list.join(" and ");
    return list[0] + " et al.";
  }
  function param(name) { return new URLSearchParams(location.search).get(name); }

  // Load a data file written by the pipeline (works on file:// and on GitHub Pages).
  function load(path, key) {
    return new Promise(function (resolve) {
      window.BRIDGE_DATA = window.BRIDGE_DATA || {};
      var s = document.createElement("script");
      s.src = path + "?v=" + Math.floor(Date.now() / 600000); // refresh every 10 min
      s.onload = function () { resolve(window.BRIDGE_DATA[key] || null); };
      s.onerror = function () { resolve(null); };
      document.head.appendChild(s);
    });
  }

  var GROUP_NAMES = { econ: "Economics", wp: "Working Papers", sci: "Science", math: "Math & Operations", comm: "Explainers" };
  function statusChip(group) {
    if (group === "wp") return '<span class="chip wp" title="Working papers have not yet been peer reviewed">Working paper</span>';
    if (group === "comm") return '<span class="chip">Explainer</span>';
    return '<span class="chip">Peer reviewed</span>';
  }

  // ---------- header / footer ----------
  function header(active) {
    var today = new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
    var links = [
      ["index.html", "Today", "today"],
      ["wire.html?g=econ", "Economics", "econ"],
      ["wire.html?g=wp", "Working Papers", "wp"],
      ["wire.html?g=sci", "Science", "sci"],
      ["wire.html?g=math", "Math & Operations", "math"],
      ["wire.html?g=comm", "Explainers", "comm"],
      ["wire.html", "The Wire", "wire"],
      ["archive.html", "Archive", "archive"],
      ["about.html", "About", "about"]
    ];
    var nav = links.map(function (l) {
      return '<li><a href="' + l[0] + '"' + (l[2] === active ? ' class="on"' : "") + ">" + l[1] + "</a></li>";
    }).join("");
    return '<div class="wrap"><div class="topstrip"><span>' + today + '</span><span class="right">' +
      '<span id="updated"></span><button class="icon-btn" id="theme" aria-label="Switch light/dark mode" title="Light / dark">' +
      (theme === "dark" ? "☀" : "☾") + "</button></span></div>" +
      '<div class="masthead"><a href="index.html" class="name">The Bridge</a>' +
      '<div class="tagline">New research, explained for everyone.</div></div></div>' +
      '<nav class="sections"><div class="wrap"><ul>' + nav + "</ul></div></nav>";
  }
  function footer() {
    return '<footer class="site"><div class="wrap"><span>The Bridge · New research from economics and beyond, in plain English.</span>' +
      '<span>Explainers are written by AI from each paper\'s abstract. Always check the original. <a href="about.html">How it works</a></span></div></footer>';
  }
  function frame(active) {
    $("#header").innerHTML = header(active);
    $("#footer").innerHTML = footer();
    $("#theme").addEventListener("click", function () {
      theme = theme === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", theme);
      localStorage.setItem("bridge-theme", theme);
      this.textContent = theme === "dark" ? "☀" : "☾";
    });
  }
  function setUpdated(iso) { if (iso) $("#updated").textContent = "Updated " + ago(iso); }

  // ---------- story cards ----------
  function cardHTML(c) {
    return '<a class="card" href="story.html?id=' + c.id + '">' +
      '<div class="kicker">' + esc(GROUP_NAMES[c.group] || "") + " · " + esc(c.source_short) + "</div>" +
      "<h3>" + esc(c.headline) + "</h3>" +
      (c.dek ? '<p class="dek">' + esc(c.dek) + "</p>" : '<p class="dek">' + esc(c.quick_take.slice(0, 200)) + "…</p>") +
      '<div class="byline">' + esc(authors(c.authors)) + "</div></a>";
  }

  // ================= FRONT PAGE =================
  async function pageFront() {
    frame("today");
    var front = await load("data/site/front.js", "front");
    var wire = await load("data/site/wire.js", "wire");
    if (!front) { $("#main").innerHTML = '<div class="empty">No edition yet. The first update will appear here soon.</div>'; return; }
    setUpdated(front.updated);
    var cards = front.edition.cards || [];
    var flag = cards.find(function (c) { return c.role === "flagship"; }) || cards[0];
    var rest = cards.filter(function (c) { return c !== flag; });

    var html = '<div class="front">';
    if (flag) {
      html += '<article class="flagship"><div class="kicker flag">Flagship Paper of the Day · ' + esc(fmtDate(front.edition.date, { month: "long", day: "numeric" })) + "</div>" +
        '<a href="story.html?id=' + flag.id + '"><h1>' + esc(flag.headline) + "</h1></a>" +
        (flag.dek ? '<p class="dek">' + esc(flag.dek) + "</p>" : "") +
        '<div class="row">' +
        (flag.big_number && flag.big_number.value ? '<div class="bignum"><div class="v">' + esc(flag.big_number.value) + '</div><div class="l">' + esc(flag.big_number.label) + "</div></div>" : "") +
        '<p class="quick">' + esc(flag.quick_take) + "</p></div>" +
        '<div class="byline">' + statusChip(flag.group) + " &nbsp;" + esc(flag.source_name) + " · " + esc(authors(flag.authors)) + "</div>" +
        '<a class="readmore" href="story.html?id=' + flag.id + '">' + (flag.has_story ? "Read the full story →" : "See the paper →") + "</a></article>";
    } else {
      html += '<div class="empty">Today\'s edition is being prepared.</div>';
    }

    // rail: newest on the wire
    html += '<aside class="rail"><h3>The Wire <span class="live">● LIVE</span></h3><p class="note">Every new paper from ' +
      front.sources_total + " journals and series, as it appears.</p><ol>";
    (wire ? wire.items.slice(0, 9) : []).forEach(function (w) {
      html += '<li><a href="' + (w.st ? "story.html?id=" + w.id : esc(w.u)) + '"' + (w.st ? "" : ' target="_blank" rel="noopener"') +
        '><div class="t">' + esc(w.t) + '</div></a><div class="m">' + esc(w.sn) + " · " + esc(fmtDate(w.d)) + "</div></li>";
    });
    html += '</ol><p><a class="sans" style="color:var(--accent);font-size:14px" href="wire.html">See all new papers →</a></p></aside></div>';

    if (rest.length) {
      html += '<div class="section-head"><h2>Also in today\'s edition</h2></div>' +
        '<div class="grid" id="today-grid">' + rest.map(cardHTML).join("") + "</div>";
    }
    if (front.recent && front.recent.length) {
      html += '<div class="section-head"><h2>Earlier this week</h2><a href="archive.html">Archive →</a></div><div class="grid">' +
        front.recent.slice(0, 9).map(cardHTML).join("") + "</div>";
    }
    $("#main").innerHTML = html;
  }

  // ================= STORY PAGE =================
  function glossaryWrap(text, glossary) {
    var out = esc(text);
    (glossary || []).forEach(function (g, i) {
      if (!g.term) return;
      var re = new RegExp("\\b(" + g.term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")\\b", "i");
      out = out.replace(re, '<span class="term" tabindex="0">$1<span class="tip"><b>' + esc(g.term) + "</b>: " + esc(g.definition) + "</span></span>");
    });
    return out;
  }

  async function pageStory() {
    frame("");
    var id = param("id");
    var rec = id ? await load("data/site/stories/" + id + ".js", "story") : null;
    if (!rec) { $("#main").innerHTML = '<div class="empty">Story not found. <a href="index.html">Back to today</a></div>'; return; }
    var p = rec.paper, s = rec.story, src = rec.source;
    document.title = (s ? s.headline : p.title) + " · The Bridge";
    var G = s ? s.glossary : [];
    var h = '<article class="story">';
    h += '<div class="kicker' + (rec.role === "flagship" ? " flag" : "") + '">' + (rec.role === "flagship" ? "Flagship Paper of the Day · " : "") +
      esc(GROUP_NAMES[src.group] || "") + " · " + esc(src.name) + "</div>";
    h += "<h1>" + esc(s ? s.headline : p.title) + "</h1>";
    if (s && s.dek) h += '<p class="dek">' + esc(s.dek) + "</p>";
    h += '<div class="meta"><div class="byline">' + statusChip(src.group) + " &nbsp;From “" + esc(p.title) + "” by " + esc((p.authors || []).join(", ") || "unknown authors") +
      (p.published ? " · " + esc(fmtDate(p.published)) : "") + "</div>" +
      (s ? '<div class="depth" role="group" aria-label="Reading depth"><button data-depth="quick">Quick read</button><button data-depth="full" class="on">Full story</button></div>' : "") + "</div>";

    if (!s) {
      h += '<div class="quickbox"><div class="kicker">The abstract</div><p class="abstract">' + esc(p.abstract || "No abstract available.") + "</p></div>" +
        '<p class="note">A plain-English write-up appears here once the AI writer is switched on (see About).</p>';
    } else {
      if (s.big_number && s.big_number.value) {
        h += '<div class="row" style="display:flex;gap:22px;margin-top:22px"><div class="bignum"><div class="v">' + esc(s.big_number.value) + '</div><div class="l">' + esc(s.big_number.label) + "</div></div></div>";
      }
      h += '<div class="quickbox"><div class="kicker">The quick take</div><p>' + glossaryWrap(s.quick_take, G) + "</p></div>";

      var tabs = [["found", "What they found"], ["how", "How they did it"], ["why", "Why it matters"], ["caveats", "Caveats"]];
      if (s.deep_dive && s.deep_dive.length) tabs.splice(0, 0, ["deep", "The full story"]);
      if (s.reader_questions && s.reader_questions.length) tabs.push(["qa", "Your questions"]);
      if (G && G.length) tabs.push(["terms", "Key terms"]);
      h += '<div class="storytabs" role="tablist">' + tabs.map(function (t, i) {
        return '<button role="tab" data-tab="' + t[0] + '"' + (i === 0 ? ' class="on"' : "") + ">" + t[1] + "</button>";
      }).join("") + "</div>";

      h += '<div class="panel" data-panel="deep">' + (s.deep_dive || []).map(function (para) { return "<p>" + glossaryWrap(para, G) + "</p>"; }).join("") + "</div>";
      h += '<div class="panel" data-panel="found">' + (s.findings || []).map(function (f, i) {
        return '<div class="finding"><div class="n">' + (i + 1) + '</div><div><div class="p">' + glossaryWrap(f.point, G) + '</div><div class="d full-only">' + glossaryWrap(f.detail, G) + "</div></div></div>";
      }).join("") + "</div>";
      var m = s.methodology || {};
      h += '<div class="panel" data-panel="how">' + (m.design ? '<span class="design-badge">' + esc(m.design) + "</span>" : "") +
        "<p>" + glossaryWrap(m.summary, G) + "</p>" +
        (m.steps && m.steps.length ? '<ol class="steps full-only">' + m.steps.map(function (x) { return "<li>" + glossaryWrap(x, G) + "</li>"; }).join("") + "</ol>" : "") +
        (m.data ? '<h4>The data</h4><p class="full-only">' + glossaryWrap(m.data, G) + "</p>" : "") + "</div>";
      var im = s.implications || {};
      h += '<div class="panel" data-panel="why"><div class="impl">' +
        (im.for_people ? '<div><span class="kicker">For people</span>' + glossaryWrap(im.for_people, G) + "</div>" : "") +
        (im.for_policy ? '<div><span class="kicker">For policy</span>' + glossaryWrap(im.for_policy, G) + "</div>" : "") +
        (im.for_research ? '<div class="full-only"><span class="kicker">For research</span>' + glossaryWrap(im.for_research, G) + "</div>" : "") + "</div></div>";
      h += '<div class="panel" data-panel="caveats">' + ((s.caveats || []).map(function (c) { return '<div class="caveat">' + glossaryWrap(c, G) + "</div>"; }).join("") || "<p>None noted.</p>") +
        (src.group === "wp" ? '<div class="caveat">This is a working paper: it has not yet been through peer review, and its results may change.</div>' : "") + "</div>";
      h += '<div class="panel qa" data-panel="qa">' + (s.reader_questions || []).map(function (q) {
        return "<details><summary>" + esc(q.q) + "</summary><p>" + esc(q.a) + "</p></details>";
      }).join("") + "</div>";
      h += '<div class="panel" data-panel="terms"><dl class="glossary">' + (G || []).map(function (g) {
        return "<dt>" + esc(g.term) + "</dt><dd>" + esc(g.definition) + "</dd>";
      }).join("") + "</dl></div>";
      if (s.topic_tags && s.topic_tags.length) {
        h += '<p style="margin-top:26px">' + s.topic_tags.map(function (t) { return '<span class="chip" style="margin-right:6px">' + esc(t) + "</span>"; }).join("") + "</p>";
      }
    }

    h += '<div class="source-box"><b>The original research</b><div class="btns">' +
      (p.url ? '<a class="btn solid" href="' + esc(p.url) + '" target="_blank" rel="noopener">Read the paper ↗</a>' : "") +
      '<button class="btn" id="share">Copy link</button></div>' +
      (s ? '<details><summary class="sans" style="cursor:pointer">Show the original abstract</summary><p class="abstract">' + esc(p.abstract) + "</p></details>" : "") +
      (rec.why ? '<p class="note">Why we picked it: ' + esc(rec.why) + "</p>" : "") +
      (s ? '<p class="note">This explainer was written by an AI model (' + esc(rec.model || "Claude") + ") using only the paper's title and abstract, so it can miss nuance or make mistakes. The paper itself is the authority.</p>" : "") +
      "</div></article>";
    $("#main").innerHTML = h;

    // tabs
    var panels = document.querySelectorAll(".panel");
    function show(name) {
      panels.forEach(function (pn) { pn.classList.toggle("hidden", pn.getAttribute("data-panel") !== name); });
      document.querySelectorAll(".storytabs button").forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-tab") === name); });
    }
    var first = document.querySelector(".storytabs button");
    if (first) show(first.getAttribute("data-tab"));
    document.querySelectorAll(".storytabs button").forEach(function (b) {
      b.addEventListener("click", function () { show(b.getAttribute("data-tab")); });
    });
    // reading depth
    document.querySelectorAll(".depth button").forEach(function (b) {
      b.addEventListener("click", function () {
        var quick = b.getAttribute("data-depth") === "quick";
        document.querySelectorAll(".depth button").forEach(function (x) { x.classList.toggle("on", x === b); });
        document.querySelectorAll(".full-only").forEach(function (x) { x.classList.toggle("hidden", quick); });
      });
    });
    $("#share").addEventListener("click", function () {
      var btn = this;
      navigator.clipboard.writeText(location.href).then(function () { btn.textContent = "Link copied"; });
    });
  }

  // ================= THE WIRE =================
  async function pageWire() {
    var g = param("g") || "";
    frame(g || "wire");
    var data = await load("data/site/wire.js", "wire");
    var front = await load("data/site/front.js", "front");
    if (!data) { $("#main").innerHTML = '<div class="empty">Nothing collected yet.</div>'; return; }
    setUpdated(data.updated);
    var lastVisit = localStorage.getItem("bridge-last-wire") || "";
    localStorage.setItem("bridge-last-wire", new Date().toISOString().slice(0, 10));

    var title = g ? (data.groups[g] || "The Wire") : "The Wire";
    var intro = g ? "New papers in " + title.toLowerCase() + ", newest first." : "Every new paper from every journal and series we follow, newest first.";
    var stories = [];
    if (front && g) {
      stories = (front.edition.cards || []).concat(front.recent || []).filter(function (c) { return c.group === g; });
    }
    var h = '<div class="section-head"><h2>' + esc(title) + '</h2><span class="count" id="count"></span></div><p class="muted" style="margin:0">' + intro + "</p>";
    if (stories.length) h += '<div class="grid" style="margin-top:10px">' + stories.slice(0, 6).map(cardHTML).join("") + "</div>";
    h += '<div class="wire-tools"><input type="search" id="q" placeholder="Search titles and abstracts…" aria-label="Search">' +
      '<select id="src" aria-label="Source"><option value="">All sources</option>' +
      data.sources.filter(function (s) { return !g || s.group === g; }).map(function (s) { return '<option value="' + s.id + '">' + esc(s.name) + "</option>"; }).join("") +
      "</select>" + '<label class="sans" style="font-size:14px"><input type="checkbox" id="onlynew"> New since my last visit</label>' +
      '<label class="sans" style="font-size:14px"><input type="checkbox" id="onlystory"> Has a story</label></div>' +
      (g ? "" : '<div class="tabs-filter" id="gpills"></div>') + '<div id="list"></div>';
    $("#main").innerHTML = h;

    var group = g;
    if (!g) {
      var pills = [["", "All"]].concat(Object.keys(data.groups).map(function (k) { return [k, data.groups[k]]; }));
      $("#gpills").innerHTML = pills.map(function (p) { return '<button class="pill' + (p[0] === "" ? " on" : "") + '" data-g="' + p[0] + '">' + esc(p[1]) + "</button>"; }).join("");
      $("#gpills").addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        group = b.getAttribute("data-g");
        document.querySelectorAll("#gpills .pill").forEach(function (x) { x.classList.toggle("on", x === b); });
        render();
      });
    }

    function render() {
      var q = $("#q").value.trim().toLowerCase();
      var src = $("#src").value, onlyNew = $("#onlynew").checked, onlyStory = $("#onlystory").checked;
      var items = data.items.filter(function (w) {
        if (group && w.g !== group) return false;
        if (src && w.s !== src) return false;
        if (onlyNew && lastVisit && w.f < lastVisit) return false;
        if (onlyStory && !w.st) return false;
        if (q && (w.t + " " + w.ab + " " + w.a.join(" ")).toLowerCase().indexOf(q) < 0) return false;
        return true;
      });
      $("#count").textContent = items.length + " papers";
      var out = "", day = "";
      items.slice(0, 400).forEach(function (w) {
        if (w.f !== day) { day = w.f; out += '<div class="wire-day">Added ' + esc(fmtDate(day, { weekday: "long", month: "long", day: "numeric" })) + "</div>"; }
        var isNew = lastVisit && w.f >= lastVisit;
        out += '<div class="wire-item"><div class="t" data-id="' + w.id + '">' + esc(w.t) + "</div>" +
          '<div class="m"><b>' + esc(w.sn) + "</b><span>" + esc(authors(w.a)) + "</span>" + (w.d ? "<span>" + esc(fmtDate(w.d)) + "</span>" : "") +
          (isNew ? '<span class="badge-new">NEW</span>' : "") +
          (w.st ? '<a href="story.html?id=' + w.id + '" style="color:var(--accent);font-weight:700">Read the story →</a>' : "") +
          (w.u ? '<a href="' + esc(w.u) + '" target="_blank" rel="noopener">Paper ↗</a>' : "") + "</div>" +
          '<div class="ab hidden">' + esc(w.ab || "No abstract available from this source.") + "</div></div>";
      });
      $("#list").innerHTML = out || '<div class="empty">No papers match.</div>';
    }
    $("#list").addEventListener("click", function (e) {
      var t = e.target.closest(".t"); if (!t) return;
      t.parentNode.querySelector(".ab").classList.toggle("hidden");
    });
    ["q", "src", "onlynew", "onlystory"].forEach(function (id) { $("#" + id).addEventListener("input", render); });
    render();
  }

  // ================= ARCHIVE =================
  async function pageArchive() {
    frame("archive");
    var data = await load("data/site/archive.js", "archive");
    var eds = (data && data.editions) || [];
    var h = '<div class="section-head"><h2>Archive</h2><span class="count">' + eds.length + " editions</span></div>";
    h += eds.map(function (ed) {
      var f = ed.cards[0], rest = ed.cards.slice(1);
      return '<div class="archive-day"><div class="date">' + esc(fmtDate(ed.date, { weekday: "short", month: "long", day: "numeric", year: "numeric" })) + "</div><div>" +
        '<div class="kicker flag">Flagship</div><a href="story.html?id=' + f.id + '"><h3>' + esc(f.headline) + "</h3></a>" +
        '<div class="byline">' + esc(f.source_name) + "</div>" +
        (rest.length ? "<ul>" + rest.map(function (c) { return '<li><a href="story.html?id=' + c.id + '">' + esc(c.headline) + "</a> <span class=\"muted sans\" style=\"font-size:12px\">" + esc(c.source_short) + "</span></li>"; }).join("") + "</ul>" : "") +
        "</div></div>";
    }).join("") || '<div class="empty">No editions yet.</div>';
    $("#main").innerHTML = h;
  }

  // ================= ABOUT =================
  async function pageAbout() {
    frame("about");
    var data = await load("data/site/sources.js", "sources");
    if (!data) return;
    var rows = data.sources.map(function (s) {
      var st = s.status;
      return "<tr><td>" + esc(s.name) + "</td><td>" + esc(data.groups[s.group]) + "</td><td>" +
        (st ? (st.ok ? '<span class="ok">✓</span> ' + esc(ago(st.checked)) : '<span class="bad">✗ not reachable</span>') : "–") + "</td></tr>";
    }).join("");
    $("#sources").innerHTML = '<table class="src"><thead><tr><th>Source</th><th>Section</th><th>Last checked</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  var pages = { front: pageFront, story: pageStory, wire: pageWire, archive: pageArchive, about: pageAbout };
  document.addEventListener("DOMContentLoaded", function () {
    var fn = pages[document.body.getAttribute("data-page")];
    if (fn) fn();
  });
})();
