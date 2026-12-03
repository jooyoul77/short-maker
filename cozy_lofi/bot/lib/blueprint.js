// Cozy blueprint schema "cozy-blueprint/v1"
// ------------------------------------------------------------
// 청사진은 "연산(ops) 목록"이다. 좌표는 건물 원점 기준 상대좌표 [x, y, z],
// y=0 은 지면 바로 위 첫 블록 층, +z = 남쪽(정면), +x = 동쪽.
// 뒤에 나온 op 가 같은 칸을 덮어쓴다.
//
//   {"op":"fill",   "from":[x,y,z], "to":[x,y,z], "block":"spruce_planks"}
//   {"op":"walls",  "from":[x,y,z], "to":[x,y,z], "block":"..."}   // 둘레 벽만 (속 빈 사각기둥, 천장·바닥 없음)
//   {"op":"block",  "at":[x,y,z], "block":"..."}
//   {"op":"blocks", "at":[[x,y,z],...], "block":"..."}
//   {"op":"gable_roof", "from":[x,y,z], "to":[x,_,z], "axis":"x"|"z",
//        "block":"dark_oak_stairs", "ridge":"dark_oak_slab", "gable_fill":"spruce_planks", "gable_inset":1}
//   {"op":"clear",  "from":[..], "to":[..]}   // air 로 비움
//
// 블록 문자열은 마인크래프트 문법 그대로: "oak_log[axis=y]", "lantern[hanging=true]".
// 테마 확장(카페·온실 등)은 새 JSON 만 추가하면 되고, 새 모양 연산이 필요하면 OPS 에 함수 하나를 추가한다.
// 컴파일 결과 = [{x,y,z,block,name,props,phase}] — 다중 봇 분할/정렬은 partition()/orderForBuild() 가 담당.

'use strict'

const SCHEMA = 'cozy-blueprint/v1'
const LIMITS = { maxSpan: 32, maxHeight: 24, minY: -1, maxBlocks: 6000 }

// 지지대가 필요한 장식 블록 → 구조 블록을 다 놓은 뒤 2단계에 배치
const ATTACHABLE = /(lantern|torch|door|carpet|potted_|flower_pot|poppy|dandelion|tulip|cornflower|orchid|allium|azure_bluet|oxeye|lily_of_the_valley|azalea|sapling|fern|short_grass|tall_grass|candle|button|lever|sign|banner|bed$|ladder|vine|rail|pressure_plate|campfire|bell|chain$|sea_pickle|flower)/
// 이웃과 자동 연결해야 하는 블록 (setblock 은 연결 상태를 계산해 주지 않음)
const CONNECTABLE = /(glass_pane|_fence$|iron_bars|_wall$)/
const NON_SOLID = /^(air|cave_air|water|lava)$|torch|lantern|carpet|flower|poppy|dandelion|tulip|cornflower|azalea|fern|grass$|sapling|door|sign|button|campfire|potted_|flower_pot|candle|rail|ladder|vine/

function parseBlock (str) {
  const m = /^\s*(?:minecraft:)?([a-z0-9_]+)\s*(?:\[([^\]]*)\])?\s*$/.exec(String(str))
  if (!m) throw new Error(`잘못된 블록 문자열: ${str}`)
  const props = {}
  if (m[2]) {
    for (const kv of m[2].split(',')) {
      if (!kv.trim()) continue
      const [k, v] = kv.split('=').map(s => s.trim())
      if (!k || v === undefined) throw new Error(`잘못된 블록 상태: ${str}`)
      props[k] = v
    }
  }
  return { name: m[1], props }
}

function blockString (name, props) {
  const keys = Object.keys(props || {})
  return keys.length ? `${name}[${keys.map(k => `${k}=${props[k]}`).join(',')}]` : name
}

const v3 = (a, label) => {
  if (!Array.isArray(a) || a.length !== 3 || !a.every(Number.isInteger)) throw new Error(`${label}: [x,y,z] 정수 3개 필요 (받음 ${JSON.stringify(a)})`)
  return a
}

function* box (from, to) {
  const [x0, x1] = [Math.min(from[0], to[0]), Math.max(from[0], to[0])]
  const [y0, y1] = [Math.min(from[1], to[1]), Math.max(from[1], to[1])]
  const [z0, z1] = [Math.min(from[2], to[2]), Math.max(from[2], to[2])]
  for (let y = y0; y <= y1; y++) for (let z = z0; z <= z1; z++) for (let x = x0; x <= x1; x++) yield [x, y, z, x0, x1, z0, z1]
}

