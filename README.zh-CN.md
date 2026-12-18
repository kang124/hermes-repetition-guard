# Hermes Repetition Guard

**让下一步读到前面的发现，少读几遍重复的自我催促。**

[English](README.md) · [设计历程、算法与反例](DESIGN.zh-CN.md) · [英文技术说明](DESIGN.md) · [参与改进](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

这是 [kang124](https://github.com/kang124) 发起的独立社区项目。最初的问题发生在一段很长的工程对话里。模型每隔一会儿都能调用工具、取得新结果，可在两次行动之间，它会把同一句话重复很多遍。工具明明在推进，思考却越来越像前一次的翻版。

我希望在重复开始累积时就能识别它，同时保住真正的发现。插件观察新工具回复中的无签名思考文本，识别完整的重复周期。无需编写关键词黑名单，无需额外模型、显卡或 API 请求。

> **初次安装默认只观察。** `observe` 模式保持原回复不变。开启 `fold` 后，符合条件的新思考会在写入 Hermes 历史前折叠，原始冗余文本不会另存。建议先用测试会话评估。

## 先用一个例子试试

下载仓库后，在仓库目录用 Python 3.10 或更新版本运行，无需登录或联网。

```python
from detector import reduce_history

print(reduce_history(["再想一步。再核对。" * 4])[0])
print(reduce_history(["再核对一下。" * 5 + "第三页的标题还没改。"])[0])
print(reduce_history(["第一次测量 12 V。第二次测量 11 V。第三次测量 9 V。"])[0])
```

输出应为

```text
再想一步。再核对。
再核对一下。第三页的标题还没改。
第一次测量 12 V。第二次测量 11 V。第三次测量 9 V。
```

同一个动词反复出现，并不足以说明有问题。最后一个例子里三次测量都必须保留。

## 安装

请先看一遍代码，使用你实际运行 Hermes 的配置环境。安装前建议等当前任务完成。

```bash
hermes plugins install kang124/hermes-repetition-guard --enable
hermes plugins list --user
```

重新加载你在用的 Hermes 进程。日志中出现 `hermes-repetition-guard registered mode=observe` 就表示已在观察模式注册。插件使用 `llm_execution` 中间件，不需要另开流式思考权限，也不需要额外密钥。

如果托管安装器尚未准备好，可选用下面的 Git 方式。两种方式任选其一，目录使用当前配置环境的 Hermes 主目录。

```bash
mkdir -p "${HERMES_HOME:-$HOME/.hermes}/plugins"
git clone https://github.com/kang124/hermes-repetition-guard.git \
  "${HERMES_HOME:-$HOME/.hermes}/plugins/hermes-repetition-guard"
hermes plugins enable hermes-repetition-guard
```

在隔离的 Hermes 1.0.6 环境中，已验证干净 Git 副本的注册、启用、两种模式和停用。托管安装器可能还需下载自己的运行时。详见 [Hermes 插件说明](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/plugins.md)。

## 什么时候开启折叠

先观察 INFO 日志。发现可折叠片段时，`candidate_chars` 表示当前步骤预计能减少的字符数。观察模式不会改变回复。确认场景适合、提供商允许修改相关文本后，把下面的配置合并到当前 `config.yaml` 已有的 `plugins` 部分，保留其他设置。

```yaml
plugins:
  entries:
    hermes-repetition-guard:
      settings:
        mode: fold
```

重新加载 Hermes。想恢复只观察时，把 `fold` 改回 `observe`。也可以停用后重新加载。

```bash
hermes plugins disable hermes-repetition-guard
```

关闭只影响未来的回复，不会还原已经折叠过的文字。不要叠加多个会修改同一思考字段的插件。

## 使用边界

| 场景 | 当前行为 |
|---|---|
| DeepSeek 官方 Chat Completions | 识别 `deepseek-v4-pro`、`deepseek-flash`、`deepseek-v4-flash`。提供商为 `deepseek` 或 `custom`，地址为 `https://api.deepseek.com` 或其 `/v1` 路径。需要有效会话和请求身份。 |
| 本地推理服务 | 提供 [独立接入示例](local_adapter.py)。需要服务端在验证原始工具回执后整理模型输入副本。安装这个插件不会自动改动本地推理服务。 |
| 签名、密文、其他未适配协议、普通最终回答、未完成输出 | 原样通过。不要为了启用插件而绕开供应商的签名和回执校验。 |

[DeepSeek 官方文档](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)要求工具场景完整回传思考。折叠会保留字段，但改变部分文本，供应商可能拒收或表现不同。真实服务端兼容性需要自行验证。

插件等本次回复生成完才处理。已经生成的费用不会退回，当前正在流式输出的重复仍可能显示，旧历史和旧摘要也不会被追溯修改。

## 验证与参与

```bash
python -m unittest -v test_cases test_adapter
```

61 个合成案例中，22 个应折叠、31 个应保留，8 个仅靠文字难以判定，单独报告。另有接口、重试、并行工具和会话状态测试。全部可以离线运行。

这套方法仍可能误伤有意重复的事实，也可能漏掉换了说法的循环。欢迎在 [Issues](https://github.com/kang124/hermes-repetition-guard/issues) 提交能推翻当前判断的最小合成例子。请勿上传真实思考全文、隐私对话、工具回执或密钥。

由 **kang124** 发起，使用 AI 辅助实现和对抗审查。采用 [MIT 许可](LICENSE)，欢迎独立改进、复用或向 Hermes 上游提出更好的实现。
