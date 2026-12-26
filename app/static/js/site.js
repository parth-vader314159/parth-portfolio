/* Parth Sharma Photography — progressive enhancement for the v5 canvas.
 *
 * Every behaviour here has a server-rendered fallback: the filter links and
 * "Load more" are real links, the contact form is a real POST, the plates are
 * real anchors to a photo page, the tab bar is plain links, and the menu is a
 * <dialog>. The home page's opening sequence is pure decoration. With JS off the site still works; with it on, the
 * same actions happen without a reload.
 */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* A handheld. It gets the same sequence drawn more cheaply: fewer pixels, no
     shadow pass, and glass that is tinted rather than refracted. site.css drops
     its frosted panels under the same query. */
  var handheld = window.matchMedia("(hover: none) and (pointer: coarse)").matches;

  /* initStage publishes the camera here once the model is up, so the
     opening sequence can push in without owning any of the 3D. */
  var stageCtl = null;
  /* True while the phone is still on its way down the wire. */
  var stageWaiting = false;

  function on(el, evt, fn, opts) { if (el) el.addEventListener(evt, fn, opts); }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  /* Tell `fn` whenever `el` comes within `margin` px of the window, or leaves.
     IntersectionObserver where there is one; measured on scroll where there is
     not (Servo), because a page must not go dark for want of an observer. */
  function onView(el, margin, fn) {
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        fn(entries[entries.length - 1].isIntersecting);
      }, { rootMargin: margin + "px" }).observe(el);
      return;
    }
    var was = null;
    function look() {
      var r = el.getBoundingClientRect();
      var near = r.bottom > -margin && r.top < window.innerHeight + margin;
      if (near !== was) { was = near; fn(near); }
    }
    on(window, "scroll", look, { passive: true });
    on(window, "resize", look);
    on(window, "load", look);
    requestAnimationFrame(look);
  }

  /* ----------------------------------------------------------- progress --- */
  function initProgress() {
    var bar = $("#prog");
    var hero = $("#hero-copy");
    if (!bar) return;

    var ticking = false;
    function update() {
      ticking = false;
      var doc = document.documentElement;
      var max = doc.scrollHeight - doc.clientHeight;
      bar.style.transform = "scaleX(" + (max > 0 ? doc.scrollTop / max : 0).toFixed(4) + ")";
      // The hero copy drifts a little slower than the page.
      if (hero && !reduceMotion) {
        hero.style.transform = "translateY(" + Math.min(doc.scrollTop * 0.24, 160) + "px)";
      }
    }
    on(window, "scroll", function () {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(update);
    }, { passive: true });
    update();
  }

  /* ------------------------------------------------- reveal + count-up --- */
  function countUp(el, to) {
    if (reduceMotion || !to) { return; }
    var pad = el.textContent.trim().length > 1 && to < 100;
    var t0 = performance.now();
    var dur = 1100;
    function tick(now) {
      var k = Math.min((now - t0) / dur, 1);
      var eased = 1 - Math.pow(1 - k, 3);
      var v = Math.round(to * eased);
      el.textContent = pad ? String(v).padStart(2, "0") : String(v);
      if (k < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  function initReveal() {
    var targets = $$("[data-reveal],[data-reveal-wipe],[data-count]");
    if (!targets.length) return null;

    if (reduceMotion || !("IntersectionObserver" in window)) {
      targets.forEach(function (el) { el.classList.add("in"); });
      return { observe: function () {} };
    }

    var seen = 0;

    function reveal(el) {
      if (el.classList.contains("in")) return;
      if (!el.style.animationDelay) {
        el.style.animationDelay = (seen++ % 6) * 0.07 + "s";
      }
      el.classList.add("in");
      if (el.dataset.count && !el.dataset.counted) {
        el.dataset.counted = "1";
        countUp(el, parseInt(el.dataset.count, 10));
      }
      io.unobserve(el);
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) reveal(entry.target);
      });
    }, { rootMargin: "0px 0px -10% 0px", threshold: 0.05 });

    /* A jump — End, an in-page anchor, a restored scroll position — moves past
       elements without ever intersecting them, which would strand them at
       opacity 0. Sweep anything at or above the fold on every scroll. */
    var sweeping = false;
    var waiting = targets.slice();
    function sweep() {
      sweeping = false;
      if (!waiting.length) return;
      var fold = window.innerHeight * 0.95;
      // Measure them all, then change them, so no reading waits on a write.
      var due = waiting.filter(function (el) {
        return !el.classList.contains("in") && el.getBoundingClientRect().top < fold;
      });
      due.forEach(reveal);
      waiting = waiting.filter(function (el) { return !el.classList.contains("in"); });
    }
    on(window, "scroll", function () {
      if (sweeping) return;
      sweeping = true;
      requestAnimationFrame(sweep);
    }, { passive: true });

    targets.forEach(function (el) { io.observe(el); });
    sweep();

    return {
      observe: function (root) {
        $$("[data-reveal],[data-reveal-wipe]", root).forEach(function (el) {
          if (!el.classList.contains("in")) { io.observe(el); waiting.push(el); }
        });
        sweep();
      }
    };
  }

  /* -------------------------------------------------------------- menu --- */
  function initMenu() {
    var dialog = $("#menu");
    var open = $("#menu-open");
    var close = $("#menu-close");
    if (!dialog || !open) return;
    if (typeof dialog.showModal !== "function") { open.hidden = true; return; }

    on(open, "click", function () {
      dialog.showModal();
      open.setAttribute("aria-expanded", "true");
    });
    on(close, "click", function () { dialog.close(); });
    on(dialog, "close", function () {
      open.setAttribute("aria-expanded", "false");
      open.focus();
    });
    // Clicking the ground (not a link) dismisses.
    on(dialog, "click", function (e) {
      if (e.target === dialog) dialog.close();
    });
  }

  /* ---------------------------------------------------------- lightbox --- */
  function initLightbox() {
    var dialog = $("#lightbox");
    if (!dialog || typeof dialog.showModal !== "function") return null;

    var img = $("#lb-img");
    var pos = $("#lb-pos");
    var title = $("#lb-title");
    var subject = $("#lb-subject");
    var year = $("#lb-year");
    var exposure = $("#lb-exposure");
    var exposureCell = $("#lb-exposure-cell");
    var seriesEl = $("#lb-series");
    var strip = $("#lb-strip");
    var prevBtn = $("[data-lightbox-prev]");
    var nextBtn = $("[data-lightbox-next]");

    var plates = [];
    var index = 0;
    var lastFocus = null;
    var previousUrl = location.pathname + location.search;

    function collect() { plates = $$("[data-lightbox]"); stripBuilt = false; }

    var stripBuilt = false;

    /* The strip mirrors the frames on the page behind the viewer. Rebuilt
       only when that set changes, so stepping through costs nothing. */
    function buildStrip() {
      if (!strip || stripBuilt) return;
      strip.innerHTML = "";
      plates.forEach(function (el, i) {
        var thumb = el.querySelector("img");
        if (!thumb) return;
        var b = document.createElement("button");
        b.type = "button";
        b.tabIndex = -1;
        var im = document.createElement("img");
        im.src = thumb.currentSrc || thumb.src;
        im.alt = "";
        im.loading = "lazy";
        im.decoding = "async";
        b.appendChild(im);
        b.addEventListener("click", function () { index = i; render(); });
        strip.appendChild(b);
      });
      stripBuilt = true;
    }

    function markStrip() {
      if (!strip) return;
      var kids = strip.children;
      for (var i = 0; i < kids.length; i++) {
        if (i === index) kids[i].setAttribute("aria-current", "true");
        else kids[i].removeAttribute("aria-current");
      }
      var active = kids[index];
      if (active && active.scrollIntoView) {
        active.scrollIntoView({ block: "nearest", inline: "center",
                                behavior: reduceMotion ? "auto" : "smooth" });
      }
    }

    function text(el, value, fallback) {
      if (el) el.textContent = value || fallback || "";
    }

    /* Open on the picture the tile already has and sharpen it when the full
       one lands: that file runs to several megabytes, and waiting for it left
       the viewer black. The frame is sized from the photograph's own
       proportions, so nothing moves when the two change over. */
    function show(el) {
      var full = bigEnough(el);
      var thumb = el.querySelector("img");
      var ready = thumb && thumb.complete && thumb.naturalWidth;
      fit();
      img.src = ready ? thumb.currentSrc || thumb.src : full;
      if (!ready) return;
      var big = new Image();
      big.onload = function () { if (plates[index] === el) img.src = full; };
      big.src = full;
    }

    /* The full file can be several megabytes. A phone gets the smallest size
       that is still sharp on its screen, with room to look closer. */
    function bigEnough(el) {
      var full = el.getAttribute("data-full");
      var thumb = el.querySelector("img");
      if (!handheld || !thumb) return full;
      var w = parseInt(thumb.getAttribute("width"), 10) || 1;
      var h = parseInt(thumb.getAttribute("height"), 10) || 1;
      var shown = Math.min(window.innerWidth, window.innerHeight * w / h);
      var need = shown * Math.min(window.devicePixelRatio || 1, 3) * 1.25;
      var sizes = (thumb.getAttribute("srcset") || "").split(", ").map(function (part) {
        var bits = part.trim().split(" ");
        return { url: bits[0], w: parseInt(bits[1], 10) || 0 };
      }).filter(function (c) { return c.w >= need; });
      sizes.sort(function (a, b) { return a.w - b.w; });
      return sizes.length ? sizes[0].url : full;
    }

    function fit() {
      var el = plates[index], frame = img.parentElement;
      var thumb = el && el.querySelector("img");
      var w = thumb ? parseInt(thumb.getAttribute("width"), 10) : 0;
      var h = thumb ? parseInt(thumb.getAttribute("height"), 10) : 0;
      if (!w || !h || !frame.clientWidth || !frame.clientHeight) {
        img.style.width = img.style.height = "";
        return;
      }
      var k = Math.min(1, 2400 / w, frame.clientWidth / w, frame.clientHeight / h);
      img.style.width = Math.round(w * k) + "px";
      img.style.height = Math.round(h * k) + "px";
    }
    on(window, "resize", function () { if (dialog.open) fit(); });

    function render() {
      var el = plates[index];
      if (!el) return;
      img.alt = el.getAttribute("data-caption") || el.getAttribute("data-title") || "";
      // v5 counts plainly — "3 / 12", not the Modernist "03 / 12".
      text(pos, (index + 1) + " / " + plates.length);
      text(title, el.getAttribute("data-title"));
      text(subject, el.getAttribute("data-subject"), "—");
      text(year, el.getAttribute("data-year"), "—");
      text(seriesEl, el.getAttribute("data-series"), "—");
      var exp = el.getAttribute("data-exposure");
      text(exposure, exp, "—");
      // The canvas shows four facts; hide the cell when there is no reading.
      if (exposureCell) exposureCell.hidden = !exp;
      prevBtn.hidden = plates.length < 2;
      nextBtn.hidden = plates.length < 2;
      buildStrip();
      markStrip();
      if (strip) strip.hidden = plates.length < 2;
      // Last, once the strip and the facts have taken their room.
      show(el);
      // Keep the address bar honest so a copied URL lands on the photo page.
      try {
        history.replaceState({ lightbox: true }, "", el.getAttribute("href"));
      } catch (err) { /* non-fatal */ }
    }

    function openAt(el) {
      collect();
      index = plates.indexOf(el);
      if (index < 0) index = 0;
      lastFocus = document.activeElement;
      previousUrl = location.pathname + location.search;
      var from = el.getBoundingClientRect();
      var grows = !reduceMotion && typeof img.animate === "function";
      dialog.classList.toggle("lb--grow", grows);
      dialog.showModal();
      render();
      if (grows) growFrom(from, el);
    }

    /* The picture opens out of the tile that was tapped, as it does in the
       Gallery on the phone: it starts exactly over the tile, cropped the way
       the tile crops it, and uncrops as it comes up to size. */
    function growFrom(tile, el) {
      function go() {
        var to = img.getBoundingClientRect();
        if (!dialog.open || plates[index] !== el || !to.width || !to.height || !tile.width) return;
        var s = Math.max(tile.width / to.width, tile.height / to.height);
        var cropX = Math.max(0, (1 - tile.width / (to.width * s)) * 50);
        var cropY = Math.max(0, (1 - tile.height / (to.height * s)) * 50);
        var dx = tile.left + tile.width / 2 - (to.left + to.width / 2);
        var dy = tile.top + tile.height / 2 - (to.top + to.height / 2);
        dialog.classList.add("lb--growing");
        var grow = img.animate([
          { transform: "translate(" + dx + "px," + dy + "px) scale(" + s + ")",
            clipPath: "inset(" + cropY + "% " + cropX + "% round " + 12 / s + "px)" },
          { transform: "none", clipPath: "inset(0% 0% round 0px)" }
        ], { duration: 380, easing: "cubic-bezier(.2, .85, .25, 1)" });
        grow.onfinish = grow.oncancel = function () { dialog.classList.remove("lb--growing"); };
      }
      if (img.complete && img.naturalWidth) go();
      else img.addEventListener("load", go, { once: true });
    }

    function step(delta) {
      if (!plates.length) return;
      index = (index + delta + plates.length) % plates.length;
      render();
    }

    on(document, "click", function (e) {
      var el = e.target.closest ? e.target.closest("[data-lightbox]") : null;
      if (!el) return;
      // Let modified clicks open the photo page in a new tab as usual.
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
      e.preventDefault();
      openAt(el);
    });

    on(prevBtn, "click", function () { step(-1); });
    on(nextBtn, "click", function () { step(1); });
    $$("[data-lightbox-close]").forEach(function (b) {
      on(b, "click", function () { dialog.close(); });
    });

    on(dialog, "keydown", function (e) {
      if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
      if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
    });

    /* ── swipe ──────────────────────────────────────────────────────────
       The prev/next buttons are two small targets in a corner. On a phone
       the gesture everyone reaches for is a swipe, and a photo viewer that
       ignores one does not feel spare, it feels broken.

       The frame tracks the finger rather than waiting for the gesture to
       finish, which is the difference between moving a photo and asking for
       the next one. Release decides: past a fifth of the width it steps,
       and so does a short fast flick, because intent is obvious from speed
       long before it is obvious from distance. Anything less settles back.
       Dragging down dismisses, as it does in the Gallery this is dressed
       as, and the backdrop thins on the way so it reads as putting the
       photo back rather than sliding it off somewhere. */
    var stage = dialog.querySelector(".lb-stage");
    if (stage && img) {
      var SLOP = 10, TAKE = 0.2, FLICK = 0.45, MIN_FLICK = 36, OUT = 190;
      var sw = null;

      function at(dx, dy, fade) {
        img.style.transform = "translate3d(" + dx + "px," + dy + "px,0)";
        if (fade != null) img.style.opacity = String(fade);
      }
      function home(animate) {
        stage.classList.toggle("lb-settle", !!animate);
        img.style.transform = "";
        img.style.opacity = "";
        dialog.style.removeProperty("--lb-veil");
      }

      /* Throw the current frame out, swap it, bring the next one in from
         the far side. The two frames in sequence are what sells the step as
         one movement instead of a cut. */
      /* `width` is passed rather than read from `sw`: the gesture is cleared
         the moment the finger lifts, and this function outlives it by the
         length of the throw. Reaching back into it here threw inside the
         timeout, which swallowed the rest of the animation and left the
         incoming frame parked off-screen at zero opacity — a swipe that
         stepped the title and lost the photograph. */
      function commit(dir, width) {
        if (reduceMotion) { step(dir); home(false); return; }
        stage.classList.add("lb-settle");
        at(-dir * width * 0.6, 0, 0);
        setTimeout(function () {
          step(dir);
          stage.classList.remove("lb-settle");
          at(dir * width * 0.34, 0, 0);
          requestAnimationFrame(function () {
            requestAnimationFrame(function () { home(true); });
          });
        }, OUT);
      }

      on(stage, "pointerdown", function (e) {
        /* Touch and pen only. A mouse already has the buttons, the arrow
           keys and the filmstrip, and a click-drag on a photo is how you
           save it — taking that over would cost more than it adds. */
        if (e.pointerType === "mouse") return;
        sw = {
          axis: null, x0: e.clientX, y0: e.clientY,
          t0: Date.now(), w: stage.clientWidth || 1
        };
        stage.classList.remove("lb-settle");
        try { stage.setPointerCapture(e.pointerId); } catch (err) { /* non-fatal */ }
      });

      on(stage, "pointermove", function (e) {
        if (!sw) return;
        var dx = e.clientX - sw.x0, dy = e.clientY - sw.y0;

        if (sw.axis === null) {
          if (Math.abs(dx) < SLOP && Math.abs(dy) < SLOP) return;
          sw.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
        }

        if (sw.axis === "x") {
          /* Resist at the edges of a single-photo set so the gesture
             admits there is nowhere to go. */
          at(plates.length < 2 ? dx * 0.25 : dx, 0, null);
        } else if (dy > 0) {
          at(dx * 0.3, dy, Math.max(0.25, 1 - dy / (sw.w * 0.9)));
          dialog.style.setProperty("--lb-veil", String(Math.max(0, 1 - dy / 420)));
        }
      });

      function finish(e) {
        if (!sw) return;
        var dx = e.clientX - sw.x0, dy = e.clientY - sw.y0;
        var axis = sw.axis, ms = Math.max(1, Date.now() - sw.t0);
        var taken = sw.w * TAKE;

        /* A flick is fast *and* goes somewhere. Speed alone promoted a
           twitch during a tap into a step, because a few pixels over a few
           milliseconds is, strictly, quick. */
        var flicked = Math.abs(dx) > MIN_FLICK && Math.abs(dx) / ms > FLICK;

        if (axis === "x" && plates.length > 1 && (Math.abs(dx) > taken || flicked)) {
          commit(dx < 0 ? 1 : -1, sw.w);
        } else if (axis === "y" &&
                   (dy > sw.w * 0.3 || (dy > MIN_FLICK && dy / ms > FLICK))) {
          home(true);
          dialog.close();
        } else {
          home(true);
        }
        sw = null;
      }
      on(stage, "pointerup", finish);
      on(stage, "pointercancel", function () { if (sw) { home(true); sw = null; } });

      /* A fresh photo must not inherit the last one's offset. */
      on(dialog, "close", function () { home(false); });
    }

    on(dialog, "click", function (e) {
      if (e.target === dialog || e.target.classList.contains("lb-stage")) dialog.close();
    });

    on(dialog, "close", function () {
      try { history.replaceState({}, "", previousUrl); } catch (err) { /* non-fatal */ }
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    });

    return { collect: collect };
  }

  /* ----------------------------------------------------------- archive --- */
  function initArchive(lightbox, reveal) {
    var grid = $("#archive-grid");
    if (!grid) return;

    var countEl = $("#archive-count");
    var loadedEl = $("#archive-loaded");
    var loadMore = $("#load-more");
    var filterBar = $("#filter-bar");

    function setBusy(busy) {
      grid.classList.toggle("is-busy", busy);
      grid.setAttribute("aria-busy", String(busy));
    }

    function esc(value) {
      return String(value == null ? "" : value)
        .replace(/&/g, "&amp;").replace(/"/g, "&quot;")
        .replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    /* Mirrors the `tile` macro in _macros.html. Keep the two in step: the
       first page is server-rendered and every page after this is not. */
    function tileMarkup(photo) {
      var caption = photo.caption || photo.title;
      var wide = photo.height ? Math.max(1, photo.width / photo.height) : 1;
      return (
        '<a class="u-thumb" href="/photo/' + esc(photo.slug) + '"' +
        ' data-lightbox data-slug="' + esc(photo.slug) + '"' +
        ' data-full="' + esc(photo.full) + '"' +
        ' data-title="' + esc(photo.title) + '"' +
        ' data-caption="' + esc(photo.caption || "") + '"' +
        ' data-subject="' + esc(photo.subject || "") + '"' +
        ' data-year="' + esc(photo.year || "") + '"' +
        ' data-exposure="' + esc(photo.exposure || "") + '"' +
        ' data-series="' + esc(photo.series_title || "") + '"' +
        ' style="background:' + esc(photo.placeholder_color) + '"' +
        ' aria-label="Open ' + esc(photo.title) + '">' +
        '<img src="' + esc(photo.src) + '" srcset="' + esc(photo.srcset) + '"' +
        ' sizes="(max-width:560px) ' + Math.round(33 * wide) + "vw, " + Math.round(190 * wide) + 'px"' +
        ' width="' + photo.width + '" height="' + photo.height + '"' +
        ' alt="' + esc(caption) + '" loading="lazy" decoding="async"></a>'
      );
    }

    /* What the page is showing. The address carries the same three choices, so
       a link, a reload and the Back button all land on the same pictures. */
    var STATIC = document.body.getAttribute("data-static") === "1";
    var FIRST = 13, MORE = 12, DEFAULT_SORT = "album";
    var state = {
      category: grid.getAttribute("data-category") || "",
      sort: grid.getAttribute("data-sort") || DEFAULT_SORT,
      all: grid.getAttribute("data-show") === "all"
    };

    function fromAddress() {
      var params = new URLSearchParams(location.search);
      return {
        category: params.get("category") || "",
        sort: params.get("sort") || DEFAULT_SORT,
        all: params.get("show") === "all"
      };
    }

    /* `change` is laid over the choices in force. Mirrors archive_link(). */
    function address(change) {
      var want = Object.assign({}, state, change);
      var params = new URLSearchParams();
      if (want.category) params.set("category", want.category);
      if (want.sort !== DEFAULT_SORT) params.set("sort", want.sort);
      if (want.all) params.set("show", "all");
      if (want.offset) params.set("offset", String(want.offset));
      var query = params.toString();
      return "/archive" + (query ? "?" + query : "");
    }

    function getJson(url) {
      return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      });
    }

    /* A null limit means everything from `offset` on. */
    function serverPage(offset, limit) {
      var params = new URLSearchParams({ sort: state.sort, offset: String(offset) });
      if (state.category) params.set("category", state.category);
      if (limit === null) params.set("show", "all");
      else params.set("limit", String(limit));
      return getJson("/api/photos?" + params.toString());
    }

    /* Published as files, there is no API to page through. The whole
       category ships as one document and the slicing happens here, which
       keeps every caller below working on the same page object the server
       used to return. A portfolio's worth of metadata is a few tens of
       kilobytes, so it is fetched once and kept. The orders are worked out
       when the files are written, so only the server knows how to sort. */
    var documents = {};
    function once(url) {
      if (!documents[url]) {
        documents[url] = getJson(url);
        documents[url].catch(function () { delete documents[url]; });
      }
      return documents[url];
    }

    function staticPage(offset, limit) {
      var sort = state.sort;
      return Promise.all([
        once("/data/photos-" + (state.category || "all") + ".json"),
        sort === DEFAULT_SORT ? null : once("/data/orders.json")
      ]).then(function (got) {
        var all = got[0].items;
        if (got[1] && got[1][sort]) {
          var place = {};
          got[1][sort].forEach(function (id, i) { place[id] = i; });
          all = all.slice().sort(function (a, b) { return place[a.id] - place[b.id]; });
        }
        var items = all.slice(offset, limit === null ? undefined : offset + limit);
        return {
          items: items,
          total: all.length,
          offset: offset,
          has_more: offset + items.length < all.length
        };
      });
    }

    function renderEmpty(category) {
      grid.innerHTML =
        '<div class="u-card" style="grid-column:1/-1;padding:clamp(22px,3vw,32px)">' +
        '<h2 style="font:600 clamp(19px,2.3vw,24px)/1.14 var(--font-body);letter-spacing:-.018em;margin:0">Nothing here yet</h2>' +
        '<p style="font:400 14.5px/1.68 var(--font-body);color:var(--u-dim);margin:10px 0 20px;max-width:52ch">No ' +
        (category ? esc(category) + " " : "") +
        "pictures are published.</p>" +
        (category ? '<a class="u-fill" href="/archive" style="display:inline-block">Show everything</a>' : "") +
        "</div>";
    }

    var showAll = $("#show-all");
    var showRest = $("#show-rest");
    var sortMenu = $("#sort-menu");
    var sortLabel = $("#sort-label");

    /* Every control reads off the choices in force, whichever way they changed. */
    function paint() {
      $$("[data-filter]", filterBar || document).forEach(function (c) {
        var value = c.getAttribute("data-filter");
        value = value === "all" ? "" : value;
        c.href = address({ category: value });
        if (value === state.category) c.setAttribute("aria-current", "true");
        else c.removeAttribute("aria-current");
      });
      $$("[data-sort]", sortMenu || document).forEach(function (c) {
        if (c === grid) return;
        var value = c.getAttribute("data-sort");
        c.href = address({ sort: value });
        if (value === state.sort) {
          c.setAttribute("aria-current", "true");
          if (sortLabel) sortLabel.textContent = c.textContent.trim();
        } else c.removeAttribute("aria-current");
      });
      if (showAll) {
        showAll.textContent = state.all ? "Show fewer" : "Show all";
        showAll.href = address({ all: !state.all });
        if (state.all) showAll.setAttribute("aria-current", "true");
        else showAll.removeAttribute("aria-current");
      }
      if (showRest) showRest.href = address({ all: true });
    }

    function afterRender(page) {
      var shown = $$(".u-thumb", grid).length;
      var chip = filterBar && $('[data-filter][aria-current]', filterBar);
      if (countEl) {
        countEl.textContent = "Showing " + shown + " of " + page.total +
          (state.category && chip ? " in " + chip.textContent.trim() : "");
      }
      if (loadedEl) loadedEl.textContent = shown + " loaded";
      if (loadMore) {
        loadMore.hidden = !page.has_more;
        loadMore.setAttribute("data-next-offset", String(shown));
        loadMore.href = address({ offset: shown });
      }
      if (showRest) {
        showRest.hidden = !page.has_more;
        showRest.textContent = "Show all " + page.total;
      }
      if (showAll) showAll.hidden = !state.all && !page.has_more;
      if (lightbox) lightbox.collect();
      if (reveal) reveal.observe(grid);
    }

    /* Fresh pictures arrive one after another rather than all at once. Only
       the first few: no screen shows more, and each one moving costs. */
    function arrive(from) {
      $$(".u-thumb", grid).slice(from, from + 40).forEach(function (el, i) {
        el.style.setProperty("--i", String(Math.min(i, 12)));
        el.classList.add("u-arrive");
      });
    }

    /* Two quick taps can be answered out of order; only the last one counts. */
    var latest = 0;

    function load(offset) {
      var mine = ++latest;
      var limit = state.all ? null : (offset ? MORE : FIRST);
      setBusy(true);
      return (STATIC ? staticPage : serverPage)(offset, limit)
        .then(function (page) {
          if (mine !== latest) return;
          var markup = page.items.map(tileMarkup).join("");
          if (offset) grid.insertAdjacentHTML("beforeend", markup);
          else if (page.items.length) grid.innerHTML = markup;
          else renderEmpty(state.category);
          arrive(offset);
          afterRender(page);
        })
        .catch(function () {
          // Fall back to a full navigation rather than leaving a dead grid.
          if (mine === latest) window.location.href = address();
        })
        .finally(function () { if (mine === latest) setBusy(false); });
    }

    /* Change a choice: the address, the controls and the pictures follow. */
    function choose(change, offset) {
      Object.assign(state, change);
      try { history.pushState({}, "", address()); } catch (err) { /* non-fatal */ }
      paint();
      return load(offset || 0);
    }

    function take(el, handler) {
      if (!el) return;
      on(el, "click", function (e) {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return;
        handler(e);
      });
    }

    take(filterBar, function (e) {
      var chip = e.target.closest("[data-filter]");
      if (!chip) return;
      e.preventDefault();
      var value = chip.getAttribute("data-filter");
      choose({ category: value === "all" ? "" : value });
    });

    take(sortMenu, function (e) {
      var item = e.target.closest("[data-sort]");
      if (!item) return;
      e.preventDefault();
      sortMenu.open = false;
      $("summary", sortMenu).focus({ preventScroll: true });
      if (item.getAttribute("data-sort") !== state.sort) choose({ sort: item.getAttribute("data-sort") });
    });
    if (sortMenu) {
      on(document, "click", function (e) {
        if (!sortMenu.contains(e.target)) sortMenu.open = false;
      });
      on(document, "keydown", function (e) {
        if (e.key !== "Escape" || !sortMenu.open) return;
        sortMenu.open = false;
        $("summary", sortMenu).focus({ preventScroll: true });
      });
    }

    /* The pictures already here stay put; the rest are added after them. */
    function showEverything(e) {
      e.preventDefault();
      choose({ all: true }, $$(".u-thumb", grid).length);
    }
    take(showRest, showEverything);
    take(showAll, function (e) {
      if (!state.all) return showEverything(e);
      e.preventDefault();
      choose({ all: false });
    });

    take(loadMore, function (e) {
      e.preventDefault();
      loadMore.textContent = "Loading…";
      load(parseInt(loadMore.getAttribute("data-next-offset"), 10) || 0).finally(function () {
        loadMore.textContent = "Load more";
      });
    });

    on(window, "popstate", function () {
      if (location.pathname.replace(/\/$/, "") !== "/archive") return;
      state = fromAddress();
      paint();
      load(0);
    });

    /* A published file is the same whatever the address asks for. */
    if (STATIC && /[?&](category|sort|show)=/.test(location.search)) {
      state = fromAddress();
      paint();
      load(0);
    }
  }

  /* -------------------------------------------------------- shoot type --- */
  function initShootType() {
    var group = $("#shoot-type");
    var hidden = $("#shoot-type-value");
    if (!group || !hidden) return;
    var options = $$("[data-value]", group);

    function select(btn) {
      options.forEach(function (o) {
        var isOn = o === btn;
        o.setAttribute("aria-checked", String(isOn));
        /* aria-checked carries the semantics; .u-chip paints the selected
           chip off aria-current, so both have to move together. */
        if (isOn) o.setAttribute("aria-current", "true");
        else o.removeAttribute("aria-current");
        o.tabIndex = isOn ? 0 : -1;
      });
      hidden.value = btn.getAttribute("data-value");
    }

    on(group, "click", function (e) {
      var btn = e.target.closest("[data-value]");
      if (btn) select(btn);
    });

    // Arrow-key roving focus, as a radiogroup should behave.
    on(group, "keydown", function (e) {
      var i = options.indexOf(document.activeElement);
      if (i < 0) return;
      var next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = options[(i + 1) % options.length];
      if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = options[(i - 1 + options.length) % options.length];
      if (!next) return;
      e.preventDefault();
      select(next);
      next.focus();
    });
  }

  /* -------------------------------------------------------------- form --- */
  function initInquiryForm() {
    var form = $("#inquiry-form");
    if (!form) return;
    var submit = $("#submit-btn");
    var formError = $("#form-error");

    var RULES = {
      name: function (v) {
        if (!v.trim()) return "Please enter your name.";
        if (v.trim().length < 2) return "That name looks too short.";
        return null;
      },
      email: function (v) {
        if (!v.trim()) return "Please enter your email.";
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim())) return "That email address doesn't look right.";
        return null;
      },
      brief: function (v) {
        if (!v.trim()) return "Tell me a little about the shoot.";
        if (v.trim().length < 10) return "A few more words would help.";
        return null;
      }
    };

    /* The confirmation, as a pop-up. A browser without <dialog> gets the same
       words above the form. */
    function thank(message) {
      var pop = $("#sent-pop");
      if (pop && typeof pop.showModal === "function") {
        $("#sent-text").textContent = message;
        pop.showModal();
        return;
      }
      var note = document.createElement("p");
      note.className = "u-note u-note--ok";
      note.setAttribute("role", "status");
      note.textContent = "Message sent. " + message;
      form.prepend(note);
      note.scrollIntoView({ block: "center" });
    }
    on($("#sent-close"), "click", function () { $("#sent-pop").close(); });
    on($("#sent-pop"), "click", function (e) { if (e.target === this) this.close(); });

    function showError(field, message) {
      var input = form.elements[field];
      var err = $("#" + field + "-err");
      if (!input || !err) return;
      if (message) {
        input.setAttribute("aria-invalid", "true");
        input.setAttribute("aria-describedby", field + "-err");
        err.textContent = message;
        err.hidden = false;
      } else {
        input.removeAttribute("aria-invalid");
        err.textContent = "";
        err.hidden = true;
      }
    }

    function validate() {
      var firstBad = null;
      Object.keys(RULES).forEach(function (field) {
        var input = form.elements[field];
        var message = RULES[field](input ? input.value : "");
        showError(field, message);
        if (message && !firstBad) firstBad = input;
      });
      return firstBad;
    }

    Object.keys(RULES).forEach(function (field) {
      var input = form.elements[field];
      if (!input) return;
      on(input, "blur", function () { showError(field, RULES[field](input.value)); });
      on(input, "input", function () {
        if (input.getAttribute("aria-invalid") === "true") showError(field, RULES[field](input.value));
      });
    });

    on(form, "submit", function (e) {
      var firstBad = validate();
      if (firstBad) {
        e.preventDefault();
        firstBad.focus();
        return;
      }
      if (!window.fetch) return; // let the plain POST happen

      /* Published as files, nothing is listening to receive a brief. Rather
         than drop it, hand the whole thing to the visitor's mail client with
         the fields already filled in — they press send, and it arrives as an
         ordinary email. The form validates first, exactly as before, so what
         gets handed over is complete. */
      if (document.body.getAttribute("data-static") === "1") {
        e.preventDefault();
        var to = form.getAttribute("action").replace(/^mailto:/, "");
        var body =
          "Name: " + form.elements.name.value + "\n" +
          "Email: " + form.elements.email.value + "\n" +
          "Shoot type: " + form.elements.shoot_type.value + "\n\n" +
          form.elements.brief.value + "\n";
        window.location.href =
          "mailto:" + to +
          "?subject=" + encodeURIComponent("Shoot enquiry — " + form.elements.name.value) +
          "&body=" + encodeURIComponent(body);

        var sent = document.createElement("p");
        sent.className = "u-note u-note--ok";
        sent.setAttribute("role", "status");
        sent.innerHTML = "<b>Your mail app should be opening.</b> Press send there and it reaches me directly.";
        form.prepend(sent);
        sent.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
        return;
      }

      e.preventDefault();
      submit.disabled = true;
      submit.textContent = "Sending…";
      if (formError) formError.hidden = true;

      fetch("/api/inquiries", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          name: form.elements.name.value,
          email: form.elements.email.value,
          shoot_type: form.elements.shoot_type.value,
          brief: form.elements.brief.value,
          website: form.elements.website ? form.elements.website.value : ""
        })
      })
        .then(function (r) { return r.json().then(function (body) { return { ok: r.ok, status: r.status, body: body }; }); })
        .then(function (res) {
          if (res.ok) {
            var email = form.elements.email.value.trim();
            form.reset();
            // reset() does not reach the chips, which are buttons.
            var first = $("#shoot-type [data-value]");
            if (first) first.click();
            thank(res.body.confirmed
              ? "A confirmation is on its way to " + email + ". I'll reply within two days."
              : "It's with me now. I'll reply to " + email + " within two days.");
            return;
          }
          if (res.status === 429) {
            throw new Error("You've sent a few already — try again in a minute.");
          }
          var detail = res.body && res.body.detail;
          if (Array.isArray(detail)) {
            detail.forEach(function (d) {
              var field = d.loc && d.loc[d.loc.length - 1];
              if (RULES[field]) showError(field, d.msg);
            });
            throw new Error("Please check the highlighted fields.");
          }
          throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again, or email me directly.");
        })
        .catch(function (err) {
          if (formError) {
            formError.textContent = err.message || "Something went wrong.";
            formError.hidden = false;
          }
        })
        .finally(function () {
          submit.disabled = false;
          submit.textContent = "Send the brief";
        });
    });
  }

  /* ------------------------------------------------------------- stage --- */
  /* The phone everything is shot on, draggable. Entirely optional: if WebGL
     or the module fails, the hint says so and the rest of the page is fine. */
  function initStage() {
    var canvas = $("#stage");
    if (!canvas) return;
    var hint = $("#stage-hint");

    function fail(message) {
      stageWaiting = false;
      canvas.style.display = "none";
      if (hint) hint.textContent = message;
    }

    // Don't spend a GL context on someone who asked for less motion.
    if (reduceMotion) { fail("Static view — motion reduced"); return; }
    // Nor on a phone that has no screen to show (see canOpen).
    if (!canOpen) { fail("Scroll to the albums"); return; }

    /* Nor about 1.7MB on someone who has said they are paying for every
       byte, or whose connection would spend half a minute on it. The page
       below is the real site and stands on its own, so the honest move is
       to say the view is static rather than to hold the whole thing up for
       a phone that is being turned decoratively. Chromium-only, and absent
       elsewhere, which reads as "no stated objection" — the default. */
    var link = navigator.connection;
    if (link && (link.saveData || /^slow-2g$|^2g$/.test(link.effectiveType || ""))) {
      fail("Static view — saving data");
      return;
    }

    /* Nor on a phone with next to no memory: a tab that is killed for using
       too much shows nothing at all. The screens still play, flat. */
    if (handheld && navigator.deviceMemory && navigator.deviceMemory <= 2) {
      fail("Scroll to unlock it");
      return;
    }

    stageWaiting = true;
    var asked = false;
    onView(canvas, 200, function (near) {
      if (!near || asked) return;
      asked = true;
      start();
    });

    function start() {
      var modelUrl = canvas.getAttribute("data-model");

      import(canvas.getAttribute("data-three"))
        .then(function (three) { build(three, three.GLTFLoader, modelUrl); })
        .catch(function (err) {
          console.error("stage: module load failed", err);
          fail("Static view — 3D unavailable");
        });
    }

    function build(THREE, GLTFLoader, modelUrl) {
      var host = canvas.parentElement;
      var renderer;
      try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
      } catch (err) {
        console.error("stage: no WebGL", err);
        fail("Static view — 3D unavailable");
        return;
      }
      /* Drawn to a budget of pixels rather than a flat 2x. A large Retina
         window at 2x is ten million of them, every frame, and that is what
         the scrolling was waiting for. The interface on the glass is DOM, so
         it stays at full sharpness whatever this is set to. */
      var BUDGET = handheld ? 9e5 : 3.2e6, quality = 1;
      function density(w, h) {
        return Math.max(0.75, Math.min(window.devicePixelRatio || 1, 2,
          Math.sqrt(BUDGET / Math.max(w * h, 1))) * quality);
      }
      renderer.shadowMap.enabled = !handheld;
      renderer.shadowMap.type = THREE.PCFShadowMap;

      var scene = new THREE.Scene();
      var cam = new THREE.PerspectiveCamera(34, 1, 0.05, 20);
      cam.position.set(0.3, 0.21, 0.38);
      cam.lookAt(0, 0.073, 0);

      var body = new THREE.Group();
      body.name = "phone";
      scene.add(body);

      var shadowPlane = new THREE.Mesh(
        new THREE.PlaneGeometry(1.2, 1.2),
        new THREE.ShadowMaterial({ opacity: 0.42 })
      );
      shadowPlane.rotation.x = -Math.PI / 2;
      shadowPlane.position.y = 0.0005;
      shadowPlane.receiveShadow = true;
      if (!handheld) scene.add(shadowPlane);

      scene.add(new THREE.HemisphereLight(0x9aa7b3, 0x111110, 0.9));
      var key = new THREE.DirectionalLight(0xffffff, 2.5);
      key.position.set(0.3, 0.45, 0.34);
      key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      key.shadow.camera.near = 0.05;
      key.shadow.camera.far = 2;
      key.shadow.camera.left = -0.2;
      key.shadow.camera.right = 0.2;
      key.shadow.camera.top = 0.2;
      key.shadow.camera.bottom = -0.2;
      scene.add(key);
      var rim = new THREE.DirectionalLight(0x8f99bd, 1.5);
      rim.position.set(-0.4, 0.22, -0.3);
      scene.add(rim);
      var fill = new THREE.DirectionalLight(0xffffff, 0.5);
      fill.position.set(-0.15, 0.1, 0.4);
      scene.add(fill);

      /* Replaced the moment the model is up by a spin read off the glass
         itself; until then anything will do. */
      var spin = 3.4, tilt = 0.04, vel = 0, dragging = false, lastX = 0, lastY = 0;
      /* The zoom act squares the phone up, rolls it flat on a landscape
         window, and dollies the camera to the glass. */
      var camHome = new THREE.Vector3(0.3, 0.21, 0.38);
      var faceAngle = null, zoomT = 0, zoomLand = false, spinAtZoom = null;
      /* The glass itself, so the DOM screen can be laid exactly over it:
         the mesh, which axis of it runs which way, the box the display
         actually occupies on the front of the phone, and which of the
         slab's two faces is the lit one. */
      var glass = null, glassAx = null;
      var glassMid = null, glassHalf = null, glassSide = 1, glassFace = 0;
      /* The whole body, so the zoom can stop where the phone fills the frame
         rather than at a distance that happens to look right on one window.
         pivotY is its middle: every rotation turns about that point, so the
         phone stays in the centre of the shot when it rolls onto its side
         instead of swinging off it. */
      var bodySize = null, pivotY = 0.073;
      var pivot = new THREE.Vector3(0, pivotY, 0);
      var swing = new THREE.Vector3();
      /* Where the camera is pointed, which is not quite at the phone while it
         is still sharing the frame with the hero. */
      var aim = new THREE.Vector3(0, pivotY, 0);
      function placeBody(bob) {
        swing.copy(pivot).applyEuler(body.rotation);
        body.position.set(pivot.x - swing.x, pivot.y - swing.y + bob, pivot.z - swing.z);
      }
      /* How close the camera has to be for the phone to fill the frame in the
         orientation it is being held, with a little air around it. */
      function dollyDist() {
        var sx = bodySize ? bodySize.x : 0.068;
        var sy = bodySize ? bodySize.y : 0.146;
        var needW = (zoomLand ? sy : sx) / 0.92;
        var needH = (zoomLand ? sx : sy) / 0.92;
        var k = 2 * Math.tan((cam.fov * Math.PI / 180) / 2);
        var a = cam.aspect || 1;
        return Math.max(needH / k, needW / (k * a), 0.09);
      }

      new GLTFLoader().load(modelUrl, function (gltf) {
        /* The file ships two phone instances side by side; keep the larger, or
           the bounding box (and so the scale and spin axis) spans the pair. */
        var instances = gltf.scene.children.slice();
        var one = instances.length > 1
          ? instances.reduce(function (a, b) {
              var sa = new THREE.Box3().setFromObject(a).getSize(new THREE.Vector3()).length();
              var sb = new THREE.Box3().setFromObject(b).getSize(new THREE.Vector3()).length();
              return sb > sa ? b : a;
            })
          : instances[0];
        if (!one) { fail("Static view — 3D unavailable"); return; }
        one.position.set(0, 0, 0);
        one.rotation.set(0, 0, 0);

        var model = new THREE.Group();
        model.add(one);

        // Centre on the origin, stand it on the ground, scale to 146mm tall.
        var size = new THREE.Box3().setFromObject(model).getSize(new THREE.Vector3());
        model.scale.setScalar(0.146 / Math.max(size.y, 1e-6));
        var box = new THREE.Box3().setFromObject(model);
        var centre = box.getCenter(new THREE.Vector3());
        model.position.sub(new THREE.Vector3(centre.x, box.min.y, centre.z));
        /* Taken here, before the model joins the turning group, so it is the
           phone's own size and not the size of its shadow on the frame. */
        bodySize = box.getSize(new THREE.Vector3());
        pivotY = bodySize.y / 2;
        pivot.set(0, pivotY, 0);

        model.traverse(function (o) {
          if (!o.isMesh) return;
          o.castShadow = true;
          o.receiveShadow = true;
          if (o.material && "envMapIntensity" in o.material) o.material.envMapIntensity = 0.9;
          /* Refracting glass has the whole scene drawn a second time, every
             frame, to have something to refract. Tinted glass does not. */
          if (handheld && /^glass screen$/i.test((o.material && o.material.name) || "")) {
            /* The pane over the display. The interface is laid over it anyway,
               and all that showed of it was a bright line down one edge. */
            o.visible = false;
          } else if (handheld && o.material && o.material.transmission > 0) {
            o.material = o.material.clone();
            o.material.opacity = 1 - 0.85 * o.material.transmission;
            o.material.transmission = 0;
            o.material.transparent = true;
            o.material.depthWrite = false;
          }
        });
        body.add(model);
        stageWaiting = false;

        var camAz = Math.atan2(cam.position.x, cam.position.z);

        /* The .glb names its materials; "Screen" is the lit face. Its local
           box is constant, so take it once and push it through the world
           matrix each frame rather than re-walking the geometry. */
        model.traverse(function (o) {
          if (glass || !o.isMesh || !o.material) return;
          if (/^screen$/i.test(o.material.name || "")) glass = o;
        });
        if (glass) {
          glass.geometry.computeBoundingBox();
          glass.updateWorldMatrix(true, false);
          var gb = glass.geometry.boundingBox;
          var gMid = gb.getCenter(new THREE.Vector3());
          var gExt = gb.getSize(new THREE.Vector3());
          var ge = [gExt.x, gExt.y, gExt.z], gm = [gMid.x, gMid.y, gMid.z];

          /* A screen is a slab: its thinnest axis is the one through the
             glass, and the other two are the picture. Which is which is the
             model's business and never changes, so settle it here. */
          var kk = ge[0] < ge[1] ? (ge[0] < ge[2] ? 0 : 2) : (ge[1] < ge[2] ? 1 : 2);
          var a0 = kk === 0 ? 1 : 0;
          var a1 = kk === 2 ? 1 : 2;
          var lng = ge[a0] >= ge[a1] ? a0 : a1;
          glassAx = { k: kk, lng: lng, sht: lng === a0 ? a1 : a0 };

          /* Where the display sits. The screen panel in the file is the
             display, and measured in the glass's own frame it is exact —
             unlike a box fitted round the whole model, which hidden
             geometry inflates past the phone you can actually see. What
             the panel leaves between itself and the body is the bezel, and
             on this model that comes out at 3.2% of the body's width all
             the way round, which is an S26's to within a hair.

             The panel is a shade squarer than 19.5:9, so trim it to shape:
             keep its length, let the short side give. The 0.5% that comes
             off is far thinner than the bezel it sits inside. */
          var toGlass = new THREE.Matrix4().copy(glass.matrixWorld).invert();
          var phone = new THREE.Box3().setFromObject(model).applyMatrix4(toGlass);
          var pCtr = phone.getCenter(new THREE.Vector3());
          var pc = [pCtr.x, pCtr.y, pCtr.z];

          var sAx = glassAx.sht, lAx = glassAx.lng;
          var dispL = ge[lAx], dispS = dispL * 9 / 19.5;
          if (dispS > ge[sAx]) { dispS = ge[sAx]; dispL = dispS * 19.5 / 9; }

          glassMid = gm.slice();
          glassHalf = [ge[0] / 2, ge[1] / 2, ge[2] / 2];
          glassHalf[sAx] = dispS / 2;
          glassHalf[lAx] = dispL / 2;

          /* The file's own screen is lit, and it is not the shape of the one
             we draw: ours is trimmed to 19.5:9, so a sliver of the panel is
             left showing along the long edges. Putting the light out was not
             enough. At roughness 0.14 the panel still took a hard specular
             off the key light, and that highlight ran the length of the
             sliver as a white line above the status bar — the bar that keeps
             coming back.

             So the panel stops being glossy altogether and the reflection
             moves to where it belongs: on top of the interface, in CSS, over
             the whole display rather than around its edge (see --glare and
             .scr-glass). The body and the bezel keep their own materials and
             their own gloss, which is what actually reads as a phone; a
             display is the one part of it that should not be throwing a
             highlight out from under the picture it is showing. */
          var gmt = glass.material;
          if (gmt) {
            gmt = glass.material = gmt.clone();
            if (gmt.color) gmt.color.setHex(0x04040a);
            if (gmt.emissive) gmt.emissive.setHex(0x000000);
            if ("emissiveIntensity" in gmt) gmt.emissiveIntensity = 0;
            gmt.map = null;
            if ("emissiveMap" in gmt) gmt.emissiveMap = null;
            if ("roughness" in gmt) gmt.roughness = 1;
            if ("metalness" in gmt) gmt.metalness = 0;
            gmt.needsUpdate = true;
          }

          /* Which of the slab's two faces is the lit one: the one on the far
             side of the phone from its middle. Settled here rather than
             picked per frame by whichever face happens to be nearer the
             camera — that is what used to let the lock screen show through
             the back of the phone. */
          glassSide = gm[kk] >= pc[kk] ? 1 : -1;
          glassFace = gm[kk] + glassSide * ge[kk] / 2;

          /* Where the turn has to end, read off the glass rather than off the
             camera island: the island is on the BACK of the phone, so aiming
             that at the viewer is aiming the back at them. Take the display's
             own normal into the body's frame and solve for the spin that puts
             it down the camera's line at the end of the dolly — which is dead
             ahead, not where the camera started. */
          body.updateWorldMatrix(true, true);
          var nrm = new THREE.Vector3();
          nrm.setComponent(kk, glassSide);
          nrm.transformDirection(glass.matrixWorld);
          nrm.transformDirection(new THREE.Matrix4().copy(body.matrixWorld).invert());
          faceAngle = -Math.atan2(nrm.x, nrm.z);
          /* And where it starts: square to the camera's opening position, then
             turned off it enough to read as an object rather than a picture. */
          spin = camAz + faceAngle + 0.62;
        }
      }, undefined, function (err) {
        console.error("stage: model load failed", err);
        fail("Static view — model unavailable");
      });

      /* True once the picture on the canvas is the one it would draw again. */
      var settled = false;
      function resize() {
        var w = host.clientWidth || 600;
        var h = host.clientHeight || 420;
        renderer.setPixelRatio(density(w, h));
        renderer.setSize(w, h, false);
        cam.aspect = w / h;
        cam.updateProjectionMatrix();
        settled = false;   // resizing clears the canvas
      }
      resize();
      if ("ResizeObserver" in window) new ResizeObserver(resize).observe(host);
      else on(window, "resize", resize);

      /* A finger has to be read before it is obeyed. `touch-action: pan-y`
         lets the browser scroll the page on a vertical swipe, but it only
         decides that once the gesture has committed, and until then the
         moves arrive here too. Turning the phone on the way past would make
         a scroll feel like a fight, so on touch the first few pixels decide:
         mostly sideways turns the model, mostly up turns it loose and lets
         the page move. A mouse keeps both axes — it is not trying to
         scroll, and tilt is worth having where it costs nothing. */
      var SLOP = 8;
      var axis = null, originX = 0, originY = 0, coarse = false;

      on(canvas, "pointerdown", function (e) {
        dragging = true;
        document.documentElement.classList.add("is-turning");
        coarse = e.pointerType !== "mouse";
        axis = coarse ? null : "x";
        originX = lastX = e.clientX;
        originY = lastY = e.clientY;
        try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* non-fatal */ }
        if (hint) hint.textContent = "Release to let it drift";
      });

      on(canvas, "pointermove", function (e) {
        if (!dragging) return;

        if (axis === null) {
          var dx = Math.abs(e.clientX - originX);
          var dy = Math.abs(e.clientY - originY);
          if (dx < SLOP && dy < SLOP) { lastX = e.clientX; lastY = e.clientY; return; }
          axis = dx > dy ? "x" : "y";
          if (axis === "y") { release(); return; }  // the page's gesture, not ours
        }

        vel = (e.clientX - lastX) * 0.009;
        spin += vel;
        if (!coarse) {
          tilt = Math.max(-0.5, Math.min(0.5, tilt + (e.clientY - lastY) * 0.005));
        }
        lastX = e.clientX;
        lastY = e.clientY;
      });
      function release() {
        dragging = false;
        document.documentElement.classList.remove("is-turning");
        if (hint) hint.textContent = "Drag to turn it";
      }
      on(canvas, "pointerup", release);
      on(canvas, "pointercancel", release);

      var t = 0;
      var running = true;
      var slow = 0, frames = 0;
      function ease(v) {
        v = v < 0 ? 0 : v > 1 ? 1 : v;
        return v < 0.5 ? 2 * v * v : 1 - Math.pow(2 - 2 * v, 2) / 2;
      }

      /* One frame, called by the opening sequence just before it lays the
         interface on the glass. They used to run on two timers, so the
         interface was always placed against where the phone had been a frame
         earlier, and slid about on it whenever the page moved. */
      function frame(dt) {
        if (!running || !canvas.isConnected) return;
        /* Closed in on the glass nothing here moves any more. */
        var still = zoomT >= 1 && faceAngle !== null;
        if (still && settled) return;
        settled = still;

        /* A machine that cannot hold the rate gets fewer pixels, once or
           twice, rather than a stutter. */
        if (dt > 0 && dt < 0.2) {
          frames++;
          if (dt > 0.024) slow++;
          if (frames >= 45) {
            if (slow > 20 && quality > 0.5) { quality *= 0.75; resize(); settled = false; }
            frames = slow = 0;
          }
        }
        // Sixtieths of a second gone by, so 120Hz does not run at double speed.
        var beat = Math.min(dt, 0.05) * 60;
        t += 0.016 * beat;
        /* Which way up the phone is being held is the window's business, not
           the scroll's: a landscape window is a phone on its side, and it is
           on its side from the first frame. Rolling it partway through the
           zoom instead would turn the interface on the glass with it, so this
           is settled once and the sequence only ever moves the camera. The
           roll is about the Z axis, which leaves the screen's normal alone —
           the phone turns within its own plane, and still comes round to face
           us on the Y spin below. */
        var roll = zoomLand ? Math.PI / 2 : 0;
        aim.set(zoomLand ? -0.045 : 0, pivotY - (zoomLand ? 0.020 : 0), 0);
        if (zoomT > 0) {
          /* Turn the screen to the viewer by the shortest way round, then
             close the distance. */
          if (spinAtZoom === null) spinAtZoom = spin;
          /* Two movements with a beat between them: the phone turns square-on
             and stops, and only then does the camera close the distance. The
             headline has cleared (HERO_GONE) before either starts. */
          var turn = ease((zoomT - 0.18) / 0.3);
          var dolly = ease((zoomT - 0.56) / 0.44);
          var target = faceAngle === null ? spinAtZoom : faceAngle;
          var delta = target - spinAtZoom;
          delta = Math.atan2(Math.sin(delta), Math.cos(delta));
          body.rotation.y = spinAtZoom + delta * turn;
          body.rotation.x = tilt * 0.5 * (1 - turn);
          body.rotation.z = roll;
          placeBody(Math.sin(t * 0.8) * 0.002 * (1 - turn));
          /* The push stops where the phone fills the frame, rather than
             carrying on through the glass: the display keeps its own shape to
             the end, so the phone it belongs to is still there around it. */
          var near = dollyDist();
          cam.position.set(
            camHome.x * (1 - dolly),
            camHome.y + (pivotY - camHome.y) * dolly,
            camHome.z + (near - camHome.z) * dolly
          );
          /* Held flat the phone is wide enough to run into the hero, so on a
             landscape window it sits up and to the right of it to begin with
             and slides back to the middle of the frame as the camera closes. */
          cam.lookAt(aim.x * (1 - dolly), pivotY + (aim.y - pivotY) * (1 - dolly), 0);
        } else {
          spinAtZoom = null;
          if (!dragging) {
            vel *= Math.pow(0.94, beat);
            spin += (vel + 0.0032) * beat;
          }
          body.rotation.y = spin;
          body.rotation.x = tilt * 0.5;
          body.rotation.z = roll;
          placeBody(Math.sin(t * 0.8) * 0.002);
          cam.position.copy(camHome);
          cam.lookAt(aim.x, aim.y, 0);
        }
        renderer.render(scene, cam);
      }

      stageCtl = {
        frame: frame,
        zoom: function (t, landscape) { zoomT = t; zoomLand = !!landscape; },

        /* The four corners of the glass as the renderer puts them on screen
           this frame, in CSS pixels, in reading order: top-left, top-right,
           bottom-right, bottom-left. That is a quadrilateral, not a box — the
           caller maps the DOM display onto it with a perspective matrix, so
           the interface leans and foreshortens with the phone instead of
           sitting over it as a flat rectangle.

           Also `facing`, the cosine of the angle between the glass and the
           eye: 1 square-on, 0 edge-on, negative when the screen is round the
           back. That is what decides whether the display can be seen at all,
           and how hard the glass catches the light.

           `ratio` is the display's own width/height in the orientation it is
           being held, which is what the DOM box is sized to. Null until the
           model is up, so the caller can fall back. */
        glassQuad: function (landscape) {
          if (!glass || !glassAx) return null;
          glass.updateWorldMatrix(true, false);
          var cw = canvas.clientWidth, ch = canvas.clientHeight;
          if (!(cw > 0 && ch > 0)) return null;

          var k = glassAx.k;
          /* Held upright the long axis runs up the display; on its side it
             runs across it. */
          var vAx = landscape ? glassAx.sht : glassAx.lng;
          var hAx = landscape ? glassAx.lng : glassAx.sht;

          var v = new THREE.Vector3();
          function corner(sh, sv) {
            var c = [0, 0, 0];
            c[k] = glassFace;
            c[hAx] = glassMid[hAx] + sh * glassHalf[hAx];
            c[vAx] = glassMid[vAx] + sv * glassHalf[vAx];
            v.set(c[0], c[1], c[2]).applyMatrix4(glass.matrixWorld).project(cam);
            return [(v.x * 0.5 + 0.5) * cw, (-v.y * 0.5 + 0.5) * ch];
          }
          var pp = corner(1, 1), pm = corner(1, -1);
          var mp = corner(-1, 1), mm = corner(-1, -1);

          /* Which way round the axes came out is the model's business, so
             read it off the projection: the display's right is whichever side
             lands further right on screen, its top whichever lands higher.
             Because this is settled per frame, the roll onto the side carries
             the interface round with it and stays glued throughout. */
          var hs = (pp[0] + pm[0]) >= (mp[0] + mm[0]) ? 1 : -1;
          var vs = (pp[1] + mp[1]) <= (pm[1] + mm[1]) ? 1 : -1;
          function at(h, w2) {
            var a = h * hs, b = w2 * vs;
            return a > 0 ? (b > 0 ? pp : pm) : (b > 0 ? mp : mm);
          }

          /* The lit face's own outward normal, which goes negative the moment
             the phone turns its back on us. */
          var mid = new THREE.Vector3();
          mid.setComponent(k, glassFace);
          mid.setComponent(hAx, glassMid[hAx]);
          mid.setComponent(vAx, glassMid[vAx]);
          mid.applyMatrix4(glass.matrixWorld);
          var n = new THREE.Vector3();
          n.setComponent(k, glassSide);
          n.transformDirection(glass.matrixWorld).normalize();
          var eye = new THREE.Vector3().copy(cam.position).sub(mid).normalize();

          return {
            tl: at(-1, 1), tr: at(1, 1), br: at(1, -1), bl: at(-1, -1),
            facing: n.dot(eye),
            ratio: glassHalf[hAx] / Math.max(glassHalf[vAx], 1e-9)
          };
        }
      };

      // Don't burn a GPU on a canvas nobody can see.
      onView(canvas, 0, function (seen) { running = seen; });
      on(document, "visibilitychange", function () {
        if (!document.hidden) running = true;
      });
    }
  }

  /* --------------------------------------------------------- device ----- */
  /* The phone's clock and battery are the two parts of the recreation that
     can be true, so they are read from the visitor's own device rather than
     drawn. Everything else on those screens is a picture of a phone. */
  function initDevice() {
    var DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

    var secs = $("#d-secs");
    var times = $$(".d-time");
    var date = $("#d-date");
    var lockDate = $("#d-lock-date");
    /* The lock clock is split so its colon can be drawn rather than typed. */
    var lockH = $("#d-clock-h"), lockM = $("#d-clock-m");
    if (!secs && !times.length && !lockH) return;

    function two(n) { return n < 10 ? "0" + n : String(n); }

    function tick() {
      var d = new Date();
      var hh = two(d.getHours()), mm = two(d.getMinutes()), ss = two(d.getSeconds());
      if (secs) secs.textContent = hh + ":" + mm + ":" + ss;
      for (var t = 0; t < times.length; t++) times[t].textContent = hh + ":" + mm;
      if (date) date.textContent = DAYS[d.getDay()] + ", " + d.getDate() + " " + MONTHS[d.getMonth()];
      if (lockDate) lockDate.textContent = DAYS[d.getDay()] + ", " + MONTHS[d.getMonth()] + " " + d.getDate();

      if (lockH) lockH.textContent = hh;
      if (lockM) lockM.textContent = mm;
    }
    tick();
    setInterval(tick, 1000);

    /* The band is the phone's own, not the visitor's: the device in the
       screenshots is on 5G, and a browser's effectiveType reports the speed
       of whatever link it happens to be on, which would relabel the phone
       3G on a slow connection. The clock and the battery are the two things
       read from the visitor's device; this is part of the picture. */

    /* Battery Status is Chromium-only. Where it is missing, drop the pill
       rather than show a number the device never reported. */
    var pills = $$(".d-batt");
    function noBattery() { pills.forEach(function (el) { el.hidden = true; }); }
    if (!navigator.getBattery) { noBattery(); return; }
    navigator.getBattery().then(function (b) {
      function paint() {
        var pct = Math.round(b.level * 100);
        $$(".d-batt-pct").forEach(function (el) { el.textContent = String(pct); });
        $$(".d-batt-bolt").forEach(function (el) { el.hidden = !b.charging; });
      }
      paint();
      b.addEventListener("levelchange", paint);
      b.addEventListener("chargingchange", paint);
    }).catch(noBattery);
  }

  /* --------------------------------------------------------- weather ---- */
  /* The lock screen's temperature, read like its clock and its battery from
     where the visitor actually is rather than drawn in.

     wttr.in works the city out from the request itself, so there is no
     permission prompt — asking someone for their coordinates to decorate a
     phone would be a poor trade. It is the only origin this site talks to
     that is not its own, it is asked once per session, and if it is slow,
     down or blocked the figure already in the markup simply stays. Nothing
     waits on it.

     Codes are World Weather Online's, which is what wttr.in reports. */
  function initWeather() {
    var temp = $("#d-temp"), icon = $("#d-wx");
    if (!temp) return;

    var SNOW = [179, 182, 185, 227, 230, 281, 284, 317, 320, 323, 326, 329,
                332, 335, 338, 350, 368, 371, 374, 377, 392, 395];
    var ART = {
      clear:  '<circle cx="12" cy="12" r="4.6" fill="currentColor" stroke="none"/><path d="M12 1.8v2.4M12 19.8v2.4M4.8 4.8l1.7 1.7M17.5 17.5l1.7 1.7M1.8 12h2.4M19.8 12h2.4M4.8 19.2l1.7-1.7M17.5 6.5l1.7-1.7"/>',
      partly: '<path d="M8.6 7.2a4 4 0 0 1 7.3 2.1"/><path d="M7 18.5h9.6a3.6 3.6 0 0 0 0-7.2h-.7A4.6 4.6 0 0 0 7 12.6a3 3 0 0 0 0 5.9z" fill="currentColor" stroke="none"/>',
      cloud:  '<path d="M7 18.5h9.6a3.6 3.6 0 0 0 0-7.2h-.7A4.6 4.6 0 0 0 7 12.6a3 3 0 0 0 0 5.9z" fill="currentColor" stroke="none"/>',
      rain:   '<path d="M7 15.2h9.6a3.6 3.6 0 0 0 0-7.2h-.7A4.6 4.6 0 0 0 7 9.3a3 3 0 0 0 0 5.9z" fill="currentColor" stroke="none"/><path d="M8.4 18.2l-1 2.6M12 18.2l-1 2.6M15.6 18.2l-1 2.6"/>',
      snow:   '<path d="M7 15.2h9.6a3.6 3.6 0 0 0 0-7.2h-.7A4.6 4.6 0 0 0 7 9.3a3 3 0 0 0 0 5.9z" fill="currentColor" stroke="none"/><path d="M8.6 19.4h.01M12 20.4h.01M15.4 19.4h.01" stroke-width="2.6"/>',
      fog:    '<path d="M4.5 9.5h15M3 13h18M5.5 16.5h13M7 20h10"/>',
      storm:  '<path d="M7 14.2h9.6a3.6 3.6 0 0 0 0-7.2h-.7A4.6 4.6 0 0 0 7 8.3a3 3 0 0 0 0 5.9z" fill="currentColor" stroke="none"/><path d="M13 16.2l-2.6 3.4h2.4l-1 2.8"/>'
    };

    function kindOf(code) {
      if (code === 113) return "clear";
      if (code === 116) return "partly";
      if (code === 119 || code === 122) return "cloud";
      if (code === 143 || code === 248 || code === 260) return "fog";
      if (code === 200 || code === 386 || code === 389) return "storm";
      return SNOW.indexOf(code) >= 0 ? "snow" : "rain";
    }

    function paint(degrees, code, place) {
      temp.textContent = Math.round(degrees) + "\u00b0";
      var kind = kindOf(code);
      var svg = icon && icon.querySelector("svg");
      if (svg && ART[kind]) svg.innerHTML = ART[kind];
      if (icon && place) icon.setAttribute("title", place);
    }

    var CACHE = "wx";
    try {
      var held = JSON.parse(sessionStorage.getItem(CACHE) || "null");
      if (held && Date.now() - held.at < 9e5) {   // fifteen minutes
        paint(held.t, held.c, held.p);
        return;
      }
    } catch (err) { /* private mode, or nonsense in the slot */ }

    /* Last in the queue: it is a detail on a decoration, and on a slow link it
       should not be competing with the phone it is drawn on. */
    if (document.readyState !== "complete") {
      on(window, "load", function () { setTimeout(ask, 1200); });
    } else ask();

    function ask() {
      var stop = typeof AbortController === "function" ? new AbortController() : null;
      var bail = setTimeout(function () { if (stop) stop.abort(); }, 6000);

      fetch("https://wttr.in/?format=j1", {
        signal: stop ? stop.signal : undefined,
        mode: "cors", credentials: "omit", cache: "no-store"
      })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
        .then(function (doc) {
          var now = doc && doc.current_condition && doc.current_condition[0];
          if (!now) return;
          var degrees = parseFloat(now.temp_C);
          var code = parseInt(now.weatherCode, 10);
          if (isNaN(degrees) || isNaN(code)) return;

          var where = doc.nearest_area && doc.nearest_area[0];
          var place = where && where.areaName && where.areaName[0]
            ? where.areaName[0].value : "";

          paint(degrees, code, place);
          try {
            sessionStorage.setItem(CACHE,
              JSON.stringify({ t: degrees, c: code, p: place, at: Date.now() }));
          } catch (err) { /* nothing to do about a full or absent store */ }
        })
        .catch(function () { /* the drawn figure stands */ })
        .then(function () { clearTimeout(bail); });
    }
  }

  /* ------------------------------------------------------- stage cue ---- */
  /* "Drag to turn it" and its dot leave their place in the paragraph and
     ride with the pointer while it is over the phone, so the instruction is
     wherever you are about to act rather than off in a corner of the hero.

     It follows on a spring rather than exactly: a label pinned rigidly to
     the cursor reads as a rendering artefact, while one that lags and
     catches up reads as something trailing the hand. It stays in the layout
     and only ever takes a transform, so nothing below it moves.

     Mouse and pen only. A touch screen has no pointer to follow, a finger
     would sit on top of the label anyway, and the sequence is scrolled
     there rather than dragged. */
  function initStageCue() {
    var cue = $("#stage-cue");
    var host = $("#dev-scroll");
    if (!cue || !host || reduceMotion) return;
    if (!window.matchMedia || !matchMedia("(hover: hover) and (pointer: fine)").matches) return;

    var tx = 0, ty = 0, wantX = 0, wantY = 0, riding = false, raf = 0;

    function frame() {
      raf = 0;
      // Critically damped enough to settle without ringing.
      tx += (wantX - tx) * 0.14;
      ty += (wantY - ty) * 0.14;
      cue.style.transform = "translate3d(" + tx.toFixed(2) + "px," + ty.toFixed(2) + "px,0)";
      if (Math.abs(wantX - tx) > 0.3 || Math.abs(wantY - ty) > 0.3) tick();
      else if (!riding) cue.style.transform = "";
    }
    function tick() { if (!raf) raf = requestAnimationFrame(frame); }

    on(host, "pointermove", function (e) {
      if (e.pointerType === "touch") return;
      riding = true;
      /* The resting place, read back out of the live rect by subtracting
         the offset currently applied to it. */
      var box = cue.getBoundingClientRect();
      var homeX = box.left - tx, homeY = box.top - ty;
      /* Trails below-left of the cursor rather than centred under it, so
         the pointer always lands on the phone and never on the label. */
      wantX = e.clientX - homeX - box.width - 18;
      wantY = e.clientY - homeY + 20;
      cue.classList.add("is-riding");
      tick();
    });

    on(host, "pointerleave", function () {
      riding = false;
      wantX = 0; wantY = 0;
      cue.classList.remove("is-riding");
      tick();
    });
  }

  /* ------------------------------------------------- opening sequence ---- */
  /* float -> zoom -> lock -> unlock -> home -> open, scrubbed by scroll.

     The track below the sticky stage supplies the distance and each act owns
     a slice of it. Nothing here is navigation — the tab bar and the Gallery
     below are — so the whole stage is inert and hidden from assistive tech. */
  /* The phone's interface is sized against its own screen. An engine without
     container units (Servo, today) would draw it as a heap of giant icons, so
     there the page opens on the headline and goes straight to the albums. */
  var canOpen = !!(window.CSS && CSS.supports && CSS.supports("container-type", "size"));

  function skipOpening() {
    var scroll = $("#dev-scroll");
    if (!scroll) return;
    canOpen = false;
    // The flight normally slides in underneath the end of the opening.
    var flight = $("#flight");
    if (flight) flight.style.marginTop = "0";
    var sticky = $(".dev-sticky", scroll), chrome = $(".u-chrome"), bar = $(".u-tabbar");
    scroll.style.height = "auto";
    if (sticky) { sticky.style.position = "static"; sticky.style.height = "72vh"; sticky.style.opacity = "1"; }
    [".dev-track", "#dev-screen", "#dev-open"].forEach(function (sel) {
      var el = $(sel, scroll);
      if (el) el.style.display = "none";
    });
    if (chrome) chrome.style.opacity = "1";
    if (bar) { bar.style.opacity = "1"; bar.style.visibility = "visible"; }
  }

  function initOpening() {
    var scroll = $("#dev-scroll");
    if (!scroll) return;

    var hero = $("#dev-hero");
    var screen = $("#dev-screen");
    var lock = $("#scr-lock");
    var open = $("#dev-open");
    var sticky = $(".dev-sticky", scroll);
    var canvas = $("#stage");
    var icon = $("#d-gallery");
    var acts = $$("[data-act]", scroll);
    if (!hero || !screen || !lock || !open || !sticky || !acts.length) return;

    /* The tab bar and the site's own header belong to the Gallery, not to the
       phone — while the sequence runs they would sit on top of the dock and
       the status bar. Hold them back here, so that without script they are
       simply present. */
    var tabbar = $(".u-tabbar");
    var chrome = $(".u-chrome");

    /* Reduced motion gets the end state at once: the hero, then the page. */
    if (reduceMotion || !canOpen) { skipOpening(); return; }

    function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
    function ease(v) { return v < 0.5 ? 2 * v * v : 1 - Math.pow(2 - 2 * v, 2) / 2; }

    /* Where the whole track sits, and how far into it we are. */
    function progress() {
      if (trackLen <= 0) return 0;
      return clamp01((window.scrollY - trackTop + vh) / trackLen);
    }

    /* Each act's share of the track, as [start, end] fractions, and the size
       of everything the frames are worked out from. Measured once per window
       size: asked for on every frame, these make the browser lay the page out
       again and again. The stage's own height is used rather than the
       window's, which on a phone changes each time the address bar hides. */
    var bounds = null, trackTop = 0, trackLen = 0, vw = 0, vh = 0;
    function slices() {
      vw = sticky.clientWidth; vh = sticky.clientHeight;
      var total = acts.reduce(function (sum, a) { return sum + a.offsetHeight; }, 0);
      trackTop = acts[0].getBoundingClientRect().top + window.scrollY;
      trackLen = total;
      var at = 0;
      bounds = acts.map(function (a) {
        var start = at / total;
        at += a.offsetHeight;
        return { id: a.getAttribute("data-act"), start: start, end: at / total };
      });
    }

    function localFor(id, p) {
      var b = bounds && bounds.filter(function (x) { return x.id === id; })[0];
      if (!b || b.end === b.start) return 0;
      return clamp01((p - b.start) / (b.end - b.start));
    }

    var sheet = $("#scr-glass");

    /* ── the display's own box ─────────────────────────────────────────────
       Sized once, in the display's aspect ratio rather than the window's, and
       left alone for the whole sequence: the interface is laid out a single
       time, against this box, and the perspective matrix does the rest. A
       landscape window is a phone held on its side, so the long side runs
       across; a portrait one is a phone held upright. */
    var boxW = 0, boxH = 0, boxKey = "";
    function sizeScreen(ratio, landscape) {
      var key = ratio.toFixed(4) + "/" + landscape + "/" + vw + "x" + vh;
      if (key === boxKey) return;
      boxKey = key;
      var along = ratio >= 1 ? vw : vh;
      var long = Math.round(Math.max(600, Math.min(1600, along * 0.92)));
      if (ratio >= 1) { boxW = long; boxH = Math.round(long / ratio); }
      else { boxH = long; boxW = Math.round(long * ratio); }
      screen.style.width = boxW + "px";
      screen.style.height = boxH + "px";
      /* One UI's screen corners, as a share of the short side. */
      screen.style.setProperty("--r", (Math.min(boxW, boxH) * 0.095).toFixed(1) + "px");
    }

    /* The matrix that puts a w×h box exactly on a quadrilateral. Four corners
       are eight numbers and a plane-to-plane map has eight degrees of freedom,
       so there is exactly one answer: the homography below, written out as the
       4×4 CSS form with the perspective terms in the w row. */
    function mapTo(w, h, q0, q1, q2, q3) {
      var sx = q0[0] - q1[0] + q2[0] - q3[0];
      var sy = q0[1] - q1[1] + q2[1] - q3[1];
      var a, b, c, d, e, f, g, i;
      if (Math.abs(sx) < 1e-7 && Math.abs(sy) < 1e-7) {
        // A parallelogram needs no perspective: plain affine.
        a = q1[0] - q0[0]; b = q3[0] - q0[0]; c = q0[0];
        d = q1[1] - q0[1]; e = q3[1] - q0[1]; f = q0[1];
        g = 0; i = 0;
      } else {
        var dx1 = q1[0] - q2[0], dy1 = q1[1] - q2[1];
        var dx2 = q3[0] - q2[0], dy2 = q3[1] - q2[1];
        var den = dx1 * dy2 - dx2 * dy1;
        if (!isFinite(den) || Math.abs(den) < 1e-7) return null;
        g = (sx * dy2 - dx2 * sy) / den;
        i = (dx1 * sy - sx * dy1) / den;
        a = q1[0] - q0[0] + g * q1[0];
        b = q3[0] - q0[0] + i * q3[0];
        c = q0[0];
        d = q1[1] - q0[1] + g * q1[1];
        e = q3[1] - q0[1] + i * q3[1];
        f = q0[1];
      }
      a /= w; d /= w; g /= w;
      b /= h; e /= h; i /= h;
      var m = [a, d, 0, g, b, e, 0, i, 0, 0, 1, 0, c, f, 0, 1];
      for (var j = 0; j < 16; j++) if (!isFinite(m[j])) return null;
      return "matrix3d(" + m.map(function (n) { return n.toFixed(6); }).join(",") + ")";
    }

    /* Write a style only when it has changed: half of these stand still for
       most of the sequence, and each write costs the browser a restyle. */
    var held = new Map();
    function put(el, prop, value) {
      var seen = held.get(el);
      if (!seen) held.set(el, seen = {});
      if (seen[prop] === value) return;
      seen[prop] = value;
      if (prop.charAt(0) === "-") el.style.setProperty(prop, value);
      else el.style[prop] = value;
    }

    /* The sequence follows the scroll rather than being nailed to it. A mouse
       wheel arrives in steps, and drawn step for step that is a judder; eased
       over about a tenth of a second it is a camera move. */
    var PACE = 1.7;          // windows of scroll, per second
    var shownP = null, then = 0;
    function follow(now) {
      var want = progress();
      var dt = then ? (now - then) / 1000 : 0;
      then = now;
      if (shownP === null || dt > 0.5) shownP = want;
      else {
        var move = (want - shownP) * (1 - Math.exp(-dt * 9));
        /* And never faster than it can be watched: a hard flick used to land
           on the far side of the unlock without having shown it. Someone who
           has left the sequence altogether is not made to wait for it. */
        var most = want > 0 && want < 1 ? dt * PACE * vh / trackLen : 1;
        shownP += Math.max(-most, Math.min(most, move));
      }
      if (Math.abs(want - shownP) < 0.00004) shownP = want;
      return { p: shownP, dt: dt, there: shownP === want };
    }

    var HERO_GONE = 0.16;    // of the zoom
    var home = $("#scr-home");
    var iconBox = null;
    var queued = false;
    function draw(now) {
      queued = false;
      if (!bounds) slices();
      var step = follow(now || performance.now());
      var p = step.p;
      if (!live && !step.there) request();
      var landscape = vw / vh >= 1.3;

      var zoom = localFor("zoom", p);
      var unlock = localFor("unlock", p);
      var opening = localFor("open", p);
      /* The last act: the icon opens to fill the window, and then the window
         passes to the albums while the page's own bars arrive. */
      var grow = clamp01(opening / 0.8);

      /* float -> zoom: the hero clears out as the phone squares up. It sits
         in front of the phone, so once it has gone it is taken out of the
         way entirely rather than left hanging over the display. */
      var heroOut = clamp01(zoom / HERO_GONE);
      put(hero, "opacity", String(1 - heroOut));
      put(hero, "transform", "translateY(" + (-30 * heroOut).toFixed(2) + "px)");
      put(hero, "visibility", heroOut < 1 ? "" : "hidden");

      if (stageCtl) {
        stageCtl.zoom(zoom, landscape);
        stageCtl.frame(step.dt);
      }

      /* Only one of the two screens is ever in view outside the unlock, and
         a frosted dock is dear to draw behind a picture that covers it. */
      if (home) put(home, "visibility", unlock > 0 ? "visible" : "hidden");
      put(lock, "visibility", unlock < 1 ? "visible" : "hidden");

      /* ── the display ──────────────────────────────────────────────────
         The interface is not faded in over the render at some point partway
         through: it is laid on the glass from the first frame and mapped onto
         the glass's own four corners every frame after, so it leans, shears
         and foreshortens with the body and never comes unstuck. What happens
         during the zoom is only that the display wakes — and since the
         wallpaper under it is the texture the glass already carries, waking
         it adds the interface to a picture that was always there rather than
         swapping one picture for another. */
      var q = stageCtl && stageCtl.glassQuad(landscape);
      var ratio = q ? q.ratio : (landscape ? 2.1646 : 0.4620);
      sizeScreen(ratio, landscape);

      if (!q) {
        /* No model: stand the display in the middle of the frame at the size
           it would have ended up, so the sequence still reads. */
        var k = Math.min(vw * 0.92 / boxW, vh * 0.92 / boxH);
        var fw = boxW * k, fh = boxH * k;
        var fx = (vw - fw) / 2, fy = (vh - fh) / 2;
        q = {
          tl: [fx, fy], tr: [fx + fw, fy],
          br: [fx + fw, fy + fh], bl: [fx, fy + fh],
          facing: 1, ratio: ratio
        };
      }

      var m = mapTo(boxW, boxH, q.tl, q.tr, q.br, q.bl);
      if (m) put(screen, "transform", m);

      /* Nothing about the scroll decides whether the display is on. The only
         thing that hides it is the phone's own back being turned: the screen
         is lit for the whole sequence, and what the zoom does is bring it
         round to face us. So there is no fade from render to interface to be
         caught out by — the lock screen is simply on the phone, small and at
         an angle while it drifts under the hero, and square-on and full size
         by the time the camera has closed. */
      var seen = clamp01((q.facing - 0.18) / 0.28);
      /* Until the phone has arrived there is nothing for a screen to be on,
         and a flat one would cover the headline. */
      if (stageWaiting && zoom === 0) seen = 0;
      put(screen, "opacity", seen.toFixed(3));

      /* The glass over it. Square-on it is almost nothing; off-axis it catches
         a long diagonal highlight, goes milky at the rim and the panel itself
         loses some of its brightness, the way an OLED does when you tilt it.
         That is what keeps the interface from reading as a rectangle pasted
         onto the render. */
      if (sheet) {
        var face = q.facing < 0 ? 0 : q.facing;
        put(sheet, "--sheen", (0.1 + 0.6 * (1 - face * face)).toFixed(3));
        put(sheet, "--dim", (0.4 * (1 - face)).toFixed(3));
        /* The reflection the glass itself used to throw, now drawn over the
           interface. It never reaches zero: a screen square-on still holds a
           soft bloom off the room, and dropping it to nothing at the end of
           the dolly is the exact moment the phone would flatten into a
           screenshot. It does swell as the phone turns, which is what glass
           does. */
        put(sheet, "--glare", (0.34 + 0.46 * (1 - face * face)).toFixed(3));
      }

      /* The phone stays. It is the thing being used, so it only goes when the
         Gallery leaves it and takes the window. */
      if (canvas) put(canvas, "opacity", String(1 - clamp01((grow - 0.15) / 0.6)));

      /* unlock: the lock screen lifts, One UI's own gesture. */
      var eu = ease(unlock);
      put(lock, "transform", "translateY(" + (-100 * eu).toFixed(2) + "%)");
      put(lock, "opacity", String(1 - clamp01((unlock - 0.5) / 0.5)));

      /* open: the Gallery icon's rounded square grows into the app. */
      if (opening > 0 && icon) {
        /* The phone has stopped by now, so where the icon is only has to be
           asked once per opening. */
        var r = iconBox || (iconBox = icon.getBoundingClientRect());
        var eo = ease(grow);
        var inv = 1 - eo;
        put(open, "opacity", "1");
        put(open, "clipPath", "inset(" +
          (r.top * inv).toFixed(1) + "px " +
          ((vw - r.right) * inv).toFixed(1) + "px " +
          ((vh - r.bottom) * inv).toFixed(1) + "px " +
          (r.left * inv).toFixed(1) + "px round " + (26 * inv).toFixed(1) + "px)");
      } else {
        iconBox = null;
        put(open, "opacity", "0");
      }

      /* The last stretch hands the window to the real page underneath. */
      var gone = 1 - clamp01((opening - 0.68) / 0.24);
      put(sticky, "opacity", String(gone));
      // The flight is waiting underneath, and it is there to be clicked.
      put(sticky, "pointerEvents", gone < 0.5 ? "none" : "");

      var shown = clamp01((opening - 0.76) / 0.24);
      if (tabbar) {
        put(tabbar, "opacity", String(shown));
        put(tabbar, "visibility", shown > 0 ? "visible" : "hidden");
      }
      if (chrome) put(chrome, "opacity", String(shown));
    }

    function request() {
      if (queued) return;
      queued = true;
      requestAnimationFrame(draw);
    }

    /* The display is pinned to a phone that is still moving even when the
       page is not — it drifts under the hero and the renderer may not have
       the model yet on the first pass — so while the stage is on screen this
       runs every frame rather than only on scroll. Off screen it stops, and
       scroll and resize are enough to pick it up again. */
    var live = false;
    function tick(now) {
      if (!live) return;
      requestAnimationFrame(tick);
      draw(now);
    }
    onView(sticky, 120, function (seen) {
      if (seen === live) return;
      live = seen;
      if (live) requestAnimationFrame(tick); else request();
    });

    on(window, "scroll", request, { passive: true });
    on(window, "resize", function () {
      // The address bar coming and going is not a new window.
      if (bounds && sticky.clientWidth === vw && sticky.clientHeight === vh) return;
      bounds = null; iconBox = null; request();
    });
    draw();
  }

  /* ---------------------------------------------------------- flight ---- */
  /* Out of the phone and into the Gallery: the album covers hang in space and
     scrolling carries you through them. Every cover is the link it looks like.

     The room is one element moved along z, so a frame costs a single
     transform and the compositor does the rest; the covers themselves are
     placed once. All of these albums are in the grid straight after, which is
     what keyboards, screen readers, reduced motion and no-script get. */
  function initFlight() {
    var root = $("#flight");
    if (!root || reduceMotion) return;
    var cards = $$(".fly-card", root);
    var room = $(".fly-room", root);
    var stage = $(".fly-stage", root);
    var name = $("#fly-name"), kind = $("#fly-kind"), count = $("#fly-count");
    var words = name && name.parentElement;
    if (cards.length < 3 || !room || !stage) return;
    root.classList.add("is-on");

    /* One cover at a time. Each comes up, stops where it can be looked at for
       HOLD of its stretch of scroll, and is gone before the next is in view:
       they stand further apart than the eye is allowed to see (CLEAR to FOG). */
    var GAP = 1700;          // between one cover and the next, in px of depth
    var NEAR = 110;          // how far off a cover stops
    var CLEAR = 500, FOG = 1450;
    var LEAD = NEAR + FOG;   // the first one starts out of sight
    var HOLD = 0.5;
    var end = GAP * (cards.length - 1) + FOG;
    var span = 1, vw = 0, vh = 0, topY = 0;

    /* How far along the room we are for a share of the scroll. */
    function along(p) {
      var leg = p * cards.length;
      var i = Math.min(cards.length - 1, Math.floor(leg));
      var t = Math.min(1, (leg - i) / (1 - HOLD));
      t = t * t * (3 - 2 * t);
      // The first is already on its way when the Gallery opens onto it.
      return i === 0 ? FOG * (0.2 + 0.8 * t) : FOG + GAP * (i - 1 + t);
    }

    function lay() {
      vw = window.innerWidth; vh = stage.offsetHeight;
      topY = root.getBoundingClientRect().top + window.scrollY;
      span = Math.max(1, root.offsetHeight - stage.offsetHeight);
      cards.forEach(function (card, i) {
        /* Left and right by turns, and the last one dead ahead so the flight
           arrives somewhere. */
        var last = i === cards.length - 1;
        var side = i % 2 ? 1 : -1;
        var x = last ? 0 : side * vw * (vw < 700 ? 0.05 : 0.13);
        var y = -vh * (vw < 700 ? 0.07 : 0.03);
        card.style.transform = "translate(-50%,-50%) translate3d(" + x.toFixed(1) + "px," +
          y.toFixed(1) + "px," + (-(LEAD + GAP * i)) + "px) rotateY(" + (last ? 0 : side * -7) + "deg)";
      });
    }

    var z = null, then = 0, lean = 0, leanWant = 0, nod = 0, nodWant = 0;
    var current = -1, live = false, last = [];

    function frame(now) {
      if (!live) { then = 0; return; }
      requestAnimationFrame(frame);
      var dt = then ? Math.min((now - then) / 1000, 0.1) : 0;
      then = now;

      var want = along(Math.max(0, Math.min(1, (window.scrollY - topY) / span)));
      if (z === null) z = want;
      else {
        // Rather under a second from one to the next, however hard the flick.
        var most = want > 0 && want < end ? dt * GAP * 1.2 : end;
        z += Math.max(-most, Math.min(most, (want - z) * (1 - Math.exp(-dt * 7))));
      }
      if (Math.abs(want - z) < 0.2) z = want;
      var k = 1 - Math.exp(-dt * 5);
      lean += (leanWant - lean) * k;
      nod += (nodWant - nod) * k;

      var move = "rotateX(" + nod.toFixed(3) + "deg) rotateY(" + lean.toFixed(3) +
        "deg) translate3d(0,0," + z.toFixed(2) + "px)";
      if (move !== last.move) { room.style.transform = move; last.move = move; }

      var ahead = cards.length - 1;
      for (var i = 0; i < cards.length; i++) {
        var off = LEAD + GAP * i - z;         // how far in front of us it is
        var seen = off > 0
          ? 1 - Math.max(0, Math.min(1, (off - CLEAR) / (FOG - CLEAR)))
          : 1 - Math.min(1, -off / 420);
        seen = Math.round(seen * 100) / 100;
        if (last[i] !== seen) {
          last[i] = seen;
          cards[i].style.opacity = seen;
          cards[i].style.visibility = seen > 0 ? "visible" : "hidden";
          cards[i].style.pointerEvents = seen > 0.45 ? "auto" : "none";
        }
        if (off > -420 && i < ahead) ahead = i;
      }
      if (ahead !== current) {
        current = ahead;
        var c = cards[ahead];
        if (name) name.textContent = c.getAttribute("data-name");
        if (kind) kind.textContent = c.getAttribute("data-kind");
        if (count) count.textContent = (ahead + 1 < 10 ? "0" : "") + (ahead + 1);
      }
      // The name comes and goes with the picture it belongs to.
      if (words && last.words !== last[ahead]) words.style.opacity = last.words = last[ahead];
    }

    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
      // From the window: the stage itself lets every pointer through.
      on(window, "pointermove", function (e) {
        if (!live) return;
        leanWant = (e.clientX / vw - 0.5) * 5;
        nodWant = (0.5 - e.clientY / vh) * 3.4;
      });
      on(document.documentElement, "pointerleave", function () { leanWant = nodWant = 0; });
    }

    lay();
    onView(root, 60, function (seen) {
      if (seen === live) return;
      live = seen;
      if (live) requestAnimationFrame(frame);
    });
    on(window, "resize", function () {
      // As in the opening: the address bar is not a new window.
      if (window.innerWidth !== vw || stage.offsetHeight !== vh) lay();
    });
    on(window, "load", lay);
  }

  /* --------------------------------------------------------------- go ---- */
  /* Each part starts on its own. They used to run as one list, so the first
     thing a browser lacked took everything after it down too: on Servo that
     was the opening, the menu, the viewer and every revealed section, and the
     site was a black page. Now a part that fails is just absent, and the two
     that hide content put it back. */
  function attempt(fn, otherwise) {
    try { return fn(); }
    catch (err) {
      console.error("site: a part could not start", err);
      if (otherwise) otherwise();
      return null;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    attempt(initDevice);
    attempt(initFlight, function () {
      var root = $("#flight");
      if (root) root.classList.remove("is-on");
    });
    attempt(initOpening, skipOpening);
    attempt(initStageCue);
    attempt(initWeather);
    attempt(initProgress);
    var reveal = attempt(initReveal, function () {
      $$("[data-reveal],[data-reveal-wipe]").forEach(function (el) { el.classList.add("in"); });
    });
    attempt(initMenu);
    var lightbox = attempt(initLightbox);
    attempt(function () { initArchive(lightbox, reveal); });
    attempt(initShootType);
    attempt(initInquiryForm);
    attempt(initStage);
  });
})();
