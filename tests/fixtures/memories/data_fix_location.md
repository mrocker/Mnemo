---
name: data_fix_location
description: data_fix scripts go in scripts/data_fix/, not migrations
metadata:
  type: feedback
  agent: codex
  modified: 2026-12-20T22:30:00+08:00
---
Why: migrations run on every deploy; data fixes run once.
How to apply: put one-off data scripts in scripts/data_fix/.
