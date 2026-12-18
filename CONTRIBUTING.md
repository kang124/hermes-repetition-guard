# Help us find the next counterexample

[中文](#欢迎带着反例来) · [Design](DESIGN.md) · [Open an issue](https://github.com/kang124/hermes-repetition-guard/issues/new)

Please send the smallest **synthetic** input that breaks a claim. A short failing example is more useful than a long private transcript. Replace the original subject matter, identifiers, tool arguments and results with invented equivalents. Preserve only the relevant order, repetitions, paragraph separators and punctuation.

## A useful report

```text
Version or commit
Python and Hermes versions
Mode and broad provider family
What I expected to keep
What I expected to fold
What actually happened
Minimal synthetic list of steps
Whether replaying the same originals gives the same result
```

Example of evidence that must survive

```python
from detector import reduce_history

story = [
    "The eastern sample arrived. The signal held.",
    "The western sample arrived. The signal held.",
    "The northern sample arrived. The signal held.",
]
assert reduce_history(story) == story
```

A useful pull request includes a failing example first, a localized change and a negative control where the same wording must remain. Run `python -m unittest -v test_cases test_adapter`. If you change the thresholds, report fold and preservation results separately. Disclose any examples you used for tuning.

We welcome independent reproductions, better handling of different writing systems, improved scope boundaries, smaller implementations and alternatives that do not change provider replay. For a new provider, document the contract and test actual message shapes, streaming assembly, incomplete responses, signed data, parallel batches and retries before proposing an opt-in adapter.

Keep issues and pull requests free of private reasoning traces, credentials, private URLs, account names, customer records and raw tool output. If a report would expose sensitive material, do not post it publicly. You do not need to share a real session to contribute.

## 欢迎带着反例来

请尽量用虚构材料构造最小案例。让大家能复制运行，并指出哪一行必须保留、哪一段可以合并、实际结果是什么。对误删和漏删，我们同样重视。

请保留与问题有关的分段、顺序、重复次数和标点。不要上传真实思考、私密对话、客户资料、密钥、登录链接或工具原始回执。提交改进时，请同时给出一个应该折叠的例子和一个绝对不能动的反例。

如果发现更好的实现，欢迎发 Issue 或 Pull Request，也可以在 MIT 许可下带着署名把代码用到自己的项目或上游。最大的帮助是告诉别人这个方案在哪些情况下会失败。
