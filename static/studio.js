/* ClipForge Studio — editor klip ala clipperstudio (preview, layer teks,
   caption karaoke, timeline, skill pack, autosave non-destruktif). */
(function () {
  "use strict";

  const S = {
    open: false,
    jobId: null,
    clipId: null,
    job: null,
    clip: null,
    edit: null,
    loadedRange: [0, 0],
    words: [],
    chunks: [],
    presetKey: "hormozi",
    preset: {},
    audio: [],
    src: null,
    tab: "teks",
    selOv: null,
    playing: false,
    time: 0,
    pendingSeek: null,
    zoom: 1,
    pps: 18,
    raf: 0,
    lastTs: 0,
    fakePlaying: false,
    history: [],
    future: [],
    snapLock: false,
    dirty: false,
    saving: false,
    saveTimer: null,
    pollTimer: null,
    renderPct: 0,
    muted: false,
    hostBuilt: false,
    capSig: "",
    ovSig: "",
    tlSig: "",
    el: {},
  };

  const FONTS = ["Arial", "Impact", "Georgia", "Verdana", "Tahoma",
    "Trebuchet MS", "Inter", "Plus Jakarta Sans"];
  const ANIMS = [["none", "Tanpa animasi"], ["fade", "Fade"], ["pop", "Pop"],
    ["zoom-in", "Zoom in"], ["slide-up", "Geser naik"], ["slide-down", "Geser turun"]];
  const HILITES = [["scale", "Besar + warna"], ["word", "Warna kata"],
    ["box", "Kotak sorot"], ["none", "Tanpa sorot"]];
  const TABS = [["teks", "Teks"], ["caption", "Caption"], ["audio", "Audio"],
    ["skill", "Skill"], ["klip", "Klip"]];

  const IC = {
    back: '<path d="M19 12H5m0 0 6-6m-6 6 6 6"/>',
    close: '<path d="M18 6 6 18M6 6l12 12"/>',
    play: '<path d="M7 4v16l13-8z"/>',
    pause: '<path d="M7 4h4v16H7zM13 4h4v16h-4z"/>',
    undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h9a6 6 0 0 1 0 12h-3"/>',
    redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9h-9a6 6 0 0 0 0 12h3"/>',
    text: '<path d="M4 6h16M12 6v13M8 19h8"/>',
    cap: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h4m3 0h3"/>',
    music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    spark: '<path d="m12 3 2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z"/>',
    clip: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3m-8 0 1 14h8l1-14"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    bolt: '<path d="M13 2 3 14h7l-1 8 10-12h-7l1-8z"/>',
    download: '<path d="M12 3v12m0 0 4-4m-4 4-4-4"/><path d="M5 21h14"/>',
    mute: '<path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="m17 9 5 6m0-6-5 6"/>',
    sound: '<path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M16 8a6 6 0 0 1 0 8"/>',
    zoom: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    check: '<path d="m5 13 4 4L19 7"/>',
    wand: '<path d="m4 20 10-10M14 4l1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/><path d="m18 12 1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/>',
    crop: '<path d="M6 2v14a2 2 0 0 0 2 2h14"/><path d="M2 6h14a2 2 0 0 1 2 2v14"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
    up: '<path d="M12 19V5m0 0-6 6m6-6 6 6"/>',
    down: '<path d="M12 5v14m0 0 6-6m-6 6-6-6"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  };

  /* ------------------------------------------------------------- utilities */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const num = (v, d) => { const n = parseFloat(v); return Number.isFinite(n) ? n : (d || 0); };
  const uid = () => "ov_" + Math.random().toString(36).slice(2, 9);
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const hex = (v) => "#" + String(v || "FFFFFF").replace("#", "").toUpperCase().slice(0, 6);
  const noHex = (v) => String(v || "").replace("#", "").toUpperCase();
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
  const ic = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[name] || ""}</svg>`;

  const toast = (...a) => (window.toast ? window.toast(...a) : console.log(...a));
  const api = (...a) => window.api(...a);

  // status klip -> label + nada warna
  const ST_STATUS = {
    done: ["selesai", "ok"],
    rendering: ["merender", "warn"],
    queued: ["menunggu", ""],
    error: ["gagal", "bad"],
  };
  const statusMeta = (s) => (ST_STATUS[s]
    ? { label: ST_STATUS[s][0], cls: ST_STATUS[s][1] }
    : { label: String(s || ""), cls: "" });

  function fmt(sec) {
    sec = Math.max(0, num(sec));
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    const d = Math.floor((sec - Math.floor(sec)) * 10);
    return `${m}:${String(s).padStart(2, "0")}.${d}`;
  }
  function ts(sec) {
    sec = Math.max(0, num(sec));
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function getPath(obj, path) {
    return path.split(".").reduce((o, k) => (o == null ? o : o[k]), obj);
  }
  function setPath(obj, path, val) {
    const parts = path.split(".");
    let cur = obj;
    for (let i = 0; i < parts.length - 1; i++) {
      if (cur[parts[i]] == null || typeof cur[parts[i]] !== "object") cur[parts[i]] = {};
      cur = cur[parts[i]];
    }
    cur[parts[parts.length - 1]] = val;
  }
  const dur = () => Math.max(0, (S.edit ? S.edit.end : 0) - (S.edit ? S.edit.start : 0));

  /* ------------------------------------------------------------- style base */
  function baseStyle() {
    const p = S.preset || {};
    return {
      font: p.font || "Arial",
      size: num(p.size, 92),
      color: p.primary || "FFFFFF",
      highlight: p.highlight || "FFD400",
      uppercase: p.uppercase !== false,
      bold: p.bold !== false,
      italic: !!p.italic,
      outline: p.outline == null ? 9 : num(p.outline),
      shadow: p.shadow == null ? 2 : num(p.shadow),
      box: !!p.box,
      box_color: p.box_color || "000000",
      box_opacity: p.box_opacity == null ? 55 : num(p.box_opacity),
      position_y: p.position_y == null ? 0.84 : num(p.position_y),
      words: p.words == null ? 4 : num(p.words),
      highlight_mode: p.highlight_mode || "scale",
      anim: p.anim || "pop",
    };
  }
  function eff() {
    return Object.assign({}, baseStyle(), S.edit ? S.edit.style : {});
  }

  /* --------------------------------------------------------------- chunking */
  // Harus sama dengan core/subtitles._cue_words supaya preview = hasil render.
  function cueWords(words, maxWords) {
    const chunks = [];
    let cur = [];
    const emph = /[.!?…]$/;
    for (const w of words) {
      if (cur.length) {
        const gap = num(w.start) - num(cur[cur.length - 1].end);
        const chars = cur.reduce((n, x) => n + String(x.word).length + 1, 0) + String(w.word).length;
        if (cur.length >= maxWords || (num(w.end) - num(cur[0].start)) > 2.6 || gap > 0.7 || chars > 30) {
          chunks.push(cur);
          cur = [];
        }
      }
      cur.push(w);
      if (emph.test(String(w.word || ""))) {
        chunks.push(cur);
        cur = [];
      }
    }
    if (cur.length) chunks.push(cur);
    return chunks;
  }
  function rebuildChunks() {
    const effWords = Math.round(eff().words);
    S.chunks = cueWords(S.words, clamp(effWords, 1, 10));
    S.capSig = "";
  }

  /* ----------------------------------------------------------------- shell */
  function shellHTML() {
    return `
      <header class="st-top">
        <div class="st-left">
          <button class="st-icon" type="button" data-st="close" title="Kembali ke proyek">${ic("back")}</button>
          <div class="st-crumb">
            <span class="st-crumb-proj" id="stProj">Proyek</span>
            <span class="st-sep">/</span>
            <b id="stClipName">Klip</b>
          </div>
        </div>
        <div class="st-actions">
          <span class="st-save" id="stSave"><i></i><span>Semua tersimpan</span></span>
          <button class="st-icon" type="button" data-st="undo" title="Undo (Ctrl+Z)">${ic("undo")}</button>
          <button class="st-icon" type="button" data-st="redo" title="Redo (Ctrl+Shift+Z)">${ic("redo")}</button>
          <a class="st-btn ghost" id="stSrt" href="#" download>${ic("download")} SRT</a>
          <button class="st-btn dark" type="button" data-st="save">${ic("check")} Simpan</button>
          <button class="st-btn primary" type="button" data-st="render" id="stRenderBtn">${ic("bolt")} Render klip</button>
        </div>
      </header>

      <div class="st-body">
        <aside class="st-rail">
          <div class="st-rail-head">
            <span>Klip di proyek ini</span>
            <b id="stClipCount">0</b>
          </div>
          <div class="st-rail-list" id="stRail"></div>
          <button class="st-rail-add" type="button" data-st="close">${ic("back")} Kembali ke proyek</button>
        </aside>

        <main class="st-main">
          <div class="st-canvas">
            <div class="st-stage-wrap">
              <div class="st-stage" id="stStage">
                <video id="stVideo" playsinline preload="auto"></video>
                <img id="stPoster" alt="" />
                <div class="st-grain"></div>
                <div class="st-ovs" id="stOvs"></div>
                <div class="st-cap" id="stCap"></div>
                <div class="st-hook" id="stHook"></div>
                <div class="st-safe"><span></span></div>
                <div class="st-noVideo hidden" id="stNoVideo">
                  <b>Preview video belum siap</b>
                  <p>Klip dari URL perlu potongan video kecil dulu.</p>
                  <button class="st-btn dark" type="button" data-st="prepare">Siapkan preview</button>
                </div>
                <div class="st-badge" id="stBadge"></div>
              </div>
              <div class="st-transport">
                <button class="st-icon round" type="button" data-st="play" id="stPlay">${ic("play")}</button>
                <span class="st-time"><b id="stTime">0:00.0</b> / <span id="stDur">0:00.0</span></span>
                <div class="st-scrub" id="stScrub"><div><i></i></div></div>
                <button class="st-icon" type="button" data-st="mute" id="stMute" title="Suara">${ic("sound")}</button>
                <button class="st-icon" type="button" data-st="previewclip" title="Buka hasil render di tab baru">${ic("eye")}</button>
              </div>
            </div>
          </div>

          <section class="st-tl">
            <div class="st-tl-head">
              <div class="st-tl-title">${ic("clip")} Timeline</div>
              <div class="st-tl-tools">
                <button class="st-icon" type="button" data-st="trimstart" title="Set awal klip di playhead">${ic("up")}<span class="st-mini">Awal</span></button>
                <button class="st-icon" type="button" data-st="trimend" title="Set akhir klip di playhead">${ic("down")}<span class="st-mini">Akhir</span></button>
                <label class="st-zoom" title="Zoom timeline">${ic("zoom")}<input type="range" id="stZoom" min="1" max="8" step="0.5" value="1"></label>
              </div>
            </div>
            <div class="st-tl-body" id="stTl">
              <div class="st-tl-gutter">
                <div class="st-tl-gap"></div>
                <div class="st-tl-lab">${ic("text")} Teks</div>
                <div class="st-tl-lab">${ic("cap")} Caption</div>
                <div class="st-tl-lab">${ic("music")} Audio</div>
              </div>
              <div class="st-tl-scroll" id="stTlScroll">
                <div class="st-tl-inner" id="stTlInner">
                  <div class="st-ruler" id="stRuler"></div>
                  <div class="st-lane" data-lane="ov" id="stLaneOv"></div>
                  <div class="st-lane" data-lane="cap" id="stLaneCap"></div>
                  <div class="st-lane" data-lane="audio" id="stLaneAudio"></div>
                  <div class="st-playhead" id="stHead"><i></i></div>
                </div>
              </div>
            </div>
          </section>
        </main>

        <aside class="st-ins">
          <nav class="st-tabs" id="stTabs">
            ${TABS.map(([k, l]) => `<button type="button" data-tab="${k}" class="${k === "teks" ? "on" : ""}">${l}</button>`).join("")}
          </nav>
          <div class="st-ins-body" id="stIns"></div>
        </aside>
      </div>`;
  }

  function buildShell() {
    const host = $("#studio");
    if (!host) return false;
    host.innerHTML = shellHTML();
    bindShell();
    return true;
  }

  /* --------------------------------------------------------------- open/close */
  async function open(jobId, clipId) {
    if (S.open && S.jobId === jobId && S.clipId === clipId) return;
    if (S.open) await flushSave();
    const host = $("#studio");
    if (!host) return;
    if (!S.hostBuilt) {
      if (!buildShell()) return;
      S.hostBuilt = true;
    }
    host.classList.remove("hidden");
    document.body.classList.add("st-open");
    S.open = true;
    stopPoll();
    try {
      S.jobId = jobId;
      S.job = await api(`/api/jobs/${jobId}`);
      const clips = S.job.clips || [];
      if (!clips.length) throw new Error("Belum ada klip di proyek ini.");
      const target = clips.find((c) => c.id === clipId) || clips[0];
      await selectClip(target.id, { skipSave: true });
      const at = location.hash.match(/[?&]t=([\d.]+)/);
      history.replaceState(null, "", `#studio/${jobId}/${target.id}`);
      startLoop();
      if (at) { S.pendingSeek = num(at[1], 0); seek(S.pendingSeek); }
      const tp = new URLSearchParams(location.search).get("tab");
      if (tp && TABS.some(([k]) => k === tp) && tp !== S.tab) { S.tab = tp; renderInspector(); }
    } catch (e) {
      toast(e.message || "Gagal membuka studio.", true);
      close(true);
    }
  }

  async function close(fromError) {
    if (!S.open && !fromError) return;
    if (S.open && !fromError) await flushSave();
    stopPoll();
    cancelAnimationFrame(S.raf);
    S.raf = 0;
    S.open = false;
    S.playing = false;
    S.jobId = null;
    S.clipId = null;
    S.edit = null;
    S.clip = null;
    S.history = [];
    S.future = [];
    S.src = null;
    S.words = [];
    S.chunks = [];
    const v = $("#stVideo");
    if (v) { try { v.pause(); v.removeAttribute("src"); v.load(); } catch (e) { /* ignore */ } }
    $("#studio")?.classList.add("hidden");
    document.body.classList.remove("st-open");
    if (location.hash.startsWith("#studio")) {
      history.replaceState(null, "", location.pathname + location.search);
    }
  }

  async function selectClip(clipId, opts) {
    if (S.edit && S.dirty && !(opts && opts.skipSave)) await flushSave();
    const job = S.job;
    const clip = (job.clips || []).find((c) => c.id === clipId);
    if (!clip) return;
    S.clipId = clip.id;
    S.clip = clip;
    S.time = 0;
    S.pendingSeek = null;
    S.fakePlaying = false;
    S.playing = false;
    S.selOv = null;
    S.history = [];
    S.future = [];
    S.capSig = "";
    S.ovSig = "";
    S.tlSig = "";
    S.dirty = false;
    S.edit = buildEdit(clip);
    S.loadedRange = [num(clip.start), num(clip.end)];
    setSaveState("saved");
    renderRail();
    renderTop();
    const [words, src, audio] = await Promise.allSettled([
      api(`/api/jobs/${S.jobId}/clips/${clip.id}/words`),
      api(`/api/jobs/${S.jobId}/clips/${clip.id}/source`),
      window.loadAudio ? loadAudio() : Promise.resolve([]),
    ]);
    if (words.status === "fulfilled") {
      const w = words.value;
      S.words = w.words || [];
      S.presetKey = w.preset_key || "hormozi";
      S.preset = w.preset || (window.STATE && STATE.presets && STATE.presets[S.presetKey]) || {};
      if (!S.edit.style || !Object.keys(S.edit.style).length) {
        // tetap pakai preset aktif; tidak menulis override apa pun
      }
    } else {
      S.words = [];
      S.presetKey = (window.STATE && STATE.settings && STATE.settings.render && STATE.settings.render.preset) || "hormozi";
      S.preset = (window.STATE && STATE.presets && STATE.presets[S.presetKey]) || {};
    }
    S.src = src.status === "fulfilled" ? src.value : null;
    if (audio.status === "fulfilled") S.audio = audio.value || [];
    rebuildChunks();
    renderAll();
    loadVideo();
  }

  function buildEdit(clip) {
    return {
      title: clip.title || "",
      hook: clip.hook || "",
      caption: clip.caption || "",
      start: num(clip.start),
      end: num(clip.end),
      overlays: (Array.isArray(clip.overlays) ? clip.overlays : []).map((o) => Object.assign({ id: uid() }, o)),
      style: Object.assign({}, clip.style || {}),
      audio: Object.assign({ file: "", volume: 35, replace: false }, clip.audio || {}),
      smart_crop: clip.smart_crop === undefined ? null : clip.smart_crop,
      cover_at: clip.cover_at == null ? null : num(clip.cover_at),
    };
  }

  /* ------------------------------------------------------------------- rail */
  function renderRail() {
    const rail = $("#stRail");
    if (!rail || !S.job) return;
    const clips = S.job.clips || [];
    $("#stClipCount").textContent = clips.length;
    rail.innerHTML = clips.map((c, i) => {
      const active = c.id === S.clipId;
      const thumb = c.thumb || c.preview;
      const d = Math.max(0, num(c.end) - num(c.start));
      return `<button class="st-rail-item ${active ? "on" : ""}" type="button" data-st="clip" data-id="${esc(c.id)}">
        <span class="st-rail-thumb">${thumb ? `<img src="/media/${esc(thumb)}" alt="" loading="lazy" />` : `<i>${i + 1}</i>`}</span>
        <span class="st-rail-meta">
          <b>${esc(c.title || "Klip " + (i + 1))}</b>
          <span>${d.toFixed(1)} dtk · ★ ${Math.round(num(c.score))}</span>
        </span>
        ${c.status === "done" ? `<span class="st-rail-dot done"></span>` : ""}
        ${active ? `<span class="st-rail-bar"></span>` : ""}
      </button>`;
    }).join("");
  }

  function renderTop() {
    const idx = (S.job.clips || []).findIndex((c) => c.id === S.clipId);
    $("#stProj").textContent = S.job.title || "Proyek";
    $("#stClipName").textContent = `Klip ${idx + 1} · ${S.clip.title || "tanpa judul"}`;
    const srt = $("#stSrt");
    if (srt) srt.href = `/api/jobs/${S.jobId}/clips/${S.clipId}/srt`;
    $("#stDur").textContent = fmt(dur());
    updateRenderBtn();
  }

  /* ------------------------------------------------------------------ stage */
  function stageScale() {
    const stage = $("#stStage");
    return stage ? stage.getBoundingClientRect().height / 1920 : 0.3;
  }

  function renderAll() {
    renderStage();
    renderTimeline(true);
    renderInspector();
    renderTop();
    updateTimeUI();
  }

  function renderStage() {
    renderOverlays();
    renderHook();
    renderCaption(true);
    renderBadge();
  }

  function renderBadge() {
    const b = $("#stBadge");
    if (!b) return;
    const kind = S.src && S.src.kind;
    const label = kind === "rendered" ? "hasil render" : kind === "section" ? "potongan sumber"
      : kind === "source" ? "video sumber" : "tanpa video";
    b.textContent = label;
    b.classList.toggle("warn", !kind || kind === "none");
  }

  function renderOverlays() {
    const wrap = $("#stOvs");
    if (!wrap) return;
    const scale = stageScale();
    const list = S.edit ? S.edit.overlays : [];
    const sig = JSON.stringify(list) + "|" + scale.toFixed(3) + "|" + S.selOv;
    if (sig === S.ovSig) { updateOverlayVisibility(); return; }
    S.ovSig = sig;
    wrap.innerHTML = list.map((o) => {
      const size = num(o.size, 60) * scale;
      const op = clamp(num(o.opacity, 100) / 100, 0.1, 1);
      const color = hex(o.color);
      const outline = num(o.outline, 3) * scale * 0.55;
      const shadow = num(o.shadow, 1) * scale * 0.8;
      const rotate = num(o.rotate, 0);
      const box = o.box
        ? `background:rgba(${rgb(o.box_color)},${clamp(num(o.box_opacity, 55) / 100, 0, 1)});padding:${(size * 0.22).toFixed(1)}px ${(size * 0.34).toFixed(1)}px;border-radius:${(size * 0.18).toFixed(1)}px;`
        : "";
      const textShadow = outline > 0
        ? `text-shadow:${shadow ? `0 ${(shadow * 0.6).toFixed(1)}px ${shadow.toFixed(1)}px rgba(0,0,0,.55),` : ""}-${outline.toFixed(1)}px 0 0 #000,${outline.toFixed(1)}px 0 0 #000,0 -${outline.toFixed(1)}px 0 #000,0 ${outline.toFixed(1)}px 0 #000;`
        : (shadow ? `text-shadow:0 ${(shadow * 0.6).toFixed(1)}px ${shadow.toFixed(1)}px rgba(0,0,0,.55);` : "");
      const anim = o.anim || "fade";
      return `<div class="st-ov ${S.selOv === o.id ? "sel" : ""} anim-${esc(anim)}" data-oid="${esc(o.id)}"
          style="left:${(clamp(num(o.x, 0.5), 0, 1) * 100).toFixed(3)}%;top:${(clamp(num(o.y, 0.6), 0, 1) * 100).toFixed(3)}%;opacity:${op};transform:translate(-50%,-50%) rotate(${rotate}deg);">
        <div class="st-ov-in" contenteditable="false" spellcheck="false"
          style="font-family:${fontStack(o.font)};font-size:${size.toFixed(1)}px;color:${color};font-weight:${o.bold === false ? 400 : 800};font-style:${o.italic ? "italic" : "normal"};${box}${textShadow}">${esc(o.uppercase ? String(o.text || "").toUpperCase() : o.text || "")}</div>
        <div class="st-ov-tools">
          <span class="st-grip" data-grip="nw"></span><span class="st-grip" data-grip="ne"></span>
          <span class="st-grip" data-grip="sw"></span><span class="st-grip" data-grip="se"></span>
          <span class="st-ov-time">${fmt(o.start)}</span>
        </div>
      </div>`;
    }).join("");
    updateOverlayVisibility();
  }

  function rgb(h) {
    const v = noHex(h).padEnd(6, "0");
    return `${parseInt(v.slice(0, 2), 16)},${parseInt(v.slice(2, 4), 16)},${parseInt(v.slice(4, 6), 16)}`;
  }
  function fontStack(name) {
    const n = String(name || "Arial").replace(/["'\\<>]/g, "");
    return `'${n}', Arial, sans-serif`;
  }

  function updateOverlayVisibility() {
    const t = S.time;
    $$("#stOvs .st-ov").forEach((el) => {
      const o = (S.edit.overlays || []).find((x) => x.id === el.dataset.oid);
      const on = !!o && t >= num(o.start) - 0.01 && t <= num(o.end) + 0.01;
      el.classList.toggle("off", !on);
    });
  }

  function renderHook() {
    const el = $("#stHook");
    if (!el) return;
    const hook = String(S.edit.hook || "").trim();
    const visible = hook && S.time <= 3.8 && S.time >= 0;
    el.textContent = hook ? (eff().uppercase ? hook.toUpperCase() : hook) : "";
    el.classList.toggle("off", !visible);
    el.style.fontFamily = fontStack(eff().font);
  }

  function activeChunk(t) {
    for (const c of S.chunks) {
      const s = num(c[0].start) - 0.03;
      const e = num(c[c.length - 1].end) + 0.14;
      if (t >= s && t <= e) return { chunk: c, s, e };
    }
    return null;
  }

  function renderCaption(force) {
    const el = $("#stCap");
    if (!el || !S.edit) return;
    const e = eff();
    const hit = activeChunk(S.time);
    const active = hit ? hit.chunk.reduce((idx, w, i) => (num(w.start) <= S.time + 0.001 ? i : idx), 0) : -1;
    const sig = (hit ? hit.chunk.map((w) => w.word).join(" ") : "") + "|" + active + "|" + JSON.stringify(e);
    if (!force && sig === S.capSig) return;
    S.capSig = sig;
    if (!hit) { el.innerHTML = ""; el.classList.remove("show"); return; }
    el.classList.add("show");
    const scale = stageScale();
    const size = e.size * scale;
    const bottom = (1 - clamp(e.position_y, 0.05, 0.95)) * 100;
    const box = e.box
      ? `background:rgba(${rgb(e.box_color)},${clamp(e.box_opacity / 100, 0, 1)});padding:${(size * 0.18).toFixed(1)}px ${(size * 0.28).toFixed(1)}px;border-radius:${(size * 0.16).toFixed(1)}px;`
      : "";
    const outline = Math.max(0, e.outline * scale * 0.5);
    const shadow = Math.max(0, e.shadow * scale * 0.7);
    const textShadow = outline
      ? `${shadow ? `0 ${shadow.toFixed(1)}px ${shadow.toFixed(1)}px rgba(0,0,0,.5),` : ""}-${outline.toFixed(1)}px 0 0 #000,${outline.toFixed(1)}px 0 0 #000,0 -${outline.toFixed(1)}px 0 #000,0 ${outline.toFixed(1)}px 0 #000;`
      : (shadow ? `0 ${shadow.toFixed(1)}px ${shadow.toFixed(1)}px rgba(0,0,0,.5);` : "");
    const mode = e.highlight_mode;
    const words = hit.chunk.map((w, i) => {
      let text = String(w.word || "");
      if (e.uppercase) text = text.toUpperCase();
      let style = `color:${hex(e.color)};`;
      const on = i === active;
      if (on && mode === "scale") style += `color:${hex(e.highlight)};transform:scale(1.07);`;
      else if (on && mode === "word") style += `color:${hex(e.highlight)};`;
      else if (on && mode === "box") style += `color:#0B1020;background:${hex(e.highlight)};border-radius:${(size * 0.16).toFixed(1)}px;padding:0 ${(size * 0.1).toFixed(1)}px;`;
      return `<span class="st-cw" style="${style}">${esc(text)}</span>`;
    }).join(" ");
    el.innerHTML = `<div class="st-cap-in" style="bottom:${bottom.toFixed(2)}%;font-family:${fontStack(e.font)};font-size:${size.toFixed(1)}px;font-weight:${e.bold === false ? 500 : 800};font-style:${e.italic ? "italic" : "normal"};${box}${textShadow}">${words}</div>`;
    el.classList.toggle("pop", e.anim === "pop");
  }

  /* ------------------------------------------------------------------ video */
  function loadVideo() {
    const v = $("#stVideo");
    const poster = $("#stPoster");
    const none = $("#stNoVideo");
    if (!v || !poster || !none) return;
    const src = S.src;
    const playable = src && src.url;
    v.classList.toggle("hidden", !playable);
    poster.classList.toggle("hidden", !!playable);
    none.classList.toggle("hidden", !!playable);
    if (!playable) {
      try { v.pause(); v.removeAttribute("src"); v.load(); } catch (e) { /* ignore */ }
      const img = src && (src.preview || src.rendered);
      if (img) { poster.src = img; poster.classList.remove("hidden"); }
      else poster.removeAttribute("src");
      S.time = 0;
      updateTimeUI();
      return;
    }
    if (v.dataset.src !== src.url) {
      v.dataset.src = src.url;
      v.src = src.url;
      v.addEventListener("loadedmetadata", () => {
        seek(S.pendingSeek != null ? S.pendingSeek : 0);
        S.pendingSeek = null;
        updateTimeUI();
      }, { once: true });
    }
    v.muted = !!S.muted;
  }

  function videoTime() {
    const v = $("#stVideo");
    if (!v || !S.src || !S.src.url) return S.time;
    return clamp(v.currentTime + num(S.src.offset) - num(S.clip.start), 0, dur());
  }
  function seek(t) {
    t = clamp(num(t), 0, dur());
    S.time = t;
    const v = $("#stVideo");
    if (v && S.src && S.src.url) {
      try { v.currentTime = Math.max(0, t + num(S.clip.start) - num(S.src.offset)); } catch (e) { /* ignore */ }
    }
    updateTimeUI();
  }
  function togglePlay() {
    const v = $("#stVideo");
    if (v && S.src && S.src.url) {
      if (v.paused) { v.play().catch(() => toast("Video tidak bisa diputar.", true)); }
      else v.pause();
      S.playing = !v.paused;
    } else {
      S.fakePlaying = !S.fakePlaying;
      S.playing = S.fakePlaying;
    }
    updatePlayIcon();
  }
  function updatePlayIcon() {
    const b = $("#stPlay");
    if (b) b.innerHTML = S.playing ? ic("pause") : ic("play");
  }

  function startLoop() {
    if (S.raf) cancelAnimationFrame(S.raf);
    S.lastTs = 0;
    const loop = (ts) => {
      if (!S.open) { S.raf = 0; return; }
      const dt = S.lastTs ? Math.min(0.1, (ts - S.lastTs) / 1000) : 0;
      S.lastTs = ts;
      const v = $("#stVideo");
      if (v && S.src && S.src.url) {
        S.playing = !v.paused;
        if (!v.paused) S.time = videoTime();
        if (!v.paused && S.time >= dur() - 0.02) { v.pause(); S.time = dur(); }
      } else if (S.fakePlaying) {
        S.time = Math.min(dur(), S.time + dt);
        if (S.time >= dur()) S.fakePlaying = false;
      }
      updateTimeUI();
      S.raf = requestAnimationFrame(loop);
    };
    S.raf = requestAnimationFrame(loop);
  }

  function updateTimeUI() {
    if (!S.edit) return;
    const d = dur();
    $("#stTime").textContent = fmt(S.time);
    $("#stDur").textContent = fmt(d);
    const scrub = $("#stScrub div i");
    if (scrub) scrub.style.width = `${d ? (S.time / d) * 100 : 0}%`;
    const head = $("#stHead");
    if (head) {
      const x = S.time * S.pps;
      head.style.transform = `translateX(${x.toFixed(1)}px)`;
      head.classList.toggle("off", x < 0 || x > (d * S.pps));
    }
    if (S.playing !== !!(($("#stVideo") || {}).paused === false)) updatePlayIcon();
    $$("#stLaneCap .st-capbar").forEach((b) => {
      const s = num(b.dataset.seek), e = num(b.dataset.end);
      b.classList.toggle("on", S.time >= s - 0.01 && S.time <= e + 0.01);
    });
    renderCaption(false);
    updateOverlayVisibility();
  }

  /* --------------------------------------------------------------- timeline */
  function renderTimeline(force) {
    const inner = $("#stTlInner");
    const scroll = $("#stTlScroll");
    if (!inner || !scroll || !S.edit) return;
    const width = Math.max(280, scroll.clientWidth - 2);
    const d = Math.max(1, dur());
    S.pps = Math.max(6, (width / d) * S.zoom);
    const sig = [d, S.zoom, width, JSON.stringify(S.edit.overlays), S.words.length,
      S.edit.audio && S.edit.audio.file, Math.round(eff().words)].join("|");
    if (!force && sig === S.tlSig) return;
    S.tlSig = sig;

    // Ruler
    const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120];
    let step = steps.find((s) => s * S.pps >= 54) || 120;
    const ruler = $("#stRuler");
    let ticks = "";
    for (let t = 0; t <= d + 0.001; t += step) {
      const major = Math.abs(t / step - Math.round(t / step)) < 0.001;
      ticks += `<span class="st-tick ${major ? "major" : ""}" style="left:${(t * S.pps).toFixed(1)}px"><i></i><b>${ts(t)}</b></span>`;
    }
    ruler.innerHTML = ticks;

    const lane = (id, html) => { const el = $(id); if (el) el.innerHTML = html; };

    lane("#stLaneOv", (S.edit.overlays || []).map((o) => {
      const left = num(o.start) * S.pps;
      const w = Math.max(12, (num(o.end) - num(o.start)) * S.pps);
      return `<div class="st-bar ov ${S.selOv === o.id ? "sel" : ""}" data-bar="ov" data-oid="${esc(o.id)}"
        style="left:${left.toFixed(1)}px;width:${w.toFixed(1)}px">
        <span class="st-bar-edge l"></span>
        <span class="st-bar-text">${esc(o.text || "Teks")}</span>
        <span class="st-bar-edge r"></span>
      </div>`;
    }).join(""));

    rebuildChunks();
    lane("#stLaneCap", S.chunks.map((c, i) => {
      const s = num(c[0].start), e = num(c[c.length - 1].end) + 0.14;
      return `<div class="st-capbar" style="left:${(s * S.pps).toFixed(1)}px;width:${Math.max(6, ((e - s) * S.pps)).toFixed(1)}px" data-seek="${s.toFixed(2)}" data-end="${e.toFixed(2)}" title="${esc(c.map((w) => w.word).join(" "))}"></div>`;
    }).join(""));

    const music = S.edit.audio && S.edit.audio.file;
    lane("#stLaneAudio", music
      ? `<div class="st-bar audio" style="left:0;width:${(d * S.pps).toFixed(1)}px"><span class="st-bar-text">${ic("music")} ${esc(fileName(music))}</span></div>`
      : "");

    const innerW = Math.max(width, d * S.pps + 8);
    inner.style.width = `${innerW}px`;
    updateTimeUI();
  }

  function fileName(p) {
    return String(p || "").split("/").pop();
  }

  function timelineTimeAt(clientX) {
    const inner = $("#stTlInner");
    const scroll = $("#stTlScroll");
    if (!inner || !scroll) return 0;
    const r = inner.getBoundingClientRect();
    return clamp((clientX - r.left) / S.pps, 0, dur());
  }

  /* -------------------------------------------------------------- inspector */
  function renderInspector() {
    const host = $("#stIns");
    if (!host || !S.edit) return;
    $$("#stTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === S.tab));
    if (S.tab === "teks") host.innerHTML = teksPanel();
    else if (S.tab === "caption") host.innerHTML = captionPanel();
    else if (S.tab === "audio") host.innerHTML = audioPanel();
    else if (S.tab === "skill") host.innerHTML = skillPanel();
    else host.innerHTML = clipPanel();
    enhanceNative();
  }

  function row(label, ctl, hint) {
    return `<label class="st-row"><span class="st-row-t">${label}</span><div class="st-row-c">${ctl}</div>${hint ? `<em>${hint}</em>` : ""}</label>`;
  }
  // label di kiri, kontrol di kanan — supaya inspector tidak memanjang ke bawah
  function rowIn(label, ctl) {
    return `<label class="st-row inl"><span class="st-row-t">${label}</span><div class="st-row-c">${ctl}</div></label>`;
  }
  function range(k, min, max, step, v, suffix) {
    return `<div class="st-range"><input type="range" data-k="${k}" data-kind="num" min="${min}" max="${max}" step="${step}" value="${v}"><b data-out="${k}" data-suffix="${suffix || ""}">${round(v)}${suffix || ""}</b></div>`;
  }
  function round(v) { return Math.round(num(v) * 100) / 100; }
  function color(k, v) {
    return `<div class="st-color"><input type="color" data-k="${k}" data-kind="color" value="${hex(v)}"><span data-out="${k}">${noHex(v)}</span></div>`;
  }
  function sw(k, on, label) {
    return `<label class="st-sw"><input type="checkbox" data-k="${k}" data-kind="bool" ${on ? "checked" : ""}><span></span>${esc(label)}</label>`;
  }
  function sel(k, value, options) {
    return `<select class="st-sel" data-k="${k}" data-kind="str">${options.map(([v, l]) =>
      `<option value="${esc(v)}" ${String(value) === String(v) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  }

  function teksPanel() {
    const list = S.edit.overlays;
    const o = list.find((x) => x.id === S.selOv) || null;
    const head = `<div class="st-ins-head"><div><h3>Layer teks</h3><p>Teks bebas di atas video. Geser di preview.</p></div>
      <button class="st-btn dark sm" type="button" data-st="add-ov">${ic("plus")} Teks</button></div>`;
    if (!list.length) {
      return head + `<div class="st-empty">${ic("text")}<b>Belum ada teks</b><p>Tambahkan judul, meme, atau penekanan kata.</p>
        <button class="st-btn dark" type="button" data-st="add-ov">${ic("plus")} Tambah teks pertama</button></div>`;
    }
    const tabs = list.map((x, i) => `<button type="button" class="st-layer ${x.id === S.selOv ? "on" : ""}" data-st="sel-ov" data-oid="${esc(x.id)}">
      ${ic("text")}<span>${esc((x.text || "").slice(0, 18) || "Teks " + (i + 1))}</span></button>`).join("");
    if (!o) {
      return head + `<div class="st-layer-list">${tabs}</div>
        <p class="st-note">Pilih layer untuk mengatur gaya, atau klik teks di preview.</p>`;
    }
    const pos = [
      ["0.08", "0.10"], ["0.5", "0.10"], ["0.92", "0.10"],
      ["0.08", "0.5"], ["0.5", "0.5"], ["0.92", "0.5"],
      ["0.08", "0.88"], ["0.5", "0.88"], ["0.92", "0.88"],
    ];
    const gx = num(o.x, 0.5), gy = num(o.y, 0.6);
    const near = pos.reduce((best, p, i) => {
      const d = Math.hypot(gx - +p[0], gy - +p[1]);
      return d < best.d ? { i, d } : best;
    }, { i: 0, d: 9 }).i;
    const grid = pos.map(([x, y], i) => `<button type="button" class="st-pos ${i === near ? "on" : ""}"
      data-st="align-ov" data-x="${x}" data-y="${y}" title="Posisi ${i + 1}"></button>`).join("");
    return head + `
      <div class="st-layer-list">${tabs}</div>
      <div class="st-sec">
        <div class="st-sec-h">Teks</div>
        <textarea class="st-ta" rows="2" maxlength="400" data-k="ov.text" data-kind="str" data-oid="${esc(o.id)}">${esc(o.text || "")}</textarea>
        <div class="st-split">
          ${row("Mulai", `<input class="st-in" type="number" step="0.1" min="0" max="${dur().toFixed(1)}" data-k="ov.start" data-kind="num" data-oid="${esc(o.id)}" value="${round(o.start || 0)}">`)}
          ${row("Selesai", `<input class="st-in" type="number" step="0.1" min="0" max="${dur().toFixed(1)}" data-k="ov.end" data-kind="num" data-oid="${esc(o.id)}" value="${round(o.end || 3)}">`)}
        </div>
        <div class="st-pos-grid">${grid}</div>
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Tipografi</div>
        ${rowIn("Font", sel("ov.font", o.font || "Arial", FONTS.map((f) => [f, f])))}
        ${rowIn("Ukuran", range("ov.size", 16, 220, 1, num(o.size, 64), " px"))}
        ${rowIn("Warna", color("ov.color", o.color || "FFFFFF"))}
        ${rowIn("Opasitas", range("ov.opacity", 10, 100, 1, num(o.opacity, 100), "%"))}
        <div class="st-sw-row">${sw("ov.bold", o.bold !== false, "Tebal")}${sw("ov.italic", !!o.italic, "Miring")}${sw("ov.uppercase", !!o.uppercase, "KAPITAL")}</div>
        ${rowIn("Outline", range("ov.outline", 0, 16, 1, num(o.outline, 3), " px"))}
        ${rowIn("Rotasi", range("ov.rotate", -180, 180, 1, num(o.rotate, 0), "°"))}
        ${rowIn("Animasi", sel("ov.anim", o.anim || "fade", ANIMS))}
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Kotak latar</div>
        ${sw("ov.box", !!o.box, "Pakai kotak")}
        ${rowIn("Warna kotak", color("ov.box_color", o.box_color || "000000"))}
        ${rowIn("Transparansi", range("ov.box_opacity", 0, 100, 1, num(o.box_opacity, 55), "%"))}
      </div>
      <div class="st-ins-foot">
        <button class="st-btn ghost" type="button" data-st="dup-ov">${ic("copy")} Duplikat</button>
        <button class="st-btn danger" type="button" data-st="del-ov">${ic("trash")} Hapus teks</button>
      </div>`;
  }

  function captionPanel() {
    const e = eff();
    const presets = Object.entries((window.STATE && STATE.presets) || {});
    const chips = presets.map(([k, p]) =>
      `<button type="button" class="st-preset ${k === S.presetKey ? "on" : ""}" data-st="preset" data-key="${esc(k)}">
        <i style="background:${hex(p.highlight)}"></i>${esc(p.label || k)}</button>`).join("");
    return `<div class="st-ins-head"><div><h3>Gaya caption</h3><p>Karaoke otomatis mengikuti ucapan.</p></div></div>
      <div class="st-sec">
        <div class="st-sec-h">Preset</div>
        <div class="st-presets">${chips}</div>
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Tipografi</div>
        ${rowIn("Font", sel("style.font", e.font, FONTS.map((f) => [f, f])))}
        ${rowIn("Ukuran", range("style.size", 36, 180, 1, e.size, " px"))}
        ${rowIn("Warna teks", color("style.color", e.color))}
        <div class="st-sw-row">${sw("style.uppercase", e.uppercase, "KAPITAL")}${sw("style.bold", e.bold !== false, "Tebal")}${sw("style.italic", e.italic, "Miring")}</div>
        ${rowIn("Outline", range("style.outline", 0, 24, 1, e.outline, " px"))}
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Sorotan kata</div>
        ${rowIn("Cara menyorot", sel("style.highlight_mode", e.highlight_mode, HILITES))}
        ${rowIn("Warna sorotan", color("style.highlight", e.highlight))}
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Kotak latar</div>
        ${sw("style.box", e.box, "Pakai kotak")}
        ${rowIn("Warna kotak", color("style.box_color", e.box_color))}
        ${rowIn("Transparansi", range("style.box_opacity", 0, 100, 1, e.box_opacity, "%"))}
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Tampilan</div>
        ${rowIn("Kata per baris", range("style.words", 1, 10, 1, e.words, " kata"))}
        ${rowIn("Posisi vertikal", range("style.position_y", 0.05, 0.95, 0.01, e.position_y, ""))}
        ${rowIn("Animasi", sel("style.anim", e.anim, [["none", "Tanpa"], ["fade", "Fade"], ["pop", "Pop"]]))}
        <p class="st-note">Posisi 0 = paling bawah, 1 = paling atas.</p>
      </div>
      <div class="st-ins-foot">
        <button class="st-btn ghost" type="button" data-st="reset-style">${ic("undo")} Reset ke preset</button>
      </div>`;
  }

  function audioPanel() {
    const a = S.edit.audio || {};
    const items = S.audio || [];
    const opts = [`<option value="">Tanpa musik</option>`].concat(items.map((x) =>
      `<option value="${esc(x.file)}" ${x.file === a.file ? "selected" : ""}>${esc(x.name)}</option>`)).join("");
    return `<div class="st-ins-head"><div><h3>Audio</h3><p>Musik latar di-loop mengikuti klip.</p></div></div>
      <div class="st-sec">
        ${rowIn("Musik latar", `<select class="st-sel" data-k="audio.file" data-kind="str">${opts}</select>`)}
        ${rowIn("Volume musik", range("audio.volume", 0, 200, 1, num(a.volume, 35), "%"))}
        ${sw("audio.replace", !!a.replace, "Ganti suara asli (tanpa narasi)")}
        <div class="st-upload">
          <input type="file" id="stAudioFile" accept="audio/*" hidden>
          <button class="st-btn ghost" type="button" data-st="pick-audio">${ic("plus")} Unggah musik</button>
          <button class="st-btn danger ghost" type="button" data-st="del-audio" ${a.file ? "" : "disabled"}>${ic("trash")} Hapus file</button>
          <span class="st-note">${items.length} file di pustaka</span>
        </div>
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Catatan</div>
        <p class="st-note">Suara asli dinormalisasi ke −14 LUFS. Aktifkan “ganti suara asli” kalau ingin musik saja.</p>
      </div>`;
  }

  function skillPanel() {
    const smart = S.edit.smart_crop === null
      ? (window.STATE && STATE.settings && STATE.settings.render && STATE.settings.render.smart_crop !== false)
      : !!S.edit.smart_crop;
    const hook = String(S.edit.hook || "").trim();
    const captionReady = S.words.length > 0;
    return `<div class="st-ins-head"><div><h3>Skill Packs</h3><p>Alat bantu lokal, satu klik.</p></div>
      <span class="st-pill">${ic("spark")} lokal</span></div>
      <div class="st-skill">
        <div class="st-skill-ic">${ic("crop")}</div>
        <div class="st-skill-body">
          <b>Auto Reframe</b>
          <p>Ikuti pembicara saat crop 9:16. Matikan untuk crop tengah.</p>
          <label class="st-sw"><input type="checkbox" id="stReframe" ${smart ? "checked" : ""}><span></span>${smart ? "Aktif" : "Nonaktif"}</label>
        </div>
      </div>
      <div class="st-skill">
        <div class="st-skill-ic">${ic("wand")}</div>
        <div class="st-skill-body">
          <b>Smart Hook</b>
          <p>Ambil kalimat pembuka paling kuat dari transkrip.</p>
          <div class="st-skill-out">${hook ? `“${esc(hook)}”` : "<i>Belum ada hook.</i>"}</div>
          <button class="st-btn dark sm" type="button" data-st="skill-hook" ${captionReady ? "" : "disabled"}>${ic("spark")} Buat hook</button>
        </div>
      </div>
      <div class="st-skill">
        <div class="st-skill-ic">${ic("image")}</div>
        <div class="st-skill-body">
          <b>Smart Cover</b>
          <p>Pakai frame di playhead sebagai cover klip.</p>
          <div class="st-skill-out">${S.edit.cover_at == null ? "<i>Otomatis (30% durasi)</i>" : `Frame ${fmt(S.edit.cover_at)}`}</div>
          <div class="st-skill-row">
            <button class="st-btn ghost sm" type="button" data-st="cover-here">${ic("image")} Pakai playhead</button>
            <button class="st-btn ghost sm" type="button" data-st="cover-auto">Otomatis</button>
          </div>
        </div>
      </div>
      <div class="st-skill">
        <div class="st-skill-ic">${ic("cap")}</div>
        <div class="st-skill-body">
          <b>Smart Caption</b>
          <p>Rapikan caption: kapital, 3 kata, sorot per kata.</p>
          <button class="st-btn dark sm" type="button" data-st="skill-caption">${ic("wand")} Terapkan</button>
        </div>
      </div>
      <p class="st-note">Semua skill berjalan di komputer ini. Tidak ada unggahan ke cloud.</p>`;
  }

  function clipPanel() {
    const c = S.clip || {};
    const done = c.status === "done" && c.file;
    return `<div class="st-ins-head"><div><h3>Info klip</h3><p>Rentang, teks, dan hasil render.</p></div>
      ${c.status ? `<span class="st-pill ${statusMeta(c.status).cls}">${esc(statusMeta(c.status).label)}</span>` : ""}</div>
      <div class="st-sec">
        ${row("Judul", `<input class="st-in" type="text" maxlength="160" data-k="title" data-kind="str" value="${esc(S.edit.title)}">`)}
        ${row("Hook", `<input class="st-in" type="text" maxlength="160" data-k="hook" data-kind="str" value="${esc(S.edit.hook)}">`)}
        ${row("Koreksi teks", `<textarea class="st-ta" rows="4" maxlength="2000" data-k="caption" data-kind="str" placeholder="Kosongkan untuk pakai transkrip otomatis">${esc(S.edit.caption)}</textarea>`)}
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Rentang</div>
        <div class="st-split">
          ${row("Mulai", `<input class="st-in" type="number" step="0.1" min="0" data-k="start" data-kind="num" value="${round(S.edit.start)}">`)}
          ${row("Akhir", `<input class="st-in" type="number" step="0.1" min="0" data-k="end" data-kind="num" value="${round(S.edit.end)}">`)}
        </div>
        <div class="st-trims">
          <button class="st-btn ghost sm" type="button" data-st="trimstart">${ic("up")} Awal = playhead</button>
          <button class="st-btn ghost sm" type="button" data-st="trimend">${ic("down")} Akhir = playhead</button>
        </div>
        <p class="st-note">Durasi ${dur().toFixed(1)} dtk. Perubahan rentang membuat hasil render lama gugur.</p>
      </div>
      <div class="st-sec">
        <div class="st-sec-h">Hasil</div>
        ${done
          ? `<a class="st-btn" href="/media/${esc(c.file)}" download>${ic("download")} Unduh MP4</a>`
          : `<div class="st-render-state"><div class="st-prog"><i style="width:${num(c.progress, 0)}%"></i></div><span>${c.status === "rendering" ? `Merender ${Math.round(num(c.progress))}%` : "Belum dirender dengan pengaturan ini"}</span></div>`}
        <div class="st-split">
          <button class="st-btn dark" type="button" data-st="save">${ic("check")} Simpan</button>
          <button class="st-btn primary" type="button" data-st="render">${ic("bolt")} Render</button>
        </div>
        ${c.error ? `<p class="st-err">${esc(c.error)}</p>` : ""}
      </div>
      <div class="st-ins-foot">
        <button class="st-btn danger" type="button" data-st="del-clip">${ic("trash")} Hapus klip</button>
      </div>`;
  }

  function enhanceNative() {
    // Slider mengisi angka di sebelahnya (dipanggil juga saat input).
    $$("#stIns .st-range input[type=range]").forEach((el) => {
      const out = el.parentElement.querySelector("[data-out]");
      if (out) out.textContent = round(el.value) + (out.dataset.suffix || "");
    });
  }

  /* --------------------------------------------------------------- state ops */
  function markDirty() {
    S.dirty = true;
    setSaveState("dirty");
    clearTimeout(S.saveTimer);
    S.saveTimer = setTimeout(() => { flushSave(); }, 900);
    updateRenderBtn();
  }

  function setSaveState(kind) {
    const el = $("#stSave");
    if (!el) return;
    el.className = "st-save " + kind;
    const label = el.querySelector("span");
    if (label) label.textContent = kind === "saving" ? "Menyimpan…" : kind === "dirty"
      ? "Belum disimpan" : kind === "error" ? "Gagal menyimpan" : "Tersimpan";
  }

  function snapshot() {
    if (!S.edit) return;
    S.history.push(JSON.stringify(S.edit));
    if (S.history.length > 80) S.history.shift();
    S.future = [];
  }
  function applyEdit(data) {
    const keepId = S.clipId;
    S.edit = data;
    if (!S.edit.overlays.some((o) => o.id === S.selOv)) S.selOv = null;
    rebuildChunks();
    S.ovSig = "";
    S.capSig = "";
    S.tlSig = "";
    renderStage();
    renderTimeline(true);
    renderInspector();
    renderTop();
    markDirty();
    return keepId;
  }
  function undo() {
    if (!S.history.length) return toast("Tidak ada yang bisa di-undo.");
    S.future.push(JSON.stringify(S.edit));
    applyEdit(JSON.parse(S.history.pop()));
  }
  function redo() {
    if (!S.future.length) return toast("Tidak ada yang bisa di-redo.");
    S.history.push(JSON.stringify(S.edit));
    applyEdit(JSON.parse(S.future.pop()));
  }

  function patchJobClip(clip) {
    if (!S.job || !clip) return;
    const arr = S.job.clips || [];
    const i = arr.findIndex((c) => c.id === clip.id);
    if (i >= 0) arr[i] = Object.assign({}, arr[i], clip);
    if (clip.id === S.clipId) S.clip = arr[i];
  }

  async function flushSave() {
    clearTimeout(S.saveTimer);
    S.saveTimer = null;
    if (!S.dirty || !S.edit || !S.jobId || !S.clipId) return true;
    const payload = {
      title: S.edit.title,
      hook: S.edit.hook,
      caption: S.edit.caption,
      start: S.edit.start,
      end: S.edit.end,
      overlays: S.edit.overlays,
      style: S.edit.style,
      audio: S.edit.audio,
      cover_at: S.edit.cover_at,
      smart_crop: S.edit.smart_crop,
      invalidate: false,
    };
    const rangeChanged = Math.abs(num(S.edit.start) - S.loadedRange[0]) > 0.001
      || Math.abs(num(S.edit.end) - S.loadedRange[1]) > 0.001;
    try {
      S.saving = true;
      setSaveState("saving");
      const res = await api(`/api/jobs/${S.jobId}/clips/${S.clipId}`, {
        method: "PATCH", body: JSON.stringify(payload),
      });
      patchJobClip(res.clip);
      S.dirty = false;
      S.saving = false;
      setSaveState("saved");
      if (rangeChanged) {
        S.loadedRange = [num(S.edit.start), num(S.edit.end)];
        try {
          const w = await api(`/api/jobs/${S.jobId}/clips/${S.clipId}/words`);
          S.words = w.words || [];
          S.presetKey = w.preset_key || S.presetKey;
          S.preset = w.preset || S.preset;
          rebuildChunks();
          S.capSig = "";
          renderStage();
          renderTimeline(true);
          renderTop();
        } catch (e) { /* preview saja */ }
      }
      return true;
    } catch (e) {
      S.saving = false;
      setSaveState("error");
      toast(e.message || "Gagal menyimpan.", true);
      return false;
    }
  }

  /* ----------------------------------------------------------------- render */
  async function renderThis() {
    if (S.playing) togglePlay();
    if (!(await flushSave())) return;
    const cfg = (window.STATE && STATE.settings && STATE.settings.render) || {};
    const body = {
      clip_ids: [S.clipId],
      preset: S.presetKey,
      layout: cfg.layout || "crop",
      width: cfg.width,
      height: cfg.height,
      fps: cfg.fps,
      crf: cfg.crf,
      hook: cfg.hook !== false,
      smart_crop: S.edit.smart_crop === null ? cfg.smart_crop !== false : !!S.edit.smart_crop,
      watermark_text: cfg.watermark_text || "",
      watermark_pos: cfg.watermark_pos || "top-right",
      watermark_opacity: cfg.watermark_opacity,
      watermark_image: cfg.watermark_image || "",
      logo_scale: cfg.logo_scale,
      logo_pos: cfg.logo_pos,
    };
    try {
      $("#stRenderBtn").disabled = true;
      $("#stRenderBtn").innerHTML = `${ic("bolt")} Menyiapkan…`;
      await api(`/api/jobs/${S.jobId}/render`, { method: "POST", body: JSON.stringify(body) });
      toast("Render dimulai. Kamu bisa lanjut mengedit.");
      pollRender();
    } catch (e) {
      toast(e.message, true);
      updateRenderBtn();
    }
  }

  function updateRenderBtn() {
    const b = $("#stRenderBtn");
    if (!b || !S.clip) return;
    if (S.clip.status === "rendering") {
      b.disabled = true;
      b.innerHTML = `${ic("bolt")} ${Math.round(num(S.clip.progress))}%`;
      return;
    }
    b.disabled = false;
    b.innerHTML = `${ic("bolt")} Render klip`;
  }

  function pollRender() {
    stopPoll();
    const step = async () => {
      if (!S.open) return;
      try {
        const job = await api(`/api/jobs/${S.jobId}`);
        S.job = job;
        const clip = (job.clips || []).find((c) => c.id === S.clipId);
        if (clip) {
          S.clip = clip;
          const was = S.clip;
          patchJobClip(clip);
          updateRenderBtn();
          renderRail();
          if (S.tab === "klip") renderInspector();
          if (clip.status === "done" && clip.file) {
            // Muat ulang sumber supaya hasil render bisa diputar di studio.
            api(`/api/jobs/${S.jobId}/clips/${S.clipId}/source`).then((src) => {
              S.src = src;
              loadVideo();
              renderBadge();
            }).catch(() => {});
            stopPoll();
            toast("Render selesai.");
            return;
          }
          if (clip.status === "error") {
            stopPoll();
            toast(clip.error || "Render gagal.", true);
            renderInspector();
            return;
          }
          if (clip.progress != null) S.renderPct = clip.progress;
        }
        if (!(job.clips || []).some((c) => c.status === "rendering")) { stopPoll(); return; }
        S.pollTimer = setTimeout(step, 1500);
      } catch (e) { stopPoll(); }
    };
    S.pollTimer = setTimeout(step, 800);
  }
  function stopPoll() {
    if (S.pollTimer) clearTimeout(S.pollTimer);
    S.pollTimer = null;
  }

  /* --------------------------------------------------------------- gestures */
  function beginOverlayDrag(e, ov, mode) {
    const stage = $("#stStage");
    if (!stage) return;
    e.preventDefault();
    e.stopPropagation();
    S.selOv = ov.id;
    renderOverlays();
    renderInspector();
    renderTimeline(true);
    snapshot();
    const rect = stage.getBoundingClientRect();
    const startX = num(ov.x, 0.5), startY = num(ov.y, 0.6), startSize = num(ov.size, 64);
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    const cx = startX, cy = startY;
    const dist0 = Math.hypot(px - cx, py - cy) || 0.01;
    const el = e.target.closest(".st-ov");
    if (el) el.classList.add("dragging");
    const move = (ev) => {
      const nx = (ev.clientX - rect.left) / rect.width;
      const ny = (ev.clientY - rect.top) / rect.height;
      if (mode === "resize") {
        const d = Math.hypot(nx - cx, ny - cy);
        ov.size = clamp(startSize * (d / dist0), 16, 220);
      } else {
        let x = startX + (nx - px);
        let y = startY + (ny - py);
        if (Math.abs(x - 0.5) < 0.018) x = 0.5;
        if (Math.abs(x - 0.08) < 0.018) x = 0.08;
        if (Math.abs(x - 0.92) < 0.018) x = 0.92;
        if (Math.abs(y - 0.5) < 0.018) y = 0.5;
        if (Math.abs(y - 0.1) < 0.018) y = 0.1;
        if (Math.abs(y - 0.88) < 0.018) y = 0.88;
        ov.x = clamp(x, 0.02, 0.98);
        ov.y = clamp(y, 0.02, 0.98);
      }
      S.ovSig = "";
      renderOverlays();
      if (mode === "resize") renderInspector();
    };
    const up = () => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      if (el) el.classList.remove("dragging");
      markDirty();
      renderInspector();
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  }

  function beginBarDrag(e, ov) {
    const bar = e.target.closest(".st-bar");
    if (!bar) return;
    const edge = e.target.closest(".st-bar-edge");
    e.preventDefault();
    e.stopPropagation();
    S.selOv = ov.id;
    renderOverlays();
    renderInspector();
    renderTimeline(true);
    snapshot();
    const mode = edge ? (edge.classList.contains("l") ? "left" : "right") : "move";
    const startT = num(ov.start), endT = num(ov.end);
    const baseT = timelineTimeAt(e.clientX);
    const move = (ev) => {
      const t = timelineTimeAt(ev.clientX);
      const delta = t - baseT;
      if (mode === "move") {
        const len = endT - startT;
        let s = clamp(startT + delta, 0, Math.max(0, dur() - 0.3));
        let en = Math.min(dur(), s + len);
        if (en - s < 0.3) { s = Math.max(0, en - 0.3); }
        ov.start = round(s);
        ov.end = round(en);
      } else if (mode === "left") {
        ov.start = round(clamp(startT + delta, 0, endT - 0.3));
      } else {
        ov.end = round(clamp(endT + delta, startT + 0.3, dur()));
      }
      S.tlSig = "";
      S.ovSig = "";
      renderTimeline(true);
      renderOverlays();
      if (S.tab === "teks") renderInspector();
    };
    const up = () => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      markDirty();
      renderInspector();
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  }

  function bindShell() {
    const host = $("#studio");

    host.addEventListener("click", (e) => {
      const t = e.target.closest("[data-st],[data-tab],[data-lane],[data-seek]");
      if (!t) return;
      if (t.dataset.tab) {
        S.tab = t.dataset.tab;
        renderInspector();
        return;
      }
      if (t.dataset.seek) { seek(num(t.dataset.seek)); return; }
      if (t.dataset.lane) { seek(timelineTimeAt(e.clientX)); return; }
      const act = t.dataset.st;
      if (!act) return;
      if (act === "close") { close(); return; }
      if (act === "play") { togglePlay(); return; }
      if (act === "mute") {
        S.muted = !S.muted;
        const v = $("#stVideo");
        if (v) v.muted = !!S.muted;
        $("#stMute").innerHTML = S.muted ? ic("mute") : ic("sound");
        return;
      }
      if (act === "previewclip") {
        if (!S.src || !S.src.rendered) return toast("Klip ini belum dirender.", true);
        window.open(S.src.rendered, "_blank", "noopener");
        return;
      }
      if (act === "save") { flushSave().then((ok) => ok && toast("Perubahan tersimpan.")); return; }
      if (act === "render") { renderThis(); return; }
      if (act === "undo") { undo(); return; }
      if (act === "redo") { redo(); return; }
      if (act === "clip") { selectClip(t.dataset.id); return; }
      if (act === "add-ov") { addOverlay(); return; }
      if (act === "sel-ov") { S.selOv = t.dataset.oid; renderOverlays(); renderInspector(); renderTimeline(true); return; }
      if (act === "del-ov") { deleteOverlay(); return; }
      if (act === "dup-ov") { duplicateOverlay(); return; }
      if (act === "align-ov") {
        const o = currentOverlay(); if (!o) return;
        snapshot();
        o.x = num(t.dataset.x); o.y = num(t.dataset.y);
        S.ovSig = "";
        renderOverlays(); renderInspector(); markDirty();
        return;
      }
      if (act === "preset") { applyPreset(t.dataset.key); return; }
      if (act === "reset-style") {
        snapshot();
        S.edit.style = {};
        S.ovSig = ""; S.capSig = ""; S.tlSig = "";
        renderStage(); renderInspector(); markDirty();
        return;
      }
      if (act === "skill-hook") { smartHook(); return; }
      if (act === "skill-caption") { smartCaption(); return; }
      if (act === "cover-here") {
        snapshot();
        S.edit.cover_at = round(S.time);
        renderInspector(); markDirty();
        return;
      }
      if (act === "cover-auto") {
        snapshot();
        S.edit.cover_at = null;
        renderInspector(); markDirty();
        return;
      }
      if (act === "trimstart") {
        if (!S.edit) return;
        snapshot();
        S.edit.start = round(Math.max(0, Math.min(num(S.edit.start) + S.time, num(S.edit.end) - 2)));
        renderTop(); renderTimeline(true); renderInspector(); markDirty();
        return;
      }
      if (act === "trimend") {
        if (!S.edit) return;
        snapshot();
        S.edit.end = round(Math.max(num(S.edit.start) + 2, Math.min(num(S.edit.start) + S.time, num(S.edit.end) + 60)));
        renderTop(); renderTimeline(true); renderInspector(); markDirty();
        return;
      }
      if (act === "pick-audio") { $("#stAudioFile")?.click(); return; }
      if (act === "del-audio") { removeAudio(); return; }
      if (act === "del-clip") { deleteClip(); return; }
      if (act === "prepare") { preparePreview(); return; }
    });

    host.addEventListener("input", (e) => {
      const el = e.target.closest("[data-k]");
      const reframe = e.target.closest("#stReframe");
      if (reframe) {
        snapshot();
        S.edit.smart_crop = reframe.checked;
        const lab = reframe.parentElement;
        if (lab) lab.lastChild.textContent = reframe.checked ? "Aktif" : "Nonaktif";
        markDirty();
        return;
      }
      if (!el) return;
      if (!S.edit) return;
      const k = el.dataset.k;
      const kind = el.dataset.kind || "str";
      let val = el.value;
      if (kind === "num") val = num(el.value);
      else if (kind === "color") val = noHex(el.value);
      else if (kind === "bool") val = el.checked;

      if (!S.snapLock) { snapshot(); S.snapLock = true; }

      if (k.startsWith("ov.")) {
        const o = currentOverlay();
        if (!o) return;
        o[k.slice(3)] = val;
        if (k === "ov.start" || k === "ov.end") {
          if (num(o.end) - num(o.start) < 0.2) {
            if (k === "ov.start") o.end = round(num(o.start) + 0.2);
            else o.start = round(Math.max(0, num(o.end) - 0.2));
          }
          S.tlSig = "";
          renderTimeline(true);
        }
        S.ovSig = "";
        renderOverlays();
        updateOverlayVisibility();
      } else if (k.startsWith("audio.")) {
        S.edit.audio[k.slice(6)] = val;
        S.tlSig = "";
        renderTimeline(true);
        if (k === "audio.file") renderInspector();
      } else if (k.startsWith("style.")) {
        S.edit.style[k.slice(6)] = val;
        if (k === "style.words") rebuildChunks();
        S.capSig = "";
        renderCaption(true);
        renderTimeline(true);
        updateOverlayVisibility();
      } else {
        S.edit[k] = val;
        if (k === "start" || k === "end") {
          if (num(S.edit.end) - num(S.edit.start) < 2) {
            if (k === "start") S.edit.end = round(num(S.edit.start) + 2);
            else S.edit.start = round(Math.max(0, num(S.edit.end) - 2));
          }
          renderTop();
          renderTimeline(true);
        }
        if (k === "hook") renderHook();
      }
      const out = el.closest(".st-row")?.querySelector("[data-out]");
      if (out) out.textContent = round(val) + (out.dataset.suffix || "");
      markDirty();
    });

    host.addEventListener("change", (e) => {
      S.snapLock = false;
      if (e.target.id === "stAudioFile") {
        const file = e.target.files && e.target.files[0];
        e.target.value = "";
        if (file) uploadAudio(file);
        return;
      }
      const el = e.target.closest("[data-k]");
      if (!el) return;
      if (el.dataset.k === "audio.file") {
        S.edit.audio.file = el.value;
        renderTimeline(true);
        renderInspector();
      }
      if (el.dataset.k && el.dataset.k.startsWith("ov.")) {
        if (el.dataset.k === "ov.start" || el.dataset.k === "ov.end") renderInspector();
      }
      if (el.dataset.k === "style.words" || el.dataset.k === "style.highlight_mode"
        || el.dataset.k === "style.anim" || el.dataset.k === "style.font") {
        renderCaption(true);
      }
    });

    host.addEventListener("focusin", (e) => {
      if (e.target.closest("[data-k]") && !S.snapLock) {
        snapshot();
        S.snapLock = true;
        setTimeout(() => { S.snapLock = false; }, 0);
      }
    });

    host.addEventListener("pointerdown", (e) => {
      const stage = $("#stStage");
      if (!stage) return;
      if (e.target.closest("#stNoVideo") || e.target.closest("button")) return;
      const grip = e.target.closest(".st-grip");
      const ovEl = e.target.closest(".st-ov");
      if (ovEl) {
        const o = (S.edit.overlays || []).find((x) => x.id === ovEl.dataset.oid);
        if (o) beginOverlayDrag(e, o, grip ? "resize" : "move");
        return;
      }
      if (e.target.closest(".st-ov-in")) return;
      // klik area kosong: lepas pilihan + seek berdasarkan posisi vertikal? tidak.
      if (S.selOv) { S.selOv = null; renderOverlays(); renderInspector(); renderTimeline(true); }
    });

    host.addEventListener("dblclick", (e) => {
      const inn = e.target.closest(".st-ov-in");
      if (!inn) return;
      const ovEl = inn.closest(".st-ov");
      const o = (S.edit.overlays || []).find((x) => x.id === ovEl.dataset.oid);
      if (!o) return;
      S.selOv = o.id;
      inn.setAttribute("contenteditable", "true");
      inn.focus();
      const sel = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(inn);
      sel.removeAllRanges();
      sel.addRange(range);
      const commit = () => {
        inn.removeAttribute("contenteditable");
        const txt = inn.textContent.replace(/\s+/g, " ").trim();
        snapshot();
        o.text = txt || o.text;
        S.ovSig = "";
        renderOverlays();
        renderInspector();
        markDirty();
        inn.removeEventListener("blur", commit);
      };
      inn.addEventListener("blur", commit);
    });

    const tl = $("#stTl");
    tl.addEventListener("pointerdown", (e) => {
      const bar = e.target.closest(".st-bar[data-bar=ov]");
      if (bar) {
        const o = (S.edit.overlays || []).find((x) => x.id === bar.dataset.oid);
        if (o) { beginBarDrag(e, o); return; }
      }
      if (e.target.closest(".st-tl-gutter")) return;
      const t = timelineTimeAt(e.clientX);
      seek(t);
      const scroll = $("#stTlScroll");
      const move = (ev) => seek(timelineTimeAt(ev.clientX));
      const up = () => {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
      };
      document.addEventListener("pointermove", move);
      document.addEventListener("pointerup", up);
    });

    // Scrub bar
    const scrub = $("#stScrub");
    scrub.addEventListener("pointerdown", (e) => {
      const r = scrub.getBoundingClientRect();
      const set = (ev) => seek(((ev.clientX - r.left) / r.width) * dur());
      set(e);
      const move = (ev) => set(ev);
      const up = () => { document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", up); };
      document.addEventListener("pointermove", move);
      document.addEventListener("pointerup", up);
    });

    $("#stZoom").addEventListener("input", (e) => {
      S.zoom = num(e.target.value, 1);
      S.tlSig = "";
      renderTimeline(true);
    });

    document.addEventListener("keydown", onKey);

    window.addEventListener("resize", () => {
      if (!S.open) return;
      S.ovSig = "";
      renderStage();
      renderTimeline(true);
    });
  }

  /* ------------------------------------------------------------- operations */
  function currentOverlay() {
    return (S.edit.overlays || []).find((o) => o.id === S.selOv) || null;
  }

  function addOverlay() {
    snapshot();
    const o = {
      id: uid(), text: "Teks baru", start: round(S.time),
      end: round(Math.min(dur(), S.time + 3)), x: 0.5, y: 0.55,
      size: 64, color: "FFFFFF", font: eff().font, bold: true, italic: false,
      uppercase: false, opacity: 100, rotate: 0, outline: 4, shadow: 1,
      box: false, box_color: "000000", box_opacity: 60, anim: "pop",
    };
    S.edit.overlays.push(o);
    S.selOv = o.id;
    S.ovSig = ""; S.tlSig = "";
    renderStage(); renderTimeline(true); renderInspector(); markDirty();
    setTimeout(() => {
      const ta = $("#stIns textarea[data-k='ov.text']");
      if (ta) { ta.focus(); ta.select(); }
    }, 30);
  }

  function deleteOverlay() {
    const o = currentOverlay();
    if (!o) return;
    snapshot();
    S.edit.overlays = S.edit.overlays.filter((x) => x.id !== o.id);
    S.selOv = null;
    S.ovSig = ""; S.tlSig = "";
    renderStage(); renderTimeline(true); renderInspector(); markDirty();
  }

  function duplicateOverlay() {
    const o = currentOverlay();
    if (!o) return;
    snapshot();
    const copy = clone(o);
    copy.id = uid();
    copy.x = clamp(num(o.x) + 0.03, 0.02, 0.98);
    copy.y = clamp(num(o.y) + 0.05, 0.02, 0.98);
    S.edit.overlays.push(copy);
    S.selOv = copy.id;
    S.ovSig = ""; S.tlSig = "";
    renderStage(); renderTimeline(true); renderInspector(); markDirty();
  }

  function applyPreset(key) {
    if (!window.STATE || !STATE.presets || !STATE.presets[key]) return;
    snapshot();
    S.presetKey = key;
    S.preset = STATE.presets[key];
    S.edit.style = {};
    rebuildChunks();
    S.ovSig = ""; S.capSig = ""; S.tlSig = "";
    renderStage(); renderTimeline(true); renderInspector(); markDirty();
  }

  function smartHook() {
    if (!S.words.length) return toast("Belum ada transkrip untuk klip ini.", true);
    const text = S.words.slice(0, 80).map((w) => w.word).join(" ").replace(/\s+/g, " ").trim();
    const m = text.match(/[.!?…]/);
    let hook = m && m.index >= 8 && m.index <= 48 ? text.slice(0, m.index) : text;
    if (hook.length > 48) {
      const cut = hook.slice(0, 48);
      hook = (cut.slice(0, cut.lastIndexOf(" ")) || cut).trim();
    }
    hook = hook.replace(/[ -–—.,]+$/, "");
    if (!hook) return toast("Tidak bisa membuat hook dari teks ini.", true);
    snapshot();
    S.edit.hook = hook;
    renderHook();
    renderInspector();
    markDirty();
    toast("Hook dibuat dari ucapan pembuka.");
  }

  function smartCaption() {
    snapshot();
    S.edit.style = Object.assign({}, S.edit.style, {
      uppercase: true,
      words: 3,
      highlight_mode: "scale",
      anim: "pop",
      outline: Math.max(6, Math.round(num(eff().outline, 8))),
      box: false,
    });
    rebuildChunks();
    S.capSig = ""; S.tlSig = "";
    renderStage(); renderTimeline(true); renderInspector(); markDirty();
    toast("Caption dirapikan.");
  }

  async function preparePreview() {
    if (!S.src || !S.src.needs_section) return;
    const btn = $('#stNoVideo [data-st="prepare"]');
    if (btn) { btn.disabled = true; btn.textContent = "Mengunduh…"; }
    try {
      S.src = await api(`/api/jobs/${S.jobId}/clips/${S.clipId}/section`, { method: "POST" });
      loadVideo();
      renderBadge();
    } catch (e) {
      toast(e.message || "Gagal menyiapkan preview.", true);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Siapkan preview"; }
    }
  }

  async function uploadAudio(file) {
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await api("/api/assets/audio", { method: "POST", body: fd });
      if (res && res.item) {
        S.audio.unshift(res.item);
        snapshot();
        S.edit.audio.file = res.item.file;
        S.tlSig = "";
        renderTimeline(true);
        renderInspector();
        markDirty();
        toast("Musik ditambahkan.");
      }
    } catch (e) { toast(e.message || "Gagal mengunggah audio.", true); }
  }

  async function removeAudio() {
    const file = S.edit.audio && S.edit.audio.file;
    if (!file) return;
    const name = fileName(file);
    if (!confirm(`Hapus file musik “${name}” dari pustaka?`)) return;
    try {
      await api(`/api/assets/audio/${encodeURIComponent(name)}`, { method: "DELETE" });
      snapshot();
      S.audio = S.audio.filter((x) => x.file !== file);
      S.edit.audio.file = "";
      S.tlSig = "";
      renderTimeline(true);
      renderInspector();
      markDirty();
      toast("File musik dihapus.");
    } catch (e) { toast(e.message, true); }
  }

  async function deleteClip() {
    if (!confirm("Hapus klip ini beserta hasil render-nya?")) return;
    try {
      await api(`/api/jobs/${S.jobId}/clips/${S.clipId}`, { method: "DELETE" });
      close(true);
      toast("Klip dihapus.");
      if (window.openJob) openJob(S.jobId);
    } catch (e) { toast(e.message, true); }
  }

  /* ------------------------------------------------------------------ keys */
  function onKey(e) {
    if (!S.open) return;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || "")
      || (document.activeElement && document.activeElement.isContentEditable);
    if (e.key === "Escape") {
      if (typing) { document.activeElement.blur(); return; }
      e.preventDefault();
      close();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      flushSave().then((ok) => ok && toast("Perubahan tersimpan."));
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      if (typing) return;
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
      return;
    }
    if (e.key === " " && !typing) { e.preventDefault(); togglePlay(); return; }
    if ((e.key === "Delete" || e.key === "Backspace") && !typing && S.selOv) {
      e.preventDefault();
      deleteOverlay();
    }
  }

  /* --------------------------------------------------------------- hash/open */
  function fromHash() {
    const m = location.hash.match(/^#studio\/([\w-]+)\/([\w-]+)/);
    return m ? [m[1], m[2]] : null;
  }

  function maybeOpenFromHash() {
    const h = fromHash();
    if (h) open(h[0], h[1]);
  }

  window.addEventListener("hashchange", () => {
    const h = fromHash();
    if (!h && S.open) close(true);
    else if (h) maybeOpenFromHash();
  });
  window.addEventListener("load", () => setTimeout(maybeOpenFromHash, 60));

  document.addEventListener("visibilitychange", () => {
    if (!S.open) return;
    if (document.hidden) flushSave();
  });

  window.Studio = {
    open,
    close,
    isOpen: () => S.open,
    reloadAudio: async () => { if (window.loadAudio) S.audio = await loadAudio(true) || []; },
  };
})();
