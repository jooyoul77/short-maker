// 미리보기 엔진 (스펙 §7-3): video 2개 더블 버퍼링 + rAF 시계 + DOM 자막 + A1/A2 오디오.
// 시간 계산은 timeline.js(= core/timeline.py 와 같은 식)만 쓴다.
import { CFG, clipDuration, clipStarts, clipIndexAt, isZoomIn, clamp } from "./timeline.js";

const media = (src) => "/media/" + src.split("/").map(encodeURIComponent).join("/");
const db = (x) => Math.pow(10, x / 20);

export class Preview {
  constructor(app) {
    this.app = app;
    this.stage = document.getElementById("stage");
    this.frame = document.getElementById("frame");
    this.subEl = document.getElementById("sub");
    this.safe = document.getElementById("safe");
    this.slots = [...this.frame.querySelectorAll(".slot")].map((el) => ({ el, vid: el.querySelector("video"), img: el.querySelector("img"), src: null, key: null }));
    this.t = 0; this.playing = false; this.rate = 1;
    this.basePerf = 0; this.baseT = 0;
    this.master = 0.8;
    this.lens = new Map();      // src -> 길이(초)
    this.audio = new Map();     // key -> HTMLAudioElement
    this.subText = null;
    this.range = null;          // 구간 재생 {end}
    this.lastSeek = [0, 0];
    new ResizeObserver(() => this.layout()).observe(this.stage);
    requestAnimationFrame(() => this.tick());
  }
  get p() { return this.app.project; }

  // ------------------------------------------------------------ 레이아웃 (9:16 레터박스)
  layout() {
    const w0 = this.stage.clientWidth - 12, h0 = this.stage.clientHeight - 12;
    if (w0 <= 0 || h0 <= 0) return;
    const h = Math.min(h0, w0 * 16 / 9), w = h * 9 / 16;
    this.frame.style.width = w + "px"; this.frame.style.height = h + "px";
    this.fh = h;
    this.styleSubtitle();
  }
  styleSubtitle() {
    const p = this.p; if (!p || !this.fh) return;
    const st = Object.values(p.subtitle_styles)[0]; if (!st) return;
    const k = this.fh / p.meta.height;     // PlayRes(1920) -> 화면 픽셀
    const s = this.subEl.style;
    s.fontSize = st.size * k + "px";
    s.bottom = st.margin_v * k + "px";
    s.left = st.margin_l * k + "px"; s.right = st.margin_r * k + "px";
    s.webkitTextStroke = Math.max(1, st.outline * 2 * k) + "px #000";
    this.safe.style.bottom = st.margin_v * k + "px";
  }

  // ------------------------------------------------------------ 길이 조회 (트림 한계·오디오 반복)
  probe(src) {
    if (this.lens.has(src)) return this.lens.get(src);
    this.lens.set(src, null);
    const isAudio = /\.(wav|mp3|m4a|aac)$/i.test(src);
    const el = document.createElement(isAudio ? "audio" : "video");
    el.preload = "metadata"; el.muted = true;
    el.onloadedmetadata = () => { this.lens.set(src, el.duration); el.removeAttribute("src"); el.load(); this.app.onLength?.(src); };
    el.onerror = () => { this.lens.set(src, undefined); };
    el.src = media(src);
    return null;
  }
  len(src) { const v = this.lens.get(src); if (v === undefined && !this.lens.has(src)) this.probe(src); return v ?? null; }

  // ------------------------------------------------------------ 재생 제어
  seek(t) {
    this.t = clamp(t, 0, this.p.meta.duration);
    this.baseT = this.t; this.basePerf = performance.now();
    this.range = null;
    this.render(true);
    this.app.onTick(this.t);
  }
  play(rate = 1) {
    if (this.playing && rate === this.rate) return;
    if (this.t >= this.p.meta.duration - 0.02 && rate > 0) this.t = 0;
    this.rate = rate; this.playing = true;
    this.baseT = this.t; this.basePerf = performance.now();
    this.app.onPlayState(true);
  }
  pause() {
    if (!this.playing) return;
    this.playing = false; this.range = null; this.rate = 1;
    for (const s of this.slots) s.vid.pause();
    for (const a of this.audio.values()) a.pause();
    this.app.onPlayState(false);
  }
  toggle() { this.playing ? this.pause() : this.play(1); }
  playRange(start, end) { this.seek(start); this.range = { end }; this.play(1); this.range = { end }; }
  refresh() { this.styleSubtitle(); this.render(true); }

