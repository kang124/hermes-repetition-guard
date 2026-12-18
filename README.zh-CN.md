# Hermes Repetition Guard · 通用复读检测插件

[English / 双语首页](README.md) · [设计历程与算法](DESIGN.zh-CN.md) · [英文技术说明](DESIGN.md) · [参与改进](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

模型有时候能一步一步完成任务，却在每次调用工具之前反复说同一句话。这个插件识别新工具思考中重复出现的完整片段，让用户先观察，再决定是否折叠。它不需要额外密钥、显卡或模型调用。

**没有模型名、服务商或服务器地址白名单。** 能否处理取决于 Hermes 实际收到的数据。换模型不用改插件代码。没有可读思考、内容带签名或服务端要求原样回传时，请看下方的使用边界。

## 第一步，安装

选择最方便的一种方式即可。

### 桌面版

1. 打开 Hermes Desktop，依次进入 **Capabilities（能力）→ Plugins（插件）→ Install from Git（从 Git 安装）**。
2. 粘贴下面这一行。

```text
kang124/hermes-repetition-guard
```

3. 选择后端插件，核对来源后确认安装、启用。等正在进行的任务结束，重新加载正在用的 Hermes 进程。不同版本的菜单位置可能不同。

### 终端版

在你运行 Hermes 的环境中执行一次。

```bash
hermes plugins install kang124/hermes-repetition-guard --enable
```

已经安装过旧版，可以更新。

```bash
hermes plugins update hermes-repetition-guard
```

## 第二步，试一下

进入一个测试对话，直接发送一条命令。

```text
/repguard demo
```

看到 **4 → 1**，说明插件和检测器在运行。它在本地用虚构句子演示，不发送聊天内容，也不调用模型。演示不会证明当前推理服务允许改写思考。

## 第三步，查看状态和开启

发送 `/repguard`。默认显示 `mode=observe`，只观察，不改变模型输出。

如果你使用的推理服务允许折叠普通思考文本，想在当前对话试用，单独发送下面这一条。

```text
/repguard on
```

随时可以在对话里切换，不用手改配置文件。

| 命令 | 功能 |
|---|---|
| `/repguard` | 看当前模式和最近一次判定 |
| `/repguard demo` | 离线演示四次重复折成一次 |
| `/repguard on` | 开启折叠，状态显示 `mode=fold` |
| `/repguard observe` | 恢复只观察 |
| `/repguard off` | 在当前对话关闭处理 |
| `/repguard reset` | 恢复配置环境的默认模式 |

这些命令作用于当前进程中的当前会话。重启、切换会话或状态被淘汰后可能恢复默认值。已开启折叠的会话检测到路由变化时会退回只观察，请先确认新接口允许折叠。

## 怎么知道它有没有工作？

| 看到的状态 | 含义 |
|---|---|
| `waiting` | 已加载，等待新的工具步骤 |
| `skipped` | 普通答复、不可读、受保护或不符合条件的回复，原样通过 |
| `candidate_chars=0` | 这次可以分析，但没找到足够证据 |
| `candidate_chars=120` | 这次检测到 120 个可折叠字符。观察模式只计数，折叠模式会处理 |
| `confirmed=3` | 有三批先前工具步骤得到了匹配回执，不代表三次实验都成功 |

如果命令没有出现，先执行 `hermes plugins list --user`，确认已启用、版本在 0.2.0 或以上，且安装到了正在聊天的那个配置环境。等任务结束后重新加载。仅有普通聊天时看不到折叠是正常现象。若状态一直显示跳过，可查[接口边界和反例](DESIGN.zh-CN.md)。

## 使用边界

- 本地和在线模型共用同一套检测逻辑。接入层需要可识别的会话和请求、消息列表、完整的工具调用回复，以及 `reasoning_content` 或 `reasoning` 中单独提供的无签名文本。可以用未见过的模型名和自定义服务地址。
- 不重写旧对话，不碰用户文字、可见答案、工具参数和回执。签名、密文、嵌在正文里的思考、没有可编辑字段的协议以及不明的扩展结构会保守跳过。它不会自动改写其他推理服务器。
- 如果服务端校验完整原始思考，即使字段可见也不要开启折叠。使用 `observe` 即可。宿主开发者可参考 [local_adapter.py](local_adapter.py)，在回执核验之后仅整理模型输入副本。
- 折叠会改变新思考文本，关闭插件无法找回先前已折叠的文字。请先试用，避免和另一个改写同一字段的插件叠加。它不终止正在进行的生成，也不能退回已经消耗的费用。

## 想长期使用同一个模式？

在终端执行 `hermes plugins config hermes-repetition-guard`，从菜单选择 `observe`、`fold` 或 `off`。如果你使用多种服务，建议保留观察为默认值，按会话开启。选择全局折叠会影响新会话。

需要手工配置时，可将这段合并到当前 `config.yaml` 的现有 `plugins` 中，保留其他条目。

```yaml
plugins:
  entries:
    hermes-repetition-guard:
      settings:
        mode: observe
```

彻底停用插件可执行 `hermes plugins disable hermes-repetition-guard`，然后重新加载 Hermes。

## 一起改进

在代码目录运行 `python -m unittest -v test_cases test_adapter` 即可离线跑测试。61 个合成案例中，22 个应折叠、31 个应保留，8 个仅凭文字难以判断，单独报告。

欢迎提交[反例](https://github.com/kang124/hermes-repetition-guard/issues)。请使用虚构内容，切勿公开私人思考、用户对话、账号凭据或客户数据。

项目由 [kang124](https://github.com/kang124) 发起，使用 AI 辅助实现和对抗审查。遵循 [MIT 许可](LICENSE)，欢迎复用、改进和上游集成。
