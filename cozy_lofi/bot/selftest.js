#!/usr/bin/env node
// 오프라인 셀프테스트 (서버·LLM 불필요): node selftest.js
'use strict'
const assert = require('assert')
const fs = require('fs')
const path = require('path')
const { compile, orderForBuild, partition, parseBlock } = require('./lib/blueprint')
const camera = require('./lib/camera')
const mcData = require('minecraft-data')('1.21.11')

let n = 0
const ok = (name, fn) => { fn(); n++; console.log(`  ✓ ${name}`) }

ok('parseBlock 상태 파싱', () => {
  const b = parseBlock('minecraft:oak_log[axis=y]')
  assert.deepStrictEqual(b, { name: 'oak_log', props: { axis: 'y' } })
})

for (const f of fs.readdirSync(path.join(__dirname, 'blueprints')).filter(f => f.endsWith('.json'))) {
  ok(`청사진 ${f} strict 컴파일`, () => {
    const bp = JSON.parse(fs.readFileSync(path.join(__dirname, 'blueprints', f), 'utf8'))
    const r = compile(bp, { mcData, strict: true })
    assert.strictEqual(r.warnings.length, 0, r.warnings.join('; '))
    assert.ok(r.blocks.length > 80)
  })
}

ok('cozy_cabin 구조 검사 (문 2칸·박공 용마루·굴뚝 모닥불)', () => {
  const r = compile(require('./blueprints/cozy_cabin.json'), { mcData, strict: true })
  const at = (x, y, z) => r.blocks.find(b => b.x === x && b.y === y && b.z === z)
  assert.match(at(4, 1, 6).block, /half=lower/)
  assert.match(at(4, 2, 6).block, /half=upper/)
  assert.strictEqual(at(4, 9, 3).name, 'dark_oak_slab')
  assert.match(at(4, 5, -1).block, /facing=south/)
  assert.match(at(4, 5, 7).block, /facing=north/)
  assert.strictEqual(at(6, 10, 1).name, 'campfire')
  assert.strictEqual(at(2, 2, 0).props.east, 'true') // 유리판 자동 연결
})

ok('건축 순서: 구조(1단계) 아래층부터 → 장식(2단계)', () => {
  const r = compile(require('./blueprints/cozy_cabin.json'), { mcData })
  const o = orderForBuild(r.blocks)
  const firstDecor = o.findIndex(b => b.phase === 2)
  assert.ok(o.slice(0, firstDecor).every((b, i, a) => i === 0 || a[i - 1].y <= b.y))
  assert.ok(o.slice(firstDecor).every(b => b.phase === 2))
})

ok('다중 봇 분할: 모든 블록이 정확히 한 번씩', () => {
  const r = compile(require('./blueprints/cozy_cabin.json'), { mcData })
  const parts = partition(r.blocks, 3)
  const total = parts.reduce((s, L) => s + L.parts.reduce((t, p) => t + p.length, 0), 0)
  assert.strictEqual(total, r.blocks.length)
})

ok('LLM 이 지어낸 블록·상태 → 대체 + 경고', () => {
  const r = compile({ ops: [{ op: 'fill', from: [0, 0, 0], to: [1, 0, 1], block: 'magic_wood[glow=true]' }, { op: 'block', at: [0, 1, 0], block: 'oak_log[axis=y,shiny=1]' }] }, { mcData })
  assert.ok(r.blocks.every(b => mcData.blocksByName[b.name]))
  assert.ok(r.warnings.some(w => w.includes('magic_wood')) && r.warnings.some(w => w.includes('shiny')))
})

ok('카메라: 남동 45° 샷이 건물 중심을 바라봄', () => {
  const s = camera.shots({ min: [0, 0, 0], max: [10, 10, 10] }, null, 'south')[0]
  assert.strictEqual(s.yaw, 135)
  assert.ok(s.pitch > 10 && s.pitch < 40)
  assert.ok(s.pos[0] > 5.5 && s.pos[2] > 5.5)
})

const { planSurroundings, touchedColumns, boxDist, KEEP_OUT, RING } = require('./lib/surroundings')
const { MOODS, moodCommands } = require('./lib/mood')
const site = { min: [-5, -60, -25], max: [5, -49, -9] } // 실제 cozy_cabin 부지
const neighbor = { min: [30, -60, -25], max: [40, -49, -9] }
const shots = camera.shots(site, null, 'south')
const plan = planSurroundings({ box: site, groundY: -60, front: 'south', seed: 'cozy_cabin', camera: shots, avoid: [neighbor] })

