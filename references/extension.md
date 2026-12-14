# 派生一个新的学科 Skill

> 这是把引擎从「我的代码」变成「可被第三方依赖的规范」的入口。第三方派生的第 4、5 个学科包（拼音、物理、文言文…）同样适用。

## 前提

Agent Skills 规范**没有** `dependencies` / `requires` / `extends` 字段，技能市场也不做依赖解析。所以学科包**不能**在运行时去 `~/.workbuddy/skills/study-video-engine/` 取脚本——单装学科包会直接失败。

正确姿势：**构建期把引擎内联进学科包**。`build.py` 复制 `engine/` + `scripts/` + `schemas/` + 该学科的 profile 与资产，产出一个自包含目录。装哪个人都能单独跑。

## 五步

### 1. 起骨架

```bash
python build.py --scaffold physics --out subjects/physics
```

生成 `SKILL.md`（description 写清 what + when，且与基座/兄弟包正交）、`profiles/physics.json`、`adapters/physics.py`、`assets/` 空目录。

### 2. 写 profile（主要成本）

照 `profiles/english.json` 抄结构，逐项填：

- `voice.{main,meaning}`：音色、rate、tempo、目标 RMS、EQ 串。
- `timing`：默认 `variable`（跟随真实语音时长），`gap` / `lead_in` / `gap_main_meaning` / `lead` / `tail`。
- `loudness`：两步响度链参数，**不要凭空改**（见 `references/teaching_design.md` 与 ADR-0006）。
- `theme`：`particles` 必须为 0、`progress` 必须为 false，除非你能在 design_notes 里给出教学理由。
- `derived_from`：写清参数从哪来。**经验参数是壁垒，来源不写清就退化成魔法数字。**

### 3. 写 adapter（次要成本）

`adapters/<name>.py` 只做两件事：

1. `prepare(content)`：把 `content.json` 的 `items[]` 翻成引擎能吃的数据；可在此解释 `items[].extra`。
2. `validate(content)`：学科专属校验（例如物理公式是否平衡、汉字是否有笔顺数据）。**引擎不解释 `extra`，这是学科的领地。**

引擎侧只看 `content.items[]` 的五个标准列，其余靠 adapter 预处理进临时 TSV。

### 4. 跑一致性套件

```bash
python conformance/run.py --subject physics
```

通过即自证兼容 `contract: 1`。断言包括：schema 合法、默认关装饰、零压缩、响度链两步齐备、profile 参数可溯源、`manifest.json` 形状正确、同输入 manifest 稳定。

### 5. 构建与校验

```bash
python build.py --subject physics --out ../dist/
python verify_vendor.py ../dist/study-video-physics
python scripts/validate.py --content ... --lesson ... --profile ../dist/study-video-physics/profiles/physics.json
```

`verify_vendor.py` 校验包内 `engine/` 哈希与基座一致；不一致说明包是旧引擎构建的，重跑 `build.py --all`。

## 命名与品牌

统一 `study-video-<subject>`，展示名用「学习视频 · <学科>」，仓库在 `ericfjl/study-video-*` 命名空间，README 互相导流。推广文案里出现的名字**应当就是首个上架的包名**，否则搜索心智会沉没。

## description 写法（正交是硬要求）

`description` 是唯一的路由依据。基座写「搭基座 / 派生 / 校验契约」，学科包写「把 X 做成跟读视频」，两者不重叠。范例可参照市场里 `westock-screener` 的做法（在 description 里点明兄弟技能分工）。

## 常见错误

| 错 | 后果 | 正确 |
|---|---|---|
| 学科包运行时 import 基座目录 | 单装即失败 | 构建期 vendored |
| 往契约里塞学科字段 | contract 被污染、所有包要跟着升级 | 放 `content.items[].extra`，由 adapter 解释 |
| 改默认值不写理由 | 经验参数丢失，换维护者要重调 | 写 `derived_from` + ADR |
| 打开粒子/进度条「更好看」 | 违反 Mayer 一致性原则，conformance 直接挂 | 有教学理由再改，并同步断言 |
