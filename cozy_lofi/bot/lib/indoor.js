// 실내 고정 앵글(indoor_fixed): 다 지어진 방 안에 카메라를 두고 벽난로·비 오는 창문·늑대를 한 프레임에 담는다.
// 서버 없이 계산되는 순수 함수 → selftest 로 검증.
'use strict'

const { lookAngles } = require('./camera')

const r2 = v => Math.round(v * 100) / 100

/** 청사진 camera.indoor_fixed(원점 기준 상대좌표) → 월드 좌표 카메라 샷 (없으면 null) */
function indoorShot (bp, origin) {
  const c = bp && bp.camera && bp.camera.indoor_fixed
  if (!c) return null
  const pos = c.pos.map((v, i) => r2(v + origin[i]))
  const target = c.target.map((v, i) => r2(v + origin[i]))
  const [yaw, pitch] = lookAngles(pos, target)
  return { id: 'indoor_fixed', label: '실내 고정: 창문+벽난로+늑대 한 프레임', pos, target, yaw, pitch, tp: `/tp @s ${pos.join(' ')} ${yaw} ${pitch}` }
}

/** 카펫 위에 앉아 있는 늑대 (AI 끔·무음·무적·사라지지 않음). 다시 실행해도 중복 없게 먼저 kill */
function wolfCmds (bp, origin) {
  const c = bp && bp.camera && bp.camera.indoor_fixed
  if (!c || !c.wolf) return []
  const [x, y, z] = c.wolf.map((v, i) => v + origin[i])
  const nbt = '{Tags:["cozy_indoor_pet"],PersistenceRequired:1b,NoAI:1b,Silent:1b,Invulnerable:1b,Sitting:1b,Rotation:[0f,0f]}'
  return ['/kill @e[tag=cozy_indoor_pet]', `/summon minecraft:wolf ${x + 0.5} ${y} ${z + 0.5} ${nbt}`]
}

module.exports = { indoorShot, wolfCmds }