ok('조경: 건물+2칸·이웃 부지를 한 칸도 건드리지 않음', () => {
  for (const c of plan.cmds) {
    for (const [x, z] of touchedColumns(c)) {
      assert.ok(boxDist(site, x, z) > KEEP_OUT, `건물 침범: ${c}`)
      assert.ok(boxDist(neighbor, x, z) > KEEP_OUT, `이웃 침범: ${c}`)
      assert.ok(boxDist(site, x, z) <= RING.max + 2, `반경 밖: ${c}`)
    }
  }
})

ok('조경: 나무·꽃·풀·오솔길·가로등·연못이 모두 들어감', () => {
  const kinds = new Set(plan.items.map(i => i.kind))
  for (const k of ['tree_oak', 'tree_birch', 'short_grass', 'fern', 'poppy', 'dandelion', 'lily_of_the_valley', 'path', 'lamp', 'pond']) assert.ok(kinds.has(k), `${k} 없음`)
  assert.ok(plan.items.filter(i => i.kind.startsWith('tree')).length >= 8)
  for (const t of plan.items.filter(i => i.kind.startsWith('tree'))) assert.ok(boxDist(site, t.x, t.z) >= RING.treeMin)
  const all = plan.cmds.join('\n')
  for (const b of ['mossy_cobblestone', 'gravel', 'oak_fence', 'lantern', 'water', 'lily_pad', 'sugar_cane', 'oak_leaves[persistent=true]']) assert.ok(all.includes(b), `${b} 없음`)
})

ok('조경: 모든 블록 이름이 1.21.11 에 존재 · 같은 시드는 같은 결과', () => {
  for (const c of plan.cmds) {
    const id = c.split(' ')[c.startsWith('/setblock') ? 4 : 7]
    assert.ok(mcData.blocksByName[parseBlock(id.replace('minecraft:', '')).name], `없는 블록: ${c}`)
  }
  const again = planSurroundings({ box: site, groundY: -60, front: 'south', seed: 'cozy_cabin', camera: shots, avoid: [neighbor] })
  assert.deepStrictEqual(again.cmds, plan.cmds)
})

ok('조경: 메인 카메라(hero_se) 시선 통로에 나무 없음', () => {
  const c = [(site.min[0] + site.max[0]) / 2, (site.min[2] + site.max[2]) / 2]
  const cam = shots.find(s => s.id === 'hero_se').pos
  for (const t of plan.items.filter(i => i.kind.startsWith('tree'))) {
    // 점-선분 거리
    const vx = cam[0] - c[0]; const vz = cam[2] - c[1]
    const k = Math.max(0, Math.min(1, ((t.x + 0.5 - c[0]) * vx + (t.z + 0.5 - c[1]) * vz) / (vx * vx + vz * vz)))
    assert.ok(Math.hypot(t.x + 0.5 - c[0] - k * vx, t.z + 0.5 - c[1] - k * vz) >= 5, `시선 가림 나무 ${t.x},${t.z}`)
  }
})

ok('조경: 막힌 칸(isFree=false)에는 아무것도 놓지 않음', () => {
  const p = planSurroundings({ box: site, groundY: -60, seed: 'x', isFree: (x) => x < 0 })
  for (const i of p.items) assert.ok(i.x < 0, `${i.kind}@${i.x}`)
})

ok('무드: sunset_cozy 12500 · night_lantern 14000 · rainy_lofi 13000+비, 시간 정지', () => {
  assert.deepStrictEqual(Object.keys(MOODS), ['sunset_cozy', 'night_lantern', 'rainy_lofi', 'stargaze_attic', 'indoor_rain_night'])
  const s = moodCommands('sunset_cozy'); const nl = moodCommands('night_lantern'); const r = moodCommands('rainy_lofi')
  assert.ok(s.includes('/time set 12500') && s.includes('/weather clear 1000000') && s.includes('/gamerule advance_time false'))
  assert.ok(nl.includes('/time set 14000'))
  assert.ok(r.includes('/time set 13000') && r.includes('/weather rain 1000000') && r.includes('/gamerule advance_weather false'))
  assert.ok(moodCommands('sunset_cozy', { modern: false }).includes('/gamerule doDaylightCycle false'))
  assert.ok(moodCommands('rainy_lofi', { time: 18000 }).includes('/time set 18000'))
  assert.throws(() => moodCommands('sunny'))
})

// ---------- 어린왕자 작은 행성 (lib/planet.js) · 생태계 (lib/ecosystem.js) · 완공 후 카메라 ----------
const planet = require('./lib/planet')
const { planEcosystem, kindFor } = require('./lib/ecosystem')

