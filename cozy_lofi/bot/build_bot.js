#!/usr/bin/env node
// Cozy Block Lofi — 봇이 청사진대로 한 블록씩 이동하며 집을 짓는다.
//
//   node build_bot.js                                   기본 cozy_cabin.json 건축
//   node build_bot.js --design "작은 숲속 카페"           LLM(Ollama→Gemini) 설계 후 건축
//   node build_bot.js --blueprint blueprints/x.json --bots 2 --delay 250 --clear --wait-for-viewer
//   node build_bot.js --viewer DaniClover10 --wait-for-viewer   녹화자를 관전 모드로 새 건물 정면 대각선에 자동 /tp
//   node build_bot.js --mood night_lantern              분위기: sunset_cozy(기본) | night_lantern | rainy_lofi
//   node build_bot.js --mood-only                      시간대·날씨 고정 규칙만 적용하고 종료
//   node build_bot.js --decorate-only                  건물은 그대로 두고 주변 조경(나무·꽃·오솔길·가로등·연못)만 적용
//   node build_bot.js --no-surroundings                 조경 없이 건축만 (기본은 건축 전에 조경)
//   node build_bot.js --camera-only                     마지막 건물의 카메라 /tp 좌표만 다시 출력
//
// 이동: 지면층(y<=0)은 pathfinder 로 걸어가고, 벽·지붕은 크리에이티브 비행.
// 배치: 상태 없는 단순 블록은 실제 손으로 설치(placeBlock), 방향·연결 상태가 필요한 블록과
//       실패한 블록은 /setblock (봇은 OP) — 결과는 매 블록 blockAt 으로 검증한다.
'use strict'

const fs = require('fs')
const path = require('path')
const mineflayer = require('mineflayer')
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder')
const { Vec3 } = require('vec3')
const { compile, orderForBuild, partition } = require('./lib/blueprint')
const camera = require('./lib/camera')
const { planSurroundings, KEEP_OUT, RING } = require('./lib/surroundings')
const { MOODS, DEFAULT_MOOD, moodCommands } = require('./lib/mood')

// ---------- 인자 ----------
const argv = process.argv.slice(2)
const flag = n => argv.includes(`--${n}`)
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : d }

const CFG = {
  host: opt('host', '127.0.0.1'),
  port: Number(opt('port', 25565)),
  version: opt('version', '1.21.11'),
  name: opt('name', 'CozyBuilder'),
  bots: Math.max(1, Math.min(4, Number(opt('bots', 1)))),
  delay: Number(opt('delay', 120)), // 블록 사이 대기(ms). 영상용으로 느리게: 300~600
  mode: opt('mode', 'auto'), // auto | setblock | real
  mood: opt('mood', DEFAULT_MOOD), // sunset_cozy · night_lantern · rainy_lofi
  time: opt('time', null) === null ? null : Number(opt('time')), // 주면 무드의 시간을 덮어씀 (15000 밤 · 23000 새벽)
  surroundings: !flag('no-surroundings'),
  decorateOnly: flag('decorate-only'),
  redecorate: flag('redecorate'), // 이미 꾸민 부지에 한 번 더 (기본은 부지당 1회)
  blueprint: opt('blueprint', path.join(__dirname, 'blueprints', 'cozy_cabin.json')),
  design: opt('design', null),
  origin: opt('origin', null),
  clear: flag('clear') || flag('clear-only'),
  clearOnly: flag('clear-only'),
  waitViewer: flag('wait-for-viewer'),
  viewer: opt('viewer', 'DaniClover10'), // 녹화자 닉네임: 건축 전에 관전 모드 + 새 건물 정면 대각선으로 자동 /tp
  stay: flag('stay'),
  moodOnly: flag('mood-only'),
  cameraOnly: flag('camera-only'),
  newOrigin: flag('new-origin')
}

