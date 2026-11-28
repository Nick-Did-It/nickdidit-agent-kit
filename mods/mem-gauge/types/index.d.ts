export type Level = 'ok' | 'warn' | 'high'
export type Reading = { freePct: number; swapGb: number; claude: number; codex: number; level: Level }
// One process holding memory, as /free lists it. `mb` is compressed memory.
export type Holder = { pid: number; name: string; mb: number }

declare module 'claude-code' {
  interface PluginState {
    'mem-gauge': { reading: Reading | null }
  }
}