// 명령 → 블록 id ("/setblock x y z id" · "/fill x y z x y z id [replace ...]")
const blockOf = c => c.split(' ')[c.startsWith('/setblock') ? 4 : 7].replace('minecraft:', '')
function assertValidBlock (id, c) {
  const { name, props } = parseBlock(id)
  const def = mcData.blocksByName[name]
  assert.ok(def, `없는 블록: ${c}`)
  for (const [k, v] of Object.entries(props)) {
    const st = (def.states || []).find(s => s.name === k)
    assert.ok(st, `${name} 에 없는 상태 ${k}: ${c}`)
    if (st.type === 'enum') assert.ok(st.values.includes(v), `${name}[${k}=${v}] 값 없음: ${c}`)
    if (st.type === 'bool') assert.ok(['true', 'false'].includes(v), `${name}[${k}=${v}]: ${c}`)
  }
}
const assertCmds = cmds => {
  for (const c of cmds) {
    if (!/^\/(setblock|fill) /.test(c)) continue
    const p = c.split(' ')
    assert.ok(p.slice(1, c.startsWith('/setblock') ? 4 : 7).every(v => Number.isInteger(Number(v))), `좌표 오류: ${c}`)
    assertValidBlock(blockOf(c), c)
  }
}

const cabinC = compile(require('./blueprints/cozy_cabin.json'), { mcData })
const P0 = planet.planetLayout(0, [], planet.radiusFor(cabinC.bounds))
const cabinOrigin = planet.originOn(P0, cabinC.bounds)
const cabinBox = { min: cabinC.bounds.min.map((v, i) => v + cabinOrigin[i]), max: cabinC.bounds.max.map((v, i) => v + cabinOrigin[i]) }
const P0plan = planet.planPlanet(P0, { keepFlat: [cabinBox] })

ok('행성: 본 행성 B-612 = (0,120,0) 반경 22~26, 윗면 잔디 y=120 · 밑면 y≥112', () => {
  assert.deepStrictEqual(P0.center, [0, 120, 0])
  assert.ok(P0.radius >= 22 && P0.radius <= 26, `반경 ${P0.radius}`)
  assert.strictEqual(P0plan.maxY <= 121, true)
  assert.ok(P0plan.minY >= 112, `밑면 ${P0plan.minY}`)
  const c = P0plan.columns.get('0,0')
  assert.strictEqual(c.top, 120)
  assert.strictEqual(planet.materialAt(0), 'grass_block')
  assert.deepStrictEqual([1, 2, 3, 5, 6, 8].map(planet.materialAt), ['dirt', 'dirt', 'stone', 'stone', 'deepslate', 'deepslate'])
})

ok('행성: 둥근 입체 — 원 면적 ≈ πR², 가운데가 가장 깊고 가장자리는 얇음, 모든 기둥 반경 안', () => {
  const R = P0.radius; const cols = [...P0plan.columns.values()]
  const area = Math.PI * R * R
  assert.ok(Math.abs(cols.length - area) / area < 0.08, `기둥 ${cols.length} vs πR² ${area.toFixed(0)}`)
  for (const c of cols) assert.ok(Math.hypot(c.x, c.z) <= R + 0.35 && c.bottom < c.top)
  const thick = c => c.top - c.bottom
  const center = thick(P0plan.columns.get('0,0')); const edge = thick(P0plan.columns.get(`${R},0`))
  assert.ok(center >= 7 && edge <= 2, `두께 중심 ${center} 가장자리 ${edge}`)
  // 완만한 굴곡: 언덕(+1)은 있지만 건물 자리(+2칸)는 평평
  assert.ok(cols.some(c => c.top === 121), '굴곡 없음')
  for (const c of cols) {
    if (c.x >= cabinBox.min[0] - 2 && c.x <= cabinBox.max[0] + 2 && c.z >= cabinBox.min[2] - 2 && c.z <= cabinBox.max[2] + 2) assert.strictEqual(c.top, 120, `건물 자리 굴곡 ${c.x},${c.z}`)
  }
})

ok('행성: 명령이 모두 유효한 1.21.11 블록 · /fill 압축(명령 < 1500) · 블록 수 일치 · 같은 행성은 같은 모양', () => {
  assertCmds(P0plan.cmds)
  assert.ok(P0plan.cmds.length < 1500, `명령 ${P0plan.cmds.length}`)
  const vol = [...P0plan.columns.values()].reduce((m, c) => m + c.top - c.bottom + 1, 0)
  assert.strictEqual(P0plan.blocks, vol)
  // fill 한 번의 블록 수 제한(32768) 안
  for (const c of P0plan.cmds.filter(c => c.startsWith('/fill'))) { const p = c.split(' ').map(Number); assert.ok(Math.abs(p[6] - p[3]) + 1 <= 64) }
  assert.deepStrictEqual(planet.planPlanet(P0, { keepFlat: [cabinBox] }).cmds, P0plan.cmds)
  // 아래층부터 쌓기
  const ys = P0plan.cmds.map(c => Number(c.split(' ')[2]))
  assert.ok(ys.every((y, i) => i === 0 || ys[i - 1] <= y))
})

