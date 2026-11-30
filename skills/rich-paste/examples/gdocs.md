# 🚀 Deploy Report

**Bold title text**, *italics*, normal text, and ~~a struck-through note~~ all in one line. ✅

Links: [Slack](https://slack.com) and [pi docs](https://agentskills.io/specification).

> A quoted line for context. 🧠

- **Passed:** 128 checks
- *Flaky:* 2 checks
  - retried `deploy/api` once
- ~~Blocked:~~ 0 checks

1. Roll out `deploy/api`
2. Watch the **error rate**
3. Page the on-call if it climbs

| Service | Status | Latency |
|---|---|---|
| api | ✅ healthy | **12ms** |
| worker | ⚠️ degraded | *340ms* |
| cron | ❌ down | ~~n/a~~ |

Inline `code` and a block:

```
kubectl rollout status deploy/api
```

The rollback command is ||gated until the incident is public||.
