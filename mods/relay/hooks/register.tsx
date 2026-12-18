import type { Register } from 'claude-code'

// Every turn re-reads the full conversation. Past ~160k tokens a long thread approaches
// long-context pricing cliffs and degrades recall, whereas relaying too early (e.g. 80k)
// breaks warm prompt cache and fractures short tasks.
const WARN_AT = 160_000 // tokens of context per turn: first nudge
const URGE_AT = 220_000 // second, firmer nudge

let ctx = 0
let warned = 0 // highest threshold already announced
let nudged = 0 // highest threshold already told to the model

// Keep an unwritten /relay brief in $.store per session id so it survives a restart.
type Pending = { path: string; brief: string }
const pendingKey = async ($: any) => `pending:${await $.session.id()}`
const written = async ($: any, path: string) => {
  try { return (await $.process.run(['test', '-s', path], { timeoutMs: 5000 })).exitCode === 0 } catch { return false }
}

const k = (n: number) => `${Math.round(n / 1000)}k`

function relayBrief(path: string, git: string, focus: string): string {
  return `The user asked for a handoff to a fresh session. This session now has about ${ctx ? `${k(ctx)} tokens` : 'a large context'} per turn.
Write a short Markdown handoff (under 120 lines) at ${path}.
Record the original goal, decisions made and rejected, verified results, changed file paths, branch and commit, gotchas, and the exact next step.
Record live jobs, review state, and pending approvals. Give each live job a way to check its result.
Use the Git snapshot below; refresh it if files change or a background job finishes while you write.
Keep the work local. Tell the user the handoff path so the next session can start from it.
${focus ? `Focus requested by the user: ${focus}\n` : ''}
Git snapshot:
${git}`
}