ok('행성: 오두막이 행성 한가운데 잔디 위(y=121)에, 가장자리까지 여유 ≥ 5칸', () => {
  assert.strictEqual(cabinOrigin[1], 121)
  for (const x of [cabinBox.min[0], cabinBox.max[0]]) for (const z of [cabinBox.min[2], cabinBox.max[2]]) assert.ok(P0.radius - Math.hypot(x, z) >= 5, `모서리 ${x},${z}`)
})

ok('행성: 가장자리 방벽(barrier)은 테두리에만, 다리 자리는 비움', () => {
  const rim = planet.planRim(P0, P0plan.columns, [[P0.radius - 3, 0]])
  assert.ok(rim.length > 2 * Math.PI * P0.radius * 0.8)
  for (const c of rim) {
    assert.match(c, /minecraft:barrier replace minecraft:air$/)
    const [x, , z] = c.split(' ').slice(1, 4).map(Number)
    assert.ok(Math.hypot(x, z) > P0.radius - 2.5, `안쪽 방벽 ${c}`)
    assert.ok(!(Math.abs(x - (P0.radius - 3)) <= 2 && Math.abs(z) <= 2) || Math.hypot(x, z) < P0.radius - 3, `다리 자리 방벽 ${c}`)
  }
})

ok('위성: 2·3화 = 동쪽 현수교 · 서쪽 돌다리 위성, 10부작 행성 군집이 서로 겹치지 않음', () => {
  const ps = [P0]
  for (let k = 1; k <= 9; k++) ps.push(planet.planetLayout(k, ps))
  assert.strictEqual(ps[1].dir, 'east'); assert.strictEqual(ps[1].bridge, 'rope'); assert.ok(ps[1].center[0] > P0.radius)
  assert.strictEqual(ps[2].dir, 'west'); assert.strictEqual(ps[2].bridge, 'stone'); assert.ok(ps[2].center[0] < -P0.radius)
  for (let i = 0; i < ps.length; i++) {
    for (let j = i + 1; j < ps.length; j++) {
      const d = Math.hypot(ps[i].center[0] - ps[j].center[0], ps[i].center[2] - ps[j].center[2])
      assert.ok(d >= ps[i].radius + ps[j].radius + 8, `행성 ${i}·${j} 겹침 (${d.toFixed(1)})`)
    }
  }
  // 큰 건물이면 위성도 커진다
  assert.ok(planet.planetLayout(1, [P0], 20).radius === 20)
})

ok('다리: 현수교는 가운데가 처지고 돌다리는 솟음 · 양 끝이 두 행성 땅 위 · 유효 블록', () => {
  const p1 = planet.planetLayout(1, [P0]); const p2 = planet.planetLayout(2, [P0])
  for (const [b, kind] of [[p1, 'rope'], [p2, 'stone']]) {
    const br = planet.planBridge(P0, b, kind)
    assertCmds(br.cmds)
    const mid = br.deck.filter(d => d.z === 0 || d.x === 0)
    const ys = mid.map(d => d.y + (d.block.includes('type=top') ? 0.5 : 0))
    const lo = Math.min(...ys); const hi = Math.max(...ys)
    const endY = (P0.top + b.top) / 2 + 0.5
    if (kind === 'rope') assert.ok(lo < endY - 0.6, `현수교 처짐 ${lo} vs ${endY}`)
    else assert.ok(hi > endY + 0.2, `돌다리 솟음 ${hi} vs ${endY}`)
    // 이웃 칸 높이차 ≤ 반 칸 (걸어서 건널 수 있음)
    const line = br.deck.filter(d => (b.dir === 'east' || b.dir === 'west') ? d.z === 0 : d.x === 0).sort((a, c) => a.x - c.x)
    for (let i = 1; i < line.length; i++) {
      const h = d => d.y + (d.block.includes('type=top') ? 0.5 : 0)
      assert.ok(Math.abs(h(line[i]) - h(line[i - 1])) <= 0.5, `다리 계단 ${line[i].x}`)
    }
    for (const [i, p] of [[0, P0], [1, b]]) assert.ok(Math.hypot(br.ends[i][0] - p.center[0], br.ends[i][1] - p.center[2]) <= p.radius - 2, '다리 끝이 땅 밖')
    assert.ok(br.cmds.join('\n').includes(kind === 'rope' ? 'spruce_slab' : 'stone_brick_slab'))
  }
  assert.throws(() => planet.planBridge(P0, { ...p1, center: [40, 120, 40] }))
})

