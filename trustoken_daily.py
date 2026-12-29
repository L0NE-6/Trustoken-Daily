#!/usr/bin/env python3
"""Trustoken Daily - multi-account check-in and daily task claims."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import random
import re
import sys
import time
import urllib.parse
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

import requests

VERSION = "1.1.0"
BASE = "https://www.trustoken.cn"
DEFAULT_TIMEOUT = 20
SELF_PATH = "/api/user/self"
CHECKIN_STATUS_PATH = "/api/user/checkin/status"
CHECKIN_PATH = "/api/user/checkin"
DAILY_TASKS_PATH = "/api/user/daily_tasks/status"
DAILY_CLAIM_PATH = "/api/user/daily_tasks/claim"
# 1 元 = 500,000 quota；100 灵石 = 1 元 ⇒ 1 灵石 = 5,000 quota。
# /api/user/self 的 quota 与签到/任务奖励（total_reward / reward）都是 quota 单位。
QUOTA_PER_STONE = 5000.0
# 签到窗口：北京时间 08:00–22:00（状态里的 window_open 为权威，缺失时才按时间判断）。
CHECKIN_WINDOW_START = 8
CHECKIN_WINDOW_END = 22
LEVEL_NAMES = ("凡人", "筑基", "金丹")

# 「每日 AI 任务」= AiPy Pro 客户端的一次任务（会话）。实测只有完整任务形态的
# /chat/completions 请求才计入 daily_ai_1 / daily_ai_5 的 progress：OpenAI/Python SDK
# 头组 + aipy 任务头 + 完整 system prompt + stream(include_usage)。system prompt 从
# AiPy Pro 2.1.1 真实请求抓包提取（约 3.5 万字符），这里用 zlib+base64 内嵌保持单文件。
# 参考：MYCF711/magpie-trustoken-auth（src/aipy-remote.mjs / aipy-task-template.mjs）。
AI_TASK_BASE = os.environ.get("TRUSTOKEN_AI_TASK_BASE", "").strip() or "https://api.trustoken.cn/v1"
CHEAPEST_MODEL = "qwen3.8-flash"
TASK_ID_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
_SYSTEM_PROMPT_Z = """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
pLWtraHFQYDrR6//F93KTIQ="""
_USER_TEMPLATE_Z = """eNpdkl1rE0EUhu/3Vxxy7QfeljQg1kIQG0kjRRDK7O6kO2QzE87MNoYQWCwxAVMvVEr9aCFQITdNL22JNT/G/cqVf8GZbYill3PO
+77POZwpBpLibgtFs6Vgn6Jkgq8XHhVKVrFJpSR7FOq6uV4wOl3tdstb27Xqyye1cmWr17OKD5eykmUVHcEVfaNK1n2oCZd01qDb
rVU2Hr/SQl16Wn2+BgFvcNHm+r3tEaQuuAypowTm6p1K9dlGudrrvZZ5V+evQvN8qZAwrqRhvEC2TxSFtsAG43tQZz6V0CQdsCk4
SHXP1TyXIjgBIuVqdwV7oP2buV55RAGnWqqEMSLVq7pgd6BFjAcEgmS2bwgysBWRDQnSE4HvGnkbmVKULznKo0BsKfxAzyXvLGhc
bQ6M57LlXmaQHU8HIFUBckMxExDb10moWJ04Sk+iPHkPWkjrGrIC5OVb5LtAk734crY4OU0/T5Lhz+T4QzqeJqNBPP3699coCU+y
8CCbD9LJ+/jjKPkeprNh/O00PjtcHFzH8/5iPIuu59obXZ4nRwNtiS4P0+n4Ji37/Snu/4jf9ePpVXJ8Ec3C6GqYXZxnk/BP+NaC
m9v9P5h+3/pspX8riQtU"""

_SECRET_RE = re.compile(
    r"(?i)(authorization|new-api-user|token|access_token|refresh_token)"
    r"(\s*[:=]\s*)([^\s;,]+)"
)


