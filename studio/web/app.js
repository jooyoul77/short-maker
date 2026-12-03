// 웹 스튜디오 메인: 편집 상태·undo/redo·저장(800ms 디바운스, 409 충돌)·씬 패널·작업/내보내기.
import { CFG, Timeline, clipDuration, clipStarts, clipIndexAt, normalize, frameSnap, newClipId, fmtTime, r4, esc, clamp } from "./timeline.js";
import { Preview } from "./preview.js";

const $ = (id) => document.getElementById(id);
const media = (src) => "/media/" + src.split("/").map(encodeURIComponent).join("/");
const CUT = () => ({ type: "cut", duration: 0.0 });

async function http(method, url, body, raw) {
  const r = await fetch(url, { method, headers: raw ? {} : { "Content-Type": "application/json" }, body: raw ? body : body !== undefined ? JSON.stringify(body) : undefined });
  let data = null; try { data = await r.json(); } catch (e) { /* 본문 없음 */ }
  return { ok: r.ok, status: r.status, data };
}

class App {
  constructor() {
    this.project = null; this.kit = null; this.revision = 0;
    this.sel = null; this.scene = null; this.playhead = 0;
    this.undoStack = []; this.redoStack = [];
    this.dirty = false; this.ver = 0; this.saving = false; this.saveTimer = null; this.conflict = null; this.saveFailed = false;
    this.thumbs = {}; this.jobs = new Map(); this.sceneSig = ""; this.thumbV = Date.now();
    this.timeline = new Timeline(this);
    this.preview = new Preview(this);
    this.ops = this.makeOps();
    this.bind();
  }

  // ------------------------------------------------------------ 부팅
  async boot() {
    const cfg = (await http("GET", "/api/config")).data;
    if (cfg) { CFG.zoomPerSec = cfg.zoom_per_sec; CFG.maxFreeze = cfg.max_freeze; }
    this.loadPresets();
    const kits = (await http("GET", "/api/kits")).data || [];
    const sel = $("kitSelect");
    sel.innerHTML = kits.map((k) => `<option value="${k.kit}">${esc(k.kit)} · ${esc(k.title)} (${(+k.duration).toFixed(1)}s)</option>`).join("");
    if (!kits.length) { this.toast("킷이 없습니다. [새 킷]으로 만들어 주세요.", true); return; }
    const qkit = new URLSearchParams(location.search).get("kit");   // /?kit=<kit>#edit (리메이크 모달의 [킷 열기])
    const h = decodeURIComponent(location.hash.slice(1));
    const want = qkit || (h && h !== "radar" && h !== "edit" ? h : "") || localStorage.getItem("studio:lastKit");
    const kit = kits.find((k) => k.kit === want) ? want : kits[0].kit;
    sel.value = kit;
    await this.loadKit(kit);
    this.timeline.fitAll();
    if (cfg && cfg.recovered_jobs) this.banner("rec", "info", `이전 서버가 중단된 작업 ${cfg.recovered_jobs}개를 interrupted 로 정리했습니다.`, true);
  }
  async loadKit(kit) {
    const r = await http("GET", "/api/project?kit=" + encodeURIComponent(kit));
    if (!r.ok) { this.toast("프로젝트를 읽지 못했습니다: " + (r.data && r.data.detail), true); return; }
    this.kit = kit; localStorage.setItem("studio:lastKit", kit);
    if (location.hash !== "#radar") location.hash = encodeURIComponent(kit);
    this.setProject(r.data);
    this.undoStack = []; this.redoStack = []; this.dirty = false; this.conflict = null; this.saveFailed = false;
    this.clearBanner("conflict"); this.clearBanner("lsrestore");
    await this.loadThumbs();
    this.sel = null; this.scene = this.project.scenes[0] ? this.project.scenes[0].id : null;
    this.render(true);
    this.setSaveState();
    this.checkBackup();
    this.resumeJobs();
  }
  setProject(p) {
    this.project = p; this.revision = p.revision;
    normalize(this.project);
    for (const c of p.clips) if (c.kind === "video") this.preview.probe(c.src);
    for (const n of p.narration) this.preview.probe(n.audio);
    for (const a of p.audio) this.preview.probe(a.src);
  }
  async loadThumbs() {
    const r = await http("GET", "/api/thumbs?kit=" + encodeURIComponent(this.kit));
    this.thumbs = r.data || {}; this.thumbV = Date.now();
  }
  thumbForClip(c) {
    if (c.kind === "still") return media(c.src) + "?v=" + this.thumbV;
    const t = this.thumbs[c.scene_id];
    return t ? media(t) + "?v=" + this.thumbV : null;
  }
  srcLen(src) { return this.preview.len(src); }

  // ------------------------------------------------------------ 편집 명령 + undo/redo (스냅샷 50단계)
  commit(label, fn) {
    const before = JSON.stringify(this.project);
    fn(this.project);
    if (this.project.clips[0]) this.project.clips[0].transition = CUT();
    normalize(this.project);
    if (JSON.stringify(this.project) === before) return false;
    this.pushUndo(before);
    this.render();
    this.markDirty();
    return true;
  }
  pushUndo(before) { this.undoStack.push(before); if (this.undoStack.length > 50) this.undoStack.shift(); this.redoStack = []; }
  liveChange() { normalize(this.project); this.render(false, true); }
  endLive(baseJSON, label) {
    if (this.project.clips[0]) this.project.clips[0].transition = CUT();
    normalize(this.project);
    if (JSON.stringify(this.project) !== baseJSON) { this.pushUndo(baseJSON); this.markDirty(); }
    this.render();
  }
  undo() {
    if (!this.undoStack.length) return;
    this.redoStack.push(JSON.stringify(this.project));
    this.restore(this.undoStack.pop());
  }
  redo() {
    if (!this.redoStack.length) return;
    this.undoStack.push(JSON.stringify(this.project));
    this.restore(this.redoStack.pop());
  }
  restore(json) {
    this.project = JSON.parse(json); this.project.revision = this.revision;
    this.render(true); this.markDirty();
  }