const ROOT = path.join(__dirname, '..')
const LOG_DIR = path.join(ROOT, 'logs')
fs.mkdirSync(LOG_DIR, { recursive: true })
const STATE_FILE = path.join(LOG_DIR, 'last_build.json')
const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 15)
const logStream = fs.createWriteStream(path.join(LOG_DIR, `build_${stamp}.log`))
function log (...a) {
  const line = `[${new Date().toLocaleTimeString('ko-KR', { hour12: false })}] ${a.join(' ')}`
  console.log(line); logStream.write(line + '\n')
}
const sleep = ms => new Promise(r => setTimeout(r, ms))

// ---------- 분위기: 시간대·날씨 (lib/mood.js) ----------
async function applyMood (bot) {
  const modern = bot.registry.version['>=']('1.21.11') // 1.21.11 부터 snake_case 게임룰
  for (const c of moodCommands(CFG.mood, { modern, time: CFG.time })) { bot.chat(c); await sleep(150) }
  const m = MOODS[CFG.mood]
  log(`[mood] ${CFG.mood} (${m.label}) — time ${CFG.time ?? m.time}·날씨 ${m.weather}·시간/날씨 순환 정지`)
}

// ---------- 주변 조경 (lib/surroundings.js) ----------
// 지면이 잔디이고 바로 위가 비어 있는 칸만 꾸민다 (청크가 아직 안 보이면 평지로 가정)
function freeColumn (bot, groundY) {
  return (x, z) => {
    const g = bot.blockAt(new Vec3(x, groundY, z)); const up = bot.blockAt(new Vec3(x, groundY + 1, z))
    if (!g || !up) return true
    return g.name === 'grass_block' && up.name === 'air'
  }
}

async function decorateSurroundings (bot, name, origin, box, bp) {
  const others = Object.entries(readSites()).filter(([n]) => n !== name).map(([, s]) => s.box).filter(Boolean)
  const focus = bp.camera && bp.camera.focus ? bp.camera.focus.map((v, i) => v + origin[i]) : null
  const groundY = origin[1] - 1
  const plan = planSurroundings({
    box, groundY, front: bp.front || 'south', seed: name, camera: camera.shots(box, focus, bp.front || 'south'),
    avoid: others, isFree: freeColumn(bot, groundY)
  })
  const count = plan.items.reduce((m, i) => { const k = i.kind.startsWith('tree') ? 'tree' : i.kind; m[k] = (m[k] || 0) + 1; return m }, {})
  log(`[decor] 조경 ${plan.cmds.length}개 명령 — ${Object.entries(count).map(([k, v]) => `${k} ${v}`).join(', ')} (건물+${KEEP_OUT}칸 제외, 반경 ${RING.max})`)
  // 조경 범위 청크 로딩: 부지 중심 위 하늘에서 잠깐 대기
  const cx = Math.round((box.min[0] + box.max[0]) / 2); const cz = Math.round((box.min[2] + box.max[2]) / 2)
  bot.chat(`/tp ${bot.username} ${cx} ${box.max[1] + 6} ${cz}`); await sleep(1500)
  await bot.waitForChunksToLoad()
  for (const c of plan.cmds) { bot.chat(c); await sleep(60) }
  await sleep(500)
  const sites = readSites()
  if (sites[name]) { sites[name].decor = { box: plan.decorBox, items: count, at: new Date().toISOString() }; fs.writeFileSync(SITES_FILE, JSON.stringify(sites, null, 2)) }
  log('[decor] 주변 조경 완료')
  return plan
}

// ---------- 봇 생성 ----------
function makeBot (username) {
  return new Promise((resolve, reject) => {
    const bot = mineflayer.createBot({ host: CFG.host, port: CFG.port, username, version: CFG.version, auth: 'offline', hideErrors: false })
    bot.loadPlugin(pathfinder)
    bot.once('spawn', () => resolve(bot))
    bot.once('error', reject)
    bot.on('kicked', r => log(`[${username}] 킥: ${JSON.stringify(r)}`))
    bot.on('end', r => log(`[${username}] 연결 종료: ${r}`))
    bot.on('messagestr', (msg, pos) => {
      if (pos === 'game_info') return
      if (/Unknown|Incorrect|Invalid|Could not|error|failed/i.test(msg)) log(`[${username}] 서버: ${msg}`)
    })
  })
}

