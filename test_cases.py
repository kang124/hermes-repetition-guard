"""Synthetic regression suite for the history repetition detector.

Run from the directory containing detector.py with python -m unittest test_cases
or python test_cases.py. Each input is constructed in this file and the fixtures
cover distinct scripts, punctuation, document structures and message boundaries.

The positive and negative labels describe the intended origin of each synthetic
input. Positive cases require minimum removal and ordered evidence anchors.
Ambiguous cases receive the same structural and replay checks and their outcomes
are listed separately. Removal thresholds describe these fixtures.
"""

from collections import Counter
from dataclasses import dataclass
from importlib import reload
import unittest

import detector


@dataclass(frozen=True)
class Case:
    name: str
    label: str
    messages: tuple[str, ...]
    category: str
    target: int = -1
    minimum_removed: float = 0.0
    anchors: tuple[str, ...] = ()


def loop(*phases, n=6, sep=" ", name, category="cycle", minimum=0.50):
    material = sep.join(phases)
    return Case(
        name,
        "fold",
        (sep.join([material] * n),),
        category,
        minimum_removed=minimum,
        anchors=phases,
    )


def keep(name, category, *messages):
    return Case(name, "keep", messages, category)


def uncertain(name, category, *messages):
    return Case(name, "uncertain", messages, category)