  // ------------------------------------------------------------ 저장 (스펙 §7-5)
  markDirty() {
    this.ver++; this.dirty = true; this.setSaveState();
    try { localStorage.setItem("studio:bak:" + this.kit, JSON.stringify({ revision: this.revision, project: this.project, at: Date.now() })); } catch (e) { /* 용량 */ }
    clearTimeout(this.saveTimer);
    if (!this.conflict) this.saveTimer = setTimeout(() => this.save(), 800);
  }
  setSaveState() {
    const el = $("saveState");
    let cls = "ok", txt = "저장됨";
    if (this.conflict) { cls = "err"; txt = "충돌"; }
    else if (this.saveFailed) { cls = "err"; txt = "저장 실패"; }
    else if (this.saving) { cls = "dirty"; txt = "저장 중…"; }
    else if (this.dirty) { cls = "dirty"; txt = "저장 대기…"; }
    el.className = "save " + cls; el.textContent = txt;
    $("btnUndo").disabled = !this.undoStack.length; $("btnRedo").disabled = !this.redoStack.length;
  }
  async save(force = false) {
    if (!this.dirty && !force) return true;
    if (this.saving) { this.again = true; return false; }
    if (this.conflict && !force) return false;
    this.saving = true; this.setSaveState();
    const v = this.ver;
    let r;
    try {
      r = await http("PUT", "/api/project", { kit: this.kit, revision: this.revision, project: this.project, force });
    } catch (e) { r = { ok: false, status: 0, data: { detail: String(e) } }; }
    this.saving = false;
    if (r.ok) {
      this.revision = r.data.revision; this.project.revision = r.data.revision;
      if (Math.abs(r.data.duration - this.project.meta.duration) > 0.001) this.project.meta.duration = r.data.duration;
      this.saveFailed = false; this.conflict = null; this.clearBanner("conflict"); this.clearBanner("saveerr");
      if (this.ver === v) { this.dirty = false; try { localStorage.removeItem("studio:bak:" + this.kit); } catch (e) { /* noop */ } }
      else this.saveTimer = setTimeout(() => this.save(), 200);
      this.setSaveState();
      return true;
    }
    if (r.status === 409) {
      this.conflict = r.data.project;
      this.banner("conflict", "warn", `다른 곳에서 수정됨 (서버 revision ${this.conflict.revision}, 내 revision ${this.revision}). 덮어쓰지 않았습니다.
        <button id="cfMine" class="small">내 것으로 덮어쓰기</button><button id="cfTheirs" class="small">서버 버전 불러오기</button>`);
      $("cfMine").onclick = async () => { this.revision = this.conflict.revision; this.conflict = null; this.clearBanner("conflict"); await this.save(true); };
      $("cfTheirs").onclick = () => { const p = this.conflict; this.conflict = null; this.clearBanner("conflict"); this.setProject(p); this.dirty = false; this.undoStack = []; this.redoStack = []; this.render(true); this.setSaveState(); };
    } else if (r.status === 422) {
      this.saveFailed = true;
      this.banner("saveerr", "err", "저장하지 못했습니다 (검증 오류, 이 브라우저에 임시 보관 중):<pre>" + esc((r.data.errors || []).join("\n")) + "</pre>");
    } else {
      this.saveFailed = true;
      this.banner("saveerr", "err", "저장 실패 — 서버에 연결할 수 없습니다. 편집본은 이 브라우저(localStorage)에 임시 보관 중이며 5초 뒤 다시 시도합니다.");
      this.saveTimer = setTimeout(() => this.save(), 5000);
    }
    this.setSaveState();
    return false;
  }
  async flush() { clearTimeout(this.saveTimer); let n = 0; while ((this.dirty || this.saving) && n++ < 20) { if (this.saving) await new Promise((r) => setTimeout(r, 100)); else if (!(await this.save()) && this.conflict) return false; } return !this.dirty; }
  checkBackup() {
    let bak; try { bak = JSON.parse(localStorage.getItem("studio:bak:" + this.kit) || "null"); } catch (e) { bak = null; }
    if (!bak || JSON.stringify(bak.project) === JSON.stringify(this.project)) return;
    if (bak.revision !== this.revision) return;
    this.banner("lsrestore", "info", "저장되지 않은 이전 편집본이 이 브라우저에 있습니다. <button id=\"lsRestore\" class=\"small\">복원</button><button id=\"lsDrop\" class=\"small\">버리기</button>");
    $("lsRestore").onclick = () => { this.clearBanner("lsrestore"); this.project = bak.project; this.project.revision = this.revision; this.render(true); this.markDirty(); };
    $("lsDrop").onclick = () => { this.clearBanner("lsrestore"); localStorage.removeItem("studio:bak:" + this.kit); };
  }

  // ------------------------------------------------------------ 렌더
  render(forceScenes = false, light = false) {
    const p = this.project; if (!p) return;
    $("projInfo").textContent = `${this.kit} · ${p.meta.title} · ${p.meta.duration.toFixed(1)}s · ${p.meta.width}×${p.meta.height} ${p.meta.fps}fps`;
    this.timeline.render();
    this.preview.refresh();
    if (!light) this.renderScenes(forceScenes);
    this.updateTime();
    this.setSaveState();
  }
  onTick(t) { this.playhead = t; this.updateTime(); this.timeline.setPlayhead(t); if (this.preview.playing) this.timeline.ensureVisible(t); }
  onPlayState(on) { $("bPlay").textContent = on ? "❚❚" : "▶"; }
  updateTime() { $("timecode").textContent = `${fmtTime(this.playhead)} / ${fmtTime(this.project ? this.project.meta.duration : 0)}`; }
  seek(t) { this.preview.seek(t); }
  pause() { this.preview.pause(); }
  playRange(track, id) {
    const p = this.project;
    if (track === "V1") { const i = p.clips.findIndex((c) => c.id === id); const st = clipStarts(p)[i]; this.preview.playRange(st, st + clipDuration(p.clips[i])); }
    else { const n = p.narration.find((x) => x.id === id); this.preview.playRange(n.start, n.start + n.duration); }
  }
  select(track, id) {
    this.sel = track ? { track, id } : null;
    if (track === "V1") this.scene = this.project.clips.find((c) => c.id === id)?.scene_id || this.scene;
    if (track === "A1") this.scene = this.project.narration.find((c) => c.id === id)?.scene_id || this.scene;
    this.timeline.updateSelection(); this.renderScenes();
  }

