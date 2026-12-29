import json
import os
import tempfile
import unittest
import unittest.mock

import trustoken_daily as daily


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}
        self.closed = False

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "json": kwargs.get("json")})
        if not self.responses:
            raise AssertionError("unexpected request")
        return self.responses.pop(0)

    def close(self):
        self.closed = True


def account():
    return daily.Account("主号", "token-abc", "")


class TrustokenDailyTests(unittest.TestCase):
    def test_parse_accounts_supports_label_token_uid(self):
        accounts = daily.parse_accounts("主号|token-abc|123\n备号|token-def|456")
        self.assertEqual(accounts[0].label, "主号")
        self.assertEqual(accounts[0].token, "token-abc")
        self.assertEqual(accounts[0].uid, "123")
        self.assertEqual(len(accounts), 2)

    def test_resolve_uid_from_self(self):
        session = FakeSession([FakeResponse({"success": True, "data": {"id": 99}})])
        resolved = daily.resolve_uid(session, account())
        self.assertEqual(resolved.uid, "99")
        self.assertEqual(session.calls[0]["url"], daily.BASE + daily.SELF_PATH)

    def test_already_checked_in_is_done(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"id": 1}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {"checked_in_today": True, "streak": 4},
                    }
                ),
                FakeResponse({"success": True, "data": {"tasks": []}}),
            ]
        )
        result = daily.run_account(account(), session=session)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "done")
        self.assertEqual(len(session.calls), 3)

    def test_full_checkin_and_task_claim(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"id": 1}}),
                FakeResponse({"success": True, "data": {"checked_in_today": False}}),
                FakeResponse({"success": True, "data": {"total_reward": 500000}}),
                FakeResponse({"success": True, "data": {"checked_in_today": True}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "title": "完成一次 AI 任务",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 250000}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "title": "完成一次 AI 任务",
                                    "status": "claimed",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
            ]
        )
        result = daily.run_account(account(), session=session)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "claimed")
        self.assertEqual(result.credit, 150)
        self.assertEqual(session.calls[2]["json"], None)
        self.assertEqual(session.calls[5]["json"], {"task_type": "daily_ai_1"})

    def test_checkin_post_without_status_change_is_failure(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"id": 1}}),
                FakeResponse({"success": True, "data": {"checked_in_today": False}}),
                FakeResponse({"success": True, "data": {"total_reward": 10}}),
                FakeResponse({"success": True, "data": {"checked_in_today": False}}),
            ]
        )
        with self.assertRaises(daily.ApiError):
            daily.run_account(account(), session=session)

    def test_task_claim_must_be_visible_in_readback(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"id": 1}}),
                FakeResponse({"success": True, "data": {"checked_in_today": True}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 5}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
            ]
        )
        result = daily.run_account(account(), session=session)
        self.assertFalse(result.ok)
        self.assertIn("回读未确认", result.message)

    def test_jsonl_has_no_token(self):
        result = daily.AccountResult(account(), True, "done", "ok", detail={"checked_in": True})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "result.jsonl")
            daily.append_jsonl(path, result)
            with open(path, encoding="utf-8") as handle:
                line = handle.readline()
        self.assertNotIn("token-abc", line)
        self.assertEqual(json.loads(line)["provider"], "trustoken")

    def test_task_gaps_recognizes_locked_and_in_progress(self):
        tasks = [
            {"task_type": "daily_ai_1", "status": "locked", "progress": 0, "target": 1},
            {"task_type": "daily_ai_5", "status": "in_progress", "progress": 2, "target": 5},
            {"task_type": "daily_ai_done", "status": "claimed", "progress": 1, "target": 1},
            {"task_type": "daily_ai_ready", "status": "claimable", "progress": 1, "target": 1},
        ]
        gaps = daily.task_gaps(tasks)
        self.assertEqual([t["task_type"] for t in gaps], ["daily_ai_1", "daily_ai_5"])

    def test_embedded_aipy_prompt_builds_messages(self):
        messages = daily.build_task_messages(
            instruction="只回复 OK", workdir="/tmp/work", today="2026-12-18"
        )
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "system")
        self.assertGreater(len(messages[0]["content"]), 30000)
        self.assertIn("<system_prompt>", messages[0]["content"])
        self.assertIn("只回复 OK", messages[1]["content"])
        self.assertIn("/tmp/work", messages[1]["content"])
        self.assertIn("2026-12-18", messages[1]["content"])

    def test_send_ai_task_full_shape(self):
        class FakePostSession:
            def __init__(self):
                self.calls = []

            def post(self, url, headers=None, json=None, timeout=None):
                self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
                return type("R", (), {"status_code": 200, "text": "data: {}\n\ndata: [DONE]\n"})()

        fake = FakePostSession()
        result = daily.send_ai_task("tok-1", session=fake)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        call = fake.calls[0]
        self.assertEqual(call["url"], daily.AI_TASK_BASE + "/chat/completions")
        headers = call["headers"]
        self.assertEqual(headers["User-Agent"], "OpenAI/Python 2.38.0")
        self.assertEqual(headers["x-aipy-task-type"], "manual")
        self.assertEqual(headers["aipy-task-depth"], "0")
        self.assertEqual(headers["aipy-task-id"], result["task_id"] + "/0.5.0")
        self.assertEqual(headers["x-aipy-task-id"], result["task_id"])
        self.assertEqual(len(result["task_id"]), 21)
        body = call["json"]
        self.assertEqual(body["model"], daily.CHEAPEST_MODEL)
        self.assertTrue(body["stream"])
        self.assertEqual(body["stream_options"], {"include_usage": True})
        self.assertEqual(len(body["messages"]), 2)

    def test_ai_task_progress_and_claim(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"checked_in_today": True}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {"task_type": "daily_ai_1", "title": "1 次", "status": "locked", "progress": 0, "target": 1},
                                {"task_type": "daily_ai_5", "title": "5 次", "status": "locked", "progress": 0, "target": 5},
                            ]
                        },
                    }
                ),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {"task_type": "daily_ai_1", "title": "1 次", "status": "claimable", "progress": 1, "target": 1},
                                {"task_type": "daily_ai_5", "title": "5 次", "status": "claimable", "progress": 5, "target": 5},
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 250000}}),
                FakeResponse({"success": True, "data": {"reward": 750000}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {"task_type": "daily_ai_1", "title": "1 次", "status": "claimed", "progress": 1, "target": 1},
                                {"task_type": "daily_ai_5", "title": "5 次", "status": "claimed", "progress": 5, "target": 5},
                            ]
                        },
                    }
                ),
            ]
        )
        sent = []

        def fake_send(token, model=daily.CHEAPEST_MODEL, **kwargs):
            sent.append((token, model))
            return {"ok": True, "status": 200, "task_id": "x"}

        os.environ["TRUSTOKEN_TASK_INTERVAL"] = "0"
        os.environ["TRUSTOKEN_TASK_WAIT"] = "5"
        os.environ["TRUSTOKEN_TASK_POLL"] = "0"
        try:
            with unittest.mock.patch.object(daily, "send_ai_task", side_effect=fake_send):
                result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        finally:
            for key in ("TRUSTOKEN_TASK_INTERVAL", "TRUSTOKEN_TASK_WAIT", "TRUSTOKEN_TASK_POLL"):
                os.environ.pop(key, None)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "claimed")
        self.assertEqual(result.credit, 200)
        self.assertEqual(len(sent), 5)
        self.assertEqual(result.detail["ai_tasks"]["attempted"], 5)
        self.assertEqual(len(result.detail["ai_tasks"]["claimed"]), 2)
        self.assertEqual(result.detail["ai_tasks"]["pending"], [])

    def test_ai_tasks_can_be_disabled(self):
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"checked_in_today": True}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {"task_type": "daily_ai_1", "status": "locked", "progress": 0, "target": 1}
                            ]
                        },
                    }
                ),
            ]
        )
        os.environ["TRUSTOKEN_AI_TASKS"] = "off"
        try:
            result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        finally:
            os.environ.pop("TRUSTOKEN_AI_TASKS", None)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "done")
        self.assertFalse(result.detail["ai_tasks"]["enabled"])
        self.assertIn("待完成", result.message)

    def test_reward_is_converted_from_quota_to_stones(self):
        self.assertEqual(daily.to_stones(500000), 100.0)
        self.assertEqual(daily.to_stones(250000), 50.0)
        self.assertEqual(daily.to_stones(0), 0.0)
        self.assertEqual(daily.to_stones(None), 0.0)
        self.assertEqual(daily._reward({"success": True, "data": {"total_reward": 500000}}), 100.0)

    def test_window_open_prefers_upstream_field(self):
        self.assertTrue(daily.window_open({"window_open": True}))
        self.assertFalse(daily.window_open({"window_open": False}))

    def test_captcha_gate_skips_signin_but_still_claims_tasks(self):
        session = FakeSession(
            [
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "checked_in_today": False,
                            "need_captcha_today": True,
                            "cycle_day": 3,
                        },
                    }
                ),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 250000}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimed",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
            ]
        )
        result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "claimed")
        self.assertEqual(result.credit, 50)
        self.assertIn("图形验证", result.message)
        self.assertEqual(result.detail["checkin"]["outcome"], "blocked")
        # 没有发起 POST /api/user/checkin
        self.assertFalse(any(call["method"] == "POST" and "checkin" in call["url"] for call in session.calls))

    def test_phone_bind_gate_skips_signin_and_claims(self):
        session = FakeSession(
            [
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "checked_in_today": False,
                            "phone_bound": False,
                            "tasks": [],
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"tasks": []}}),
            ]
        )
        result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        self.assertTrue(result.ok)
        self.assertIn("绑定手机号", result.message)
        self.assertEqual(result.detail["checkin"]["outcome"], "blocked")
        self.assertEqual(len(session.calls), 2)

    def test_window_closed_skips_signin_but_claims_tasks(self):
        session = FakeSession(
            [
                FakeResponse(
                    {
                        "success": True,
                        "data": {"checked_in_today": False, "window_open": False},
                    }
                ),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 250000}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimed",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
            ]
        )
        result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "claimed")
        self.assertIn("签到窗口", result.message)

    def test_has_settling_keeps_polling_until_claimable(self):
        tasks_settling = [
            {
                "task_type": "daily_ai_1",
                "status": "in_progress",
                "progress": 1,
                "target": 1,
            }
        ]
        self.assertTrue(daily.has_settling(tasks_settling))
        self.assertFalse(daily.has_settling([{"status": "claimable", "progress": 1, "target": 1}]))
        session = FakeSession(
            [
                FakeResponse({"success": True, "data": {"checked_in_today": True}}),
                FakeResponse({"success": True, "data": {"tasks": tasks_settling}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimable",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
                FakeResponse({"success": True, "data": {"reward": 250000}}),
                FakeResponse(
                    {
                        "success": True,
                        "data": {
                            "tasks": [
                                {
                                    "task_type": "daily_ai_1",
                                    "status": "claimed",
                                    "progress": 1,
                                    "target": 1,
                                }
                            ]
                        },
                    }
                ),
            ]
        )
        os.environ["TRUSTOKEN_TASK_WAIT"] = "5"
        os.environ["TRUSTOKEN_TASK_POLL"] = "0"
        try:
            result = daily.run_account(daily.Account("主号", "token-abc", "42"), session=session)
        finally:
            for key in ("TRUSTOKEN_TASK_WAIT", "TRUSTOKEN_TASK_POLL"):
                os.environ.pop(key, None)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, "claimed")
        self.assertEqual(result.credit, 50)
        self.assertEqual(result.detail["ai_tasks"]["attempted"], 0)
        self.assertEqual(len(result.detail["ai_tasks"]["claimed"]), 1)

    def test_status_notes_report_blacklist_and_task_gate(self):
        notes = daily.status_notes(
            {
                "blacklist": {"frozen": True, "freeze_until": "2027-01-01"},
                "task_gate": {"required": True, "passed": False, "done": 1, "need": 3},
            }
        )
        joined = "；".join(notes)
        self.assertIn("黑名单冻结", joined)
        self.assertIn("1/3", joined)


if __name__ == "__main__":
    unittest.main()