def initial_cases():
    cases = [
        loop(
            "The amber lantern drifts.",
            "The copper bell rings.",
            "The cedar leaves tremble.",
            name="unrelated English ABC",
        ),
        loop(
            "月色落在石階。",
            "竹影穿過庭院。",
            "遠方海浪拍岸。",
            name="Traditional Chinese ABC",
        ),
        loop(
            "Le vent traverse la cour.",
            "星明かりが庭に満ちる。",
            "El sendero termina aquí.",
            name="Mixed Latin and Japanese ABC",
        ),
        loop(
            "明月落在水面。",
            "Der Morgen ist still.",
            "الريح تعبر الوادي؟",
            name="Mixed Chinese German Arabic ABC",
        ),
        loop(
            "Les cloches chantent.",
            "Le ciel rougit.",
            "La mer scintille.",
            name="French paragraph ABC",
            sep="\n\n",
        ),
        loop(
            "வானம் ஒளிர்கிறது.",
            "காற்று வீசுகிறது.",
            "மழை பொழிகிறது.",
            name="Tamil combining marks ABC",
        ),
        loop(
            "आकाश चमक रहा है।",
            "हवा बह रही है।",
            "नदी बहती रहती है।",
            name="Hindi danda ABC",
        ),
        loop("La lune descend doucement.", name="French AA exact"),
        loop(
            "The long path beyond the river winding through the silent western woods leads into a broad clearing sheltered by the oldest trees.",
            name="Long single English sentence",
            category="length",
        ),
        loop(
            "沿著森林深處那條蜿蜒的山間小徑緩慢前行，穿越被月色照亮的廣闊河谷，抵達山丘上那座被群樹環繞的古老村莊之後，沿著石階往更高的方向緩慢移動，經過幾棵被晚風吹動的大樹，走過無人看守的荒廢木橋，最後緩慢返回森林深處那條蜿蜒的山間小徑。",
            name="Long single Chinese sentence",
            category="length",
        ),
        loop(
            "The orchard is silent; the lantern sways.",
            name="Semicolon prose",
            category="unrecognized punctuation",
        ),
        loop(
            "Rust-colored leaves cover the path.",
            name="Hyphen prose",
            category="unrecognized punctuation",
        ),
        loop(
            "A distant bell sounds.",
            "A pale cloud drifts.",
            "The tide recedes.",
            n=5,
            sep="\r\n",
            name="Windows line endings",
        ),
        loop(
            "The morning settles.",
            "The quiet train arrives.",
            "A small flame flickers.",
            "The sun touches the door.",
            "The water runs downhill.",
            "A dog crosses the lane.",
            "A shadow covers the window.",
            "The trees bend south.",
            "A bird passes overhead.",
            n=5,
            name="Wider nine-phase cycle",
            category="period width",
        ),
        # Explicit sequential contexts make the otherwise repeated conclusion
        # independently attributable to each run.
        keep(
            "Independent plain English experiments",
            "independent findings",
            "The eastern sample was tested. The signal held. The observation is valid. "
            "The western sample was tested. The signal held. The observation is valid. "
            "The northern sample was tested. The signal held. The observation is valid. "
            "The southern sample was tested. The signal held. The observation is valid. "
            "The central sample was tested. The signal held. The observation is valid.",
        ),
        keep(
            "Independent plain Chinese paragraphs",
            "independent findings",
            "\n\n".join(
                f"{direction}區樣本已測。\n\n記錄保持一致。\n\n該區結果有效。"
                for direction in "東西南北中"
            ),
        ),
        keep(
            "Unique followups with same finding",
            "independent findings",
            "The sample from the eastern pool was measured. The film adhered. "
            "The sample from the western pool was measured. The film adhered. "
            "The sample from the northern pool was measured. The film adhered. "
            "The sample from the southern pool was measured. The film adhered.",
        ),
        keep(
            "Explicit polarity changes by trial",
            "polarity",
            "The first sample passed. The signal is valid. The second sample failed. "
            "The signal is valid. The third sample passed. The signal is valid. "
            "The fourth sample failed. The signal is valid.",
        ),
        keep(
            "Adjacent positive and negative prose",
            "polarity",
            "The condition was met. The condition was never met. The condition was met. "
            "The condition was not met. The condition was met.",
        ),
        keep(
            "Qualified changes",
            "polarity",
            "The first seal has worn. The seal is intact under vacuum. "
            "The second seal has worn. The seal is intact under pressure. "
            "The third seal has worn. The seal is intact under vacuum.",
        ),
        keep(
            "Fenced code",
            "literal code",
            "```python\n" + "print('The lantern swings.')\n" * 6 + "```",
        ),
        keep("Indented code", "literal code", "    echo echo\n" * 6),
        keep("Inline code", "literal code", "The command is `echo check`. " * 6),
        keep(
            "Markdown table",
            "structured evidence",
            "| Trial | Observation |\n| --- | --- |\n"
            + "\n".join(f"| {i} | Stable |" for i in range(1, 7)),
        ),
        keep(
            "CSV identical values",
            "structured evidence",
            "trial,value,status\n" + "\n".join(f"{i},0.250,ok" for i in range(1, 7)),
        ),
        keep(
            "Numbered list",
            "structured evidence",
            "\n".join(f"{i}. The sample is stable." for i in range(1, 7)),
        ),
        keep(
            "Repeated bullet lines", "structured evidence", "- The cycle closed.\n" * 6
        ),
        keep(
            "Diverse numeric values",
            "numeric evidence",
            "The temperature is 20.0. The temperature is 20.1. The temperature is 20.0. "
            "The temperature is 20.2. The temperature is 20.0.",
        ),
        keep(
            "Independent equal readings",
            "numeric evidence",
            "Run 1 recorded 0.0007 volts. Run 2 recorded 0.0007 volts. "
            "Run 3 recorded 0.0007 volts. Run 4 recorded 0.0007 volts.",
        ),
        keep(
            "Quote identical paragraphs",
            "quoted evidence",
            "The transcript records:\n\n“"
            + "The sample is ready.\n\n" * 5
            + "The sample is ready.”",
        ),
        keep(
            "XML evidence",
            "quoted evidence",
            "<result>\n\n" + "The sample is ready.\n\n" * 6 + "</result>",
        ),
        keep(
            "Quoted log", "quoted evidence", "\n".join(["> The sample is ready."] * 6)
        ),
        keep(
            "Legitimate same statement on independent steps",
            "cross-step",
            *["The signal is stable."] * 8,
        ),
        keep(
            "Singular repetition for emphasis",
            "ordinary repetition",
            "The valve is sealed. The valve is sealed.",
        ),
        keep(
            "Paired distinct literal experiments",
            "ordinary repetition",
            "The first trial closed. The first trial closed.\n\n"
            "The second trial closed. The second trial closed.",
        ),
        keep(
            "Mixed independent history with brief isolated reminders",
            "cross-step",
            "The apprentice closed the jar. The label remains visible.",
            "The jar was opened. The label remains visible.",
            "The paper was replaced. The label remains visible.",
            "The volume changed. The label remains visible.",
        ),
        uncertain(
            "Two full ABC copies",
            "two-cycle ambiguity",
            "The marker is clear. The gate is closed. The air is still. " * 2,
        ),
        uncertain(
            "Three copies of a deliberate chant",
            "unmarked intentional repetition",
            "Nadie se queda atrás. Nadie se queda atrás. Nadie se queda atrás.",
        ),
        uncertain(
            "Single long line without sentence punctuation",
            "boundary ambiguity",
            "the pale lantern swings " * 9,
        ),
        uncertain(
            "Minor punctuation and casing variation",
            "approximate matching",
            "The lamp glows. the lamp glows! The lamp glows？ "
            "The lamp glows. the lamp glows! The lamp glows？",
        ),
        uncertain(
            "Partial interleaving may expose a second removal",
            "idempotence",
            "A bird passes. The lantern shines. The tide recedes. A bird passes. "
            "The lantern shines. The lantern shines. A bird passes.",
        ),
        uncertain(
            "Different word order with similar meaning",
            "paraphrase",
            "The lantern hangs still. The still lantern hangs. "
            "The hanging lantern is still. The lantern hangs still. "
            "The still lantern hangs. The hanging lantern is still.",
        ),
    ]
    prefix = "The original input was fetched.\n\n"
    literal = "\n\n| Index | Reading |\n| 1 | 4.200 |\n| 2 | 4.201 |\n\n"
    suffix = "The independent measurement still needs validation."
    repeated = "A soft wind sweeps the valley. " * 9
    cases.append(
        Case(
            "Protected evidence between removable prose",
            "fold",
            (
                prefix
                + repeated.rstrip()
                + literal
                + repeated.rstrip()
                + "\n\n"
                + suffix,
            ),
            "mixed evidence",
            minimum_removed=0.35,
            anchors=(prefix.rstrip(), literal.strip(), suffix),
        )
    )
    # Same signature in a different time interval after a confirmed burst.
    # The first thought is deliberately repetitive; the later pair belongs to
    # two explicitly named independent runs and must survive byte-for-byte.
    cases.append(
        Case(
            "Active signature versus independent new experiment",
            "fold",
            (
                ("The marker is visible. " * 8).rstrip(),
                "The northern run ended. The marker is visible. "
                "The southern run ended. The marker is visible.",
            ),
            "cross-step",
            target=0,
            minimum_removed=0.50,
            anchors=("The marker is visible.",),
        )
    )
    return cases