// ---------- 청사진 ----------
async function loadBlueprint (mcData) {
  let bp
  if (CFG.design) {
    const { design } = require('./design_blueprint')
    bp = await design({ theme: CFG.design, log })
    const out = path.join(__dirname, 'blueprints', 'generated', `${bp.name || 'design'}_${stamp}.json`)
    fs.mkdirSync(path.dirname(out), { recursive: true }); fs.writeFileSync(out, JSON.stringify(bp, null, 2))
    log(`[design] 저장 ${out}`)
  } else {
    bp = JSON.parse(fs.readFileSync(path.resolve(CFG.blueprint), 'utf8'))
  }
  const c = compile(bp, { mcData })
  c.warnings.forEach(w => log(`[blueprint] 경고: ${w}`))
  log(`[blueprint] ${bp.name}: 블록 ${c.blocks.length}개, 크기 ${c.bounds.size.join('x')}`)
  return { bp, ...c }
}

function groundY (bot, x, z, fromY) {
  for (let y = fromY; y > fromY - 40; y--) {
    const b = bot.blockAt(new Vec3(x, y, z))
    if (b && b.boundingBox === 'block') return y
  }
  return fromY - 1
}

// 청사진 이름별 건축 위치 기록 → 같은 청사진은 같은 자리에서 이어 짓기, 다른 청사진은 옆 부지에
const SITES_FILE = path.join(LOG_DIR, 'sites.json')
const readSites = () => (fs.existsSync(SITES_FILE) ? JSON.parse(fs.readFileSync(SITES_FILE, 'utf8')) : {})

function resolveOrigin (bot, name, bounds) {
  const sites = readSites()
  if (CFG.origin) return CFG.origin.split(',').map(Number)
  if (!CFG.newOrigin && sites[name]) { log(`[origin] ${name} 지난 위치 재사용 ${sites[name].origin} (새 위치: --new-origin)`); return sites[name].origin }
  // 월드 스폰 기준 (봇의 마지막 로그아웃 위치가 아니라)
  const p = (bot.spawnPoint || bot.entity.position).floored()
  let gx = p.x - 4; const gz = p.z - 24 // 스폰 북쪽에 짓고 정면(남)이 스폰을 바라보게
  // 다른 건물과 겹치면 동쪽으로 한 칸씩 이동. 조경을 하면 이웃 조경 반경(나무 24칸) 밖에 새 부지를 잡는다
  // → 새 건물 자리에 이전 화의 나무가 서 있는 일이 없다.
  const gap = CFG.surroundings ? RING.max + KEEP_OUT + 1 : 3
  const others = Object.entries(sites).filter(([n]) => n !== name).map(([, s]) => s.box)
  const overlaps = x => others.some(b => b && x + bounds.min[0] - gap <= b.max[0] && x + bounds.max[0] + gap >= b.min[0] &&
    gz + bounds.min[2] - gap <= b.max[2] && gz + bounds.max[2] + gap >= b.min[2])
  while (overlaps(gx)) gx += 1
  return [gx, groundY(bot, gx + 4, gz + 3, p.y + 5) + 1, gz]
}

function saveSite (name, origin, box) {
  const sites = readSites()
  const prev = sites[name]
  const same = prev && JSON.stringify(prev.origin) === JSON.stringify(origin)
  sites[name] = { origin, box, at: new Date().toISOString(), ...(same && prev.decor ? { decor: prev.decor } : {}) }
  fs.writeFileSync(SITES_FILE, JSON.stringify(sites, null, 2))
}

// ---------- 이동 ----------
const isSolidAt = (bot, v) => { const b = bot.blockAt(v); return !!b && b.boundingBox === 'block' }

function lineClear (bot, from, to) {
  const d = to.minus(from); const steps = Math.max(1, Math.ceil(d.norm() * 3))
  for (let i = 1; i <= steps; i++) {
    const p = from.plus(d.scaled(i / steps))
    for (const dy of [0.1, 1.0, 1.7]) {
      for (const [ox, oz] of [[0, 0], [0.3, 0.3], [-0.3, -0.3], [0.3, -0.3], [-0.3, 0.3]]) {
        if (isSolidAt(bot, new Vec3(Math.floor(p.x + ox), Math.floor(p.y + dy), Math.floor(p.z + oz)))) return false
      }
    }
  }
  return true
}

