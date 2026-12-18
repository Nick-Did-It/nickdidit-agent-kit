export type Direction = { name: string; text: string }
export type RiffState = { brief: string; directions: Direction[]; status: 'idle' | 'thinking' | 'done' }

declare module 'claude-code' {
  interface PluginState {
    riff: { riff: Shaped<RiffState> }
  }
}
