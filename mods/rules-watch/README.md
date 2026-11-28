# Rules watch

By Nick (nickdidit).

Flags literal phrases in Claude Code's Write, Edit and MultiEdit tool inputs. It shows the number of configured phrases matched, with case ignored. The check runs after the write and covers only the text passed to those tools.

Copy the [example rules list](../../examples/rules-watch.example.txt) to `~/.claude/rules-watch-private.txt` and replace the example phrases with your own. Keep one phrase per line, with `#` for comments. Keep the list outside version control. The mod stays quiet until the list exists and a write matches it.

Install in Claude Code:

```text
/plugin install rules-watch --marketplace Nick-Did-It/nickdidit-agent-kit
```