  tick() {
    if (this.playing) {
      const now = performance.now();     // rAF 인자는 play() 직전 시각보다 이를 수 있어 직접 읽는다
      let t = this.baseT + Math.max(0, now - this.basePerf) / 1000 * this.rate;
      const end = this.range ? this.range.end : this.p.meta.duration;
      if (t >= end || (this.rate < 0 && t <= 0)) { t = clamp(t, 0, end); this.t = t; this.pause(); this.render(true); this.app.onTick(t); }
      else { this.t = t; this.render(false); this.app.onTick(t); }
    }
    requestAnimationFrame(() => this.tick());
  }

  // ------------------------------------------------------------ 한 프레임 그리기
  render(force) {
    const p = this.p; if (!p || !p.clips.length) return;
    const t = this.t, starts = clipStarts(p), idx = clipIndexAt(p, t, starts);
    const c = p.clips[idx], local = t - starts[idx];
    const layers = [{ i: idx, local, alpha: 1 }];
    const tr = c.transition;
    if (idx > 0 && tr && tr.type === "crossfade" && tr.duration > 0 && local < tr.duration) {
      layers.unshift({ i: idx - 1, local: clipDuration(p.clips[idx - 1]) + local, alpha: 1 });
      layers[1].alpha = clamp(local / tr.duration, 0, 1);
    }
    const used = new Set();
    layers.forEach((L, z) => { const s = L.i % 2; used.add(s); this.applyLayer(this.slots[s], p.clips[L.i], L.local, L.alpha, z, force); });
    for (let s = 0; s < 2; s++) if (!used.has(s)) {           // 비는 슬롯에는 다음 클립을 미리 올려 둔다 (스왑 경계에서 끊김 방지)
      this.slots[s].el.style.opacity = 0;
      const nxt = p.clips[idx + 1];
      if (nxt && (idx + 1) % 2 === s) this.preload(this.slots[s], nxt);
    }
    this.renderSubtitle(t);
    this.renderAudio(t, force);
  }
  load(slot, clip) {
    const url = media(clip.src);
    if (clip.kind === "still") {
      slot.vid.pause(); slot.vid.style.display = "none"; slot.img.style.display = "block";
      if (slot.src !== url) { slot.img.src = url; slot.src = url; }
    } else {
      slot.img.style.display = "none"; slot.vid.style.display = "block";
      if (slot.src !== url) { slot.vid.src = url; slot.src = url; slot.vid.load(); }
    }
  }
  preload(slot, clip) {
    this.load(slot, clip);
    if (clip.kind !== "still" && !this.playing && Math.abs(slot.vid.currentTime - clip.in) > 0.05) { try { slot.vid.currentTime = clip.in; } catch (e) { /* 메타데이터 전 */ } }
  }
  mediaTime(c, local) {
    const sp = c.speed || 1, main = (c.out - c.in) / sp;
    if (local <= main) return { t: c.in + local * sp, hold: false };
    if (c.freeze_tail > 0) return { t: c.out, hold: true };
    const L = this.len(c.src);                      // 디졸브 꼬리: 소스에 영상이 남아 있으면 이어 재생, 없으면 마지막 프레임
    const t = L ? Math.min(c.in + local * sp, L - 0.05) : c.out;
    return { t, hold: !L || t >= L - 0.05 };
  }
  applyLayer(slot, c, local, alpha, z, force) {
    this.load(slot, c);
    slot.el.style.opacity = alpha; slot.el.style.zIndex = z + 1;
    if (c.kind === "still") {
      const dur = clipDuration(c), l = Math.max(0, local);
      const s = isZoomIn(c) ? 1 + CFG.zoomPerSec * l : 1 + CFG.zoomPerSec * Math.max(0, dur - l);
      slot.img.style.transform = `scale(${s.toFixed(4)})`;
      return;
    }
    const v = slot.vid, m = this.mediaTime(c, local);
    v.playbackRate = clamp((c.speed || 1) * Math.abs(this.rate), 0.0625, 16);
    if (this.playing && this.rate > 0 && !m.hold) {
      if (v.paused) v.play().catch(() => {});
      if (Math.abs(v.currentTime - m.t) > 0.2) try { v.currentTime = m.t; } catch (e) { /* noop */ }   // 드리프트 보정
    } else {
      if (!v.paused) v.pause();
      const now = performance.now();
      if (Math.abs(v.currentTime - m.t) > 0.01 && (force || now - this.lastSeek[slot === this.slots[0] ? 0 : 1] > 40)) {
        try { v.currentTime = m.t; } catch (e) { /* noop */ }
        this.lastSeek[slot === this.slots[0] ? 0 : 1] = now;
      }
    }
  }
  renderSubtitle(t) {
    const s = this.p.subtitles.find((x) => t >= x.start && t < x.end);
    const txt = s ? s.text : "";
    if (txt !== this.subText) { this.subEl.textContent = txt; this.subText = txt; }
  }