def boundary_cases():
    a = "The signal remained stable."
    b = "Control calibration was measured."
    x = "The northern specimen was measured."
    y = "The southern specimen was measured."
    z = "The western specimen was measured."
    r = "The relay opened."
    s = "The relay closed."
    t = "The lamp returned to green."
    head = "The following paragraphs record physical resets in chronological order."
    tail = "Each reset matters independently."
    marker = "The marker is visible."
    closed = "The valve is shut."
    hot_raw = " ".join([marker] * 6)
    # All statements below are constructed. The keep labels designate known
    # evidence-bearing text. Explicit context is prose, not a structural marker.
    yield keep(
        "Framed ABC physical events",
        "framed evidence",
        "\n\n".join([head, *[r, s, t] * 6, tail]),
    )
    yield keep(
        "Framed AB physical events",
        "framed evidence",
        "\n\n".join([head, *[r, s] * 6, tail]),
    )
    yield keep(
        "Framed individual pulses",
        "framed evidence",
        " ".join(
            [
                "The following sentences document separate independent pulses.",
                *[marker] * 6,
                "Every listed pulse is distinct evidence.",
            ]
        ),
    )
    yield keep(
        "Partial island with unique experiments",
        "independent findings",
        "\n\n".join([a, b, a, b, a, x, a, y, a, z, a]),
    )
    yield keep(
        "Framed partial island with unique experiments",
        "independent findings",
        "\n\n".join(
            [
                "The first paragraph captures the initial result.",
                a,
                b,
                a,
                b,
                a,
                x,
                a,
                y,
                a,
                z,
                a,
                "Each result belongs to the immediately preceding measurement.",
            ]
        ),
    )
    yield Case(
        "Hot signature in framed observers' testimony",
        "fold",
        (
            hot_raw,
            "\n\n".join(
                [
                    "Both observers independently reported the same sentence below.",
                    marker,
                    marker,
                    "The agreement is the evidence.",
                ]
            ),
        ),
        "cross-step origin",
        target=0,
        minimum_removed=0.50,
        anchors=(marker,),
    )
    yield Case(
        "Full tandem beside contrasting finding",
        "fold",
        (
            " ".join(
                [
                    *[marker, closed] * 6,
                    "The final sensor was independently observed.",
                    marker,
                    "The valve remained open.",
                ]
            ),
        ),
        "mixed evidence",
        minimum_removed=0.50,
        anchors=(
            marker,
            closed,
            "The final sensor was independently observed. "
            + marker
            + " The valve remained open.",
        ),
    )
    table = "| Trial | Status |\n| 1 | PASS |\n| 2 | FAIL |"
    code = "```python\nfor row in rows:\n    print(row)\n```"
    unique = "The measurement is now incomplete."
    yield Case(
        "Full tandem beside multiline code and table",
        "fold",
        ("\n\n".join([*[r, s] * 8, code, table, unique]),),
        "multiline evidence",
        minimum_removed=0.40,
        anchors=(r, s, code + "\n\n" + table + "\n\n" + unique),
    )
    yield Case(
        "Two nested exact repetitive scopes",
        "fold",
        (
            "\n\n".join(
                [" ".join([marker] * 3)] * 4 + ["The independent measurement failed."]
            ),
        ),
        "nested scope",
        minimum_removed=0.65,
        anchors=(marker, "The independent measurement failed."),
    )
    yield uncertain(
        "A single-cycle deletion manufactures an AB tandem",
        "idempotence",
        " ".join([r, s, r, s, s, s, r, s]),
    )


