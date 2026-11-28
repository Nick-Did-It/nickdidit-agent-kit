import type { Register } from 'claude-code'

async function buildHandoff($: any, scope: string): Promise<string> {
  if (!scope.trim()) return 'Usage: /review-handoff <scope in your own words>'

  const run = (argv: string[]) => $.process.run(argv, { timeoutMs: 20_000 })
  const git = (...args: string[]) => run(['git', ...args])
  const top = await git('rev-parse', '--show-toplevel')
  if (top.exitCode !== 0) return 'Run /review-handoff inside a Git working tree.'

  const [branch, head, remoteBase, status] = await Promise.all([
    git('branch', '--show-current'),
    git('rev-parse', 'HEAD'),
    git('symbolic-ref', '--quiet', 'refs/remotes/origin/HEAD'),
    git('status', '--short'),
  ])
  if ([branch, head, status].some(r => r.exitCode !== 0)) return 'Could not read the branch, commit, or working-tree status.'
  const candidates = [remoteBase.stdout.trim(), 'refs/heads/main', 'refs/heads/master'].filter(Boolean)
  let base = ''
  for (const ref of candidates) {
    const commit = await git('merge-base', ref, 'HEAD')
    if (commit.exitCode === 0) {
      base = commit.stdout.trim()
      break
    }
  }
  if (!base) return 'Could not find a common commit with the default branch. Use the handoff notes guide to record the intended base.'

  const [log, diff, local] = await Promise.all([
    git('log', '--oneline', `${base}..HEAD`),
    git('diff', '--no-ext-diff', '--no-textconv', base, 'HEAD'),
    git('diff', '--no-ext-diff', '--no-textconv', 'HEAD'),
  ])
  if ([log, diff, local].some(r => r.exitCode !== 0)) return 'Could not collect a complete Git diff.'

  const dir = await run(['mktemp', '-d', '/tmp/review-handoff.XXXXXX'])
  if (dir.exitCode !== 0) return 'Could not create a private temporary folder.'
  const out = `${dir.stdout.trim()}/review.md`
  const doc = [
    '# Independent review', '',
    'Review the diff against the written scope and follow the repository instructions.',
    'Work read-only. Report defects with file and line, expected behavior, and how you checked it.',
    'List the checks you ran, what they prove, and any remaining gaps.', '',
    '## Scope', scope.trim(), '',
    '## Git state',
    `Branch: ${branch.stdout.trim() || 'detached HEAD'}`,
    `Head: ${head.stdout.trim()}`,
    `Comparison base: ${base}`,
    'Status (untracked paths are listed without their contents):',
    status.stdout.trimEnd() || '(clean)', '',
    '## Commits', log.stdout.trimEnd() || '(none)', '',
    '## Committed diff', diff.stdout.trimEnd() || '(none)', '',
    '## Tracked local diff', local.stdout.trimEnd() || '(none)', '',
  ].join('\n')
  await $.fs.write(out, doc)
  return `Review bundle saved to ${out}. Inspect the comparison base and contents before sharing. Copy it to a lasting location if you need to keep it.`
}

const reminded = new Set<string>()

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await $.command.register({
      name: 'review-handoff',
      description: 'Save the branch diff and written scope to a private local file',
      argumentHint: '<scope in your own words>',
    })
    return result
  })

  on('command.run', { command: 'review-handoff' }, async ($, e) => ({
    text: await buildHandoff($, e.args),
    isTextDisplayOnly: true,
  }))

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const result = await next(e)
    if (/\bgit\s+commit\b/.test(String(e.command ?? '')) && result.deny === undefined && !result.isError) {
      const branch = (await $.process.run(['git', 'branch', '--show-current'])).stdout.trim()
      if (branch && !/^(main|master|develop)$/.test(branch) && !reminded.has(branch)) {
        reminded.add(branch)
        return { ...result, context: [...(result.context ?? []), 'Check whether this change needs independent review. The user can run /review-handoff to prepare a local review bundle.'] }
      }
    }
    return result
  })
}