  // ------------------------------------------------------------ 씬 패널 (좌측)
  renderScenes(force = false) {
    const p = this.project;
    const jobSig = [...this.jobs.values()].map((j) => j.id + j.status + Math.round(j.progress * 20)).join(",");
    const sig = [this.kit, this.scene, jobSig, p.scenes.map((s) => s.id).join(), p.clips.map((c) => c.id + c.src).join(), JSON.stringify(this.thumbs)].join("|");
    if (!force && sig === this.sceneSig) return;
    this.sceneSig = sig;
    const box = $("scenes");
    const keepScroll = box.scrollTop;
    const mine = (sid, kinds) => [...this.jobs.values()].find((j) => j.label === sid && kinds.includes(j.kind) && ["queued", "running"].includes(j.status));
    box.innerHTML = p.scenes.map((s, i) => {
      const open = s.id === this.scene;
      const th = this.thumbs[s.id] ? `background-image:url('${media(this.thumbs[s.id])}?v=${this.thumbV}')` : "";
      const jb = mine(s.id, ["scene-image", "scene-clip", "tts"]);
      const nar = p.narration.find((n) => n.scene_id === s.id);
      return `<div class="scene${open ? " sel" : ""}" data-scene="${s.id}">
        <div class="head" data-act="pick"><div class="thumb" style="${th}"></div>
          <div class="title"><b>씬 ${i + 1} · ${s.id}</b><span>${esc(s.narration)}</span></div></div>
        ${open ? `<div class="body">
          <label>대본 (수정 후 나레이션 TTS 재생성 필요)</label>
          <textarea data-f="narration" rows="2">${esc(s.narration)}</textarea>
          <label>이미지 프롬프트 (영문)</label>
          <textarea data-f="prompt_image">${esc(s.prompt_image)}</textarea>
          <label>I2V 프롬프트 (영문)</label>
          <textarea data-f="prompt_i2v">${esc(s.prompt_i2v)}</textarea>
          <div class="row"><label>seed</label><input data-f="seed" type="number" value="${s.seed}" style="width:130px"></div>
          ${jb ? `<div class="job"><span class="spin"></span>${esc(jb.kind)} ${Math.round(jb.progress * 100)}% <button class="small" data-act="cancel" data-job="${jb.id}">취소</button></div>` : ""}
          <div class="row"><button class="small" data-act="img" ${jb ? "disabled" : ""}>이미지 재생성</button>
            <button class="small" data-act="i2v" ${jb ? "disabled" : ""}>I2V 재생성</button>
            <button class="small" data-act="tts" ${jb || !nar ? "disabled" : ""}>TTS 재생성</button></div>
        </div>` : ""}</div>`;
    }).join("");
    box.scrollTop = keepScroll;
  }
  async sceneJob(kind, sid) {
    const card = document.querySelector(`.scene[data-scene="${sid}"]`);
    const body = { kit: this.kit, scene_id: sid };
    if (kind !== "tts") {
      const f = card.querySelector(kind === "scene-image" ? '[data-f="prompt_image"]' : '[data-f="prompt_i2v"]');
      body.prompt = f.value; body.seed = card.querySelector('[data-f="seed"]').value;
    } else { body.scene_ids = [sid]; }
    await this.flush();
    const r = await http("POST", "/api/jobs/" + kind, body);
    if (!r.ok) { this.toast((r.data && (r.data.detail || r.data.errors)) || "작업을 시작하지 못했습니다", true); return; }
    this.revision = r.data.revision;       // 서버가 프롬프트를 반영하며 revision 을 올렸다
    this.trackJob(r.data.job_id, kind, sid);
  }

  // ------------------------------------------------------------ 작업 추적 (SSE)
  trackJob(id, kind, label) {
    const job = { id, kind, label, status: "queued", progress: 0 };
    this.jobs.set(id, job);
    if (kind === "export") this.showExport(job);
    this.renderScenes(true);
    const es = new EventSource(`/api/jobs/${id}/events`);
    es.addEventListener("progress", (e) => { Object.assign(job, JSON.parse(e.data)); this.onJob(job); });
    es.addEventListener("done", (e) => { es.close(); Object.assign(job, JSON.parse(e.data)); this.onJob(job, true); });
    es.onerror = () => { es.close(); setTimeout(() => this.pollJob(job), 1500); };
  }
  async pollJob(job) {
    const r = await http("GET", "/api/jobs/" + job.id);
    if (!r.ok) { job.status = "interrupted"; this.onJob(job, true); return; }
    Object.assign(job, r.data); this.onJob(job, ["done", "error", "canceled", "interrupted"].includes(job.status));
    if (!["done", "error", "canceled", "interrupted"].includes(job.status)) setTimeout(() => this.pollJob(job), 1000);
  }
  async resumeJobs() {
    const r = await http("GET", "/api/jobs?kit=" + encodeURIComponent(this.kit));
    for (const j of r.data || []) if (["queued", "running"].includes(j.status) && !this.jobs.has(j.id)) this.trackJob(j.id, j.kind, j.label);
  }
  async onJob(job, finished = false) {
    if (job.kind === "export") this.showExport(job);
    if (!finished) { this.renderScenes(true); return; }
    this.renderScenes(true);
    if (job.status === "done" && ["scene-image", "scene-clip", "clip-all", "tts", "align"].includes(job.kind)) {
      if (this.dirty) this.toast("작업이 끝났습니다. 저장되지 않은 편집이 있어 프로젝트를 다시 읽지 않았습니다.");
      else {
        const r = await http("GET", "/api/project?kit=" + encodeURIComponent(this.kit));
        if (r.ok) { this.setProject(r.data); await this.loadThumbs(); this.render(true); }
      }
      this.toast(`${job.kind} 완료`);
    } else if (job.status === "error") {
      const full = (await http("GET", "/api/jobs/" + job.id)).data;
      this.banner("job-" + job.id, "err", `${esc(job.kind)} 실패: ${esc(job.message || "")}<details><summary>로그 보기</summary><pre>${esc((full && full.log_tail || []).join("\n"))}</pre></details>`);
    } else if (job.status === "canceled") this.toast("작업을 취소했습니다.");
  }
  showExport(job) {
    const running = ["queued", "running"].includes(job.status);
    $("btnExport").classList.toggle("hidden", running);
    $("exportProg").classList.toggle("hidden", !running);
    $("exportProg").querySelector("i").style.width = Math.round(job.progress * 100) + "%";
    $("exportProg").querySelector(".pct").textContent = Math.round(job.progress * 100) + "%";
    this.exportJob = job;
    if (running) return;
    if (job.status === "done" && !(job.result && job.result.final)) return;   // 'done' 이벤트(결과 포함)를 기다린다
    this.clearBanner("export");
    if (job.status === "done") {
      const mb = ((job.result && job.result.bytes || 0) / 1048576).toFixed(1);
      this.banner("export", "ok", `내보내기 완료 ✓ <b>${esc(job.result.final)}</b> (${mb} MB)
        <a href="${media(job.result.final)}?v=${Date.now()}" target="_blank">영상 보기</a>
        <button id="openFolder" class="small">폴더 열기</button><span style="color:#9aa">탐색기에서 output\\${this.kit}\\final.mp4 를 확인하세요.</span>`);
      $("openFolder").onclick = async () => { const r = await http("POST", "/api/open-folder", { kit: this.kit }); if (!r.ok || !r.data.ok) this.toast("폴더 경로: " + (r.data && r.data.path || "output/" + this.kit)); };
    } else if (job.status === "error") {
      http("GET", "/api/jobs/" + job.id).then((r) => this.banner("export", "err", `내보내기 실패: ${esc(job.message || "")}<details><summary>로그 tail 보기</summary><pre>${esc((r.data && r.data.log_tail || []).join("\n"))}</pre></details>`));
    } else if (job.status === "canceled" || job.status === "interrupted") this.banner("export", "warn", `내보내기가 ${job.status === "canceled" ? "취소" : "중단"}되었습니다.`, true);
  }
  async doExport() {
    if (this.exportJob && ["queued", "running"].includes(this.exportJob.status)) return;
    this.clearBanner("export");
    if (!(await this.flush())) { this.toast("저장되지 않아 내보내지 않았습니다. 충돌/오류를 먼저 해결하세요.", true); return; }
    const r = await http("POST", "/api/jobs/export", { kit: this.kit });
    if (!r.ok) {
      const d = r.data || {};
      this.banner("export", "err", "내보내기를 시작하지 못했습니다: " + esc(d.detail || "") + (d.errors ? "<pre>" + esc(d.errors.join("\n")) + "</pre>" : ""));
      return;
    }
    this.trackJob(r.data.job_id, "export", "");
  }