def held_out_cases():
    a = "The trace stayed flat."
    b = "The reference specimen was inspected."
    head = "The following paragraphs are separate experimental observations."
    tail = "Each finding belongs to its own observation."
    method = "The sample was placed under light."
    gap_pattern = [a]
    for region in ("eastern", "northern", "western", "central"):
        gap_pattern.extend([b, a, f"The {region} sample was attached.", method, a])
    yield keep(
        "Alternating control and distinct regional samples",
        "variable islands with shape",
        "\n\n".join([head, *gap_pattern, tail]),
    )
    yield keep(
        "Explicit record of separate identical lines",
        "framed evidence",
        "\n".join([head, *[a] * 6, tail]),
    )
    yield keep(
        "One-sided introductory evidence attribution",
        "framed evidence",
        " ".join([head, *[a, b] * 6]),
    )
    yield keep(
        "One-sided concluding evidence attribution",
        "framed evidence",
        " ".join([*[a, b] * 6, tail]),
    )
    yield uncertain(
        "Established active signature without explicit new context",
        "cross-step ambiguity",
        " ".join([a] * 6),
        " ".join([a] * 2),
    )
    yield loop(
        "आकाश में बादल हैं।",
        "Le matin est calme.",
        "السَّمَاءُ غائِمَةٌ؟",
        name="Mixed Devanagari, French and Arabic diacritics",
    )
    yield loop("ནམ་མཁའ་སྔོན་པོ་རེད།", "ཆུ་བོ་འབབ་བཞིན་འདུག།", name="Tibetan tsheg and shad")


