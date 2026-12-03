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
  assert.deepStrictEqual(Object.keys(MOODS), ['sunset_cozy', 'night_lantern', 'rainy_lofi'])
  const s = moodCommands('sunset_cozy'); const nl = moodCommands('night_lantern'); const r = moodCommands('rainy_lofi')
  assert.ok(s.includes('/time set 12500') && s.includes('/weather clear 1000000') && s.includes('/gamerule advance_time false'))
  assert.ok(nl.includes('/time set 14000'))
  assert.ok(r.includes('/time set 13000') && r.includes('/weather rain 1000000') && r.includes('/gamerule advance_weather false'))
  assert.ok(moodCommands('sunset_cozy', { modern: false }).includes('/gamerule doDaylightCycle false'))
  assert.ok(moodCommands('rainy_lofi', { time: 18000 }).includes('/time set 18000'))
  assert.throws(() => moodCommands('sunny'))
})

console.log(`selftest OK (${n}개)`)
