"""Shape-based adapter for new, unsigned reasoning on completed tool calls."""

from __future__ import annotations
import copy
import hashlib
import json
import threading
import time
from collections import OrderedDict
from types import SimpleNamespace

from .detector import _HistoryBursts

_FIELDS = ("reasoning_content", "reasoning")


def applicable(request, context):
    """Gate on the payload, not a catalogue of model names or hosts."""
    if not (isinstance(request, dict) and isinstance(request.get("messages"), list)):
        return False
    if any(
        request.get(k) is not None
        for k in ("input", "previous_response_id", "gateway_receipt_handoff", "receipt")
    ):
        return False
    extra = request.get("extra_body")
    return not extra or (
        isinstance(extra, dict)
        and not {
            "messages",
            "model",
            "input",
            "previous_response_id",
            "gateway_receipt_handoff",
            "receipt",
        }
        & extra.keys()
    )


def _get(obj, key):
    if isinstance(obj, dict):
        return obj.get(key)
    value = getattr(obj, key, None)
    extra = getattr(obj, "model_extra", None)
    return extra.get(key) if value is None and isinstance(extra, dict) else value


def _plain_shape(obj, permitted):
    """A new SDK sidecar could carry a signed transcript. Preserve it."""
    if isinstance(obj, dict):
        data = obj
    elif isinstance(obj, SimpleNamespace):
        data = vars(obj)
    elif callable(getattr(obj, "model_dump", None)):
        data = obj.model_dump(exclude_none=True)
    else:
        return False
    return isinstance(data, dict) and all(
        k in permitted or v is None for k, v in data.items()
    )


def _sealed(row):
    if not _plain_shape(row, {"role", "content", "tool_calls", *_FIELDS}):
        return True
    for call in _get(row, "tool_calls") or ():
        if not _plain_shape(call, {"id", "type", "function", "index"}):
            return True
        fn = _get(call, "function")
        repaired = _get(fn, "args_repaired")
        if repaired is not None and repaired is not False:
            return True
        if not _plain_shape(fn, {"name", "arguments", "args_repaired"}):
            return True
    return False


def _replace(obj, **updates):
    if isinstance(obj, dict):
        return {**obj, **updates}
    if callable(getattr(obj, "model_copy", None)):
        return obj.model_copy(update=updates)
    if isinstance(obj, SimpleNamespace):
        clone = copy.copy(obj)
        for key, value in updates.items():
            setattr(clone, key, value)
        return clone
    raise TypeError("unsupported reply type")


# Mutable state is private to one gateway process. Keys, pending batches and
# detector state contain digests/counters only; raw thoughts never enter the cache.
_windows = OrderedDict()
_lock = threading.Lock()
_MAX_WINDOWS = 96
_TTL = 86400


