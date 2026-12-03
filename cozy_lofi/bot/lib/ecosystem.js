// 어린왕자 오마주 생태계 — 화별로 완공 후 마당에 놓는 것들 (서버 없이 계산되는 순수 함수 → selftest 로 검증)
//
//   cabin      (1화) 유리 덮개 속 붉은 장미 한 송이 + 참나무 + 꽃·풀 + 작은 연못 (모닥불은 청사진의 마당 모닥불)
//   cafe       (2화) 자작나무 + 벌집(bee_nest) + 꿀벌 4마리 + 고양이 1마리
//   greenhouse (3화) 꽃밭 + 벌집 + 꿀벌 3마리 추가 + 여우 1마리
//
// planEcosystem({ kind, box, groundY, front, seed, site, isFree, campfire }) → { cmds, items, focus }
//   생물은 모두 PersistenceRequired:1b + 태그 eco_<site> → 다시 실행하면 먼저 /kill 후 다시 소환 (중복 없음)
'use strict'

const { boxDist, KEEP_OUT } = require('./surroundings')

const KINDS = ['cabin', 'cafe', 'greenhouse']

function kindFor (bp) {
  const s = `${bp.theme || ''} ${bp.name || ''}`.toLowerCase()
  if (/green|온실|garden|텃밭/.test(s)) return 'greenhouse'
  if (/cafe|카페|coffee|tea/.test(s)) return 'cafe'
  if (/cabin|오두막|\bhouse|cottage/.test(s)) return 'cabin'
  return null
}

function rng (seed) {
  let s = 0
  for (const ch of String(seed)) s = (s * 31 + ch.charCodeAt(0)) >>> 0
  s = s || 1
  return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296 }
}

const DIRS = { south: [0, 1], north: [0, -1], east: [1, 0], west: [-1, 0] }

