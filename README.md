# Hermes Repetition Guard

**Keep the decision. Fold the echo.** · **保留判断，折叠重复。**

[中文说明](README.zh-CN.md) · [How it works](DESIGN.md) · [设计与实验记录](DESIGN.zh-CN.md) · [Report a counterexample](CONTRIBUTING.md) · [MIT](LICENSE)

### 中文简介

这是 [kang124](https://github.com/kang124) 发起的 Hermes Agent 社区插件。模型可能每步都拿到了新结果，下一步却又读到了自己反复说过的话。本项目尝试在新工具思考进入历史前识别完整的重复周期，保留首份和发生变化的证据。没有关键词黑名单，不额外调用模型。

**默认只观察。** 可选折叠适用于文档列出的 DeepSeek 接口。本地推理服务可使用独立检测器和接入示例。项目包含 61 个多语言合成案例。欢迎提交反例，尤其是那些看着像复读，却绝不能删的内容。[中文安装说明](README.zh-CN.md) · [设计历程与取舍](DESIGN.zh-CN.md)

### English overview

An experimental [Hermes Agent](https://github.com/NousResearch/hermes-agent) plugin for a specific kind of loop. An agent finishes a tool step and makes real progress, yet its reasoning repeats a sentence again and again. When the next request includes that reasoning, the model sees its own repetitions as examples.

This project looks for a repeating **structure** in newly completed tool reasoning. It has no list of forbidden phrases. It adds no model calls, needs no GPU of its own, and never initiates a retry. The detector runs on the Python standard library.

> **Default mode is `observe`.** It reports candidate character counts and returns the original response. The optional `fold` mode changes eligible reasoning before Hermes stores it. Read [compatibility](#compatibility) before enabling it. This is an independent community project by [kang124](https://github.com/kang124).

## A 30-second experiment

From a checkout of this repository, with Python 3.10 or newer, run the following offline.

```bash
python - <<'PY'
from detector import reduce_history

cycle = "Compare the drafts. Check the margins. "
print(reduce_history([(cycle * 4).strip()])[0])
print(reduce_history(["Recheck the draft. " * 4 + "The caption still overlaps."])[0])
print(reduce_history(["Trial 1 measured 12 V. Trial 2 measured 11 V. Trial 3 measured 9 V."])[0])
PY
```

Expected output

```text
Compare the drafts. Check the margins.
Recheck the draft. The caption still overlaps.
Trial 1 measured 12 V. Trial 2 measured 11 V. Trial 3 measured 9 V.
```

The example exercises the detector directly. The Hermes integration only examines eligible tool-call replies. It never applies this operation to your prompt, a tool result, a visible final answer or a previous chat.

## Install

Start with a disposable profile or test conversation. Review the code before enabling any third-party plugin. This repository is a plugin package at its root.

```bash
hermes plugins install kang124/hermes-repetition-guard --enable
hermes plugins list --user
```

Restart the Hermes process that runs your conversation after ongoing work finishes. A gateway and a CLI can run under different profiles. Use the same profile to install and configure the plugin. Look for `hermes-repetition-guard registered mode=observe` at INFO level. No additional API key or reasoning-stream setting is needed.

If the managed installer is unavailable, a manual Git checkout in your **active** Hermes home also works on compatible installations. Use one installation method.

```bash
mkdir -p "${HERMES_HOME:-$HOME/.hermes}/plugins"
git clone https://github.com/kang124/hermes-repetition-guard.git \
  "${HERMES_HOME:-$HOME/.hermes}/plugins/hermes-repetition-guard"
hermes plugins enable hermes-repetition-guard
```

The installer and plugin interface are documented in [Hermes plugins](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/plugins.md). Registration and mode changes were tested with Hermes 1.0.6 using a clean local Git checkout and synthetic provider responses. A fresh package-manager bootstrap and live provider acceptance have not been verified.

## Choose a mode

Merge the following into the existing `plugins` section of the active profile's `config.yaml`. Keep your other plugin entries and enablement settings.

```yaml
plugins:
  entries:
    hermes-repetition-guard:
      settings:
        mode: observe
```

| Mode | What Hermes receives | What you can inspect |
|---|---|---|
| `observe` | The original response object | An INFO message with `candidate_chars` when the detector proposes a reduction |
| `fold` | A copy with eligible repeated reasoning reduced | The number of characters removed from that reasoning field |

Only choose `fold` if your provider permits the altered history and you accept possible loss of intentional repetition. Restart the active process after changing modes. To stop modifying future replies, switch back to `observe` or disable the plugin.

```bash
hermes plugins disable hermes-repetition-guard
```

Reload the process after disabling. Past folded text cannot be recovered by disabling this plugin. It never keeps a second raw transcript. Avoid stacking this with another plugin that edits the same reasoning fields.

## Compatibility

| Path | Scope |
|---|---|
| Hermes 1.0.6, direct DeepSeek Chat Completions | The bundled middleware recognizes `deepseek-v4-pro`, `deepseek-flash` and `deepseek-v4-flash`, providers `custom` or `deepseek`, and `https://api.deepseek.com` with optional `/v1`. Active session and request IDs are required. |
| Other compatible local hosts | [local_adapter.py](local_adapter.py) is an explicit integration example. Your renderer must distinguish verified private steps from imported history and run after receipt verification. Installing the plugin does not patch a local inference server. |
| Other providers, signed or opaque blocks, typed content, plain final answers, incomplete responses | Passed through. The standalone detector can be evaluated on synthetic input independently of provider support. |

[DeepSeek's thinking-mode documentation](https://api-docs.deepseek.com/guides/thinking_mode/) requires full reasoning replay when using tools. Folding preserves the field but changes its bytes. The provider can reject or behave differently with such a replay. Start with observation. Never remove signatures or weaken a host's receipt checks to make this work.

This plugin sees the completed response. It cannot undo tokens already generated, repair an earlier summary or rescue a call stuck in a live stream. Your existing stream guard remains important.

## Reproduce the evaluation

```bash
python -m unittest -v test_cases test_adapter
```

The tests need no account, network or model. They include 61 synthetic detector cases across several writing systems, plus adapter checks. Of those 61 cases, 22 are intended to fold and 31 must remain intact. Eight carry ambiguous intent and are reported separately. [The evaluation notes](DESIGN.md#evaluation) explain why passing this suite does not establish a real-world error rate.

## Where to read the code

- [detector.py](detector.py) splits protected and eligible ranges, finds exact cycles and tracks recovery.
- [history.py](history.py) checks provider eligibility, correlates tool receipts and prevents duplicate credit.
- [__init__.py](__init__.py) registers a single execution middleware with a single provider call.
- [test_cases.py](test_cases.py) and [test_adapter.py](test_adapter.py) document the decision boundaries with executable examples.

## Invitation

The most useful contribution is a small case where we got the decision wrong. Show what must survive and what could safely disappear. Please use invented examples and read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue. Alternative designs, independent benchmarks and upstream reuse are welcome.

Created by **kang124** with AI-assisted implementation and adversarial review. Distributed under the [MIT License](LICENSE).
