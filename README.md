# Hermes Repetition Guard

**通用复读检测 · Model-independent repetition detection for Hermes Agent**

[中文完整教程](README.zh-CN.md) · [设计与实验](DESIGN.zh-CN.md) · [Design notes](DESIGN.md) · [Contribute / 提交反例](CONTRIBUTING.md) · [MIT](LICENSE)

模型完成了工具操作，却把“接下来该做什么”重复说了很多遍？这个插件在新思考进入历史前识别重复周期。默认只观察，按需开启折叠。**不按模型名、提供商、网址筛选**，无需额外密钥或模型。

An agent can finish useful work while repeatedly announcing the same next step. This plugin detects repeated cycles in new tool reasoning. It starts in observation mode. **No model, vendor or server allowlist.** No extra model calls, training, API keys or inference hardware.

## 三步上手

1. **安装**　Hermes Desktop 打开 **Capabilities → Plugins → Install from Git**，填入 `kang124/hermes-repetition-guard`，选择后端插件，确认安装并启用。也可以用下面的终端命令，任选一种方法。
2. **试一下**　任务结束后重新加载 Hermes，打开一个测试对话，发送 `/repguard demo`。看到 **4 → 1** 表示本地检测器已经工作。演示不调用模型。
3. **查看和使用**　发送 `/repguard` 查看当前状态。先保持 `observe`。如果你使用的接口允许改写普通思考文本，可发送 `/repguard on` 给这个对话开启折叠。想关闭，发 `/repguard off`。

```bash
hermes plugins install kang124/hermes-repetition-guard --enable
```

> 通用指按返回内容判断。加密、签名、严格要求原文回传或根本不返回思考的服务，无法靠这个插件安全改写。演示成功不等于当前服务允许折叠。请先看[适用范围](README.zh-CN.md#使用边界)。

## Three steps to get started

1. **Install.** In Hermes Desktop open **Capabilities → Plugins → Install from Git**. Enter `kang124/hermes-repetition-guard`, select the backend plugin, review and enable it. Alternatively, run the terminal command above. Use one method.
2. **Check.** Reload the process running the chat after active work finishes. In a test chat, send `/repguard demo`. You should see **4 → 1**. This checks the detector without calling a model.
3. **Choose.** Send `/repguard` to check the mode. Stay in `observe` until you know your endpoint accepts changed reasoning. Send `/repguard on` to fold in this chat, or `/repguard off` to turn it off.

For an already installed copy, use `hermes plugins update hermes-repetition-guard` and reload the relevant Hermes process. Check `hermes plugins list --user` for the installed version. See the [official plugin guide](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/plugins.md). This is an independent project by [kang124](https://github.com/kang124).

## Commands / 对话命令

| Command | English | 中文 |
|---|---|---|
| `/repguard` | Current mode and latest observation | 查看状态 |
| `/repguard demo` | Try an invented cycle offline | 离线演示 |
| `/repguard on` | Fold eligible new tool reasoning in this chat | 当前对话开启折叠 |
| `/repguard observe` | Measure only, keep the original | 只观察，不改写 |
| `/repguard off` | Stop processing in this chat | 当前对话关闭 |
| `/repguard reset` | Restore the profile default | 恢复配置中的默认模式 |

The command changes the chat's in-memory setting. A reload or eviction can drop that override. If the route changes while folding, the chat returns to observation. Review compatibility before switching it back on.

`candidate_chars` is the number of characters proposed for removal in that reply. `confirmed` counts earlier tool batches confirmed by matching receipts. `skipped` is normal for plain answers and unsupported data. These are not token savings or a count of successful experiments.

## What gets folded?

```text
Before
Compare the drafts. Check the margins.
Compare the drafts. Check the margins.
Compare the drafts. Check the margins.

After
Compare the drafts. Check the margins.
```

A numerical series such as `Trial 1 measured 12 V. Trial 2 measured 11 V. Trial 3 measured 9 V.` stays intact. The detector uses text structure. It can still mistake intentional repetition for a loop.

## Compatibility

The algorithm is independent of model identity. The Hermes middleware needs a message list, session and request identity, a completed tool-call response, and unsigned plain-text reasoning in a supported envelope. It does not infer compatibility from a model's name. See the [wire contract](DESIGN.md#integration-and-explicit-exclusions).

| Input | Behavior |
|---|---|
| Standard tool reply with eligible `reasoning_content` or `reasoning` | Observe, or fold when enabled |
| Ordinary reply, user message, tool results or previously sent history | Leave unchanged |
| Missing reasoning, signed or encrypted state, typed content or unsupported envelopes | Pass through |
| Server with exact replay requirements | Keep observation mode. Host integrators can use [local_adapter.py](local_adapter.py) after receipt verification. |

**Folding changes the bytes of new reasoning.** An endpoint may reject modified replay even when the field looks editable. Some services require the complete original reasoning. If unsure, use observation mode. Disabling cannot reconstruct text already folded. The plugin does not interrupt live generation, refund spent tokens, rewrite old chats or fix unrelated tool loops.

## Persistent settings and removal

For a menu, run `hermes plugins config hermes-repetition-guard` in a terminal. Alternatively merge this entry into the existing profile's `config.yaml` without replacing other plugin settings.

```yaml
plugins:
  entries:
    hermes-repetition-guard:
      settings:
        mode: observe
```

Choose `observe`, `fold` or `"off"`. A profile-wide fold default affects new chats on compatible routes. Prefer a per-chat trial first. To disable the plugin for the profile, use `hermes plugins disable hermes-repetition-guard` and reload Hermes.

## Reproduce and challenge the design

From a checkout, with Python 3.10+ and no external packages, run

```bash
python -m unittest -v test_cases test_adapter
```

[61 synthetic cases](test_cases.py) include 22 folding targets, 31 preservation targets and 8 ambiguous examples. The [adapter tests](test_adapter.py) exercise retries, isolation, unknown model names, commands, stale replies and immutable requests. We also tested installation from a local Git source and command dispatch on Hermes 1.0.6 with synthetic responses. We did not test every service or perform a live paid benchmark.

Read the [development story and algorithms](DESIGN.md), inspect [detector.py](detector.py), or [send a small counterexample](CONTRIBUTING.md). Please use invented examples. Never post private chats or private reasoning logs.

Created by **kang124** with AI-assisted implementation and adversarial review. [MIT License](LICENSE).
