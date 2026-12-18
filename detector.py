"""Exact, bounded burst folding on one *new* unsigned tool thought at a time.

Input to clean() is the raw thought. Every accepted batch has one vote. Only
fingerprints and small integers can survive a call. No learned vocabulary.
"""

import hashlib as _burst_hash
import unicodedata as _burst_unicode
import re as _burst_re
from collections import deque as _BurstDeque

_burst_fence = _burst_re.compile(r"^ {0,3}(`{3,}|~{3,})")
_burst_list = _burst_re.compile(r"^\s*(?:[>|#*+\-]|\(?\d+[.)、]|[•●])")
_burst_punct = _burst_re.compile(r"[。！!？?؟।॥།༎]|\.(?=\s|$)")
_burst_quote = _burst_re.compile(
    r"""\\.|-->|\]\]>|<!--|<!\[CDATA\[|</?[A-Za-z][\w.:-]*(?:\s[^<>]*)?/?>|`+|"{3}|'{3}|"|(?<!\w)'|'(?!\w)|[\[\]{}“”「」『』‘’«»《》【】［］()（）„]"""
)
_burst_pairs = dict(zip("[{“「『‘«《【［", "]}”」』’»》】］"))
_burst_pairs.update({"(": ")", "（": "）", "„": "“", "<!--": "-->", "<![CDATA[": "]]>"})
_burst_cap = 196608


def _burst_literal(line, stack):
    """A structural span can cross rows or enclose another quoted source."""
    protected = bool(stack)
    for token in _burst_quote.finditer(line):
        value = token[0]
        protected = True
        if value.startswith(chr(92)):
            continue
        if stack and stack[-1] == value:
            stack.pop()
            continue
        if stack and (
            stack[-1] in ("-->", "]]>") or stack[-1][0] in (chr(96), "'", '"')
        ):
            continue
        if value in _burst_pairs:
            stack.append(_burst_pairs[value])
        elif (
            value.startswith("<")
            and not value.startswith("</")
            and not value.endswith("/>")
        ):
            stack.append("</" + value[1:-1].split()[0] + ">")
        elif value.startswith(('"', "'", chr(96))):
            stack.append(value)
    return protected


def _burst_char(c):
    return c.isalpha() or (
        not c.isascii() and _burst_unicode.category(c) in ("Mn", "Mc")
    )


def _burst_prose(unit):
    # Unicode combining marks belong to the source. Neither spelling nor
    # punctuation is canonicalised. Allow a hyphen only inside a word.
    if not 2 <= len(unit) <= 384 or unit[-1] not in ".。!！?？؟।॥།༎":
        return False
    body = unit[:-1]
    if (
        len(body) < 2
        or body.count(" ") > 64
        or body.isupper()
        or not body[0].isalpha()
        or (body.isascii() and " " not in body and len(body) < 4)
    ):
        return False
    for i, c in enumerate(body):
        if _burst_char(c) or c in " ,，、'،་":
            continue
        if (
            c in "-;；"
            and 0 < i < len(body) - 1
            and _burst_char(body[i - 1])
            and (_burst_char(body[i + 1]) or (c != "-" and body[i + 1] == " "))
        ):
            continue
        return False
    return True


