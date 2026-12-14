---
name: study-video-english
description: 把一份英语单词表做成 720×1280 竖屏「整表一屏、读到哪条哪条放大发亮」的跟读视频，逐词标准美音朗读 + 中文释义，可选音标显示与睡前节奏。当用户（家长或老师）说「把这份单词表做成跟读视频」「做英语单词复习视频」「睡前 10 分钟单词」「整表高亮英语」时使用。搭基座、派生新学科或校验契约请用 study-video-engine；汉字与数学分别用 study-video-hanzi / study-video-math。
display_name: 学习视频 · 英语跟读
display_name_en: Study Video · English Follow-along
description_zh: "把老师发的英语词表变成竖屏跟读视频：整份清单始终一屏铺开，读到哪条哪条放大发亮，母语级标准美音逐词朗读，中文释义小声带过，音标显示在上方大字卡。本地渲染、不用账号、不用积分，同一份词表重跑结果一致。"
description_en: "Turn an English word list into a vertical follow-along video: the whole list stays on one screen while the current word enlarges and glows, read aloud by a native neural voice with a quiet Chinese gloss and IPA on the top card. Rendered locally, no account or credits, reproducible."
version: 0.2.0
author: ericfjl
visibility: public
metadata:
  contract: 1
  suite: study-video-suite
  role: subject
  engine: engine-v0.2.0
examples_zh:
  - 把今天老师发的这 20 个单词做成睡前跟读视频
  - 用这份词表做一集 10 分钟的整表高亮跟读，带上音标
  - 把这 20 个词做成先跟读、再遮住答案回想的复习视频
examples_en:
  - Turn today's 20 words into a bedtime follow-along video
  - Make a 10-minute single-screen highlight video with IPA from this list
  - Split these 100 words into two review episodes
---

# 学习视频 · 英语跟读

给家长和老师用的成品 skill。**输入是用户手里的那张词表，输出是一个 mp4**，不用写代码、不用账号、不用积分。

## 快速开始

```bash
# 1) 准备词表（UTF-8，Tab 分隔；第 2 列音标可空）
#    main  hint  meaning

# 2) 先预览画面
python scripts/preview.py --content my_content.json --lesson my_lesson.json \
  --profile profiles/english.json --out out/

# 3) 出片
python scripts/render.py --content my_content.json --lesson my_lesson.json \
  --profile profiles/english.json --out out/
```

`my_content.json` / `my_lesson.json` 结构见 `references/contract.md`；只想最快试一下，可以直接用 `assets/example_content.json` + `assets/example_lesson.json`。

## 这个视频长什么样

整份清单始终一屏铺开（Mayer 信号原则），当前单词在顶部大字卡放大发亮，同时列表里对应那一行金色高亮。上方显示单词、音标、中文释义；逐词标准美音朗读，中文释义小声快速带过。

没有粒子背景、没有进度条、没有字幕轨——都是按认知负荷理论刻意去掉的，不是没做。

**还能做主动回忆**：把 `lesson.json` 的 `mode` 设为 `mixed`（先跟读后回忆）或 `recall`（只回忆），就额外得到 `recall.mp4`——给中文提示 → 静音回想 2.5 秒 → 揭示英文单词核对，以及一份 Day 1/2/4/7/14/30 的 `review_schedule.json` 复习排期。排期是给你看的建议，不会自动发视频、也不会采集孩子的任何数据。

## 参数从哪来

`profiles/english.json` 的音频参数（Ava 美音、0.85 慢速、清晰度 EQ、中英等响、两步响度链）来自 2026-12-08~12-12 六轮真实听感反馈调出的满意版，逐项理由写在 `references/teaching_design.md`。改之前先看一眼，别把已经调好的东西改回去。

## 前置与自包含

**不需要安装基座。** 本包 `engine/` 里带着完整引擎源码（构建期内联），单独解压到 `~/.workbuddy/skills/` 即可运行。

## 边界

- 竖屏固定 720×1280，不带字幕、不带插画。
- `edge_tts` 旁白需要联网；离线可出无声/纯画面版，会如实提示。
- 200 条以上建议分集（整表字号会压到约 13px）。
- 内容由用户提供；本包不含教材、不做朗读评分。
