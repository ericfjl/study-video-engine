# 三层数据契约 · contract 1

> **这是唯一权威定义处**。Vocabulary / Locations / Artifact shape 三要素只在这里和 `schemas/*.schema.json` 定义，其他文档只引用、不复述。改字段先改 schema，再改本文，再升 `contract` 版本。

## 为什么分三层

内容、教学编排、表现三件事变化频率完全不同：词表每天换，教学节奏按学科调，配色音色很少动。混在一份文件里，换词表就要碰渲染参数，重跑结果不可控。

| 层 | 文件 | 谁提供 | 引擎是否解释语义 | 变化频率 |
|---|---|---|---|---|
| 内容 | `content.json` | 用户 / 学科 adapter | **否**（`extra` 交学科校验器） | 每次出片 |
| 教学编排 | `lesson.json` | 学科包 / 用户 | 是（决定顺序、分段、复习、场景） | 按学科 |
| 表现 | `profile.json` | 学科包 | 是（映射到引擎参数） | 很少 |

## 词汇表（Vocabulary）

只列容易混淆的：

- `item`：content 里的一条清单条目，对应画面上「整表中的一行」和「顶部大字卡」。
- `cue`：一条朗读事件，一个 item 通常产生 2 个 cue（主项 + 释义）。
- `scene`：渲染原语的一次实例化，见 `references/scene_types.md`。
- `segment`：分段原则下的一集，产出一个 mp4。
- `recall`：主动回忆段，提示 → 停顿回想 → 揭示核对。
- `contract`：整数版本号，**不是**引擎版本。破坏性变更（删字段、改类型、改语义）才升 2.0；加可选字段不升。

## 位置（Locations）

```
study-video-engine/
├─ schemas/*.schema.json     契约的机器可校验定义
├─ profiles/*.json          学科 profile（general 为内置兜底）
├─ subjects/<name>/         学科包源码
├─ conformance/cases/       golden 输入与期望值
└─ <出片目录>/
   ├─ final.mp4             跟读片（mode=recall 时不产出）
   ├─ recall.mp4            回忆片（含 recall 段时产出）
   ├─ recall_plan.json      三段式精确时间轴
   ├─ review_schedule.json  间隔复习排期（只产数据，不发视频）
   ├─ build_report.json     本次渲染的过程数据
   └─ manifest.json         可复现清单
```

学科包（构建期由 `build.py` 生成）内部同构，但 `engine/` 是 **vendored 副本**：

```
study-video-english/
├─ SKILL.md
├─ engine/                  ← 从基座复制，自包含
├─ scripts/render.py
├─ profiles/english.json
├─ schemas/                 ← 校验所需，随包携带
└─ assets/
```

## 产物形状（Artifact shape）

- `final.mp4` / `recall.mp4`：720×1280、24fps、H.264 + AAC，不含字幕轨（冗余原则）。
- `recall_plan.json`：`units[]` 的 prompt/think/reveal 三段时间戳、`cues[]` 精确 `at`、总时长、装饰开关。think 段内不得有 cue 起点（静音回想）。
- `review_schedule.json`：Day 1/2/4/7/14/30 每天的 `item_indices`、覆盖量与建议，确定性轮转；不含身份与行为数据。
- `build_report.json`：items 数、cue 时间戳、每卡时长、响度实测、警告列表、`teaching_outputs` 摘要。
- `manifest.json`：输入哈希、引擎版本与源码哈希、解析后的参数、输出哈希与响度、可选 `teaching_outputs` 指纹。**同一组输入重跑，`output.sha256` 必须一致**；不一致即 bug，由 `conformance/run.py` 拦截。

## 字段速查

- `content.schema.json`：`contract`, `subject`, `title`, `items[]`（`main` 必填；`hint` / `meaning` / `speak_main` / `speak_meaning` / `extra` 可选）, `source`, `extra`。
- `lesson.schema.json`：`contract`, `teaching`（`mode` / `order` / `seed` / `segment` / `review_schedule` / `recall` / `difficulty`）, `scenes[]`, `notes`。
- `profile.schema.json`：`contract`, `name`, `display_name`, `derived_from`, `labels`（含可选 `recall_title`）, `voice.{main,meaning}`, `timing`, `loudness`, `theme`, `adapter`, `usage`, `extra`。
- `manifest.schema.json`：除输入/输出/解析参数外，可选 `teaching_outputs` 记录 recall 产物指纹（engine-v0.2.0 新增）。

**`extra` 是唯一的扩展口**：引擎不读、不校验其内部结构，由 `profile.adapter.validator` 解释。新增学科不要往契约里塞学科字段。

## 默认值来源

`profiles/general.json` 的默认值来自 Mayer 多媒体学习认知理论 + Sweller 认知负荷理论；`profiles/english.json` 的音频参数来自 2026-12-08~12-12 六轮真实听感反馈（见 `docs/decisions/` 与该 profile 的 `derived_from`）。**默认值是经验资产，改动需记录理由。**

## 版本与兼容

| 变更 | 是否升 contract |
|---|---|
| 新增可选字段 | 否（v0.2.0 的 `labels.recall_title` / `manifest.teaching_outputs` 即此类） |
| 收紧校验 / 改默认值 | 否，但要在 CHANGELOG 标出 |
| 删字段 / 改类型 / 改语义 | **是**，且 `conformance/cases/` 全量更新 |
| 引擎修 bug | 否，升 `engine-vX.Y.Z` |

学科包的 `engine_hash` 与基座 `engine/` 哈希由 `verify_vendor.py` 校验；哈希不符说明包是旧引擎构建的，应 `build.py --all` 重建。
