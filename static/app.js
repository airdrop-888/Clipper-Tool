/* ClipForge frontend */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const STATE = {
  jobs: [],
  settings: null,
  presets: {},
  currentId: null,
  currentJob: null,
  clipSig: "",
  editClipId: null,
  editorClipId: null,
  audioAssets: [],
  audioLoaded: false,
  selected: new Set(),
  prevIds: new Set(),
  previewAsked: new Set(),
  previewUntil: 0,
  uploading: false,
};

const STATUS = {
  queued: ["Antre", "warn"],
  downloading: ["Mengunduh", "info"],
  transcribing: ["Transkrip", "info"],
  analyzing: ["Analisis", "info"],
  ready: ["Siap", "ok"],
  rendering: ["Render", "warn"],
  cancelled: ["Dibatalkan", "warn"],
  error: ["Gagal", "bad"],
  done: ["Selesai", "ok"],
  candidate: ["Kandidat", "info"],
};

const ACTIVE = new Set(["queued", "downloading", "transcribing", "analyzing", "rendering"]);

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmtTime(sec) {
  sec = Math.max(0, Number(sec) || 0);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
           : `${m}:${String(s).padStart(2, "0")}`;
}

const ICON_PATHS = {
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  film: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M7 4v16M17 4v16M2 9h5M2 15h5M17 9h5M17 15h5"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.07 0l2-2a5 5 0 0 0-7.07-7.07l-1.14 1.14"/><path d="M14 11a5 5 0 0 0-7.07 0l-2 2a5 5 0 0 0 7.07 7.07l1.14-1.14"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
  trash: '<path d="M19 7l-.87 12.14A2 2 0 0 1 16.14 21H7.86a2 2 0 0 1-1.99-1.86L5 7m5 4v6m4-6v6m1-10V4a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v3M4 7h16"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36M21 3v6h-6"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  bolt: '<path d="M13 2 3 14h7l-1 8 10-12h-7l1-8z"/>',
  download: '<path d="M12 3v12m0 0 4-4m-4 4-4-4"/><path d="M5 21h14"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  text: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  play: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3V9z"/>',
  upload: '<path d="M12 21V9m0 0-4 4m4-4 4 4"/><path d="M5 4h14"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  broom: '<path d="m13 11 9-9"/><path d="M14.6 12.6 8 19.2a4 4 0 0 1-5.6-5.6L9 7"/><path d="m8 8 3 3"/>',
  subtitle: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h4m4 0h2M7 11h2m4 0h4"/>',
  scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12"/>',
  music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};

function icon(name, cls = "") {
  return `<svg${cls ? ` class="${cls}"` : ""} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name] || ""}</svg>`;
}

function chip(status, extra = "") {
  const [label, cls] = STATUS[status] || [status || "?", ""];
  return `<span class="chip ${cls} ${extra}"><span class="dot"></span>${esc(label)}</span>`;
}

/* --------------------------------------------------------- custom dropdown */
function closeAllDropdowns() {
  $$(".dd.open").forEach(dd => {
    dd.classList.remove("open");
    dd.classList.remove("up");
    dd.querySelector(".dd-btn")?.setAttribute("aria-expanded", "false");
  });
  $$(".dd-menu.open").forEach(menu => menu.classList.remove("open", "up"));
}

function enhanceSelects(root = document) {
  // Bersihkan menu yatim dari modal/detail yang sudah dirender ulang.
  $$(".dd-menu").forEach(m => {
    if (!m._ownerSelect || !m._ownerSelect.isConnected) m.remove();
  });
  $$("select:not([data-dd])", root).forEach(sel => {
    sel.dataset.dd = "1";
    const wrap = document.createElement("div");
    wrap.className = "dd";
    sel.parentNode.insertBefore(wrap, sel);
    wrap.appendChild(sel);
    sel.classList.add("dd-native");
    sel.setAttribute("tabindex", "-1");

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "dd-btn";
    btn.setAttribute("aria-haspopup", "listbox");
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = `<span class="dd-label"></span><span class="dd-chev">${icon("chevronDown")}</span>`;

    const menu = document.createElement("div");
    menu.className = "dd-menu";
    menu.setAttribute("role", "listbox");
    menu._ownerSelect = sel;

    // Menu ditempel ke body agar tidak terpotong overflow modal/scroll container.
    wrap.appendChild(btn);
    document.body.appendChild(menu);

    const build = () => {
      menu.innerHTML = [...sel.options].map(opt => `
        <button type="button" class="dd-item${opt.value === sel.value ? " active" : ""}"
          role="option" data-value="${esc(opt.value)}"
          aria-selected="${opt.value === sel.value ? "true" : "false"}">
          <span>${esc(opt.textContent)}</span>
          <span class="dd-check">${icon("check")}</span>
        </button>`).join("");
      const current = sel.options[sel.selectedIndex];
      $(".dd-label", btn).textContent = current ? current.textContent : "";
      btn.disabled = sel.disabled;
    };
    build();

    const sync = () => {
      const current = sel.options[sel.selectedIndex];
      $(".dd-label", btn).textContent = current ? current.textContent : "";
      $$(".dd-item", menu).forEach(item => {
        const active = item.dataset.value === sel.value;
        item.classList.toggle("active", active);
        item.setAttribute("aria-selected", active ? "true" : "false");
      });
      btn.disabled = sel.disabled;
    };
    sel.addEventListener("change", sync);

    const close = (refocus = false) => {
      wrap.classList.remove("open");
      wrap.classList.remove("up");
      menu.classList.remove("open");
      menu.classList.remove("up");
      btn.setAttribute("aria-expanded", "false");
      if (refocus) btn.focus({ preventScroll: true });
    };
    wrap._closeDd = close;

    const place = () => {
      const rect = btn.getBoundingClientRect();
      const gap = 6, pad = 10;

      // Ukur lebar alami menu, lalu jaga agar tetap di dalam viewport.
      menu.style.width = "max-content";
      menu.style.maxHeight = "";
      const natural = menu.scrollWidth + 2;
      const cap = Math.min(Math.max(320, rect.width), window.innerWidth - pad * 2);
      const width = Math.min(Math.max(rect.width, natural), cap);
      menu.style.width = `${width}px`;

      const desired = Math.min(300, menu.scrollHeight || 240);
      const below = window.innerHeight - rect.bottom - gap - pad;
      const above = rect.top - gap - pad;
      const openUp = below < desired && above > below;
      wrap.classList.toggle("up", openUp);
      menu.classList.toggle("up", openUp);

      const avail = Math.max(140, Math.min(desired, openUp ? above : below));
      menu.style.maxHeight = `${avail}px`;
      if (openUp) {
        menu.style.top = "auto";
        menu.style.bottom = `${window.innerHeight - rect.top + gap}px`;
      } else {
        menu.style.top = `${rect.bottom + gap}px`;
        menu.style.bottom = "auto";
      }
      menu.style.left = `${Math.max(pad, Math.min(rect.left, window.innerWidth - width - pad))}px`;
    };

    const openMenu = (edge) => {
      if (btn.disabled) return;
      wrap.classList.add("open");
      menu.classList.add("open");
      btn.setAttribute("aria-expanded", "true");
      place();
      const items = $$(".dd-item", menu);
      const activeIdx = items.findIndex(i => i.classList.contains("active"));
      const idx = edge === "last" ? items.length - 1 : (activeIdx >= 0 ? activeIdx : 0);
      items[idx]?.focus({ preventScroll: true });
    };

    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (btn.disabled) return;
      if (wrap.classList.contains("open")) { close(); return; }
      closeAllDropdowns();
      openMenu();
    });

    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        closeAllDropdowns();
        openMenu(e.key === "ArrowUp" ? "last" : "first");
      }
    });

    menu.addEventListener("keydown", (e) => {
      const items = $$(".dd-item", menu);
      const idx = items.indexOf(document.activeElement);
      if (e.key === "ArrowDown") {
        e.preventDefault();
        items[(idx + 1) % items.length]?.focus({ preventScroll: true });
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        items[(idx - 1 + items.length) % items.length]?.focus({ preventScroll: true });
      } else if (e.key === "Home") {
        e.preventDefault();
        items[0]?.focus({ preventScroll: true });
      } else if (e.key === "End") {
        e.preventDefault();
        items[items.length - 1]?.focus({ preventScroll: true });
      } else if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        close(true);
      } else if (e.key === "Tab") {
        e.preventDefault();
        close(true);
      }
    });

    menu.addEventListener("click", (e) => {
      e.stopPropagation();
      const item = e.target.closest(".dd-item");
      if (!item) return;
      sel.value = item.dataset.value;
      sel.dispatchEvent(new Event("change", { bubbles: true }));
      sync();
      close(true);
    });
  });
}

async function api(path, opts = {}) {
  const options = { ...opts, headers: { "Content-Type": "application/json", ...(opts.headers || {}) } };
  const res = await fetch(path, options);
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

function toast(message, bad = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("bad", bad);
  el.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove("show"), 3600);
}

/* ------------------------------------------------------------------ jobs */
async function refreshJobs() {
  try {
    const data = await api("/api/jobs");
    STATE.jobs = data.jobs || [];
    renderJobs();
  } catch { /* server mungkin restart */ }
}

function renderJobs() {
  const wrap = $("#jobs");
  $("#jobsCount").textContent = STATE.jobs.length ? `${STATE.jobs.length} proyek` : "";
  $("#empty").classList.toggle("hidden", STATE.jobs.length > 0);
  wrap.innerHTML = STATE.jobs.map(job => {
    const src = job.source || {};
    const cover = src.cover ? `/media/${src.cover}` : "";
    const pct = job.status === "ready" ? 100 : job.progress || 0;
    return `
      <article class="job-card" data-id="${esc(job.id)}">
        <div class="job-thumb">
          ${cover ? `<img src="${esc(cover)}" loading="lazy" alt="" />` : ""}
          <span class="statuschip">${chip(job.status)}</span>
          ${src.duration ? `<span class="dur">${fmtTime(src.duration)}</span>` : ""}
        </div>
        <div class="job-body">
          <div class="job-title">${esc(job.title || "Tanpa judul")}</div>
          <div class="job-meta">
            <span>${job.clip_count || 0} klip</span>
            ${job.ready_count ? `<span>·</span><span>${job.ready_count} dirender</span>` : ""}
            ${job.analysis_mode ? `<span>·</span><span>${job.analysis_mode === "llm" ? "AI LLM" : "heuristik"}</span>` : ""}
          </div>
          <div class="progress"><div style="width:${pct}%"></div></div>
          <div class="job-msg">${esc(job.message || "")}</div>
        </div>
      </article>`;
  }).join("");
}

