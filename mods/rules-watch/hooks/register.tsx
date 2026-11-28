import type { Register } from 'claude-code'

const LIST = '.claude/rules-watch-private.txt'

export const register: Register = on => {
  on('tool.call', async ($, e, next) => {
    const result = await next(e)
    if (result.deny !== undefined || result.isError || !['Write', 'Edit', 'MultiEdit'].includes(e.tool)) return result

    const input = e as { content?: string; new_string?: string; edits?: { new_string?: string }[] }
    const text = [input.content, input.new_string, ...(input.edits ?? []).map(edit => edit.new_string)]
      .filter(Boolean).join('\n').toLowerCase()
    if (!text) return result

    const home = await $.process.run(['sh', '-c', 'printf %s "$HOME"'], { timeoutMs: 5000 })
    if (home.exitCode !== 0 || !home.stdout.startsWith('/')) return result

    let rules: string
    try {
      rules = String(await $.fs.read(`${home.stdout}/${LIST}`))
    } catch {
      return result
    }
    const phrases = new Set(rules.split(/\r?\n/).map(line => line.trim().toLowerCase())
      .filter(line => line && !line.startsWith('#')))
    const matches = [...phrases].filter(phrase => text.includes(phrase)).length
    if (matches === 0) return result

    $.ui.toast(`Rules watch found ${matches} matching local rule(s) in the editor write. Review the change before sharing.`)
    return result
  })
}
