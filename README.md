# study-video-engine

学科学习视频的**渲染引擎与契约基座**。品牌主线 `study-video-*`。

> 本仓库是 GitHub 上的开发源码，**不上架技能市场**。上架的是由 `build.py` 构建出来的三个自包含学科包：
> `study-video-english` / `study-video-hanzi` / `study-video-math`。

## 它是什么（以及不是什么）

不是脚手架。同一个仓库在三个时刻扮演三个角色：

| 角色 | 何时执行 | 产物 |
|---|---|---|
| 运行时引擎 `engine/` | 每条视频的每一帧 | `final.mp4` / `recall.mp4` + `recall_plan.json` / `review_schedule.json` + `build_report.json` + `manifest.json` |
| 构建期内联 `build.py` | 每次发学科包 | 自包含学科包（内含 `engine/` 源码副本） |
| 脚手架 `templates/subject-skill/` | 新建学科包一次 | SKILL.md + profile + adapter 骨架 |

判据：解压任意学科包 zip，`engine/` 在不在里面、有没有被逐帧调用。**在，所以它是引擎。**

## 与现有开源项目的区别

差别不在「能不能画动画」，在四件事：**谁写代码、谁决定教学顺序、结果可不可复现、换学科要不要重写。**

现有开源（Manim / Remotion / `vibe-knowledge-film` / HanziWriter）要么是「给会写代码的人做动画的库」，要么是「单个品类做到底的 skill」；这里是「给不会写代码的人做学习材料的生产线」——输入是老师发的那张词表，输出是 mp4 + 可复现清单，教学编排是显式 JSON 而不是代码。

## 快速开始

环境：Python ≥ 3.9、Pillow、numpy、ffmpeg/ffprobe；旁白合成另需 `edge_tts`（联网）。

```bash
python scripts/check_env.py
python scripts/validate.py --content assets/example_content.json \
  --lesson assets/example_lesson.json --profile profiles/general.json
python scripts/render.py --content assets/example_content.json \
  --lesson assets/example_lesson.json --profile profiles/general.json \
  --out out/ --preview
# 主动回忆（mixed = 跟读片 + 回忆片；recall = 只出回忆片）
python scripts/render.py --content assets/example_content.json \
  --lesson assets/example_lesson_recall.json --profile profiles/english.json \
  --out out_recall/ --preview
python conformance/run.py
python build.py --subject english --out ../dist/
```

## 三层契约

`contract: 1`，唯一权威定义在 `references/contract.md` 与 `schemas/*.schema.json`。

| 文件 | 层 | 谁给 |
|---|---|---|
| `content.json` | 内容 | 用户 / adapter；引擎不解释 `extra` 语义 |
| `lesson.json` | 教学编排 | 学科包 / 用户；决定顺序、分段、复习节奏、场景 |
| `profile.json` | 表现 | 学科包；配色、音色、节奏、科目校验器 |

单一入口 `scripts/render.py`。`highlight` 只出跟读片；`mixed` 额外出 `recall.mp4`（提示 → 静音回想 → 揭示核对）与 `recall_plan.json` / `review_schedule.json`；`recall` 只出回忆片。复习排期是给用户看的建议数据，不自动发视频。**同一组输入重跑，`manifest.output.sha256` 必须一致**，由 `conformance/run.py` 拦截。

## 设计依据与拒绝清单

`references/teaching_design.md` 写清 Mayer 多媒体学习理论（信号/分段/一致性/冗余/邻近）与 SRS 检索练习如何变成默认值；`docs/decisions/` 用 ADR 固化**拒绝清单**（0007 专门写 recall 的实现边界）：

不评分 · 不碰教材版权 · 不做 LLM 创作 · 无运行时依赖 · 不加字幕轨 · 默认关粒子与进度条 · 素材不进包。

## 派生新学科

见 `references/extension.md`。成本 ≈ 1 个 profile + 1 个 adapter + 少量资产；跑 `conformance/run.py` 自证兼容。第三方派生的第 4、5 个学科包同样适用。

## 目录

```
engine/        渲染与音频引擎（构建期 vendored 进学科包）
scripts/       render.py 单一入口、validate.py、preview.py、check_env.py
schemas/       契约的机器可校验定义
profiles/      general（内置兜底）与 english（实战参数）
assets/        主题、示例契约与词表
conformance/   一致性测试套件（第三方自证兼容）
docs/decisions/ ADR 拒绝清单
subjects/      学科包源码
templates/     新学科脚手架
build.py       构建期内联
verify_vendor.py  校验包内 engine 哈希
```

## 版本

引擎独立发版 `engine-vX.Y.Z`，见 `CHANGELOG.md`。当前 **engine-v0.2.0**：recall 主动回忆与间隔复习排期已进渲染，22 条一致性断言全过，`recall.mp4` 两次重跑字节一致。契约版本 `contract` 与引擎版本分离：只有破坏性字段变更才升 `contract`（v0.2.0 只新增可选字段，仍为 1）。

## 合规

内容一律由用户提供；仓库内只放模板词表与示例数据，不放教材、不放下载素材、不放真实学生数据。`profile.usage` 是反馈回路的契约口子，默认关、不出设备。