def _burst_units(text):
    """Return original character spans, never reconstructed or normalised prose.

    A short paragraph can recur as a whole. Units inside a paragraph can
    recur within that paragraph only. The framing rules reduce the risk of folding an independent observation.
    A plain-text heuristic cannot establish semantic equivalence.
    """
    stack = []
    fence = ""
    offset = 0
    paragraph = []
    protected = False
    blocks = []
    for row in text.splitlines(keepends=True) + [""]:
        start = offset
        offset += len(row)
        line = row.rstrip("\r\n")
        if not line.strip():
            if paragraph:
                blocks.append((paragraph, protected))
            paragraph = []
            protected = False
            continue
        paragraph.append((start, line))
        mark = _burst_fence.match(line)
        if fence:
            protected = True
            if mark and mark[1].startswith(fence) and not line[mark.end() :].strip():
                fence = ""
            continue
        if mark and not stack:
            fence = mark[1]
            protected = True
            continue
        if (
            _burst_literal(line, stack)
            or _burst_list.match(line)
            or line != line.strip()
        ):
            protected = True
        if len(line) > 8192 or not all(
            _burst_char(c) or c in " ,，、'،་。！!？?؟।॥།༎.-;；" for c in line
        ):
            protected = True
    for block_no, (lines, protected) in enumerate(blocks):
        lo = lines[0][0]
        hi = lines[-1][0] + len(lines[-1][1])
        # Adjacent evidence may prove an exact repeated pair but is never
        # itself eligible for removal. Distinct measurements stay distinct.
        yield -2, block_no, lo, hi
        if protected:
            continue
        parts = []
        for start, line in lines:
            a = 0
            for stop in _burst_punct.finditer(line):
                b = stop.end()
                parts.append((start + a, start + b))
                a = b
                while a < len(line) and line[a] == " ":
                    a += 1
            if a < len(line):
                parts.append((start + a, start + len(line)))
        if hi - lo <= 384 and parts and all(_burst_prose(text[a:b]) for a, b in parts):
            yield -1, block_no, lo, hi
        if len(parts) >= 2:
            for j, (a, b) in enumerate(parts):
                if _burst_prose(text[a:b]):
                    yield block_no, j, a, b


def _burst_digest(value):
    return _burst_hash.blake2s(
        value.encode("utf-8", "surrogatepass"), digest_size=16
    ).digest()


