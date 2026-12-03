// 건축 설계 LLM: 1순위 로컬 Ollama (모델 자동 감지) → 2순위 Gemini (.env 의 GEMINI_API_KEY)
'use strict'

const fs = require('fs')
const path = require('path')

const OLLAMA = process.env.OLLAMA_HOST || 'http://127.0.0.1:11434'
// 선호 순서 (앞일수록 우선). 설치된 모델 중 처음 일치하는 것을 쓴다.
const PREFERRED = (process.env.COZY_OLLAMA_MODELS || 'qwen2.5,qwen3.5,qwen3,gemma4,gemma3,llama3.1,mistral').split(',')
const GEMINI_MODEL = process.env.COZY_GEMINI_MODEL || 'gemini-3.5-flash-lite'

// 키는 cozy_lofi/.env → studio/.env 순서로 읽는다 (값은 절대 출력하지 않음)
function loadEnv () {
  for (const p of [path.join(__dirname, '..', '..', '.env'), path.join(__dirname, '..', '..', '..', 'studio', '.env')]) {
    if (!fs.existsSync(p)) continue
    for (const line of fs.readFileSync(p, 'utf8').split(/\r?\n/)) {
      const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/.exec(line)
      if (m && !process.env[m[1]]) process.env[m[1]] = m[2].replace(/^["']|["']$/g, '')
    }
  }
}

async function fetchJson (url, opts = {}, timeoutMs = 10000) {
  const ac = new AbortController()
  const t = setTimeout(() => ac.abort(), timeoutMs)
  try {
    const r = await fetch(url, { ...opts, signal: ac.signal })
    const text = await r.text()
    if (!r.ok) throw new Error(`HTTP ${r.status}: ${text.slice(0, 200)}`)
    return JSON.parse(text)
  } finally { clearTimeout(t) }
}

async function detectOllamaModel () {
  try {
    const tags = await fetchJson(`${OLLAMA}/api/tags`, {}, 3000)
    const names = (tags.models || []).map(m => m.name)
    if (!names.length) return null
    if (process.env.COZY_OLLAMA_MODEL && names.includes(process.env.COZY_OLLAMA_MODEL)) return process.env.COZY_OLLAMA_MODEL
    for (const pref of PREFERRED) {
      const hit = names.find(n => n.startsWith(pref.trim()))
      if (hit) return hit
    }
    return names[0]
  } catch { return null }
}

async function ollamaChat (model, system, user, { schema } = {}) {
  const body = {
    model,
    stream: false,
    think: false, // qwen3.x·gemma4 의 사고 출력 끄기 (JSON 만)
    format: schema || 'json',
    options: { temperature: 0.6, num_ctx: 16384 },
    messages: [{ role: 'system', content: system }, { role: 'user', content: user }]
  }
  const r = await fetchJson(`${OLLAMA}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }, 300000)
  return r.message && r.message.content
}

async function geminiChat (system, user) {
  loadEnv()
  const key = process.env.GEMINI_API_KEY
  if (!key) throw new Error('GEMINI_API_KEY 없음 (cozy_lofi/.env 또는 studio/.env)')
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent`
  const body = {
    systemInstruction: { parts: [{ text: system }] },
    contents: [{ role: 'user', parts: [{ text: user }] }],
    generationConfig: { temperature: 0.6, responseMimeType: 'application/json' }
  }
  const r = await fetchJson(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key }, body: JSON.stringify(body) }, 120000)
  return r.candidates?.[0]?.content?.parts?.map(p => p.text).join('') || ''
}

/** JSON 을 돌려주는 채팅. 반환 {text, provider, model} */
async function chatJson (system, user, { prefer = 'auto', schema } = {}) {
  const errors = []
  if (prefer !== 'gemini') {
    const model = await detectOllamaModel()
    if (model) {
      try { return { text: await ollamaChat(model, system, user, { schema }), provider: 'ollama', model } } catch (e) { errors.push(`ollama(${model}): ${e.message}`) }
    } else errors.push('ollama: 오프라인이거나 모델 없음')
  }
  if (prefer !== 'ollama') {
    try { return { text: await geminiChat(system, user), provider: 'gemini', model: GEMINI_MODEL } } catch (e) { errors.push(`gemini: ${e.message}`) }
  }
  throw new Error('LLM 모두 실패 → ' + errors.join(' | '))
}

module.exports = { chatJson, detectOllamaModel, loadEnv }
