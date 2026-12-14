# Changelog（引擎独立发版 engine-vX.Y.Z）

契约版本 `contract` 与引擎版本分离：破坏性字段变更才升 contract。

## engine-v0.2.0 — 2026-12-14

补齐 v0.1.0 所列未实现项中的**主动回忆 + 间隔复习排期**，并把它做成实际渲染而非只出 JSON。契约仍为 `contract: 1`（只新增可选字段，不升版本）。

- 新增 `engine/recall.py`（教学编排，纯函数）与 `engine/recall_render.py`（三段式渲染）。**不改** `make_study_v2.py` 的整表跟读主链路，保护已验证的确定性。
- `recall` 原语可用：prompt 提示 → think 静音回想 → reveal 揭示核对；think 段无任何 cue、不显示答案，时长取 `recall.prompt_seconds`。`hint_policy` 三档均不泄露完整 main。
- 两遍时间轴：估算取 cue 列表 → 真实 TTS 实测时长回填精确 `recall_plan.json`；语音按 `at` 精确放置不压缩，复用两步响度链，缓存内容寻址。
- `recall.mp4` 三态画面（答案只在 reveal 出现），无粒子 / 无进度条 / 无 BGM；复用已验证引擎的字体、配色与音频解码。
- `review_schedule.json`：Day 1/2/4/7/14/30 确定性轮转，覆盖量递增，末日覆盖全部条目；**只产建议数据，不自动发视频、不采集行为**（ADR-0007）。
- `adapter.order_indices()` 抽出索引序列，跟读片 / 回忆片 / 复习排期共用同一教学编排顺序。
- 新增可选字段 `profile.labels.recall_title`、`manifest.teaching_outputs`（产物指纹），schema 与 `references/contract.md` 同步；`contract` 保持 1。
- 新增 `assets/example_lesson_recall.json`（mixed 示例）；`docs/decisions/0007` 固化实现边界。
- `conformance/run.py` 从 15 条扩到 **22 条断言**，新增 7 条守护 recall 教学语义；`verify_vendor.py` 与 `engine_self_contained` 纳入两个新引擎文件。
- 实测：`mode=recall` 完整出片 10 单元 / 30 cue / 92.71s / 1,035,105 bytes，**两次重跑 `recall.mp4` 字节一致**（`6de667f9…`）；10/10 静音回想段无 cue。

### 仍未实现

- `segment.split` 分集渲染（契约与警告已就位）。
- `stroke` / `diagram` 原语、难度档位、讲解人格：随学科包开发。
- 三个学科包中仅 `english` 有源码骨架；`hanzi` / `math` 为 planned。

---

## engine-v0.1.0 — 2026-12-14

首个可运行基座骨架，品牌主线定为 `study-video-engine` / `study-video-*`。

- 三层契约落地：`schemas/{content,lesson,profile,manifest}.schema.json`，`contract: 1`，权威定义收在 `references/contract.md`。
- 引擎收敛：从 `local-video-renderer` v1.3.0 复制 8 个已验证脚本进 `engine/`，**不重写出片逻辑**；新增 `contract.py` / `adapter.py` / `timeline.py` / `manifest.py` 作为契约驱动层。
- 单一入口 `scripts/render.py`：契约 → 校验 → 词表/参数翻译 → 出片 + `build_report.json` + `manifest.json`。
- `conformance/run.py` 第一个写完：断言覆盖 schema 合法性、默认关装饰、零压缩、两步响度链参数、profile 参数溯源、确定性 manifest 形状。
- `docs/decisions/` 6 条 ADR 固化拒绝清单（不评分 / 不碰教材 / 不做 LLM 创作 / 无运行时依赖 / 不加字幕轨 / 默认关装饰）。
- `profiles/english.json` 从 v1.3.0「紧凑大声全音标版」六轮真实听感反馈收敛，逐项注明来源；`profiles/general.json` 为内置兜底。
- `assets/theme_default.json` 由 `particles: 70 / progress: true` 改为 `particles: 0 / progress: false`（Mayer 一致性原则）。
- `build.py --subject` 构建期内联 + `verify_vendor.py` 哈希校验；`skills.json` 降级为构建清单/版本锁。
- `profile.usage` 反馈回路契约口子先留（默认关），不实现采集。

### 尚未实现（明确标注，避免误当成已有能力）

- `recall` 场景与间隔复习排期：契约字段与校验已就位，渲染实现留 engine-v0.2.0。
- `stroke` / `diagram` 原语、难度档位、讲解人格：随学科包开发。
- 三个学科包中仅 `english` 有源码骨架；`hanzi` / `math` 为 planned。
