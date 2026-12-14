# 渲染原语（scene types）

`lesson.scenes[]` 可选。省略时由 `lesson.teaching.mode` 推导默认序列。

| type | 作用 | v0.1.0 状态 | 关键参数 |
|---|---|---|---|
| `list_highlight` | 整表一屏铺开，当前条放大发亮 | ✅ 可用 | `columns`, `highlight_color` |
| `recall` | 提示 → 停顿回想 → 揭示核对 | 契约已就位，渲染 v0.2 | `prompt_seconds`, `reveal_seconds`, `hint_policy` |
| `card` | 概念卡 / 大字卡 | ✅ 可用（经 `list_highlight` 顶部大字卡） | `text`, `size` |
| `intro` | 开场卡 | ✅ 可用 | `title`, `subtitle` |
| `outro` | 结尾卡 | ✅ 可用 | `text` |
| `stroke` | 汉字笔顺动画（田字格） | v0.2，随 hanzi 包 | `char`, `stroke_data` |
| `diagram` | 学科图形（几何 / 公式） | v0.2，随 math 包 | `kind`, `params` |

## 默认序列

- `highlight`：`intro` → `list_highlight` → `outro`
- `recall`：`intro` → `recall` → `outro`
- `mixed`：`intro` → `list_highlight` → `recall` → `outro`（复习段按 `review_schedule` 排期生成独立分集）

## 一致性约束

所有原语共享 `profile.theme`：默认关粒子背景、关进度条、关无关 BGM（一致性原则）；只保留「画面文字 + 语音」双通道（冗余原则）。新增原语必须沿用这两条，否则 `conformance/run.py` 的装饰断言会挂。

## 画面实现

720×1280、24fps、Pillow 逐帧绘制后经 `rawvideo` 管道喂给 ffmpeg，不落中间帧。整表列数按条目数自适应 2–6 列；条目少时垂直居中。当前条目用金色描边圆角框 + 字号放大。长文本用 `av_utils.fit_size()` 自动缩字号，超出列表宽度截断加省略号。文字瓦片与字体对象带缓存。

## 音频实现

`build_cues()` 按 `timing` 排时间轴，一个 item 通常 2 段语音（主项 + 释义）。`av_utils` 负责并发合成、内容寻址缓存、numpy 时间轴混音：

- 并发 + 指数退避重试，单条 503 不让整批旁白失效。
- 缓存键 `md5(voice|rate|pitch|vol|text)`，重跑/换词表/调顺序都不会误用。
- 时间轴混音后 ffmpeg 输入恒为 2，规避 Windows 命令行 206 长度上限。
- `tanh` 软限幅防密集叠加爆音；BGM 是本地合成的极简和弦垫，无外链无版权素材。
