(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const IC = {
    home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
    pulse: 'M3 12h4l2-6 4 12 2-6h6',
    list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
    box: 'M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8',
    chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
    doc: 'M6 2h9l5 5v15H6zM14 2v6h6M9 13h8M9 17h8',
    gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-2-4-2 1a7 7 0 00-2-1l-1-2H10L9 8a7 7 0 00-2 1L5 8l-2 4 2 1v2l-2 1 2 4 2-1a7 7 0 002 1l1 2h4l1-2a7 7 0 002-1l2 1 2-4-2-1z',
    disk: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
    wrench: 'M14.7 6.3a4 4 0 005 5L21 13l-8 8-5-5 8-8zM6 14l-3 3 4 4 3-3',
    plus: 'M12 5v14M5 12h14', mail: 'M3 6h18v12H3zM3 7l9 7 9-7', key: 'M15 7a4 4 0 11-3.9 4.9L3 20v-3h3v-3h3l3-3',
    users: 'M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM22 21v-2a4 4 0 00-3-3.9M16 3.1a4 4 0 010 7.8',
    file: 'M6 2h9l5 5v15H6zM14 2v6h6', shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6z', monitor: 'M3 4h18v12H3zM8 21h8M12 16v5',
    archive: 'M3 4h18v4H3zM5 8v12h14V8M10 12h4', bell: 'M18 8a6 6 0 10-12 0c0 7-3 8-3 8h18s-3-1-3-8M10 21h4', network: 'M12 3v6M12 15v6M5 12h14M12 9a3 3 0 100 6 3 3 0 000-6',
    sliders: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4'
  };
  const ico = (n, c) => `<svg class="${c || 'ni'}" viewBox="0 0 24 24" stroke-linecap="round" stroke-linejoin="round"><path d="${IC[n] || IC.doc}"/></svg>`;

  /* page order */
  const ORDER = [];
  NAV.forEach(n => { if (n.id) ORDER.push(n.id); else n.items.forEach(i => ORDER.push(i)); });

  /* sidebar */
  function buildSide() {
    let h = `<a class="brand" href="#/home"><span class="lg">${ico('disk', '')}</span><span><b>UrBackup 운영 가이드</b><small>Server 2.5.39 · 웹 전 메뉴</small></span></a><nav>`;
    NAV.forEach(n => {
      if (n.id) { const p = PAGES[n.id]; h += `<a href="#/${n.id}" data-id="${n.id}">${ico(n.ic)}<span>${n.t || p.nav}</span></a>`; }
      else {
        h += `<button class="grp" data-g="${n.g}">${ico(n.ic)}<span>${n.g}</span><span class="car">▶</span></button><div class="sub" data-g="${n.g}">`;
        n.items.forEach(i => { h += `<a href="#/${i}" data-id="${i}"><span>${PAGES[i].nav}</span></a>`; });
        h += '</div>';
      }
    });
    h += '</nav>';
    $('#side').innerHTML = h;
    $$('.grp').forEach(b => b.onclick = () => { b.classList.toggle('open'); $(`.sub[data-g="${b.dataset.g}"]`).classList.toggle('open'); });
  }

  /* render blocks */
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function shot(b, si) {
    const crop = b.crop || b.h;
    let h = `<figure><div class="shot" data-src="${b.src}" data-cap="${esc(b.cap)}" ${b.crop ? `style="aspect-ratio:${b.w}/${b.crop};"` : ''}>`;
    h += b.crop ? `<img src="${b.src}" alt="${esc(b.cap)}" loading="lazy" style="position:absolute;left:0;top:0;width:100%">` : `<img src="${b.src}" alt="${esc(b.cap)}" loading="lazy">`;
    h += `<span class="zoomhint">클릭하면 원본 확대</span>`;
    (b.f || []).forEach((f, i) => { if (f.y > crop) return; const x = (f.x || b.mx) / b.w * 100, y = f.y / crop * 100; h += `<span class="mk" data-k="s${si}f${i + 1}" style="left:${x}%;top:${y}%">${i + 1}</span>`; });
    h += `</div><figcaption class="cap">${esc(b.cap)}</figcaption></figure>`;
    if (b.f && b.f.length) {
      h += `<div class="tw"><table><thead><tr><th>#</th><th>항목 (화면 표기)</th><th>의미</th><th>기본값</th><th>권장값</th><th>주의점</th></tr></thead><tbody>`;
      b.f.forEach((f, i) => {
        h += `<tr class="fr" id="s${si}f${i + 1}" data-k="s${si}f${i + 1}"><td class="n"><span class="num">${i + 1}</span></td><td class="f"><b>${f.ui}</b></td><td>${f.mean}</td><td class="def">${f.def}</td><td class="rec">${f.rec}</td><td class="wn">${f.warn}</td></tr>`;
      });
      h += '</tbody></table></div>';
    }
    return h;
  }
  function tbl(b) {
    return `<div class="tw"><table><thead><tr>${b.head.map(x => `<th>${x}</th>`).join('')}</tr></thead><tbody>${b.rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }
  function blocks(p) {
    let si = 0, h = '';
    (p.blocks || []).forEach(b => {
      switch (b.t) {
        case 'h2': h += `<h2>${b.x}</h2>`; break;
        case 'p': h += `<p>${b.x}</p>`; break;
        case 'note': h += `<div class="note ${b.k}"><div>${b.x}</div></div>`; break;
        case 'shot': h += shot(b, si++); break;
        case 'tbl': h += tbl(b); break;
        case 'dl': h += `<dl class="dl">${b.rows.map(r => `<dt>${r[0]}</dt><dd>${r[1]}</dd>`).join('')}</dl>`; break;
        case 'steps': h += `<ol class="steps">${b.items.map(i => `<li><b>${i[0]}</b>${i[1] || ''}</li>`).join('')}</ol>`; break;
        case 'gallery': h += `<div class="shots">${b.items.map(i => `<figure><div class="shot" data-src="${IMG + i[0]}" data-cap="${esc(i[1])}"><img loading="lazy" src="${IMG + i[0]}" alt="${esc(i[1])}"><span class="zoomhint">확대</span></div><figcaption class="cap">${i[1]}</figcaption></figure>`).join('')}</div>`; break;
        case 'cards': h += `<div class="grid g3">${b.items.map(i => `<a class="card" href="#/${i[0]}"><h4>${i[1]}</h4><p>${i[2]}</p><div class="tags"><span class="tag">${i[3]}</span></div></a>`).join('')}</div>`; break;
        case 'check': h += `<ul class="ck">${b.items.map((i, n) => `<li data-ck="${n}">${i}</li>`).join('')}</ul>`; break;
        case 'faq': h += b.items.map(i => `<details><summary>${i[0]}</summary><p>${i[1]}</p></details>`).join(''); break;
      }
    });
    return h;
  }

  /* home */
  function archSVG() {
    const nd = (id, x, y, w, h, t, s) => `<g class="nd" data-n="${id}"><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="16"/><text class="tt" x="${x + w / 2}" y="${y + h / 2 - 2}" text-anchor="middle">${t}</text><text class="sm" x="${x + w / 2}" y="${y + h / 2 + 18}" text-anchor="middle">${s}</text></g>`;
    const lb = (x, y, t) => { const w = t.length * 7.2 + 20; return `<g class="lb"><rect x="${x - w / 2}" y="${y - 12}" width="${w}" height="24"/><text x="${x}" y="${y + 4}" text-anchor="middle">${t}</text></g>`; };
    return `<svg viewBox="0 0 900 440" role="img" aria-label="UrBackup 구성도">
      <defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5 0 10z" fill="var(--pt)"/></marker></defs>
      <path class="ln pt" d="M240 72 C300 72 290 175 345 185" marker-end="url(#ar)"/>
      <path class="ln pt" d="M555 185 C610 175 600 72 660 72" marker-end="url(#ar)"/>
      <path class="ln pt" d="M660 342 C600 342 610 255 555 245" marker-end="url(#ar)"/>
      <path class="ln" d="M450 280 V340" marker-end="url(#ar)"/>
      <path class="ln" d="M345 250 C290 260 300 342 240 342" marker-end="url(#ar)"/>
      ${lb(292, 120, '55414')}${lb(608, 120, '35621 · UDP 35622/3')}${lb(608, 300, '55415')}${lb(450, 312, '저장')}${lb(290, 300, '25/465/587')}
      ${nd('admin', 30, 30, 210, 84, '① 관리자 PC', '웹 브라우저')}${nd('server', 345, 150, 210, 130, '② UrBackup Server', '웹 UI · 정책 · 수집')}
      ${nd('client', 660, 30, 210, 84, '③ 클라이언트 PC', '백업 에이전트')}${nd('store', 345, 340, 210, 76, '④ 백업 저장소', 'C:\\urbackup_store')}
      ${nd('restore', 660, 300, 210, 84, '⑤ 복구 ISO / USB', 'OS 통째 복구')}${nd('mail', 30, 300, 210, 84, '⑥ 메일 서버', '실패 알림')}</svg>`;
  }
  function home() {
    const top = [['status', 184], ['activities', 261], ['backups', 346], ['logs', 418], ['statistics', 491], ['settings', 575]];
    let h = `<div class="hero"><div class="eyebrow">운영 가이드 · Overview</div><h1>UrBackup 웹 전체를<br>화면 그대로 따라갑니다</h1><p class="lead" style="margin-bottom:0">${PAGES.home.lead}</p>
      <div class="meta"><span class="chip">버전 <b>2.5.39</b></span><span class="chip">웹 <b>:55414</b></span><span class="chip">서버 <b>192.168.96.129</b></span><span class="chip">실측 <b>2026-12-22</b></span><span class="chip">화면 <b>실제 캡처 40장+</b></span></div>
      <p style="margin:26px 0 0"><a class="btn" href="#/settings">Settings 전 탭 보기 →</a> &nbsp;<a class="btn ghost" href="#/restore">OS 이미지 복구</a></p></div>`;
    h += `<h2 style="margin-top:44px">웹 메인 화면 — 번호를 눌러 해당 메뉴로</h2><p class="sec-lead">UrBackup 웹의 첫 화면입니다. 상단 메뉴 6개와 아래 표는 이 가이드의 목차와 1:1 입니다. 번호를 누르면 해당 메뉴로 이동합니다.</p>`;
    h += `<figure><div class="shot" data-src="${IMG}01_status.png" data-cap="UrBackup 웹 메인(Status)" style="aspect-ratio:1280/500"><img src="${IMG}01_status.png" alt="UrBackup 웹 메인" style="position:absolute;left:0;top:0;width:100%"><span class="zoomhint">클릭하면 원본 확대</span>`;
    top.forEach((t, i) => { h += `<span class="mk" data-go="${t[0]}" style="left:${t[1] / 1280 * 100}%;top:${74 / 500 * 100}%" title="${PAGES[t[0]].title}">${i + 1}</span>`; });
    h += `</div><figcaption class="cap">상단 메뉴 ① Status ② Activities ③ Backups ④ Logs ⑤ Statistics ⑥ Settings</figcaption></figure>`;
    h += `<h2>구성도와 포트 맵 — 클릭하면 설명</h2><p class="sec-lead">박스나 포트 버튼을 누르면 역할과 관련 메뉴가 아래에 열립니다.</p><div class="arch">${archSVG()}<div class="portgrid">${PORTS.map((p, i) => `<button data-p="${i}">${p[0]} / ${p[1]}</button>`).join('')}</div><div class="archinfo" id="archinfo"><h4>구성요소를 선택하세요</h4><p>서버 1대가 백업을 저장하고, 각 PC 의 클라이언트가 서버와 통신합니다. 백업 종류는 파일(Full/증분)과 이미지(디스크 통째)입니다.</p></div></div>`;
    h += `<h2>전체 메뉴</h2><div class="grid g4">${MENU_CARDS.map(c => `<a class="card" href="#/${c[0]}"><div class="ci">${ico(c[1], '')}</div><h4>${c[2]}</h4><p>${c[3]}</p><div class="tags">${c[4].map(t => `<span class="tag">${t}</span>`).join('')}</div></a>`).join('')}</div>`;
    h += `<h2>처음 쓰는 순서</h2><ol class="steps"><li><b>관리자 계정 만들기</b><a href="#/users">Users</a> — Status 의 노란 경고가 사라집니다.</li><li><b>저장 경로·정리 시간 확인</b><a href="#/general-server">General → Server</a> — 첫 백업 전에 끝냅니다.</li><li><b>클라이언트 설치와 등록</b><a href="#/status-add">Add new client</a></li><li><b>이미지 백업 정책 확정</b><a href="#/cs-image">Image Backups</a> · <a href="#/cs-client">Client</a> 의 백업 창</li><li><b>알림 메일 확인</b><a href="#/mail">Mail</a> · <a href="#/cs-alerts">Alerts</a></li><li><b>복구 리허설</b><a href="#/restore">OS 이미지 복구</a></li></ol>`;
    return h;
  }
  function bindHome() {
    const info = $('#archinfo'); if (!info) return;
    const show = id => {
      const a = ARCH[id]; $$('.nd').forEach(n => n.classList.toggle('on', n.dataset.n === id));
      info.innerHTML = `<h4>${a.t} <span class="tag">${a.port}</span></h4><p>${a.d}</p><p style="margin-top:12px"><a class="btn ghost" href="#/${a.go}">관련 메뉴 열기 →</a></p>`;
    };
    $$('.nd').forEach(n => n.onclick = () => { show(n.dataset.n); $$('.portgrid button').forEach(b => b.classList.remove('on')); });
    $$('.portgrid button').forEach(b => b.onclick = () => {
      const p = PORTS[b.dataset.p]; $$('.portgrid button').forEach(x => x.classList.toggle('on', x === b)); show(p[3]);
      info.querySelector('h4').insertAdjacentHTML('afterend', `<p class="rec">포트 ${p[0]}/${p[1]} — ${p[2]}</p>`);
    });
    $$('.mk[data-go]').forEach(m => m.onclick = e => { e.stopPropagation(); location.hash = '#/' + m.dataset.go; });
  }

  /* router */
  let cur = '';
  function route() {
    const m = (location.hash || '#/home').replace(/^#\//, '').split('/');
    let id = m[0] || 'home'; if (!PAGES[id]) id = 'home';
    const p = PAGES[id], main = $('#main');
    cur = id;
    let h = '<article class="page">';
    if (id === 'home') h += home();
    else h += `<div class="eyebrow">${p.group || '메뉴'}</div><h1>${p.title}</h1><p class="lead">${p.lead}</p>` + blocks(p);
    if (id !== 'home') {
      const i = ORDER.indexOf(id), pv = PAGES[ORDER[i - 1]], nx = PAGES[ORDER[i + 1]];
      h += `<div class="pn">${pv ? `<a href="#/${pv.id}"><small>← 이전</small>${pv.title}</a>` : '<span style="flex:1"></span>'}${nx ? `<a class="nx" href="#/${nx.id}"><small>다음 →</small>${nx.title}</a>` : '<span style="flex:1"></span>'}</div>`;
    }
    h += `<div class="foot">UrBackup Server 2.5.39 운영 가이드 · 화면은 운영 랩에서 직접 캡처 · 비밀번호 등 민감값은 마스킹</div></article>`;
    main.innerHTML = h;
    if (id === 'home') bindHome();
    bindCommon();
    $$('#side a').forEach(a => a.classList.toggle('on', a.dataset.id === id));
    const nav = NAV.find(n => n.items && n.items.includes(id));
    if (nav) { $(`.grp[data-g="${nav.g}"]`).classList.add('open'); $(`.sub[data-g="${nav.g}"]`).classList.add('open'); }
    crumbs(p, nav);
    $('#side').classList.remove('open');
    document.title = (id === 'home' ? '' : p.title + ' · ') + 'UrBackup 운영 가이드';
    if (m[1]) { const el = document.getElementById(m[1]); if (el) setTimeout(() => { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); hl(m[1], true); setTimeout(() => hl(m[1], false), 2600); }, 120); }
    else window.scrollTo(0, 0);
  }
  function crumbs(p, nav) {
    let h = `<a href="#/home">Overview</a>`;
    if (nav) h += `<i>/</i><span>${nav.g}</span>`;
    if (p.id !== 'home') h += `<i>/</i><b>${p.nav || p.title}</b>`;
    $('#crumbs').innerHTML = h;
  }
  function hl(k, on) { $$(`[data-k="${k}"]`).forEach(e => e.classList.toggle('hl', on)); }
  function bindCommon() {
    $$('.mk[data-k]').forEach(m => {
      m.onmouseenter = () => hl(m.dataset.k, true); m.onmouseleave = () => hl(m.dataset.k, false);
      m.onclick = e => { e.stopPropagation(); const r = document.getElementById(m.dataset.k); if (r) { r.scrollIntoView({ block: 'center', behavior: 'smooth' }); hl(m.dataset.k, true); setTimeout(() => hl(m.dataset.k, false), 2200); } };
    });
    $$('tr.fr').forEach(r => { r.onmouseenter = () => hl(r.dataset.k, true); r.onmouseleave = () => hl(r.dataset.k, false); });
    $$('.shot').forEach(s => s.onclick = () => zoom(s.dataset.src, s.dataset.cap));
    const done = JSON.parse(localStorage.getItem('urb_ck') || '{}');
    $$('.ck li').forEach(li => { const k = li.dataset.ck; li.classList.toggle('on', !!done[k]); li.onclick = () => { done[k] = !done[k]; li.classList.toggle('on', done[k]); localStorage.setItem('urb_ck', JSON.stringify(done)); }; });
  }

  /* modal */
  const modal = $('#modal'), mimg = $('#mimg'), mbody = $('#mbody');
  function zoom(src, cap) { mimg.src = src; $('#mcap').textContent = cap || ''; mbody.classList.remove('full'); modal.classList.add('on'); document.body.style.overflow = 'hidden'; }
  function unzoom() { modal.classList.remove('on'); document.body.style.overflow = ''; }
  mimg.onclick = e => { e.stopPropagation(); mbody.classList.toggle('full'); };
  $('#mfit').onclick = () => mbody.classList.toggle('full');
  $('#mclose').onclick = unzoom;
  mbody.onclick = e => { if (e.target === mbody) unzoom(); };
  modal.onclick = e => { if (e.target === modal) unzoom(); };

  /* search */
  const IDX = [];
  const strip = s => String(s).replace(/<[^>]+>/g, ' ').replace(/&[a-z]+;/g, ' ');
  Object.values(PAGES).forEach(p => {
    IDX.push({ id: p.id, title: p.title, sub: p.lead ? strip(p.lead).slice(0, 80) : '', txt: (p.title + ' ' + strip(p.lead || '')).toLowerCase() });
    let si = 0;
    (p.blocks || []).forEach(b => {
      if (b.t === 'shot') { (b.f || []).forEach((f, i) => IDX.push({ id: p.id, k: `s${si}f${i + 1}`, title: strip(f.ui), sub: p.title, txt: strip([f.ui, f.mean, f.def, f.rec, f.warn].join(' ')).toLowerCase() })); si++; }
      else if (b.t === 'tbl') b.rows.forEach(r => IDX.push({ id: p.id, title: strip(r[0]), sub: p.title, txt: strip(r.join(' ')).toLowerCase() }));
      else if (b.t === 'faq') b.items.forEach(r => IDX.push({ id: p.id, title: r[0], sub: p.title + ' · FAQ', txt: (r[0] + r[1]).toLowerCase() }));
    });
  });
  const si = $('#q'), res = $('#res'); let sel = -1, list = [];
  function doSearch() {
    const q = si.value.trim().toLowerCase(); if (!q) { res.classList.remove('on'); return; }
    const toks = q.split(/\s+/);
    list = IDX.map(e => { let s = 0; for (const t of toks) { if (!e.txt.includes(t)) return null; s += e.title.toLowerCase().includes(t) ? 5 : 1; } return { e, s }; }).filter(Boolean).sort((a, b) => b.s - a.s).slice(0, 14).map(x => x.e);
    sel = -1;
    const hi = t => { let o = esc(t); toks.forEach(k => { o = o.replace(new RegExp('(' + k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig'), '<em>$1</em>'); }); return o; };
    res.innerHTML = list.length ? list.map((e, i) => `<a href="#/${e.id}${e.k ? '/' + e.k : ''}" data-i="${i}">${hi(e.title)}<small>${hi(e.sub)}</small></a>`).join('') : '<div class="none">결과가 없습니다. 다른 단어로 찾아 보세요.</div>';
    res.classList.add('on');
  }
  si.oninput = doSearch; si.onfocus = doSearch;
  res.onclick = e => { if (e.target.closest('a')) { res.classList.remove('on'); si.blur(); } };
  document.addEventListener('click', e => { if (!e.target.closest('.search')) res.classList.remove('on'); });
  si.onkeydown = e => {
    const as = $$('a', res); if (!as.length) return;
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, as.length - 1); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); e.preventDefault(); }
    else if (e.key === 'Enter') { (as[Math.max(sel, 0)]).click(); location.hash = as[Math.max(sel, 0)].getAttribute('href'); return; }
    as.forEach((a, i) => a.classList.toggle('sel', i === sel));
  };
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { if (modal.classList.contains('on')) unzoom(); else { res.classList.remove('on'); si.blur(); } }
    else if ((e.key === '/' || (e.key === 'k' && (e.ctrlKey || e.metaKey))) && document.activeElement !== si) { e.preventDefault(); si.focus(); si.select(); }
  });

  /* theme + mobile */
  const root = document.documentElement;
  root.dataset.theme = localStorage.getItem('urb_theme') || 'light';
  $('#theme').onclick = () => { const t = root.dataset.theme === 'dark' ? 'light' : 'dark'; root.dataset.theme = t; localStorage.setItem('urb_theme', t); };
  $('#burger').onclick = () => $('#side').classList.toggle('open');

  buildSide();
  window.addEventListener('hashchange', route);
  route();
})();
