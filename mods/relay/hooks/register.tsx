import type { Register } from 'claude-code'

// Read the usage fields the latest turn returned. /relay prepares a local handoff.
const WARN_AT = 80_000 // tokens of context per turn: first nudge
const URGE_AT = 150_000 // second, firmer nudge

let ctx = 0
let warned = 0 // highest threshold already announced
let nudged = 0 // highest threshold already told to the model

const k = (n: number) => `${Math.round(n / 1000)}k`

function relayBrief(path: string, git: string, focus: string): string {
  return `The user asked for a handoff to a fresh session. This session now has about ${k(ctx)} tokens of context.
Write a short Markdown handoff at ${path}.
Record the original goal, decisions, verified results, file paths, branch and commit, and exact next step.
Record live jobs, review state and pending approvals. Give each job a way to check its result.
Use the Git snapshot below. Refresh it if files change or a job finishes while you write.
Keep the work local. Ask the user to open the next session and have it read this note.
${focus ? `Focus requested by the user: ${focus}\n` : ''}
Git snapshot:
${git}`
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'relay', description: 'Prepare a handoff note for a fresh session. Optional: next-session focus' })
    return next(e)
  })

  on('turn.complete', async ($, e: any, next) => {
    const r = await next(e)
    if (e.agentId) return r
    const u = e.usage
    if (!u) return r
    ctx = (u.input_tokens ?? 0) + (u.cache_read_input_tokens ?? 0) + (u.cache_creation_input_tokens ?? 0)
    const level = ctx >= URGE_AT ? URGE_AT : ctx >= WARN_AT ? WARN_AT : 0
    if (level > warned) {
      warned = level
      try {
        $.ui.toast(level === URGE_AT
          ? `Thread is ${k(ctx)} tokens per turn: each turn carries more context. Type /relay to prepare a handoff.`
          : `Thread is ${k(ctx)} tokens per turn. When you reach a stopping point, type /relay.`)
      } catch {}
    }
    return r
  })

  // Tell the model too (one short line), so it can suggest /relay at a natural break.
  on('prompt.submit', async ($, e, next) => {
    const r: any = await next(e)
    const level = ctx >= URGE_AT ? URGE_AT : ctx >= WARN_AT ? WARN_AT : 0
    if (r?.drop === undefined && !(e as any).agentId && level > nudged && !/^\s*\/relay/.test(e.text ?? '')) {
      nudged = level
      return { ...r, context: [...(r.context ?? []), `relay: this thread uses about ${k(ctx)} tokens per turn. At the next natural stopping point, suggest the user type /relay. Avoid re-reading large files or logs already seen.`] }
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
    const run = async (argv: string[]) => {
      try {
        const p = await $.process.run(argv, { timeoutMs: 15000 })
        return p.exitCode === 0 ? p.stdout.trim() : `(unavailable: ${argv.slice(0, 3).join(' ')} failed)`
      } catch { return `(unavailable: ${argv.slice(0, 3).join(' ')} failed)` }
    }
    const t = await run(['git', 'rev-parse', '--show-toplevel'])
    const top = t.startsWith('(unavailable') ? '' : t
    const home = await run(['sh', '-c', 'printf %s "$HOME"'])
    if (!home || !home.startsWith('/')) return { text: 'Could not find the home directory.' }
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
    if (dir.exitCode !== 0) return { text: 'Could not create the handoffs folder.' }
    return { text: `Preparing ${path} for the next session.`, context: [relayBrief(path, git, e.args.trim())] } as any
  })
}