  // ------------------------------------------------------------ 오디오 (A1 나레이션 / A2 BGM)
  el(key, src) {
    let a = this.audio.get(key);
    if (!a) { a = new Audio(); a.preload = "auto"; this.audio.set(key, a); }
    const url = media(src);
    if (a.dataset.src !== url) { a.dataset.src = url; a.src = url; }
    return a;
  }
  renderAudio(t, force) {
    const p = this.p;
    if (!this.playing) return;
    const fwd = this.rate > 0;
    const nar = p.audio.find((a) => a.role === "narration");
    const ng = db(nar ? nar.gain_db : 0);
    let narActive = false;
    for (const n of p.narration) {
      const a = this.el("n:" + n.id, n.audio);
      const on = fwd && t >= n.start && t < n.start + n.duration;
      narActive = narActive || on;
      if (on) {
        const want = (n.trim_in || 0) + (t - n.start);
        a.volume = clamp(ng * this.master, 0, 1);
        a.playbackRate = Math.abs(this.rate);
        if (a.paused) { try { a.currentTime = want; } catch (e) { /* noop */ } a.play().catch(() => {}); }
        else if (Math.abs(a.currentTime - want) > 0.25) a.currentTime = want;
      } else if (!a.paused) a.pause();
    }
    for (const b of p.audio.filter((x) => x.role === "bgm")) {
      const a = this.el("b:" + b.id, b.src);
      const span = b.out - b.in, end = b.start + span;
      const on = fwd && t >= b.start && t < end;
      if (!on) { if (!a.paused) a.pause(); continue; }
      const rel = t - b.start;
      let g = b.gain_db + (b.duck_db < 0 && narActive ? b.duck_db : 0);
      let vol = db(g);
      if (b.fade_in > 0) vol *= clamp(rel / b.fade_in, 0, 1);
      if (b.fade_out > 0) vol *= clamp((end - t) / b.fade_out, 0, 1);
      a.volume = clamp(vol * this.master, 0, 1);
      a.loop = true;                                  // 내보내기도 -stream_loop -1 로 반복한다
      const L = this.len(b.src) || a.duration || 0;
      const want = L ? (b.in + rel) % L : b.in + rel;
      if (a.paused) { try { a.currentTime = want; } catch (e) { /* noop */ } a.play().catch(() => {}); }
      else if (L && Math.abs(a.currentTime - want) > 0.4 && Math.abs(Math.abs(a.currentTime - want) - L) > 0.4) a.currentTime = want;
    }
  }
}
