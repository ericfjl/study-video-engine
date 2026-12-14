# 一致性测试套件

`python conformance/run.py` —— 基座自检（15 条断言）。
`python conformance/run.py --subject ../dist/study-video-english` —— 构建出的学科包自证兼容。
`python conformance/run.py --subject <第三方包目录>` —— 第三方派生的第 4、5 个学科包同样跑这个。

**这是把「我的代码」变成「可被依赖的规范」的唯一技术动作**，也是整个仓库里最有壁垒价值的文件。所以它第一个写完，且优先于任何新渲染原语。

## 断言分组

| 组 | 断言 |
|---|---|
| 契约与校验器 | schema 齐备可解析、零依赖校验器自检、schema 能拦下错误契约、golden 契约全字段吻合 |
| 拒绝清单 | 所有 profile 关装饰/关采集、引擎代码与主题默认值关装饰、无运行时依赖、ADR 拒绝清单完整 |
| 经验参数溯源 | 黄金参数可溯源、两步响度链齐备、shuffle 必须有 seed |
| 产物与自包含 | content→TSV→cards 往返、教学计划默认值、manifest 形状与确定性、基座 engine 自包含 |
| 学科包（`--subject`） | engine 哈希与基座一致、包名与 SKILL.md name 对齐、profile 合法 |

`cases/expected.json` 是 golden 用例：用模板 10 词词表 + example_lesson + english profile 锁定关键字段。

## 加断言的规矩

改默认值 → 先改 `schemas/` 与 `references/contract.md` → 更新 `docs/decisions/` 对应 ADR → 再改这里的断言与 `cases/expected.json`。**只改代码不改断言，等于把壁垒拆了。**

## 端到端实测（2026-12-14）

不只跑静态断言，实跑了完整链路两次：

```
python scripts/render.py --content assets/example_content.json \
  --lesson assets/example_lesson.json --profile profiles/english.json --out <dir>
```

- 10 词 / 33.3s / 798 帧 / 749,214 bytes，成片 -13.92 LUFS / -1.41 dBTP（接近满意版 -14.01 / -0.93）。
- **两次重跑 `final.mp4` 字节一致**：SHA-256 `c92f61810ddebee6059b46779875ea817a45e564afb2dce19185f17035b6ada3`；`inputs` / `resolved` / `engine_hash` 亦一致。确定性承诺成立，不是口号。
- 构建出的 `study-video-english` 从**外部目录**独立调用可出预览帧，证明自包含；官方 `quick_validate.py` 返回 `Skill is valid!`。
- `verify_vendor.py` 11/11；`conformance/run.py --subject` 16/16。

## 已知边界（如实记录，不冒充已实现）

- `recall` / `stroke` / `diagram` 场景：契约字段与校验就位，渲染留 engine-v0.2.0；`timeline.warnings()` 会显式列出 `unimplemented_scenes`。
- 分段渲染 `segment.split` 尚未实现，`warnings()` 会提示。
- 10 词这类短清单时，整表区域在画面下半部、中部留白较多（原有「列表区域内居中」策略）。属视觉微调，未擅自改动已验证的渲染代码。
- 完整出片（含 edge-tts 联网合成）不在自检里跑，避免 CI 依赖网络；自检覆盖契约、参数、产物形状与确定性。
