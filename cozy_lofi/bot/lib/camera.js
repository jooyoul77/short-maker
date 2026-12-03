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
    return { ...d, pos, yaw, pitch, tp: `/tp @s ${pos.join(' ')} ${yaw} ${pitch}` }
  })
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

module.exports = { shots, formatShots, lookAngles }