const OPS = {
  fill (op, put) { for (const [x, y, z] of box(v3(op.from, 'from'), v3(op.to, 'to'))) put(x, y, z, op.block) },
  clear (op, put) { for (const [x, y, z] of box(v3(op.from, 'from'), v3(op.to, 'to'))) put(x, y, z, 'air') },
  walls (op, put) {
    for (const [x, y, z, x0, x1, z0, z1] of box(v3(op.from, 'from'), v3(op.to, 'to'))) {
      if (x === x0 || x === x1 || z === z0 || z === z1) put(x, y, z, op.block)
    }
  },
  block (op, put) { const [x, y, z] = v3(op.at, 'at'); put(x, y, z, op.block) },
  blocks (op, put) {
    if (!Array.isArray(op.at)) throw new Error('blocks.at 은 좌표 배열이어야 함')
    for (const p of op.at) { const [x, y, z] = v3(p, 'at[]'); put(x, y, z, op.block) }
  },
  // 박공지붕: axis 방향으로 용마루가 뻗는다. from/to 는 처마(오버행 포함) 범위, from[1] = 처마 높이.
  gable_roof (op, put) {
    const from = v3(op.from, 'from'); const to = v3(op.to, 'to')
    const axis = op.axis === 'z' ? 'z' : 'x'
    const stair = parseBlock(op.block || 'dark_oak_stairs').name
    const ridge = op.ridge || 'dark_oak_slab[type=bottom]'
    const inset = Number.isInteger(op.gable_inset) ? op.gable_inset : 1
    const y0 = from[1]
    // along = 용마루 방향, across = 경사 방향
    const [a0, a1] = axis === 'x' ? [Math.min(from[0], to[0]), Math.max(from[0], to[0])] : [Math.min(from[2], to[2]), Math.max(from[2], to[2])]
    const [c0, c1] = axis === 'x' ? [Math.min(from[2], to[2]), Math.max(from[2], to[2])] : [Math.min(from[0], to[0]), Math.max(from[0], to[0])]
    const P = (a, y, c, b) => (axis === 'x' ? put(a, y, c, b) : put(c, y, a, b))
    // 계단 facing = 높은 쪽(용마루 쪽) 방향
    const faceLow = axis === 'x' ? 'south' : 'east' // c0 쪽 처마 → 높은 면이 +c
    const faceHigh = axis === 'x' ? 'north' : 'west'
    for (let i = 0; ; i++) {
      const cl = c0 + i; const cr = c1 - i; const y = y0 + i
      if (cl > cr) break
      for (let a = a0; a <= a1; a++) {
        if (cl === cr) P(a, y, cl, ridge)
        else { P(a, y, cl, `${stair}[facing=${faceLow},half=bottom]`); P(a, y, cr, `${stair}[facing=${faceHigh},half=bottom]`) }
      }
      if (op.gable_fill) {
        for (const a of [a0 + inset, a1 - inset]) for (let c = cl + 1; c <= cr - 1; c++) P(a, y, c, op.gable_fill)
      }
      if (cl === cr) break
    }
  }
}

/**
 * 청사진 검증 + 컴파일.
 * @param {object} bp 청사진 JSON
 * @param {object} [opt] { mcData, fallbackBlock, strict }
 * @returns {{ blocks: Array, warnings: string[], bounds: object }}
 */
