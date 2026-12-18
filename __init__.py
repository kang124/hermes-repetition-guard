"""A model-independent Hermes plugin for completed, plain-text tool reasoning."""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict

from . import history
from .detector import reduce_history

logger = logging.getLogger(__name__)


class Guard:
    """Session commands are in-memory only and cannot change the profile."""

    def __init__(self, default="observe"):
        if default not in ("observe", "fold", "off"):
            raise ValueError("mode must be observe, fold or off")
        self.default = default
        self._sessions = OrderedDict()
        self._lock = threading.Lock()

    def _settings(self, sid):
        if sid in self._sessions:
            self._sessions.move_to_end(sid)
        if sid not in self._sessions:
            self._sessions[sid] = {
                "mode": self.default,
                "route": None,
                "last": "waiting / 等待新工具步骤",
            }
            if len(self._sessions) > 96:
                self._sessions.popitem(last=False)
        return self._sessions[sid]

    def command(self, raw_args="", *, session_id="", **context):
        op = (raw_args or "").strip().lower() or "status"
        if op == "demo":
            unit = "The draft is ready. "
            text = (unit * 4).strip()
            out = reduce_history([text])[0]
            return f"Offline demo / 本地演示 · 4 → {out.count(unit.strip())} · 0 API calls / 未调用模型\n{out}"
        if not session_id:
            return "Start a chat first / 请先进入一个对话，再输入 /repguard。"
        if op not in ("status", "on", "off", "reset", "observe"):
            return "/repguard [status | demo | on | observe | off | reset]"
        sid = history.session_key(session_id)
        with self._lock:
            state = self._settings(sid)
            if op != "status":
                state["mode"] = {"on": "fold", "reset": self.default}.get(op, op)
                state["last"] = "waiting / 等待新工具步骤"
            mode = state["mode"]
            detail = state["last"]
        return (
            f"Repetition Guard · mode={mode} · {detail}\n"
            "Current chat only / 仅当前对话。\n"
            "/repguard demo · on = fold 折叠 · observe = 观察 · off = 关闭 · reset = 恢复默认\n"
            "Do not fold byte-exact history / 要求原文回传的服务请用 observe。"
        )

    def _begin(self, request, context):
        session = context.get("session_id")
        if not isinstance(session, str) or not session:
            return None
        sid = history.session_key(session)
        route = history.route_key(request, context)
        with self._lock:
            state = self._settings(sid)
            if state["route"] not in (None, route) and state["mode"] == "fold":
                state["mode"] = "observe"
                state["last"] = "route changed / 路由变化，恢复观察"
            state["route"] = route
            mode = state["mode"]
            if mode == "off":
                return None
        return sid, route, mode, history.begin(request, context)

    def execute(self, request, next_call, **context):
        """Call the downstream provider exactly once. Preserve its errors."""
        try:
            plan = self._begin(request, context)
        except Exception as error:
            logger.warning(
                "Repetition guard skipped request (%s)", type(error).__name__
            )
            plan = None
        response = next_call(request)
        if plan is None:
            return response
        try:
            sid, route, mode, ticket = plan
            before = ticket[3].steps if ticket else None
            with self._lock:
                state = self._sessions.get(sid)
                if state is None or state["route"] != route or state["mode"] != mode:
                    return response
            candidate, removed = history.incoming(
                request, response, ticket, observe_only=mode != "fold"
            )
            status = "skipped / 无可处理的完整工具思考或受保护"
            if ticket and history.has_pending(ticket):
                status = f"candidate_chars={removed} · confirmed={before}"
            with self._lock:
                state = self._sessions.get(sid)
                if state is None or state["route"] != route or state["mode"] != mode:
                    return response
                state["last"] = status
            if removed:
                logger.info(
                    "Repetition guard mode=%s candidate_chars=%d", mode, removed
                )
            return candidate
        except Exception as error:
            logger.warning(
                "Repetition guard kept original reply (%s)", type(error).__name__
            )
            return response


def register(ctx):
    install = getattr(ctx, "register_middleware", None)
    if not callable(install):
        raise RuntimeError("Hermes with llm_execution middleware is required")
    read = getattr(ctx, "get_config", None)
    guard = Guard(read("mode", "observe") if callable(read) else "observe")
    install("llm_execution", guard.execute)
    command = getattr(ctx, "register_command", None)
    if callable(command):
        command(
            "repguard",
            guard.command,
            description="Repetition guard / 工具思考复读保护",
            args_hint="[status|demo|on|observe|off|reset]",
        )
    logger.info("hermes-repetition-guard registered mode=%s", guard.default)
