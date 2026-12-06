// 별자리 다락방(stargaze_attic) 전용 순수 함수 — 서버 없이 selftest 로 검증 (Phase 87, 작업 지시서 #92)
//  1) skyPlan/skyTimeAt: 시간 게임룰은 멈춰 두고(advance_time false) 봇이 /time set 을 잘게 쪼개 보내 별·해를 아주 천천히 흐르게 한다.
//     마인크래프트 해·달·별: 동(+X) → 하늘 → 서(-X). 밤 14000→22000, 여명·일출 22500→24000.
//  2) horizonCommands: 창밖 먼 동쪽 지평선에 낮은 어두운 능선 실루엣 + 아주 작은 등불 2~3개 (하늘·별 시야는 가리지 않게 낮게).
'use strict'

const SKY = { NIGHT_FROM: 14000, NIGHT_TO: 22000, DAWN_FROM: 22500, DAWN_TO: 24000 }
const MAX_TICK = 23999 // 24000 = 0 으로 감기면 낮 12000 이 아니라 일출 직후라 한 틱 앞에서 멈춘다

/** rate = 초당 게임 틱 (0.224 = 8000틱을 9시간 55분에). from→to 로 가다 to 에서 멈춤 */
function skyPlan ({ from = SKY.NIGHT_FROM, to = SKY.NIGHT_TO, rate }) {
  if (!(rate > 0)) throw new Error(`rate(초당 틱)는 0보다 커야 함: ${rate}`)
  if (!(to > from)) throw new Error(`to(${to}) 는 from(${from}) 보다 커야 함`)
  if (to > 24000) throw new Error('to 는 24000 이하')
  return { from, to, rate, seconds: (to - from) / rate }
}

/** t초 시점의 게임 시간(정수 틱) */
function skyTimeAt (plan, t) {
  return Math.min(Math.floor(plan.from + plan.rate * Math.max(0, t)), Math.min(plan.to, MAX_TICK))
}

/** 초당 rate 틱을 채팅 명령 폭주 없이 보내기 위한 간격 {stepTicks, intervalMs} — 명령은 초당 12개 이하 */
function sendCadence (rate) {
  const stepTicks = Math.max(1, Math.ceil(rate / 12))
  return { stepTicks, intervalMs: Math.round(stepTicks / rate * 1000) }
}

// 결정적 의사난수 (seed 문자열 → 0..1)
function rng (seed) {
  let h = 2166136261
  for (const ch of String(seed)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) }
  return () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 100000) / 100000 }
}

/**
 * 동쪽 지평선 능선. 좌표는 청사진 원점 기준 → 월드 좌표.
 * 능선은 어두운 blackstone, 높이는 눈높이(바닥+2.6)보다 거의 낮은 0~max_h 칸 → 하늘을 안 가림.
 * 작은 등불 = 능선 앞 낮은 울타리 기둥 위 lantern 2~3개.
 */
function horizonPlan (bp, origin) {
  const h = bp && bp.horizon
  if (!h) return null
  const rand = rng(h.seed || 'stargaze')
  const step = 4
  const cols = []
  let level = 1 + rand() * 1.5
  for (let z = h.z0; z < h.z1; z += step) {
    level = Math.min(h.max_h, Math.max(0, level + (rand() - 0.5) * 1.6)) // 완만한 능선
    const x0 = h.x0 + Math.floor(rand() * 6)
    cols.push({ z, z1: Math.min(z + step - 1, h.z1), x0, x1: h.x1, top: Math.round(level) })
  }
  const lights = []
  for (let i = 0; i < h.lights; i++) {
    const c = cols[Math.floor((i + 0.5) * cols.length / h.lights)]
    lights.push({ x: c.x0 - 3, z: c.z + 1, y: c.top })
  }
  return { cols, lights, box: { x0: h.x0, x1: h.x1, z0: h.z0, z1: h.z1 } }
}

function horizonCommands (bp, origin) {
  const p = horizonPlan(bp, origin)
  if (!p) return []
  const [ox, oy, oz] = origin
  const cmds = [`/forceload add ${ox + p.box.x0} ${oz + p.box.z0} ${ox + p.box.x1} ${oz + p.box.z1}`]
  for (const c of p.cols) {
    // 지면(oy-1) 아래 2칸부터 능선 꼭대기까지 (지면과 이어져 떠 보이지 않게)
    cmds.push(`/fill ${ox + c.x0} ${oy - 3} ${oz + c.z} ${ox + c.x1} ${oy - 1 + c.top} ${oz + c.z1} minecraft:blackstone`)
  }
  for (const l of p.lights) {
    const x = ox + l.x; const z = oz + l.z; const y = oy - 1 + l.y + 1
    cmds.push(`/setblock ${x} ${y} ${z} minecraft:oak_fence`, `/setblock ${x} ${y + 1} ${z} minecraft:lantern[hanging=false]`)
  }
  return cmds
}

module.exports = { SKY, MAX_TICK, skyPlan, skyTimeAt, sendCadence, horizonPlan, horizonCommands }
