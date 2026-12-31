# Demo app (BROKEN ON PURPOSE -- NEVER DEPLOY)

Small local Python server used as a training and test fixture for `red-team-local` and `two_account_check.py`.

It binds strictly to `127.0.0.1`, stores made-up records in memory, and uses two fictional test login fixtures (`alice@example.com` and `bob@example.com`, held in memory for local testing only). Several common pre-launch mistakes are built in on purpose so you can see how the scanners, local model, and two-account check behave on real code.

## Run locally

```bash
python3 tools/red-team-local/examples/demo-app/app.py --port 8787
```

It prints test `Cookie` headers for Alice (Account A) and Bob (Account B) on startup.
