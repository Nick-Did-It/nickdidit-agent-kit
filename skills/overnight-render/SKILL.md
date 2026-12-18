---
name: overnight-render
description: Keep an authorized macOS render or other long local job running with caffeinate after the terminal closes.
disable-model-invocation: true
metadata:
  author: Nick
---

# Overnight render

By Nick (nickdidit).

1. Confirm the exact command, working directory, and output path. Use an unattended command that can run without prompts. Check that it can write to the target and has room for its output. If the job compares against or packs inputs that another session might update while this job waits in a queue, have the script read those inputs when its step runs rather than copying them at launch. Run `pmset -g batt` to check power. Ask the user to connect power if the Mac is on battery.
2. From the job's working directory, use Bash to create a unique run directory and detach the command. Replace the command and arguments on the `nohup` line with the actual job. For several steps, wrap them in a script first.

   ```bash
   run_dir=$(mktemp -d "${TMPDIR:-/tmp}/overnight-render.XXXXXX") || exit 1
   bash -c '
     set -m
     run_dir=$1
     shift
     nohup caffeinate -dimsu "$@" </dev/null >"$run_dir/job.log" 2>&1 &
     printf "%s\n" "$!" >"$run_dir/job.pid"
   ' bash "$run_dir" your-command --your-argument
   printf 'Run directory: %s\n' "$run_dir"
   ```

3. Check that `ps -o pid=,pgid=,stat=,command= -p "$(cat "$run_dir/job.pid")"` shows the expected wrapper and that its process group ID matches its PID. Read the end of `job.log` for progress and check `pmset -g assertions` for the caffeinate assertion. If you run a local render queue that pauses concurrent jobs with `SIGSTOP` (`ps` stat `T`), a stopped job is waiting its turn rather than stuck; do not kill or manually resume it. For a job that already exited, check its log and output for completion.
4. Report the run directory, log, output path, and how to stop the job. If the user asks to stop it, check the PID, group, and command again. When they still match the live run, use `kill -TERM -- "-$(cat "$run_dir/job.pid")"` to signal the group. Keep the Mac powered and the lid open during the job.
5. Use the host's completion event when available. When the job exits, check its output and report the result. Move any log the user wants to retain to a lasting location.
