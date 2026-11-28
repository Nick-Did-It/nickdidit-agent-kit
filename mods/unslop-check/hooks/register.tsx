import type { Register } from 'claude-code'

const QUICK: [RegExp, string][] = [
  [/—|–/g, 'em/en dash (rule 13)'],
  [/\b(additionally|crucial|delve|enduring|enhance|fostering|garner|interplay|intricate|pivotal|showcase|tapestry|testament|underscore|vibrant)\b/gi, 'AI vocabulary (rule 7)'],
  [/\b(serves as|stands as|boasts)\b/gi, 'fancy "is" (rule 8)'],
  [/\bnot (just|only) [^.]{1,40}, but\b/gi, '"not just X, but Y" (rule 9)'],
  [/[“”‘’]/g, 'curly quotes (rule 19)'],
  [/\b(I hope this helps|Let me know if|Certainly!|Of course!|Great question)\b/gi, 'chatbot phrase (rule 20)'],
  [/\b(in order to|due to the fact that|it is important to note)\b/gi, 'filler (rule 23)'],
  [/\b(utilize|leverage|facilitate|numerous)\b/gi, 'plain word (rule 31)'],
]

function quickFlags(draft: string): string[] {
  const out: string[] = []
  for (const [re, label] of QUICK) {
    const m = draft.match(re)
    if (m) out.push(`${label}: ${m.length}x (${[...new Set(m)].slice(0, 4).join(', ')})`)
  }
  return out
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await $.command.register({
      name: 'unslop-check',
      description: 'Flag common prose patterns in pasted writing',
      argumentHint: '<draft text>',
    })
    return result
  })

  on('command.run', { command: 'unslop-check' }, async ($, e) => {
    const draft = e.args.trim()
    if (!draft) return { text: 'Usage: /unslop-check <draft text>', isTextDisplayOnly: true }
    const flags = quickFlags(draft)
    return {
      text: flags.length ? flags.join('\n') : 'No matches for the quick checks.',
      isTextDisplayOnly: true,
    }
  })

  on('tool.call', async ($, e, next) => {
    const result = await next(e)
    if (!['Write', 'Edit'].includes(e.tool) || result.deny !== undefined || result.isError) return result
    const input = e as { file_path?: string; content?: string; new_string?: string }
    if (!/\.mdx?$/i.test(input.file_path ?? '')) return result
    const flags = quickFlags(input.content ?? input.new_string ?? '')
    if (flags.length > 0) $.ui.toast(`Unslop check: ${flags[0]}${flags.length > 1 ? ` (+${flags.length - 1})` : ''}`)
    return result
  })
}