def _burst_cycles(units, active, text, paragraphs):
    """Scan a contiguous sequence for full tandem copies of periods 1..16.

    An independent observation, number, quote or unrecognised unit is a hard
    boundary. Do not splice just one edge shared by otherwise distinct blocks.
    Each yielded cut starts and ends on a complete unit, after the first copy.
    """
    n = len(units)
    if n < 2:
        return
    counts = {}
    for unit, *_ in units:
        counts[unit] = counts.get(unit, 0) + 1
    i = 0
    while i < n - 1:
        width = 0
        # Search shortest period first. Bound every lookahead; no substring
        # index or suffix expansion beyond this scope and the next 48 units.
        for period in range(1, min(16, (n - i) // 3) + 1):
            if (
                units[i][0] != units[i + period][0]
                or units[i][0] != units[i + period * 2][0]
            ):
                continue
            if all(
                units[i + j][0] == units[i + j - period][0]
                for j in range(period, 3 * period)
            ):
                width = period
                break
        if not width and units[i][0] == units[i + 1][0] and active(units[i][0]):
            # A double is ambiguous. Only shorten it on an established
            # recurrence when the whole local scope is that same statement.
            if n == 2:
                width = 1
        if not width:
            i += 1
            continue
        k = i + width
        while k + width <= n and all(
            units[k + j][0] == units[i + j][0] for j in range(width)
        ):
            k += width
        if k > i + width:
            # A framed multi-sentence transcript may document distinct events.
            # A complete verbatim block surrounded by unique natural language
            # has insufficient provenance for a destructive inference.
            framed = i > 0 and k < n
            # Treat a distinct lead-in or coda around a sequence of events
            # as a possible source attribution. A changed continuation is
            # preserved even when it shares one unit with the earlier cycle.
            if width > 1 and (i or k < n):
                pattern = {u[0] for u in units[i : i + width]}
                if framed or not any(
                    u[0] in pattern
                    for u in (units[max(0, i - width) : i] + units[k : k + width + 1])
                ):
                    i = k
                    continue
            if framed:
                left = text[units[i - 1][3] : units[i][2]]
                right = text[units[k - 1][3] : units[k][2]]
                repeated = units[k - 1][3] - units[i][2]
                frame = len(units[i - 1][0]) + len(units[k][0])
                if (
                    paragraphs
                    or width > 1
                    or not ("\n" in left and "\n" in right)
                    or (repeated < 2 * frame and counts[units[i][0]] == k - i)
                ):
                    i = k
                    continue
            yield i, width, k
        i = k


def _burst_islands(positions, neighbors, established):
    """Attest irregular paragraph loops with independent timing and text.

    Locate three or more exact repetitions of an interval pattern. Require
    multiple distinct intervals and a dominant *identical* prose witness at
    one fixed phase. Variable material is never selected. An unrelated tail
    outside the matched interval cannot inherit the decision.
    """
    if len(positions) < 7:
        return
    gaps = [b[0] - a[0] for a, b in zip(positions, positions[1:])]
    confirmed = set()
    for p in range(2, 5):
        i = 0
        while i + 3 * p <= len(gaps):
            shape = gaps[i : i + p]
            if (
                min(shape) < 2
                or max(shape) > 5
                or min(shape) == max(shape)
                or shape * 3 != gaps[i : i + 3 * p]
            ):
                i += 1
                continue
            end = i + 3 * p
            while end < len(gaps) and gaps[end] == gaps[end - p]:
                end += 1
            # Fixed, framed reports may alternate between a control and
            # independent specimens. Keep the complete report in that case.
            if (
                i == 0
                and end == len(gaps)
                and (-1, positions[0][0] - 1) in neighbors
                and (-1, positions[-1][0] + 1) in neighbors
            ):
                i = end
                continue
            for j, hop in enumerate(shape):
                evidence = {}
                returns = range(i + j, end, p)
                for r in returns:
                    start = positions[r][0]
                    bridge = tuple(
                        neighbors.get((-1, num))
                        for num in range(start + 1, start + hop)
                    )
                    # Never delete the bridge itself. A literal, variable,
                    # command or figure is not evidence of a recurring phase.
                    if all(
                        part
                        and len(part) <= 96
                        and part[-1] in "。.!！"
                        and all(_burst_char(c) or c in " _。.!！" for c in part)
                        for part in bridge
                    ):
                        evidence.setdefault(bridge, []).append(r)
                for points in evidence.values():
                    if len(points) >= 3 and len(points) * 2 >= len(returns):
                        # Prior *independent* bursts can help recognise
                        # noisy boundaries in this newly proven local span.
                        lo = max(i + 1, points[0] - p + 1)
                        hi = min(end, points[-1] + p)
                        if established and len(points) >= 4 and end - i >= 4 * p:
                            lo, hi = i + 1, end
                        confirmed.update(range(lo, hi + 1))
            i = end
    # A past burst is insufficient by itself. Extend only a newly
    # corroborated, dense cluster with a majority of periodic returns.
    # Isolated uses, an independent introduction AND coda, and unrelated
    # signatures beyond a gap never inherit the decision.
    if established and confirmed:
        start = 0
        for stop in range(1, len(positions) + 1):
            if stop < len(positions) and gaps[stop - 1] <= 5:
                continue
            span = range(start + 1, stop)
            framed = (-1, positions[start][0] - 1) in neighbors and (
                -1,
                positions[stop - 1][0] + 1,
            ) in neighbors
            if (
                not framed
                and len(span) >= 9
                and sum(j in confirmed for j in span) * 2 >= len(span)
            ):
                confirmed.update(span)
            start = stop
    yield from sorted(confirmed)


def _burst_excise(text, cuts):
    """Only remove spans. Preserve the stronger of the two original separators."""
    pieces = []
    cursor = 0
    for a, b in sorted(cuts, key=lambda pair: (pair[0], -pair[1])):
        if a < cursor:
            continue
        left = a
        while left > cursor and text[left - 1] in " \r\n":
            left -= 1
        right = b
        while right < len(text) and text[right] in " \r\n":
            right += 1
        if right < len(text) and text[left:a].count("\n") > text[b:right].count("\n"):
            pieces.append(text[cursor:a])
            cursor = right
        else:
            pieces.append(text[cursor:left])
            cursor = b
    return "".join(pieces) + text[cursor:]


class _HistoryBursts:
    """Use one instance per session and model. Retain no source strings."""

    def __init__(self):
        # per signature: consecutive quiet steps, observation steps left,
        # next observation length. A zero remaining count means active.
        self.states = {}
        self.recent = _BurstDeque(maxlen=4)
        self.steps = 0

    def _advance(self, counts, strong):
        prior = self.states
        states = {}
        for key, (quiet, left, window) in prior.items():
            n = counts.get(key, 0)
            if left:
                if key in strong:
                    states[key] = (0, 0, min(40, window * 2))
                elif left == 1 and n == 2 and not quiet:
                    # One ambiguous double at the expiry boundary buys only
                    # one more observation. A single mention never renews it.
                    states[key] = (1, 1, window)
                elif left > 1:
                    states[key] = (0, left - 1, window)
            else:
                quiet = quiet + 1 if n <= 1 else 0
                states[key] = (0, window, window) if quiet >= 5 else (quiet, 0, window)
        for key in sorted(strong):
            if key not in prior and len(states) < 64:
                states[key] = (0, 0, 10)
        self.states = states
        self.recent.append(frozenset(k for k in list(counts)[:256] if counts[k] > 1))
        self.steps += 1

    def clean(self, text, *, observe=True):
        if not isinstance(text, str) or not text.strip() or len(text) > _burst_cap:
            return text
        units = {}
        neighbors = {}
        runs = {}
        for scope, num, a, b in _burst_units(text):
            if scope == -2:
                if b - a <= 256:
                    neighbors[-1, num] = text[a:b]
                continue
            unit = text[a:b]
            neighbors[scope, num] = unit
            units.setdefault((scope, unit), []).append((num, a, b))
            runs.setdefault(scope, []).append((unit, num, a, b))
        if not units:
            # A prose observation containing measurements is still a valid
            # step, even though its literal numbers exclude it from folding.
            if (
                observe
                and any(c.isdecimal() for c in text)
                and any(c.isalpha() for c in text)
                and not _burst_quote.search(text)
                and not _burst_list.match(text)
                and text.strip().endswith((".", "。"))
            ):
                self._advance({}, [])
            return text
        cuts, counts, strong = [], {}, set()
        sensitive = set()
        for (scope, unit), positions in units.items():
            if len(positions) < 2:
                continue
            key = _burst_digest(unit)
            adjacent = any(b[0] == a[0] + 1 for a, b in zip(positions, positions[1:]))
            if adjacent:
                counts[key] = max(counts.get(key, 0), 2)
                state = self.states.get(key)
                early = sum(key in seen for seen in self.recent)
                if (state and (state[1] == 0 or early >= 1)) or early >= 2:
                    sensitive.add(unit)
        # Preserve the full first copy and protect every position in a
        # proved cycle against a second, differently phased cut.
        occupied = set()
        for scope, run in runs.items():
            if len(run) < 2:
                continue
            a = 0
            for end in range(1, len(run) + 1):
                if end < len(run) and run[end][1] == run[end - 1][1] + 1:
                    continue
                seq = run[a:end]
                a = end
                for first, width, last in _burst_cycles(
                    seq, sensitive.__contains__, text, scope == -1
                ):
                    cuts.append((seq[first + width][2], seq[last - 1][3]))
                    if scope == -1:
                        occupied.update(row[1] for row in seq[first:last])
                    # Count the complete repeated block, not all of its
                    # component sentences as independent new anomalies.
                    key = _burst_digest(text[seq[first][2] : seq[first + width - 1][3]])
                    counts[key] = max(counts.get(key, 0), (last - first) // width)
                    strong.add(key)
        # Interleaved variations: only isolated short paragraphs with
        # repeated complete A-B-A witnesses. No mere predecessor matching.
        for (scope, unit), positions in units.items():
            if scope != -1 or len(positions) < 6 or len(unit) > 72:
                continue
            hits = [
                i
                for i in _burst_islands(
                    positions, neighbors, _burst_digest(unit) in self.states
                )
                if positions[i][0] not in occupied
            ]
            if not hits:
                continue
            key = _burst_digest(unit)
            counts[key] = max(counts.get(key, 0), len(hits) + 1)
            strong.add(key)
            for j in hits:
                _, a, b = positions[j]
                cuts.append((a, b))
        if observe:
            self._advance(counts, strong)
        if not cuts:
            return text
        result = _burst_excise(text, cuts)
        return result if result.strip() else text


def reduce_history(texts):
    """Replay once, in generation order, from raw evidence in a detached test/Host view."""
    scan = _HistoryBursts()
    return [scan.clean(text) for text in texts]
