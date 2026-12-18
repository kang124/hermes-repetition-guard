# Designing a repetition guard that leaves the work intact

[Project](README.md) · [中文设计记录](DESIGN.zh-CN.md) · [Counterexamples](CONTRIBUTING.md)

**Project origin and direction** — [kang124](https://github.com/kang124). Implementation, experiments and independent challenge cases were developed with AI assistance. This document describes the model-independent public release, version 0.2.0.

## 1. Start from the symptom

Imagine an agent comparing two versions of a document. After a tool returns, it says to itself that it should examine the margins. Then it announces the same plan six times. It eventually inspects the margins and finds a clipped caption. The next tool step succeeds too, with more copies of the announcement.

A loop guard watching only tool names can miss this. The tools did different jobs. A guard that stops every repetitive reply could also make matters worse by discarding a useful step. The original question was whether the **new history entry** could carry the discovery without carrying every copy of the announcement.

There are three separate events.

1. A phrase occurs for the first time.
2. A model repeats it within a single generation.
3. A later request exposes the model to repetitions in earlier tool reasoning.

This project targets the third event. It may reduce one source of reinforcement. It cannot establish why the model first repeated a sentence, recover spent tokens or observe what an upstream provider internally attends to.

### How the design changed

| Early idea | Counterexample | Current decision |
|---|---|---|
| Match familiar self-prompts | A new phrase in a different language evades the list. The same phrase can be a quotation. | Use recurrence of text units with no vocabulary of suspect phrases. |
| Remove a sentence everywhere once it becomes frequent | A sentence appears once near the beginning, five times in a local burst and once at the end. | Only local spans are candidates. Old outbound history is untouched. |
| Fold any recurring adjacent pair | Separate experiments share an outcome and a closing sentence. Matching those two sentences alone detaches outcomes from the experiments. | Look for a complete repeated period and protect framing material. |
| Cut the stream when repetition becomes visible | A reply may still contain a useful tool call. A stream fragment can also be a fraction of a word. | Let the provider finish. Retain the host's ordinary interrupted-stream handling. |
| Count every request as another step | Retries and parallel tools multiply the same observation. | Require a later matching tool batch before advancing state. |
| Unlock when the processed output gets shorter | Cleaning the output would manufacture its own evidence of recovery. | Measure the raw reply first. Advance only on eligible confirmed steps. |

We kept failures as regression fixtures. A change that scores better by discarding every repeated conclusion is unacceptable.

## 2. Where the plugin sits

```text
Hermes builds a request
    |
    +-- validate a pending batch against this request
    |
    +-- next_call(original_request)                  exactly once
    |
    +-- complete, unsigned tool reasoning?
           | no  -> original response
           | yes -> inspect raw text and propose spans
                       |
                       +-- observe -> original response
                       +-- fold    -> copy changed fields only
                       |
                       +-- hold a candidate observation
                           until a later matching request
```

See [the entry point](__init__.py), [provider adapter](history.py) and [detector](detector.py). The package has no database writer, scheduler, network client or background summarizer. It does not send a warning to the model. The plugin always forwards the same request object. Errors in its detector fall back to the original provider path. Errors from the provider itself propagate. Calling the provider a second time to repair a plugin error could duplicate billable work.

The plugin can see the assembled reply even when a stream has already been displayed. It cannot retract those live deltas. In fold mode Hermes may store the shorter copy. The receipt check below controls **learning from the batch**, not whether the current reply is returned. A missing future receipt does not restore a previously folded reply.

## 3. How the detector chooses a span

### Original offsets and protected material

Split the raw thought into paragraphs and sentence-sized units, keeping character offsets. Exact surface equality includes punctuation and case. Do not rewrite spelling, normalize Unicode or remove negation. Unicode combining marks are allowed. Sentence endings include several non-Latin forms. This is a small, conservative parser with known blind spots.

Fenced code, recognized quotes and tags, indented text, list or table markers, measurements and many other technical characters exclude a paragraph from normal folding. Unclosed quotes can protect too much. Numeric prose can count as a quiet observation under a narrow rule while remaining ineligible for deletion. An empty, opaque or otherwise unanalyzable step need not advance anything.

A thought over 196,608 characters is skipped. A line over 8,192 characters protects its paragraph. A candidate prose unit has at most 384 characters. Short episodes are evaluated within a paragraph. Entire short paragraphs can also be compared as units. A gap in the eligible sequence breaks a tandem run.

### Complete cycles

For each eligible start, inspect periods from 1 through 16 in increasing order. Require three complete equal blocks, verify all member units and extend over any subsequent whole copies. The first copy remains. A partial final cycle stays in the text. An independently supported hot double has a narrower exception when it occupies the whole local scope.

```text
A B C | A B C | A B C | A D   ->   A B C | A D
A B C | A B X | A B Y         ->   unchanged
```

These letters represent complete sentences. A match on a prefix is insufficient. A distinct introduction or coda can mean the repetitions are an attributed record. Framing checks therefore veto many otherwise valid cycles. A fixed number of lookahead periods bounds the work per starting position. Extending an accepted run advances the cursor over its copies.

### Interleaved repeats

A common harder shape has an identical short paragraph A separated by changing material. We look at distances between returns of A, measured in paragraphs.

```text
A   B   A   X   Y   A   B   A   M   N   A   B   A   P   Q   A
  2       3           2       3           2       3
```

An interval pattern of length two to four must recur at least three times. The spacings must vary, each between two and five. At one fixed phase, a short intervening sequence must itself repeat exactly at least three times and account for at least half of those returns. Unrelated regular reports with a shared outcome do not qualify just because that outcome is common. A fully framed group gets an additional veto.

Only copies of A can be selected by this rule. The witness B and the variable paragraphs are not targets of that match. State from an earlier burst can extend a **newly confirmed** dense cluster when enough of it is independently periodic. A previous match by itself cannot authorize deletion. Near-misses are intentional. The rule can still confuse a regular reporting procedure with a monologue.

### Apply edits and preserve boundaries

Mark spans on the original text. Do not remove them while discovering later spans. The renderer orders them, ignores overlaps and preserves the stronger neighboring line break when possible. It refuses an empty replacement. It inserts no placeholder, summary or new instruction. The output must be a subsequence of the input. This proves that characters were not invented. It does not prove the resulting text has the same meaning.

## 4. Recover slowly, then forget

Per signature the detector remembers a quiet count, remaining observation steps and the next observation length. The signature is a 16-byte BLAKE2s digest of the exact unit or repeated block. Deletion candidates themselves are established by character equality, not by a digest alone.

| State | Evidence | Effect |
|---|---|---|
| Ordinary | A strong local pattern | Fold the qualifying copies. Start active tracking. |
| Active | Same whole-scope adjacent double | May fold the second instance. A single occurrence remains. |
| Active | Five eligible quiet steps | Enter observation for ten steps initially. |
| Observation | A confirmed relapse | Return to active tracking. Double the next observation length up to forty. |
| Observation | An ambiguous double at expiry | Allow one extra observation for confirmation. |
| Observation | Window expires without confirmation | Drop the entry. General detection still runs. |

A four-step digest history helps corroborate repeated doubles. At most 64 active or observing signatures are kept per detector. A separate in-memory menu of chat preferences is bounded to 96 sessions. The command /repguard reset restores the profile mode. It does not edit the transcript or erase prior observations. These constants are engineering choices. They are not universal statistical thresholds. Low-frequency recurrence across independent reports is deliberately hard to trigger.

### What counts as a step

The gateway cache is partitioned by session ID and a digest of routing metadata, holds at most 96 entries and evicts idle partitions after 24 hours on a later access. It is not shared across processes. A reload starts fresh. It stores digests, counters, generation markers and bounded pending state. Hashes reduce exposure but are not an anonymity guarantee.

One completed assistant batch, including parallel calls, is one candidate step. A distinct subsequent request must contain the corresponding assistant tool IDs, function names, argument digests, the reasoning actually returned and a complete contiguous set of tool results. Parallel results may arrive in a different order. A receipt proves presence, not tool success. Changed arguments, dropped fields or re-keyed tool IDs can conservatively lose an observation.

Only one pending batch is held for a partition. An unrelated next request discards it. A request cannot confirm itself. A later generation supersedes an earlier in-flight ticket. The bounded replay set is not permanent exactly-once storage. Inspect [test_adapter.py](test_adapter.py) for the intended behavior.

## 5. Integration and explicit exclusions

Version 0.2.0 removed the initial model and endpoint allowlists. A model name is an unreliable proxy for a wire contract. A local server can implement the same envelope as a hosted one. A provider can change payloads between versions. We use routing metadata only to keep observations and per-chat settings separate.

The following conditions describe the adapter boundary.

1. Hermes supplies a session ID, an API request ID and a request with a messages list. Native item streams and explicit receipt handoffs are excluded.
2. The provider returns one completed tool-call choice. Its assistant message carries a distinct, unsigned reasoning string in reasoning_content or reasoning. If both fields are present they must agree. A mirrored field is counted once.
3. All tool calls have distinct string IDs, names and arguments encoded as JSON objects in strings. Where Hermes includes a repair flag, only absent, null or false is acceptable. Unknown populated fields on the envelope, choice, message, function or tool are preserved by declining the change.
4. The default is observation. Users may opt in per chat with /repguard on. A route change while folding restores observation. /repguard demo runs a local example and cannot certify the active provider.

A supported shape does not guarantee that a server permits editing. Some [tool-replay contracts](https://api-docs.deepseek.com/guides/thinking_mode/) require complete reasoning history. Use observation mode when that is the case or when unsure. Folding may affect downstream validation, prompt caching and reconstruction. It must not be used to change signed or encrypted state. A provider does not have to expose readable reasoning at all.

For a local renderer, [local_adapter.py](local_adapter.py) illustrates a different boundary. First verify canonical events and tool receipts. Supply only eligible private steps in generation order. Retain the untouched source and derive a detached model view. Counting, preview and generation must use the same view. Recompute from originals after an append. Do not feed an already folded view back as new evidence. Do not treat imported history as fresh. Replaying a long workflow costs CPU proportional to its accumulated input. This example does not install or replace a host service.

The public distribution separates the portable component from a particular installation's diagnostics, recovery logic, routing, desktop UI, service manager and databases. It has no access to those installations. No private transcripts or original project files are included.

## Evaluation

Run `python -m unittest -v test_cases test_adapter`. [The detector suite](test_cases.py) contains 61 synthetic cases. The adapter suite separately exercises mode selection, double echoes, missing receipts, late responses, cross-route exclusions, signed payloads, provider exceptions and cooldown. No external model is used.

During development, a simpler neighbor-based detector met 12 of 22 fold targets and left 20 of 31 protected cases unchanged. The complete-cycle version met 22 of 22 and left 31 of 31 unchanged. Of the eight cases with deliberately ambiguous intent, the latter changed two. These are **development regression results**. Counterexamples informed revisions. The older prototype is not shipped and these numbers are not a held-out accuracy estimate.

The tests also check deterministic replay, original-order anchors, unchanged input, non-empty output and selected idempotence and prefix properties. They cover selected examples, not formal proofs. Deliberate repetition, paraphrase, unmarked quotations and malformed formatting remain open problems. A useful next experiment would compare the number of correct tool decisions and evidence retained on blindly labeled workflows, rather than optimizing for characters removed.

## Influences and differences

- [Learning to Break the Loop, NeurIPS 2022](https://arxiv.org/abs/2206.02369) motivated the hypothesis that repeated context can reinforce future repetition. This plugin does not train a model.
- [Gemini CLI loop detection](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/loopDetectionService.ts) inspired checking ordered cycles. Our units, bounds and response handling are specific to tool reasoning.
- [LoopGuard](https://aclanthology.org/2026.findings-emnlp.1223/) motivated combining persistent signals. We do not inspect attention, logits or KV entries.
- [Qwen Code issue 17391](https://github.com/QwenLM/qwen-code/issues/17391) illustrates false positives from transport fragments.
- [Hermes Agent middleware](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/middleware.py) provides the integration seam. The [native repetition guard](https://github.com/NousResearch/hermes-agent/blob/main/agent/repetition_guard.py) still owns its original stream protection.

These are conceptual references, not claims of endorsement. Please open an issue with a small synthetic counterexample, including a case that argues against folding entirely.
