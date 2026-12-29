# Changelog

## v1.1.0 - 2026-12-29

- 新增每日 AI 任务补任务：按 AiPy Pro 完整任务形态补发 `/chat/completions`（内嵌 system prompt + SDK/aipy 头 + stream），轮询结算并自动领取 `daily_ai_1` / `daily_ai_5`；新增环境变量 `TRUSTOKEN_AI_TASKS`、`TRUSTOKEN_TASK_INTERVAL`、`TRUSTOKEN_TASK_WAIT`、`TRUSTOKEN_TASK_POLL`、`TRUSTOKEN_AI_TASK_BASE`。
- 签到状态门槛：读取 `window_open`（签到窗口 08:00–22:00，字段优先）、`need_captcha_today`（需网页图形验证）、`phone_bound=false`（实名认证新规需先绑手机号）、`registration_gate.locked`（新号保护期）、`frozen` / `freeze_progress` / `task_gate` / `blacklist`，命中时跳过注定被拒的签到或领取请求，并在结果中说明原因。
- 奖励单位修正：`total_reward` / `reward` / `reward_amount` 为 quota，按 `5,000 quota = 1 灵石` 换算后计入 `credit`。
- 异步结算修复：任务 `progress >= target` 但状态未到 `claimable` 时继续轮询，出现可领后自动领取（不再提前结束导致奖励跨天丢失）。
- 签到成功但奖励被冻结（`total_reward=0`）时明确提示冻结原因与所需 AI 任务数；补充本轮天数与等级提示。
- 新增离线测试：灵石换算、窗口字段、验证码/实名/窗口门槛、结算轮询、黑名单与任务门槛提示。

## v1.0.0 - 2026-11-24

- Added multi-account Trustoken check-in.
- Added daily task status extraction and claim verification.
- Added strict service-side readback for check-in and task claims.
- Added JSONL results, GitHub Actions, offline tests, and six-language docs.
