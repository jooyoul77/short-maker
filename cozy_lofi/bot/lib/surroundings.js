// 건물 주변 자연 조경 계획 (서버 없이 계산되는 순수 함수 → selftest 로 검증)
//
// planSurroundings({ box, groundY, front, seed, camera, avoid, isFree }) → { cmds, items, decorBox }
//   box     : 건물 월드 경계 {min,max}. 이 상자 + KEEP_OUT(2칸)은 절대 건드리지 않는다.
//   groundY : 잔디 블록의 y (건물 원점 y - 1). 식물·나무는 groundY+1 부터 놓는다.
//   front   : 건물 정면 (south|north|east|west) — 오솔길·가로등이 정면에서 뻗어 나간다.
//   camera  : 카메라 샷 목록(camera.shots) — 나무·가로등·사탕수수가 화면을 가리지 않게 시선 통로를 비운다.
//   avoid   : 다른 건물 경계 상자 목록 (이웃 부지 침범 금지)
//   isFree  : (x,z) => bool  해당 칸 지면이 잔디이고 위가 비었는지 (없으면 평지로 가정)
'use strict'

const KEEP_OUT = 2 // 건물 본체 + 여유 2블록
const RING = { plantMin: 3, treeMin: 8, max: 24 }

// 시드 고정 난수 (같은 건물은 매번 같은 조경 → 재실행해도 같은 화면)
function rng (seed) {
  let s = 0
  for (const ch of String(seed)) s = (s * 31 + ch.charCodeAt(0)) >>> 0
  s = s || 1
  return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296 }
}

// 상자 바깥까지의 체비셰프 거리 (상자 안이면 0)
function boxDist (b, x, z) {
  const dx = Math.max(b.min[0] - x, 0, x - b.max[0])
  const dz = Math.max(b.min[2] - z, 0, z - b.max[2])
  return Math.max(dx, dz)
}

function segDist (p, a, b) {
  const vx = b[0] - a[0]; const vz = b[1] - a[1]
  const L = vx * vx + vz * vz || 1
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / L))
  return Math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vz))
}

const DIRS = { south: [0, 1], north: [0, -1], east: [1, 0], west: [-1, 0] }