// 행성 위 생태계: 지면 = 평평한 잔디 기둥만 (가장자리·언덕·건물 제외) — build_bot 의 freeColumn 과 같은 규칙
const freeOn = (cols, p) => (x, z) => { const c = cols.get(`${x},${z}`); return !!c && c.top === p.top && Math.hypot(x - p.center[0], z - p.center[2]) < p.radius - 1.5 }
const fires = cabinC.blocks.filter(b => b.name === 'campfire').sort((a, b) => a.y - b.y)
const cabinFire = [cabinOrigin[0] + fires[0].x, cabinOrigin[1] + fires[0].y, cabinOrigin[2] + fires[0].z]
const ecoCabin = planEcosystem({ kind: 'cabin', box: cabinBox, groundY: 120, front: 'south', seed: 'cozy_cabin', site: 'cozy_cabin', isFree: freeOn(P0plan.columns, P0), campfire: cabinFire })

ok('1화 생태계: 유리 덮개 속 장미 + 참나무 + 꽃·풀 + 연못 + 마당 모닥불, 모두 행성 위', () => {
  const kinds = ecoCabin.items.map(i => i.kind)
  for (const k of ['rose', 'tree_oak', 'pond']) assert.ok(kinds.includes(k), `${k} 없음`)
  assert.ok(kinds.filter(k => ['poppy', 'dandelion', 'short_grass', 'fern', 'oxeye_daisy', 'cornflower'].includes(k)).length >= 10)
  const [x, y, z] = ecoCabin.focus.rose
  assert.strictEqual(y, 121)
  const all = ecoCabin.cmds
  assert.ok(all.includes(`/setblock ${x} 121 ${z} minecraft:poppy`))
  for (const [dx, dy, dz] of [[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, 1, 0]]) assert.ok(all.includes(`/setblock ${x + dx} ${121 + dy} ${z + dz} minecraft:glass`), `덮개 ${dx},${dy},${dz}`)
  assert.deepStrictEqual(ecoCabin.focus.campfire, cabinFire)
  assert.strictEqual(cabinFire[1], 121) // 굴뚝이 아니라 마당 모닥불
  assertCmds(all)
  for (const i of ecoCabin.items) assert.ok(Math.hypot(i.x, i.z) < P0.radius - 1, `행성 밖 ${i.kind}@${i.x},${i.z}`)
  for (const i of ecoCabin.items) assert.ok(boxDist(cabinBox, i.x, i.z) > KEEP_OUT, `건물 침범 ${i.kind}`)
})

ok('2화 생태계: 자작나무 + 벌집 + 꿀벌 4 + 고양이 1 (PersistenceRequired) · 3화: 꽃밭 + 꿀벌 추가 + 여우 1', () => {
  const p1 = planet.planetLayout(1, [P0], 18)
  const cafeBox = { min: [p1.center[0] - 5, 121, p1.center[2] - 5], max: [p1.center[0] + 5, 128, p1.center[2] + 5] }
  const cols = planet.planPlanet(p1, { keepFlat: [cafeBox] }).columns
  const cafe = planEcosystem({ kind: 'cafe', box: cafeBox, groundY: p1.top, seed: 'forest_cafe', site: 'forest cafe!', isFree: freeOn(cols, p1) })
  const cnt = (e, k) => e.items.filter(i => i.kind === k).length
  assert.ok(cnt(cafe, 'tree_birch') >= 1 && cnt(cafe, 'bee_nest') === 1 && cnt(cafe, 'bee') === 4 && cnt(cafe, 'cat') === 1)
  assert.strictEqual(cafe.tag, 'eco_forest_cafe_')
  const summons = cafe.cmds.filter(c => c.startsWith('/summon'))
  assert.strictEqual(summons.length, 5)
  for (const s of summons) assert.match(s, /\{PersistenceRequired:1b,Tags:\["cozy_eco","eco_forest_cafe_"\]\}$/)
  assert.strictEqual(cafe.cmds[0], '/kill @e[tag=eco_forest_cafe_]') // 다시 실행해도 중복 소환 없음
  assertCmds(cafe.cmds)
  const p2 = planet.planetLayout(2, [P0, p1], 18)
  const ghBox = { min: [p2.center[0] - 5, p2.top + 1, p2.center[2] - 5], max: [p2.center[0] + 5, p2.top + 8, p2.center[2] + 5] }
  const gh = planEcosystem({ kind: 'greenhouse', box: ghBox, groundY: p2.top, seed: 'greenhouse', site: 'greenhouse', isFree: freeOn(planet.planPlanet(p2, { keepFlat: [ghBox] }).columns, p2) })
  assert.ok(cnt(gh, 'fox') === 1 && cnt(gh, 'bee') >= 1 && cnt(gh, 'flower_bed') >= 2 && cnt(gh, 'bee_nest') === 1)
  for (const s of gh.cmds.filter(c => c.startsWith('/summon'))) assert.match(s, /PersistenceRequired:1b/)
  assertCmds(gh.cmds)
  assert.throws(() => planEcosystem({ kind: 'castle', box: ghBox, groundY: 0 }))
})

