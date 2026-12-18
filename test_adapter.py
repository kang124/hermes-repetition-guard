"""Offline public API contracts. Run with python -m unittest -v test_adapter."""

from __future__ import annotations

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

from local_adapter import VerifiedStep, render_steps

HERE = Path(__file__).resolve().parent
SPEC = spec_from_file_location(
    "tested_repetition_guard",
    HERE / "__init__.py",
    submodule_search_locations=[str(HERE)],
)
plugin = module_from_spec(SPEC)
sys.modules[SPEC.name] = plugin
SPEC.loader.exec_module(plugin)
history = plugin.history

A = "A lantern rises."
REPEAT = " ".join([A] * 7)
MODEL = "deepseek-v4-pro"


def ctx(n, model=MODEL, session="offline"):
    return dict(
        provider="custom",
        model=model,
        base_url="https://api.deepseek.com/v1",
        api_mode="chat_completions",
        session_id=session,
        api_request_id=str(n),
    )


def request(messages=(), model=MODEL):
    return dict(model=model, messages=list(messages))


def reply(n, text=REPEAT):
    calls = [
        dict(
            id=f"batch-{n}-{i}",
            type="function",
            function=dict(name="synthetic", arguments='{"n": 1}'),
        )
        for i in (0, 1)
    ]
    message = dict(
        role="assistant",
        content="Unchanged visible text.",
        reasoning=text,
        reasoning_content=text,
        tool_calls=calls,
    )
    return dict(
        model=MODEL,
        choices=[dict(finish_reason="tool_calls", message=message)],
        usage={"completion_tokens": 77},
    )


def echo(r):
    m = r["choices"][0]["message"]
    return [m] + [
        dict(role="tool", tool_call_id=c["id"], content="simulated")
        for c in reversed(m["tool_calls"])
    ]


def middleware(mode=None):
    created = {}

    def install(kind, callback):
        created[kind] = callback

    context = SimpleNamespace(
        register_middleware=install,
        get_config=lambda key, d: mode if mode is not None else d,
    )
    plugin.register(context)
    return created["llm_execution"]