function planSurroundings ({ box, groundY, front = 'south', seed = 'cozy', camera = [], avoid = [], isFree = () => true }) {
  const R = rng(seed)
  const ri = (a, b) => a + Math.floor(R() * (b - a + 1))
  const pick = arr => arr[Math.floor(R() * arr.length)]
  const y0 = groundY + 1
  const center = [(box.min[0] + box.max[0]) / 2, (box.min[2] + box.max[2]) / 2]

  // 시선 통로: 건물 중심 → 각 카메라 위치(수평). 키 큰 것은 이 선에서 떨어뜨린다.
  const sightLines = camera.filter(s => ['hero_se', 'hero_sw', 'front_low'].includes(s.id)).map(s => [s.pos[0], s.pos[2]])
  const sightClear = (x, z, r) => sightLines.every(c => segDist([x + 0.5, z + 0.5], center, c) >= r)

  const used = new Set() // 이미 무언가 놓인 (x,z)
  const key = (x, z) => `${x},${z}`
  const inside = (x, z, pad = 0) => boxDist(box, x, z) <= KEEP_OUT + pad || avoid.some(b => boxDist(b, x, z) <= KEEP_OUT + pad)
  const okCell = (x, z, minD, maxD = RING.max) => {
    const d = boxDist(box, x, z)
    return d >= minD && d <= maxD && !inside(x, z) && !used.has(key(x, z)) && isFree(x, z)
  }

  const cmds = []; const items = []
  const add = (kind, x, z, list) => { items.push({ kind, x, z }); cmds.push(...list) }
  const sb = (x, y, z, b) => `/setblock ${x} ${y} ${z} minecraft:${b}`
  const fill = (a, b, block, filter) => `/fill ${a.join(' ')} ${b.join(' ')} minecraft:${block}${filter ? ` replace minecraft:${filter}` : ''}`

  // 1) 오솔길: 정면 가운데에서 바깥으로 구불구불 (지면 블록 교체 → 시야를 가리지 않음)
  const [fx, fz] = DIRS[front] || DIRS.south
  const [sx, sz] = [-fz, fx] // 옆 방향
  const startAlong = fz ? (fz > 0 ? box.max[2] : box.min[2]) : (fx > 0 ? box.max[0] : box.min[0])
  const mid = fz ? Math.round(center[0]) : Math.round(center[1])
  const pathCells = []
  const phase = R() * Math.PI * 2
  const toXZ = (along, side) => (fz ? [side, along] : [along, side])
  const s0 = KEEP_OUT + 1 // 여유 구역 바로 바깥에서 시작
  for (let s = s0; s <= RING.max - 2; s++) {
    const off = Math.round(Math.sin(s / 4 + phase) * 1.6)
    const along = startAlong + (fz || fx) * s
    for (const w of [0, 1]) {
      const side = mid + off + w
      const [x, z] = toXZ(along, side)
      if (inside(x, z) || used.has(key(x, z)) || !isFree(x, z)) continue
      used.add(key(x, z))
      const roll = R()
      const block = s < s0 + 2 ? 'cobblestone' : roll < 0.45 ? 'mossy_cobblestone' : roll < 0.75 ? 'cobblestone' : 'gravel'
      pathCells.push({ x, z, s, along, side, w })
      add('path', x, z, [sb(x, groundY, z, block)])
    }
  }

  // 2) 가로등: 길 양옆에 번갈아 5칸 간격 (울타리 2칸 + 랜턴)
  let lampSide = 1
  for (const p of pathCells.filter(p => p.w === 0 && (p.s - s0 - 1) % 5 === 0)) {
    const side = p.side + (lampSide > 0 ? 2 : -1) // 길 폭 2칸(w=0,1) 바로 바깥
    const [x, z] = toXZ(p.along, side)
    lampSide = -lampSide
    if (!okCell(x, z, 1) || !sightClear(x, z, 1.5)) continue
    used.add(key(x, z))
    add('lamp', x, z, [fill([x, y0, z], [x, y0 + 1, z], 'oak_fence'), sb(x, y0 + 2, z, 'lantern[hanging=false]')])
  }

  // 3) 연못: 정면 옆 대각선 쪽 (물 + 수련잎 + 둘레 사탕수수)
  const pondSide = R() < 0.5 ? 1 : -1
  for (let tries = 0; tries < 40; tries++) {
    const dist = ri(10, 16); const lat = pondSide * ri(9, 14)
    const cx = Math.round(center[0] + fx * dist + sx * lat); const cz = Math.round(center[1] + fz * dist + sz * lat)
    const rx = ri(2, 3); const rz = ri(2, 3)
    const cells = []
    for (let x = cx - rx; x <= cx + rx; x++) {
      for (let z = cz - rz; z <= cz + rz; z++) if (((x - cx) / (rx + 0.5)) ** 2 + ((z - cz) / (rz + 0.5)) ** 2 <= 1) cells.push([x, z])
    }
    if (!cells.every(([x, z]) => okCell(x, z, 4))) continue
    const water = new Set(cells.map(([x, z]) => key(x, z)))
    cells.forEach(([x, z]) => used.add(key(x, z)))
    const list = cells.map(([x, z]) => sb(x, groundY, z, 'water'))
    // 수련잎: 물 위 몇 칸
    cells.filter(() => R() < 0.25).forEach(([x, z]) => list.push(sb(x, y0, z, 'lily_pad')))
    // 사탕수수: 물에 맞닿은 잔디 위 (2~3칸 높이)
    const rim = []
    for (const [x, z] of cells) {
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const k = key(x + dx, z + dz)
        if (!water.has(k) && !rim.some(r => key(...r) === k)) rim.push([x + dx, z + dz])
      }
    }
    for (const [x, z] of rim) {
      if (R() > 0.35 || !okCell(x, z, 4) || !sightClear(x, z, 2)) continue
      used.add(key(x, z))
      list.push(fill([x, y0, z], [x, y0 + ri(1, 2), z], 'sugar_cane'))
    }
    add('pond', cx, cz, list)
    break
  }

  // 4) 나무: 참나무·자작나무, 부지 바깥 8~24칸, 서로 4칸 이상, 카메라 시선에서 5칸 이상
  const trees = []
  const treeTarget = 12
  for (let tries = 0; tries < 600 && trees.length < treeTarget; tries++) {
    const x = ri(box.min[0] - RING.max, box.max[0] + RING.max); const z = ri(box.min[2] - RING.max, box.max[2] + RING.max)
    if (!okCell(x, z, RING.treeMin) || inside(x, z, 2)) continue // 잎(반경 2)도 여유 구역 밖
    if (!sightClear(x, z, 5)) continue
    if (pathCells.some(p => Math.abs(p.x - x) + Math.abs(p.z - z) < 3)) continue
    if (trees.some(t => Math.hypot(t[0] - x, t[1] - z) < 4.5)) continue
    trees.push([x, z])
    used.add(key(x, z))
    const kind = R() < 0.55 ? 'oak' : 'birch'
    const h = kind === 'birch' ? ri(5, 7) : ri(4, 6)
    const log = `${kind}_log[axis=y]`; const leaves = `${kind}_leaves[persistent=true]`
    const top = y0 + h - 1
    add(`tree_${kind}`, x, z, [
      fill([x, y0, z], [x, top, z], log),
      // 아래 두 층: 5x5 에서 모서리 뺀 십자 두 장
      fill([x - 2, top - 2, z - 1], [x + 2, top - 1, z + 1], leaves, 'air'),
      fill([x - 1, top - 2, z - 2], [x + 1, top - 1, z + 2], leaves, 'air'),
      // 꼭대기: 3x3 + 십자 모자
      fill([x - 1, top, z - 1], [x + 1, top, z + 1], leaves, 'air'),
      fill([x - 1, top + 1, z], [x + 1, top + 1, z], leaves, 'air'),
      fill([x, top + 1, z - 1], [x, top + 1, z + 1], leaves, 'air')
    ])
  }

  // 5) 풀·고사리·꽃: 부지 바깥 3~24칸에 흩뿌리기 (낮아서 시야 통로 제한 없음)
  const plants = ['short_grass', 'short_grass', 'short_grass', 'fern', 'fern', 'poppy', 'dandelion', 'lily_of_the_valley']
  for (let i = 0; i < 260; i++) {
    const x = ri(box.min[0] - RING.max, box.max[0] + RING.max); const z = ri(box.min[2] - RING.max, box.max[2] + RING.max)
    if (!okCell(x, z, RING.plantMin)) continue
    used.add(key(x, z))
    const p = pick(plants)
    add(p, x, z, [sb(x, y0, z, p)])
  }

  const decorBox = {
    min: [box.min[0] - RING.max, groundY, box.min[2] - RING.max],
    max: [box.max[0] + RING.max, groundY + 10, box.max[2] + RING.max]
  }
  return { cmds, items, decorBox, keepOut: KEEP_OUT, ring: RING }
}

// 각 명령이 건드리는 (x,z) 열 — selftest 에서 건물 침범 검사용
function touchedColumns (cmd) {
  const n = cmd.split(' ').slice(1).map(Number)
  if (cmd.startsWith('/setblock')) return [[n[0], n[2]]]
  const out = []
  for (let x = Math.min(n[0], n[3]); x <= Math.max(n[0], n[3]); x++) {
    for (let z = Math.min(n[2], n[5]); z <= Math.max(n[2], n[5]); z++) out.push([x, z])
  }
  return out
}

module.exports = { planSurroundings, touchedColumns, boxDist, KEEP_OUT, RING }