ok('생태계 종류 자동 결정 (청사진 테마)', () => {
  assert.strictEqual(kindFor({ name: 'cozy_cabin' }), 'cabin')
  assert.strictEqual(kindFor({ name: 'forest_cafe_terrace' }), 'cafe')
  assert.strictEqual(kindFor({ theme: 'cozy glass greenhouse with flower beds' }), 'greenhouse')
  assert.strictEqual(kindFor({ name: 'lighthouse' }), null)
})

const pShots = planet.planetShots(P0, ecoCabin.focus)
ok('행성 카메라: hero_se 가 남동 45°·멀리(>2R)·살짝 위에서 행성 중심 → 하늘에 뜬 둥근 실루엣', () => {
  const h = pShots[0]
  assert.strictEqual(h.id, 'hero_se')
  assert.strictEqual(h.yaw, 135)
  const dist = Math.hypot(h.pos[0] - h.target[0], h.pos[2] - h.target[2])
  assert.ok(dist > 2 * P0.radius, `거리 ${dist}`)
  assert.ok(h.pitch > 5 && h.pitch < 20, `pitch ${h.pitch}`)
  // 세로 화면각(FOV 70) 안에 윗면(121)~밑면(112)이 모두 들어옴
  const ang = y => Math.atan2(y - h.pos[1], dist - P0.radius) * 180 / Math.PI + h.pitch
  assert.ok(Math.abs(ang(P0plan.minY)) < 35 && Math.abs(ang(130)) < 35)
  assert.ok(pShots.some(s => s.id === 'rose_close') && pShots.some(s => s.id === 'campfire_close'))
  assert.ok(pShots.some(s => s.id === 'under_glow' && s.pitch < 0)) // 밑면 올려다보기
})

ok('클로즈업 카메라: 대상 6~8칸 거리, 대상을 바라봄, 행성 바깥쪽(가장자리 방향)에서', () => {
  for (const s of pShots.filter(x => x.id.endsWith('_close'))) {
    const d = Math.hypot(s.pos[0] - s.target[0], s.pos[2] - s.target[2])
    assert.ok(d > 5.5 && d < 8, `${s.id} 거리 ${d}`)
    const [yaw, pitch] = camera.lookAngles(s.pos, s.target)
    assert.ok(Math.abs(yaw - s.yaw) < 0.2 && Math.abs(pitch - s.pitch) < 0.2)
    assert.ok(Math.hypot(s.pos[0], s.pos[2]) > Math.hypot(s.target[0], s.target[2]) - 0.5, `${s.id} 행성 안쪽에서 찍음`)
  }
})

ok('완공 후 카메라 tour: 전체 ↔ 장미 ↔ 모닥불을 부드럽게 오가고 끝 = 처음 (반복 이음매 없음)', () => {
  const close = ['rose_close', 'campfire_close'].map(id => pShots.find(s => s.id === id))
  const dp = camera.driftPath([pShots[0], ...close], 150, 'tour')
  const a = dp.at(0); const b = dp.at(150)
  assert.deepStrictEqual(a.pos, b.pos); assert.strictEqual(a.yaw, b.yaw)
  assert.ok(Math.hypot(a.pos[0] - pShots[0].pos[0], a.pos[2] - pShots[0].pos[2]) < 0.01)
  // 0.1초(/tp 간격)마다 이동 ≤ 1.2칸, 시선 회전 ≤ 4° → 끊김 없음
  let prev = dp.at(0); let nearRose = false; let nearFire = false
  for (let t = 0.1; t <= 150; t += 0.1) {
    const q = dp.at(t)
    assert.ok(Math.hypot(...q.pos.map((v, i) => v - prev.pos[i])) <= 1.2, `t=${t.toFixed(1)} 점프`)
    const dyaw = Math.abs(((q.yaw - prev.yaw + 540) % 360) - 180)
    assert.ok(dyaw <= 4 && Math.abs(q.pitch - prev.pitch) <= 4, `t=${t.toFixed(1)} 회전 ${dyaw}`)
    if (Math.hypot(...q.pos.map((v, i) => v - close[0].pos[i])) < 1) nearRose = true
    if (Math.hypot(...q.pos.map((v, i) => v - close[1].pos[i])) < 1) nearFire = true
    prev = q
  }
  assert.ok(nearRose && nearFire, '클로즈업에 도달하지 않음')
  const sway = camera.driftPath([pShots[0]], 120, 'sway')
  assert.deepStrictEqual(sway.at(0).pos, sway.at(120).pos)
  assert.ok(Math.abs(sway.at(30).yaw - sway.at(0).yaw) > 3) // 미세하게 움직임
})

