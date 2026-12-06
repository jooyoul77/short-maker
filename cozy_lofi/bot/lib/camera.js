// 관전(녹화) 카메라 좌표 계산: 건물 경계 상자 → 예쁜 각도의 /tp 명령
'use strict'

const deg = r => r * 180 / Math.PI
const round1 = v => Math.round(v * 10) / 10

// 마인크래프트 yaw: 0=남(+z), 90=서(-x), 180=북, -90=동
function lookAngles (from, to) {
  const dx = to[0] - from[0]; const dy = to[1] - from[1]; const dz = to[2] - from[2]
  const yaw = deg(Math.atan2(-dx, dz))
  const pitch = -deg(Math.atan2(dy, Math.hypot(dx, dz)))
  return [round1(yaw), round1(pitch)]
}

/**
 * @param {{min:number[],max:number[]}} box 월드 좌표 경계 (집+마당)
 * @param {number[]} [focus] 월드 좌표 초점 (없으면 상자 중심)
 * @param {string} front 정면 방향 (south 고정 지원, 다른 방향은 회전)
 */
function shots (box, focus, front = 'south') {
  const c = focus || box.min.map((v, i) => (v + box.max[i] + 1) / 2)
  const span = Math.max(box.max[0] - box.min[0] + 1, box.max[2] - box.min[2] + 1)
  const D = 1.15 * span + 6 // 1080p·FOV70 에서 집+마당이 화면 70% 정도
  // 정면 기준 각도(남쪽=0). 다른 정면이면 회전
  const rot = { south: 0, west: 90, north: 180, east: -90 }[front] || 0
  const place = (angleDeg, dist, height) => {
    const a = (angleDeg + rot) * Math.PI / 180
    // angle 0 = 정면(+z)에서 바라봄, +각도 = 동쪽으로 돌기
    return [c[0] + Math.sin(a) * dist, c[1] + height, c[2] + Math.cos(a) * dist]
  }
  const defs = [
    { id: 'hero_se', label: '메인: 남동 45° 대각선 (현관+모닥불+굴뚝 연기)', angle: 45, dist: D, h: D * 0.42 },
    { id: 'hero_sw', label: '보조: 남서 45° 대각선', angle: -45, dist: D, h: D * 0.42 },
    { id: 'front_low', label: '정면 낮은 시선 (모닥불 전경, 시네마틱)', angle: 8, dist: D * 0.75, h: 1.2 },
    { id: 'iso_high', label: '높은 아이소메트릭 (건축 타임랩스용)', angle: 45, dist: D * 0.9, h: D * 0.9 },
    { id: 'back_ne', label: '뒤쪽 북동 (굴뚝·지붕 실루엣)', angle: 140, dist: D, h: D * 0.35 }
  ]
  return defs.map(d => {
    const pos = place(d.angle, d.dist, d.h).map(round1)
    const [yaw, pitch] = lookAngles(pos, c)
    return { ...d, pos, yaw, pitch, target: c.map(round1), tp: `/tp @s ${pos.join(' ')} ${yaw} ${pitch}` }
  })
}

// ---------- 완공 후 대기 장면의 느린 카메라 움직임 (끝 = 처음 → 반복 재생해도 이음매가 없다) ----------
const smoother = u => u * u * u * (u * (u * 6 - 15) + 10)
const lerp = (a, b, u) => a + (b - a) * u
const lerp3 = (a, b, u) => a.map((v, i) => lerp(v, b[i], u))

/**
 * @param {object[]} shots  [메인, 클로즈업1, 클로즈업2…] (pos·target 필요)
 * @param {number} seconds 전체 길이 (이 시간 뒤 정확히 처음 자세로 돌아옴)
 * @param {'tour'|'sway'|'breathe'} mode breathe = 실내용 초미세 호흡, tour = 전체 뷰 ↔ 클로즈업을 부드럽게 오감, sway = 메인 뷰에서 아주 느린 좌우 호(±6°)
 * @returns {{at:(t:number)=>{pos:number[],yaw:number,pitch:number}, segments:object[]}}
 */
