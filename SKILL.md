---
name: study-video-engine
description: 学科学习视频的渲染引擎与契约基座，面向开发/扩展者。把 content.json（内容）、lesson.json（教学编排）、profile.json（表现）三层契约校验后渲染成 720×1280 竖屏跟读视频与 recall 主动回忆视频，产出 final.mp4 / recall.mp4、recall_plan.json、review_schedule.json、build_report.json 与可复现的 manifest.json；内置 general profile 可单独出片，并提供 build.py 把引擎内联成自包含学科包、conformance 一致性测试与 validate.py 契约校验。当用户要「搭基座 / 新增一个学科包 / 派生学习视频 skill / 校验契约兼容性 / 构建 study-video-* 套件」时使用。做具体学科的成品视频请用对应的学科 skill（study-video-english / hanzi / math），本 skill 不面向最终家长用户。
display_name: 学习视频引擎
display_name_en: Study Video Engine
description_zh: "学科学习视频的引擎与契约基座。三层数据契约（内容 / 教学编排 / 表现）经校验后渲染为 720×1280 竖屏跟读视频，并支持 recall 主动回忆三段式（提示 → 静音回想 → 揭示核对）与 Day 1/2/4/7/14/30 间隔复习排期；同输入重跑结果字节一致并附可复现清单。内置 general profile 可单独出片；提供构建期内联、一致性测试与新学科脚手架，供派生 study-video-english / hanzi / math 等自包含学科包。"
description_en: "Engine and contract base for subject learning videos. Validates a three-layer contract (content / lesson / profile) and renders 720x1280 vertical follow-along videos with byte-identical reproducibility and a manifest. Ships a general profile, build-time vendoring, a conformance suite and a scaffolding template for self-contained subject skills."
version: 0.2.0
author: ericfjl
visibility: public
metadata:
  contract: 1
  suite: study-video-suite
  role: engine
examples_zh:
  - 用 study-video-engine 校验我的 content.json 和 lesson.json 是否符合 contract 1
  - 基于基座派生一个新的物理学科包，并跑一遍 conformance 自证兼容
  - 用 general profile 把这份知识点清单渲染成竖屏跟读视频
examples_en:
  - Validate my content.json and lesson.json against contract 1
  - Derive a new physics subject skill from the engine and run the conformance suite
  - Render this knowledge list into a vertical follow-along video using the general profile
---

# 学习视频引擎（基座）

本 skill 是**开发期工具与运行时引擎**，不是给家长用的成品。做具体学科视频请用 `study-video-english` / `study-video-hanzi` / `study-video-math`。

## 三重身份

| 角色 | 何时执行 | 产物 |
|---|---|---|
| 运行时引擎 `engine/` + `scripts/render.py` | 每条视频的每一帧 | `final.mp4` / `recall.mp4`、教学编排产物、报告、清单 |
| 构建期打包器 `build.py` | 每次发学科包 | 自包含、可单装的学科包目录 |
| 脚手架 `templates/subject-skill/` | 新建学科包一次 | SKILL.md + profile + adapter 骨架 |

学科包 zip 里**带着 `engine/` 源码**，不是运行时反过来依赖本目录。

## 快速开始

```bash
# 1) 环境自检
python scripts/check_env.py

# 2) 校验三层契约
python scripts/validate.py --content assets/example_content.json \
  --lesson assets/example_lesson.json --profile profiles/general.json

# 3) 预览画面（不出音频）
python scripts/render.py --content assets/example_content.json \
  --lesson assets/example_lesson.json --profile profiles/general.json \
  --out out/ --preview

# 4) 出片
python scripts/render.py --content ... --lesson ... --profile ... --out out/

# 4b) 主动回忆（lesson 的 mode 设为 mixed 或 recall）
python scripts/render.py --content assets/example_content.json \
  --lesson assets/example_lesson_recall.json --profile profiles/english.json \
  --out out_recall/ --preview

# 5) 一致性自检 + 构建学科包
python conformance/run.py
python build.py --subject english --out ../dist/
```

## 契约

**唯一权威定义**：`references/contract.md` 与 `schemas/*.schema.json`（`contract: 1`）。字段细节不要在别处复述。

- `content.json`：内容层，学科给数据，引擎不解释 `extra` 语义。
- `lesson.json`：教学编排层，先排顺序、分段、复习节奏，再排画面。
- `profile.json`：表现层，配色、音色、节奏、学科校验器。

新增字段先改 schema → 改 contract.md → 判断是否升 `contract` 版本。

## 硬规则（来自 docs/decisions/）

不评分、不碰教材版权、不做 LLM 创作、无运行时依赖、不加字幕轨、默认关粒子与进度条、复习排期不自动发视频。理由见 `docs/decisions/` 下各 ADR（0007 是 recall 实现边界）；能自动检的已写进 `conformance/run.py`。

## 扩展

读 `references/extension.md`：如何新增一个学科包并跑过 conformance 自证兼容。核心成本 ≈ 1 个 profile + 1 个 adapter + 少量资产。

## 参考文件

- `references/contract.md` — 三层契约完整定义
- `references/extension.md` — 派生新学科
- `references/teaching_design.md` — Mayer / SRS 设计依据与默认值理由
- `references/scene_types.md` — 渲染原语
- `schemas/` — 机器可校验定义
- `conformance/` — 一致性测试套件