// ---------- 실내 고정 앵글 (Phase 85) ----------
ok('indoor_fixed: 방 청사진 — 창문·벽난로·카펫·책장·랜턴 + 카메라 한 프레임', () => {
  const indoor = require('./lib/indoor')
  const bp = JSON.parse(fs.readFileSync(path.join(__dirname, 'blueprints', 'cozy_indoor_room.json'), 'utf8'))
  const c = compile(bp, { mcData, strict: true })
  const at = (x, y, z) => c.blocks.find(b => b.x === x && b.y === y && b.z === z)
  assert.strictEqual(at(3, 2, 0).name, 'glass_pane') // 비 오는 창
  assert.strictEqual(at(8, 1, 1).name, 'campfire') // 벽난로 불
  assert.strictEqual(at(8, 2, 1), undefined) // 연기 통로
  assert.ok(c.blocks.some(b => b.name === 'bookshelf') && c.blocks.some(b => /carpet/.test(b.name)) && c.blocks.some(b => b.name === 'lantern'))
  const origin = [100, -60, 40]
  const shot = indoor.indoorShot(bp, origin)
  assert.deepStrictEqual(shot.pos, [105.5, -59, 47.6])
  assert.ok(Math.abs(Math.abs(shot.yaw) - 180) < 2, `정북 응시 yaw=${shot.yaw}`) // 창+벽난로가 있는 북쪽 벽
  // 카메라(방 안쪽) 위치가 방 내부이고, 창(x2~5)·벽난로(x7~9)가 시야 안
  const [x, , z] = bp.camera.indoor_fixed.pos
  assert.ok(x > 1 && x < 9 && z > 1 && z < 8)
  const half = Math.atan(Math.tan(35 * Math.PI / 180) * 16 / 9) * 180 / Math.PI // FOV70 수평 반각
  const angOf = wx => Math.abs(Math.atan2(wx - x, z - 0)) * 180 / Math.PI
  assert.ok(angOf(2) < half && angOf(9.5) < half, '창·벽난로가 화면 밖')
  const w = indoor.wolfCmds(bp, origin)
  assert.ok(w[1].includes('minecraft:wolf 105.5 -59 44.5') && w[1].includes('Sitting:1b') && w[1].includes('NoAI:1b'))
})
ok('indoor_fixed: 무드 indoor_rain_night = midnight + 비 고정', () => {
  const cmds = require('./lib/mood').moodCommands('indoor_rain_night')
  assert.ok(cmds.includes('/time set 18000') && cmds.some(c => c.startsWith('/weather rain')) && cmds.includes('/gamerule advance_time false'))
})
ok('indoor_fixed: breathe 카메라 — 미세(<0.3칸), 주기 끝=처음(이음매 없음), 급회전 없음', () => {
  const shot = { id: 'indoor_fixed', pos: [5.5, 1, 7.6], target: [5.5, 2.3, 0.5] }
  const d = camera.driftPath([shot], 20, 'breathe')
  assert.deepStrictEqual(d.at(0), d.at(20)); assert.deepStrictEqual(d.at(0), d.at(40))
  let maxMove = 0; let maxYaw = 0
  for (let t = 0; t <= 20; t += 0.1) {
    const q = d.at(t); maxMove = Math.max(maxMove, Math.hypot(...q.pos.map((v, i) => v - shot.pos[i]))); maxYaw = Math.max(maxYaw, Math.abs(((q.yaw - d.at(0).yaw + 540) % 360) - 180))
  }
  assert.ok(maxMove < 0.3 && maxMove > 0.02, `이동 ${maxMove}`)
  assert.ok(maxYaw < 2.5, `회전 ${maxYaw}`)
})