function planEcosystem ({ kind, box, groundY, front = 'south', seed = 'eco', site = 'site', isFree = () => true, campfire = null, maxR = 12 }) {
  if (!KINDS.includes(kind)) throw new Error(`알 수 없는 생태계 ${kind} (가능: ${KINDS.join(', ')})`)
  const R = rng(`${seed}:${kind}`)
  const y0 = groundY + 1
  const tag = `eco_${String(site).replace(/[^a-zA-Z0-9_]/g, '_')}`
  const nbt = `{PersistenceRequired:1b,Tags:["cozy_eco","${tag}"]}`
  const [fx, fz] = DIRS[front] || DIRS.south
  const [sx, sz] = [-fz, fx]
  const center = [(box.min[0] + box.max[0]) / 2, (box.min[2] + box.max[2]) / 2]
  const frontEdge = fz ? (fz > 0 ? box.max[2] : box.min[2]) : (fx > 0 ? box.max[0] : box.min[0])
  const used = new Set(); const key = (x, z) => `${x},${z}`
  const cmds = [`/kill @e[tag=${tag}]`]; const items = []; const focus = {}
  const sb = (x, y, z, b) => `/setblock ${x} ${y} ${z} minecraft:${b}`

  // 중심 칸 + 반경 r 이 모두 비어 있는 자리 찾기. pref = 선호 지점, 가까운 순
  const free = (x, z) => boxDist(box, x, z) > KEEP_OUT && !used.has(key(x, z)) && isFree(x, z)
  function spot (pref, r = 1, minD = KEEP_OUT + 1, maxD = maxR) {
    const cand = []
    for (let x = Math.round(pref[0]) - 10; x <= Math.round(pref[0]) + 10; x++) {
      for (let z = Math.round(pref[1]) - 10; z <= Math.round(pref[1]) + 10; z++) {
        const d = boxDist(box, x, z)
        if (d < minD + r || d > maxD) continue
        cand.push([Math.hypot(x - pref[0], z - pref[1]) + R() * 0.3, x, z])
      }
    }
    cand.sort((a, b) => a[0] - b[0])
    for (const [, x, z] of cand) {
      let ok = true
      for (let dx = -r; dx <= r && ok; dx++) for (let dz = -r; dz <= r && ok; dz++) if (!free(x + dx, z + dz)) ok = false
      if (ok) {
        for (let dx = -r; dx <= r; dx++) for (let dz = -r; dz <= r; dz++) used.add(key(x + dx, z + dz))
        return [x, z]
      }
    }
    return null
  }
  // 나무 자리: 작은 위성 행성에서는 마당이 좁으니 간격을 조금씩 줄여 가며 다시 찾는다 (벌집이 빠지지 않게)
  function treeSpot (pref) {
    for (const [r, minD] of [[2, 5], [1, 4], [1, KEEP_OUT + 1]]) { const s = spot(pref, r, minD); if (s) return s }
    return null
  }
  // 정면 기준 (along = 정면 바깥 거리, lat = 옆 방향) → 월드 x,z
  const rel = (along, lat) => (fz ? [center[0] + sx * lat, frontEdge + fz * along] : [frontEdge + fx * along, center[1] + sz * lat])

  function tree (kind2, at, h = 5) {
    const [x, z] = at
    const log = `${kind2}_log[axis=y]`; const leaves = `${kind2}_leaves[persistent=true]`; const top = y0 + h - 1
    const f = (a, b, blk, rep) => `/fill ${a.join(' ')} ${b.join(' ')} minecraft:${blk}${rep ? ' replace minecraft:air' : ''}`
    cmds.push(
      f([x, y0, z], [x, top, z], log),
      f([x - 2, top - 2, z - 1], [x + 2, top - 1, z + 1], leaves, true),
      f([x - 1, top - 2, z - 2], [x + 1, top - 1, z + 2], leaves, true),
      f([x - 1, top, z - 1], [x + 1, top, z + 1], leaves, true),
      f([x - 1, top + 1, z], [x + 1, top + 1, z], leaves, true),
      f([x, top + 1, z - 1], [x, top + 1, z + 1], leaves, true)
    )
    items.push({ kind: `tree_${kind2}`, x, z })
    return { x, z, top }
  }

  function flowers (at, n, list, spread = 2) {
    let c = 0
    for (let i = 0; i < n * 3 && c < n; i++) {
      const x = at[0] + Math.round((R() * 2 - 1) * spread); const z = at[1] + Math.round((R() * 2 - 1) * spread)
      if (!free(x, z)) continue
      used.add(key(x, z))
      const p = list[Math.floor(R() * list.length)]
      cmds.push(sb(x, y0, z, p)); items.push({ kind: p, x, z }); c++
    }
  }

  // 벌집: 나무 줄기 옆면(정면 쪽)에 붙이고, 그 앞에 꿀벌 소환
  function beeNest (t, bees) {
    const [x, z] = [t.x + fx, t.z + fz]
    const y = t.top - 3
    const facing = front
    cmds.push(sb(x, y, z, `bee_nest[facing=${facing},honey_level=3]`))
    items.push({ kind: 'bee_nest', x, z })
    for (let i = 0; i < bees; i++) {
      cmds.push(`/summon minecraft:bee ${x + fx * 1.5 + (i % 2) * 0.6} ${y + 0.5 + (i % 3) * 0.4} ${z + fz * 1.5 + (i >> 1) * 0.6} ${nbt}`)
      items.push({ kind: 'bee', x, z })
    }
    return [x, y, z]
  }

  const meadow = ['short_grass', 'short_grass', 'fern', 'poppy', 'dandelion', 'oxeye_daisy', 'cornflower']
  const side = R() < 0.5 ? 1 : -1

  if (kind === 'cabin') {
    // 어린왕자의 장미: 유리 덮개(유리 4면 + 지붕 유리) 안의 양귀비 한 송이 — 현관 앞 옆쪽, 모닥불 반대편
    const s = spot(rel(3, side * 6), 1)
    if (s) {
      const [x, z] = s
      cmds.push(sb(x, groundY, z, 'grass_block'), sb(x, y0, z, 'poppy'))
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) cmds.push(sb(x + dx, y0, z + dz, 'glass'))
      cmds.push(sb(x, y0 + 1, z, 'glass'))
      // 덮개 둘레 작은 울타리 기둥 4개 + 은은한 랜턴 하나
      for (const [dx, dz] of [[1, 1], [-1, -1]]) cmds.push(sb(x + dx, y0, z + dz, 'spruce_fence'))
      cmds.push(sb(x + 1, y0 + 1, z + 1, 'lantern[hanging=false]'))
      items.push({ kind: 'rose', x, z })
      focus.rose = [x, y0, z]
    }
    // 참나무 한 그루 (장미 쪽 뒤편)
    const t = treeSpot(rel(-4, side * 9))
    if (t) tree('oak', t, 5)
    // 작은 연못 (반대쪽 마당): 3x3 물 + 수련잎 + 사탕수수 한 줄
    const p = spot(rel(5, -side * 8), 2)
    if (p) {
      const [x, z] = p
      cmds.push(`/fill ${x - 1} ${groundY} ${z - 1} ${x + 1} ${groundY} ${z + 1} minecraft:water`)
      cmds.push(sb(x, y0, z, 'lily_pad'))
      cmds.push(`/fill ${x + 2} ${y0} ${z - 1} ${x + 2} ${y0 + 1} ${z - 1} minecraft:sugar_cane`)
      items.push({ kind: 'pond', x, z })
      focus.pond = [x, y0, z]
    }
    flowers(rel(2, side * 5), 10, meadow, 3)
    flowers(rel(6, -side * 3), 8, meadow, 3)
    if (campfire) focus.campfire = campfire
  }

  if (kind === 'cafe') {
    const t1 = treeSpot(rel(2, side * 8))
    const t2 = treeSpot(rel(-3, -side * 8))
    const birch = [t1, t2].filter(Boolean).map((t, i) => tree('birch', t, 6 + i))
    if (birch[0]) focus.nest = beeNest(birch[0], 4)
    // 꿀벌이 오갈 꽃 + 카페 앞 고양이
    flowers(rel(3, side * 5), 12, ['dandelion', 'poppy', 'oxeye_daisy', 'cornflower', 'azure_bluet', 'short_grass'], 3)
    const c = spot(rel(2, -side * 3), 0)
    if (c) { cmds.push(`/summon minecraft:cat ${c[0] + 0.5} ${y0} ${c[1] + 0.5} ${nbt}`); items.push({ kind: 'cat', x: c[0], z: c[1] }); focus.cat = [c[0], y0, c[1]] }
    if (campfire) focus.campfire = campfire
  }

  if (kind === 'greenhouse') {
    // 꽃밭 3군데 (색 덩어리) + 벌집 단 참나무 + 꿀벌 3마리 추가 + 여우
    const beds = [['allium', 'pink_tulip'], ['cornflower', 'azure_bluet', 'oxeye_daisy'], ['orange_tulip', 'red_tulip', 'dandelion']]
    const bedAt = [rel(3, side * 6), rel(4, -side * 6), rel(-2, side * 9)]
    let first = null
    for (let i = 0; i < beds.length; i++) {
      const b = spot(bedAt[i], 1)
      if (!b) continue
      first = first || b
      for (let dx = -1; dx <= 1; dx++) for (let dz = -1; dz <= 1; dz++) cmds.push(sb(b[0] + dx, y0, b[1] + dz, beds[i][(dx + dz + 3) % beds[i].length]))
      items.push({ kind: 'flower_bed', x: b[0], z: b[1] })
    }
    if (first) focus.flowers = [first[0], y0, first[1]]
    const t = treeSpot(rel(-4, -side * 9))
    if (t) focus.nest = beeNest(tree('oak', t, 5), 3)
    const f = spot(rel(5, 0), 0)
    if (f) { cmds.push(`/summon minecraft:fox ${f[0] + 0.5} ${y0} ${f[1] + 0.5} ${nbt}`); items.push({ kind: 'fox', x: f[0], z: f[1] }); focus.fox = [f[0], y0, f[1]] }
    flowers(rel(6, side * 2), 10, ['short_grass', 'fern', 'lily_of_the_valley', 'oxeye_daisy'], 3)
    if (campfire) focus.campfire = campfire
  }
  return { kind, tag, cmds, items, focus }
}

module.exports = { planEcosystem, kindFor, KINDS }