CASES = (
    *initial_cases(),
    *boundary_cases(),
    *held_out_cases(),
)


def is_subsequence(original, reduced):
    """Every retained character must occur in original order."""
    source = iter(original)
    return all(character in source for character in reduced)


class HistoryRegression(unittest.TestCase):
    def reduce(self, messages):
        original = list(messages)
        argument = original.copy()
        result = detector.reduce_history(argument)
        self.assertEqual(argument, original, "Detector mutated its input")
        self.assertIsInstance(result, list, "Output must be a list")
        self.assertEqual(len(result), len(original), "Message count changed")
        for index, (before, after) in enumerate(zip(original, result)):
            self.assertIsInstance(after, str, f"Message {index} must be a string")
            self.assertTrue(
                is_subsequence(before, after),
                f"Message {index} contains added or reordered characters",
            )
            if before.strip():
                self.assertTrue(after.strip(), f"Message {index} became empty")
        return result

    def verify_invariants(self, case):
        result = self.reduce(case.messages)
        self.assertEqual(
            self.reduce(case.messages), result, "Replay changed the result"
        )
        self.assertEqual(
            self.reduce(result), result, "Reducing the result changed it again"
        )

        # A new history replay after reloading the module must be equivalent.
        reload(detector)
        self.assertEqual(self.reduce(case.messages), result, "Cold replay differed")

        # Each prefix is reduced independently, as if later steps had yet to arrive.
        for end in range(1, len(case.messages)):
            self.assertEqual(
                self.reduce(case.messages[:end]),
                result[:end],
                f"Replay changed the first {end} messages when more input arrived",
            )
        return result

    def test_case_inventory(self):
        self.assertEqual(len(CASES), 61)
        self.assertEqual(len({case.name for case in CASES}), 61)
        self.assertEqual(
            Counter(case.label for case in CASES),
            {"fold": 22, "keep": 31, "uncertain": 8},
        )

    def test_22_confirmed_cycles(self):
        for case in CASES:
            if case.label != "fold":
                continue
            with self.subTest(case=case.name, category=case.category):
                result = self.verify_invariants(case)
                target = case.target % len(case.messages)
                before = case.messages[target]
                after = result[target]
                fraction_removed = (len(before) - len(after)) / max(len(before), 1)
                self.assertGreaterEqual(
                    fraction_removed,
                    case.minimum_removed,
                    f"Removed {fraction_removed:.1%} of target text",
                )

                cursor = 0
                for anchor in case.anchors:
                    position = after.find(anchor, cursor)
                    self.assertNotEqual(
                        position, -1, f"Lost evidence anchor {anchor!r}"
                    )
                    cursor = position + len(anchor)

                for index, original in enumerate(case.messages):
                    if index != target:
                        self.assertEqual(
                            result[index], original, f"Other message {index} changed"
                        )

    def test_31_independent_or_protected_cases(self):
        for case in CASES:
            if case.label != "keep":
                continue
            with self.subTest(case=case.name, category=case.category):
                result = self.verify_invariants(case)
                self.assertEqual(result, list(case.messages))

    def test_8_ambiguous_cases(self):
        observations = Counter()
        print("\nAmbiguous cases (observations):")
        for case in CASES:
            if case.label != "uncertain":
                continue
            with self.subTest(case=case.name, category=case.category):
                result = self.verify_invariants(case)
                status = "changed" if result != list(case.messages) else "unchanged"
                observations[status] += 1
                print(f"  {status:9} {case.name}")

        print(
            f"Total: {observations['changed']} changed, "
            f"{observations['unchanged']} unchanged, 8 cases"
        )
        self.assertEqual(sum(observations.values()), 8)


if __name__ == "__main__":
    unittest.main()
