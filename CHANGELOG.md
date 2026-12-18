# Changelog

## Unreleased

- 新增每日 AI 任务补任务：按 AiPy Pro 完整任务形态补发 `/chat/completions`（内嵌 system prompt + SDK/aipy 头 + stream），轮询结算并自动领取 `daily_ai_1` / `daily_ai_5`。
- 新增环境变量 `TRUSTOKEN_AI_TASKS`、`TRUSTOKEN_TASK_INTERVAL`、`TRUSTOKEN_TASK_WAIT`、`TRUSTOKEN_TASK_POLL`、`TRUSTOKEN_AI_TASK_BASE`。

## v1.0.0 - 2026-11-24

- Added multi-account Trustoken check-in.
- Added daily task status extraction and claim verification.
- Added strict service-side readback for check-in and task claims.
- Added JSONL results, GitHub Actions, offline tests, and six-language docs.
