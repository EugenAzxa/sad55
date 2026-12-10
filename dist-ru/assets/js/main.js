/* АМЦ - shared interactions */
(function () {
  "use strict";

  /* sticky header */
  var header = document.getElementById("header");
  var onScroll = function () {
    header.classList.toggle("scrolled", window.scrollY > 8);
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* mobile menu */
  var burger = document.getElementById("burger");
  var menu = document.getElementById("mobile-menu");
  if (burger && menu) {
    burger.addEventListener("click", function () {
      var open = menu.classList.toggle("open");
      burger.setAttribute("aria-expanded", open ? "true" : "false");
    });
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) {
        menu.classList.remove("open");
        burger.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* Fit the header to the screen it is actually on. The CSS breakpoints were
     tuned against Mac font metrics; the same nav set in Windows fonts, or at a
     browser zoom of 90%, runs wider and pushes the call button off the right
     edge. So measure: start from the full header and fold it one step at a
     time (a11y label, phone block, nav) until nothing overflows. */
  var hin = header && header.querySelector(".header-in");
  if (hin) {
    var STEPS = ["hdr-s1", "hdr-s2", "hdr-s3"];
    var fitHeader = function () {
      hin.classList.remove.apply(hin.classList, STEPS);
      for (var i = 0; i < STEPS.length && hin.scrollWidth > hin.clientWidth + 1; i++) {
        hin.classList.add(STEPS[i]);
      }
      /* back to the full nav: a menu left open from the burger would hang there */
      if (menu && burger && getComputedStyle(burger).display === "none") {
        menu.classList.remove("open");
        burger.setAttribute("aria-expanded", "false");
      }
    };
    var fitQueued = false;
    var queueFit = function () {
      if (fitQueued) return;
      fitQueued = true;
      requestAnimationFrame(function () { fitQueued = false; fitHeader(); });
    };
    fitHeader();
    window.addEventListener("resize", queueFit);
    /* the webfont arrives after first paint and is wider than the fallback */
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitHeader);
    /* large-print mode grows the type without changing the window size */
    if (window.MutationObserver) {
      new MutationObserver(queueFit).observe(document.documentElement,
        { attributes: true, attributeFilter: ["class"] });
    }
  }

  /* accessibility mode: larger text, higher contrast, and the page read aloud in Russian */
  var root = document.documentElement;
  var a11yBtn = document.getElementById("a11y-toggle");
  var a11yBar = document.getElementById("a11y-bar");

  var store = function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} };
  var load = function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } };

  var setFont = function (level) {
    root.classList.remove("a11y-f1", "a11y-f2", "a11y-f3");
    root.classList.add("a11y-f" + level);
    store("amc-a11y-font", String(level));
    document.querySelectorAll(".a11y-f").forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-font") === String(level) ? "true" : "false");
    });
  };

  var setA11y = function (on) {
    root.classList.toggle("a11y", on);
    root.classList.toggle("a11y-bar-on", on);
    if (a11yBar) a11yBar.hidden = !on;
    if (a11yBtn) a11yBtn.setAttribute("aria-pressed", on ? "true" : "false");
    store("amc-a11y", on ? "1" : "0");
    if (!on) stopSpeech();
  };

  /* ---- read the page aloud (ru-RU) ---- */

  var synth = window.speechSynthesis;
  var speakBtn = document.getElementById("a11y-speak");
  var speakText = document.getElementById("a11y-speak-text");
  var stopBtn = document.getElementById("a11y-stop");
  var queue = [];
  var qi = 0;
  var marked = null;
  var keepAlive = null;

  var ruVoice = function () {
    if (!synth) return null;
    var vs = synth.getVoices() || [];
    for (var i = 0; i < vs.length; i++) {
      if (/^ru/i.test(vs[i].lang)) return vs[i];
    }
    return null;
  };

  var mark = function (el) {
    if (marked) marked.classList.remove("a11y-reading");
    marked = el || null;
    if (marked) {
      marked.classList.add("a11y-reading");
      try { marked.scrollIntoView({ block: "center", behavior: "smooth" }); } catch (e) {}
    }
  };

  /* visible prose, in reading order, skipping anything already covered by an ancestor */
  var buildQueue = function () {
    var scope = document.querySelector("main") || document.body;
    var picked = [];
    scope.querySelectorAll("h1, h2, h3, h4, p, li, blockquote, figcaption, th, td").forEach(function (el) {
      if (el.closest(".intro") || el.closest("[hidden]")) return;
      if (!el.getClientRects().length) return;
      for (var i = 0; i < picked.length; i++) {
        if (picked[i].contains(el)) return;
      }
      var t = (el.textContent || "").replace(/\s+/g, " ").trim();
      if (t.length < 2) return;
      picked.push(el);
    });

    var out = [];
    picked.forEach(function (el) {
      var t = (el.textContent || "").replace(/\s+/g, " ").trim();
      /* short utterances keep Chrome from stalling partway through a long block */
      var parts = t.match(/[^.!?]+[.!?]*\s*/g) || [t];
      var buf = "";
      parts.forEach(function (part) {
        if ((buf + part).length > 200 && buf) { out.push({ el: el, text: buf.trim() }); buf = ""; }
        buf += part;
      });
      if (buf.trim()) out.push({ el: el, text: buf.trim() });
    });
    return out;
  };

  var setSpeakUi = function (state) {
    if (!speakBtn) return;
    speakBtn.classList.toggle("is-on", state !== "idle");
    if (speakText) {
      speakText.textContent = state === "playing" ? "Пауза"
        : state === "paused" ? "Продолжить" : "Озвучить страницу";
    }
    if (stopBtn) stopBtn.hidden = state === "idle";
  };

  function stopSpeech() {
    if (keepAlive) { clearInterval(keepAlive); keepAlive = null; }
    if (synth) synth.cancel();
    queue = [];
    qi = 0;
    mark(null);
    setSpeakUi("idle");
  }

  var speakNext = function () {
    if (qi >= queue.length) { stopSpeech(); return; }
    var item = queue[qi];
    var u = new SpeechSynthesisUtterance(item.text);
    u.lang = "ru-RU";
    u.rate = 0.95;
    var v = ruVoice();
    if (v) u.voice = v;
    u.onstart = function () { mark(item.el); };
    u.onend = function () { qi++; speakNext(); };
    u.onerror = function () { qi++; speakNext(); };
    synth.speak(u);
  };

  if (synth && speakBtn) {
    if (synth.onvoiceschanged !== undefined) {
      synth.addEventListener("voiceschanged", function () {});
    }
    speakBtn.addEventListener("click", function () {
      if (synth.speaking && !synth.paused) { synth.pause(); setSpeakUi("paused"); return; }
      if (synth.paused) { synth.resume(); setSpeakUi("playing"); return; }
      queue = buildQueue();
      qi = 0;
      if (!queue.length) return;
      setSpeakUi("playing");
      /* Chrome suspends long speech runs; a periodic resume keeps it going */
      keepAlive = setInterval(function () {
        if (synth.speaking && !synth.paused) { synth.pause(); synth.resume(); }
      }, 9000);
      speakNext();
    });
    if (stopBtn) stopBtn.addEventListener("click", stopSpeech);
    window.addEventListener("pagehide", stopSpeech);
  } else {
    var speechBox = document.getElementById("a11y-speech");
    if (speechBox) speechBox.hidden = true;
  }

  /* ---- wiring ---- */

  if (a11yBtn) {
    a11yBtn.addEventListener("click", function () { setA11y(!root.classList.contains("a11y")); });
  }
  var a11yOff = document.getElementById("a11y-off");
  if (a11yOff) a11yOff.addEventListener("click", function () { setA11y(false); });
  document.querySelectorAll("[data-a11y-open]").forEach(function (b) {
    b.addEventListener("click", function () {
      setA11y(true);
      if (menu) menu.classList.remove("open");
      if (burger) burger.setAttribute("aria-expanded", "false");
    });
  });
  document.querySelectorAll(".a11y-f").forEach(function (b) {
    b.addEventListener("click", function () { setFont(b.getAttribute("data-font")); });
  });

  setFont(load("amc-a11y-font") || "2");
  if (load("amc-a11y") === "1") setA11y(true);

  /* scroll reveal */
  var reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window && reveals.length) {
    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            en.target.classList.add("visible");
            io.unobserve(en.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("visible"); });
  }

  /* stat counters */
  var counters = document.querySelectorAll("[data-count]");
  // counters that grow every day: data-count is the value on data-since (YYYY-MM-DD, Moscow), plus data-per-day each day after
  var fmtCount = function (n) {
    return n >= 10000 ? n.toLocaleString("ru-RU").replace(/\s/g, "\u00a0") : String(n);
  };
  counters.forEach(function (el) {
    var since = el.getAttribute("data-since"), perDay = parseInt(el.getAttribute("data-per-day") || "0", 10);
    if (!since || !perDay) return;
    var p = since.split("-");
    var start = Date.UTC(+p[0], +p[1] - 1, +p[2]) - 3 * 3600 * 1000;   // midnight in Moscow (UTC+3)
    var days = Math.max(0, Math.floor((Date.now() - start) / 86400000));
    var value = parseInt(el.getAttribute("data-count"), 10) + days * perDay;
    el.setAttribute("data-count", String(value));
    el.textContent = fmtCount(value) + (el.getAttribute("data-suffix") || "");
  });
  var animateCount = function (el) {
    var target = parseInt(el.getAttribute("data-count"), 10);
    var suffix = el.getAttribute("data-suffix") || "";
    var start = null;
    var dur = 1400;
    var step = function (ts) {
      if (!start) start = ts;
      var p = Math.min((ts - start) / dur, 1);
      var eased = 1 - Math.pow(1 - p, 3);
      var n = Math.round(target * eased);
      // 40000 -> "40 000" (non-breaking space); years like 1992 stay as they are
      el.textContent = (target >= 10000 ? fmtCount(n) : String(n)) + suffix;
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  if ("IntersectionObserver" in window && counters.length) {
    var cio = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            animateCount(en.target);
            cio.unobserve(en.target);
          }
        });
      },
      { threshold: 0.4 }
    );
    counters.forEach(function (el) { cio.observe(el); });
  }

  /* FAQ accordion */
  document.querySelectorAll(".faq-item").forEach(function (item) {
    var q = item.querySelector(".faq-q");
    var a = item.querySelector(".faq-a");
    if (!q || !a) return;
    if (item.classList.contains("open")) {
      a.style.maxHeight = a.scrollHeight + "px";
    }
    q.addEventListener("click", function () {
      var isOpen = item.classList.contains("open");
      item.closest(".faq").querySelectorAll(".faq-item.open").forEach(function (other) {
        other.classList.remove("open");
        other.querySelector(".faq-q").setAttribute("aria-expanded", "false");
        other.querySelector(".faq-a").style.maxHeight = "0px";
      });
      if (!isOpen) {
        item.classList.add("open");
        q.setAttribute("aria-expanded", "true");
        a.style.maxHeight = a.scrollHeight + "px";
      }
    });
  });

  /* окно с телефоном клиники */
  var modal = document.getElementById("callback-modal");
  if (modal) {
    var lastFocus = null;
    var openModal = function () {
      lastFocus = document.activeElement;
      modal.classList.add("open");
      document.body.style.overflow = "hidden";
      /* цель в Метрике: человек дошёл до окна с номером */
      if (window.ym) window.ym(114892093, "reachGoal", "call_modal");
      /* полей тут больше нет, так что фокус уходит на саму кнопку звонка:
         тому, кто ходит по сайту с клавиатуры, дальше жать некуда */
      var first = modal.querySelector('a[href^="tel:"]');
      if (first) setTimeout(function () { first.focus(); }, 60);
    };
    var closeModal = function () {
      modal.classList.remove("open");
      document.body.style.overflow = "";
      if (lastFocus) lastFocus.focus();
    };
    document.querySelectorAll("[data-open-modal]").forEach(function (b) {
      b.addEventListener("click", openModal);
    });
    modal.querySelectorAll("[data-close-modal]").forEach(function (b) {
      b.addEventListener("click", closeModal);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && modal.classList.contains("open")) closeModal();
    });
  }

  /* welcome intro: animated logo */
  var intro = document.getElementById("intro");
  if (intro && !document.documentElement.classList.contains("intro-off")) {
    var introTimer = null;
    var introDone = false;
    var onIntroKey = function (e) {
      if (e.key === "Escape" || e.key === "Enter" || e.key === " ") endIntro();
    };
    var endIntro = function () {
      if (introDone) return;
      introDone = true;
      clearTimeout(introTimer);
      try { sessionStorage.setItem("amc-intro", "1"); } catch (e) {}
      intro.classList.add("is-leaving");
      document.documentElement.classList.remove("intro-lock");
      document.removeEventListener("keydown", onIntroKey);
      intro.removeEventListener("wheel", endIntro);
      intro.removeEventListener("touchmove", endIntro);
      setTimeout(function () { intro.classList.add("is-gone"); }, 950);
    };
    var skipBtn = document.getElementById("intro-skip");
    if (skipBtn) skipBtn.addEventListener("click", endIntro);
    document.addEventListener("keydown", onIntroKey);
    intro.addEventListener("wheel", endIntro, { passive: true });
    intro.addEventListener("touchmove", endIntro, { passive: true });
    /* the logo intro runs about 3.5 s, then lets the page in */
    introTimer = setTimeout(endIntro, 3600);
  }

  /* doctor detail modal */
  var docModal = document.getElementById("doctor-modal");
  if (docModal) {
    var dmMedia = docModal.querySelector(".dm-media");
    var dmBody = docModal.querySelector(".dm-body");
    var dmRole = document.getElementById("dm-role");
    var dmName = document.getElementById("dm-name");
    var dmSpec = document.getElementById("dm-spec");
    var docReturn = null;
    var lessMotion = window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    var closeDoc = function () {
      docModal.classList.remove("open");
      document.body.style.overflow = "";
      dmMedia.innerHTML = "";          /* drop the looping clip so it stops decoding */
      if (docReturn) { docReturn.focus(); docReturn = null; }
    };

    var openDoc = function (card) {
      var photo = card.querySelector(".doc-photo img");
      var anim = card.getAttribute("data-anim");
      var poster = card.getAttribute("data-poster") || (photo ? photo.getAttribute("src") : "");
      /* the clip is ~1.1 MB, so it is only requested once the card is actually opened */
      var src = (anim && !lessMotion) ? anim : poster;

      dmMedia.innerHTML = "";
      if (src) {
        var img = document.createElement("img");
        img.src = src;
        img.alt = "";
        dmMedia.appendChild(img);
      }
      dmRole.textContent = (card.querySelector(".doc-role") || {}).textContent || "";
      dmName.textContent = card.getAttribute("data-name") || "";
      dmSpec.textContent = (card.querySelector(".doc-spec") || {}).textContent || "";
      var full = card.querySelector(".doc-full");
      dmBody.innerHTML = full ? full.innerHTML : "";
      /* the founder takes no bookings, so his card opens without the button */
      var cta = docModal.querySelector(".dm-cta");
      if (cta) cta.hidden = card.hasAttribute("data-no-cta");

      docReturn = card.querySelector(".doc-open");
      docModal.classList.add("open");
      document.body.style.overflow = "hidden";
      docModal.querySelector(".modal-close").focus();
      docModal.querySelector(".dm-card").scrollTop = 0;
    };

    document.querySelectorAll(".doc-card[data-doc]").forEach(function (card) {
      var btn = card.querySelector(".doc-open");
      if (btn) btn.addEventListener("click", function () { openDoc(card); });
    });
    docModal.querySelectorAll("[data-close-doc]").forEach(function (b) {
      b.addEventListener("click", closeDoc);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && docModal.classList.contains("open")) closeDoc();
    });
    /* the CTA hands over to the callback form, so close this one first */
    var dmCta = docModal.querySelector(".dm-cta");
    if (dmCta) dmCta.addEventListener("click", closeDoc);
  }

  /* the 30-years headline drifts as the band crosses the viewport */
  var yearsTrack = document.getElementById("years-track");
  if (yearsTrack && !(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches)) {
    var band = yearsTrack.closest(".years-band");
    var ticking = false;
    var drift = function () {
      var r = band.getBoundingClientRect();
      var span = window.innerHeight + r.height;
      if (r.bottom < 0 || r.top > window.innerHeight) { ticking = false; return; }
      /* 0 when the band enters from below, 1 when it has fully passed */
      var p = (window.innerHeight - r.top) / span;
      yearsTrack.style.setProperty("--shift", (-p * 260).toFixed(1) + "px");
      ticking = false;
    };
    var onScrollBand = function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(drift);
    };
    window.addEventListener("scroll", onScrollBand, { passive: true });
    window.addEventListener("resize", onScrollBand, { passive: true });
    drift();
  }

  /* video: swap the cover for the real player only when asked */
  var vidBtn = document.getElementById("video-play");
  if (vidBtn) {
    vidBtn.addEventListener("click", function () {
      var id = vidBtn.getAttribute("data-video");
      var frame = document.createElement("iframe");
      frame.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0";
      frame.title = "Олег Владимирович о работе центра";
      frame.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture";
      frame.setAttribute("allowfullscreen", "");
      vidBtn.replaceWith(frame);
    });
  }

  /* hero clip: honour reduced motion by holding on the poster frame */
  var heroVideo = document.getElementById("hero-video");
  if (heroVideo && window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    heroVideo.removeAttribute("autoplay");
    heroVideo.autoplay = false;
    heroVideo.loop = false;
    try { heroVideo.pause(); heroVideo.currentTime = 0; } catch (e) {}
  }

  /* glass selection indicator in the nav.
     The pill is the indicator: it springs to whatever you point at and settles
     back on the current page. A clipped copy of the labels rides with it, so
     the label under the glass reads white instead of dark. */
  var navEl = document.querySelector("nav.nav[data-glass]");
  if (navEl) {
    var links = [].slice.call(navEl.querySelectorAll("a"));
    if (links.length) {
      var pill = document.createElement("span");
      pill.className = "nav-pill";
      navEl.appendChild(pill);

      /* the refracted copy: same labels, same box, highlight colour */
      var hl = document.createElement("div");
      hl.className = "nav-hl";
      hl.setAttribute("aria-hidden", "true");
      links.forEach(function (a) {
        var t = document.createElement("span");
        t.textContent = a.textContent;
        hl.appendChild(t);
      });
      navEl.appendChild(hl);

      var current = links.filter(function (a) { return a.classList.contains("active"); })[0] || null;

      var moveTo = function (a) {
        if (!a) {
          navEl.classList.remove("is-lit");
          return;
        }
        var l = a.offsetLeft, w = a.offsetWidth;
        navEl.style.setProperty("--pill-x", l + "px");
        navEl.style.setProperty("--pill-w", w + "px");
        navEl.style.setProperty("--clip-l", l + "px");
        navEl.style.setProperty("--clip-r", (l + w) + "px");
        navEl.classList.add("is-lit");
      };

      /* settle on the current page, once layout and webfonts have settled */
      var settle = function () { moveTo(current); };
      settle();
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(settle);
      window.addEventListener("resize", settle, { passive: true });

      links.forEach(function (a) {
        a.addEventListener("mouseenter", function () { moveTo(a); });
        a.addEventListener("focus", function () { moveTo(a); });
      });
      navEl.addEventListener("mouseleave", settle);
      navEl.addEventListener("focusout", function (e) {
        if (!navEl.contains(e.relatedTarget)) settle();
      });
    }
  }

  /* Плашка про cookie. Метрика ставит cookie, и политика об этом говорит;
     плашка просто сообщает и прячется навсегда после «Понятно». */
  if (load("amc-cookie-ok") !== "1") {
    var cb = document.createElement("div");
    cb.className = "cookie-bar";
    cb.setAttribute("role", "region");
    cb.setAttribute("aria-label", "Уведомление о cookie");
    cb.innerHTML = '<p>Мы используем cookie и Яндекс.Метрику, чтобы считать посещения. ' +
      'Имени и телефона сайт не собирает. <a href="/privacy.html">Подробнее</a></p>' +
      '<button type="button" class="btn btn-primary">Понятно</button>';
    cb.querySelector("button").addEventListener("click", function () {
      store("amc-cookie-ok", "1");
      cb.remove();
    });
    document.body.appendChild(cb);
  }

  /* акции с прошедшей датой «до» прячем сами: страница статическая,
     а после истечения срока её никто не пересобирает */
  var now = new Date();
  var today = now.getFullYear() + "-" + ("0" + (now.getMonth() + 1)).slice(-2) + "-" + ("0" + now.getDate()).slice(-2);
  document.querySelectorAll(".promos").forEach(function (box) {
    var left = 0;
    box.querySelectorAll(".promo").forEach(function (p) {
      var until = p.getAttribute("data-until");
      if (until && until < today) p.hidden = true;
      else left++;
    });
    if (!left) box.hidden = true;
  });
  /* временные надписи («Цены действительны с ...») уходят сами после даты data-show-until */
  document.querySelectorAll("[data-show-until]").forEach(function (el) {
    if (el.getAttribute("data-show-until") < today) el.hidden = true;
  });

  /* footer year */
  var year = document.getElementById("year");
  if (year) year.textContent = new Date().getFullYear().toString();

  /* click counter for the «Клики» tab in /admin/: only the page and its title, the button
     text and where it leads. No IP, cookies or anything about the visitor. */
  if (false && navigator.sendBeacon && location.pathname.indexOf("/admin/") !== 0) {
    document.addEventListener("click", function (e) {
      var t = e.target.closest ? e.target.closest("a[href], button") : null;
      if (!t) return;
      var label = (t.getAttribute("data-track") || t.getAttribute("aria-label") || t.textContent || "")
        .replace(/\s+/g, " ").trim().slice(0, 80);
      var to = "";
      if (t.tagName === "A") {
        var raw = t.getAttribute("href") || "";
        if (/^(tel|mailto|sms):/i.test(raw)) to = raw.replace(/\s+/g, "");
        else if (t.host === location.host) to = t.pathname + (t.hash || "");
        else to = t.host;
      } else if (t.hasAttribute("data-open-modal")) {
        to = "окно «Позвоните нам»";
      }
      if (!label && !to) return;
      try {
        navigator.sendBeacon("/admin/track.php", JSON.stringify({ p: location.pathname, t: document.title.split(" | ")[0].slice(0, 90), l: label, h: to.slice(0, 160) }));
      } catch (err) { /* statistics are optional */ }
    }, true);
  }
})();
