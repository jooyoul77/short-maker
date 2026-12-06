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
//   node build_bot.js --shot-mode indoor_fixed|orbit    촬영 모드 (기본 indoor_fixed: 청사진에 camera.indoor_fixed 가 있으면 완공 후 방 안 고정 앵글,
//                                                       없으면 orbit = 기존 바깥 대각선). indoor_fixed 기본 청사진 = cozy_indoor_room, 기본 무드 = indoor_rain_night
//   node build_bot.js --camera-only                     마지막 건물의 카메라 /tp 좌표만 다시 출력
//
// 어린왕자 작은 행성 모드 (서버가 공허(Void) 월드면 자동, 강제: --planet / 끄기: --no-planet)
//   1화 = 본 행성 B-612 (0,120,0) 한가운데, --new-origin 화마다 위성 행성 + 현수교/돌다리 (lib/planet.js)
//   node build_bot.js --planet-only                     행성(들)만 만들고 종료 (지형 확인용)
//   node build_bot.js --rebuild-planet                  이미 만든 행성을 다시 생성
//   node build_bot.js --eco cabin|cafe|greenhouse|none  완공 후 생태계 (기본 auto = 청사진 테마로 결정, lib/ecosystem.js)
//   node build_bot.js --cam-drift tour --drift-seconds 150   완공 후 카메라가 전체 뷰 ↔ 장미/모닥불 클로즈업을
//                                                       부드럽게 오가고 정확히 처음 자세로 돌아옴 (sway = 미세한 좌우 호)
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
const planet = require('./lib/planet')
const { planEcosystem, kindFor } = require('./lib/ecosystem')
const indoor = require('./lib/indoor')
const stargaze = require('./lib/stargaze')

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
  shotMode: opt('shot-mode', 'indoor_fixed'), // indoor_fixed | orbit
  mood: opt('mood', null), // 아래에서 shotMode 에 맞는 기본값 결정 // sunset_cozy · night_lantern · rainy_lofi
  time: opt('time', null) === null ? null : Number(opt('time')), // 주면 무드의 시간을 덮어씀 (15000 밤 · 23000 새벽)
  skyRate: opt('sky-rate', null) === null ? null : Number(opt('sky-rate')), // 주면 별·해가 흐름: 초당 게임 틱 (0.224 = 8000틱/9h55m)
  skyFrom: opt('sky-from', null) === null ? null : Number(opt('sky-from')), // 기본 = 무드 시간
  skyTo: Number(opt('sky-to', 22000)), // 이 틱에서 멈춤 (밤 22000 · 일출 24000)
  surroundings: !flag('no-surroundings'),
  decorateOnly: flag('decorate-only'),
  redecorate: flag('redecorate'), // 이미 꾸민 부지에 한 번 더 (기본은 부지당 1회)
  blueprint: null, // 아래에서 결정
  design: opt('design', null),
  origin: opt('origin', null),
  clear: flag('clear') || flag('clear-only'),
  clearOnly: flag('clear-only'),
  waitViewer: flag('wait-for-viewer'),
  viewer: opt('viewer', 'DaniClover10'), // 녹화자 닉네임: 건축 전에 관전 모드 + 새 건물 정면 대각선으로 자동 /tp
  stay: flag('stay'),
  moodOnly: flag('mood-only'),
  cameraOnly: flag('camera-only'),
  newOrigin: flag('new-origin'),
  planet: null, // 아래에서 server.properties 로 결정
  planetOnly: flag('planet-only'),
  rebuildPlanet: flag('rebuild-planet'),
  eco: opt('eco', 'auto'), // auto | cabin | cafe | greenhouse | none
  camDrift: opt('cam-drift', null), // tour | sway (없으면 고정)
  driftSeconds: Number(opt('drift-seconds', 150)),
  breathPeriod: Number(opt('breath-period', 20)), // 실내 고정 카메라 호흡 주기(초) — 녹화 길이는 이 값의 배수로
  driftVia: opt('drift-via', 'spectate') // spectate = 보이지 않는 카메라 거치대를 관전(부드러운 보간) · tp = 녹화자를 직접 /tp
}