/* ---------------------------------------------------------------- detail */
async function openJob(id) {
  STATE.currentId = id;
  STATE.clipSig = "";
  STATE.selected = new Set();
  STATE.prevIds = new Set();
  STATE.previewAsked = new Set();
  STATE.previewUntil = 0;
  const job = await api(`/api/jobs/${id}`);
  STATE.currentJob = job;
  buildDetail(job);
  updateDetail(job);
  $("#detail").classList.remove("hidden");
  document.body.style.overflow = "hidden";
}

function closeDetail() {
  $("#detail").classList.add("hidden");
  document.body.style.overflow = "";
  STATE.currentId = null;
  STATE.currentJob = null;
  STATE.clipSig = "";
  STATE.previewUntil = 0;
  refreshJobs();
}

function buildDetail(job) {
  const s = STATE.settings || {};
  const presetOptions = Object.entries(STATE.presets).map(([key, p]) =>
    `<option value="${esc(key)}" ${s.render?.preset === key ? "selected" : ""}>${esc(p.label || key)}</option>`
  ).join("");
  $("#detail").innerHTML = `
    <div class="detail-panel">
      <button class="detail-close" type="button" data-act="close" aria-label="Tutup proyek" title="Tutup proyek">${icon("x")}</button>
      <section class="card project-head">
        <div class="detail-top">
          <div class="detail-cover">
            <img id="dCover" alt="" />
            <span class="cover-dur" id="dCoverDur"></span>
          </div>
          <div class="detail-info">
            <div>
              <h1 id="dTitle">Memuat…</h1>
              <div id="dMeta"></div>
            </div>
            <div>
              <div class="detail-status">
                <span id="dChip"></span>
                <span class="detail-msg" id="dMsg"></span>
              </div>
              <div class="progress detail-progress"><div id="dProgress"></div></div>
            </div>
            <div class="detail-actions">
              <button class="btn small danger hidden" data-act="cancel" id="dCancel">${icon("stop")} Batalkan proses</button>
              <button class="btn small" data-act="splitopen" title="Bagi video jadi beberapa bagian">${icon("scissors")} Potong otomatis</button>
              <button class="btn small" data-act="reveal">${icon("folder")} Buka folder</button>
              <button class="btn small" data-act="cleanup" title="Hapus audio &amp; potongan video sementara">${icon("broom")} Hapus cache</button>
              <button class="btn small danger" data-act="delete">${icon("trash")} Hapus proyek</button>
              <button class="btn small" data-act="close">${icon("x")} Tutup</button>
            </div>
          </div>
        </div>
      </section>

      <section class="card config-card" id="configCard">
        <div class="config-row" id="analysisBar">
          <div class="inline-field">
            <label for="anCount">Jumlah klip</label>
            <input type="number" id="anCount" min="1" max="20" value="${s.analysis?.clip_count || 6}" />
          </div>
          <div class="inline-field">
            <label for="anMin">Min detik</label>
            <input type="number" id="anMin" min="5" max="120" value="${s.analysis?.min_sec || 18}" />
          </div>
          <div class="inline-field">
            <label for="anMax">Max detik</label>
            <input type="number" id="anMax" min="10" max="180" value="${s.analysis?.max_sec || 50}" />
          </div>
          <label class="switch"><input type="checkbox" id="anLlm" ${s.llm?.enabled && s.llm?.api_key ? "checked" : ""} /> pakai LLM</label>
          <button class="btn small" data-act="reanalyze">${icon("refresh")} Analisis ulang</button>
          <button class="btn small" data-act="retranscribe" title="Perbaiki teks/caption dengan transkripsi ulang yang lebih akurat">${icon("refresh")} Transkrip ulang</button>
          <span class="mode-badge" id="dMode"></span>
        </div>

        <div class="config-row" id="renderBar">
          <div class="inline-field">
            <label for="rPreset">Gaya caption</label>
            <select id="rPreset">${presetOptions}</select>
          </div>
          <div class="inline-field">
            <label for="rLayout">Layout</label>
            <select id="rLayout">
              <option value="crop" ${s.render?.layout === "crop" ? "selected" : ""}>Crop penuh 9:16</option>
              <option value="blur" ${s.render?.layout === "blur" ? "selected" : ""}>Blur background</option>
              <option value="fit" ${s.render?.layout === "fit" ? "selected" : ""}>Fit + letterbox</option>
            </select>
          </div>
          <label class="switch"><input type="checkbox" id="rHook" ${s.render?.hook !== false ? "checked" : ""} /> hook overlay</label>
          <label class="switch" title="Crop mengikuti orang yang sedang berbicara"><input type="checkbox" id="rSmart" ${s.render?.smart_crop !== false ? "checked" : ""} /> fokus pembicara</label>
          <div class="row-actions">
            <button class="btn small" data-act="selectall">${icon("check")} Pilih semua</button>
            <a class="btn small hidden" id="dZip" href="#" download>${icon("download")} ZIP semua</a>
            <button class="btn primary small" data-act="rendersel">${icon("bolt")} Render terpilih</button>
          </div>
        </div>
      </section>

      <div class="clips" id="clipGrid"></div>

      <details class="card transcript hidden" id="dTranscriptWrap">
        <summary>
          <span class="t-left">${icon("chevron", "chev")} Lihat transkrip lengkap</span>
          <span class="t-hint">Klik untuk membuka</span>
        </summary>
        <pre id="dTranscript"></pre>
      </details>
    </div>`;
  enhanceSelects($("#detail"));
}

function updateDetail(job) {
  STATE.currentJob = job;
  const src = job.source || {};
  const cover = src.cover ? `/media/${src.cover}` : "";
  const img = $("#dCover");
  if (img) { if (cover) img.src = cover; else img.removeAttribute("src"); }
  const coverDur = $("#dCoverDur");
  if (coverDur) {
    coverDur.textContent = src.duration ? fmtTime(src.duration) : "";
    coverDur.classList.toggle("hidden", !src.duration);
  }
  $("#dTitle").textContent = job.title || job.source?.title || "Video";

  const meta = [];
  if (src.duration) meta.push({ icon: "clock", text: fmtTime(src.duration) });
  if (src.width) meta.push({ icon: "film", text: `${src.width}×${src.height}` });
  if (job.transcript && job.transcript.language) meta.push({ icon: "globe", text: job.transcript.language });
  meta.push({ icon: "link", text: src.type === "url" ? "YouTube/URL" : "File lokal" });
  $("#dMeta").innerHTML = meta.map((m, i) =>
    `${i ? '<span class="meta-dot">•</span>' : ""}<span class="meta-item">${icon(m.icon)}${esc(m.text)}</span>`
  ).join("");

  const chipEl = $("#dChip");
  if (chipEl) chipEl.outerHTML = `<span id="dChip">${chip(job.status)}</span>`;
  const msgEl = $("#dMsg");
  msgEl.textContent = job.error || job.message || "";
  msgEl.classList.toggle("is-error", job.status === "error");
  const cancelBtn = $("#dCancel");
  if (cancelBtn) cancelBtn.classList.toggle("hidden", !ACTIVE.has(job.status));
  const pct = job.status === "ready" ? 100 : job.progress || 0;
  $("#dProgress").style.width = `${pct}%`;
  $("#dMode").textContent = job.analysis_mode
    ? `mode: ${job.analysis_mode === "llm" ? "LLM" : "heuristik lokal"}` : "";

  const transcriptWrap = $("#dTranscriptWrap");
  const hasTranscript = !!(job.transcript && job.transcript.segments && job.transcript.segments.length);
  if (hasTranscript) {
    transcriptWrap.classList.remove("hidden");
    $("#dTranscript").textContent = job.transcript.segments
      .map(s => `[${fmtTime(s.start)}] ${s.text}`).join("\n");
  } else {
    transcriptWrap.classList.add("hidden");
  }

  const clips = job.clips || [];
  ensurePreviews(job, clips);
  $("#renderBar").classList.toggle("hidden", clips.length === 0);
  const zipEl = $("#dZip");
  if (zipEl) {
    const readyCount = clips.filter(c => c.status === "done" && c.file).length;
    zipEl.classList.toggle("hidden", readyCount === 0);
    zipEl.href = `/api/jobs/${job.id}/zip`;
    zipEl.title = readyCount ? `Unduh ${readyCount} klip dalam satu ZIP` : "";
  }
  $("#analysisBar").classList.toggle("hidden", !job.transcript);
  $("#configCard").classList.toggle("hidden", !job.transcript && clips.length === 0);

  const sig = clips.map(c => `${c.id}:${c.status}:${c.file || ""}:${c.start}:${c.preview || ""}`).join("|")
    + `#${hasTranscript ? job.transcript.segments.length : 0}:${(job.transcript?.text || "").length}`
    + `@${job.status}:${job.error ? 1 : 0}`;
  if (sig !== STATE.clipSig) {
    STATE.clipSig = sig;
    const ids = clips.map(c => c.id);
    const fresh = ids.filter(id => !STATE.prevIds.has(id));
    fresh.forEach(id => STATE.selected.add(id));
    STATE.selected = new Set([...STATE.selected].filter(id => ids.includes(id)));
    STATE.prevIds = new Set(ids);
    buildClips(job, clips);
  } else {
    updateClipProgress(clips);
  }
}

