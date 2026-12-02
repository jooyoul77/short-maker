// 떡상 레이더 뷰 (Phase 9): 키워드 떡상 검색 · 채널 분석 · 히스토리. 편집 화면과는 뷰 전환 버튼으로만 연결된다.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "-" : Number(n).toLocaleString("ko-KR"));
const day = (s) => (s || "").slice(0, 10);

async function api(method, url, body, timeoutMs = 180000) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { method, signal: ctl.signal, headers: { "Content-Type": "application/json" }, body: body !== undefined ? JSON.stringify(body) : undefined });
    let data = null; try { data = await r.json(); } catch (e) { /* 본문 없음 */ }
    return { ok: r.ok, status: r.status, data };
  } catch (e) {
    return { ok: false, status: 0, data: { detail: e.name === "AbortError" ? "180초 안에 응답이 없었습니다" : String(e) } };
  } finally { clearTimeout(t); }
}

function toast(msg, err) {
  const t = $("toast"); if (!t) return;
  t.textContent = msg; t.classList.remove("hidden"); t.classList.toggle("err", !!err);
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 3500);
}

function setView(v) {
  const radar = v === "radar";
  document.body.classList.toggle("radar-mode", radar);
  $("radarView").classList.toggle("hidden", !radar);
  $("btnViewRadar").classList.toggle("on", radar);
  $("btnViewEdit").classList.toggle("on", !radar);
  if (radar) { if (location.hash !== "#radar") history.replaceState(null, "", "#radar"); refreshStatus(); loadHistory(); }
  else if (location.hash === "#radar") history.replaceState(null, "", location.pathname + location.search);
  window.dispatchEvent(new CustomEvent("radar:view", { detail: v }));
}

function tab(name) {
  document.querySelectorAll(".rtab").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  $("rpSearch").classList.toggle("hidden", name !== "search");
  $("rpChannel").classList.toggle("hidden", name !== "channel");
  $("rpHistory").classList.toggle("hidden", name !== "history");
  if (name === "history") loadHistory();
}

async function refreshStatus() {
  const r = await api("GET", "/api/radar/status", undefined, 10000);
  if (!r.ok) { $("rvStatus").textContent = "상태 확인 실패"; return; }
  const d = r.data;
  $("rvStatus").textContent = `YouTube 키 ${d.youtube_key ? "✔" : "✘"} · Gemini 키 ${d.gemini_key ? "✔" : "✘"} (${d.gemini_model}) · 저장 영상 ${d.videos} · 채널 ${d.channels} · 검색 ${d.searches}`;
}

function remadeSet() { try { return new Set(JSON.parse(localStorage.getItem("radar:remade") || "[]")); } catch (e) { return new Set(); } }
function markRemade(id) { const s = remadeSet(); s.add(id); try { localStorage.setItem("radar:remade", JSON.stringify([...s])); } catch (e) { /* 무시 */ } }

function card(v, rank) {
  const top = rank != null && rank < 3 ? ` top${rank + 1}` : "";
  return `<article class="radar-card${top}" data-video-id="${esc(v.video_id)}" data-channel-id="${esc(v.channel_id)}" data-url="${esc(v.url)}">
    <div class="th"><img loading="lazy" src="${esc(v.thumbnail)}" alt=""><span class="badge" title="조회수 ÷ 구독자">${esc(v.viral_score)}점 · ${esc(v.multiple)}x</span><span class="dur">${esc(v.duration)}초</span></div>
    <div class="bd">
      <a class="tt" href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title)}</a>
      <div class="meta">${esc(v.channel_title || "")} · 조회 ${fmt(v.views)} · 구독자 ${fmt(v.subscribers)} · ${day(v.published_at)}</div>
      <div class="hook">훅: ${esc(v.hook_text)}</div>
      <div class="actions"><button class="btn-remake small">${remadeSet().has(v.video_id) ? "🎬 다시 만들기" : "🎬 이 스타일로 내 상품 만들기"}</button></div>
    </div></article>`;
}

function list(arr) { return `<ul>${(arr || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`; }

function renderSummary(s) {
  const box = $("rvSummary");
  if (!s) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  box.classList.remove("hidden");
  box.innerHTML = `<div><h4>왜 떡상했나</h4>${list(s.why_trending)}</div><div><h4>훅 공식</h4>${list(s.hook_formulas)}</div>
    <div><h4>공통 패턴</h4><p>${esc(s.common_patterns)}</p></div><div><h4>내 상품 아이디어</h4>${list(s.ideas_for_my_product)}</div>
    <div><h4>키워드</h4>${list(s.keywords)}</div>`;
}

function renderResults(res) {
  $("rvGrid").innerHTML = res.results.length ? res.results.map((v, i) => card(v, i)).join("") : `<div class="rv-empty">결과가 없습니다.</div>`;
  renderSummary(res.summary);
  document.dispatchEvent(new CustomEvent("radar:rendered", { detail: { keyword: res.keyword, count: res.results.length } }));
}

