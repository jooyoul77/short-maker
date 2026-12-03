// 어린왕자 '작은 행성' 월드 (공허 하늘 위에 떠 있는 둥근 섬) — 서버 없이 계산되는 순수 함수 → selftest 로 검증
//
//   planetLayout(k, prev)          k번째 행성(0 = 본 행성 B-612)의 중심·반경·다리 정보
//   planPlanet(p, { keepFlat })    둥근 섬 블록 → 층별 /fill 명령 (윗면 잔디 + 흙 → 돌 → 심층암 밑면)
//   planBridge(a, b, kind)         두 행성 사이 나무 현수교(rope) / 돌다리(stone)
//   planetShots(p, extra)          공중 부유 실루엣이 한눈에 들어오는 카메라
//
// 좌표 규칙: p.top = 잔디 윗면 블록 y (본 행성 120). 건물 원점 y = top + 1.
'use strict'

const MAIN = { center: [0, 120, 0], radius: 24, depth: 8 } // 윗면 y=120, 밑면 y=112 (중심)
const SAT = { radius: 16, depth: 7, gap: 12 } // 위성 행성: 반경 16~, 다리 길이 ≈ 12
// 위성 슬롯: 부모 행성에서 어느 방향으로 뻗는지 (축 정렬 → 다리가 곧게 놓인다). 10부작 = 본 행성 + 위성 9개
const SLOTS = [
  { parent: 0, dir: 'east', bridge: 'rope', dy: 0 },
  { parent: 0, dir: 'west', bridge: 'stone', dy: -2 },
  { parent: 0, dir: 'north', bridge: 'rope', dy: 2 },
  { parent: 1, dir: 'north', bridge: 'stone', dy: 1 },
  { parent: 2, dir: 'north', bridge: 'rope', dy: -1 },
  { parent: 1, dir: 'east', bridge: 'rope', dy: -2 },
  { parent: 2, dir: 'west', bridge: 'stone', dy: 2 },
  { parent: 3, dir: 'north', bridge: 'rope', dy: 0 },
  { parent: 6, dir: 'north', bridge: 'stone', dy: 1 }
]
const DIRV = { east: [1, 0], west: [-1, 0], north: [0, -1], south: [0, 1] }

// 시드 고정 난수/노이즈 (같은 행성은 항상 같은 모양)
function hash2 (seed, x, z) {
  let h = (seed * 374761393 + x * 668265263 + z * 2147483647) >>> 0
  h = Math.imul(h ^ (h >>> 13), 1274126177) >>> 0
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}
function seedOf (s) { let h = 7; for (const ch of String(s)) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return h || 1 }

// 부드러운 값 노이즈 (격자 4칸 보간) → 완만한 굴곡
function smoothNoise (seed, x, z, cell = 5) {
  const gx = Math.floor(x / cell); const gz = Math.floor(z / cell)
  const fx = x / cell - gx; const fz = z / cell - gz
  const s = t => t * t * (3 - 2 * t)
  const a = hash2(seed, gx, gz); const b = hash2(seed, gx + 1, gz)
  const c = hash2(seed, gx, gz + 1); const d = hash2(seed, gx + 1, gz + 1)
  const u = s(fx); const v = s(fz)
  return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
}

/**
 * k번째 행성 배치. prev = 이미 정해진 행성 목록 (부모 좌표 참조), need = 건물이 들어갈 최소 반경
 * @returns {{id:number,center:number[],radius:number,depth:number,top:number,parent?:number,dir?:string,bridge?:string}}
 */
function planetLayout (k, prev = [], need = 0) {
  if (k === 0) {
    const r = Math.max(MAIN.radius, Math.min(26, need))
    return { id: 0, center: [...MAIN.center], radius: r, depth: MAIN.depth, top: MAIN.center[1] }
  }
  const slot = SLOTS[(k - 1) % SLOTS.length]
  const parent = prev[slot.parent] || planetLayout(0)
  const radius = Math.max(SAT.radius, need)
  const [vx, vz] = DIRV[slot.dir]
  const dist = parent.radius + radius + SAT.gap
  const top = MAIN.center[1] + slot.dy
  const center = [parent.center[0] + vx * dist, top, parent.center[2] + vz * dist]
  return { id: k, center, radius, depth: SAT.depth, top, parent: parent.id, dir: slot.dir, bridge: slot.bridge }
}

/** 건물 경계(상대좌표 bounds)를 행성 중심에 놓을 때 필요한 반경: 반대각선 + 마당 여유 */
function radiusFor (bounds, margin = 7) {
  const hx = (bounds.max[0] - bounds.min[0] + 1) / 2; const hz = (bounds.max[2] - bounds.min[2] + 1) / 2
  return Math.ceil(Math.hypot(hx, hz)) + margin
}

