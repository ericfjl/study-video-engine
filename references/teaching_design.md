# 教学设计依据与默认值理由

> 这一层是本项目最该被认真对待的资产。**教学理论不是写进文案的卖点，是变成字段与默认值的工程约束。**
> 外部印证（2026）：「AI+教育 是以技术为出发点，教育+AI 则是从教育需求出发，让技术顺着教育的逻辑走……教育理论必须前置」。

## Mayer 多媒体学习理论 + Sweller 认知负荷理论

| 原则 | 落到契约 | 默认值 | 现状 |
|---|---|---|---|
| **信号原则**（cueing，突出关键内容） | 整表一屏、读到哪条哪条放大发亮 | `lesson.teaching.mode: highlight` | ✅ 已经是教科书级实现，产品最强科学背书 |
| **分段原则**（切成小段、可自定步调） | `lesson.teaching.segment` | `max_items: 120`, `max_seconds: 300`, `split: false` | ✅ 契约已就位，渲染分集留 v0.2 |
| **一致性原则**（删掉无关装饰） | `profile.theme` | `particles: 0`, `progress: false` | ✅ 已改；旧包 `theme_default.json` 是 70/true，违反此原则 |
| **冗余 / 模态原则**（别让画面文字 + 字幕 + 旁白三重叠加） | 只保留「画面文字 + 语音」双通道 | 不加字幕轨 | ✅ 见 ADR-0005 |
| **空间 / 时间邻近 + 拟人化人声** | 大字卡与高亮行同屏同步 | `timing.mode: variable`，跟随真实语音长度 | ✅ 母语级神经语音优于机器合成音 |

**为什么信号原则值钱**：竞品（Vibe 科普短片、跟读 App 的固定视频）都不做「整表一屏 + 当前条高亮」。它同时解决进度感知与上下文保持，是认知理论直接给出的产品形态，不是审美选择。

## 间隔重复 + 主动回忆（SRS / Retrieval Practice）

被动看一遍 ≠ 记住。真正提升留存的是「遮住答案 → 主动回想 → 揭示核对」和 Day 1/2/4/7/14/30 的复习节奏。

- `lesson.teaching.review_schedule`：默认 `[1, 2, 4, 7, 14, 30]`
- `lesson.teaching.recall`：`prompt_seconds: 2.5` / `reveal_seconds: 1.5` / `hint_policy: none`
- `lesson.teaching.mode: mixed` → 先跟读后回忆

**实现成本低、差异化最大**：把产品从「跟读视频生成器」升级成「复习材料生产线」。契约字段与校验在 v0.1.0 就位，`recall` 原语与排期渲染在 engine-v0.2.0 落地。

**落地形态（v0.2.0）**：`recall.mp4` 是独立成片，不改已验证的整表跟读画面。每条固定 `prompt → think(静音 2.5s) → reveal`；`hint_policy` 三档（none / first_letter / meaning）都不允许提示含完整答案，`first_letter` 不朗读以免从读音泄露。`review_schedule.json` 按 Day 1/2/4/7/14/30 确定性轮转，覆盖量递增（10 条示例为 2/3/4/5/10/10），末日覆盖全部条目；**只产建议数据，不自动发视频、不采集学生行为**（ADR-0007）。跟读片、回忆片、复习排期共用 `adapter.order_indices()` 的同一编排顺序。

竞品（Vibe 科普短片、跟读 App）全部是被动播放，没有「遮住答案 → 留白回想」这一段；这是目前差异化最大、且实现成本最低的能力。`conformance/run.py` 有 7 条断言专门守住它的教学语义（静音回想、不泄露答案、排期确定性、顺序一致、无装饰）。

## 英语跟读的黄金参数（来自六轮真实听感反馈）

`profiles/english.json` 的每一项都有来源。这不是「调着好玩」，是**记录错误过程而非仅结果、并反哺参数**的闭环产物。

| 参数 | 值 | 来源（反馈轮次） |
|---|---|---|
| `voice.main.voice` | `en-US-AvaNeural` | 第 2 轮：GPT-SoVITS 零样本克隆读音飘，5 个 TTS 音色试听后选 Ava |
| `voice.main.tempo` | `0.85` | 第 3 轮：「中文快、英文慢，搞反了」——主项是英文，要慢 |
| `voice.main.eq` | 高通90 + 3k/6.5k 提升 + 低通9000 | 第 3 轮：「英文不够清晰」——低通 3200Hz 滤掉了 s/t/th/f 辅音 |
| `voice.meaning.tempo` | `1.8` | 第 3 轮：中文释义快速带过，别喧宾夺主 |
| `voice.*.target_db` | `-12` / `-12` | 第 3、5 轮：中英等响；早期 -16/-27 主次失衡 |
| `timing.mode` | `variable` | 第 4 轮：嫌固定窗口太慢，改跟随真实语音时长，414 词 31分→25分51秒 |
| `timing.gap` | `0.5` | 第 4 轮：词间只留净间隔，消除长段静音 |
| `loudness.*` | acompressor+loudnorm(-11)+alimiter → boost(+2.5dB, limit 0.89) → mux -1.5dB | 第 5 轮：反复调参，成片 -14.01 LUFS / -0.93 dBTP |

**踩坑经验（写进 ADR-0006 与 conformance 断言）**：

1. 「声音比广告小」的根因不是峰值低，而是峰值已满、平均响度低；只加 `volume` 会削波且更闷。
2. `alimiter level=true` 会补偿增益推高峰值；真峰值超标时降 `mux_gain`，别改音轨。
3. AAC 编码约 1dB 真峰值过冲，mux 时留 -1.5dB 余量。
4. 变速必须用 ffmpeg `atempo`，不能用 `np.interp` 线性插值硬压语音（会失真、发紧发尖）——第 1 轮的根因。
5. 零样本克隆读音不稳定，要标准读音就用母语级 TTS。
6. 缓存按 `md5(voice|rate|pitch|vol|text)` 内容寻址，不能按 cue 序号命名（会串音）。

## 边界

- 竖屏固定 720×1280，不带插画、不带字幕轨。
- 词表 200+ 条时整表字号会压到约 13px，用 `segment` 分集。
- `edge_tts` 需要联网；离线可出纯画面/纯 BGM 版，交付时如实说明。
- 中文释义在 fixed 模式下会自动动态提速（上限 4x）防溢出；variable 模式无此问题。