// mineflayer 의 creative.flyTo 는 서버가 위치를 되돌리면 끝나지 않는 루프가 될 수 있어 직접 구현:
// 틱당 0.45칸 직선 비행, 시간 초과·진척 없음이면 /tp 로 마무리.
async function flyLeg (bot, dest, timeoutMs = 6000) {
  bot.creative.startFlying()
  const speed = 0.45
  const tEnd = Date.now() + timeoutMs
  let best = Infinity; let stall = 0
  while (true) {
    const v = dest.minus(bot.entity.position); const d = v.norm()
    if (d <= speed) { bot.entity.position = dest.clone(); bot.entity.velocity.set(0, 0, 0); return true }
    if (d < best - 0.05) { best = d; stall = 0 } else stall++
    if (Date.now() > tEnd || stall > 20) {
      bot.chat(`/tp ${bot.username} ${dest.x.toFixed(2)} ${dest.y.toFixed(2)} ${dest.z.toFixed(2)}`)
      for (let i = 0; i < 40 && bot.entity.position.distanceTo(dest) > 0.6; i++) await bot.waitForTicks(1)
      bot.entity.velocity.set(0, 0, 0)
      return false
    }
    bot.entity.velocity.set(0, 0, 0)
    bot.entity.position.add(v.scaled(speed / d))
    await bot.waitForTicks(1)
  }
}

async function flyTo (bot, dest, safeY) {
  const cur = bot.entity.position.clone()
  if (cur.distanceTo(dest) < 0.4) return
  if (lineClear(bot, cur, dest)) return flyLeg(bot, dest)
  // 막혀 있으면: 위로 올라가서 → 수평 이동 → 내려오기
  const up = new Vec3(cur.x, Math.max(safeY, cur.y), cur.z)
  const over = new Vec3(dest.x, up.y, dest.z)
  await flyLeg(bot, up)
  await flyLeg(bot, over)
  await flyLeg(bot, dest)
}

function hoverPoint (bot, t, safeY) {
  // 목표 바로 위 2칸 + 하늘까지 열려 있으면 바로 위에 떠서 작업, 아니면 덮고 있는 것(지붕) 위로
  let open = true
  for (let y = t.y + 1; y <= safeY + 1; y++) if (isSolidAt(bot, new Vec3(t.x, y, t.z))) { open = false; break }
  if (open) return new Vec3(t.x + 0.5, t.y + 1.15, t.z + 0.5)
  let top = t.y + 1
  for (let y = safeY; y > t.y; y--) if (isSolidAt(bot, new Vec3(t.x, y, t.z))) { top = y + 1; break }
  return new Vec3(t.x + 0.5, top + 0.15, t.z + 0.5)
}

async function walkNear (bot, t) {
  const goal = new goals.GoalNear(t.x, t.y, t.z, 3)
  const timeout = sleep(8000).then(() => { throw new Error('walk timeout') })
  try {
    await Promise.race([bot.pathfinder.goto(goal), timeout])
  } catch { bot.pathfinder.stop() }
  // 서 있는 칸에 블록을 놓게 되면 살짝 비켜선다(점프 비행)
  const f = bot.entity.position.floored()
  if (f.x === t.x && f.z === t.z && (f.y === t.y || f.y + 1 === t.y)) {
    await flyLeg(bot, bot.entity.position.offset(0, 2.2, 0))
  }
}

// 위가 덮인 잔디는 바닐라 규칙으로 흙이 된다 → 같은 것으로 본다
const EQUIV = { grass_block: ['dirt'], dirt_path: ['dirt'] }
function sameBlock (cur, b) {
  return !!cur && (cur.name === b.name || (EQUIV[b.name] || []).includes(cur.name))
}

