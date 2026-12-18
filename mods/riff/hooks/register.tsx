import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'
import type { Direction, RiffState } from '../types'

const PANE = 'riff'
const state = atom({ plugin: 'riff', key: 'riff' } as const, { brief: '', directions: [], status: 'idle' } as RiffState, { shape: 'riff-1' })

const LENSES = [
  { name: 'Safe bet', ask: 'the clearest, most commercially reliable direction a client would approve fast' },
  { name: 'Bold swing', ask: 'an unexpected, high-contrast direction that stops a scroll; take a real creative risk' },
  { name: 'Heart', ask: 'the most emotional, story-first direction built around one human or character moment' },
]

const SYSTEM = `You are a creative director pitching one direction on a brief.
Rules: no real person's likeness without consent; no invented testimonials or unsupported claims.
Format, plain text, under 140 words:
TITLE: <3-6 words>
LOGLINE: <one sentence>
LOOK: <palette, lens, texture, references by style not by artist name>
SHOTS: <3-5 numbered beats>
WHY: <one sentence on why it fits the brief>`

async function pitch($: any, brief: string, l: (typeof LENSES)[number]): Promise<Direction> {
  const r: any = await $.model.complete({
    model: 'sonnet',
    system: SYSTEM,
    prompt: `Brief:\n${brief}\n\nPitch ${l.ask}. Keep it sharply distinct from the other two lenses.`,
  } as any).catch((err: unknown) => ({ isAnswered: false, reason: String(err) }))
  return { name: l.name, text: r.isAnswered ? r.text.trim() : `(no answer: ${r.reason})` }
}

async function runRiff($: any, raw: string): Promise<{ text: string; full: string }> {
  let brief = raw.trim()
  if (!brief) return { text: 'Usage: /riff <brief text or path to brief file>', full: 'No brief given.' }
  if (!/\s/.test(brief) && !brief.startsWith('/') && !brief.split('/').includes('..')) {
    try {
      const top = (await $.process.run(['git', 'rev-parse', '--show-toplevel'])).stdout.trim()
      if (top) brief = String(await $.fs.read(`${top}/${brief}`))
    } catch {}
  }
  await update($, state, () => ({ brief, directions: [], status: 'thinking' as const }))
  void $.ui.open({ id: PANE, title: 'Riff: three directions' })
  const directions = await Promise.all(LENSES.map(l => pitch($, brief, l)))
  await update($, state, () => ({ brief, directions, status: 'done' as const }))
  return {
    text: 'Three directions are in the Riff pane. Pick one or combine them.',
    full: `Three directions for the brief, shown side by side. Ask the user to pick or mix before building:\n\n${directions.map(d => `## ${d.name}\n${d.text}`).join('\n\n')}`,
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: 'riff',
      description: 'Generate three contrasting creative directions (Safe bet, Bold swing, Heart) for a brief and display them side by side. Use before building an ad, video, storyboard, character, or design concept when no direction is locked yet.',
      inputSchema: { type: 'object', properties: { brief: { type: 'string', description: 'The brief text, or a repo path to the brief file' } }, required: ['brief'] },
    })
    await $.command.register({ name: 'riff', description: 'Pitch three contrasting creative directions side by side. Args: brief text or path' })
    return next(e)
  })

  on('command.run', { command: 'riff' }, async ($, e) => {
    const r = await runRiff($, e.args)
    return { text: r.text, context: [r.full] } as any
  })

  on('tool.call', { tool: 'mcp__riff__riff' }, async ($, e) => {
    const r = await runRiff($, String((e as any).brief ?? ''))
    return { result: r.full } as any
  })

  // Hint when the user asks for ideas or concepts so the model offers or runs a riff.
  // Attach context before next() so the prompt carries it into the turn.
  on('prompt.submit', async ($, e: any, next) => {
    if (!e.agentId && !/^\s*\/riff\b/.test(e.text ?? '') && /\b(ideas?|concepts?|directions?|brainstorm|pitch(es)?|angles?|treatments?)\b/i.test(e.text ?? '') && (e.text?.length ?? 0) > 30) {
      return next({
        ...e,
        context: [...(e.context ?? []), 'riff: the user may want distinct creative options. If this is a creative brief with no direction chosen yet, call mcp__riff__riff before building.'],
      })
    }
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const s = await read($, state)
    if (s.status === 'idle') return <Text dimColor>Type /riff followed by a brief.</Text>
    if (s.status === 'thinking') return <Text dimColor>Pitching three directions…</Text>
    const wide = (e.viewport?.columns ?? 120) >= 100
    return (
      <Box flexDirection={wide ? 'row' : 'column'} gap={1}>
        {s.directions.map(d => (
          <Box key={d.name} flexDirection="column" flexGrow={1} borderStyle="round" paddingX={1}>
            <Text bold>{d.name}</Text>
            <Text>{d.text}</Text>
          </Box>
        ))}
      </Box>
    )
  })
}