function ensurePreviews(job, clips) {
  if (job.status !== "ready" || !clips.length) return;
  const missing = clips.filter(c => !c.preview).map(c => c.id);
  if (!missing.length) return;
  const src = job.source || {};
  if (!src.url && !src.filename) return;
  const key = `${job.id}|${missing.join(",")}`;
  if (STATE.previewAsked.has(key)) return;
  STATE.previewAsked.add(key);
  STATE.previewUntil = Date.now() + 180000;
  api(`/api/jobs/${job.id}/previews`, { method: "POST" }).catch(() => {
    STATE.previewAsked.delete(key);
  });
}

function clipTranscript(job, clip, limit = 420) {
  const caption = String(clip?.caption || "").trim();
  if (caption) {
    return caption.length > limit
      ? caption.slice(0, limit).replace(/\s+\S*$/, "") + "…"
      : caption;
  }
  const segs = job?.transcript?.segments || [];
  const parts = [];
  let len = 0;
  const from = Number(clip.start) - 0.05;
  const to = Number(clip.end) + 0.05;
  for (const seg of segs) {
    if (seg.end <= from || seg.start >= to) continue;
    const text = String(seg.text || "").trim();
    if (!text) continue;
    parts.push(text);
    len += text.length + 1;
    if (len >= limit) break;
  }
  let out = parts.join(" ").replace(/\s+/g, " ").trim();
  if (out.length > limit) out = out.slice(0, limit).replace(/\s+\S*$/, "") + "…";
  return out;
}

const STOP_TAGS = new Set([
  "yang", "dan", "untuk", "dengan", "dari", "ini", "itu", "atau", "karena",
  "jadi", "akan", "tidak", "bisa", "kamu", "kalian", "saya", "kita", "juga",
  "sudah", "belum", "ada", "pada", "saat", "kalau", "biar", "lebih", "paling",
  "gimana", "kenapa", "bagaimana", "memang", "banget", "sangat", "masih",
  "harus", "hanya", "cuma", "saja", "dong", "sih", "kan", "lah", "tuh", "ya",
  "nih", "deh", "dalam", "jangan", "pikir", "berarti", "tahun", "nggak", "gak",
  "salah", "dapat", "hampir", "juta", "hari", "orang", "bikin", "semua",
  "banyak", "sedikit", "emang", "kalo", "sama", "tapi", "terus", "lalu",
  "sekarang", "nanti", "udah", "lagi", "aja", "kami", "mereka", "dia", "anda",
  "abang", "bang", "gue", "gua", "aku", "punya", "mau", "pengen", "ingin",
  "tahu", "lihat", "ngeliat", "loh", "kok", "nah", "pun",
  "the", "and", "for", "that", "this", "with", "from", "have", "your",
]);

const DANGLE_WORDS = new Set([
  "dari", "yang", "dan", "untuk", "di", "ke", "itu", "ini", "kalau", "biar",
  "sama", "dengan", "gimana", "tapi", "atau", "pada", "saat", "karena", "jadi",
  "akan", "juga", "lagi", "terus", "lalu",
]);

function hashtagsFor(job, clip) {
  // Pakai judul video asli (metadata) supaya tag tidak ikut salah ejaan ASR.
  const primary = String(job?.source?.title || "").trim();
  const fallback = `${clip?.title || ""} ${clip?.hook || ""}`;
  const source = primary || fallback;
  const words = source.toLowerCase()
    .replace(/…/g, " ")
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(w => w.length >= 5 && w.length <= 18 && !STOP_TAGS.has(w)
                 && !/^\d+$/.test(w));
  const tags = [...new Set(words)].slice(0, 2).map(w => `#${w}`);
  return [...tags, "#shorts", "#fyp"].join(" ");
}

