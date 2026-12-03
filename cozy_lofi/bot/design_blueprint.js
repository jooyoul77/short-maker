#!/usr/bin/env node
// LLM 으로 아늑한 건물 청사진(cozy-blueprint/v1) 생성 → 검증 → blueprints/generated/ 저장
//   node design_blueprint.js --theme "작은 숲속 카페" [--provider auto|ollama|gemini] [--out file.json]
// 검증 실패 시 오류를 알려주며 최대 3회 재요청, 그래도 실패하면 cozy_cabin.json 을 복사해 쓴다.
'use strict'

const fs = require('fs')
const path = require('path')
const { compile, SCHEMA } = require('./lib/blueprint')
const { chatJson } = require('./lib/llm')

const MC_VERSION = process.env.COZY_MC_VERSION || '1.21.11'
const mcData = require('minecraft-data')(MC_VERSION)
const BP_DIR = path.join(__dirname, 'blueprints')

function arg (name, def) {
  const i = process.argv.indexOf(`--${name}`)
  return i > 0 && process.argv[i + 1] ? process.argv[i + 1] : def
}

const PALETTE = [
  'oak_log', 'spruce_log', 'dark_oak_log', 'stripped_spruce_log', 'stripped_oak_log', 'birch_log', 'cherry_log',
  'oak_planks', 'spruce_planks', 'dark_oak_planks', 'birch_planks', 'cherry_planks', 'cobblestone', 'mossy_cobblestone',
  'stone_bricks', 'bricks', 'glass', 'glass_pane', 'white_stained_glass_pane',
  'spruce_stairs', 'dark_oak_stairs', 'oak_stairs', 'cherry_stairs', 'spruce_slab', 'dark_oak_slab',
  'spruce_door', 'oak_door', 'oak_fence', 'spruce_fence', 'spruce_trapdoor',
  'lantern', 'campfire', 'bookshelf', 'barrel', 'crafting_table', 'red_carpet', 'white_carpet', 'brown_carpet',
  'potted_fern', 'potted_red_tulip', 'flower_pot', 'oak_leaves', 'azalea_leaves', 'flowering_azalea', 'azalea',
  'poppy', 'dandelion', 'cornflower', 'lily_of_the_valley', 'moss_block', 'hay_block', 'dirt_path', 'candle'
]

const SYSTEM = `You are a Minecraft architect who designs small, cozy, lo-fi aesthetic buildings for a relaxing build timelapse.
Output ONLY one JSON object following schema "${SCHEMA}":
{
 "schema": "${SCHEMA}", "name": "snake_case_name", "theme": "...", "description": "...", "front": "south",
 "ops": [ ...operations... ]
}
Coordinates are relative [x,y,z] integers. y=0 is the first layer ON the grass (y=-1 is the grass itself, only for dirt_path).
+z is south = the FRONT of the building, +x is east. Later ops overwrite earlier ones.
Allowed ops:
 {"op":"fill","from":[x,y,z],"to":[x,y,z],"block":"B"}            solid box
 {"op":"walls","from":[x,y,z],"to":[x,y,z],"block":"B"}           only the 4 vertical perimeter walls
 {"op":"block","at":[x,y,z],"block":"B"}
 {"op":"blocks","at":[[x,y,z],...],"block":"B"}
 {"op":"gable_roof","from":[x,y,z],"to":[x,y,z],"axis":"x","block":"dark_oak_stairs","ridge":"dark_oak_slab[type=bottom]","gable_fill":"spruce_planks","gable_inset":1}
     from/to = eave rectangle including 1 block overhang on each side, from[1] = eave height (one above the wall top).
Block strings use Minecraft syntax with optional states, e.g. "oak_log[axis=y]", "lantern[hanging=true]", "spruce_door[facing=north,half=lower,hinge=left]" (doors need a lower AND an upper op), "campfire[lit=true]".
Prefer these blocks: ${PALETTE.join(', ')}.
Rules: footprint at most 16x16 including yard, height at most 14. Foundation at y=0, walls y=1..3 or 4, log corner pillars, windows with glass_pane, one door on the south wall,
warm light from several lanterns (inside and at the entrance), a campfire somewhere outside (and optionally a chimney with a campfire on top for smoke), a few flowers on the grass at y=0 in front.
Keep it believable and symmetric; do not float blocks in the air.`

function extractJson (text) {
  const s = text.indexOf('{'); const e = text.lastIndexOf('}')
  if (s < 0 || e < s) throw new Error('JSON 객체를 찾지 못함')
  return JSON.parse(text.slice(s, e + 1))
}

async function design ({ theme, provider = 'auto', tries = 3, log = console.log }) {
  const example = fs.readFileSync(path.join(BP_DIR, 'cozy_cabin.json'), 'utf8')
  let user = `Theme: ${theme}\nHere is a verified example blueprint for a cozy cabin (use it as a style and syntax reference, but design something that fits the theme):\n${example}`
  for (let i = 1; i <= tries; i++) {
    let res
    try {
      res = await chatJson(SYSTEM, user, { prefer: provider })
      log(`[design] ${i}회차 ← ${res.provider}:${res.model}`)
      const bp = extractJson(res.text)
      bp.schema = SCHEMA
      const { blocks, warnings, bounds } = compile(bp, { mcData })
      const bad = warnings.filter(w => /알 수 없는|건너뜀/.test(w))
      if (blocks.length < 80) throw new Error(`블록이 너무 적음 (${blocks.length}개) — 벽·지붕·바닥을 모두 포함할 것`)
      if (bad.length > 5) throw new Error(`문제 ${bad.length}건: ${bad.slice(0, 5).join('; ')}`)
      bp.generated_by = { provider: res.provider, model: res.model, theme, at: new Date().toISOString() }
      log(`[design] 검증 통과: 블록 ${blocks.length}개, 크기 ${bounds.size.join('x')}, 경고 ${warnings.length}건`)
      return bp
    } catch (e) {
      log(`[design] ${i}회차 실패: ${e.message}`)
      user += `\n\nYour previous answer was rejected: ${e.message}. Return a corrected, complete JSON object.`
    }
  }
  log('[design] LLM 설계 실패 → 검증된 cozy_cabin.json 사용')
  return JSON.parse(example)
}

async function main () {
  const theme = arg('theme', 'cozy wooden cabin at night with a campfire')
  const bp = await design({ theme, provider: arg('provider', 'auto') })
  const outDir = path.join(BP_DIR, 'generated')
  fs.mkdirSync(outDir, { recursive: true })
  const out = arg('out', path.join(outDir, `${(bp.name || 'design').replace(/[^a-z0-9_]/gi, '_')}_${Date.now()}.json`))
  fs.writeFileSync(out, JSON.stringify(bp, null, 2))
  console.log(`[design] 저장: ${out}`)
  console.log(`[design] 건축: node build_bot.js --blueprint "${out}"`)
}

if (require.main === module) main().catch(e => { console.error(e); process.exit(1) })
module.exports = { design }