function compile (bp, opt = {}) {
  const warnings = []
  if (!bp || typeof bp !== 'object') throw new Error('청사진이 객체가 아님')
  if (bp.schema && bp.schema !== SCHEMA) warnings.push(`schema ${bp.schema} ≠ ${SCHEMA} (그래도 시도)`)
  if (!Array.isArray(bp.ops) || !bp.ops.length) throw new Error('ops 배열이 비어 있음')

  const grid = new Map()
  const known = opt.mcData ? opt.mcData.blocksByName : null
  const fallback = opt.fallbackBlock || 'spruce_planks'
  const put = (x, y, z, blockStr) => {
    let { name, props } = parseBlock(blockStr)
    if (known && name !== 'air' && !known[name]) {
      if (opt.strict) throw new Error(`알 수 없는 블록: ${name}`)
      warnings.push(`알 수 없는 블록 ${name} → ${fallback}`)
      ;({ name, props } = parseBlock(fallback))
    }
    if (known && name !== 'air') {
      // 존재하지 않는 상태 키는 버린다 (LLM 이 지어낸 상태 방지)
      const states = new Set((known[name].states || []).map(s => s.name))
      for (const k of Object.keys(props)) if (!states.has(k)) { warnings.push(`${name} 에 없는 상태 ${k} 제거`); delete props[k] }
    }
    grid.set(`${x},${y},${z}`, { x, y, z, name, props })
  }

  bp.ops.forEach((op, i) => {
    const fn = OPS[op && op.op]
    if (!fn) { warnings.push(`ops[${i}] 알 수 없는 연산 ${op && op.op} → 건너뜀`); return }
    try { fn(op, put) } catch (e) { if (opt.strict) throw new Error(`ops[${i}] ${e.message}`); warnings.push(`ops[${i}] ${e.message} → 건너뜀`) }
  })

  autoConnect(grid)

  const blocks = [...grid.values()].filter(b => b.name !== 'air' || bp.keep_air)
  if (!blocks.length) throw new Error('컴파일 결과 블록이 0개')
  if (blocks.length > LIMITS.maxBlocks) throw new Error(`블록 수 초과 ${blocks.length} > ${LIMITS.maxBlocks}`)
  const bounds = boundsOf(blocks)
  if (bounds.size[0] > LIMITS.maxSpan || bounds.size[2] > LIMITS.maxSpan) throw new Error(`가로 크기 초과 ${bounds.size}`)
  if (bounds.max[1] > LIMITS.maxHeight || bounds.min[1] < LIMITS.minY) throw new Error(`높이 범위 초과 y=${bounds.min[1]}..${bounds.max[1]}`)

  for (const b of blocks) {
    b.block = blockString(b.name, b.props)
    b.phase = ATTACHABLE.test(b.name) ? 2 : 1
  }
  return { blocks, warnings, bounds }
}

// 유리판·울타리: 이웃이 단단한 블록/같은 계열이면 north/east/south/west=true
function autoConnect (grid) {
  const dirs = { north: [0, -1], south: [0, 1], east: [1, 0], west: [-1, 0] }
  for (const b of grid.values()) {
    if (!CONNECTABLE.test(b.name)) continue
    for (const [d, [dx, dz]] of Object.entries(dirs)) {
      if (b.props[d] !== undefined) continue
      const n = grid.get(`${b.x + dx},${b.y},${b.z + dz}`)
      const connect = !!n && (CONNECTABLE.test(n.name) || !NON_SOLID.test(n.name)) && !/stairs|slab/.test(n.name)
      b.props[d] = String(connect)
    }
  }
}

function boundsOf (blocks) {
  const min = [Infinity, Infinity, Infinity]; const max = [-Infinity, -Infinity, -Infinity]
  for (const b of blocks) {
    ;[b.x, b.y, b.z].forEach((v, i) => { min[i] = Math.min(min[i], v); max[i] = Math.max(max[i], v) })
  }
  return { min, max, size: max.map((v, i) => v - min[i] + 1) }
}

/** 건축 순서: 1단계(구조) 아래층부터 뱀 모양 → 2단계(장식) 아래층부터. */
function orderForBuild (blocks) {
  const snake = (a, b) => {
    if (a.y !== b.y) return a.y - b.y
    if (a.z !== b.z) return a.z - b.z
    return (a.z % 2 === 0 ? 1 : -1) * (a.x - b.x)
  }
  return [...blocks].sort((a, b) => (a.phase - b.phase) || snake(a, b))
}

/**
 * 다중 봇 협동 건축용 분할. 같은 "층(phase,y)" 안에서 x 줄무늬로 나눈다.
 * 반환: [{phase,y, parts:[[...봇0], [...봇1], ...]}] — 봇들은 층마다 서로를 기다린다(배리어).
 */
function partition (blocks, nBots) {
  const ordered = orderForBuild(blocks)
  const layers = []
  for (const b of ordered) {
    const last = layers[layers.length - 1]
    if (!last || last.phase !== b.phase || last.y !== b.y) layers.push({ phase: b.phase, y: b.y, blocks: [b] })
    else last.blocks.push(b)
  }
  return layers.map(L => {
    const xs = L.blocks.map(b => b.x); const x0 = Math.min(...xs); const span = Math.max(...xs) - x0 + 1
    const parts = Array.from({ length: nBots }, () => [])
    for (const b of L.blocks) parts[Math.min(nBots - 1, Math.floor((b.x - x0) * nBots / span))].push(b)
    return { phase: L.phase, y: L.y, parts }
  })
}

module.exports = { SCHEMA, LIMITS, OPS, compile, parseBlock, blockString, orderForBuild, partition, boundsOf }