async function doSearch(keyword, refresh) {
  keyword = (keyword ?? $("rvKeyword").value).trim();
  if (!keyword) { toast("키워드를 입력하세요", true); return; }
  $("rvKeyword").value = keyword;
  const msg = $("rvMsg"); msg.className = "rv-msg"; msg.textContent = "검색·AI 요약 중… (최대 1~2분)";
  $("rvSearch").disabled = true;
  const r = await api("POST", "/api/radar/search", { keyword, refresh: refresh ?? $("rvRefresh").checked });
  $("rvSearch").disabled = false;
  if (!r.ok) { msg.className = "rv-msg err"; msg.textContent = "실패: " + ((r.data && r.data.detail) || r.status); return; }
  const d = r.data;
  renderResults(d);
  msg.className = "rv-msg" + (d.warning ? " warn" : "");
  msg.textContent = `${d.results.length}건 ${d.cached ? "(저장된 결과)" : "(새로 수집·DB 저장)"}${d.warning ? " · " + d.warning : ""}`;
  refreshStatus();
}

async function loadHistory() {
  const r = await api("GET", "/api/radar/history?limit=50", undefined, 20000);
  if (!r.ok) { $("rvHist").innerHTML = `<div class="rv-empty">히스토리를 읽지 못했습니다.</div>`; return; }
  const d = r.data;
  const chips = d.searches.map((s) => `<span class="chip" data-kw="${esc(s.keyword)}">${esc(s.keyword)} (${esc(s.result_count)}건 · ${esc((s.searched_at || "").slice(5, 16))})</span>`).join("") || "저장된 검색 없음";
  $("rvHist").innerHTML = `<div><b>최근 검색</b><div class="chips">${chips}</div></div><div class="rv-grid" id="rvHistGrid">${d.results.map((v, i) => card(v, i)).join("") || '<div class="rv-empty">저장된 영상이 없습니다.</div>'}</div>`;
}

function renderChannel(d) {
  const c = d.channel, s = d.summary;
  const f = s ? `<div class="rv-formulas"><div class="fc"><h4>① 제목 공식</h4><p>${esc(s.formula_title)}</p></div>
    <div class="fc"><h4>② 첫 3초 훅 공식</h4><p>${esc(s.formula_hook)}</p></div><div class="fc"><h4>③ 대본 전개 공식</h4><p>${esc(s.formula_script)}</p></div></div>
    <div class="rv-summary"><div><h4>구조</h4>${list(s.structure)}</div><div><h4>따라할 것</h4>${list(s.do)}</div><div><h4>피할 것</h4>${list(s.dont)}</div><div><h4>샘플 훅 문장</h4>${list(s.sample_hook_lines)}</div></div>`
    : `<div class="rv-note">AI 공식 요약이 없습니다${d.warning ? " — " + esc(d.warning) : ""}</div>`;
  const rows = d.videos.map((v) => `<tr><td><a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title)}</a></td><td class="n">${fmt(v.views)}</td><td class="n">${esc(v.duration)}초</td><td>${v.is_short ? "쇼츠" : "-"}</td><td>${v.has_transcript ? "있음" : "-"}</td></tr>`).join("");
  $("rvChOut").innerHTML = `<h3>${esc(c.title)} <small style="color:var(--dim)">${esc(c.handle || "")} · 구독자 ${fmt(c.subscriber_count)}${c.video_count != null ? " · 영상 " + fmt(c.video_count) : ""}</small></h3>${f}
    <table class="rv-t"><thead><tr><th>제목</th><th>조회수</th><th>길이</th><th>쇼츠</th><th>자막</th></tr></thead><tbody>${rows}</tbody></table>`;
}

async function doChannel() {
  const url = $("rvChUrl").value.trim();
  if (!url) { toast("채널 URL 또는 핸들을 입력하세요", true); return; }
  const msg = $("rvChMsg"); msg.className = "rv-msg"; msg.textContent = "채널 분석 중… (자막 수집 포함 최대 2~3분)";
  $("rvChGo").disabled = true;
  const r = await api("POST", "/api/radar/channel", { url });
  $("rvChGo").disabled = false;
  if (!r.ok) { msg.className = "rv-msg err"; msg.textContent = "실패: " + ((r.data && r.data.detail) || r.status); return; }
  renderChannel(r.data);
  msg.className = "rv-msg"; msg.textContent = `영상 ${r.data.videos.length}건 분석·DB 저장 완료${r.data.warning ? " · " + r.data.warning : ""}`;
  refreshStatus();
}

