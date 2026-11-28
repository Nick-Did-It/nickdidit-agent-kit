import type { Register } from 'claude-code'

async function describe($: any): Promise<string | undefined> {
  const git = (args: string[]) => $.process.run(['git', ...args], { timeoutMs: 5000 })
  const status = await git(['status', '--porcelain'])
  if (status.exitCode !== 0) return undefined
  const branch = (await git(['branch', '--show-current'])).stdout.trim() || 'detached HEAD'
  const changed = status.stdout.split('\n').filter(Boolean).length
  const ab = await git(['rev-list', '--left-right', '--count', '@{upstream}...HEAD'])
  const parts = [`On ${branch}`]
  parts.push(changed === 0 ? 'nothing unsaved' : `${changed} file${changed === 1 ? '' : 's'} changed, not committed`)
  if (ab.exitCode !== 0) parts.push('no upstream comparison')
  else {
    const [behind, ahead] = ab.stdout.trim().split(/\s+/).map(Number)
    if (ahead) parts.push(`${ahead} commit${ahead === 1 ? '' : 's'} ahead of the local upstream ref`)
    if (behind) parts.push(`${behind} behind the local upstream ref`)
    if (!ahead && !behind) parts.push('matches the local upstream ref')
  }
  return parts.join(' · ')
}

async function refresh($: any) {
  $.ui.status(await describe($).catch(() => undefined))
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const r = await next(e)
    void refresh($)
    $.clock.every(30_000, () => void refresh($))
    return r
  })

  on('tool.call', async ($, e, next) => {
    const r = await next(e)
    if (['Bash', 'Write', 'Edit', 'MultiEdit', 'NotebookEdit'].includes(e.tool)) void refresh($)
    return r
  })
}
