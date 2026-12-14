# Changelog（引擎独立发版 engine-vX.Y.Z）

契约版本 `contract` 与引擎版本分离：破坏性字段变更才升 contract。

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