function init() {
  $("btnViewRadar").addEventListener("click", () => setView("radar"));
  $("btnViewEdit").addEventListener("click", () => setView("edit"));
  document.querySelectorAll(".rtab").forEach((b) => b.addEventListener("click", () => tab(b.dataset.tab)));
  $("rvSearch").addEventListener("click", () => doSearch());
  $("rvKeyword").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });
  $("rvChGo").addEventListener("click", doChannel);
  $("rvChUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") doChannel(); });
  $("rvHist").addEventListener("click", (e) => {
    const c = e.target.closest(".chip");
    if (c) { tab("search"); $("rvKeyword").value = c.dataset.kw; doSearch(c.dataset.kw, false); }
  });
  window.addEventListener("hashchange", () => setView(location.hash === "#radar" ? "radar" : "edit"));
  if (location.hash === "#radar") setView("radar");
}


// ------------------------------------------------------------------ 원클릭 리메이크 (Phase 10)

function slugKit(name) { return (name || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 24); }
const ICON = { done: "✓", running: "…", pending: "·", waiting: "⏸ 대기", error: "✗ 실패", warning: "⚠" };

function stepsHtml(steps) {
  return (steps || []).map((st) => `<div class="rm-step ${esc(st.status)}"><b>${ICON[st.status] || ""}</b> ${esc(st.label)} <span class="dim">${esc(st.detail || "")}</span></div>`).join("");
}

function closeModal() { $("modal").classList.add("hidden"); $("modalCard").innerHTML = ""; }

async function openRemake(videoId, cardEl) {
  const dd = await api("GET", "/api/radar/video/" + encodeURIComponent(videoId), undefined, 20000);
  const v = dd.ok ? dd.data : { video_id: videoId, title: cardEl.querySelector(".tt")?.textContent || "", views: 0, subscribers: 0, multiple: 0 };
  let tempo = null; try { tempo = v.cut_tempo_json ? JSON.parse(v.cut_tempo_json) : null; } catch (e) { /* 없음 */ }
  const tp = tempo && !tempo.error ? `컷 템포: 평균 ${esc(tempo.avg_cut_sec)}s · 분당 ${esc(tempo.cuts_per_min)}컷 · 길이 ${esc(tempo.duration)}s` : "컷 템포: 아직 분석 전 (만들기 시 자동 분석, 실패해도 진행)";
  $("modalCard").innerHTML = `<div class="rm">
    <h3>🎬 이 스타일로 내 상품 만들기</h3>
    <div class="rm-bench"><b>${esc(v.title)}</b><br><span class="dim">${esc(v.channel_title || "")} · 조회 ${fmt(v.views)} · 구독자 ${fmt(v.subscribers)} · ${esc(v.multiple)}x · ${esc(v.duration)}초</span><br><span class="dim">${tp}</span></div>
    <label>상품명 (필수)<input id="rmName" type="text" placeholder="예: 자석 거품 디스펜서"></label>
    <label>가격 (필수)<input id="rmPrice" type="text" placeholder="예: 9,300원"></label>
    <label>특징·구성 (여러 줄)<textarea id="rmFeat" rows="4" placeholder="예:&#10;벽에 붙이는 자석 거치&#10;센서로 자동 거품&#10;USB 충전식"></textarea></label>
    <label>영어 상품명 (선택, 이미지 프롬프트용)<input id="rmEn" type="text" placeholder="예: white magnetic wall-mounted foam soap dispenser"></label>
    <label>채널 공식 반영 (선택, 분석해 둔 경쟁 채널)<select id="rmFormula"><option value="">사용 안 함</option></select></label>
    <label>킷 이름 (영문 소문자·숫자·-·_)<input id="rmKit" type="text" placeholder="자동 제안"></label>
    <div id="rmErr" class="rm-err hidden"></div>
    <div id="rmSteps" class="rm-steps"></div>
    <div id="rmResult"></div>
    <div class="rm-btns"><button id="rmGo" class="primary">대본 만들기 →</button><button id="rmClose" class="ghost">닫기</button></div></div>`;
  $("modal").classList.remove("hidden");
  api("GET", "/api/radar/formulas", undefined, 20000).then((fr) => {
    if (fr.ok) $("rmFormula").insertAdjacentHTML("beforeend", fr.data.map((c) => `<option value="${esc(c.channel_id)}">${esc(c.title)} ${esc(c.handle || "")}</option>`).join(""));
  });
  const kitIn = $("rmKit");
  $("rmEn").addEventListener("input", () => { if (!kitIn.dataset.touched) kitIn.value = slugKit($("rmEn").value).slice(0, 20); });
  kitIn.addEventListener("input", () => { kitIn.dataset.touched = "1"; });
  $("rmClose").addEventListener("click", closeModal);
  $("rmGo").addEventListener("click", () => runRemake(videoId));
}

function showErr(msg) { const e = $("rmErr"); e.textContent = msg; e.classList.toggle("hidden", !msg); }

