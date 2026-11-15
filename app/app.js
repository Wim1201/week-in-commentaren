/* De week in commentaren — speler.
 * Leest feed.json (geschreven door scripts/build_episodes.py), speelt de nieuwste
 * aflevering, toont thema's en shownotes en houdt de bediening op het vergrendelscherm bij. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const app = $("app"), audio = $("audio"), scrub = $("scrub");
  const RATES = [1, 1.25, 1.5];
  let episodes = [], current = null;

  const store = {
    get(k, f) { try { return JSON.parse(localStorage.getItem(k)) ?? f; } catch { return f; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* geen opslag */ } },
  };
  const positions = store.get("wic.positions", {});
  const heard = new Set(store.get("wic.heard", []));

  const fmtTime = (s) => {
    s = Math.max(0, Math.floor(s || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };
  const day = (iso, opts = { day: "numeric", month: "long" }) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString("nl-NL", opts);
  const periodText = (ep) => ep.period_start && ep.period_end
    ? `Over ${day(ep.period_start, { weekday: "long", day: "numeric", month: "long" })} tot en met ${day(ep.period_end, { weekday: "long", day: "numeric", month: "long" })}`
    : "Wat de kranten zelf vonden";

  /* ---------- render ---------- */
  function render() {
    const ep = current;
    $("dateline").textContent = `Aflevering van ${day(ep.date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}`;
    $("period").textContent = periodText(ep);
    $("epTitle").textContent = ep.title;
    $("epSummary").textContent = ep.summary || "";
    $("total").textContent = fmtTime(ep.duration);
    $("notes").innerHTML = ep.shownotes_html || "<p>Geen shownotes bij deze aflevering.</p>";
    $("notes").querySelectorAll("a").forEach((a) => { a.target = "_blank"; a.rel = "noopener"; });

    $("ticks").replaceChildren(...ep.chapters.slice(1).map((c) => {
      const s = document.createElement("span");
      s.style.left = `${(c.start / ep.duration) * 100}%`;
      return s;
    }));
    $("chapters").replaceChildren(...ep.chapters.map((c) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.innerHTML = `<span class="at">${fmtTime(c.start)}</span><span class="name"></span>`;
      b.querySelector(".name").textContent = c.title;
      b.addEventListener("click", () => { seek(c.start); if (audio.paused) play(); });
      li.append(b);
      return li;
    }));
    renderArchive();
    progress();
  }

  function renderArchive() {
    $("archive").replaceChildren(...episodes.filter((e) => e !== current).map((ep) => {
      const li = document.createElement("li");
      if (heard.has(ep.id)) li.className = "heard";
      const b = document.createElement("button");
      b.type = "button";
      b.innerHTML = '<span class="day"></span><span class="t"></span><span class="len"></span>';
      b.querySelector(".day").textContent = day(ep.date);
      b.querySelector(".t").textContent = ep.title;
      b.querySelector(".len").textContent = fmtTime(ep.duration);
      b.addEventListener("click", () => { load(ep, true); scrollTo({ top: 0 }); });
      li.append(b);
      return li;
    }));
  }

  function chapterAt(t) {
    let i = 0;
    (current?.chapters || []).forEach((c, k) => { if (t >= c.start) i = k; });
    return i;
  }

  function progress() {
    if (!current) return;
    const t = audio.currentTime, d = current.duration || 1;
    $("now").textContent = fmtTime(t);
    $("fill").style.width = `${Math.min(100, (t / d) * 100)}%`;
    scrub.value = Math.round((t / d) * 1000);
    scrub.setAttribute("aria-valuetext", `${fmtTime(t)} van ${fmtTime(d)}`);
    const idx = chapterAt(t);
    document.querySelectorAll("#chapters li").forEach((li, i) => {
      li.classList.toggle("current", i === idx);
      li.classList.toggle("done", i < idx);
    });
  }

  /* ---------- playback ---------- */
  function load(ep, autoplay = false) {
    current = ep;
    audio.src = ep.audio;
    audio.playbackRate = store.get("wic.rate", 1);
    const resume = positions[ep.id];
    if (resume && resume < ep.duration - 5) {
      audio.addEventListener("loadedmetadata", () => { audio.currentTime = resume; }, { once: true });
    }
    $("play").disabled = false;
    app.dataset.state = "ready";
    render();
    mediaSession();
    if (autoplay) play();
  }
  const play = () => audio.play().catch(() => {});
  function seek(t) {
    if (!current) return;
    audio.currentTime = Math.max(0, Math.min(current.duration - 0.2, t));
    progress();
  }
  function save() {
    if (!current) return;
    positions[current.id] = Math.floor(audio.currentTime);
    store.set("wic.positions", positions);
  }

  function mediaSession() {
    if (!("mediaSession" in navigator) || !current) return;
    navigator.mediaSession.metadata = new MediaMetadata({
      title: current.title, artist: "De week in commentaren", album: periodText(current),
      artwork: [{ src: "img/cover.jpg", sizes: "3000x3000", type: "image/jpeg" },
                { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" }],
    });
    const h = {
      play, pause: () => audio.pause(),
      seekbackward: (d) => seek(audio.currentTime - (d.seekOffset || 15)),
      seekforward: (d) => seek(audio.currentTime + (d.seekOffset || 15)),
      seekto: (d) => seek(d.seekTime),
      previoustrack: () => {
        const i = chapterAt(audio.currentTime), ch = current.chapters;
        seek(audio.currentTime - ch[i].start > 3 ? ch[i].start : ch[Math.max(0, i - 1)].start);
      },
      nexttrack: () => { const n = current.chapters[chapterAt(audio.currentTime) + 1]; if (n) seek(n.start); },
    };
    for (const [a, f] of Object.entries(h)) { try { navigator.mediaSession.setActionHandler(a, f); } catch { /* */ } }
  }

  /* ---------- events ---------- */
  $("play").addEventListener("click", () => (audio.paused ? play() : audio.pause()));
  $("back").addEventListener("click", () => seek(audio.currentTime - 15));
  $("fwd").addEventListener("click", () => seek(audio.currentTime + 15));
  const showRate = (r) => { $("rate").textContent = `${String(r).replace(".", ",")}×`; };
  $("rate").addEventListener("click", () => {
    const next = RATES[(RATES.indexOf(audio.playbackRate) + 1) % RATES.length] || 1;
    audio.playbackRate = next; store.set("wic.rate", next); showRate(next);
  });
  showRate(store.get("wic.rate", 1));
  scrub.addEventListener("input", () => { if (current) seek((scrub.value / 1000) * current.duration); });
  scrub.addEventListener("change", save);

  audio.addEventListener("play", () => { app.classList.add("is-playing"); $("play").setAttribute("aria-label", "Pauzeren"); });
  audio.addEventListener("pause", () => { app.classList.remove("is-playing"); $("play").setAttribute("aria-label", "Afspelen"); save(); });
  audio.addEventListener("timeupdate", () => { progress(); if (Math.floor(audio.currentTime) % 5 === 0) save(); });
  audio.addEventListener("ended", () => {
    heard.add(current.id); store.set("wic.heard", [...heard]);
    positions[current.id] = 0; store.set("wic.positions", positions); renderArchive();
  });
  audio.addEventListener("error", () => {
    $("footnote").textContent = "De audio kon niet worden geladen. Controleer je verbinding en probeer het opnieuw.";
  });
  addEventListener("pagehide", save);

  /* ---------- feed ---------- */
  async function fetchFeed() {
    const res = await fetch(`feed.json?t=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) throw new Error(res.status);
    return (await res.json()).episodes || [];
  }
  async function init() {
    try { episodes = await fetchFeed(); } catch { episodes = []; }
    if (!episodes.length) {
      app.dataset.state = "empty";
      $("epTitle").textContent = "De eerste aflevering verschijnt op zondag";
      return;
    }
    load(episodes[0]);
  }
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || !audio.paused) return;
    try {
      const fresh = await fetchFeed();
      if (fresh.length && (!episodes.length || fresh[0].id !== episodes[0].id)) { episodes = fresh; load(fresh[0]); }
    } catch { /* offline */ }
  });

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  init();
})();