/** 건물을 행성 중심에 놓는 원점 (y = 잔디 위 첫 층) */
function originOn (p, bounds) {
  return [
    p.center[0] - Math.round((bounds.min[0] + bounds.max[0]) / 2),
    p.top + 1,
    p.center[2] - Math.round((bounds.min[2] + bounds.max[2]) / 2)
  ]
}

// 깊이(윗면에서 아래로 몇 칸째)별 재료: 흙 → 돌 → 심층암
function materialAt (depthBelowTop) {
  if (depthBelowTop <= 0) return 'grass_block'
  if (depthBelowTop <= 2) return 'dirt'
  if (depthBelowTop <= 5) return 'stone'
  return 'deepslate'
}

/**
 * 행성 한 개의 기둥별 높이 지도. keepFlat = 평평하게 둘 월드 상자(건물+마당) 목록
 * @returns {Map<string,{x:number,z:number,top:number,bottom:number}>}
 */
function columns (p, { keepFlat = [] } = {}) {
  const [cx, , cz] = p.center; const R = p.radius; const seed = seedOf(`planet${p.id}`)
  const cols = new Map()
  const flat = (x, z) => keepFlat.some(b => x >= b.min[0] - 2 && x <= b.max[0] + 2 && z >= b.min[2] - 2 && z <= b.max[2] + 2)
  for (let x = cx - R; x <= cx + R; x++) {
    for (let z = cz - R; z <= cz + R; z++) {
      const r = Math.hypot(x - cx, z - cz)
      if (r > R + 0.35) continue
      const f = r / (R + 0.5)
      let top = p.top
      if (r > R - 1.1) top -= 1 // 둥글게 깎인 가장자리
      else if (!flat(x, z) && f > 0.45 && f < 0.88 && smoothNoise(seed, x, z) > 0.68) top += 1 // 완만한 언덕
      // 밑면: 반구(타원체) + 약간의 울퉁불퉁함. 가장자리도 흙 1칸은 남긴다
      const d = p.depth * Math.sqrt(Math.max(0, 1 - f * f)) + (hash2(seed + 1, x, z) < 0.3 ? 1 : 0)
      const bottom = Math.min(top - 1, p.top - Math.min(p.depth, Math.max(1, Math.round(d)))) // 본 행성 밑면 ≥ y=112
      cols.set(`${x},${z}`, { x, z, top, bottom })
    }
  }
  return cols
}

/** 같은 블록끼리 z 방향으로 이어 붙여 /fill 줄 단위로 압축 → 명령 수가 수백 개 수준 */
function planPlanet (p, opts = {}) {
  const cols = columns(p, opts)
  const vox = new Map() // `${x},${y}` → [[z, block]...]
  let minY = Infinity; let maxY = -Infinity
  for (const c of cols.values()) {
    for (let y = c.bottom; y <= c.top; y++) {
      const k = `${c.x},${y}`
      if (!vox.has(k)) vox.set(k, [])
      vox.get(k).push([c.z, materialAt(c.top - y)])
      minY = Math.min(minY, y); maxY = Math.max(maxY, y)
    }
  }
  const cmds = []
  let blocks = 0
  for (const [k, list] of vox) {
    const [x, y] = k.split(',').map(Number)
    list.sort((a, b) => a[0] - b[0])
    let i = 0
    while (i < list.length) {
      let j = i
      while (j + 1 < list.length && list[j + 1][0] === list[j][0] + 1 && list[j + 1][1] === list[i][1]) j++
      const z0 = list[i][0]; const z1 = list[j][0]; const b = list[i][1]
      cmds.push(z0 === z1 ? `/setblock ${x} ${y} ${z0} minecraft:${b}` : `/fill ${x} ${y} ${z0} ${x} ${y} ${z1} minecraft:${b}`)
      blocks += z1 - z0 + 1
      i = j + 1
    }
  }
  // 아래층부터 쌓는다 (재생 순서가 자연스럽고, 잔디가 마지막에 덮인다)
  const yOf = c => Number(c.split(' ')[2])
  cmds.sort((a, b) => yOf(a) - yOf(b))
  return { cmds, blocks, columns: cols, minY, maxY, box: { min: [p.center[0] - p.radius, minY, p.center[2] - p.radius], max: [p.center[0] + p.radius, maxY, p.center[2] + p.radius] } }
}

