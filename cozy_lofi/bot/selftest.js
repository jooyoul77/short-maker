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

console.log(`selftest OK (${n}개)`)
