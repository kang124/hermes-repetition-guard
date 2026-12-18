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
MODEL = "example/unnamed"


def ctx(n, model=MODEL, session="offline"):
    return dict(
        provider="custom",
        model=model,
        base_url="https://example.invalid/v1",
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
        for model in ("example/unnamed", "model-never-seen", "local-a", "模型甲"):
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

    def test_no_identity_or_no_chat_shape(self):
        for q, fields in [
            (request(), {"session_id": ""}),
            (request(), {"api_request_id": ""}),
            ({"input": []}, {}),
            (dict(request(), previous_response_id="prev"), {}),
            (dict(request(), extra_body={"messages": []}), {}),
            (dict(request(), gateway_receipt_handoff={"version": 1}), {}),
        ]:
            r = reply(3)
            self.assertIs(middleware("fold")(q, lambda _: r, **{**ctx(1), **fields}), r)

    def test_unseen_names_and_hosts(self):
        for index, (model, provider, url) in enumerate(
            [
                ("unknown/model-9", "arbitrary", "https://demo.invalid/api"),
                ("local-test", "custom", "http://localhost:9999/v1"),
                ("new-name", "some-future-provider", ""),
                ("中文模型", "new", "https://router.example.org/v1"),
            ]
        ):
            q = request(model=model)
            r = reply(index)
            r["model"] = model
            params = ctx(index, model)
            params.update(provider=provider, base_url=url)
            result = middleware("fold")(q, lambda _: r, **params)
            self.assertEqual(result["choices"][0]["message"]["reasoning_content"], A)

    def test_partial_json_is_passed_through(self):
        for item in ("{", "[1,2]", "null"):
            candidate = reply(3)
            candidate["choices"][0]["message"]["tool_calls"][0]["function"][
                "arguments"
            ] = item
            self.assertIs(
                middleware("fold")(request(), lambda _: candidate, **ctx(item)),
                candidate,
            )

    def test_unknown_carriers_are_preserved(self):
        for target in range(3):
            r = reply(target)
            m = r["choices"][0]["message"]
            c = m["tool_calls"][0]
            [m, c, c["function"]][target]["opaque_future_state"] = "do not change"
            self.assertIs(middleware("fold")(request(), lambda _: r, **ctx(target)), r)

    def test_mode_commands_are_session_scoped(self):
        routes = {}
        plugin.register(
            SimpleNamespace(
                register_middleware=routes.__setitem__,
                register_command=lambda name, fn, **kw: routes.update({name: fn}),
            )
        )
        cmd = routes["repguard"]
        run = routes["llm_execution"]
        self.assertIn("4 → 1", cmd("demo"))
        self.assertIn("mode=observe", cmd("", session_id="one"))
        self.assertIn("mode=fold", cmd("on", session_id="one"))
        q = request()
        r = reply(1)
        self.assertIsNot(run(q, lambda _: r, **ctx(1, session="one")), r)
        self.assertIs(run(q, lambda _: r, **ctx(2, session="two")), r)
        self.assertIn("mode=off", cmd("off", session_id="one"))
        self.assertIs(run(q, lambda _: r, **ctx(3, session="one")), r)
        self.assertIn("mode=observe", cmd("reset", session_id="one"))
        self.assertIn("mode=observe", cmd("observe", session_id="one"))
        self.assertIn("Start a chat", cmd("on"))

    def test_change_of_route_drops_session_fold(self):
        guard = plugin.Guard()
        guard.command("on", session_id="one")
        r = reply(2)
        q = request()
        self.assertIsNot(guard.execute(q, lambda _: r, **ctx(1, session="one")), r)
        new = ctx(2, session="one")
        new["base_url"] = "https://another.example.org"
        self.assertIs(guard.execute(q, lambda _: r, **new), r)
        self.assertIn("mode=observe", guard.command("", session_id="one"))

    def test_routing_buckets_do_not_share_history(self):
        q = request()
        key1 = history.begin(q, ctx(1))[0]
        for change in (
            dict(provider="other"),
            dict(model="different"),
            dict(api_mode="other"),
            dict(base_url="https://another.example.org"),
        ):
            self.assertNotEqual(key1, history.begin(q, {**ctx(2), **change})[0])

    def test_hermes_stream_assembly(self):
        for flag in (False, True):
            fn = SimpleNamespace(
                name="probe", arguments="{}", args_repaired=flag, thought_signature=None
            )
            call = SimpleNamespace(
                id="test-id", type="function", extra_content=None, function=fn
            )
            msg = SimpleNamespace(
                role="assistant",
                content=None,
                tool_calls=[call],
                reasoning_content=REPEAT,
                refusal=None,
            )
            choice = SimpleNamespace(index=0, message=msg, finish_reason="tool_calls")
            obj = SimpleNamespace(
                id="stub",
                model="novel",
                usage=None,
                provider="synthetic",
                choices=[choice],
            )
            output = middleware("fold")(
                request(), lambda _: obj, **ctx("try-" + str(flag))
            )
            self.assertEqual(
                output.choices[0].message.reasoning_content, REPEAT if flag else A
            )
            self.assertIs(output.choices[0].message.tool_calls[0], call)
            self.assertEqual(msg.reasoning_content, REPEAT)

    def test_opaque_envelope_cannot_be_shortened(self):
        for level in (0, 1):
            obj = reply(2)
            target = [obj, obj["choices"][0]][level]
            target["custom_attestation"] = "structured"
            self.assertIs(
                middleware("fold")(request(), lambda _: obj, **ctx(level)), obj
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