class Contracts(unittest.TestCase):
    def setUp(self):
        with history._lock:
            history._windows.clear()

    def test_default_observation_records_raw_echo_only(self):
        run = middleware()
        q = request()
        r = reply(1)
        with self.assertLogs(plugin.logger, level="INFO") as logs:
            self.assertIs(run(q, lambda _: r, **ctx(1)), r)
        self.assertNotIn(A, str(logs.output))
        self.assertEqual(history.view("offline")["steps"], 0)
        run(request(echo(r)), lambda _: None, **ctx(2))
        self.assertEqual(history.view("offline")["steps"], 1)

    def test_all_admitted_models_new_only_and_filter_both_aliases(self):
        for model in ("deepseek-v4-pro", "deepseek-flash", "deepseek-v4-flash"):
            q = request(echo(reply(0)), model)
            q["messages"].append(dict(role="user", content=REPEAT))
            original = deepcopy(q)
            answer = reply(1)
            answer["model"] = model
            original_answer = deepcopy(answer)
            send = Mock(return_value=answer)
            out = middleware("fold")(q, send, **ctx(1, model))
            send.assert_called_once()
            self.assertIs(send.call_args.args[0], q)
            self.assertEqual(q, original)
            self.assertEqual(answer, original_answer)
            expected = deepcopy(answer)
            expected["choices"][0]["message"].update(reasoning=A, reasoning_content=A)
            self.assertEqual(out, expected)
            self.assertIsNot(out, answer)

    def test_echo_is_one_vote_even_on_retry(self):
        run = middleware("fold")
        r = run(request(), lambda _: reply(1), **ctx(1))
        callback = request(echo(r))
        run(callback, lambda _: None, **ctx(1))
        self.assertEqual(history.view("offline")["steps"], 0)
        for _ in range(2):
            run(callback, lambda _: None, **ctx(2))
        self.assertEqual(history.view("offline")["steps"], 1)

    def test_partial_or_mutated_receipt_cannot_confirm(self):
        for idx in range(4):
            session = f"session-{idx}"
            run = middleware("fold")
            r = run(request(), lambda _: reply(idx), **ctx(1, session=session))
            rows = echo(r)
            if idx == 0:
                rows.pop()
            elif idx == 1:
                rows[-1]["tool_call_id"] = rows[1]["tool_call_id"]
            elif idx == 2:
                rows[0]["tool_calls"][0]["function"]["arguments"] = "{}"
            else:
                rows[0]["reasoning_content"] = "changed"
            run(request(rows), lambda _: None, **ctx(2, session=session))
            self.assertEqual(history.view(session)["steps"], 0)

    def test_signed_or_ambiguous_fields_are_passed_through(self):
        for index in range(8):
            r = reply(index)
            choice = r["choices"][0]
            m = choice["message"]
            if index == 0:
                m["reasoning_details"] = [{"signature": "synthetic"}]
            elif index == 1:
                m["tool_calls"][0]["function"]["thought_signature"] = "synthetic"
            elif index == 2:
                m["tool_calls"][1]["extra_content"] = {
                    "google": {"thought_signature": "synthetic"}
                }
            elif index == 3:
                m["reasoning"] = "different"
            elif index == 4:
                m["content"] = [{"type": "text", "text": A}]
            elif index == 5:
                choice["finish_reason"] = "length"
            elif index == 6:
                choice["finish_reason"] = "stop"
            else:
                r["_runaway_repetition"] = True
            self.assertIs(middleware("fold")(request(), lambda _: r, **ctx(index)), r)

    def test_off_route_or_missing_identity(self):
        for fields in (
            {"provider": "other"},
            {"session_id": ""},
            {"api_request_id": ""},
            {"base_url": "https://api.deepseek.com.example.org/v1"},
            {"api_mode": "responses"},
        ):
            r = reply(3)
            self.assertIs(
                middleware("fold")(request(), lambda _: r, **{**ctx(1), **fields}), r
            )

    def test_provider_exception_propagates_once(self):
        cb = Mock(side_effect=TimeoutError("synthetic"))
        with self.assertRaises(TimeoutError):
            middleware("fold")(request(), cb, **ctx(1))
        cb.assert_called_once()

    def test_plugin_fault_does_not_retry_or_log_user_text(self):
        for name in ("begin", "incoming"):
            r = reply(3)
            send = Mock(return_value=r)
            with (
                patch.object(history, name, side_effect=ValueError(REPEAT)),
                self.assertLogs(plugin.logger) as logs,
            ):
                self.assertIs(middleware("fold")(request(), send, **ctx(name)), r)
            self.assertNotIn(A, str(logs.output))
            send.assert_called_once()

    def test_late_reply_cannot_replace_newer_pending(self):
        a = history.begin(request(), ctx(1))
        b = history.begin(request(), ctx(2))
        newer, _ = history.incoming(request(), reply(2), b)
        old = reply(1)
        self.assertIs(history.incoming(request(), old, a)[0], old)
        history.begin(request(echo(newer)), ctx(3))
        self.assertEqual(history.view("offline")["steps"], 1)

    def test_quiet_recovery_and_longer_relapse_windows(self):
        scan = history._HistoryBursts()
        self.assertEqual(scan.clean(REPEAT), A)
        for expected in (10, 20, 40, 40):
            for _ in range(5):
                scan.clean("We have one new result.")
            self.assertEqual(list(scan.states.values()), [(0, expected, expected)])
            scan.clean(REPEAT)
        for _ in range(45):
            scan.clean("We have one new result.")
        self.assertFalse(scan.states)

    def test_detached_local_view_and_prefix(self):
        steps = [VerifiedStep(REPEAT), VerifiedStep(REPEAT, True)]
        old = deepcopy(steps)
        result = render_steps(steps)
        self.assertEqual(result, [REPEAT, A])
        self.assertEqual(steps, old)
        self.assertEqual(
            render_steps([*steps, VerifiedStep("New fact.", True)])[:2], result
        )

    def test_invalid_mode_is_explicit(self):
        with self.assertRaises(ValueError):
            middleware("silent")


if __name__ == "__main__":
    unittest.main()
