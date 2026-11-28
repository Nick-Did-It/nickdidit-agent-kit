import type { Register } from 'claude-code'

// Rough list prices, $ per million base input tokens. Estimates only.
const PRICE: [RegExp, number][] = [[/haiku/i, 1], [/sonnet/i, 3], [/opus|fable/i, 5]]
const READ = 0.1
const WRITE = { '5m': 1.25, '1h': 2 } as const
const TTL_MS = { '5m': 5 * 60_000, '1h': 60 * 60_000 } as const
const PING = 'Cache keep-alive ping. You have no tools. Answer straight away with just: ok'

let ttl: '5m' | '1h' = '5m'
let model = ''
let lastActivity = 0 // when the last main-thread request ended, ms
let busy = false
let gapAtStart = 0
let taxUsd = 0
let coldStarts = 0
let warm = { on: false, until: 0, pings: 0, usd: 0 }
let pinging = false
// Guards for one /keepwarm run. A ping is a paid request that sends the session's context.
const MAX_RUN_USD = 2 // estimated spend at which a run stops by itself
const MAX_MISSES = 2 // pings in a row that failed or read no cache
let run = { usd: 0, misses: 0, lastTry: 0 }

const price = () => (PRICE.find(([r]) => r.test(model))?.[1] ?? 5) / 1e6
const usd = (n: number) => (n < 0.01 ? '<$0.01' : `$${n.toFixed(2)}`)
const mins = (ms: number) => (ms >= 60_000 ? `${Math.round(ms / 60_000)}m` : `${Math.max(0, Math.round(ms / 1000))}s`)

function line(): string {
  const parts: string[] = []
  if (!lastActivity) parts.push('Cache: no request yet')
  else {
    const left = lastActivity + TTL_MS[ttl] - Date.now()
    parts.push(left > 0 ? `Cache warm · ${mins(left)} left (${ttl})` : 'Cache cold · next message re-writes it')
  }
  parts.push(coldStarts ? `tax ≈${usd(taxUsd)} (${coldStarts} cold)` : 'no cache tax yet')
  if (warm.on) parts.push(`keepwarm ${mins(warm.until - Date.now())} left · ${warm.pings} pings ≈${usd(warm.usd)}`)
  return parts.join(' · ')
}

// The status line and toasts are best effort: a UI error must never escape a timer or a promise.
const show = ($: any) => {
  try {
    $.ui.status(line())
  } catch {}
}
const toast = ($: any, text: string) => {
  try {
    $.ui.toast(text)
  } catch {}
}

function stop($: any, why: string) {
  warm.on = false
  toast($, `keepwarm stopped: ${why}`)
}

async function ping($: any) {
  if (pinging || busy) return
  pinging = true
  run.lastTry = Date.now() // every attempt counts, so a failed ping waits a full interval before the next
  let ok = false
  try {
    const r = await $.model.fork({ prompt: PING })
    const u = r?.usage
    if (u) {
      const cost = (u.cache_read_input_tokens * READ + u.cache_creation_input_tokens * WRITE[ttl] + u.input_tokens + u.output_tokens * 5) * price()
      warm.pings++
      warm.usd += cost
      run.usd += cost
      ok = !!r.isAnswered && u.cache_read_input_tokens > 0
    }
    if (ok) lastActivity = Date.now()
  } catch {
    ok = false
  } finally {
    pinging = false
  }
  run.misses = ok ? 0 : run.misses + 1
  if (!warm.on) return
  if (run.misses >= MAX_MISSES) stop($, `${MAX_MISSES} pings in a row did not refresh the cache`)
  else if (run.usd >= MAX_RUN_USD) stop($, `estimated spend reached ${usd(MAX_RUN_USD)}`)
}

function tick($: any) {
  if (warm.on && Date.now() > warm.until) {
    warm.on = false
    toast($, 'keepwarm stopped: time limit reached')
  }
  if (warm.on && lastActivity && !busy) {
    const margin = ttl === '1h' ? 5 * 60_000 : 60_000
    const due = TTL_MS[ttl] - margin
    if (Date.now() - lastActivity >= due && Date.now() - run.lastTry >= due) void ping($).then(() => show($)).catch(() => {})
  }
  show($)
}

function parseLimit(s: string): number | undefined {
  const m = s.match(/^(\d+(?:\.\d+)?)\s*(h|m)?$/)
  if (!m) return undefined
  return Number(m[1]) * (m[2] === 'm' ? 60_000 : 3_600_000)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'keepwarm', description: 'Send paid idle pings with the current conversation: /keepwarm <2h | 90m | off | 1h-ttl | 5m-ttl>' })
    const r = await next(e)
    show($)
    $.clock.every(15_000, () => tick($))
    return r
  })

  on('turn.start', async ($, e: any, next) => {
    if (!e.agentId && !pinging) {
      busy = true
      gapAtStart = lastActivity ? Date.now() - lastActivity : 0
    }
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const r = await next(e)
    if (e.agentId || pinging) return r
    busy = false
    const u = e.usage
    if (u) {
      model = u.model || model
      // A cache read after more than 5 idle minutes means this session caches for an hour.
      if (ttl === '5m' && gapAtStart > TTL_MS['5m'] && gapAtStart < TTL_MS['1h'] && u.cache_read_input_tokens > u.cache_creation_input_tokens) ttl = '1h'
      if (lastActivity && gapAtStart > TTL_MS[ttl] && u.cache_creation_input_tokens > 0) {
        const extra = u.cache_creation_input_tokens * (WRITE[ttl] - READ) * price()
        taxUsd += extra
        coldStarts++
        toast($, `Cache was cold after ${mins(gapAtStart)} idle: re-wrote ${Math.round(u.cache_creation_input_tokens / 1000)}k tokens, ≈${usd(extra)} extra`)
      }
    }
    lastActivity = Date.now()
    show($)
    return r
  })

  on('command.run', { command: 'keepwarm' }, async ($, e) => {
    const a = e.args.trim().toLowerCase()
    if (a === 'off') {
      warm.on = false
      show($)
      return { text: `keepwarm off. ${warm.pings} pings, ≈${usd(warm.usd)} spent. Cache tax this session ≈${usd(taxUsd)}.` }
    }
    if (a === '1h-ttl' || a === '5m-ttl') {
      ttl = a === '1h-ttl' ? '1h' : '5m'
      show($)
      return { text: `Cache lifetime set to ${ttl}.` }
    }
    if (e.origin.kind !== 'composer') return { text: 'Enter /keepwarm with a duration yourself to start paid pings.' }
    const limit = parseLimit(a)
    if (!limit || !Number.isFinite(limit)) return { text: 'Usage: /keepwarm <2h | 90m | off | 1h-ttl | 5m-ttl>' }
    warm = { ...warm, on: true, until: Date.now() + Math.min(limit, 8 * 3_600_000) }
    run = { usd: 0, misses: 0, lastTry: 0 }
    show($)
    const every = ttl === '1h' ? '55 minutes' : '4 minutes'
    return { text: `keepwarm on for ${mins(warm.until - Date.now())}. While you're idle it sends a paid ping about every ${every} that tries to refresh the cache. Each ping sends the current conversation and can incur charges. It stops at the time limit, at an estimated ${usd(MAX_RUN_USD)} for this run, or after ${MAX_MISSES} pings in a row that fail. /keepwarm off stops it now.` }
  })
}