CFG.indoorMode = CFG.shotMode === 'indoor_fixed'
CFG.mood = CFG.mood || (CFG.indoorMode ? 'indoor_rain_night' : DEFAULT_MOOD)
CFG.blueprint = opt('blueprint', path.join(__dirname, 'blueprints', CFG.indoorMode && !CFG.design ? 'cozy_indoor_room.json' : 'cozy_cabin.json'))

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

// ---------- 월드 종류: server.properties (같은 PC 의 로컬 서버) ----------
function serverWorld () {
  const f = path.join(ROOT, 'server', 'server.properties')
  const props = {}
  if (fs.existsSync(f)) {
    for (const line of fs.readFileSync(f, 'utf8').split(/\r?\n/)) {
      const i = line.indexOf('=')
      if (i > 0 && !line.startsWith('#')) props[line.slice(0, i)] = line.slice(i + 1).replace(/\\(.)/g, '$1')
    }
  }
  let isVoid = false
  try {
    const g = JSON.parse(props['generator-settings'] || '{}')
    isVoid = Array.isArray(g.layers) && g.layers.length > 0 && g.layers.every(l => /(^|:)air$/.test(l.block))
  } catch {}
  return { level: props['level-name'] || 'cozy_world', isVoid }
}
const WORLD = serverWorld()
CFG.planet = flag('planet') || (!flag('no-planet') && WORLD.isVoid)

// 서버 응답 분류: 진짜 오류 vs 이미 그 상태라 바뀐 게 없음(정상)
const NOOP_RE = /Could not set the block|No blocks were filled|No entity was found|Nothing changed/i
const ERR_RE = /Unknown|Incorrect|Invalid|Could not|error|failed|not loaded|Expected|Too many blocks|Can't|Cannot/i
const SERVER = { errors: [], noop: 0 }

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