/**
 * 생물이 가장자리에서 떨어지지 않게 보이지 않는 방벽(barrier) 2칸 — 바깥 테두리 기둥 위.
 * gaps = 다리가 지나가는 [x,z] 목록 (그 근처 2칸은 비워 둔다)
 */
function planRim (p, cols, gaps = []) {
  const cmds = []
  for (const c of cols.values()) {
    const edge = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dz]) => !cols.has(`${c.x + dx},${c.z + dz}`))
    if (!edge) continue
    if (gaps.some(([gx, gz]) => Math.abs(gx - c.x) <= 2 && Math.abs(gz - c.z) <= 2)) continue
    cmds.push(`/fill ${c.x} ${c.top + 1} ${c.z} ${c.x} ${c.top + 2} ${c.z} minecraft:barrier replace minecraft:air`)
  }
  return cmds
}

/**
 * 두 행성 사이 다리 (축 정렬). kind: rope = 가운데가 살짝 처지는 나무 현수교, stone = 살짝 솟은 돌다리
 * 높이는 반 칸 단위(반블록)로 계산해 아래/위 반블록으로 매끈하게 잇는다.
 * @returns {{cmds:string[], deck:{x:number,y:number,z:number,block:string}[], ends:number[][]}}
 */
function planBridge (a, b, kind = 'rope') {
  const dx = Math.sign(b.center[0] - a.center[0]); const dz = Math.sign(b.center[2] - a.center[2])
  if ((dx !== 0) === (dz !== 0)) throw new Error('다리는 축 정렬된 두 행성 사이에만 놓을 수 있습니다')
  const alongA = dx ? a.center[0] : a.center[2]; const alongB = dx ? b.center[0] : b.center[2]
  const dir = dx || dz
  const s0 = alongA + dir * (a.radius - 3); const s1 = alongB - dir * (b.radius - 3) // 양쪽 땅 위 3칸부터
  const side = dx ? a.center[2] : a.center[0] // 가로축 (행성 중심선)
  const n = Math.abs(s1 - s0)
  const W = {
    rope: { deck: 'spruce_slab', rail: 'spruce_fence', post: 'spruce_fence', lamp: 'lantern', sag: 1.6 },
    stone: { deck: 'stone_brick_slab', rail: 'stone_brick_wall', post: 'stone_brick_wall', lamp: 'lantern', sag: -0.8 }
  }[kind]
  const xz = (s, w) => (dx ? [s, side + w] : [side + w, s])
  const railAxis = dx ? ['east', 'west'] : ['north', 'south']
  const railState = (first, last) => {
    const on = kind === 'stone' ? 'low' : 'true'; const off = kind === 'stone' ? 'none' : 'false'
    const [p, q] = dir > 0 ? railAxis : [railAxis[1], railAxis[0]] // p = 진행 방향
    const props = [`${p}=${last ? off : on}`, `${q}=${first ? off : on}`]
    if (kind === 'stone') props.push(`up=${first || last ? 'true' : 'false'}`)
    return `${W.rail}[${props.join(',')}]`
  }
  const cmds = []; const deck = []
  for (let i = 0; i <= n; i++) {
    const t = n ? i / n : 0
    const s = s0 + dir * i
    // 윗면 높이 (반블록 단위, 잔디 윗면 = top+1)
    const surf = (a.top + 1) * (1 - t) + (b.top + 1) * t - W.sag * 4 * t * (1 - t)
    const half = Math.round(surf * 2)
    const y = Math.floor(half / 2) - (half % 2 === 0 ? 1 : 0)
    const slab = half % 2 === 0 ? `${W.deck}[type=top]` : `${W.deck}[type=bottom]`
    const railY = y + 1
    for (const w of [-1, 0, 1]) {
      const [x, z] = xz(s, w)
      cmds.push(`/setblock ${x} ${y} ${z} minecraft:${slab}`)
      deck.push({ x, y, z, block: slab })
      // 반블록 아래 빈칸이 생기면 다리 밑 받침 (돌다리만 아치 받침)
      if (kind === 'stone' && w === 0 && i % 4 === 2) cmds.push(`/setblock ${x} ${y - 1} ${z} minecraft:stone_brick_stairs[facing=${dx ? (dir > 0 ? 'west' : 'east') : (dir > 0 ? 'north' : 'south')},half=top]`)
    }
    const post = i % 5 === 0
    for (const w of [-2, 2]) {
      const [x, z] = xz(s, w)
      cmds.push(`/setblock ${x} ${y} ${z} minecraft:${slab}`)
      cmds.push(`/setblock ${x} ${railY} ${z} minecraft:${railState(i === 0, i === n)}`)
      if (post) {
        cmds.push(`/setblock ${x} ${railY + 1} ${z} minecraft:${W.post}`)
        cmds.push(`/setblock ${x} ${railY + 2} ${z} minecraft:${W.lamp}[hanging=false]`)
      }
      // 현수교: 난간 아래로 늘어진 밧줄(사슬)
      if (kind === 'rope' && i % 2 === 1) cmds.push(`/setblock ${x} ${y - 1} ${z} minecraft:iron_chain[axis=y]`)
    }
    // 다리 위 통로 비우기: 가장자리 방벽(barrier)·언덕 잔디를 걷어내 생물이 건너다닐 수 있게
    for (const w of [-1, 0, 1]) { const [x, z] = xz(s, w); cmds.push(`/fill ${x} ${y + 1} ${z} ${x} ${y + 3} ${z} minecraft:air`) }
  }
  const ends = [xz(s0, 0), xz(s1, 0)]
  return { cmds, deck, ends, length: n + 1 }
}