// ---------- 배치 ----------
function makePlacer (bot, mcData) {
  const Item = require('prismarine-item')(bot.registry)
  let held = null
  const faces = [[0, -1, 0], [0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0]]

  async function realPlace (w, b) {
    if (held !== b.name) {
      const item = mcData.itemsByName[b.name]
      if (!item) return false
      await bot.creative.setInventorySlot(36, new Item(item.id, 1))
      bot.setQuickBarSlot(0); held = b.name
    }
    for (const [dx, dy, dz] of faces) {
      const ref = bot.blockAt(w.offset(dx, dy, dz))
      if (!ref || ref.boundingBox !== 'block') continue
      if (bot.entity.position.distanceTo(ref.position.offset(0.5, 0.5, 0.5)) > 4.6) continue
      try {
        await bot.placeBlock(ref, new Vec3(-dx, -dy, -dz))
        return true
      } catch { return false }
    }
    return false
  }

  async function verify (w, b, ticks = 12) {
    for (let i = 0; i < ticks; i++) {
      const cur = bot.blockAt(w)
      if (cur && cur.name === b.name) return true
      await bot.waitForTicks(1)
    }
    return false
  }

  return async function place (w, b) {
    await bot.lookAt(w.offset(0.5, 0.5, 0.5), true).catch(() => {})
    bot.swingArm('right')
    const simple = Object.keys(b.props).length === 0 && b.phase === 1
    if (CFG.mode !== 'setblock' && (simple || CFG.mode === 'real')) {
      if (await realPlace(w, b) && await verify(w, b, 6)) return 'real'
    }
    for (let attempt = 0; attempt < 2; attempt++) {
      bot.chat(`/setblock ${w.x} ${w.y} ${w.z} ${b.block}`)
      if (await verify(w, b)) return 'setblock'
    }
    return 'fail'
  }
}

// ---------- 한 봇의 작업 ----------
async function buildList (bot, list, ctx, tag) {
  const place = makePlacer(bot, ctx.mcData)
  bot.pathfinder.setMovements(Object.assign(new Movements(bot), { canDig: false, allow1by1towers: false, scafoldingBlocks: [] }))
  for (const b of list) {
    const w = new Vec3(ctx.origin[0] + b.x, ctx.origin[1] + b.y, ctx.origin[2] + b.z)
    const cur = bot.blockAt(w)
    if (sameBlock(cur, b)) { ctx.stats.skip++; continue } // 이미 지어짐(재실행 이어짓기)
    const tMove = Date.now()
    if (b.phase === 1 && b.y <= 0) {
      if (bot.creative && bot.entity && !bot.entity.onGround) bot.creative.stopFlying()
      await walkNear(bot, w)
    } else {
      await flyTo(bot, hoverPoint(bot, w, ctx.safeY), ctx.safeY).catch(e => log(`[${tag}] 비행 실패 ${e.message}`))
    }
    const tPlace = Date.now()
    const how = await place(w, b)
    ctx.stats[how]++
    if (process.env.COZY_DEBUG) log(`[dbg] ${b.block} @${b.x},${b.y},${b.z} 이동 ${tPlace - tMove}ms 설치 ${Date.now() - tPlace}ms (${how}) pos=${bot.entity.position.floored()}`)
    if (how === 'fail') log(`[${tag}] ✗ ${b.block} @ ${w}`)
    const done = ctx.stats.real + ctx.stats.setblock + ctx.stats.fail + ctx.stats.skip
    if (done % 25 === 0 || done === ctx.total) {
      log(`[build] ${done}/${ctx.total} (손설치 ${ctx.stats.real} · setblock ${ctx.stats.setblock} · 기존 ${ctx.stats.skip} · 실패 ${ctx.stats.fail}) — ${b.block} y=${b.y}`)
    }
    if (CFG.delay) await sleep(CFG.delay)
  }
}

function worldBox (origin, bounds) {
  return { min: bounds.min.map((v, i) => v + origin[i]), max: bounds.max.map((v, i) => v + origin[i]) }
}

function writeCamera (state) {
  const focus = state.bp.camera && state.bp.camera.focus ? state.bp.camera.focus.map((v, i) => v + state.origin[i]) : null
  const list = camera.shots(state.box, focus, state.bp.front || 'south')
  const text = camera.formatShots(list)
  fs.writeFileSync(path.join(ROOT, 'camera_shots.txt'), text + '\n', 'utf8')
  return { list, text }
}