  // ------------------------------------------------------------ 편집 명령들
  makeOps() {
    const app = this;
    const find = (id) => app.project.clips.findIndex((c) => c.id === id);
    return {
      moveClip(id, ins) {
        app.commit("컷 순서 변경", (p) => {
          const i = p.clips.findIndex((c) => c.id === id);
          const trs = p.clips.map((c) => c.transition);   // 전환은 '위치'에 붙어 있다 (경계 k = clips[k].transition)
          const [c] = p.clips.splice(i, 1); p.clips.splice(ins, 0, c);
          p.clips.forEach((x, k) => { x.transition = trs[k]; });
        });
      },
      duplicateClip(id) {
        app.commit("컷 복제", (p) => {
          const i = p.clips.findIndex((c) => c.id === id);
          const n = JSON.parse(JSON.stringify(p.clips[i])); n.id = newClipId(p); n.transition = { type: "crossfade", duration: 0.25 };
          p.clips.splice(i + 1, 0, n);
        });
      },
      deleteClip(id) {
        if (app.project.clips.length <= 1) { app.toast("마지막 컷은 지울 수 없습니다.", true); return; }
        app.commit("컷 삭제", (p) => { p.clips.splice(p.clips.findIndex((c) => c.id === id), 1); });   // 뒤가 당겨진다 (빈 구간 없음)
        app.sel = null; app.render(true);
      },
      toggleTransition(id) {
        app.commit("전환 변경", (p) => {
          const c = p.clips.find((x) => x.id === id);
          c.transition = c.transition.type === "crossfade" ? CUT() : { type: "crossfade", duration: 0.25 };
        });
      },
      split() {
        const p = app.project, st = clipStarts(p), i = clipIndexAt(p, app.playhead, st);
        const c = p.clips[i], fps = p.meta.fps;
        const local = frameSnap(app.playhead - st[i], fps), dur = clipDuration(c);
        if (local < 0.1 || local > dur - 0.1) { app.toast("재생헤드를 컷 안쪽(양끝에서 0.1초 이상)으로 옮겨 주세요.", true); return; }
        const sp = c.speed || 1;
        if (c.kind === "video" && local > (c.out - c.in) / sp) { app.toast("얼린 꼬리 구간에서는 분할할 수 없습니다.", true); return; }
        app.commit("컷 분할", (q) => {
          const a = q.clips[i], b = JSON.parse(JSON.stringify(a)); b.id = newClipId(q); b.transition = CUT();
          if (a.kind === "still") { b.in = 0; b.out = r4(clipDuration(a) - local); a.out = r4(local); }
          else { const mid = r4(a.in + local * sp); b.in = mid; a.out = mid; a.freeze_tail = 0; }
          q.clips.splice(i + 1, 0, b);
        });
      },
      async clipToStill(id) {
        const c = app.project.clips[find(id)]; if (!c) return;
        if (c.kind === "still") { app.toast("이미 정지컷입니다."); return; }
        const r = await http("POST", "/api/frame", { kit: app.kit, src: c.src, t: c.in, clip_id: c.id });
        if (!r.ok) { app.toast("프레임을 뽑지 못했습니다: " + (r.data && r.data.detail), true); return; }
        app.commit("정지컷으로", (p) => { const x = p.clips.find((k) => k.id === id); const d = clipDuration(x); Object.assign(x, { kind: "still", src: r.data.path, in: 0, out: r4(d), speed: 1.0, freeze_tail: 0.0 }); });
        app.loadThumbs().then(() => app.render(true));
      },
      replaceClip(id) {
        const pick = $("filePick"); pick.value = "";
        pick.onchange = async () => {
          const f = pick.files[0]; if (!f) return;
          const c0 = app.project.clips[find(id)];
          const r = await http("POST", `/api/upload?kit=${encodeURIComponent(app.kit)}&scene_id=${c0.scene_id}&name=${encodeURIComponent(f.name)}`, f, true);
          if (!r.ok) { app.toast("업로드 실패: " + (r.data && r.data.detail), true); return; }
          const { path, kind } = r.data;
          let L = null;
          if (kind === "video") { app.preview.probe(path); for (let k = 0; k < 40 && (L = app.preview.len(path)) == null; k++) await new Promise((z) => setTimeout(z, 100)); }
          app.commit("컷 교체", (p) => {
            const x = p.clips.find((k) => k.id === id), d = clipDuration(x);
            if (kind === "still") Object.assign(x, { kind, src: path, in: 0, out: r4(d), speed: 1.0, freeze_tail: 0.0 });
            else { const out = L ? Math.min(L, d) : d; Object.assign(x, { kind, src: path, in: 0, out: r4(out), speed: 1.0, freeze_tail: r4(clamp(d - out, 0, CFG.maxFreeze)) }); }
          });
          app.loadThumbs().then(() => app.render(true));
        };
        pick.click();
      },
      setSubtitleText(id, text) { app.commit("자막 수정", (p) => { p.subtitles.find((s) => s.id === id).text = text; }); },
      deleteSubtitle(id) { app.commit("자막 삭제", (p) => { p.subtitles.splice(p.subtitles.findIndex((s) => s.id === id), 1); }); app.sel = null; app.render(); },
      mergeNext(id) {
        const p = app.project, i = p.subtitles.findIndex((s) => s.id === id);
        if (i < 0 || i + 1 >= p.subtitles.length) { app.toast("다음 자막이 없습니다.", true); return; }
        app.commit("자막 병합", (q) => { const a = q.subtitles[i], b = q.subtitles[i + 1]; a.text = a.text.replace(/\s+$/, "") + "\n" + b.text; a.end = Math.max(a.end, b.end); q.subtitles.splice(i + 1, 1); });
      },
      setStyle(id, name) { app.commit("자막 스타일", (p) => { p.subtitles.find((s) => s.id === id).style = name; }); },
      realign() {   // 나레이션 구간 기준 자동 재정렬 (되돌리기 가능)
        app.commit("자막 자동 재정렬", (p) => {
          const nar = [...p.narration].sort((a, b) => a.start - b.start); if (!nar.length) return;
          const dist = (s, n) => { const m = (s.start + s.end) / 2; return m < n.start ? n.start - m : m > n.start + n.duration ? m - (n.start + n.duration) : 0; };
          const groups = new Map();
          for (const s of p.subtitles) { let best = nar[0]; for (const n of nar) if (dist(s, n) < dist(s, best)) best = n; if (!groups.has(best.id)) groups.set(best.id, []); groups.get(best.id).push(s); }
          for (const n of nar) {
            const g = (groups.get(n.id) || []).sort((a, b) => a.start - b.start); if (!g.length) continue;
            const tot = g.reduce((s, x) => s + x.text.replace(/\s/g, "").length, 0) || 1;
            let t = n.start;
            for (const s of g) { const d = n.duration * s.text.replace(/\s/g, "").length / tot; s.start = r4(t); s.end = r4(Math.max(s.start + 0.2, t + d - 0.02)); t += d; }
          }
        });
      },
      deleteNarration(id) { app.commit("나레이션 삭제", (p) => { p.narration.splice(p.narration.findIndex((n) => n.id === id), 1); }); app.sel = null; app.render(); },
      regenTTS(id) { const n = app.project.narration.find((x) => x.id === id); if (n) { app.scene = n.scene_id; app.sceneJob("tts", n.scene_id); } },
    };
  }

