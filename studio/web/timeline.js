// 시간 계산은 studio/core/timeline.py 와 같은 식이다 (미리보기·렌더 불일치 방지, 스펙 §7-3).
// 아래 함수들은 tools/check_js_timeline.py 로 파이썬과 값이 같은지 검사한다.
export const CFG = { zoomPerSec: 0.025, maxFreeze: 2.0, minPx: 20, maxPx: 240, fps: 30 };

export const r4 = (x) => Math.round(x * 10000) / 10000;
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

export function clipDuration(c) {
  if (c.kind === "still") return c.out - c.in;
  const sp = c.speed || 1.0;
  return (c.out - c.in) / sp + (c.freeze_tail || 0);
}
export function clipStarts(p) {
  let t = 0; const out = [];
  for (const c of p.clips) { out.push(t); t += clipDuration(c); }
  return out;
}
export const totalDuration = (p) => p.clips.reduce((s, c) => s + clipDuration(c), 0);
export const frameSnap = (t, fps = CFG.fps) => Math.round(t * fps) / fps;
export function isZoomIn(c) { // ffmpeg.py segment_args 와 같은 규칙: 클립 id 숫자가 짝수면 줌인
  const d = (c.id || "").replace(/\D/g, "");
  return (parseInt(d || "0", 10) % 2) === 0;
}
export function normalize(p) { // timeline.py normalize() 와 같다
  const total = r4(totalDuration(p));
  p.meta.duration = total;
  for (const a of p.audio || []) {
    if (a.role === "narration") { a.in = 0; a.out = total; }
    else if (a.out - a.in > total) a.out = r4(a.in + total);
  }
}
export function clipIndexAt(p, t, starts = clipStarts(p)) {
  let i = 0;
  for (let k = 0; k < p.clips.length; k++) if (t >= starts[k] - 1e-9) i = k;
  return i;
}
export function newClipId(p) {
  const n = Math.max(0, ...p.clips.map((c) => parseInt(c.id.slice(1), 10) || 0)) + 1;
  return "c" + String(n).padStart(3, "0");
}
export function fmtTime(t) {
  t = Math.max(0, t);
  const m = Math.floor(t / 60), s = t - m * 60;
  return String(m).padStart(2, "0") + ":" + s.toFixed(2).padStart(5, "0");
}

const TRACKS = ["V1", "T1", "A1", "A2"];

export class Timeline {
  constructor(app) {
    this.app = app;
    this.scroll = document.getElementById("tlScroll");
    this.inner = document.getElementById("tlInner");
    this.px = 60;
    this.drag = null;
    this.insEl = null;
    this.scroll.addEventListener("wheel", (e) => this.onWheel(e), { passive: false });
    this.inner.addEventListener("pointerdown", (e) => this.onDown(e));
    this.inner.addEventListener("dblclick", (e) => this.onDbl(e));
    this.inner.addEventListener("contextmenu", (e) => this.onCtx(e));
    window.addEventListener("pointermove", (e) => this.onMove(e));
    window.addEventListener("pointerup", (e) => this.onUp(e));
  }
  get p() { return this.app.project; }
  x(t) { return t * this.px; }
  t(clientX) { return (clientX - this.inner.getBoundingClientRect().left) / this.px; }