// 마인크래프트 yaw: 0=남(+z), 90=서(-x), 180=북, -90=동
function look (from, to) {
  const dx = to[0] - from[0]; const dy = to[1] - from[1]; const dz = to[2] - from[2]
  const r1 = v => Math.round(v * 10) / 10
  return [r1(Math.atan2(-dx, dz) * 180 / Math.PI), r1(-Math.atan2(dy, Math.hypot(dx, dz)) * 180 / Math.PI)]
}

/**
 * 행성 카메라. hero_se: 행성 전체 + 아래로 깎인 둥근 밑면이 노을 하늘 위에 떠 보이도록 멀리·낮게.
 * extra = { rose:[x,y,z], campfire:[x,y,z], ... } 클로즈업 대상 (월드 좌표)
 */
function planetShots (p, extra = {}) {
  const [cx, , cz] = p.center; const R = p.radius
  const focus = [cx + 0.5, p.top - 1, cz + 0.5] // 윗면보다 살짝 아래 → 밑면 실루엣까지 화면 가운데
  const D = 2.35 * R + 10
  const at = (angDeg, dist, h, tgt = focus) => {
    const a = angDeg * Math.PI / 180
    return [tgt[0] + Math.sin(a) * dist, tgt[1] + h, tgt[2] + Math.cos(a) * dist]
  }
  const r1 = v => Math.round(v * 10) / 10
  const mk = (id, label, pos, tgt = focus) => {
    pos = pos.map(r1); const [yaw, pitch] = look(pos, tgt)
    return { id, label, pos, yaw, pitch, target: tgt.map(r1), tp: `/tp @s ${pos.join(' ')} ${yaw} ${pitch}` }
  }
  const list = [
    mk('hero_se', '메인: 남동 45° — 하늘에 떠 있는 작은 행성 전체 (둥근 밑면 실루엣)', at(45, D, D * 0.2)),
    mk('hero_sw', '보조: 남서 45° 행성 전체', at(-45, D, D * 0.2)),
    mk('front_low', '정면 낮은 시선 (가장자리 너머 하늘)', at(8, D * 0.8, 1.5)),
    mk('iso_high', '높은 아이소메트릭 (건축 타임랩스용)', at(45, D * 0.75, D * 0.7)),
    mk('under_glow', '아래에서 올려다본 행성 밑면 (노을 역광)', at(30, D * 0.9, -D * 0.28))
  ]
  // 클로즈업: 행성 중심 → 대상 방향 바깥쪽(가장자리 쪽)에서 안쪽을 바라봄 → 대상 뒤로 집이 보이고 카메라가 벽 속에 들어가지 않는다
  const close = (id, label, t) => {
    const tgt = [t[0] + 0.5, t[1] + 0.4, t[2] + 0.5]
    let ang = Math.atan2(tgt[0] - (cx + 0.5), tgt[2] - (cz + 0.5)) * 180 / Math.PI
    if (Math.hypot(tgt[0] - cx, tgt[2] - cz) < 1) ang = 0
    return mk(id, label, at(ang + 25, 6.5, 2.6, tgt), tgt)
  }
  for (const [k, label] of [['rose', '클로즈업: 유리 덮개 속 장미'], ['campfire', '클로즈업: 마당 모닥불'], ['nest', '클로즈업: 벌집과 꿀벌'], ['flowers', '클로즈업: 꽃밭과 여우']]) {
    if (extra[k]) list.push(close(`${k}_close`, label, extra[k]))
  }
  return list
}

module.exports = { MAIN, SAT, SLOTS, planetLayout, radiusFor, originOn, columns, planPlanet, planRim, planBridge, planetShots, materialAt, look }