  // ------------------------------------------------------------ 메뉴
  menu(x, y, items) {
    const m = $("menu");
    m.innerHTML = items.map((it, i) => it === "-" ? "<hr>" : `<div data-i="${i}" class="${it.dis ? "dis" : ""}">${esc(it.label)}</div>`).join("");
    m.classList.remove("hidden");
    m.style.left = Math.min(x, innerWidth - 220) + "px"; m.style.top = Math.min(y, innerHeight - m.offsetHeight - 8) + "px";
    m.onclick = (e) => { const d = e.target.closest("[data-i]"); if (!d) return; this.closeMenu(); items[+d.dataset.i].fn(); };
  }
  closeMenu() { const m = $("menu"); m.classList.add("hidden"); m.innerHTML = ""; }
  openContext(track, id, x, y) {
    const ops = this.ops, p = this.project;
    if (track === "V1") {
      const i = p.clips.findIndex((c) => c.id === id);
      this.menu(x, y, [
        { label: "컷 교체…", fn: () => ops.replaceClip(id) }, { label: "복제", fn: () => ops.duplicateClip(id) },
        { label: "삭제", fn: () => ops.deleteClip(id) }, { label: "정지컷으로", fn: () => ops.clipToStill(id), dis: p.clips[i].kind === "still" }, "-",
        { label: i === 0 ? "전환: (첫 컷)" : p.clips[i].transition.type === "crossfade" ? "전환: 디졸브 → 컷" : "전환: 컷 → 디졸브 0.25s", fn: () => ops.toggleTransition(id), dis: i === 0 },
        { label: "여기서 분할 (S)", fn: () => ops.split() }]);
    } else if (track === "T1") {
      this.menu(x, y, [{ label: "삭제", fn: () => ops.deleteSubtitle(id) }, { label: "다음 자막과 병합", fn: () => ops.mergeNext(id) }, "-",
        ...Object.keys(p.subtitle_styles).map((n) => ({ label: "스타일: " + n, fn: () => ops.setStyle(id, n) })), "-",
        { label: "자막 자동 재정렬 (나레이션 기준)", fn: () => ops.realign() }]);
    } else if (track === "A1") {
      this.menu(x, y, [{ label: "재생성 (TTS)", fn: () => ops.regenTTS(id) }, { label: "삭제", fn: () => ops.deleteNarration(id) }]);
    } else {
      this.popover(x, y, id);
    }
  }
  popover(x, y, id) {
    const a = this.project.audio.find((k) => k.id === id);
    const rows = [["gain_db", "볼륨 dB", -40, 6, 1], ["fade_in", "페이드 인 s", 0, 6, 0.1], ["fade_out", "페이드 아웃 s", 0, 6, 0.1], ["duck_db", "덕킹 dB", -20, 0, 1]];
    const m = $("menu");
    m.innerHTML = rows.map(([k, l, lo, hi, st]) => `<div class="pop"><span>${l}</span><input type="range" data-k="${k}" min="${lo}" max="${hi}" step="${st}" value="${a[k] ?? 0}"><b>${a[k] ?? 0}</b></div>`).join("") +
      '<div class="pop" style="display:block;color:#9aa;font-size:11px">덕킹 0 = 끔. 나레이션이 나오는 동안만 BGM을 낮춥니다.</div>';
    m.classList.remove("hidden"); m.onclick = (e) => e.stopPropagation();
    m.style.left = Math.min(x, innerWidth - 340) + "px"; m.style.top = Math.min(y, innerHeight - 220) + "px";
    let base = null;
    m.querySelectorAll("input").forEach((inp) => {
      inp.addEventListener("pointerdown", () => { base = JSON.stringify(this.project); });
      inp.addEventListener("input", () => { if (!base) base = JSON.stringify(this.project); a[inp.dataset.k] = +inp.value; inp.nextElementSibling.textContent = inp.value; this.liveChange(); });
      inp.addEventListener("change", () => { this.endLive(base, "BGM 설정"); base = null; });
    });
  }