class TrustokenError(Exception):
    pass


class NetworkError(TrustokenError):
    pass


class ProtocolError(TrustokenError):
    pass


class ApiError(TrustokenError):
    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        code: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Account:
    label: str
    token: str
    uid: str = ""


@dataclass
class AccountResult:
    account: Account
    ok: bool
    outcome: str
    message: str
    credit: float = 0
    detail: Dict[str, Any] = field(default_factory=dict)


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (LookupError, ValueError):
            pass


def _sanitize(text: Any, limit: int = 300) -> str:
    value = str(text).replace("\r", " ").replace("\n", " ").strip()
    value = _SECRET_RE.sub(r"\1\2[redacted]", value)
    return value[:limit]


def _split_entries(raw: str) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in re.split(r"[\r\n&]+", raw) if item.strip()]


def _clean_secret(value: str) -> str:
    text = value.strip()
    if text.lower().startswith("bearer "):
        text = text[7:].strip()
    if not text or len(text) > 4096 or any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValueError("invalid token")
    return text


def parse_accounts(raw: str, default_uid: str = "") -> List[Account]:
    accounts: List[Account] = []
    for index, entry in enumerate(_split_entries(raw), 1):
        if entry.startswith("#"):
            continue
        label = f"TRUSTOKEN-{index}"
        token = entry
        uid = default_uid
        if "|" in entry:
            parts = [part.strip() for part in entry.split("|")]
            if len(parts) >= 3:
                label, token, uid = parts[0], parts[1], parts[2]
            elif len(parts) == 2:
                label, token = parts[0], parts[1]
        try:
            token = _clean_secret(token)
        except ValueError as exc:
            raise ValueError(f"{label}: {exc}") from exc
        accounts.append(Account(label=label or f"TRUSTOKEN-{index}", token=token, uid=uid))
    return accounts


def load_accounts() -> List[Account]:
    raw = _env("TRUSTOKEN_TOKENS") or _env("TRUSTOKEN_TOKEN")
    return parse_accounts(raw, _env("TRUSTOKEN_UID")) if raw else []


def make_session(account: Account) -> requests.Session:
    session = requests.Session()
    headers = {
        "Authorization": f"Bearer {account.token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "AiPy/2.1.1",
    }
    if account.uid:
        headers["New-Api-User"] = account.uid
    session.headers.update(headers)
    return session


