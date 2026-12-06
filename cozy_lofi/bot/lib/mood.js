// 화별 시간대·날씨 연출 (--mood). 모든 무드는 시간·날씨 순환을 멈춰 60분 내내 같은 빛을 유지한다.
'use strict'

const MOODS = {
  sunset_cozy: { time: 12500, weather: 'clear', label: '따뜻한 노을' },
  night_lantern: { time: 14000, weather: 'clear', label: '은은한 초저녁 · 랜턴 불빛' },
  rainy_lofi: { time: 13000, weather: 'rain', label: '잔잔한 비 내리는 저녁' },
  stargaze_attic: { time: 14000, weather: 'clear', label: '맑은 밤하늘 — 동쪽 창 너머 별자리 (시간은 stargaze 드라이버가 천천히 흘림)' },
  indoor_rain_night: { time: 18000, weather: 'rain', label: '한밤중(/time set midnight) 비 — 실내 따뜻한 불빛 vs 창밖 어둠' }
}
const DEFAULT_MOOD = 'sunset_cozy'

// 1.21.11 부터 게임룰 이름이 snake_case → [신, 구, 값]
const GAMERULES = [
  ['advance_time', 'doDaylightCycle', 'false'],
  ['advance_weather', 'doWeatherCycle', 'false'],
  ['spawn_mobs', 'doMobSpawning', 'false'],
  ['send_command_feedback', 'sendCommandFeedback', 'false'], // 텔레포트·/time 응답이 채팅에 안 뜨게 (Phase 87)
  ['command_block_output', 'commandBlockOutput', 'false'],
  ['log_admin_commands', 'logAdminCommands', 'false'], // 봇의 /setblock 이 녹화 화면 채팅에 안 뜨게
  ['show_advancement_messages', 'announceAdvancements', 'false']
]

/** @returns {string[]} 서버에 보낼 명령 (time 을 주면 무드 기본 시간을 덮어씀) */
function moodCommands (name, { modern = true, time = null } = {}) {
  const m = MOODS[name]
  if (!m) throw new Error(`알 수 없는 --mood ${name} (가능: ${Object.keys(MOODS).join(', ')})`)
  const cmds = GAMERULES.map(([n, legacy, v]) => `/gamerule ${modern ? n : legacy} ${v}`)
  cmds.push(`/time set ${time ?? m.time}`)
  cmds.push(`/weather ${m.weather} 1000000`)
  return cmds
}

module.exports = { MOODS, DEFAULT_MOOD, GAMERULES, moodCommands }