  // ------------------------------------------------------------ 배너/토스트
  banner(id, kind, html, autoClose = false) {
    this.clearBanner(id);
    const d = document.createElement("div");
    d.className = "banner " + kind; d.dataset.id = id;
    d.innerHTML = `<div style="flex:1">${html}</div><button class="ghost small" data-close="1">✕</button>`;
    d.querySelector("[data-close]").onclick = () => d.remove();
    $("banners").appendChild(d);
    if (autoClose) setTimeout(() => d.remove(), 8000);
  }
  clearBanner(id) { document.querySelectorAll(`#banners [data-id="${id}"]`).forEach((e) => e.remove()); }
  toast(msg, err = false) {
    const t = $("toast"); t.textContent = msg; t.className = err ? "err" : ""; t.classList.remove("hidden");
    clearTimeout(this.toastT); this.toastT = setTimeout(() => t.classList.add("hidden"), 3500);
  }


  // ------------------------------------------------------------ Phase 3: 프리셋 / 마법사 / 일괄 I2V / 가이드
  async loadPresets() {
    const r = await http("GET", "/api/presets"); if (!r.ok) return;
    const fill = (id, items) => { $(id).innerHTML = `<option value="">—</option>` + items.map((i) => `<option value="${i.id}" title="${esc(i.comment)}">${esc(i.name)}</option>`).join(""); };
    fill("preSub", r.data.subtitle); fill("preBgm", r.data.bgm); fill("preExp", r.data.export);
  }
  async applyPreset(kind, id) {
    if (!id) return;
    if (!(await this.flush())) { this.toast("먼저 저장 충돌을 해결하세요.", true); return; }
    const r = await http("POST", "/api/presets/apply", { kit: this.kit, revision: this.revision, [kind]: id });
    if (r.status === 409) { this.toast("다른 곳에서 수정됐습니다. 새로고침 후 다시 시도하세요.", true); return; }
    if (!r.ok) { this.toast("프리셋 적용 실패: " + ((r.data && (r.data.detail || JSON.stringify(r.data.errors))) || r.status), true); return; }
    this.setProject(r.data.project); this.undoStack = []; this.redoStack = []; this.render(true); this.setSaveState();
    this.toast(`프리셋 적용: ${id}`);
  }
  openModal(html) { $("modalCard").innerHTML = html; $("modal").classList.remove("hidden"); }
  closeModal() { $("modal").classList.add("hidden"); $("modalCard").innerHTML = ""; }
  showHelp() {
    const rows = (a) => a.map(([k, d]) => `<tr><td>${k}</td><td>${d}</td></tr>`).join("");
    this.openModal(`<h2>단축키 / 사용 가이드</h2>
      <h3>재생·이동</h3><table>${rows([
        ["<kbd>Space</kbd>", "재생 / 정지"], ["<kbd>←</kbd> <kbd>→</kbd>", "1프레임 이동 (<kbd>Shift</kbd> 누르면 10프레임)"],
        ["<kbd>Home</kbd> <kbd>End</kbd>", "처음 / 끝으로"], ["<kbd>J</kbd> <kbd>K</kbd> <kbd>L</kbd>", "뒤로 재생 / 정지 / 앞으로 재생 (누를수록 배속)"]])}</table>
      <h3>타임라인 · 줌</h3><table>${rows([
        ["<kbd>휠</kbd>", "확대 / 축소 (마우스 위치 기준)"], ["<kbd>Shift</kbd>+<kbd>휠</kbd>", "좌우 스크롤"],
        ["<kbd>+</kbd> <kbd>-</kbd>", "확대 / 축소"], ["<kbd>F</kbd>", "선택 클립 맞춤 (선택 없으면 전체 보기)"]])}</table>
      <h3>컷 편집 (V1)</h3><table>${rows([
        ["클립 드래그", "컷 순서 바꾸기 (뒤 클립이 자동으로 따라옴)"], ["클립 양 끝 드래그", "<b>트림</b>: 길이 줄이기/늘리기 (뒤가 당겨짐 = 리플)"],
        ["<kbd>S</kbd>", "재생헤드 위치에서 클립 분할"], ["<kbd>Delete</kbd>", "선택한 클립/자막/나레이션 삭제"],
        ["<kbd>Shift</kbd> 누른 채 드래그", "프레임 스냅 해제"], ["우클릭", "복제·전환(디졸브)·정지컷 변환·소스 교체 메뉴"]])}</table>
      <h3>자막 편집 (T1)</h3><table>${rows([
        ["자막 <b>더블클릭</b>", "그 자리에서 글자 수정 (Enter 확정, Esc 취소)"], ["자막 양 끝 드래그", "시작/끝 시간 조절"],
        ["우클릭", "스타일 변경, 다음 자막과 합치기, 삭제, 나레이션에 다시 맞추기"]])}</table>
      <h3>저장 · 내보내기</h3><table>${rows([
        ["<kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd>", "실행취소 / 재실행"], ["<kbd>Ctrl</kbd>+<kbd>S</kbd>", "즉시 저장 (평소엔 0.8초 뒤 자동 저장)"],
        ["<kbd>Ctrl</kbd>+<kbd>E</kbd>", "1080×1920 MP4 내보내기"], ["<kbd>?</kbd>", "이 가이드 열기"]])}</table>
      <h3>상단 프리셋 / 왼쪽 패널</h3><table>${rows([
        ["자막·BGM·내보내기 드롭다운", "presets/ 폴더의 JSON 을 현재 프로젝트에 바로 적용·저장"],
        ["🎞 모든 정지컷 I2V 일괄 생성", "정지컷 씬을 ComfyUI로 차례로 영상 변환 (GPU, 씬당 수 분)"],
        ["새 킷", "상품명만 넣으면 훅-문제-해결-구성-가격-신뢰-CTA 7단계 대본·프롬프트 초안 자동 생성"]])}</table>
      <div class="actions"><button class="primary" id="mClose">닫기 (Esc)</button></div>`);
    $("mClose").onclick = () => this.closeModal();
  }
  async newKitWizard() {
    const tpl = (await http("GET", "/api/templates")).data;
    const pre = (await http("GET", "/api/presets")).data || { subtitle: [], bgm: [], export: [] };
    const opt = (a) => `<option value="">(그대로)</option>` + a.map((i) => `<option value="${i.id}">${esc(i.name)}</option>`).join("");
    const beats = tpl ? tpl.beats.map((b) => `<div class="beat"><b>${esc(b.label)} <small>${b.seconds}s</small></b><textarea rows="2" data-beat="${b.id}" placeholder="${esc(b.script.replace("{title}", "상품명"))}"></textarea></div>`).join("") : "";
    this.openModal(`<h2>새 킷 만들기 (7단계 마법사)</h2>
      <div class="field"><label>킷 이름 (영문 소문자·숫자·-·_)</label><input id="wKit" placeholder="예: airfryer"></div>
      <div class="field"><label>상품명 (한글 OK)</label><input id="wTitle" placeholder="예: 9,300원! 코멧 스프레이 밀대걸레"></div>
      <div class="field"><label>프롬프트용 영어 상품명 (선택)</label><input id="wEn" placeholder="예: spray mop"></div>
      <h3>단계별 대본 (비워 두면 템플릿 초안, 나중에 씬 패널에서 고칠 수 있음)</h3>${beats}
      <div class="field"><label>장르 프리셋 (실수 방어: 제품은 chain 끔)</label><select id="wGenre"><option value="">(없음)</option>${(await http("GET", "/api/genres")).data?.map((g) => `<option value="${g.id}" title="${esc(g.comment)}">${esc(g.id)}</option>`).join("") || ""}</select></div>
      <div id="wWarn" class="warn" style="color:#c0392b;font-size:12px;margin:4px 0"></div>
      <div class="field"><label>자막 / BGM / 내보내기 프리셋</label><div class="row">
        <select id="wSub">${opt(pre.subtitle)}</select><select id="wBgm">${opt(pre.bgm)}</select><select id="wExp">${opt(pre.export)}</select></div></div>
      <div class="actions"><button id="wCancel">취소</button><button class="primary" id="wOk">만들기</button></div>`);
    $("wCancel").onclick = () => this.closeModal();
    const linkCheck = () => {   // '링크' 가드: 대본에 '링크' 가 있으면 즉시 '고정댓글' 안내
      const texts = [$("wTitle").value, ...[...document.querySelectorAll("#modalCard [data-beat]")].map((t) => t.value)];
      $("wWarn").textContent = texts.some((t) => t.includes("링크")) ? "⚠ 대본에 '링크'가 있습니다. '고정댓글에서 확인하세요'로 쓰면 CTA 장면에 영어 글자가 생기는 사고를 막을 수 있어요." : "";
    };
    $("modalCard").addEventListener("input", linkCheck);
    $("wOk").onclick = async () => {
      const b = {}; document.querySelectorAll("#modalCard [data-beat]").forEach((t) => { if (t.value.trim()) b[t.dataset.beat] = t.value.trim(); });
      const body = { kit: $("wKit").value.trim(), template: "product_short", title: $("wTitle").value.trim(), product_en: $("wEn").value.trim(),
        beats: b, genre: $("wGenre").value || undefined, preset_subtitle: $("wSub").value, preset_bgm: $("wBgm").value, preset_export: $("wExp").value };
      if (!body.kit || !body.title) { this.toast("킷 이름과 상품명을 입력하세요.", true); return; }
      $("wOk").disabled = true;
      const r = await http("POST", "/api/kits", body);
      if (!r.ok) { $("wOk").disabled = false; this.toast("킷을 만들지 못했습니다: " + (r.data && r.data.detail), true); return; }
      if (r.data && r.data.warnings && r.data.warnings.length) alert("⚠ 안내\n" + r.data.warnings.join("\n"));
      location.hash = encodeURIComponent(body.kit); location.reload();
    };
    $("wKit").focus();
  }
  async allI2V() {
    const n = this.project.clips.filter((c) => c.kind === "still").length;
    if (!n) { this.toast("정지컷이 없습니다. 모든 씬이 이미 영상입니다."); return; }
    if (!confirm(`정지컷 ${n}개를 ComfyUI로 순서대로 I2V 변환합니다. (GPU 사용, 씬당 수 분)\n진행할까요?`)) return;
    await this.flush();
    const r = await http("POST", "/api/jobs/clip-all", { kit: this.kit });
    if (!r.ok) { this.toast((r.data && (r.data.detail || r.data.errors)) || "작업을 시작하지 못했습니다", true); return; }
    this.revision = r.data.revision;
    this.trackJob(r.data.job_id, "clip-all", "정지컷 전체");
    this.toast("일괄 I2V를 시작했습니다. 씬 패널에서 진행률을 볼 수 있습니다.");
  }