function captionHeadline(job, clip, limit = 100) {
  const clean = (value) => String(value || "")
    .replace(/…/g, " ")
    .replace(/[“”"]/g, "")
    .replace(/\s+/g, " ")
    .replace(/[\s.,;:\-–—]+$/g, "")
    .trim();
  // Judul klip adalah ringkasan satu kalimat dari analyzer, jadi paling pas
  // untuk caption. Hook hanya dipakai kalau judul kosong.
  const title = clean(String(clip?.title || "").split(/(?<=[.!?])\s+/)[0]);
  let text = title || clean(clip?.hook);
  if (!text) text = clean(clipTranscript(job, clip, limit));
  let words = text.split(" ").filter(Boolean);
  while (words.length > 3 && DANGLE_WORDS.has(words[words.length - 1].toLowerCase())) {
    words.pop();
  }
  text = words.join(" ");
  if (text.length > limit) {
    text = text.slice(0, limit).replace(/\s+\S*$/, "") + "…";
  }
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
}

function clipCaptionText(job, clip) {
  const head = captionHeadline(job, clip);
  return [head, hashtagsFor(job, clip)].filter(Boolean).join("\n\n");
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch { return false; }
  }
}

async function copyClipCaption(clipId) {
  const job = STATE.currentJob;
  const clip = (job?.clips || []).find(c => c.id === clipId);
  if (!clip) return;
  const text = clipCaptionText(job, clip);
  if (!text) return toast("Belum ada teks untuk klip ini.", true);
  const ok = await copyText(text);
  toast(ok ? "Caption singkat + hashtag disalin." : "Gagal menyalin.", !ok);
}

function fmtBytes(bytes) {
  const b = Number(bytes) || 0;
  if (b >= 1e9) return `${(b / 1e9).toFixed(2)} GB`;
  if (b >= 1e6) return `${(b / 1e6).toFixed(1)} MB`;
  if (b >= 1e3) return `${(b / 1e3).toFixed(0)} KB`;
  return `${b} B`;
}

function buildClips(job, clips) {
  const grid = $("#clipGrid");
  if (!grid) return;
  if (!clips.length) {
    const failed = job.status === "error";
    const note = `${job.error || ""} ${job.message || ""}`;
    const noSpeech = /ucapan/i.test(note) && !job.transcript;
    const dur = Number(job.source?.duration) || 0;
    const title = noSpeech ? "Tidak ada ucapan terdeteksi"
      : failed ? "Proses gagal"
      : ACTIVE.has(job.status) ? "Sedang memproses" : "Belum ada kandidat";
    let desc;
    if (noSpeech) {
      desc = "Video ini tidak punya ucapan untuk dianalisis (mungkin musik atau tanpa narasi). "
        + "Video tetap bisa dipotong &amp; dirender dengan <b>Potong otomatis</b>.";
    } else if (failed) {
      desc = "Cek pesan error di bagian atas proyek.";
    } else if (ACTIVE.has(job.status)) {
      desc = "Momen viral akan muncul di sini setelah transkrip selesai.";
    } else {
      desc = "Jalankan analisis ulang untuk mencari kandidat klip.";
    }
    const splitBtn = (noSpeech && dur)
      ? `<button class="btn primary" type="button" data-act="splitopen" style="margin-top:14px">${icon("scissors")} Potong otomatis</button>`
      : "";
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1">
      <div class="empty-icon">${icon(failed ? "x" : "film")}</div>
      <h3>${title}</h3>
      <p>${desc}</p>${splitBtn}
    </div>`;
    return;
  }
  grid.innerHTML = clips.map(clip => {
    const checked = STATE.selected.has(clip.id);
    const done = clip.status === "done" && clip.file;
    const dlName = (clip.title || clip.id)
      .toLowerCase().replace(/[^\w]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48) || clip.id;
    const fallback = `<div class="thumb-fallback">${icon("play")}<span>Preview</span></div>`;
    const trText = clipTranscript(job, clip);
    const edited = String(clip.caption || "").trim().length > 0;
    let media;
    if (done) {
      media = `<video src="/media/${esc(clip.file)}"
                ${clip.thumb ? `poster="/media/${esc(clip.thumb)}"` : ""}
                controls preload="metadata" playsinline></video>`;
    } else if (clip.preview) {
      media = `<img src="/media/${esc(clip.preview)}" loading="lazy" alt="" />`;
    } else {
      media = fallback;
    }
    return `
      <article class="clip ${checked ? "selected" : ""}" data-id="${esc(clip.id)}">
        <div class="clip-thumb">
          ${media}
          <label class="pick" title="Pilih klip"><input type="checkbox" aria-label="Pilih klip" data-pick="${esc(clip.id)}" ${checked ? "checked" : ""} /></label>
          <span class="time">${fmtTime(clip.start)} – ${fmtTime(clip.end)}</span>
          <span class="score">★ ${Math.round(clip.score || 0)}</span>
        </div>
        <div class="clip-body">
          <div class="clip-text">
            <h3 class="clip-title">${esc(clip.title || "Klip")}</h3>
            ${edited ? `<span class="edited-badge">teks dikoreksi</span>` : ""}
            ${clip.hook ? `<p class="clip-hook">“${esc(clip.hook)}”</p>` : ""}
            <p class="clip-reason">${esc(clip.reason || "")}${clip.source === "llm" ? " · AI" : ""}</p>
            ${trText ? `<details class="clip-tr"><summary>${icon("text")} Teks ucapan</summary><p>${esc(trText)}</p></details>` : ""}
          </div>
          <div class="clip-foot">
            <div class="clip-statusrow">
              ${chip(clip.status === "candidate" ? "candidate" : clip.status)}
              <span class="clip-dur">${Math.max(0, Number(clip.end) - Number(clip.start)).toFixed(1)} dtk</span>
            </div>
            <div class="clip-primary${done ? "" : " single"}">
              <button class="btn small" data-act="renderone" data-clip="${esc(clip.id)}">${icon("bolt")} Render</button>
              ${done ? `<a class="btn primary small" href="/media/${esc(clip.file)}" download="${esc(dlName)}.mp4">${icon("download")} MP4</a>` : ""}
            </div>
            <div class="clip-tools">
              <button class="btn small tool" data-act="editclip" data-clip="${esc(clip.id)}" title="Edit rentang &amp; koreksi teks">${icon("edit")}<span>Edit</span></button>
              <button class="btn small tool" data-act="editor" data-clip="${esc(clip.id)}" title="Tambah teks &amp; musik latar">${icon("scissors")}<span>Editor</span></button>
              ${trText ? `<button class="btn small tool" data-act="copysub" data-clip="${esc(clip.id)}" title="Salin caption singkat + hashtag">${icon("copy")}<span>Salin</span></button>` : ""}
              ${trText ? `<a class="btn small tool" href="/api/jobs/${esc(job.id)}/clips/${esc(clip.id)}/srt" download title="Unduh subtitle SRT">${icon("subtitle")}<span>SRT</span></a>` : ""}
              <button class="btn small tool danger" data-act="deleteclip" data-clip="${esc(clip.id)}" title="Hapus klip ini">${icon("trash")}<span>Hapus</span></button>
            </div>
            <div class="clip-progress ${clip.status === "rendering" ? "show" : ""}" data-prog="${esc(clip.id)}">
              <div class="progress"><div style="width:${clip.progress || 0}%"></div></div>
              <span>${Math.round(clip.progress || 0)}%</span>
            </div>
            ${clip.error ? `<p class="clip-error">${esc(clip.error)}</p>` : ""}
          </div>
        </div>
      </article>`;
  }).join("");
}

function updateClipProgress(clips) {
  for (const clip of clips) {
    const box = $(`[data-prog="${clip.id}"]`);
    if (!box) continue;
    const rendering = clip.status === "rendering";
    box.classList.toggle("show", rendering);
    if (rendering) {
      $(".progress > div", box).style.width = `${clip.progress || 0}%`;
      $("span", box).textContent = `${Math.round(clip.progress || 0)}%`;
    }
  }
}

/* --------------------------------------------------------------- actions */
async function renderClips(clipIds) {
  if (!STATE.currentId) return;
  if (!clipIds.length) return toast("Pilih minimal satu klip dulu.", true);
  const payload = {
    clip_ids: clipIds,
    preset: $("#rPreset")?.value || STATE.settings?.render?.preset || "hormozi",
    layout: $("#rLayout")?.value || "crop",
    hook: $("#rHook") ? $("#rHook").checked : true,
    smart_crop: $("#rSmart") ? $("#rSmart").checked : true,
  };
  try {
    await api(`/api/jobs/${STATE.currentId}/render`, { method: "POST", body: JSON.stringify(payload) });
    toast(`Render ${clipIds.length} klip dimulai…`);
    pollDetail(true);
  } catch (e) { toast(e.message, true); }
}

async function reanalyze() {
  if (!STATE.currentId) return;
  const payload = {
    count: Number($("#anCount").value) || 6,
    min_sec: Number($("#anMin").value) || 18,
    max_sec: Number($("#anMax").value) || 50,
    use_llm: $("#anLlm")?.checked ?? false,
  };
  try {
    await api(`/api/jobs/${STATE.currentId}/reanalyze`, { method: "POST", body: JSON.stringify(payload) });
    toast("Analisis ulang dimulai…");
    STATE.clipSig = "";
    STATE.previewAsked = new Set();
    STATE.previewUntil = 0;
    pollDetail(true);
  } catch (e) { toast(e.message, true); }
}

async function retranscribe() {
  if (!STATE.currentId) return;
  if (!confirm("Transkrip ulang seluruh audio? Proses ini bisa lama (kira-kira setengah durasi video) dan hasil render lama akan dihapus supaya caption-nya ikut diperbarui.")) return;
  try {
    await api(`/api/jobs/${STATE.currentId}/retranscribe`, { method: "POST" });
    toast("Transkrip ulang dimulai. Teks akan diperbarui otomatis…");
    STATE.clipSig = "";
    STATE.previewAsked = new Set();
    STATE.previewUntil = 0;
    pollDetail(true);
  } catch (e) { toast(e.message, true); }
}

function toggleSelectAll() {
  const clips = STATE.currentJob?.clips || [];
  const allOn = clips.every(c => STATE.selected.has(c.id));
  STATE.selected = allOn ? new Set() : new Set(clips.map(c => c.id));
  $$("[data-pick]").forEach(cb => { cb.checked = STATE.selected.has(cb.dataset.pick); });
  $$(".clip").forEach(card => card.classList.toggle("selected", STATE.selected.has(card.dataset.id)));
}

/* -------------------------------------------------------------- edit clip */
function openEditClip(clipId) {
  const job = STATE.currentJob;
  const clip = (job?.clips || []).find(c => c.id === clipId);
  if (!clip) return toast("Klip tidak ditemukan.", true);
  STATE.editClipId = clipId;
  const start = Number(clip.start) || 0;
  const end = Number(clip.end) || 0;
  const srcDur = Number(job?.source?.duration) || 0;
  const caption = String(clip.caption || "").trim() || clipTranscript(job, clip, 2000);
  $("#editModal").innerHTML = `
    <div class="modal-card edit-card">
      <div class="modal-head">
        <div>
          <h3>${icon("edit")} Edit klip</h3>
          <p>Atur rentang waktu, judul, hook, dan teks caption.</p>
        </div>
        <button class="modal-x" type="button" id="edCloseX" aria-label="Tutup edit klip" title="Tutup">${icon("x")}</button>
      </div>
      <div class="edit-body">
      <div class="edit-range">
        <div class="field"><label>Mulai (detik)</label>
          <input type="number" id="edStart" min="0" step="0.1" value="${start.toFixed(2)}" />
        </div>
        <div class="field"><label>Selesai (detik)</label>
          <input type="number" id="edEnd" min="0" step="0.1" value="${end.toFixed(2)}" />
        </div>
        <div class="field"><label>Durasi</label>
          <div class="ed-dur" id="edDur">${Math.max(0, end - start).toFixed(1)} dtk</div>
        </div>
      </div>
      <p class="settings-note">Total video: ${srcDur ? fmtTime(srcDur) : "?"}. Mengubah rentang menghapus hasil render klip ini dan membuat preview baru.</p>
      <div class="field"><label>Judul klip</label>
        <input type="text" id="edTitle" value="${esc(clip.title || "")}" maxlength="120" />
      </div>
      <div class="field"><label>Hook overlay (opsional)</label>
        <input type="text" id="edHook" value="${esc(clip.hook || "")}" maxlength="120" placeholder="Kalimat pembuka singkat" />
      </div>
      <div class="field"><label>Koreksi teks caption</label>
        <textarea id="edCaption" rows="5" maxlength="2000" placeholder="Teks yang tampil di video…">${esc(caption)}</textarea>
        <div class="edit-tools">
          <button class="btn small" type="button" data-edit="fromtr">${icon("text")} Pakai transkrip asli</button>
          <button class="btn small" type="button" data-edit="clear">${icon("refresh")} Reset teks</button>
          <span class="hint">Timing kata dibagi otomatis sesuai durasi.</span>
        </div>
      </div>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" type="button" data-edit="close">Batal</button>
        <button class="btn primary" type="button" data-edit="save">Simpan &amp; reset render</button>
      </div>
    </div>`;
  $("#editModal").classList.remove("hidden");
  $("#edCloseX").addEventListener("click", closeEdit);
  const dur = () => Math.max(0, (Number($("#edEnd").value) || 0) - (Number($("#edStart").value) || 0));
  const upd = () => { $("#edDur").textContent = `${dur().toFixed(1)} dtk`; };
  $("#edStart").addEventListener("input", upd);
  $("#edEnd").addEventListener("input", upd);
}

function closeEdit() {
  $("#editModal").classList.add("hidden");
  STATE.editClipId = null;
}

async function saveEditClip() {
  const job = STATE.currentJob;
  const clipId = STATE.editClipId;
  if (!job || !clipId) return;
  const start = Number($("#edStart").value);
  const end = Number($("#edEnd").value);
  const srcDur = Number(job.source?.duration) || 0;
  if (!Number.isFinite(start) || !Number.isFinite(end)) return toast("Waktu tidak valid.", true);
  if (start < 0) return toast("Waktu mulai tidak boleh negatif.", true);
  if (end - start < 2) return toast("Durasi minimal 2 detik.", true);
  if (srcDur && end > srcDur + 0.05) return toast("Waktu selesai melewati durasi video.", true);
  const body = {
    start: Math.round(start * 100) / 100,
    end: Math.round(end * 100) / 100,
    title: $("#edTitle").value.trim(),
    hook: $("#edHook").value.trim(),
    caption: $("#edCaption").value.trim(),
  };
  const btn = $('[data-edit="save"]');
  if (btn) btn.disabled = true;
  try {
    await api(`/api/jobs/${job.id}/clips/${clipId}`, { method: "PATCH", body: JSON.stringify(body) });
    toast("Klip diperbarui. Render ulang untuk melihat perubahan.");
    closeEdit();
    STATE.clipSig = "";
    await pollDetail(true);
  } catch (err) {
    toast(err.message, true);
  } finally {
    if (btn) btn.disabled = false;
  }
}

/* ------------------------------------------------------ potong otomatis */
function _splitSpan() {
  const job = STATE.currentJob;
  const dur = Number(job?.source?.duration) || 0;
  const ref = $("#spRef")?.value || "video";
  if (ref.startsWith("clip:")) {
    const clip = (job?.clips || []).find(c => c.id === ref.slice(5));
    if (clip) return [Math.max(0, Number(clip.start) || 0), Math.min(dur, Number(clip.end) || dur)];
  }
  return [0, dur];
}

function _splitPreview() {
  if (!$("#spInfo")) return;
  const [a, b] = _splitSpan();
  const span = Math.max(0, b - a);
  const mode = $("#spMode").value;
  const value = Number($("#spValue").value) || 0;
  if (!span || value <= 0) { $("#spInfo").textContent = ""; return; }
  let n;
  if (mode === "count") n = Math.max(1, Math.min(60, Math.round(value)));
  else n = Math.max(1, Math.ceil(span / value));
  const each = (span / n).toFixed(1);
  $("#spInfo").textContent =
    `Perkiraan ${n} bagian dari ${fmtTime(span)} (masing-masing ±${each} dtk).`;
}

function openSplit() {
  const job = STATE.currentJob;
  if (!job) return;
  const dur = Number(job.source?.duration) || 0;
  if (!dur) return toast("Durasi video belum diketahui. Tunggu proses selesai.", true);
  const clips = job.clips || [];
  const refField = clips.length ? `
    <div class="field"><label>Referensi</label>
      <select id="spRef">
        <option value="video">Seluruh video (${fmtTime(dur)})</option>
        ${clips.map(c => `<option value="clip:${esc(c.id)}">Klip: ${esc((c.title || c.id).slice(0, 40))}</option>`).join("")}
      </select>
    </div>` : "";
  $("#splitModal").innerHTML = `
    <div class="modal-card split-card">
      <div class="modal-head">
        <div><h3>${icon("scissors")} Potong otomatis</h3>
          <p>Bagi video jadi beberapa bagian tanpa menunggu analisis.</p></div>
        <button class="modal-x" type="button" id="spCloseX" aria-label="Tutup" title="Tutup">${icon("x")}</button>
      </div>
      <div class="edit-body">
        <div class="field"><label>Cara membagi</label>
          <select id="spMode">
            <option value="duration">Per durasi (bagian sama panjang)</option>
            <option value="count">Jumlah bagian (dibagi rata)</option>
          </select>
        </div>
        <div class="field"><label id="spValLabel">Durasi tiap bagian (detik)</label>
          <input type="number" id="spValue" min="1" max="600" step="1" value="15" />
        </div>
        ${refField}
        <p class="settings-note" id="spInfo"></p>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" type="button" id="spCancel">Batal</button>
        <button class="btn primary" type="button" id="spGo">${icon("scissors")} Potong</button>
      </div>
    </div>`;
  $("#splitModal").classList.remove("hidden");
  $("#spCloseX").addEventListener("click", closeSplit);
  $("#spCancel").addEventListener("click", closeSplit);
  $("#spGo").addEventListener("click", saveSplit);
  const modeEl = $("#spMode");
  modeEl.addEventListener("change", () => {
    const dur = modeEl.value === "count";
    $("#spValLabel").textContent = dur ? "Jumlah bagian" : "Durasi tiap bagian (detik)";
    const v = $("#spValue");
    v.value = dur ? 6 : 15;
    v.min = dur ? 1 : 1;
    v.max = dur ? 60 : 600;
    _splitPreview();
  });
  $("#spValue").addEventListener("input", _splitPreview);
  $("#spRef")?.addEventListener("change", _splitPreview);
  _splitPreview();
}

function closeSplit() { $("#splitModal").classList.add("hidden"); }

async function saveSplit() {
  if (!STATE.currentId) return;
  const mode = $("#spMode").value;
  const value = Number($("#spValue").value) || (mode === "duration" ? 15 : 6);
  const ref = $("#spRef")?.value || "video";
  const payload = { mode, value };
  if (ref.startsWith("clip:")) { payload.ref = "clip"; payload.clip_id = ref.slice(5); }
  const btn = $("#spGo");
  if (btn) btn.disabled = true;
  try {
    const res = await api(`/api/jobs/${STATE.currentId}/split`, {
      method: "POST", body: JSON.stringify(payload),
    });
    toast(`Memotong jadi ${res.parts} bagian…`);
    closeSplit();
    STATE.clipSig = "";
    STATE.previewAsked = new Set();
    STATE.previewUntil = 0;
    pollDetail(true);
  } catch (e) { toast(e.message, true); }
  finally { if (btn) btn.disabled = false; }
}

/* ---------------------------------------------------------------- editor */
const OV_POSITIONS = [
  ["top-left", "Kiri atas"], ["top-center", "Tengah atas"], ["top-right", "Kanan atas"],
  ["middle-left", "Kiri tengah"], ["middle-center", "Tengah"], ["middle-right", "Kanan tengah"],
  ["bottom-left", "Kiri bawah"], ["bottom-center", "Tengah bawah"], ["bottom-right", "Kanan bawah"],
];

async function loadAudio(force = false) {
  if (STATE.audioLoaded && !force) return STATE.audioAssets;
  try {
    const data = await api("/api/assets/audio");
    STATE.audioAssets = data.items || [];
    STATE.audioLoaded = true;
  } catch {
    STATE.audioAssets = [];
  }
  return STATE.audioAssets;
}

function overlayRowHtml(ov) {
  ov = ov || {};
  const pos = ov.pos || "bottom-center";
  const opts = OV_POSITIONS.map(([v, l]) =>
    `<option value="${v}" ${pos === v ? "selected" : ""}>${l}</option>`).join("");
  const color = "#" + String(ov.color || "FFFFFF").replace("#", "").toUpperCase().slice(0, 6);
  return `<div class="ov-row">
    <input class="ov-text" type="text" maxlength="200" placeholder="Tulis teks overlay…" value="${esc(ov.text || "")}" />
    <div class="ov-line">
      <label class="ov-f"><span>Mulai</span><input class="ov-start" type="number" min="0" step="0.1" value="${Number(ov.start || 0).toFixed(1)}"></label>
      <label class="ov-f"><span>Selesai</span><input class="ov-end" type="number" min="0" step="0.1" value="${Number(ov.end || 3).toFixed(1)}"></label>
      <label class="ov-f"><span>Posisi</span><select class="ov-pos">${opts}</select></label>
      <label class="ov-f"><span>Ukuran</span><input class="ov-size" type="number" min="20" max="160" value="${Number(ov.size || 52)}"></label>
      <label class="ov-f"><span>Warna</span><input class="ov-color" type="color" value="${color}"></label>
      <label class="switch ov-bold-w"><input class="ov-bold" type="checkbox" ${ov.bold !== false ? "checked" : ""}> tebal</label>
      <button class="btn small danger ov-del" type="button" title="Hapus teks ini">${icon("trash")}</button>
    </div>
  </div>`;
}

function refreshAudioSelect(selectFile) {
  const sel = $("#edrAudio");
  if (!sel) return;
  const cur = selectFile !== undefined ? selectFile : sel.value;
  sel.innerHTML = `<option value="">Tanpa audio tambahan</option>` +
    STATE.audioAssets.map(a =>
      `<option value="${esc(a.file)}" ${a.file === cur ? "selected" : ""}>${esc(a.name)}</option>`).join("");
  const c = $("#auCount");
  if (c) c.textContent = `${STATE.audioAssets.length} file`;
  const del = $("#edrAudioDel");
  if (del) del.disabled = !sel.value;
}

async function openEditor(clipId) {
  const job = STATE.currentJob;
  const clip = (job?.clips || []).find(c => c.id === clipId);
  if (!clip) return toast("Klip tidak ditemukan.", true);
  STATE.editorClipId = clipId;
  await loadAudio();
  const clipDur = Math.max(0, Number(clip.end) - Number(clip.start));
  const done = clip.status === "done" && clip.file;
  const audioCfg = clip.audio || {};
  const audioOpts = [`<option value="">Tanpa audio tambahan</option>`]
    .concat(STATE.audioAssets.map(a =>
      `<option value="${esc(a.file)}" ${audioCfg.file === a.file ? "selected" : ""}>${esc(a.name)}</option>`))
    .join("");
  const overlays = Array.isArray(clip.overlays) ? clip.overlays : [];
  $("#editorModal").innerHTML = `
    <div class="modal-card editor-card">
      <div class="modal-head">
        <div><h3>${icon("scissors")} Editor klip</h3>
          <p>Tambah teks &amp; musik latar, lalu render ulang.</p></div>
        <button class="modal-x" type="button" id="edrCloseX" aria-label="Tutup" title="Tutup">${icon("x")}</button>
      </div>
      <div class="editor-body">
        <div class="editor-preview">
          ${done
            ? `<video src="/media/${esc(clip.file)}" ${clip.thumb ? `poster="/media/${esc(clip.thumb)}"` : ""} controls preload="metadata" playsinline></video>`
            : `<div class="preview-empty">${icon("film")}<span>Render klip dulu untuk melihat preview.<br />Perubahan tetap tersimpan &amp; diterapkan saat render.</span></div>`}
          <p class="settings-note">Durasi klip ${clipDur.toFixed(1)} dtk. Waktu overlay dihitung dari awal klip (0 – ${clipDur.toFixed(1)} dtk).</p>
        </div>
        <div class="editor-fields">
          <section class="settings-section">
            <div class="settings-section-head">
              <h4>Teks overlay</h4>
              <button class="btn small" type="button" id="ovAdd">${icon("plus")} Tambah teks</button>
            </div>
            <div id="ovList" class="ov-list">${overlays.map(overlayRowHtml).join("")}</div>
            <p class="settings-note">Teks ini muncul sendiri di video (bukan caption). Boleh lebih dari satu.</p>
          </section>
          <section class="settings-section">
            <div class="settings-section-head"><h4>Musik latar</h4><span class="muted" id="auCount">${STATE.audioAssets.length} file</span></div>
            <div class="field"><label>Pilih musik</label>
              <select id="edrAudio">${audioOpts}</select>
            </div>
            <div class="editor-audio-row">
              <label class="ov-f"><span>Volume (%)</span><input type="number" id="edrVol" min="0" max="200" value="${Number(audioCfg.volume ?? 35)}"></label>
              <label class="switch"><input type="checkbox" id="edrReplace" ${audioCfg.replace ? "checked" : ""}> ganti suara asli (tanpa narasi)</label>
            </div>
            <div class="logo-row">
              <input type="file" id="edrAudioFile" accept="audio/*" />
              <button class="btn small danger" type="button" id="edrAudioDel" ${audioCfg.file ? "" : "disabled"}>Hapus file terpilih</button>
            </div>
            <p class="settings-note">Musik di-loop otomatis mengikuti durasi klip. Pilih “tanpa audio” untuk suara asli saja.</p>
          </section>
        </div>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" type="button" id="edrCancel">Batal</button>
        <button class="btn primary" type="button" id="edrSave">Simpan &amp; render</button>
      </div>
    </div>`;
  $("#editorModal").classList.remove("hidden");
  $("#edrCloseX").addEventListener("click", closeEditor);
  $("#edrCancel").addEventListener("click", closeEditor);
  $("#edrSave").addEventListener("click", saveEditor);
  $("#ovAdd").addEventListener("click", () => {
    $("#ovList").insertAdjacentHTML("beforeend", overlayRowHtml({
      start: 0, end: Math.min(3, clipDur || 3),
    }));
  });
  $("#ovList").addEventListener("click", (e) => {
    const del = e.target.closest(".ov-del");
    if (del) del.closest(".ov-row")?.remove();
  });
  const audioSel = $("#edrAudio");
  audioSel.addEventListener("change", () => {
    const del = $("#edrAudioDel");
    if (del) del.disabled = !audioSel.value;
  });
  $("#edrAudioFile").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (file) uploadAudioFile(file).catch(err => toast(err.message, true));
    e.target.value = "";
  });
  $("#edrAudioDel").addEventListener("click", () => deleteAudioAsset($("#edrAudio").value));
}

function closeEditor() {
  $("#editorModal").classList.add("hidden");
  STATE.editorClipId = null;
}

async function uploadAudioFile(file) {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch("/api/assets/audio", { method: "POST", body: fd });
  let data = {};
  try { data = await res.json(); } catch { /* ignore */ }
  if (!res.ok) throw new Error(data.detail || "Upload audio gagal.");
  STATE.audioLoaded = false;
  await loadAudio(true);
  refreshAudioSelect(data.item?.file || "");
  toast("Audio diunggah.");
}

async function deleteAudioAsset(file) {
  if (!file) return;
  if (!confirm("Hapus file musik ini? Klip yang memakainya akan kehilangan musik.")) return;
  const name = file.split("/").pop();
  try {
    await api(`/api/assets/audio/${encodeURIComponent(name)}`, { method: "DELETE" });
    STATE.audioLoaded = false;
    await loadAudio(true);
    refreshAudioSelect("");
    toast("Audio dihapus.");
  } catch (e) { toast(e.message, true); }
}

async function saveEditor() {
  const job = STATE.currentJob;
  const clipId = STATE.editorClipId;
  if (!job || !clipId) return;
  const overlays = [];
  $$("#ovList .ov-row").forEach(row => {
    const text = $(".ov-text", row).value.trim();
    if (!text) return;
    let start = Number($(".ov-start", row).value) || 0;
    let end = Number($(".ov-end", row).value) || 0;
    start = Math.max(0, start);
    if (end <= start) end = start + 1;
    overlays.push({
      text,
      start: Math.round(start * 100) / 100,
      end: Math.round(end * 100) / 100,
      pos: $(".ov-pos", row).value,
      size: Number($(".ov-size", row).value) || 52,
      color: $(".ov-color", row).value.replace("#", ""),
      bold: $(".ov-bold", row).checked,
    });
  });
  const audio = {
    file: $("#edrAudio").value || "",
    volume: Math.max(0, Math.min(200, Number($("#edrVol").value) || 0)),
    replace: $("#edrReplace").checked,
  };
  const btn = $("#edrSave");
  if (btn) btn.disabled = true;
  try {
    await api(`/api/jobs/${job.id}/clips/${clipId}`, {
      method: "PATCH", body: JSON.stringify({ overlays, audio }),
    });
    closeEditor();
    toast("Editor disimpan. Merender klip…");
    renderClips([clipId]);
  } catch (e) { toast(e.message, true); }
  finally { if (btn) btn.disabled = false; }
}

async function deleteSingleClip(clipId) {
  if (!STATE.currentId) return;
  if (!confirm("Hapus klip ini? Hasil render klip ini juga akan dihapus.")) return;
  try {
    await api(`/api/jobs/${STATE.currentId}/clips/${clipId}`, { method: "DELETE" });
    toast("Klip dihapus.");
    STATE.clipSig = "";
    await pollDetail(true);
  } catch (e) { toast(e.message, true); }
}

/* --------------------------------------------------------------- storage */
async function cleanupJob(jobId) {
  if (!jobId) return;
  if (!confirm("Hapus audio.wav dan potongan video sementara? Klip MP4 yang sudah jadi tetap aman. Transkrip ulang butuh audio, jadi video dari URL perlu diproses ulang.")) return;
  try {
    const res = await api(`/api/jobs/${jobId}/cleanup`, { method: "POST" });
    toast(`Cache dibersihkan (${fmtBytes(res.freed_bytes)}).`);
    if ($("#storageList")) await loadStorage();
  } catch (err) { toast(err.message, true); }
}

async function loadStorage() {
  const list = $("#storageList");
  if (!list) return;
  try {
    const data = await api("/api/storage");
    const totalEl = $("#storageTotal");
    if (totalEl) totalEl.textContent = `${fmtBytes(data.total_bytes)} di data/ · sisa disk ${fmtBytes(data.free_bytes)}`;
    const jobs = data.jobs || [];
    list.innerHTML = jobs.length ? jobs.map(j => `
      <div class="storage-row">
        <div class="storage-info">
          <b>${esc(j.title || j.id)}</b>
          <span>${fmtBytes(j.total_bytes)} · audio ${fmtBytes(j.audio_bytes)} · klip ${fmtBytes(j.clips_bytes)} · cache ${fmtBytes(j.cache_bytes)}</span>
        </div>
        <button class="btn small" data-cleanup="${esc(j.id)}"
          ${j.cache_bytes > 0 ? "" : "disabled"}>Hapus cache</button>
      </div>`).join("") : `<p class="muted">Belum ada file tersimpan.</p>`;
  } catch {
    list.innerHTML = `<p class="muted">Gagal membaca penyimpanan.</p>`;
  }
}

/* ------------------------------------------------------------------- logo */
async function uploadLogo(file) {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch("/api/upload-logo", { method: "POST", body: fd });
  let data = {};
  try { data = await res.json(); } catch { /* ignore */ }
  if (!res.ok) throw new Error(data.detail || "Upload logo gagal.");
  if (STATE.settings) {
    STATE.settings.render = { ...(STATE.settings.render || {}), watermark_image: data.path };
  }
  toast("Logo diunggah. Simpan pengaturan bila perlu.");
  openSettings();
}

async function clearLogo() {
  try {
    await api("/api/logo", { method: "DELETE" });
    if (STATE.settings) {
      STATE.settings.render = { ...(STATE.settings.render || {}), watermark_image: "" };
    }
    toast("Logo dihapus.");
    openSettings();
  } catch (err) { toast(err.message, true); }
}

/* ---------------------------------------------------------------- events */
document.addEventListener("click", async (e) => {
  if (!e.target.closest(".dd")) closeAllDropdowns();

  const cleanupBtn = e.target.closest("[data-cleanup]");
  if (cleanupBtn) return cleanupJob(cleanupBtn.dataset.cleanup);

  const editBtn = e.target.closest("[data-edit]");
  if (editBtn) {
    const kind = editBtn.dataset.edit;
    if (kind === "close") return closeEdit();
    if (kind === "save") return saveEditClip();
    if (kind === "clear") { $("#edCaption").value = ""; return; }
    if (kind === "fromtr") {
      const job = STATE.currentJob;
      const clip = (job?.clips || []).find(c => c.id === STATE.editClipId);
      if (clip) $("#edCaption").value = clipTranscript(job, clip, 2000);
      return;
    }
    return;
  }

  const card = e.target.closest(".job-card");
  if (card) return openJob(card.dataset.id);

  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const act = btn.dataset.act;

  if (act === "close") return closeDetail();
  if (act === "selectall") return toggleSelectAll();
  if (act === "rendersel") return renderClips([...STATE.selected]);
  if (act === "renderone") return renderClips([btn.dataset.clip]);
  if (act === "reanalyze") return reanalyze();
  if (act === "retranscribe") return retranscribe();
  if (act === "editclip") return openEditClip(btn.dataset.clip);
  if (act === "editor") return openEditor(btn.dataset.clip);
  if (act === "deleteclip") return deleteSingleClip(btn.dataset.clip);
  if (act === "copysub") return copyClipCaption(btn.dataset.clip);
  if (act === "splitopen") return openSplit();
  if (act === "cleanup") return cleanupJob(STATE.currentId);

  if (act === "cancel") {
    if (!STATE.currentId) return;
    try {
      await api(`/api/jobs/${STATE.currentId}/cancel`, { method: "POST" });
      toast("Membatalkan proses…");
      pollDetail(true);
    } catch (err) { toast(err.message, true); }
    return;
  }

  if (act === "delete") {
    if (!STATE.currentId) return;
    if (!confirm("Hapus proyek ini beserta semua file klipnya?")) return;
    try {
      await api(`/api/jobs/${STATE.currentId}`, { method: "DELETE" });
      toast("Proyek dihapus.");
      closeDetail();
    } catch (err) { toast(err.message, true); }
    return;
  }

  if (act === "reveal") {
    try { await api(`/api/jobs/${STATE.currentId}/reveal`, { method: "POST" }); }
    catch (err) { toast(err.message, true); }
  }
});

document.addEventListener("change", (e) => {
  const pick = e.target.closest("[data-pick]");
  if (!pick) return;
  const id = pick.dataset.pick;
  if (pick.checked) STATE.selected.add(id); else STATE.selected.delete(id);
  pick.closest(".clip")?.classList.toggle("selected", pick.checked);
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if ($(".dd.open")) { closeAllDropdowns(); return; }
    if (!$("#editorModal").classList.contains("hidden")) closeEditor();
    else if (!$("#uploadModal").classList.contains("hidden")) closeUpload();
    else if (!$("#splitModal").classList.contains("hidden")) closeSplit();
    else if (!$("#editModal").classList.contains("hidden")) closeEdit();
    else if (!$("#settingsModal").classList.contains("hidden")) closeSettings();
    else if (!$("#detail").classList.contains("hidden")) closeDetail();
  }
});

window.addEventListener("scroll", closeAllDropdowns, true);
window.addEventListener("resize", closeAllDropdowns);

/* ------------------------------------------------------------------ form */
$("#urlForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const url = $("#urlInput").value.trim();
  if (!url) return toast("Tempel link dulu ya.", true);
  const btn = e.target.querySelector("button");
  btn.disabled = true;
  try {
    const job = await api("/api/jobs", { method: "POST", body: JSON.stringify({ url }) });
    $("#urlInput").value = "";
    toast("Video masuk antrean. Proses berjalan di background.");
    await refreshJobs();
    openJob(job.id);
  } catch (err) {
    toast(err.message, true);
  } finally { btn.disabled = false; }
});

/* ---------------------------------------------------------------- upload */
const dropZone = $("#dropZone");
["dragenter", "dragover"].forEach(ev => dropZone.addEventListener(ev, (e) => {
  e.preventDefault(); dropZone.classList.add("dragover");
}));
["dragleave", "drop"].forEach(ev => dropZone.addEventListener(ev, (e) => {
  e.preventDefault(); dropZone.classList.remove("dragover");
}));
dropZone.addEventListener("drop", (e) => {
  const file = e.dataTransfer.files?.[0];
  if (file) openUpload(file);
});
$("#fileInput").addEventListener("change", (e) => {
  const file = e.target.files?.[0];
  if (file) openUpload(file);
  e.target.value = "";
});

// Tanyakan dulu cara memproses sebelum upload dimulai.
function openUpload(file) {
  if (STATE.uploading) return toast("Masih ada upload berjalan.", true);
  const defCount = Math.max(1, Math.min(60, Number(STATE.settings?.analysis?.clip_count) || 6));
  const meta = file.size ? ` · ${fmtBytes(file.size)}` : "";
  $("#uploadModal").innerHTML = `
    <div class="modal-card upload-card">
      <div class="modal-head">
        <div><h3>${icon("upload")} Proses video</h3>
          <p>${esc(file.name)}${meta} — pilih cara memprosesnya dulu.</p></div>
        <button class="modal-x" type="button" id="upCloseX" aria-label="Tutup" title="Tutup">${icon("x")}</button>
      </div>
      <div class="edit-body">
        <div class="field"><label>Cara memproses</label>
          <div class="choice-grid">
            <label class="choice">
              <input type="radio" name="upMode" value="viral" checked />
              <span><b>Cari momen viral</b><small>Transkripsi lalu AI memilih momen terbaik jadi klip pendek.</small></span>
            </label>
            <label class="choice">
              <input type="radio" name="upMode" value="split" />
              <span><b>Potong semua jadi bagian</b><small>Bagi video rata jadi beberapa bagian. Cepat, tanpa menunggu transkripsi.</small></span>
            </label>
          </div>
        </div>
        <div class="field" id="upViral">
          <label>Jumlah klip</label>
          <input type="number" id="upCount" min="1" max="60" step="1" value="${defCount}" />
          <p class="settings-note">Berapa klip yang kamu mau dari video ini. Makin banyak, makin lama analisisnya.</p>
        </div>
        <div class="field hidden" id="upSplitModeWrap">
          <label>Cara membagi</label>
          <select id="upSplitMode">
            <option value="duration">Per durasi (bagian sama panjang)</option>
            <option value="count">Jumlah bagian (dibagi rata)</option>
          </select>
        </div>
        <div class="field hidden" id="upSplitValWrap">
          <label id="upSplitLabel">Durasi tiap bagian (detik)</label>
          <input type="number" id="upSplitValue" min="1" max="600" step="1" value="15" />
          <p class="settings-note">Jumlah bagian dihitung otomatis setelah durasi video terbaca.</p>
        </div>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" type="button" id="upCancel">Batal</button>
        <button class="btn primary" type="button" id="upGo">${icon("play")} Mulai proses</button>
      </div>
    </div>`;
  $("#uploadModal").classList.remove("hidden");
  const syncMode = () => {
    const viral = $("#uploadModal input[name=upMode]:checked").value === "viral";
    $("#upViral").classList.toggle("hidden", !viral);
    $("#upSplitModeWrap").classList.toggle("hidden", viral);
    $("#upSplitValWrap").classList.toggle("hidden", viral);
  };
  $$("#uploadModal input[name=upMode]").forEach(r => r.addEventListener("change", syncMode));
  $("#upSplitMode").addEventListener("change", () => {
    const byCount = $("#upSplitMode").value === "count";
    $("#upSplitLabel").textContent = byCount ? "Jumlah bagian" : "Durasi tiap bagian (detik)";
    const v = $("#upSplitValue");
    v.value = byCount ? 4 : 15;
    v.max = byCount ? 60 : 600;
  });
  $("#upCloseX").addEventListener("click", closeUpload);
  $("#upCancel").addEventListener("click", closeUpload);
  $("#upGo").addEventListener("click", () => confirmUpload(file));
  $("#upGo").focus();
  syncMode();
}

function closeUpload() { $("#uploadModal").classList.add("hidden"); }

function confirmUpload(file) {
  const mode = $("#uploadModal input[name=upMode]:checked")?.value || "viral";
  const prefs = { mode };
  if (mode === "viral") {
    prefs.clip_count = Math.max(1, Math.min(60, Number($("#upCount").value) || 6));
  } else {
    prefs.split_mode = $("#upSplitMode").value;
    prefs.split_value = Math.max(1, Number($("#upSplitValue").value) || 15);
  }
  closeUpload();
  uploadFile(file, prefs);
}

function uploadFile(file, prefs = {}) {
  if (STATE.uploading) return toast("Masih ada upload berjalan.", true);
  STATE.uploading = true;
  const bar = $("#uploadBar");
  bar.classList.remove("hidden");
  const fill = $("div", bar), label = $("span", bar);
  label.textContent = `Mengunggah ${file.name}…`;
  const fd = new FormData();
  fd.append("file", file);
  if (prefs.mode === "split") {
    fd.append("mode", "split");
    fd.append("split_mode", prefs.split_mode || "duration");
    fd.append("split_value", String(prefs.split_value || 15));
  } else {
    fd.append("mode", "viral");
    if (prefs.clip_count) fd.append("clip_count", String(prefs.clip_count));
  }
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/upload");
  xhr.upload.onprogress = (e) => {
    if (!e.lengthComputable) return;
    const pct = Math.round(e.loaded / e.total * 100);
    fill.style.width = pct + "%";
    label.textContent = `Mengunggah… ${pct}%`;
  };
  xhr.onload = () => {
    STATE.uploading = false;
    bar.classList.add("hidden");
    fill.style.width = "0%";
    if (xhr.status >= 200 && xhr.status < 300) {
      const job = JSON.parse(xhr.responseText);
      toast("Upload selesai, memproses video…");
      refreshJobs();
      openJob(job.id);
    } else {
      let msg = "Upload gagal";
      try { msg = JSON.parse(xhr.responseText).detail || msg; } catch { /* ignore */ }
      toast(msg, true);
    }
  };
  xhr.onerror = () => {
    STATE.uploading = false;
    bar.classList.add("hidden");
    toast("Upload gagal (koneksi).", true);
  };
  xhr.send(fd);
}

/* --------------------------------------------------------------- settings */
async function loadSettings() {
  STATE.settings = await api("/api/settings");
  STATE.presets = await api("/api/presets");
}

function openSettings() {
  const s = STATE.settings || {};
  const w = s.whisper || {}, llm = s.llm || {}, an = s.analysis || {}, r = s.render || {}, dl = s.download || {};
  const langs = ["auto", "id", "en", "ms", "jv", "su", "zh", "ja", "ko", "hi", "es", "ar", "pt", "ru", "tr", "th", "vi"];
  const models = ["tiny", "base", "small", "medium", "large-v3"];
  const compute = ["int8", "int8_float16", "float16", "float32"];
  const presetOptions = Object.entries(STATE.presets).map(([k, p]) =>
    `<option value="${esc(k)}" ${r.preset === k ? "selected" : ""}>${esc(p.label || k)}</option>`).join("");
  $("#settingsModal").innerHTML = `
    <div class="modal-card settings-card">
      <div class="modal-head">
        <div>
          <h3>${icon("gear")} Pengaturan</h3>
          <p>Transkripsi, render, branding, dan penyimpanan.</p>
        </div>
        <button class="modal-x" type="button" id="setCloseX" aria-label="Tutup pengaturan" title="Tutup">${icon("x")}</button>
      </div>

      <section class="settings-section">
        <div class="settings-section-head"><h4>Transkripsi</h4><span>Whisper lokal</span></div>
        <div class="grid2">
          <div class="field"><label>Model Whisper</label>
            <select id="setModel">${models.map(m => `<option ${w.model === m ? "selected" : ""}>${m}</option>`).join("")}</select>
            <span class="hint">small = seimbang (default). medium = teks lebih akurat, ±2–3× lebih lama.</span>
          </div>
          <div class="field"><label>Device</label>
            <select id="setDevice">
              <option value="cpu" ${w.device === "cpu" ? "selected" : ""}>CPU</option>
              <option value="cuda" ${w.device === "cuda" ? "selected" : ""}>GPU (CUDA)</option>
            </select>
          </div>
          <div class="field"><label>Compute type</label>
            <select id="setCompute">${compute.map(c => `<option ${w.compute_type === c ? "selected" : ""}>${c}</option>`).join("")}</select>
          </div>
          <div class="field"><label>Bahasa audio</label>
            <select id="setLang">${langs.map(l => `<option ${l === (w.language || "auto") ? "selected" : ""}>${l}</option>`).join("")}</select>
          </div>
        </div>
        <p class="settings-note">Model lebih besar = lebih akurat tapi lebih lambat. <b>small</b> sudah bagus untuk Bahasa Indonesia. GPU butuh CUDA/cuDNN terpasang.</p>
      </section>

      <section class="settings-section">
        <div class="settings-section-head"><h4>Analisis klip</h4><span>Momen viral</span></div>
        <div class="grid2">
          <div class="field"><label>Jumlah klip</label>
            <input type="number" id="setCount" min="1" max="20" value="${an.clip_count || 6}" />
          </div>
          <div class="field"><label>Durasi klip (detik)</label>
            <div class="range-row">
              <input type="number" id="setMin" min="5" max="120" value="${an.min_sec || 18}" aria-label="Durasi minimum" />
              <span class="range-sep">–</span>
              <input type="number" id="setMax" min="10" max="180" value="${an.max_sec || 50}" aria-label="Durasi maksimum" />
            </div>
          </div>
        </div>
        <div class="toggle-row">
          <label class="switch"><input type="checkbox" id="setLlm" ${llm.enabled ? "checked" : ""} /> Pakai LLM untuk memilih momen</label>
          <span class="hint">Opsional. Tanpa LLM tetap jalan pakai skor heuristik lokal.</span>
        </div>
        <div id="llmFields" class="${llm.enabled ? "" : "hidden"}">
          <div class="field"><label>Base URL (OpenAI-compatible)</label>
            <input type="text" id="setBaseUrl" value="${esc(llm.base_url || "")}" placeholder="https://api.openai.com/v1" />
          </div>
          <div class="grid2">
            <div class="field"><label>Model</label>
              <input type="text" id="setLlmModel" value="${esc(llm.model || "")}" placeholder="gpt-4o-mini" />
            </div>
            <div class="field"><label>API key</label>
              <input type="password" id="setApiKey" value="${esc(llm.api_key || "")}" placeholder="sk-…" />
            </div>
          </div>
        </div>
      </section>

      <section class="settings-section">
        <div class="settings-section-head"><h4>Tampilan &amp; unduhan</h4><span>Render 9:16</span></div>
        <div class="grid2">
          <div class="field"><label>Gaya caption default</label>
            <select id="setPreset">${presetOptions}</select>
          </div>
          <div class="field"><label>Layout default</label>
            <select id="setLayout">
              <option value="crop" ${r.layout === "crop" ? "selected" : ""}>Crop penuh 9:16</option>
              <option value="blur" ${r.layout === "blur" ? "selected" : ""}>Blur background</option>
              <option value="fit" ${r.layout === "fit" ? "selected" : ""}>Fit + letterbox</option>
            </select>
          </div>
          <div class="field"><label>Fokus pembicara</label>
            <label class="switch"><input type="checkbox" id="setSmart" ${r.smart_crop !== false ? "checked" : ""} /> crop mengikuti orang yang bicara</label>
          </div>
          <div class="field"><label>Kualitas unduhan</label>
            <select id="setHeight">
              <option value="360" ${Number(dl.max_height) === 360 ? "selected" : ""}>360p (paling cepat)</option>
              <option value="480" ${Number(dl.max_height) === 480 ? "selected" : ""}>480p</option>
              <option value="720" ${Number(dl.max_height) === 720 ? "selected" : ""}>720p (disarankan)</option>
              <option value="1080" ${Number(dl.max_height) === 1080 ? "selected" : ""}>1080p (paling lambat)</option>
            </select>
          </div>
        </div>
        <p class="settings-note">Video diunduh <b>per bagian klip</b> sesuai kualitas ini. Audio tetap diunduh penuh (kecil) untuk transkrip.</p>
      </section>

      <section class="settings-section">
        <div class="settings-section-head"><h4>Watermark &amp; logo</h4><span>Branding</span></div>
        <div class="grid2">
          <div class="field"><label>Watermark teks</label>
            <input type="text" id="setWmText" value="${esc(r.watermark_text || "")}" placeholder="mis. @namakamu" maxlength="60" />
          </div>
          <div class="field"><label>Posisi watermark</label>
            <select id="setWmPos">
              <option value="top-right" ${r.watermark_pos === "top-right" ? "selected" : ""}>Kanan atas</option>
              <option value="top-left" ${r.watermark_pos === "top-left" ? "selected" : ""}>Kiri atas</option>
              <option value="top-center" ${r.watermark_pos === "top-center" ? "selected" : ""}>Tengah atas</option>
              <option value="bottom-right" ${r.watermark_pos === "bottom-right" ? "selected" : ""}>Kanan bawah</option>
              <option value="bottom-left" ${r.watermark_pos === "bottom-left" ? "selected" : ""}>Kiri bawah</option>
              <option value="bottom-center" ${r.watermark_pos === "bottom-center" ? "selected" : ""}>Tengah bawah</option>
            </select>
          </div>
          <div class="field"><label>Opacity watermark (%)</label>
            <input type="number" id="setWmOpacity" min="5" max="100" value="${Number(r.watermark_opacity) || 55}" />
          </div>
          <div class="field"><label>Logo (PNG/JPG/WEBP, maks 8 MB)</label>
            <div class="logo-row">
              <input type="file" id="setLogoFile" accept="image/png,image/jpeg,image/webp" />
              ${r.watermark_image ? `<img class="logo-prev" src="/media/${esc(r.watermark_image)}" alt="logo" />` : `<span class="hint">Belum ada logo</span>`}
              ${r.watermark_image ? `<button class="btn small danger" type="button" id="setLogoClear">Hapus</button>` : ""}
            </div>
          </div>
          <div class="field"><label>Posisi logo</label>
            <select id="setLogoPos">
              <option value="bottom-right" ${r.logo_pos === "bottom-right" ? "selected" : ""}>Kanan bawah</option>
              <option value="bottom-left" ${r.logo_pos === "bottom-left" ? "selected" : ""}>Kiri bawah</option>
              <option value="top-right" ${r.logo_pos === "top-right" ? "selected" : ""}>Kanan atas</option>
              <option value="top-left" ${r.logo_pos === "top-left" ? "selected" : ""}>Kiri atas</option>
              <option value="center" ${r.logo_pos === "center" ? "selected" : ""}>Tengah</option>
            </select>
          </div>
          <div class="field"><label>Ukuran logo (% lebar video)</label>
            <input type="number" id="setLogoScale" min="8" max="40" value="${Math.round((Number(r.logo_scale) || 0.16) * 100)}" />
          </div>
        </div>
        <p class="settings-note">Kosongkan teks &amp; hapus logo untuk hasil tanpa watermark. Logo tampil di posisi yang dipilih saat render.</p>
      </section>

      <section class="settings-section">
        <div class="settings-section-head"><h4>Penyimpanan</h4><span id="storageTotal" class="muted">memuat…</span></div>
        <p class="settings-note">Audio &amp; potongan video sementara bisa dihapus kapan saja. Klip MP4 yang sudah jadi tidak terhapus.</p>
        <div id="storageList" class="storage-list"></div>
      </section>

      <div class="modal-actions">
        <button class="btn ghost" id="setCancel">Batal</button>
        <button class="btn primary" id="setSave">Simpan</button>
      </div>
    </div>`;
  $("#settingsModal").classList.remove("hidden");
  $("#setLlm").addEventListener("change", (e) => {
    $("#llmFields").classList.toggle("hidden", !e.target.checked);
  });
  $("#setCancel").addEventListener("click", closeSettings);
  $("#setCloseX").addEventListener("click", closeSettings);
  $("#setSave").addEventListener("click", saveSettings);
  $("#setLogoFile")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (file) uploadLogo(file).catch(err => toast(err.message, true));
  });
  $("#setLogoClear")?.addEventListener("click", clearLogo);
  enhanceSelects($("#settingsModal"));
  loadStorage();
}

function closeSettings() { $("#settingsModal").classList.add("hidden"); }

async function saveSettings() {
  const patch = {
    whisper: {
      model: $("#setModel").value,
      device: $("#setDevice").value,
      compute_type: $("#setCompute").value,
      language: $("#setLang").value,
    },
    llm: {
      enabled: $("#setLlm").checked,
      base_url: $("#setBaseUrl").value.trim(),
      model: $("#setLlmModel").value.trim(),
      api_key: $("#setApiKey").value.trim(),
    },
    analysis: {
      clip_count: Number($("#setCount").value) || 6,
      min_sec: Number($("#setMin").value) || 18,
      max_sec: Number($("#setMax").value) || 50,
    },
    render: {
      preset: $("#setPreset").value,
      layout: $("#setLayout").value,
      smart_crop: $("#setSmart").checked,
      watermark_text: $("#setWmText").value.trim(),
      watermark_pos: $("#setWmPos").value,
      watermark_opacity: Math.min(100, Math.max(5, Number($("#setWmOpacity").value) || 55)),
      watermark_image: STATE.settings?.render?.watermark_image || "",
      logo_pos: $("#setLogoPos").value,
      logo_scale: Math.min(0.4, Math.max(0.08, (Number($("#setLogoScale").value) || 16) / 100)),
    },
    download: {
      max_height: Number($("#setHeight").value) || 720,
    },
  };
  try {
    STATE.settings = await api("/api/settings", { method: "POST", body: JSON.stringify(patch) });
    toast("Pengaturan disimpan.");
    closeSettings();
  } catch (e) { toast(e.message, true); }
}

/* ------------------------------------------------------------------ poll */
async function pollDetail(force = false) {
  if (!STATE.currentId) return;
  const job = STATE.currentJob;
  const missingPreviews = (job?.clips || []).some(c => !c.preview);
  const previewsPending = Date.now() < STATE.previewUntil && missingPreviews;
  const active = !job || force || previewsPending || ACTIVE.has(job.status) ||
    (job.clips || []).some(c => c.status === "rendering");
  if (!active) return;
  try {
    const fresh = await api(`/api/jobs/${STATE.currentId}`);
    updateDetail(fresh);
  } catch (err) {
    if (String(err.message || "").includes("tidak ditemukan")) closeDetail();
  }
}

async function tick() {
  await refreshJobs();
  await pollDetail();
  setTimeout(tick, 2200);
}

async function init() {
  try {
    const h = await api("/api/health");
    const el = $("#health");
    el.textContent = h.ffmpeg ? "ffmpeg siap · lokal" : "ffmpeg tidak ditemukan";
    el.classList.add(h.ffmpeg ? "ok" : "bad");
    if (h.max_upload_mb) {
      const mb = Number(h.max_upload_mb);
      const label = mb >= 1024 && mb % 1024 === 0 ? `${mb / 1024} GB` : `${mb} MB`;
      const hint = $("#uploadHint");
      if (hint) hint.textContent = `MP4, MOV, MKV, MP3 · maks ${label}`;
    }
  } catch {
    $("#health").textContent = "server offline";
    $("#health").classList.add("bad");
  }
  try { await loadSettings(); } catch { /* ignore */ }
  $("#btnSettings").addEventListener("click", openSettings);
  await refreshJobs();
  tick();
}

init();