// ---------- 메인 ----------
async function main () {
  if (CFG.cameraOnly) {
    const s = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'))
    console.log(writeCamera(s).text)
    return
  }
  if (!MOODS[CFG.mood]) throw new Error(`알 수 없는 --mood ${CFG.mood} (가능: ${Object.keys(MOODS).join(', ')})`)
  log(`[start] ${CFG.host}:${CFG.port} v${CFG.version} 봇 ${CFG.bots}대, mode=${CFG.mode}, delay=${CFG.delay}ms, mood=${CFG.mood}, 조경=${CFG.surroundings ? 'on' : 'off'}`)
  const bots = []
  for (let i = 0; i < CFG.bots; i++) {
    bots.push(await makeBot(i === 0 ? CFG.name : `${CFG.name}${i + 1}`))
    log(`[join] ${bots[i].username} 접속 @ ${bots[i].entity.position.floored()}`)
    await sleep(600)
  }
  const lead = bots[0]
  const mcData = require('minecraft-data')(lead.version)
  await lead.waitForChunksToLoad()
  await applyMood(lead)
  if (CFG.moodOnly) { bots.forEach(b => b.quit()); return finish() }

  const { bp, blocks, bounds } = await loadBlueprint(mcData)
  const origin = resolveOrigin(lead, bp.name, bounds)
  const box = worldBox(origin, bounds)
  saveSite(bp.name, origin, box)
  const safeY = box.max[1] + 2
  log(`[origin] 건물 원점 ${origin.join(',')}  월드 범위 ${box.min} ~ ${box.max}`)

  // 건축 현장까지 이동 + 청크 로딩
  for (const b of bots) {
    b.chat(`/tp ${b.username} ${origin[0] + 4} ${origin[1]} ${origin[2] + bounds.max[2] + 3}`)
  }
  await sleep(1500)
  await lead.waitForChunksToLoad()

  if (CFG.clear) {
    const [x0, , z0] = box.min.map(v => v - 1); const [x1, y1, z1] = box.max.map(v => v + 1)
    lead.chat(`/fill ${x0} ${origin[1]} ${z0} ${x1} ${y1 + 2} ${z1} air`); await sleep(400)
    lead.chat(`/fill ${x0} ${origin[1] - 1} ${z0} ${x1} ${origin[1] - 1} ${z1} grass_block`); await sleep(800)
    log('[clear] 건축 부지 비움')
    if (CFG.clearOnly) { bots.forEach(b => b.quit()); return finish() }
  }

  // 주변 조경: 녹화 시작 전에 끝내서 첫 화면부터 숲속 마을이 보이게
  if (CFG.surroundings || CFG.decorateOnly) {
    const done = (readSites()[bp.name] || {}).decor
    if (done && !CFG.redecorate) log(`[decor] 이미 조경된 부지 (${done.at}) — 건너뜀 (다시: --redecorate)`)
    else await decorateSurroundings(lead, bp.name, origin, box, bp)
    if (CFG.decorateOnly) { bots.forEach(b => b.quit()); return finish() }
    for (const b of bots) b.chat(`/tp ${b.username} ${origin[0] + 4} ${origin[1]} ${origin[2] + bounds.max[2] + 3}`)
    await sleep(1000)
  }

  // 부지가 정해졌으니 카메라부터 계산 (녹화자 자동 이동에 shots[0] = hero_se 사용)
  const state = { bp, origin, box, bounds, blueprint: bp.name, at: new Date().toISOString() }
  const cam = writeCamera(state)
  fs.writeFileSync(STATE_FILE, JSON.stringify({ origin, box, blueprint: bp.name, bp: { name: bp.name, front: bp.front, camera: bp.camera }, at: state.at, camera: cam.list }, null, 2))

  const botNames = new Set(bots.map(b => b.username))
  const humans = () => Object.keys(lead.players).filter(n => !botNames.has(n))
  const pickViewer = () => (humans().includes(CFG.viewer) ? CFG.viewer : humans()[0])
  let joinedNow = false
  if (CFG.waitViewer && !pickViewer()) {
    log(`[viewer] 녹화자(${CFG.viewer}) 접속 대기 중… (정품 런처로 127.0.0.1:25565 접속)`)
    while (!pickViewer()) await sleep(1000)
    joinedNow = true
  }
  const viewer = pickViewer()
  if (viewer) {
    const s = cam.list[0]
    lead.chat(`/gamemode spectator ${viewer}`); await sleep(300)
    lead.chat(`/tp ${viewer} ${s.pos.join(' ')} ${s.yaw} ${s.pitch}`)
    log(`[viewer] ${viewer} → 관전 모드 + [${s.id}] ${s.pos.join(' ')} ${s.yaw} ${s.pitch}`)
    if (joinedNow) {
      lead.chat(`/tellraw ${viewer} {"text":"15초 후 건축 시작 — F1 로 HUD 를 숨겨 주세요 (카메라는 자동으로 옮겨집니다)","color":"gold"}`)
      await sleep(15000)
    } else {
      await sleep(4000) // 새 위치 청크 로딩
    }
  } else if (CFG.waitViewer) {
    log('[viewer] 녹화자 없음')
  }
  // pack_video.py session 이 타임랩스 시작점을 여기로 맞춘다 (대기·카메라 이동 구간 제외)
  fs.writeFileSync(path.join(LOG_DIR, 'build_start.json'), JSON.stringify({ t: Date.now(), blueprint: bp.name }))

  const ctx = { mcData, origin, safeY, total: blocks.length, stats: { real: 0, setblock: 0, fail: 0, skip: 0 } }
  const t0 = Date.now()
  if (bots.length === 1) {
    await buildList(lead, orderForBuild(blocks), ctx, lead.username)
  } else {
    for (const layer of partition(blocks, bots.length)) {
      await Promise.all(layer.parts.map((part, i) => buildList(bots[i], part, ctx, bots[i].username)))
    }
  }
  const sec = ((Date.now() - t0) / 1000).toFixed(1)
  log(`[done] 완공 ${sec}s — 손설치 ${ctx.stats.real}, setblock ${ctx.stats.setblock}, 기존 ${ctx.stats.skip}, 실패 ${ctx.stats.fail} / 총 ${ctx.total}`)

  // 최종 검증
  await lead.waitForTicks(10)
  const wrongList = []
  for (const b of blocks) {
    const cur = lead.blockAt(new Vec3(origin[0] + b.x, origin[1] + b.y, origin[2] + b.z))
    if (!sameBlock(cur, b)) wrongList.push(`${b.block}@${b.x},${b.y},${b.z}→${cur ? cur.name : '?'}`)
  }
  const wrong = wrongList.length
  log(`[verify] 청사진 일치 ${blocks.length - wrong}/${blocks.length}`)
  fs.writeFileSync(path.join(LOG_DIR, 'last_verify.json'), JSON.stringify({ blueprint: bp.name, origin, ok: blocks.length - wrong, total: blocks.length, stats: ctx.stats, build_sec: Number(sec), wrong: wrongList.slice(0, 50), at: new Date().toISOString() }, null, 2))
  if (wrong) log(`[verify] 불일치(지지대 없는 장식이 떨어졌거나 이웃 갱신으로 바뀜): ${wrongList.slice(0, 15).join(' | ')}`)
  console.log('\n' + cam.text + '\n')
  log(`[camera] camera_shots.txt 저장`)

  if (!CFG.stay) {
    // 카메라에 안 걸리게 집 뒤 하늘로 퇴장
    for (const b of bots) await flyLeg(b, new Vec3(origin[0] + 4.5, safeY + 12, origin[2] - 25.5), 8000).catch(() => {})
    await sleep(500)
    bots.forEach(b => b.quit('build complete'))
  }
  finish(wrong === 0 ? 0 : 2)
}

function finish (code = 0) { logStream.end(() => process.exit(code)) }

main().catch(e => { log(`[fatal] ${e.stack || e}`); finish(1) })