function driftPath (shots, seconds, mode = 'tour') {
  const A = shots[0]
  const tgtOf = s => s.target || A.target
  const pose = (pos, tgt) => { const [yaw, pitch] = lookAngles(pos, tgt); return { pos: pos.map(v => Math.round(v * 100) / 100), yaw, pitch } }
  // 대상 주위로 수평 회전한 위치
  const orbit = (s, deg) => {
    const t = tgtOf(s); const a = deg * Math.PI / 180
    const dx = s.pos[0] - t[0]; const dz = s.pos[2] - t[2]
    return [t[0] + dx * Math.cos(a) - dz * Math.sin(a), s.pos[1], t[2] + dx * Math.sin(a) + dz * Math.cos(a)]
  }
  if (mode === 'breathe') {
    // 실내 고정: 숨 쉬듯 ±0.7° 좌우 + 위아래 3cm (주기 = seconds, 시작·끝 같은 자세 → 반복 재생 이음매 없음)
    const w = t => 2 * Math.PI * (t % seconds) / seconds
    return {
      segments: [{ kind: 'breathe', from: 0, to: seconds }],
      at: t => { const p = orbit(A, 0.7 * Math.sin(w(t))); p[1] += 0.03 * Math.sin(2 * w(t)); return pose(p, tgtOf(A)) }
    }
  }
  const closes = shots.slice(1, 3)
  if (mode === 'sway' || !closes.length) {
    const amp = 6
    return {
      segments: [{ kind: 'sway', from: 0, to: seconds }],
      at: t => pose(orbit(A, amp * Math.sin(2 * Math.PI * (t % seconds) / seconds)), tgtOf(A))
    }
  }
  // 메인 머무름 → 클로즈업으로 이동 → 머무름 → 메인 복귀 … (가중치 비율로 시간 배분)
  const segs = []
  for (const c of closes) segs.push({ kind: 'dwell', s: A, w: 3 }, { kind: 'move', a: A, b: c, w: 2 }, { kind: 'dwell', s: c, w: 2.5 }, { kind: 'move', a: c, b: A, w: 2 })
  const W = segs.reduce((m, s) => m + s.w, 0)
  let acc = 0
  for (const s of segs) { s.from = acc / W * seconds; acc += s.w; s.to = acc / W * seconds }
  return {
    segments: segs.map(s => ({ kind: s.kind, from: s.from, to: s.to, id: s.kind === 'dwell' ? s.s.id : `${s.a.id}->${s.b.id}` })),
    at (t) {
      t = ((t % seconds) + seconds) % seconds
      const s = segs.find(x => t >= x.from && t < x.to) || segs[segs.length - 1]
      const u = Math.min(1, Math.max(0, (t - s.from) / (s.to - s.from)))
      if (s.kind === 'dwell') {
        // 머무는 동안에도 아주 미세하게 (±2.5°) 돌았다가 제자리 — 시작·끝 0
        return pose(orbit(s.s, 2.5 * Math.sin(2 * Math.PI * u)), tgtOf(s.s))
      }
      const e = smoother(u)
      const pos = lerp3(s.a.pos, s.b.pos, e)
      pos[1] += Math.sin(Math.PI * e) * 3 // 살짝 떠올랐다 내려앉는 호 (나무·지붕 관통 방지)
      return pose(pos, lerp3(tgtOf(s.a), tgtOf(s.b), e))
    }
  }
}

function formatShots (list, playerHint = '<내닉네임>') {
  const lines = ['=== 녹화 카메라 좌표 (게임 채팅에 그대로 입력, OP 필요) ===', '/gamemode spectator   ← 먼저 관전 모드 (F1 로 HUD 숨기기)']
  for (const s of list) {
    lines.push(`[${s.id}] ${s.label}`)
    lines.push(`  ${s.tp}`)
  }
  lines.push(`서버 콘솔에서는: tp ${playerHint} ${list[0].pos.join(' ')} ${list[0].yaw} ${list[0].pitch}`)
  return lines.join('\n')
}

module.exports = { shots, formatShots, lookAngles, driftPath }