async function prepare($: any, focus: string): Promise<{ path: string; brief: string } | { error: string }> {
  const run = async (argv: string[]) => {
    try {
      const p = await $.process.run(argv, { timeoutMs: 15000 })
      return p.exitCode === 0 ? p.stdout.trim() : `(unavailable: ${argv.slice(0, 3).join(' ')} failed)`
    } catch { return `(unavailable: ${argv.slice(0, 3).join(' ')} failed)` }
  }
  const t = await run(['git', 'rev-parse', '--show-toplevel'])
  const top = t.startsWith('(unavailable') ? '' : t
  const home = await run(['sh', '-c', 'printf %s "$HOME"'])
  if (!home || !home.startsWith('/')) return { error: 'Could not find the home directory.' }
  const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-') + '-' + Math.random().toString(36).slice(2, 6)
  const repo = top ? top.split('/').pop() : 'no-repo'
  const branch = top ? await run(['git', 'branch', '--show-current']) : ''
  const safe = (v: string) => v.replace(/[^A-Za-z0-9._-]/g, '_')
  const path = `${home}/handoffs/${safe(repo || 'no-repo')}-${safe(branch || 'thread')}-${stamp}.md`
  const git = top
    ? [`repo: ${top}`, `branch: ${branch}`,
       `status:\n${(await run(['git', 'status', '--short'])) || '(clean)'}`,
       `recent commits:\n${await run(['git', 'log', '--oneline', '-10'])}`,
       `changed vs tracking branch:\n${(await run(['git', 'diff', '--stat', '@{upstream}...HEAD'])) || '(none)'}`].join('\n')
    : '(not in a git repo)'
  const dir = await $.process.run(['mkdir', '-p', `${home}/handoffs`], { timeoutMs: 5000 })
  if (dir.exitCode !== 0) return { error: 'Could not create the handoffs folder.' }
  return { path, brief: relayBrief(path, git, focus) }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'relay', description: 'Write a handoff note for a fresh session. Optional: next-session focus' })
    return next(e)
  })

  on('turn.complete', async ($, e: any, next) => {
    const r = await next(e)
    if (e.agentId || !e.usage) return r
    // e.usage sums every tool-call response in one turn; read the thread's actual context size instead.
    let size: number | undefined
    try { size = (await $.session.usage())?.context?.tokens } catch {}
    if (!size) {
      size = (e.usage.input_tokens ?? 0) + (e.usage.cache_read_input_tokens ?? 0) + (e.usage.cache_creation_input_tokens ?? 0)
    }
    if (!size) return r
    ctx = size
    const level = ctx >= URGE_AT ? URGE_AT : ctx >= WARN_AT ? WARN_AT : 0
    if (level > warned) {
      warned = level
      try {
        $.ui.toast(level === URGE_AT
          ? `Thread is ${k(ctx)} tokens per turn: each turn carries heavy context. Type /relay to hand off.`
          : `Thread is ${k(ctx)} tokens per turn. At the next stopping point, type /relay.`)
      } catch {}
    }
    return r
  })

  // Attach context on the way down (before next()) so the model sees threshold nudges and pending /relay retries.
  on('prompt.submit', async ($, e: any, next) => {
    if (e.agentId || e.turnId || /^\s*\/relay/.test(e.text ?? '') || (e.origin?.kind === 'plugin' && e.origin.name === 'relay')) {
      return next(e)
    }
    const add: string[] = []
    let retry = false
    let key = ''
    let pending: Pending | undefined
    if (!e.origin?.kind || ['composer', 'bridge', 'sdk'].includes(e.origin.kind)) {
      try { key = await pendingKey($); pending = (await $.store.get(key)) as Pending | undefined } catch {}
    }
    if (pending) {
      if (await written($, pending.path)) {
        await $.store.delete(key).catch(() => {})
      } else {
        retry = true
        add.push(`relay: the previous /relay did not write ${pending.path}. Finish that handoff first:\n${pending.brief}`)
      }
    }
    const level = ctx >= URGE_AT ? URGE_AT : ctx >= WARN_AT ? WARN_AT : 0
    const nudge = !retry && level > nudged
    if (nudge) {
      add.push(`relay: this thread uses about ${k(ctx)} tokens per turn. Skip suggesting /relay if this turn finishes the task or stops to wait for the user; otherwise suggest /relay at the next natural stopping point. Avoid re-reading large files or logs already seen.`)
    }
    if (add.length === 0) return next(e)
    const r: any = await next({ ...e, context: [...(e.context ?? []), ...add] })
    if (r?.drop === undefined) {
      if (retry) await $.store.delete(key).catch(() => {})
      if (nudge) nudged = level
    }
    return r
  })

  // Whole-log reads and render polling re-send the full thread each time. Nudge, never block.
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const r: any = await next(e)
    const cmd = String((e as any).command ?? '')
    const hint =
      /\bcat\b[^|;&]*\.(log|txt|out)\b/.test(cmd) ? 'relay: use tail -n 40 or rg to read the relevant lines of a log.'
      : /\b(sleep\s+\d|while\s+.*;\s*do)/.test(cmd) && /render|ffmpeg|remotion|blender/i.test(cmd) ? 'relay: for a long render, run it in the background and use an available background-job completion event.'
      : ''
    return hint && !(e as any).agentId && r.deny === undefined ? { ...r, context: [...(r.context ?? []), hint] } : r
  })

  on('command.run', { command: 'relay' }, async ($, e) => {
    const prep = await prepare($, e.args.trim())
    if ('error' in prep) return { text: prep.error }
    const { path, brief } = prep
    try {
      await $.store.set(await pendingKey($), { path, brief })
      for (const key of await $.store.keys()) {
        const old = (await $.store.get(key)) as Pending | undefined
        if (key.startsWith('pending:') && old?.path && await written($, old.path)) await $.store.delete(key)
      }
    } catch {}
    // Submit the brief asynchronously so /relay starts a turn instead of sitting idle.
    $.clock.after(0, () => { void $.prompt.submit({ text: brief, asUser: true }).catch(() => {}) })
    return { text: `Relay: writing ${path} for the next session.`, isTextDisplayOnly: true } as any
  })
}