async function runRemake(videoId) {
  const name = $("rmName").value.trim(), price = $("rmPrice").value.trim();
  if (!name || !price) { showErr("상품명과 가격은 필수입니다. 둘 다 입력한 뒤 다시 눌러 주세요."); return; }
  showErr("");
  const body = { video_id: videoId, product: { name, price, features: $("rmFeat").value.trim(), product_en: $("rmEn").value.trim(), formula_channel_id: $("rmFormula").value }, kit: $("rmKit").value.trim() || null };
  $("rmGo").disabled = true; $("rmGo").textContent = "진행 중… (최대 2~3분)";
  $("rmSteps").innerHTML = stepsHtml([{ id: "x", label: "벤치마크 분석 → 대본 → 킷 → 이미지 큐잉", status: "running", detail: "서버에서 순서대로 실행 중" }]);
  const r = await api("POST", "/api/radar/remake", body);
  $("rmGo").disabled = false; $("rmGo").textContent = "대본 만들기 →";
  if (!r.ok) { $("rmSteps").innerHTML = ""; showErr("실패: " + ((r.data && r.data.detail) || r.status) + " — 입력을 확인하고 다시 시도하세요."); return; }
  const d = r.data;
  $("rmSteps").innerHTML = stepsHtml(d.steps);
  const bad = (d.steps || []).find((st) => st.status === "error");
  if (bad) { showErr(`${bad.label} 단계 실패: ${bad.detail} — 내용을 고친 뒤 [대본 만들기]를 다시 누르세요(킷 이름이 겹치면 다른 이름으로).`); return; }
  markRemade(videoId);
  document.querySelectorAll(`.radar-card[data-video-id="${CSS.escape(videoId)}"] .btn-remake`).forEach((b) => { b.textContent = "🎬 다시 만들기"; });
  renderRemakeResult(d);
}

function renderRemakeResult(d) {
  const sc = d.script || {};
  const beats = sc.beats ? BEATS_ORDER.map((b) => `<li><b>${b}</b> ${esc(sc.beats[b])}</li>`).join("") : "";
  $("rmResult").innerHTML = `<div class="rm-done"><b>킷 ${esc(d.kit)}</b> 생성 완료${(d.warnings || []).length ? ' <span class="dim">· ' + esc(d.warnings.join(" / ")) + "</span>" : ""}
    <p class="dim">${esc(sc.narration || "")}</p><ol>${beats}</ol>
    <div class="rm-btns"><a class="btn-link" href="/?kit=${encodeURIComponent(d.kit)}#edit">킷 열기</a>
      <button id="rmImg" class="small">🖼 이미지 생성(다시)</button><button id="rmI2v" class="small">🎞 I2V 일괄 생성</button><button id="rmState" class="small ghost">상태 새로고침</button></div>
    <div id="rmState2" class="dim"></div></div>`;
  $("rmImg").addEventListener("click", () => remakeAction(d.kit, "images"));
  $("rmI2v").addEventListener("click", () => {
    if (confirm("GPU로 영상을 만듭니다. 이미지를 먼저 눈으로 확인하세요. 계속할까요?")) remakeAction(d.kit, "i2v");
  });
  $("rmState").addEventListener("click", () => refreshRemake(d.kit));
  refreshRemake(d.kit);
}
const BEATS_ORDER = ["hook", "problem", "solution", "kit", "price", "trust", "cta"];

async function remakeAction(kit, what) {
  showErr("");
  const r = await api("POST", `/api/radar/remake/${encodeURIComponent(kit)}/${what}`, {}, 30000);
  if (!r.ok) { showErr((r.status === 409 ? "GPU 사용 중입니다. " : "실패: ") + ((r.data && r.data.detail) || r.status) + " — 렌더가 끝난 뒤 버튼을 다시 눌러 주세요."); return; }
  $("rmState2").textContent = `${what === "images" ? "이미지" : "I2V"} 작업 등록 ${r.data.job_id}`;
  setTimeout(() => refreshRemake(kit), 1500);
}

async function refreshRemake(kit) {
  const r = await api("GET", `/api/radar/remake/${encodeURIComponent(kit)}`, undefined, 20000);
  if (!r.ok) { $("rmState2").textContent = "상태를 읽지 못했습니다."; return; }
  const d = r.data, j = (d.jobs || [])[0];
  $("rmState2").textContent = `이미지 ${d.images}/7 · I2V ${d.i2v}/7 · 최근 작업: ${j ? `${j.kind} ${j.status} ${Math.round((j.progress || 0) * 100)}%` : "없음"}`;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest(".btn-remake");
  if (b) { const c = b.closest(".radar-card"); openRemake(c.dataset.videoId, c); }
  if (e.target.id === "modal") closeModal();
});

window.radarUI = { card, doSearch, tab, setView, toast, api };
init();