def _message(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("message", "msg", "error"):
            if payload.get(key):
                return _sanitize(payload[key])
    return ""


def request_json(
    session: requests.Session,
    method: str,
    path: str,
    *,
    body: Optional[Dict[str, Any]] = None,
    soft: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    url = BASE + path
    try:
        response = session.request(method, url, json=body, timeout=timeout)
    except requests.RequestException as exc:
        raise NetworkError(_sanitize(f"网络请求失败：{exc}")) from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProtocolError(f"服务端返回非 JSON（HTTP {response.status_code}）") from exc
    if not isinstance(payload, dict):
        raise ProtocolError("服务端响应不是对象")
    if not 200 <= response.status_code < 300:
        raise ApiError(
            _sanitize(f"HTTP {response.status_code}：{_message(payload) or '请求失败'}"),
            status=response.status_code,
            code=str(payload.get("code") or ""),
        )
    if not soft and payload.get("success") is False:
        raise ApiError(
            _sanitize(_message(payload) or "接口返回 success:false"),
            status=response.status_code,
            code=str(payload.get("code") or ""),
        )
    return payload


def _data(payload: Dict[str, Any]) -> Any:
    return payload.get("data") if "data" in payload else payload


def resolve_uid(session: requests.Session, account: Account) -> Account:
    if account.uid:
        return account
    payload = request_json(session, "GET", SELF_PATH)
    data = _data(payload)
    if not isinstance(data, dict):
        raise ProtocolError("/api/user/self 缺少 data")
    uid = data.get("id") or data.get("user_id")
    if uid is None or str(uid).strip() == "":
        raise ProtocolError("/api/user/self 未返回账号 id")
    return Account(account.label, account.token, str(uid))


def checkin_status(session: requests.Session) -> Dict[str, Any]:
    payload = request_json(session, "GET", CHECKIN_STATUS_PATH)
    data = _data(payload)
    if not isinstance(data, dict) or not isinstance(data.get("checked_in_today"), bool):
        raise ProtocolError("签到状态缺少布尔字段 checked_in_today")
    return data


def do_checkin(session: requests.Session) -> Dict[str, Any]:
    return request_json(session, "POST", CHECKIN_PATH, soft=True)


def daily_task_status(session: requests.Session) -> List[Dict[str, Any]]:
    payload = request_json(session, "GET", DAILY_TASKS_PATH)
    data = _data(payload)
    tasks = data.get("tasks") if isinstance(data, dict) else None
    if not isinstance(tasks, list):
        raise ProtocolError("每日任务状态缺少 data.tasks")
    return [task for task in tasks if isinstance(task, dict)]


def claim_daily_task(session: requests.Session, task_type: str) -> Dict[str, Any]:
    return request_json(
        session,
        "POST",
        DAILY_CLAIM_PATH,
        body={"task_type": task_type},
        soft=True,
    )


def task_done(task: Dict[str, Any]) -> bool:
    status = str(task.get("status") or "").lower()
    if status in ("claimed", "completed", "complete", "done"):
        return True
    if status in ("claimable", "in_progress", "locked"):
        return False
    progress = task.get("progress")
    target = task.get("target")
    try:
        return progress is not None and target is not None and float(progress) >= float(target)
    except (TypeError, ValueError):
        return False


def to_stones(quota: Any) -> float:
    """quota → 灵石（5,000 quota = 1 灵石）。"""
    try:
        value = float(quota or 0)
    except (TypeError, ValueError):
        return 0.0
    if value <= 0:
        return 0.0
    return round(value / QUOTA_PER_STONE, 2)


def _reward_raw(payload: Dict[str, Any]) -> Optional[float]:
    data = _data(payload)
    if not isinstance(data, dict):
        return None
    for key in ("total_reward", "reward", "reward_amount"):
        if key not in data:
            continue
        try:
            return float(data.get(key) or 0)
        except (TypeError, ValueError):
            continue
    return None


def _reward(payload: Dict[str, Any]) -> float:
    raw = _reward_raw(payload)
    return to_stones(raw) if raw and raw > 0 else 0.0


def beijing_hour() -> int:
    return datetime.now(timezone(timedelta(hours=8))).hour


def window_open(status: Mapping[str, Any]) -> bool:
    """签到窗口：window_open 字段优先（上游权威），缺失时按北京时间 08:00–22:00。"""
    if isinstance(status.get("window_open"), bool):
        return bool(status["window_open"])
    hour = beijing_hour()
    return CHECKIN_WINDOW_START <= hour < CHECKIN_WINDOW_END


def is_phone_bind_gate(message: Any) -> bool:
    """实名认证新规：未绑手机号时签到/领奖被拒的原话。"""
    return bool(re.search(r"绑定手机号|实名认证", str(message or "")))


def level_name(value: Any) -> str:
    try:
        index = int(value)
    except (TypeError, ValueError):
        return ""
    if 0 <= index < len(LEVEL_NAMES):
        return LEVEL_NAMES[index]
    return ""


def status_notes(status: Mapping[str, Any]) -> List[str]:
    """状态表里的门槛/冻结/黑名单提示（只读，不影响流程）。"""
    notes: List[str] = []
    blacklist = status.get("blacklist") if isinstance(status.get("blacklist"), dict) else {}
    if blacklist.get("frozen"):
        until = blacklist.get("freeze_until")
        notes.append(
            "账号已被站点黑名单冻结%s，签到奖励不可领"
            % (f"（至 {until}）" if until else "")
        )
    gate = status.get("task_gate") if isinstance(status.get("task_gate"), dict) else {}
    if gate.get("required") and gate.get("passed") is False:
        notes.append(
            "本周期任务门槛 %s/%s（未达标时签到奖励会冻结）"
            % (gate.get("done", "?"), gate.get("need", "?"))
        )
    if status.get("frozen") and not status.get("checked_in_today"):
        reason = str(status.get("block_reason") or "")
        if reason == "manual_frozen":
            notes.append("签到奖励已被管理员限制")
        elif reason:
            notes.append("签到奖励冻结：%s" % reason)
    return notes


def has_settling(tasks: Sequence[Dict[str, Any]]) -> bool:
    """进度已满但状态还没到 claimed/claimable：服务端异步结算中，需要继续等领奖。"""
    for task in tasks or []:
        if not isinstance(task, dict):
            continue
        status = str(task.get("status") or "").lower()
        if status in ("claimed", "completed", "complete", "done", "claimable"):
            continue
        try:
            target = float(task.get("target") or 0)
            progress = float(task.get("progress") or 0)
        except (TypeError, ValueError):
            continue
        if target > 0 and progress >= target:
            return True
    return False


def _task_view(tasks: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for task in tasks:
        rows.append(
            {
                "task_type": task.get("task_type"),
                "title": task.get("title"),
                "status": task.get("status"),
                "progress": task.get("progress"),
                "target": task.get("target"),
            }
        )
    return rows


def _task_env_float(name: str, default: float) -> float:
    try:
        value = float(_env(name) or default)
    except (TypeError, ValueError):
        value = default
    return max(0.0, value)


def ai_tasks_enabled() -> bool:
    """每日 AI 任务补任务开关：TRUSTOKEN_AI_TASKS=off 可关闭（只领已到手的奖励）。"""
    return _env("TRUSTOKEN_AI_TASKS").lower() not in ("0", "off", "false", "no", "none")


def _system_prompt() -> str:
    return zlib.decompress(base64.b64decode(_SYSTEM_PROMPT_Z)).decode("utf-8")


def _user_template() -> str:
    return zlib.decompress(base64.b64decode(_USER_TEMPLATE_Z)).decode("utf-8")


def task_gaps(tasks: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """未达标且还能推进的每日任务：locked = 今天还没开始（不是锁死）。"""
    gaps: List[Dict[str, Any]] = []
    for task in tasks or []:
        if not isinstance(task, dict):
            continue
        if str(task.get("status") or "").lower() not in ("in_progress", "locked"):
            continue
        try:
            progress = int(task.get("progress") or 0)
            target = int(task.get("target") or 0)
        except (TypeError, ValueError):
            continue
        if target > progress:
            gaps.append(task)
    return gaps


def new_task_id() -> str:
    return "".join(random.choice(TASK_ID_CHARS) for _ in range(21))


def build_task_messages(
    instruction: str = "只回复 OK 两个字，不要做别的事",
    workdir: Optional[str] = None,
    today: Optional[str] = None,
) -> List[Dict[str, str]]:
    workdir = workdir or os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if not today:
        today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    user = (
        _user_template()
        .replace("{{INSTRUCTION}}", instruction)
        .replace("{{TODAY}}", today)
        .replace("{{WORKDIR}}", workdir)
    )
    return [
        {"role": "system", "content": _system_prompt()},
        {"role": "user", "content": user},
    ]


def task_headers(token: str, task_id: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "OpenAI/Python 2.38.0",
        "x-stainless-lang": "python",
        "x-stainless-package-version": "2.38.0",
        "x-stainless-os": "Windows",
        "x-stainless-arch": "other:amd64",
        "x-stainless-runtime": "CPython",
        "x-stainless-runtime-version": "3.12.12",
        "x-stainless-async": "false",
        "x-stainless-retry-count": "0",
        "aipy-task-depth": "0",
        "aipy-task-id": f"{task_id}/0.5.0",
        "x-aipy-task-id": task_id,
        "x-aipy-task-type": "manual",
    }


def send_ai_task(
    token: str,
    model: str = CHEAPEST_MODEL,
    *,
    session: Optional[requests.Session] = None,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """以 AiPy 完整任务形态发一次 /chat/completions（= 一个「AI 任务」）。"""
    task_id = new_task_id()
    body = {
        "model": model,
        "messages": build_task_messages(),
        "max_tokens": 8192,
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": 0.6,
        "tools": None,
    }
    own_session = session is None
    if own_session:
        session = requests.Session()
    try:
        try:
            response = session.post(
                AI_TASK_BASE.rstrip("/") + "/chat/completions",
                headers=task_headers(token, task_id),
                json=body,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            return {"ok": False, "status": 0, "task_id": task_id, "error": _sanitize(exc)}
        status = int(getattr(response, "status_code", 0) or 0)
        text = getattr(response, "text", "") or ""
        return {
            "ok": 200 <= status < 300,
            "status": status,
            "task_id": task_id,
            "tail": _sanitize(text[-200:]),
        }
    finally:
        if own_session:
            session.close()


def claim_claimable_tasks(
    session: requests.Session,
    tasks: Sequence[Dict[str, Any]],
) -> tuple:
    """领取当前 claimable 的任务，返回 (claimed_tasks, errors, credit)。"""
    claimed_tasks: List[Dict[str, Any]] = []
    errors: List[str] = []
    credit = 0.0
    for task in tasks:
        if str(task.get("status") or "").lower() != "claimable":
            continue
        task_type = str(task.get("task_type") or "").strip()
        if not task_type:
            errors.append("可领取任务缺少 task_type")
            continue
        try:
            response = claim_daily_task(session, task_type)
            reward = _reward(response)
            if response.get("success") is not True:
                raise ApiError(_sanitize(_message(response) or "每日任务领取失败"))
            credit += reward
            claimed_tasks.append(
                {"task_type": task_type, "title": task.get("title"), "reward": reward}
            )
        except TrustokenError as exc:
            errors.append(f"{task_type}: {_sanitize(exc)}")
    return claimed_tasks, errors, credit


def run_account(
    account: Account,
    *,
    session: Optional[requests.Session] = None,
) -> AccountResult:
    owns_session = session is None
    session = session or make_session(account)
    try:
        account = resolve_uid(session, account)
        if not account.uid:
            raise ProtocolError("无法解析 New-Api-User")
        session.headers["New-Api-User"] = account.uid

        credit = 0.0
        claimed = False
        errors: List[str] = []
        notes: List[str] = []
        before = checkin_status(session)
        notes.extend(status_notes(before))
        phone_bind = before.get("phone_bound") is False
        blocked_reason = ""
        if not before["checked_in_today"]:
            gate = before.get("registration_gate") if isinstance(before.get("registration_gate"), dict) else {}
            if before.get("need_captcha_today"):
                blocked_reason = "今日签到需图形验证，请在 trustoken.cn 网页端签到一次"
            elif phone_bind:
                blocked_reason = "签到与任务奖励需先绑定手机号（实名认证新规），请到 trustoken.cn 控制台绑定"
            elif gate.get("locked"):
                try:
                    seconds = int(gate.get("remaining_seconds") or 0)
                except (TypeError, ValueError):
                    seconds = 0
                blocked_reason = "新号注册保护期（约剩 %d 分钟），暂不能签到" % max(
                    1, int(math.ceil(seconds / 60.0))
                )
            elif not window_open(before):
                blocked_reason = (
                    "未到签到窗口（每日 08:00–22:00 北京时间，现在 %d 点）" % beijing_hour()
                )

        if before["checked_in_today"]:
            checkin_detail = {"outcome": "done", "status": before}
        elif blocked_reason:
            checkin_detail = {"outcome": "blocked", "status": before, "message": blocked_reason}
            notes.append(blocked_reason)
        else:
            post_error: Optional[str] = None
            post_payload: Dict[str, Any] = {}
            try:
                post_payload = do_checkin(session)
            except TrustokenError as exc:
                post_error = _sanitize(exc)
            after = checkin_status(session)
            if not after["checked_in_today"]:
                if post_error and is_phone_bind_gate(post_error):
                    phone_bind = True
                    blocked_reason = "签到需先绑定手机号（实名认证新规）"
                    checkin_detail = {
                        "outcome": "blocked",
                        "status": after,
                        "message": blocked_reason,
                    }
                    notes.append(blocked_reason)
                else:
                    if post_error:
                        raise ApiError(f"签到提交失败，服务端仍显示未签到：{post_error}")
                    raise ApiError("签到提交返回后，服务端仍显示未签到")
            else:
                reward = _reward(post_payload)
                credit += reward
                claimed = True
                raw_reward = _reward_raw(post_payload)
                if raw_reward is not None and raw_reward <= 0:
                    freeze = before.get("freeze_progress") if isinstance(before.get("freeze_progress"), dict) else {}
                    task_gate = before.get("task_gate") if isinstance(before.get("task_gate"), dict) else {}
                    try:
                        need = max(
                            0,
                            int(task_gate.get("need") or freeze.get("need") or 0)
                            - int(task_gate.get("done") or freeze.get("done") or 0),
                        )
                    except (TypeError, ValueError):
                        need = 0
                    if str(before.get("block_reason") or "") == "manual_frozen":
                        notes.append("签到成功，但奖励发放已被管理员限制（请联系站点管理员）")
                    else:
                        notes.append(
                            "签到成功，奖励已冻结：完成 %s 个 AI 任务即可解锁"
                            % (need if need > 0 else "剩余")
                        )
                level = level_name(before.get("user_level"))
                cycle = before.get("cycle_day")
                if cycle:
                    notes.append(
                        "本轮第 %s 天%s" % (cycle, f"（{level}）" if level else "")
                    )
                checkin_detail = {
                    "outcome": "claimed",
                    "before": before,
                    "after": after,
                    "reward": reward,
                    "post_error": post_error,
                }

        tasks_before = daily_task_status(session)
        claimed_tasks: List[Dict[str, Any]] = []
        claim_errors: List[str] = []
        claim_credit = 0.0
        if phone_bind:
            notes.append("实名门槛未过，跳过每日任务领取")
        else:
            claimed_tasks, claim_errors, claim_credit = claim_claimable_tasks(
                session, tasks_before
            )
            if any(is_phone_bind_gate(message) for message in claim_errors):
                phone_bind = True
                notes.append("任务领取需先绑定手机号（站点实名认证新规）")
                claim_errors = [
                    message for message in claim_errors if not is_phone_bind_gate(message)
                ]
            errors.extend(claim_errors)
            if claim_credit:
                credit += claim_credit
                claimed = True

        tasks_after = daily_task_status(session) if claimed_tasks else tasks_before

        # 每日 AI 任务（daily_ai_1 / daily_ai_5）：未达标时按完整任务形态补发请求，
        # 再轮询结算并领取。补发失败只记录原因，不把已完成的签到/领奖算失败。
        # 进度已满但还没结算（has_settling）同样要轮询：否则晚到的奖励会跨天丢失。
        ai_task_detail: Dict[str, Any] = {}
        gaps = task_gaps(tasks_after)
        settling = has_settling(tasks_after)
        if ai_tasks_enabled() and not phone_bind and (gaps or settling):
            need = (
                max(int(task.get("target") or 0) - int(task.get("progress") or 0) for task in gaps)
                if gaps
                else 0
            )
            interval = _task_env_float("TRUSTOKEN_TASK_INTERVAL", 36.0)
            wait_seconds = _task_env_float("TRUSTOKEN_TASK_WAIT", 120.0)
            poll_interval = _task_env_float("TRUSTOKEN_TASK_POLL", 12.0)
            attempted = 0
            send_errors: List[str] = []
            for index in range(max(0, need)):
                if index:
                    time.sleep(interval)
                outcome = send_ai_task(account.token)
                if not outcome.get("ok"):
                    send_errors.append(
                        f"第 {index + 1} 个 AI 任务失败（HTTP {outcome.get('status') or 0}）"
                    )
                    break
                attempted += 1
            claimed_ai: List[Dict[str, Any]] = []
            deadline = time.monotonic() + wait_seconds
            while attempted > 0 or settling:
                tasks_after = daily_task_status(session)
                more_claimed, more_errors, more_credit = claim_claimable_tasks(
                    session, tasks_after
                )
                claimed_tasks.extend(more_claimed)
                claimed_ai.extend(more_claimed)
                errors.extend(more_errors)
                if more_credit:
                    credit += more_credit
                    claimed = True
                if more_claimed:
                    # 领取后立刻回读，确认服务端已把任务落成 claimed/completed
                    tasks_after = daily_task_status(session)
                settling = has_settling(tasks_after)
                if (not task_gaps(tasks_after) and not settling) or time.monotonic() >= deadline:
                    break
                time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
            ai_task_detail = {
                "enabled": True,
                "gaps_before": _task_view(gaps),
                "settling_before": bool(settling),
                "requested": need,
                "attempted": attempted,
                "errors": send_errors,
                "claimed": claimed_ai,
                "pending": _task_view(task_gaps(tasks_after)),
            }
        elif task_gaps(tasks_after) or has_settling(tasks_after):
            ai_task_detail = {
                "enabled": False if not phone_bind else True,
                "pending": _task_view(task_gaps(tasks_after)),
            }

        by_type = {
            str(task.get("task_type") or ""): task for task in tasks_after if isinstance(task, dict)
        }
        for item in claimed_tasks:
            task = by_type.get(str(item["task_type"]))
            if not task or not task_done(task):
                errors.append(f"{item['task_type']}: 领取后回读未确认完成")

        detail: Dict[str, Any] = {
            "checkin": checkin_detail,
            "daily_tasks_before": _task_view(tasks_before),
            "daily_tasks_after": _task_view(tasks_after),
            "claimed_tasks": claimed_tasks,
            "notes": notes,
        }
        if ai_task_detail:
            detail["ai_tasks"] = ai_task_detail

        if errors:
            return AccountResult(
                account=account,
                ok=False,
                outcome="failed",
                message="；".join(errors),
                credit=credit,
                detail=detail,
            )

        pending = task_gaps(tasks_after)
        suffix = ""
        if pending:
            suffix = "；待完成：" + "、".join(
                f"{task.get('task_type')} {task.get('progress')}/{task.get('target')}"
                for task in pending
            )
        base_message = "签到与每日任务已完成" if claimed else "服务端确认今日签到与任务状态已完成"
        if notes:
            base_message = "；".join([base_message] + notes)
        return AccountResult(
            account=account,
            ok=True,
            outcome="claimed" if claimed else "done",
            message=_sanitize(base_message + suffix),
            credit=credit,
            detail=detail,
        )
    finally:
        if owns_session:
            session.close()


def append_jsonl(path: str, result: AccountResult) -> None:
    if not path:
        return
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "provider": "trustoken",
        "label": result.account.label,
        "outcome": result.outcome,
        "ok": result.ok,
        "credit": result.credit,
        "message": _sanitize(result.message),
        "detail": result.detail,
    }
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def format_summary(results: Sequence[AccountResult]) -> str:
    lines = [f"🪙 Trustoken Daily v{VERSION}", f"账号数: {len(results)}"]
    for result in results:
        icon = "✅" if result.ok else "❌"
        lines.append(
            f"{icon} {result.account.label} · {result.outcome} · "
            f"{result.message} · credit={result.credit:g}"
        )
    lines.append(f"结果: {sum(1 for item in results if item.ok)}/{len(results)} 成功")
    return "\n".join(lines)


def _notify_enabled(results: Sequence[AccountResult]) -> bool:
    mode = _env("TRUSTOKEN_NOTIFY").lower()
    if mode in ("0", "off", "false", "none"):
        return False
    if mode in ("fail", "failure", "failed"):
        return any(not result.ok for result in results)
    return True


def _post(url: str, **kwargs: Any) -> None:
    try:
        response = requests.post(url, timeout=DEFAULT_TIMEOUT, **kwargs)
        if response.status_code >= 400:
            print(f"⚠️ 推送失败 HTTP {response.status_code}", file=sys.stderr)
    except requests.RequestException as exc:
        print(f"⚠️ 推送异常：{_sanitize(exc)}", file=sys.stderr)


def notify(text: str, results: Sequence[AccountResult]) -> None:
    if not _notify_enabled(results):
        return
    title = "Trustoken Daily 签到报告"
    pushplus = _env("PUSHPLUS_TOKEN")
    if pushplus:
        _post(
            "https://www.pushplus.plus/send",
            json={"token": pushplus, "title": title, "content": text, "template": "markdown"},
        )
    bark = _env("BARK_URL")
    if bark:
        _post(bark.rstrip("/"), json={"title": title, "body": text})
    serverchan = _env("SERVERCHAN_SENDKEY")
    if serverchan:
        _post(f"https://sctapi.ftqq.com/{serverchan}.send", data={"title": title, "desp": text})
    wxpusher = _env("WXPUSHER_APP_TOKEN")
    wx_uids = [item.strip() for item in re.split(r"[,;]", _env("WXPUSHER_UID")) if item.strip()]
    if wxpusher and wx_uids:
        _post(
            "https://wxpusher.zjiecode.com/api/send/message",
            json={
                "appToken": wxpusher,
                "content": text,
                "summary": title,
                "contentType": 1,
                "uids": wx_uids,
            },
        )
    wecom = _env("WECOM_WEBHOOK")
    if wecom:
        _post(wecom, json={"msgtype": "markdown", "markdown": {"content": text}})
    dingtalk = _env("DINGTALK_WEBHOOK")
    if dingtalk:
        secret = _env("DINGTALK_SECRET")
        url = dingtalk
        if secret:
            timestamp = str(int(time.time() * 1000))
            string_to_sign = f"{timestamp}\n{secret}"
            sign = base64.b64encode(
                hmac.new(secret.encode(), string_to_sign.encode(), hashlib.sha256).digest()
            ).decode()
            separator = "&" if "?" in url else "?"
            url += f"{separator}timestamp={timestamp}&sign={urllib.parse.quote(sign)}"
        _post(url, json={"msgtype": "markdown", "markdown": {"title": title, "text": text}})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Trustoken multi-account daily check-in")
    parser.add_argument("--only", type=int, default=0, help="only run the 1-based account index")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument(
        "--jsonl",
        default=os.getenv("TRUSTOKEN_JSONL") or "trustoken_results.jsonl",
        help="append one JSON object per account",
    )
    parser.add_argument("--version", action="version", version=VERSION)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        accounts = load_accounts()
    except ValueError as exc:
        print(f"❌ 账号配置错误：{_sanitize(exc)}", file=sys.stderr)
        return 2
    if args.only:
        if args.only < 1 or args.only > len(accounts):
            print(f"❌ --only 超出范围：{args.only}", file=sys.stderr)
            return 2
        accounts = [accounts[args.only - 1]]
    if not accounts:
        print("❌ 未配置 TRUSTOKEN_TOKENS 或 TRUSTOKEN_TOKEN", file=sys.stderr)
        return 2

    results: List[AccountResult] = []
    for account in accounts:
        try:
            result = run_account(account)
        except Exception as exc:
            result = AccountResult(
                account=account,
                ok=False,
                outcome="failed",
                message=_sanitize(exc),
            )
        results.append(result)
        append_jsonl(args.jsonl, result)

    summary = format_summary(results)
    print("\n" + summary)
    if not args.no_notify:
        notify(summary, results)
    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