  // ------------------------------------------------------------ 이벤트
  bind() {
    $("kitSelect").onchange = async (e) => { await this.flush(); await this.loadKit(e.target.value); this.timeline.fitAll(); };
    $("btnNewKit").onclick = () => this.newKitWizard();
    $("btnHelp").onclick = () => this.showHelp();
    $("btnAllI2V").onclick = () => this.allI2V();
    for (const [id, key] of [["preSub", "subtitle"], ["preBgm", "bgm"], ["preExp", "export"]]) $(id).onchange = (e) => this.applyPreset(key, e.target.value);
    $("modal").addEventListener("pointerdown", (e) => { if (e.target.id === "modal") this.closeModal(); });
    $("btnUndo").onclick = () => this.undo(); $("btnRedo").onclick = () => this.redo();
    $("btnExport").onclick = () => this.doExport();
    $("btnExportCancel").onclick = () => this.exportJob && http("POST", `/api/jobs/${this.exportJob.id}/cancel`);
    $("bPlay").onclick = () => this.preview.toggle();
    $("bHome").onclick = () => this.seek(0); $("bEnd").onclick = () => this.seek(this.project.meta.duration);
    $("bPrev").onclick = () => this.step(-1); $("bNext").onclick = () => this.step(1);
    $("vol").oninput = (e) => { this.preview.master = +e.target.value; };
    $("zIn").onclick = () => this.timeline.setZoom(this.timeline.px * 1.25); $("zOut").onclick = () => this.timeline.setZoom(this.timeline.px / 1.25);
    $("zFit").onclick = () => this.timeline.fitAll();
    document.addEventListener("pointerdown", (e) => { if (!e.target.closest("#menu")) this.closeMenu(); });
    $("scenes").addEventListener("click", (e) => this.onSceneClick(e));
    $("scenes").addEventListener("change", (e) => this.onSceneChange(e));
    const rs = $("tlResize");
    rs.addEventListener("pointerdown", (e) => {
      const y0 = e.clientY, h0 = $("timeline").offsetHeight; rs.setPointerCapture(e.pointerId);
      const mv = (ev) => this.setTlHeight(h0 + (y0 - ev.clientY));
      const up = () => { rs.removeEventListener("pointermove", mv); rs.removeEventListener("pointerup", up); };
      rs.addEventListener("pointermove", mv); rs.addEventListener("pointerup", up);
    });
    document.addEventListener("keydown", (e) => this.onKey(e));
    addEventListener("beforeunload", (e) => { if (this.dirty) { e.preventDefault(); e.returnValue = ""; } });
    addEventListener("pagehide", () => { if (this.dirty && !this.conflict) fetch("/api/project", { method: "PUT", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kit: this.kit, revision: this.revision, project: this.project }) }); });
  }
  setTlHeight(h) {
    h = clamp(h, 160, 480);
    document.body.style.setProperty("--tlh", h + "px");
    document.body.style.setProperty("--lane", clamp((h - 24 - 30 - 8) / 4, 36, 90) + "px");
    this.timeline.render();
  }
  step(n) { this.pause(); this.seek(this.playhead + n / this.project.meta.fps); }
  onSceneClick(e) {
    const card = e.target.closest(".scene"); if (!card) return;
    const sid = card.dataset.scene, act = e.target.dataset.act || (e.target.closest(".head") && "pick");
    if (act === "pick") {
      this.scene = sid; this.renderScenes(true);
      const i = this.project.clips.findIndex((c) => c.scene_id === sid);
      if (i >= 0) { this.pause(); this.seek(clipStarts(this.project)[i] + 0.01); this.sel = { track: "V1", id: this.project.clips[i].id }; this.timeline.render(); }
    } else if (act === "img") this.sceneJob("scene-image", sid);
    else if (act === "i2v") this.sceneJob("scene-clip", sid);
    else if (act === "tts") this.sceneJob("tts", sid);
    else if (act === "cancel") http("POST", `/api/jobs/${e.target.dataset.job}/cancel`);
  }
  onSceneChange(e) {
    const f = e.target.dataset.f; if (!f) return;
    const sid = e.target.closest(".scene").dataset.scene;
    this.commit("씬 편집", (p) => {
      const s = p.scenes.find((x) => x.id === sid);
      if (f === "seed") s.seed = parseInt(e.target.value, 10) || 0;
      else { s[f] = e.target.value; if (f.startsWith("prompt")) s.prompt_source = "human"; }
      if (f === "narration") { const n = p.narration.find((x) => x.scene_id === sid); if (n) n.text = e.target.value; }
    });
  }
  onKey(e) {
    if (e.key === "Escape" && !$("modal").classList.contains("hidden")) { this.closeModal(); return; }
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "input" && e.target.type !== "range" || tag === "textarea" || tag === "select") return;
    const k = e.key, ctrl = e.ctrlKey || e.metaKey;
    if (k === "Escape" && !$("modal").classList.contains("hidden")) { this.closeModal(); return; }
    if (!$("modal").classList.contains("hidden")) return;
    if (k === "?") { e.preventDefault(); this.showHelp(); return; }
    if (ctrl && k.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? this.redo() : this.undo(); return; }
    if (ctrl && k.toLowerCase() === "s") { e.preventDefault(); this.save(true).then((ok) => ok && this.toast("저장했습니다.")); return; }
    if (ctrl && k.toLowerCase() === "e") { e.preventDefault(); this.doExport(); return; }
    if (ctrl || e.altKey) return;
    const fps = this.project.meta.fps;
    if (k === " ") { e.preventDefault(); this.preview.toggle(); }
    else if (k === "ArrowLeft") { e.preventDefault(); this.step(e.shiftKey ? -10 : -1); }
    else if (k === "ArrowRight") { e.preventDefault(); this.step(e.shiftKey ? 10 : 1); }
    else if (k === "Home") { e.preventDefault(); this.seek(0); }
    else if (k === "End") { e.preventDefault(); this.seek(this.project.meta.duration); }
    else if (k.toLowerCase() === "k") this.pause();
    else if (k.toLowerCase() === "l") this.preview.play(this.preview.playing && this.preview.rate > 0 ? Math.min(4, this.preview.rate * 2) : 1);
    else if (k.toLowerCase() === "j") this.preview.play(this.preview.playing && this.preview.rate < 0 ? Math.max(-4, this.preview.rate * 2) : -1);
    else if (k === "Delete" || k === "Backspace") { if (this.sel) this.deleteSelected(); }
    else if (k.toLowerCase() === "s") this.ops.split();
    else if (k === "+" || k === "=") this.timeline.setZoom(this.timeline.px * 1.25);
    else if (k === "-" || k === "_") this.timeline.setZoom(this.timeline.px / 1.25);
    else if (k.toLowerCase() === "f") { if (this.sel && this.sel.track === "V1") this.timeline.fitClip(this.sel.id); else this.timeline.fitAll(); }
    void fps;
  }
  deleteSelected() {
    const { track, id } = this.sel;
    if (track === "V1") this.ops.deleteClip(id); else if (track === "T1") this.ops.deleteSubtitle(id); else if (track === "A1") this.ops.deleteNarration(id);
    else this.toast("BGM 은 우클릭 메뉴에서 조절하세요.");
  }
}

const app = new App();
window.studio = app;   // 디버깅/테스트용
app.boot().catch((e) => { console.error(e); app.toast("시작 오류: " + e.message, true); });