  // ------------------------------------------------------------ 줌/스크롤
  setZoom(px, anchorClientX) {
    const old = this.px;
    px = clamp(px, CFG.minPx, CFG.maxPx);
    if (px === old) return;
    const rect = this.scroll.getBoundingClientRect();
    const ax = anchorClientX != null ? anchorClientX - rect.left : rect.width / 2;
    const tAnchor = (this.scroll.scrollLeft + ax) / old;
    this.px = px;
    this.render();
    this.scroll.scrollLeft = tAnchor * px - ax;
    document.getElementById("zoomVal").textContent = Math.round(px) + " px/s";
  }
  fitAll() {
    const w = this.scroll.clientWidth - 40;
    this.setZoom(w / Math.max(1, this.p.meta.duration));
  }
  fitClip(id) {
    const i = this.p.clips.findIndex((c) => c.id === id);
    if (i < 0) return;
    const st = clipStarts(this.p)[i], d = clipDuration(this.p.clips[i]);
    this.setZoom((this.scroll.clientWidth - 60) / Math.max(0.5, d));
    this.scroll.scrollLeft = st * this.px - 30;
  }
  onWheel(e) {
    e.preventDefault();
    if (e.shiftKey) { this.scroll.scrollLeft += e.deltaY || e.deltaX; return; }
    this.setZoom(this.px * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX);
  }
  ensureVisible(t) {
    const x = t * this.px, l = this.scroll.scrollLeft, w = this.scroll.clientWidth;
    if (x < l + 20 || x > l + w - 40) this.scroll.scrollLeft = Math.max(0, x - w * 0.3);
  }

  // ------------------------------------------------------------ 그리기
  render() {
    const p = this.p; if (!p) return;
    const total = Math.max(p.meta.duration + 3, 10);
    const W = Math.ceil(total * this.px) + 120;
    const starts = clipStarts(p);
    const sel = this.app.sel || {};
    const cls = (tr, id) => (sel.track === tr && sel.id === id ? " sel" : "");
    let h = `<div class="ruler" data-ruler="1">${this.ticks(total)}</div>`;

    h += '<div class="lane" data-lane="V1">';
    p.clips.forEach((c, i) => {
      const d = clipDuration(c), thumb = this.app.thumbForClip(c);
      const style = `left:${this.x(starts[i])}px;width:${Math.max(4, this.x(d))}px;` + (thumb ? `background-image:linear-gradient(#0006,#0009),url('${thumb}');` : "");
      const tr = i > 0 && c.transition && c.transition.type === "crossfade" ? "디졸브" : (i > 0 ? "컷" : "");
      h += `<div class="blk v${cls("V1", c.id)}" data-track="V1" data-id="${c.id}" style="${style}" title="${c.id} ${c.scene_id} ${c.kind} ${d.toFixed(2)}s (in ${c.in.toFixed(2)} out ${c.out.toFixed(2)}${c.freeze_tail ? " +얼림 " + c.freeze_tail.toFixed(2) : ""})">
        <div class="h l"></div><div class="h r"></div><span class="txt">${c.scene_id} · ${d.toFixed(1)}s</span>
        <div class="meta"><span>${c.kind === "still" ? "정지컷" : "영상 ×" + (c.speed || 1)}${c.freeze_tail ? " ❄" : ""}</span><span>${tr}</span></div></div>`;
    });
    h += "</div>";

    h += '<div class="lane" data-lane="T1">';
    for (const s of p.subtitles) {
      h += `<div class="blk t${cls("T1", s.id)}" data-track="T1" data-id="${s.id}" style="left:${this.x(s.start)}px;width:${Math.max(6, this.x(s.end - s.start))}px" title="${esc(s.text)}">
        <div class="h l"></div><div class="h r"></div>${esc(s.text)}</div>`;
    }
    h += "</div>";

    h += '<div class="lane" data-lane="A1">';
    for (const n of p.narration) {
      h += `<div class="blk a1${cls("A1", n.id)}" data-track="A1" data-id="${n.id}" style="left:${this.x(n.start)}px;width:${Math.max(6, this.x(n.duration))}px" title="${esc(n.text)}">
        <div class="wf"></div><div class="h l"></div><div class="h r"></div><span style="position:relative">${n.id} ${esc(n.text)}</span></div>`;
    }
    h += "</div>";

    h += '<div class="lane" data-lane="A2">';
    for (const a of p.audio.filter((x) => x.role === "bgm")) {
      const span = a.out - a.in;
      const name = a.src.split("/").pop();
      h += `<div class="blk a2${cls("A2", a.id)}" data-track="A2" data-id="${a.id}" style="left:${this.x(a.start)}px;width:${Math.max(6, this.x(span))}px" title="${esc(a.src)}">
        <div class="wf"></div><div class="h l"></div><div class="h r"></div><span style="position:relative">BGM ${esc(name)} · ${a.gain_db}dB${a.duck_db ? " · 덕킹 " + a.duck_db : ""}</span></div>`;
    }
    h += "</div>";
    h += '<div id="playhead"></div>';
    this.inner.style.width = W + "px";
    this.inner.innerHTML = h;
    this.ph = document.getElementById("playhead");
    this.insEl = null;
    this.setPlayhead(this.app.playhead || 0);
    document.getElementById("zoomVal").textContent = Math.round(this.px) + " px/s";
  }
  ticks(total) {
    const steps = [0.5, 1, 2, 5, 10, 15, 30, 60];
    const step = steps.find((s) => s * this.px >= 70) || 60;
    let h = "";
    const minor = step / 5;
    for (let t = 0; t <= total + 1e-6; t += minor) {
      const big = Math.abs(t / step - Math.round(t / step)) < 1e-6;
      h += `<div class="tick${big ? "" : " minor"}" style="left:${this.x(t)}px">${big ? fmtTime(t).replace(/^00:/, "") + "s" : ""}</div>`;
    }
    return h;
  }
  updateSelection() {   // DOM 을 다시 만들지 않고 선택 표시만 바꾼다 (더블클릭·드래그 도중 요소가 사라지면 안 된다)
    const sel = this.app.sel || {};
    this.inner.querySelectorAll(".blk").forEach((b) => b.classList.toggle("sel", b.dataset.track === sel.track && b.dataset.id === sel.id));
  }
  setPlayhead(t) { if (this.ph) this.ph.style.left = this.x(t) + "px"; }

