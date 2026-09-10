/* Parth Sharma Photography — progressive enhancement.
 *
 * Every behaviour here has a server-rendered fallback: the filter chips and
 * "Load more" are real links, the contact form is a real POST, and the plates
 * are real anchors to a photo page. With JS off the site still works; with it
 * on, the same actions happen without a reload.
 */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function on(el, evt, fn, opts) { if (el) el.addEventListener(evt, fn, opts); }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  /* ---------------------------------------------------------------- nav --- */
  function initNav() {
    var burger = $("#nav-burger");
    var links = $("#nav-links");
    if (!burger || !links) return;

    function close() {
      burger.setAttribute("aria-expanded", "false");
      links.classList.remove("is-open");
    }

    on(burger, "click", function () {
      var open = burger.getAttribute("aria-expanded") === "true";
      burger.setAttribute("aria-expanded", String(!open));
      links.classList.toggle("is-open", !open);
    });

    on(document, "keydown", function (e) {
      if (e.key === "Escape" && burger.getAttribute("aria-expanded") === "true") {
        close();
        burger.focus();
      }
    });

    on(document, "click", function (e) {
      if (burger.getAttribute("aria-expanded") !== "true") return;
      if (!links.contains(e.target) && !burger.contains(e.target)) close();
    });

    // Reset when the menu stops being a drawer.
    var mq = window.matchMedia("(min-width: 901px)");
    var onChange = function (e) { if (e.matches) close(); };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }

  /* ------------------------------------------------------------- reveal --- */
  function initReveal() {
    var targets = $$(".reveal");
    if (!targets.length) return;
    if (reduceMotion || !("IntersectionObserver" in window)) {
      targets.forEach(function (el) { el.classList.add("is-in"); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-in");
        io.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.05 });
    targets.forEach(function (el) { io.observe(el); });
    return io;
  }

  /* ----------------------------------------------------------- lightbox --- */
  function initLightbox() {
    var dialog = $("#lightbox");
    if (!dialog || typeof dialog.showModal !== "function") return;

    var img = $("#lightbox-img");
    var titleEl = $("#lightbox-title");
    var metaEl = $("#lightbox-meta");
    var countEl = $("#lightbox-count");
    var prevBtn = $("[data-lightbox-prev]");
    var nextBtn = $("[data-lightbox-next]");
    var plates = [];
    var index = 0;
    var lastFocus = null;
    var previousUrl = location.pathname + location.search;

    function collect() {
      plates = $$("[data-lightbox]");
    }

    function render() {
      var el = plates[index];
      if (!el) return;
      img.src = el.getAttribute("data-full");
      img.alt = el.getAttribute("data-caption") || el.getAttribute("data-title") || "";
      titleEl.textContent = el.getAttribute("data-title") || "";
      metaEl.textContent = el.getAttribute("data-meta") || "";
      countEl.textContent = (index + 1) + " / " + plates.length;
      prevBtn.hidden = plates.length < 2;
      nextBtn.hidden = plates.length < 2;
      // Keep the address bar honest so a copied URL lands on the photo page.
      try {
        history.replaceState({ lightbox: true }, "", el.getAttribute("href"));
      } catch (err) { /* non-fatal */ }
    }

    function open(el) {
      collect();
      index = plates.indexOf(el);
      if (index < 0) index = 0;
      lastFocus = document.activeElement;
      previousUrl = location.pathname + location.search;
      dialog.showModal();
      render();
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
      open(el);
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

    // Click the surround (not the photo or the chrome) to dismiss.
    on(dialog, "click", function (e) {
      if (e.target === dialog || e.target.classList.contains("lightbox-stage")) dialog.close();
    });

    on(dialog, "close", function () {
      try { history.replaceState({}, "", previousUrl); } catch (err) { /* non-fatal */ }
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    });

    return { collect: collect };
  }

  /* ------------------------------------------------------------ archive --- */
  function initArchive(lightbox, revealObserver) {
    var grid = $("#archive-grid");
    if (!grid) return;

    var countEl = $("#archive-count");
    var loadMore = $("#load-more");
    var filterBar = $("#filter-bar");

    function setBusy(busy) {
      grid.classList.toggle("is-busy", busy);
      grid.setAttribute("aria-busy", String(busy));
    }

    function plateMarkup(photo) {
      var caption = photo.caption || photo.title;
      return (
        '<a class="pp-plate archive-cell reveal is-in" href="/photo/' + photo.slug + '"' +
        ' data-lightbox data-slug="' + escapeAttr(photo.slug) + '"' +
        ' data-full="' + escapeAttr(photo.full) + '"' +
        ' data-title="' + escapeAttr(photo.title) + '"' +
        ' data-caption="' + escapeAttr(photo.caption || "") + '"' +
        ' data-meta="' + escapeAttr(photo.meta) + '"' +
        ' style="background:' + escapeAttr(photo.placeholder_color) + '"' +
        ' aria-label="Open ' + escapeAttr(photo.title) + '">' +
        '<img src="' + escapeAttr(photo.src) + '" srcset="' + escapeAttr(photo.srcset) + '"' +
        ' sizes="(max-width:900px) 50vw, 25vw" width="' + photo.width + '" height="' + photo.height + '"' +
        ' alt="' + escapeAttr(caption) + '" loading="lazy" decoding="async"></a>'
      );
    }

    function escapeAttr(value) {
      return String(value == null ? "" : value)
        .replace(/&/g, "&amp;").replace(/"/g, "&quot;")
        .replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    function apiUrl(category, offset, limit) {
      var params = new URLSearchParams();
      if (category) params.set("category", category);
      params.set("offset", String(offset));
      params.set("limit", String(limit));
      return "/api/photos?" + params.toString();
    }

    function renderEmpty(category) {
      grid.innerHTML =
        '<div class="state"><h2>Nothing here yet</h2><p>No ' +
        (category ? escapeAttr(category) + " " : "") +
        "frames are published.</p>" +
        (category ? '<a class="btn btn-ghost" href="/archive">Show everything</a>' : "") +
        "</div>";
    }

    function markFeature() {
      // The canvas promotes the fifth cell of the grid to a 2×2 feature.
      $$(".archive-cell", grid).forEach(function (cell, i) {
        cell.classList.toggle("archive-cell--feature", i === 4);
      });
    }

    function afterRender(page) {
      markFeature();
      if (countEl) countEl.textContent = "Showing " + $$(".archive-cell", grid).length + " of " + page.total;
      if (loadMore) {
        loadMore.hidden = !page.has_more;
        loadMore.setAttribute("data-next-offset", String(page.offset + page.items.length));
        var current = grid.getAttribute("data-category");
        loadMore.href = "/archive?" + (current ? "category=" + current + "&" : "") +
          "offset=" + (page.offset + page.items.length);
      }
      if (lightbox) lightbox.collect();
    }

    function load(category, offset, append) {
      setBusy(true);
      return fetch(apiUrl(category, offset, append ? 12 : 13), {
        headers: { Accept: "application/json" }
      })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (page) {
          if (!append) {
            if (!page.items.length) { renderEmpty(category); afterRender(page); return; }
            grid.innerHTML = page.items.map(plateMarkup).join("");
          } else {
            grid.insertAdjacentHTML("beforeend", page.items.map(plateMarkup).join(""));
          }
          afterRender(page);
        })
        .catch(function () {
          // Fall back to a full navigation rather than leaving a dead grid.
          window.location.href = "/archive" + (category ? "?category=" + category : "");
        })
        .finally(function () { setBusy(false); });
    }

    if (filterBar) {
      on(filterBar, "click", function (e) {
        var chip = e.target.closest("[data-filter]");
        if (!chip || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        var value = chip.getAttribute("data-filter");
        var category = value === "all" ? "" : value;
        $$("[data-filter]", filterBar).forEach(function (c) {
          c.setAttribute("aria-pressed", String(c === chip));
          if (c === chip) c.setAttribute("aria-current", "true");
          else c.removeAttribute("aria-current");
        });
        grid.setAttribute("data-category", category);
        try { history.pushState({ category: category }, "", chip.getAttribute("href")); } catch (err) { /* non-fatal */ }
        load(category, 0, false);
      });
    }

    if (loadMore) {
      on(loadMore, "click", function (e) {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        var offset = parseInt(loadMore.getAttribute("data-next-offset"), 10) || 0;
        loadMore.disabled = true;
        loadMore.textContent = "Loading…";
        load(grid.getAttribute("data-category"), offset, true).finally(function () {
          loadMore.disabled = false;
          loadMore.textContent = "Load more";
        });
      });
    }

    on(window, "popstate", function () {
      var params = new URLSearchParams(location.search);
      var category = params.get("category") || "";
      if (!$("#archive-grid")) return;
      grid.setAttribute("data-category", category);
      if (filterBar) {
        $$("[data-filter]", filterBar).forEach(function (c) {
          var match = (c.getAttribute("data-filter") === "all" ? "" : c.getAttribute("data-filter")) === category;
          c.setAttribute("aria-pressed", String(match));
        });
      }
      load(category, 0, false);
    });

    markFeature();
  }

  /* -------------------------------------------------------- shoot types --- */
  function initShootType() {
    var group = $("#shoot-type");
    var hidden = $("#shoot-type-value");
    if (!group || !hidden) return;
    var options = $$("[data-value]", group);

    function select(btn) {
      options.forEach(function (o) {
        var on_ = o === btn;
        o.setAttribute("aria-checked", String(on_));
        o.setAttribute("aria-pressed", String(on_));
        o.tabIndex = on_ ? 0 : -1;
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
            var email = form.elements.email.value;
            var note = document.createElement("div");
            note.className = "form-note form-note--ok span-2";
            note.setAttribute("role", "status");
            note.innerHTML = "<b>Brief received.</b> I'll reply to " + email.replace(/[<>&"]/g, "") + " within two days.";
            form.reset();
            form.prepend(note);
            note.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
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

  /* --------------------------------------------------------------- go ---- */
  document.addEventListener("DOMContentLoaded", function () {
    initNav();
    var revealObserver = initReveal();
    var lightbox = initLightbox();
    initArchive(lightbox, revealObserver);
    initShootType();
    initInquiryForm();
  });
})();