async function decorateSurroundings (bot, name, origin, box, bp, { shots = null, avoid = [] } = {}) {
  const others = Object.entries(readSites()).filter(([n]) => n !== name).map(([, s]) => s.box).filter(Boolean)
  const focus = bp.camera && bp.camera.focus ? bp.camera.focus.map((v, i) => v + origin[i]) : null
  const groundY = origin[1] - 1
  const plan = planSurroundings({
    box, groundY, front: bp.front || 'south', seed: name, camera: shots || camera.shots(box, focus, bp.front || 'south'),
    avoid: [...others, ...avoid], isFree: freeColumn(bot, groundY)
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
      if (NOOP_RE.test(msg)) { SERVER.noop++; return }
      if (ERR_RE.test(msg)) { SERVER.errors.push(msg.slice(0, 200)); log(`[${username}] 서버: ${msg}`) }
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
// 월드마다 따로 (기존 평지 cozy_world = sites.json, 행성 월드 = sites_cozy_planet.json)
const SITES_FILE = path.join(LOG_DIR, WORLD.level === 'cozy_world' ? 'sites.json' : `sites_${WORLD.level}.json`)
const PLANETS_FILE = path.join(LOG_DIR, `planets_${WORLD.level}.json`)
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

function saveSite (name, origin, box, extra = {}) {
  const sites = readSites()
  const prev = sites[name]
  const same = prev && JSON.stringify(prev.origin) === JSON.stringify(origin)
  sites[name] = { origin, box, at: new Date().toISOString(), ...extra, ...(same && prev.decor ? { decor: prev.decor } : {}), ...(same && prev.eco ? { eco: prev.eco } : {}) }
  fs.writeFileSync(SITES_FILE, JSON.stringify(sites, null, 2))
}

// ---------- 어린왕자 작은 행성 (lib/planet.js) ----------
const readPlanets = () => (fs.existsSync(PLANETS_FILE) ? JSON.parse(fs.readFileSync(PLANETS_FILE, 'utf8')) : {})
const writePlanets = p => fs.writeFileSync(PLANETS_FILE, JSON.stringify(p, null, 2))

/** 청사진 → 올라갈 행성 + 원점. 같은 이름은 같은 행성, --new-origin(또는 첫 건물이 아님)이면 다음 위성 */
function resolvePlanetSite (name, bounds) {
  const sites = readSites(); const planets = readPlanets()
  const forced = opt('planet-id', null)
  if (forced === null && !CFG.newOrigin && sites[name] && sites[name].planet !== undefined && planets[sites[name].planet]) {
    log(`[planet] ${name} 지난 행성 #${sites[name].planet} 재사용 (새 위성: --new-origin)`)
    return { p: planets[sites[name].planet], origin: sites[name].origin }
  }
  const ids = Object.keys(planets).map(Number)
  const used = new Set(Object.values(sites).map(x => x.planet).filter(x => x !== undefined))
  // 비어 있는 행성(행성만 만들어 둔 경우)이 있으면 그 자리 먼저, 없으면 다음 번호
  let k = forced !== null ? Number(forced) : ids.filter(i => !used.has(i)).sort((a, b) => a - b)[0]
  if (k === undefined) k = ids.length ? Math.max(...ids) + 1 : 0
  const prev = []; for (const i of ids) prev[i] = planets[i]
  const need = planet.radiusFor(bounds)
  const p = planets[k] && planets[k].radius >= need ? planets[k] : planet.planetLayout(k, prev, need)
  return { p, origin: planet.originOn(p, bounds) }
}

/** 행성 지형 + 가장자리 방벽 + 부모 행성으로 가는 다리. 이미 있으면 건너뜀 (--rebuild-planet 로 다시) */
async function ensurePlanet (bot, p, keepFlat) {
  const planets = readPlanets()
  const rec = planets[p.id] || {}
  const center = new Vec3(p.center[0], p.top, p.center[2])
  const tpAbove = async (x, z, y = p.top + 10) => {
    bot.chat(`/tp ${bot.username} ${x} ${y} ${z}`); await sleep(1500)
    bot.creative.startFlying(); await bot.waitForChunksToLoad()
  }
  await tpAbove(p.center[0], p.center[2])
  const there = bot.blockAt(center)
  if (rec.built_at && !CFG.rebuildPlanet && there && there.name !== 'air') {
    log(`[planet] #${p.id} 이미 있음 (${rec.built_at}) — 건너뜀 (다시: --rebuild-planet)`)
  } else {
    const plan = planet.planPlanet(p, { keepFlat })
    log(`[planet] #${p.id} 생성: 중심 ${p.center.join(',')} 반경 ${p.radius} 밑면 y=${plan.minY} — 명령 ${plan.cmds.length}개 · 블록 ${plan.blocks}`)
    if (CFG.rebuildPlanet) bot.chat(`/fill ${p.center[0] - p.radius - 1} ${plan.minY - 2} ${p.center[2] - p.radius - 1} ${p.center[0] + p.radius + 1} ${p.top + 3} ${p.center[2] + p.radius + 1} air`)
    for (const c of plan.cmds) { bot.chat(c); await sleep(25) }
    await sleep(800)
    const gaps = p.parent !== undefined ? [planet.planBridge(planets[p.parent] || planet.planetLayout(0), p, p.bridge).ends[1]] : []
    const rim = planet.planRim(p, plan.columns, gaps)
    for (const c of rim) { bot.chat(c); await sleep(20) }
    await sleep(800)
    // 검증: 모든 기둥의 윗면이 잔디/흙
    let ok = 0
    for (const c of plan.columns.values()) { const b = bot.blockAt(new Vec3(c.x, c.top, c.z)); if (b && /grass_block|dirt/.test(b.name)) ok++ }
    rec.verify = { columns_ok: ok, columns: plan.columns.size }
    log(`[planet] #${p.id} 윗면 검증 ${ok}/${plan.columns.size} · 가장자리 방벽 ${rim.length}`)
    Object.assign(rec, p, { built_at: new Date().toISOString(), blocks: plan.blocks, minY: plan.minY })
    if (p.id === 0) { bot.chat(`/setworldspawn ${p.center[0] + 6} ${p.top + 1} ${p.center[2] + p.radius - 5}`); await sleep(200) }
  }
  planets[p.id] = Object.assign(rec, p)
  writePlanets(planets)
  // 부모 행성과 다리
  if (p.parent !== undefined && (!rec.bridge_at || CFG.rebuildPlanet)) {
    const parent = planets[p.parent] || planet.planetLayout(0)
    const br = planet.planBridge(parent, p, p.bridge)
    const mid = br.ends[0].map((v, i) => Math.round((v + br.ends[1][i]) / 2))
    await tpAbove(mid[0], mid[1], p.top + 8)
    log(`[planet] 다리 #${p.parent} ↔ #${p.id}: ${p.bridge === 'rope' ? '나무 현수교' : '돌다리'} ${br.length}칸, 명령 ${br.cmds.length}개`)
    for (const c of br.cmds) { bot.chat(c); await sleep(25) }
    rec.bridge_at = new Date().toISOString(); rec.bridge_len = br.length
    planets[p.id] = rec; writePlanets(planets)
  }
  return planets[p.id]
}

// ---------- 완공 후 카메라 움직임 ----------
async function cameraDrift (bot, viewer, shots, seconds, mode, { period = seconds, onStart = null } = {}) {
  const path_ = camera.driftPath(shots, period, mode)
  log(`[drift] ${mode} ${seconds}s via ${CFG.driftVia}: ${path_.segments.map(s => `${s.id || s.kind}(${(s.to - s.from).toFixed(0)}s)`).join(' → ')}`)
  const EYE = 1.62 // 관전 대상(마커 거치대)은 눈높이 0 → 녹화자 /tp 좌표와 같은 화면이 되게 눈높이만큼 올림
  const p0 = path_.at(0)
  const viaStand = CFG.driftVia === 'spectate'
  if (viaStand) {
    bot.chat('/kill @e[tag=cozy_cam]'); await sleep(200)
    bot.chat(`/summon minecraft:armor_stand ${p0.pos[0]} ${p0.pos[1] + EYE} ${p0.pos[2]} {Marker:1b,Invisible:1b,NoGravity:1b,Invulnerable:1b,Silent:1b,Tags:["cozy_cam"],Rotation:[${p0.yaw}f,${p0.pitch}f]}`)
    await sleep(400)
    bot.chat(`/spectate @e[tag=cozy_cam,limit=1] ${viewer}`); await sleep(500)
  }
  fs.writeFileSync(path.join(LOG_DIR, 'drift_start.json'), JSON.stringify({ t: Date.now(), seconds, mode }))
  if (onStart) onStart()
  const t0 = Date.now(); const step = 100
  for (let k = 1; ; k++) {
    const t = (Date.now() - t0) / 1000
    if (t >= seconds) break
    const q = path_.at(t)
    bot.chat(viaStand
      ? `/tp @e[tag=cozy_cam,limit=1] ${q.pos[0]} ${(q.pos[1] + EYE).toFixed(2)} ${q.pos[2]} ${q.yaw} ${q.pitch}`
      : `/tp ${viewer} ${q.pos.join(' ')} ${q.yaw} ${q.pitch}`)
    const wait = t0 + k * step - Date.now()
    if (wait > 0) await sleep(wait)
  }
  // 정확히 처음 자세로 돌려 두고 거치대 정리
  if (viaStand) {
    bot.chat(`/tp @e[tag=cozy_cam,limit=1] ${p0.pos[0]} ${p0.pos[1] + EYE} ${p0.pos[2]} ${p0.yaw} ${p0.pitch}`); await sleep(300)
    bot.chat(`/execute as ${viewer} run spectate`); await sleep(200)
    bot.chat('/kill @e[tag=cozy_cam]')
  }
  bot.chat(`/tp ${viewer} ${p0.pos.join(' ')} ${p0.yaw} ${p0.pitch}`)
  log(`[drift] 완료 (${((Date.now() - t0) / 1000).toFixed(1)}s)`)
}

// ---------- 별자리·일출 시간 드라이버 (lib/stargaze.js) ----------
async function runSky (bot, seconds) {
  const from = CFG.skyFrom ?? (CFG.time ?? MOODS[CFG.mood].time)
  const plan = stargaze.skyPlan({ from, to: CFG.skyTo, rate: CFG.skyRate })
  const { stepTicks, intervalMs } = stargaze.sendCadence(plan.rate)
  log(`[sky] ${plan.from} → ${plan.to} 틱, 초당 ${plan.rate} 틱 (${(plan.seconds / 60).toFixed(1)}분 분량), ${intervalMs}ms 마다 ${stepTicks}틱`)
  const t0 = Date.now(); let last = -1
  while ((Date.now() - t0) / 1000 < seconds) {
    const t = stargaze.skyTimeAt(plan, (Date.now() - t0) / 1000)
    if (t !== last) { bot.chat(`/time set ${t}`); last = t }
    if (t >= Math.min(plan.to, stargaze.MAX_TICK)) break
    await sleep(intervalMs)
  }
  fs.writeFileSync(path.join(LOG_DIR, 'sky_end.json'), JSON.stringify({ at: Date.now(), time: last, plan }))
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
  const list = state.indoorShot ? [state.indoorShot] : state.planet ? planet.planetShots(state.planet, state.ecoFocus || {}) : camera.shots(state.box, focus, state.bp.front || 'south')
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
  if (CFG.planet) {
    // 공허 월드: 발밑이 비어 있으니 접속하자마자 비행 + 본 행성 위로
    log(`[planet] 공허 월드 '${WORLD.level}' — 어린왕자 작은 행성 모드`)
    for (const b of bots) { b.creative.startFlying(); b.chat(`/tp ${b.username} ${planet.MAIN.center[0]} ${planet.MAIN.center[1] + 12} ${planet.MAIN.center[2]}`) }
    await sleep(1500)
  }
  await lead.waitForChunksToLoad()
  await applyMood(lead)
  if (CFG.moodOnly) { bots.forEach(b => b.quit()); return finish() }

  const { bp, blocks, bounds } = await loadBlueprint(mcData)
  let origin; let P = null
  if (CFG.planet) {
    const r = resolvePlanetSite(bp.name, bounds)
    origin = r.origin
    P = await ensurePlanet(lead, r.p, [worldBox(origin, bounds)])
  } else {
    origin = resolveOrigin(lead, bp.name, bounds)
  }
  const box = worldBox(origin, bounds)
  saveSite(bp.name, origin, box, P ? { planet: P.id } : {})
  const safeY = box.max[1] + 2
  const indoorShot = CFG.indoorMode ? indoor.indoorShot(bp, origin) : null // 청사진에 camera.indoor_fixed 가 있을 때만
  if (CFG.indoorMode && !indoorShot) log(`[camera] ${bp.name} 에 camera.indoor_fixed 없음 → 기존 orbit 앵글로 진행`)
  log(`[origin] 건물 원점 ${origin.join(',')}  월드 범위 ${box.min} ~ ${box.max}${P ? `  (행성 #${P.id})` : ''}`)
  if (CFG.planetOnly) { log('[planet] --planet-only: 행성만 만들고 종료'); bots.forEach(b => b.quit()); return finish(SERVER.errors.length ? 2 : 0) }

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

  // 생태계(어린왕자 장미·꿀벌·고양이·여우) 자리는 조경보다 먼저 정한다 → 나무가 장미·클로즈업 시선을 가리지 않게
  const ecoKind = indoorShot ? null : CFG.eco === 'auto' ? kindFor(bp) : (CFG.eco === 'none' ? null : CFG.eco)
  let eco = null
  if (ecoKind) {
    const prev = (readSites()[bp.name] || {}).eco
    if (prev && prev.kind === ecoKind && !CFG.redecorate) {
      eco = prev; log(`[eco] ${ecoKind} 지난 배치 재사용 (${prev.at})`)
    } else {
      const fires = blocks.filter(b => b.name === 'campfire').sort((a, b) => a.y - b.y)
      const campfire = fires.length ? [origin[0] + fires[0].x, origin[1] + fires[0].y, origin[2] + fires[0].z] : null
      eco = planEcosystem({ kind: ecoKind, box, groundY: origin[1] - 1, front: bp.front || 'south', seed: bp.name, site: bp.name, isFree: freeColumn(lead, origin[1] - 1), campfire })
      eco.at = new Date().toISOString()
      const sites = readSites(); if (sites[bp.name]) { sites[bp.name].eco = eco; fs.writeFileSync(SITES_FILE, JSON.stringify(sites, null, 2)) }
      const count = eco.items.reduce((m, i) => { m[i.kind] = (m[i.kind] || 0) + 1; return m }, {})
      log(`[eco] ${ecoKind} 배치 계획: ${Object.entries(count).map(([k, v]) => `${k} ${v}`).join(', ')} (완공 후 적용)`)
    }
  }
  const ecoFocus = eco ? eco.focus : {}
  const planShots = P ? planet.planetShots(P, ecoFocus) : null
  // 조경이 피해야 할 칸: 생태계 자리 + 클로즈업 카메라 시선 통로
  const ecoAvoid = eco ? eco.items.map(i => ({ min: [i.x, 0, i.z], max: [i.x, 0, i.z] })) : []
  for (const sh of (planShots || []).filter(x => x.id.endsWith('_close'))) {
    ecoAvoid.push({ min: [Math.min(sh.pos[0], sh.target[0]), 0, Math.min(sh.pos[2], sh.target[2])].map(Math.floor), max: [Math.max(sh.pos[0], sh.target[0]), 0, Math.max(sh.pos[2], sh.target[2])].map(Math.floor) })
  }

  // 주변 조경: 녹화 시작 전에 끝내서 첫 화면부터 숲속 마을이 보이게
  if (CFG.surroundings || CFG.decorateOnly) {
    const done = (readSites()[bp.name] || {}).decor
    if (done && !CFG.redecorate) log(`[decor] 이미 조경된 부지 (${done.at}) — 건너뜀 (다시: --redecorate)`)
    else await decorateSurroundings(lead, bp.name, origin, box, bp, { shots: planShots, avoid: ecoAvoid })
    if (CFG.decorateOnly) { bots.forEach(b => b.quit()); return finish() }
    for (const b of bots) b.chat(`/tp ${b.username} ${origin[0] + 4} ${origin[1]} ${origin[2] + bounds.max[2] + 3}`)
    await sleep(1000)
  }

  // 부지가 정해졌으니 카메라부터 계산 (녹화자 자동 이동에 shots[0] = hero_se 사용)
  const state = { bp, origin, box, bounds, blueprint: bp.name, at: new Date().toISOString(), planet: P, ecoFocus, indoorShot }
  const cam = writeCamera(state)
  fs.writeFileSync(STATE_FILE, JSON.stringify({ origin, box, blueprint: bp.name, bp: { name: bp.name, front: bp.front, camera: bp.camera }, planet: P, ecoFocus, world: WORLD.level, at: state.at, camera: cam.list }, null, 2))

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
  if (viewer && indoorShot) {
    // 실내 고정: 건축 장면은 영상에 안 쓴다 → 녹화자는 건축이 끝난 뒤에야 방 안 고정 앵글로 이동
    lead.chat(`/gamemode spectator ${viewer}`); await sleep(300)
    log(`[viewer] ${viewer} → 관전 모드 (건축 중 대기, 완공 후 [indoor_fixed] 로 이동)`)
  } else if (viewer) {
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
  if (wrong) log(`[verify] 불일치(지지대 없는 장식이 떨어졌거나 이웃 갱신으로 바뀜): ${wrongList.slice(0, 15).join(' | ')}`)

  // 완공 후 생태계: 장미 유리 덮개 · 벌집과 꿀벌 · 고양이 · 여우 (생물은 PersistenceRequired)
  let ecoCheck = null
  if (eco) {
    for (const c of eco.cmds) { lead.chat(c); await sleep(60) }
    await sleep(1500)
    const entities = Object.values(lead.entities).filter(e => ['bee', 'cat', 'fox'].includes(e.name))
    const expect = eco.items.filter(i => ['bee', 'cat', 'fox'].includes(i.kind)).length
    ecoCheck = { kind: eco.kind, commands: eco.cmds.length, focus: eco.focus, mobs_expected: expect, mobs_seen: entities.length }
    if (eco.focus.rose) {
      const r = eco.focus.rose
      const at = (dx, dy, dz) => (lead.blockAt(new Vec3(r[0] + dx, r[1] + dy, r[2] + dz)) || {}).name
      ecoCheck.rose = { flower: at(0, 0, 0), dome: [at(1, 0, 0), at(-1, 0, 0), at(0, 0, 1), at(0, 0, -1), at(0, 1, 0)] }
    }
    log(`[eco] ${eco.kind} 적용 — 명령 ${eco.cmds.length}개, 생물 ${entities.length}/${expect} 확인${ecoCheck.rose ? `, 장미 ${ecoCheck.rose.flower} + 덮개 ${ecoCheck.rose.dome.join('/')}` : ''}`)
  }
  fs.writeFileSync(path.join(LOG_DIR, 'last_verify.json'), JSON.stringify({ blueprint: bp.name, origin, ok: blocks.length - wrong, total: blocks.length, stats: ctx.stats, build_sec: Number(sec), wrong: wrongList.slice(0, 50), world: WORLD.level, planet: P ? { id: P.id, center: P.center, radius: P.radius, top: P.top, verify: P.verify } : null, eco: ecoCheck, server_errors: SERVER.errors, server_noop: SERVER.noop, at: new Date().toISOString() }, null, 2))
  console.log('\n' + cam.text + '\n')
  log(`[camera] camera_shots.txt 저장`)

  if (indoorShot) {
    // 완공 후: 늑대 앉히기 → 봇은 멀리(렌더 거리 밖) → 녹화자를 방 안 고정 앵글로
    for (const c of indoor.wolfCmds(bp, origin)) { lead.chat(c); await sleep(200) }
    const hz = stargaze.horizonCommands(bp, origin) // 동쪽 먼 지평선 능선 + 작은 등불 (청사진 horizon)
    for (const c of hz) { lead.chat(c); await sleep(120) }
    if (hz.length) log(`[horizon] 능선·등불 명령 ${hz.length}개 적용`)
    await sleep(800)
    const wolves = Object.values(lead.entities).filter(e => e.name === 'wolf').length
    log(`[indoor] 늑대 ${wolves}마리 확인 (앉은 자세는 화면에서 확인)`)
    lead.chat(`/tp ${lead.username} ${origin[0] + 5} ${origin[1] + 60} ${origin[2] - 400}`); lead.creative.startFlying()
    await sleep(500)
  } else if (!CFG.stay) {
    // 카메라에 안 걸리게 집 뒤 하늘로 퇴장
    for (const b of bots) await flyLeg(b, new Vec3(origin[0] + 4.5, safeY + 12, origin[2] - 25.5), 8000).catch(() => {})
    // 행성: 하늘 멀리(화면·엔티티 표시 거리 밖)로 — 카메라 움직임 동안 접속은 유지
    if (P) for (const b of bots) { b.chat(`/tp ${b.username} ${P.center[0]} ${P.top + 40} ${P.center[2] - 400}`); b.creative.startFlying() }
    await sleep(500)
  }
  // 완공 후 카메라: 전체 행성 ↔ 장미/모닥불 클로즈업 (정확히 처음 자세로 돌아와서 반복 재생 이음매가 없다)
  if (indoorShot && viewer && lead.players[viewer]) {
    const s = indoorShot
    lead.chat(`/tp ${viewer} ${s.pos.join(' ')} ${s.yaw} ${s.pitch}`); await sleep(4000) // 방 청크·창밖 풍경 로딩
    if (CFG.skyRate) runSky(lead, CFG.driftSeconds).catch(e => log(`[sky] ${e.message}`)) // 카메라 호흡과 동시에 별자리 이동
    await cameraDrift(lead, viewer, [s], CFG.driftSeconds, 'breathe', {
      period: CFG.breathPeriod,
      onStart: () => fs.writeFileSync(path.join(LOG_DIR, 'camera_ready.json'), JSON.stringify({ t: Date.now(), period: CFG.breathPeriod, seconds: CFG.driftSeconds, shot: s.id, mood: CFG.mood }))
    })
  } else if (CFG.camDrift && viewer && lead.players[viewer]) {
    const closeShots = cam.list.filter(x => x.id.endsWith('_close'))
    const order = ['rose_close', 'campfire_close', 'nest_close', 'flowers_close']
    closeShots.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))
    await cameraDrift(lead, viewer, [cam.list[0], ...closeShots.slice(0, 2)], CFG.driftSeconds, closeShots.length ? CFG.camDrift : 'sway')
  }
  if (!CFG.stay) bots.forEach(b => b.quit('build complete'))
  if (SERVER.errors.length) log(`[server] 오류 ${SERVER.errors.length}건: ${SERVER.errors.slice(0, 5).join(' | ')}`)
  else log(`[server] 오류 0 (변화 없음 응답 ${SERVER.noop}건은 정상)`)
  finish(wrong === 0 ? 0 : 2)
}

function finish (code = 0) { logStream.end(() => process.exit(code)) }

main().catch(e => { log(`[fatal] ${e.stack || e}`); finish(1) })
