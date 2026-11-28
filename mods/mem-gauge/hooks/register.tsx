import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { Holder, Level, Reading } from '../types'

// Reads macOS memory every 30 s with four cheap commands. No model calls.
const EVERY_MS = 30_000
// When memory is not calm, look for leftover helpers at most this often.
const SWEEP_GAP_MS = 10 * 60_000
// A helper must have run this long before it counts as left over.
const MIN_AGE_S = 10 * 60
const reading = atom({ plugin: 'mem-gauge', key: 'reading' } as const, null as Reading | null)

// Never quit these, on a sweep or from /free: renders, encoders, model jobs, daemons.
const PROTECT = /ffmpeg|ffprobe|blender|rife|esrgan|comfy|demucs|render(?!er)|build_|worker-service|daemon|launchd|launchagents/i
// What a Claude or Codex session starts: MCP servers and Codex's own helper hosts.
const HELPER = /mcp|modelcontextprotocol|codex-code-mode-host|codex (app-server|mcp-server)/i
const RUNTIME = /^(node|npx|npm|uv|uvx|python[\d.]*|bun|deno|codex[\w-]*)$/i

type Proc = { pid: number; ppid: number; age: number; mb: number; command: string }

const run = async ($: any, argv: string[]) => {
  try {
    return (await $.process.run(argv, { timeoutMs: 5000 })).stdout as string
  } catch {
    return ''
  }
}

// Yellow when swap is heavy or free memory is low; red when macOS itself reports pressure.
function levelOf(freePct: number, swapGb: number, kernel: number): Level {
  if (kernel >= 4 || freePct < 15) return 'high'
  if (kernel >= 2 || freePct < 30 || swapGb >= 5) return 'warn'
  return 'ok'
}

async function sample($: any): Promise<Reading | null> {
  const [mp, swap, kernel, ps] = await Promise.all([
    run($, ['memory_pressure', '-Q']),
    run($, ['sysctl', '-n', 'vm.swapusage']),
    run($, ['sysctl', '-n', 'kern.memorystatus_vm_pressure_level']),
    run($, ['ps', '-Ao', 'comm=']),
  ])
  const free = mp.match(/free percentage:\s*(\d+)%/)
  if (!free) return null
  const used = swap.match(/used = ([\d.]+)M/)
  const names = ps.split('\n').map(l => (l.trim().split('/').pop() ?? '').toLowerCase())
  const freePct = Number(free[1])
  const swapGb = used ? Number(used[1]) / 1024 : 0
  return {
    freePct,
    swapGb,
    claude: names.filter(n => n === 'claude').length,
    codex: names.filter(n => n === 'codex').length,
    level: levelOf(freePct, swapGb, Number(kernel.trim()) || 1),
  }
}

// ps's elapsed time, [[dd-]hh:]mm:ss, in seconds.
function seconds(t: string): number {
  const [days = '0', rest = '0'] = t.includes('-') ? t.split('-', 2) : ['0', t]
  const parts = rest.split(':').map(Number)
  while (parts.length < 3) parts.unshift(0)
  const [hours = 0, minutes = 0, seconds = 0] = parts
  return Number(days) * 86400 + hours * 3600 + minutes * 60 + seconds
}

async function table($: any): Promise<Proc[]> {
  const out = await run($, ['ps', '-Ao', 'pid=,ppid=,etime=,rss=,command='])
  return out.split('\n').flatMap(line => {
    const m = line.match(/^\s*(\d+)\s+(\d+)\s+(\S+)\s+(\d+)\s+(.*)$/)
    if (!m) return []
    const [, pid, parent, age, rss, command] = m
    if (!pid || !parent || !age || !rss || !command) return []
    return [{ pid: Number(pid), ppid: Number(parent), age: seconds(age), mb: Math.round(Number(rss) / 1024), command }]
  })
}

const exe = (command: string) => command.split(' ')[0]?.split('/').pop() ?? ''

// A helper whose session ended: launchd adopted it, it has run a while, and it is
// an MCP or Codex helper on a script runtime. Daemons and renders never count.
function isLeftover(p: Proc): boolean {
  return (
    p.ppid === 1 &&
    p.age >= MIN_AGE_S &&
    RUNTIME.test(exe(p.command)) &&
    HELPER.test(p.command) &&
    !PROTECT.test(p.command)
  )
}

// The processes holding the most compressed or swapped memory, by top's CMPRS column.
async function holders($: any): Promise<Holder[]> {
  const out = await run($, ['top', '-l', '1', '-o', 'cmprs', '-n', '10', '-stats', 'pid,command,cmprs'])
  const unit: Record<string, number> = { B: 1 / 1048576, K: 1 / 1024, M: 1, G: 1024 }
  return out.split('\n').flatMap(line => {
    const m = line.match(/^\s*(\d+)\s+(.+?)\s+([\d.]+)([BKMG])[+-]?\s*$/)
    if (!m) return []
    const [, pid, name, amount, suffix] = m
    if (!pid || Number(pid) <= 1 || !name || !amount || !suffix) return []
    return [{ pid: Number(pid), name: name.trim(), mb: Math.round(Number(amount) * (unit[suffix] ?? 0)) }]
  })
}

async function sweep($: any) {
  const procs = await table($)
  const found = procs.filter(p => isLeftover(p))
  if (found.length === 0) return
  const mb = found.reduce((sum, p) => sum + p.mb, 0)
  $.ui.toast(`${found.length} helper${found.length === 1 ? '' : 's'} may be left over from ended sessions (${mb} MB). /free lists compressed memory by process.`)
}

let lastSweep = -Infinity

async function refresh($: any) {
  const r = await sample($)
  if (!r) return
  const before = await read($, reading)
  await update($, reading, () => r)
  if (r.level === 'high' && before?.level !== 'high') {
    try {
      $.ui.toast('Memory is tight. /free lists what is holding it.')
    } catch {}
  }
  if (r.level === 'ok') return
  const now = await $.clock.now()
  if (now - lastSweep < SWEEP_GAP_MS) return
  lastSweep = now
  await sweep($)
}

async function listing($: any): Promise<string> {
  const list = (await holders($)).slice(0, 8)
  if (!list.length) return 'No compressed-memory readings available.'
  const lines = list.map(h => `${h.name.padEnd(17)} ${String(h.mb).padStart(5)} MB  pid ${h.pid}`)
  return ['Processes with the most compressed memory:', ...lines].join('\n')
}

export const register: Register = on => {
  let stop: (() => void) | undefined

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await $.command.register({
      name: 'free',
      description: 'List processes with the most compressed memory',
    })
    void refresh($)
    stop?.()
    const timer = $.clock.every(EVERY_MS, () => void refresh($))
    stop = () => timer.cancel()
    return started
  })

  on('command.run', { command: 'free' }, async ($, e) => {
    if (e.args?.trim()) return { text: 'Usage: /free', isTextDisplayOnly: true }
    return { text: await listing($), isTextDisplayOnly: true }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const r = await read($, reading)
    if (e.props.hasSurvey || !r) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const color = r.level === 'high' ? 'red' : r.level === 'warn' ? 'yellow' : undefined
    const hint = r.level === 'ok' ? '' : ' · /free'
    return (
      <Box>
        <Text color={color} dimColor={r.level === 'ok'}>
          Memory {r.freePct}% free · swap {r.swapGb.toFixed(1)} GB · {r.claude} Claude · {r.codex} Codex{hint}
        </Text>
      </Box>
    )
  })
}