  // ------------------------------------------------------------ 스냅
  candidates(exclude) {
    const p = this.p, c = [0, this.app.playhead || 0, p.meta.duration];
    clipStarts(p).forEach((s, i) => { c.push(s, s + clipDuration(p.clips[i])); });
    for (const s of p.subtitles) if (`T1:${s.id}` !== exclude) c.push(s.start, s.end);
    for (const n of p.narration) if (`A1:${n.id}` !== exclude) c.push(n.start, n.start + n.duration);
    return c;
  }
  snapT(t, exclude, shift) {
    if (shift) return t;
    const th = 8 / this.px;
    let best = null, bd = th;
    for (const c of this.candidates(exclude)) { const d = Math.abs(c - t); if (d < bd) { bd = d; best = c; } }
    return best !== null ? best : Math.round(t * 10) / 10;
  }

  // ------------------------------------------------------------ 포인터
  onDown(e) {
    if (e.button !== 0) return;
    const blk = e.target.closest(".blk");
    if (e.target.closest(".inline-edit")) return;
    if (!blk) {
      if (e.target.closest("[data-ruler]") || e.target.closest(".lane")) {
        this.app.select(null);
        this.drag = { mode: "scrub" };
        this.app.pause();
        this.app.seek(clamp(this.t(e.clientX), 0, this.p.meta.duration));
      }
      return;
    }
    const track = blk.dataset.track, id = blk.dataset.id;
    this.app.select(track, id);
    const handle = e.target.classList.contains("h") ? (e.target.classList.contains("l") ? "l" : "r") : null;
    this.drag = { track, id, mode: handle ? "trim-" + handle : "move", x0: e.clientX, moved: false,
                  base: JSON.stringify(this.p), blk, orig: this.findItem(track, id) && JSON.parse(JSON.stringify(this.findItem(track, id))) };
    if (track === "V1") {
      const i = this.p.clips.findIndex((c) => c.id === id);
      this.drag.idx = i; this.drag.starts = clipStarts(this.p);
    }
    e.preventDefault();
  }
  findItem(track, id) {
    const p = this.p;
    if (track === "V1") return p.clips.find((c) => c.id === id);
    if (track === "T1") return p.subtitles.find((c) => c.id === id);
    if (track === "A1") return p.narration.find((c) => c.id === id);
    return p.audio.find((c) => c.id === id);
  }
  onMove(e) {
    const d = this.drag; if (!d) return;
    if (d.mode === "scrub") { this.app.seek(clamp(this.t(e.clientX), 0, this.p.meta.duration)); return; }
    const dx = e.clientX - d.x0;
    if (!d.moved && Math.abs(dx) < 4) return;
    if (!d.moved) { d.moved = true; this.app.pause(); }   // 편집 중 소리 겹침 방지 (스펙 §7-3)
    const dt = dx / this.px, shift = e.shiftKey;
    const ex = `${d.track}:${d.id}`;
    const it = this.findItem(d.track, d.id), o = d.orig;
    if (d.track === "V1") return this.dragClip(d, it, o, dt, shift, e);
    if (d.track === "T1") {
      const len = o.end - o.start;
      if (d.mode === "move") {
        let s = this.snapT(o.start + dt, ex, shift), en = this.snapT(o.start + dt + len, ex, shift);
        if (Math.abs(en - (o.start + dt + len)) < Math.abs(s - (o.start + dt))) s = en - len;
        s = clamp(s, 0, Math.max(0, this.p.meta.duration - len));
        it.start = r4(s); it.end = r4(s + len);
      } else if (d.mode === "trim-l") it.start = r4(clamp(this.snapT(o.start + dt, ex, shift), 0, o.end - 0.2));
      else it.end = r4(Math.max(o.start + 0.2, this.snapT(o.end + dt, ex, shift)));
    } else if (d.track === "A1") {
      const tin = o.trim_in || 0;
      if (d.mode === "move") {
        let s = this.snapT(o.start + dt, ex, shift), en = this.snapT(o.start + dt + o.duration, ex, shift);
        if (Math.abs(en - (o.start + dt + o.duration)) < Math.abs(s - (o.start + dt))) s = en - o.duration;
        it.start = r4(Math.max(0, s));
      } else if (d.mode === "trim-l") {
        let v = this.snapT(o.start + dt, ex, shift) - o.start;
        v = clamp(v, Math.max(-tin, -o.start), o.duration - 0.2);
        it.start = r4(o.start + v); it.trim_in = r4(tin + v); it.duration = r4(o.duration - v);
        if (it.trim_in <= 0) delete it.trim_in;
      } else {
        const full = this.app.srcLen(o.audio);
        let dur = Math.max(0.2, this.snapT(o.start + o.duration + dt, ex, shift) - o.start);
        if (full) dur = Math.min(dur, full - tin);
        it.duration = r4(dur);
      }
    } else if (d.track === "A2") {
      const span = o.out - o.in;
      if (d.mode === "move") it.start = r4(Math.max(0, this.snapT(o.start + dt, ex, shift)));
      else if (d.mode === "trim-l") {
        let v = this.snapT(o.start + dt, ex, shift) - o.start;
        v = clamp(v, Math.max(-o.in, -o.start), span - 0.5);
        it.start = r4(o.start + v); it.in = r4(o.in + v);
      } else {
        const en = this.snapT(o.start + span + dt, ex, shift);
        it.out = r4(Math.max(o.in + 0.5, o.in + (en - o.start)));
      }
    }
    this.app.liveChange();
  }
  dragClip(d, it, o, dt, shift, e) {
    const p = this.p, i = d.idx, st = d.starts[i], dur0 = clipDuration(o), fps = p.meta.fps || CFG.fps;
    const ex = `V1:${d.id}`;
    if (d.mode === "move") {
      d.blk.classList.add("dragging");
      d.blk.style.transform = `translateX(${e.clientX - d.x0}px)`;
      const tp = this.t(e.clientX);
      const others = p.clips.map((c, k) => k).filter((k) => k !== i);
      let ins = 0;
      for (const k of others) if (d.starts[k] + clipDuration(p.clips[k]) / 2 < tp) ins++;
      d.ins = ins;
      const b = ins <= i ? ins : ins + 1;
      const bt = b === 0 ? 0 : d.starts[b - 1] + clipDuration(p.clips[b - 1]);
      if (!this.insEl) { this.insEl = document.createElement("div"); this.insEl.id = "ins"; this.inner.appendChild(this.insEl); }
      this.insEl.style.left = this.x(bt) - 1 + "px";
      return;
    }
    const left = d.mode === "trim-l";
    const endT = this.snapT(st + (left ? dur0 - dt : dur0 + dt), ex, shift);
    let T = frameSnap(Math.max(0.1, endT - st), fps);
    if (it.kind === "still") { it.in = 0; it.out = r4(T); it.freeze_tail = 0; }
    else if (left) {
      const sp = o.speed || 1;
      let inN = o.in + (dur0 - T) * sp;
      inN = clamp(inN, 0, o.out - 0.1 * sp);
      it.in = r4(frameSnap(inN, fps));
    } else {
      const sp = o.speed || 1, L = this.app.srcLen(o.src);
      const avail = L != null ? (L - o.in) / sp : Infinity;
      if (T <= avail + 1e-6) { it.out = r4(o.in + T * sp); it.freeze_tail = 0; }
      else { it.out = r4(L); it.freeze_tail = r4(Math.min(CFG.maxFreeze, T - avail)); }
    }
    this.app.liveChange();
  }
  onUp() {
    const d = this.drag; if (!d) return;
    this.drag = null;
    if (this.insEl) { this.insEl.remove(); this.insEl = null; }
    if (d.mode === "scrub") return;
    if (!d.moved) return;
    if (d.track === "V1" && d.mode === "move") {
      d.blk.style.transform = ""; d.blk.classList.remove("dragging");
      if (d.ins !== d.idx) this.app.ops.moveClip(d.id, d.ins);
      else this.app.render();
      return;
    }
    this.app.endLive(d.base, d.track === "V1" ? "컷 트림" : d.track === "T1" ? "자막 편집" : d.track === "A1" ? "나레이션 편집" : "BGM 편집");
  }
  onDbl(e) {
    const blk = e.target.closest(".blk"); if (!blk) return;
    const { track, id } = blk.dataset;
    if (track === "T1") this.editSubtitle(blk, id);
    else if (track === "V1") this.app.playRange("V1", id);
    else if (track === "A1") this.app.playRange("A1", id);
  }
  editSubtitle(blk, id) {
    const s = this.p.subtitles.find((x) => x.id === id); if (!s) return;
    const ta = document.createElement("textarea");
    ta.className = "inline-edit"; ta.value = s.text;
    ta.style.left = blk.offsetLeft + "px"; ta.style.top = (blk.parentElement.offsetTop + 4) + "px";
    ta.style.width = Math.max(220, blk.offsetWidth) + "px";
    this.inner.appendChild(ta); ta.focus(); ta.select();
    let done = false;
    const finish = (ok) => {
      if (done) return; done = true;
      const v = ta.value.replace(/\r/g, "");
      ta.remove();
      if (ok && v.trim() && v !== s.text) this.app.ops.setSubtitleText(id, v);
    };
    ta.addEventListener("blur", () => finish(true));
    ta.addEventListener("keydown", (ev) => {
      ev.stopPropagation();
      if (ev.key === "Escape") finish(false);
      else if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) finish(true);
    });
    ta.addEventListener("pointerdown", (ev) => ev.stopPropagation());
  }
  onCtx(e) {
    const blk = e.target.closest(".blk"); if (!blk) return;
    e.preventDefault();
    const { track, id } = blk.dataset;
    this.app.select(track, id);
    this.app.openContext(track, id, e.clientX, e.clientY);
  }
}