def _digest(obj):
    return hashlib.sha256(
        json.dumps(
            obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf8", "surrogatepass")
    ).digest()


def _batch(row):
    if _get(row, "role") != "assistant" or _sealed(row):
        return None
    calls = _get(row, "tool_calls")
    if not isinstance(calls, list) or not 1 <= len(calls) <= 256:
        return None
    batch = []
    ids = set()
    for call in calls:
        ident = _get(call, "id")
        fn = _get(call, "function")
        name, args = _get(fn, "name"), _get(fn, "arguments")
        if (
            _get(call, "type") != "function"
            or not isinstance(ident, str)
            or not ident
            or ident in ids
            or not isinstance(name, str)
            or not name
            or not isinstance(args, str)
        ):
            return None
        # A non-streamed SDK reply can arrive before host argument repair.
        # Do not guess at the resulting batch or change its reasoning.
        try:
            if not isinstance(json.loads(args), dict):
                return None
        except (ValueError, RecursionError):
            return None
        ids.add(ident)
        batch.append((ident, name, _digest(args)))
    return batch


def _text_fields(row):
    fields = {key: _get(row, key) for key in _FIELDS if _get(row, key) is not None}
    if (
        not fields
        or not all(isinstance(t, str) for t in fields.values())
        or len(set(fields.values())) != 1
    ):
        return {}
    return fields


def _proof(batch, text):
    return _digest([(i, n, args.hex()) for i, n, args in batch] + [text])


def _confirmed(messages, stored):
    # An echoed parallel batch has one vote, irrespective of tool success. Unknown, duplicate or incomplete
    # receipts and unrelated retries provide no recovery/recurrence evidence.
    before_ids, proof = stored
    found = False
    for i, row in enumerate(messages):
        if not isinstance(row, dict) or row.get("role") != "assistant":
            continue
        calls = row.get("tool_calls")
        if not calls or not any(_digest(_get(c, "id")) in before_ids for c in calls):
            continue
        batch = _batch(row)
        fields = _text_fields(row)
        if (
            found
            or not batch
            or not fields
            or _proof(batch, next(iter(fields.values()))) != proof
        ):
            return False
        end = i + 1 + len(batch)
        if end > len(messages) or (
            end < len(messages) and _get(messages[end], "role") == "tool"
        ):
            return False
        receipts = messages[i + 1 : end]
        if any(
            _get(m, "role") != "tool" or _get(m, "content") is None for m in receipts
        ):
            return False
        if set(_get(m, "tool_call_id") for m in receipts) != {c[0] for c in batch}:
            return False
        found = True
    return found


def session_key(session_id):
    return _digest(session_id)


def route_key(request, context):
    # Routing information partitions state only. It never grants write access.
    return _digest(
        [context.get(k) for k in ("api_mode", "provider", "base_url", "model")]
        + [request.get("model")]
    )


def begin(request, context):
    if not applicable(request, context):
        return None
    session, uid = context.get("session_id"), context.get("api_request_id")
    if (
        not isinstance(session, str)
        or not session
        or not isinstance(uid, str)
        or not uid
    ):
        return None
    key, rid = (session_key(session), route_key(request, context)), _digest(uid)
    with _lock:
        now = time.monotonic()
        while _windows and now - next(iter(_windows.values())).when > _TTL:
            _windows.popitem(last=False)
        state = _windows.get(key)
        if state is None:
            state = SimpleNamespace(
                scan=_HistoryBursts(),
                pending=None,
                when=now,
                generation=0,
                seen=OrderedDict(),
            )
            _windows[key] = state
            if len(_windows) > _MAX_WINDOWS:
                _windows.popitem(last=False)
        state.when = now
        _windows.move_to_end(key)
        state.generation += 1
        generation = state.generation
        pending = state.pending
        base = state.scan
    # Hash matching happens outside the lock; an unrelated caller cannot
    # change a newer generation's counters, even if an older request returns.
    confirmed = (
        pending and pending[0] != rid and _confirmed(request["messages"], pending[1])
    )
    with _lock:
        if (
            _windows.get(key) is not state
            or state.generation != generation
            or state.pending is not pending
            or state.scan is not base
        ):
            return None
        if pending and pending[0] != rid:
            if confirmed:
                state.scan = pending[2]
                state.when = time.monotonic()
                state.seen[pending[0]] = True
                if len(state.seen) > 256:
                    state.seen.popitem(last=False)
            state.pending = None
        cursor = state.scan
    return key, state, rid, cursor, generation


def incoming(request, response, ticket, *, observe_only=False):
    if (
        not ticket
        or _get(response, "_runaway_repetition")
        or _get(response, "_partial_stream")
    ):
        return response, 0
    key, state, rid, base, generation = ticket
    choices = _get(response, "choices")
    if (
        not isinstance(choices, list)
        or len(choices) != 1
        or _get(choices[0], "finish_reason") != "tool_calls"
    ):
        return response, 0
    choice = choices[0]
    row = _get(choice, "message")
    if not _plain_shape(
        response,
        {
            "choices",
            "id",
            "model",
            "object",
            "created",
            "provider",
            "usage",
            "system_fingerprint",
            "service_tier",
        },
    ) or not _plain_shape(choice, {"message", "index", "logprobs", "finish_reason"}):
        return response, 0
    if _get(row, "refusal") or not isinstance(_get(row, "content"), (str, type(None))):
        return response, 0
    batch = _batch(row)
    fields = _text_fields(row)
    if not batch or not fields:
        return response, 0
    original = next(iter(fields.values()))
    if not original.strip():
        return response, 0
    ids = {i for i, _, _ in batch}
    if any(
        _get(c, "id") in ids
        for m in request["messages"]
        for c in (_get(m, "tool_calls") or [])
    ):
        return response, 0
    proposed = copy.deepcopy(base)
    text = proposed.clean(original)
    if proposed.steps == base.steps:
        return response, 0
    projected = response
    if original != text and not observe_only:
        changed = _replace(row, **dict.fromkeys(fields, text))
        if _text_fields(changed) != dict.fromkeys(fields, text):
            return response, 0
        projected = _replace(response, choices=[_replace(choice, message=changed)])
    # Confirm the representation the caller actually received.
    stamp = (
        frozenset(map(_digest, ids)),
        _proof(batch, original if observe_only else text),
    )
    with _lock:
        if (
            _windows.get(key) is state
            and state.scan is base
            and state.generation == generation
            and rid not in state.seen
        ):
            # Only one unresolved reply per conversation is credited; a
            # mismatched branch may miss an observation, never add one.
            state.pending = (rid, stamp, proposed)
            state.when = time.monotonic()
        else:
            # A superseded callback may not act on an older observation window.
            return response, 0
    return projected, len(original) - len(text)


def view(session_id):
    """Small diagnostic snapshot for tests. Never include payloads or identifiers."""
    with _lock:
        sid = session_key(session_id)
        state = next((v for k, v in reversed(_windows.items()) if k[0] == sid), None)
        return dict(
            steps=state.scan.steps if state else 0,
            states=tuple(state.scan.states.values()) if state else (),
            pending=bool(state and state.pending),
        )


def has_pending(ticket):
    key, state, rid, _, generation = ticket
    with _lock:
        return bool(
            _windows.get(key) is state
            and state.generation == generation
            and state.pending
            and state.pending[0] == rid
        )
