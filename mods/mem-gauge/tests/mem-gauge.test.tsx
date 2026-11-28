import { expect, mock, test } from 'claude-code/testing'

const BAND = {
  plugin: 'mem-gauge',
  component: 'AbovePrompt',
  props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 4, bodyColumns: 100 },
} as const

// The process table: this session (500, under the shell at 400), one leftover MCP helper (601),
// and four that must survive a sweep: too young, a daemon, a render, a live parent.
const PS = [
  '  400     1 03:00:00  150000 /bin/zsh',
  '  500   400 01:00:00  300000 /home/example/.local/bin/claude',
  '  601     1 25:00     81920 node /home/example/.npm/_npx/ab/node_modules/.bin/mcp-server-github',
  '  602     1 02:00     40960 node /home/example/tools/mcp-server.js',
  '  603     1 1-00:00:00 190000 /home/example/.bun/bin/bun /home/example/tools/worker-service.cjs --daemon',
  '  604     1 30:00    500000 ffmpeg -i in.mov -c:v libx264 mcp-out.mp4',
  '  605   700 30:00     40960 node /home/example/tools/mcp.js',
  ' 3929     1 03:00:00  240000 /Applications/Google Chrome.app/Contents/Frameworks/Google Chrome Helper (Renderer).app/Contents/MacOS/Google Chrome Helper (Renderer) --type=renderer',
].join('\n')

const TOP = [
  'Processes: 650 total, 3 running',
  'PID    COMMAND          CMPRS',
  '3929   Google Chrome He 174M',
  '500    claude           125M',
  '604    ffmpeg           90M+',
  '0      kernel_task      0B',
].join('\n')

// Stands in for the system commands the gauge runs; records every kill and toast.
function host(on: any, free: number, swapMb: number, kernel: number) {
  const kills: string[] = []
  const toasts: string[] = []
  on('process.run', (_: any, e: any) => {
    const cmd = e.argv.join(' ')
    let out = ''
    if (e.argv[0] === 'kill') kills.push(e.argv[2])
    else if (cmd.startsWith('memory_pressure')) out = `System-wide memory free percentage: ${free}%\n`
    else if (cmd.includes('vm.swapusage')) out = `total = 7168.00M  used = ${swapMb.toFixed(2)}M  free = 1.00M  (encrypted)\n`
    else if (cmd.includes('pressure_level')) out = `${kernel}\n`
    else if (cmd.includes('command=')) out = PS
    else if (e.argv[0] === 'top') out = TOP
    else out = '/home/example/.local/bin/claude\nclaude\n/Applications/Codex.app/Contents/MacOS/Codex\ncodex\n/home/example/.local/bin/codex-code-mode-host\nzsh\n'
    return { value: { exitCode: 0, stdout: out, stderr: '' } }
  })
  on('ui.toast', (_: any, e: any) => {
    toasts.push(e.text)
    return { value: undefined }
  })
  mock.store(on)
  on('command.register', (_: any, e: any) => ({ value: { command: e.name } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  return { clock: mock.clock(on), kills, toasts }
}

async function start($: any, clock: any) {
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.advance(30_000) // the gauge's timer reads the host
}

async function band($: any, clock: any) {
  await start($, clock)
  return $.ui.mount({ ...BAND, surface: 'terminal' })
}

test('calm memory draws a dim line with the counts', async ($, on) => {
  const h = host(on, 60, 512, 1)
  const ui = await band($, h.clock)
  const t = await ui.find({ type: 'Text', text: /Memory/ })
  expect(t?.text).toBe('Memory 60% free · swap 0.5 GB · 2 Claude · 2 Codex')
  expect(h.kills).toEqual([])
  await ui.unmount()
})

test('heavy swap turns the line yellow and points to /free', async ($, on) => {
  const h = host(on, 52, 6084, 1)
  const ui = await band($, h.clock)
  const t = await ui.find({ type: 'Text', text: /\/free/ })
  expect(t?.props.color).toBe('yellow')
  await ui.unmount()
})

test('kernel pressure turns it red', async ($, on) => {
  const h = host(on, 40, 100, 4)
  const ui = await band($, h.clock)
  const t = await ui.find({ type: 'Text', text: /Memory/ })
  expect(t?.props.color).toBe('red')
  await ui.unmount()
})

test('heavy swap points at the leftover helper, once, and quits nothing', async ($, on) => {
  const h = host(on, 52, 6084, 1)
  await start($, h.clock)
  await h.clock.advance(60_000) // more readings inside the sweep gap
  expect(h.kills).toEqual([])
  expect(h.toasts.filter(t => t.startsWith('1 helper may be left over')).length).toBe(1)
})

test('/free lists compressed memory without taking action', async ($, on) => {
  const h = host(on, 60, 512, 1)
  await start($, h.clock)
  const { text } = await $.command.run({ command: 'free', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } })
  expect(text).toContain('Google Chrome He')
  expect(text).toContain('pid 500')
  expect(text).not.toContain('kernel_task')
  const withArgs = await $.command.run({ command: 'free', args: '1', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } })
  expect(withArgs.text).toBe('Usage: /free')
  expect(h.kills).toEqual([])
})