ok('stargaze: 청사진 — 동쪽(+X) 큰 창·동향 천창·벽난로, 카메라는 서쪽에서 정동(yaw -90)을 올려다봄', () => {
  const bp = JSON.parse(fs.readFileSync(path.join(__dirname, 'blueprints', 'cozy_stargaze_attic.json'), 'utf8'))
  const c = compile(bp, { mcData, strict: true })
  const at = (x, y, z) => c.blocks.find(b => b.x === x && b.y === y && b.z === z)
  for (const y of [1, 2, 3, 4]) assert.strictEqual(at(12, y, 4).name, 'glass_pane', `동쪽 창 y=${y}`)
  assert.strictEqual(at(8, 1, 1).name, 'campfire')
  assert.ok(c.blocks.filter(b => b.name === 'glass' && b.y >= 5).length >= 40, '동향 천창 유리')
  assert.ok(!c.blocks.some(b => b.x === 0 && b.name === 'glass_pane'), '서쪽 벽에 창 없음')
  const shot = require('./lib/indoor').indoorShot(bp, [100, -60, 40])
  assert.ok(Math.abs(shot.yaw + 90) < 1.5, `정동 응시 yaw=${shot.yaw}`) // yaw -90 = 동(+X)
  assert.ok(shot.pitch < -15 && shot.pitch > -30, `올려다봄 pitch=${shot.pitch}`) // 하늘이 화면 절반 이상
  assert.ok(bp.camera.indoor_fixed.pos[0] < 3 && bp.camera.indoor_fixed.target[0] === 12)
  assert.ok(c.blocks.length < 6000 && c.blocks.some(b => b.name === 'bookshelf') && c.blocks.some(b => b.name === 'lantern'))
})
ok('stargaze: 무드 = 맑은 밤 + 채팅 클린 게임룰(send_command_feedback·command_block_output·advance_time false)', () => {
  const m = require('./lib/mood')
  const cmds = m.moodCommands('stargaze_attic')
  for (const g of ['/gamerule send_command_feedback false', '/gamerule command_block_output false', '/gamerule advance_time false', '/time set 14000', '/weather clear 1000000']) assert.ok(cmds.includes(g), g)
  const old = m.moodCommands('stargaze_attic', { modern: false })
  assert.ok(old.includes('/gamerule sendCommandFeedback false') && old.includes('/gamerule commandBlockOutput false') && old.includes('/gamerule doDaylightCycle false'))
  assert.ok(!cmds.some(c => c.startsWith('/weather rain')))
})
ok('stargaze: 시간 드라이버 — 밤 14000→22000 단조 증가·정지, 일출 22500→24000 은 23999 에서 멈춤, 명령 초당 12개 이하', () => {
  const sg = require('./lib/stargaze')
  const rate = 8000 / (9 * 3600 + 55 * 60) // 9시간 55분
  const night = sg.skyPlan({ rate })
  assert.ok(Math.abs(night.seconds - 35700) < 1e-6 && Math.abs(rate - 0.224) < 0.001)
  let prev = -1
  for (let t = 0; t <= 36000; t += 30) { const v = sg.skyTimeAt(night, t); assert.ok(v >= prev && v >= 14000 && v <= 22000); prev = v }
  assert.strictEqual(sg.skyTimeAt(night, 40000), 22000)
  const dawn = sg.skyPlan({ from: 22500, to: 24000, rate: 1500 / 300 })
  assert.strictEqual(sg.skyTimeAt(dawn, 0), 22500); assert.strictEqual(sg.skyTimeAt(dawn, 150), 23250); assert.strictEqual(sg.skyTimeAt(dawn, 400), 23999)
  for (const r of [rate, 5, 12, 40]) { const c = sg.sendCadence(r); assert.ok(1000 / c.intervalMs <= 12.5, `r=${r}`); assert.ok(c.stepTicks >= 1) }
  assert.throws(() => sg.skyPlan({ rate: 0 })); assert.throws(() => sg.skyPlan({ from: 100, to: 50, rate: 1 }))
})
ok('stargaze: 지평선 — 동쪽 먼 곳 낮은 능선(눈높이 근처 이하) + 등불 2~3개, 결정적, 시야 가림 없음', () => {
  const sg = require('./lib/stargaze')
  const bp = JSON.parse(fs.readFileSync(path.join(__dirname, 'blueprints', 'cozy_stargaze_attic.json'), 'utf8'))
  const o = [100, -60, 40]
  const a = sg.horizonCommands(bp, o)
  assert.deepStrictEqual(a, sg.horizonCommands(bp, o))
  assert.ok(a[0].startsWith('/forceload add'))
  const fills = a.filter(c => c.startsWith('/fill'))
  assert.ok(fills.length > 20)
  for (const f of fills) {
    const t = f.split(' '); const x0 = +t[1]; const yTop = +t[5]
    assert.ok(x0 >= o[0] + 42, '능선은 방에서 40칸 이상 동쪽'); assert.ok(yTop <= o[1] - 1 + bp.horizon.max_h, `능선 높이 ${yTop}`)
    assert.ok(/blackstone$/.test(f))
  }
  const lanterns = a.filter(c => c.includes('lantern'))
  assert.ok(lanterns.length >= 2 && lanterns.length <= 3, `등불 ${lanterns.length}`)
  assert.deepStrictEqual(sg.horizonCommands({}, o), [])
})
ok('stargaze: 별자리 BGM 프리셋 stargaze_piano — 장작·밤공기 켜짐, 빗소리 0, 드럼 없음', () => {
  const { execFileSync } = require('child_process')
  const out = execFileSync(process.env.PYTHON || 'python', [path.join(__dirname, '..', 'audio', 'make_lofi_bgm.py'), '--print-preset', 'stargaze_piano'], { encoding: 'utf8' })
  const p = JSON.parse(out)
  assert.strictEqual(p.rain, 0); assert.ok(p.fire > 0 && p.night > 0 && p.no_drums === true && p.style === 'music_box')
})

console.log(`selftest OK (${n}개)`)
