---
name: beat-synced-explainer-video
description: "Beat-synced 1080p Chinese explainer videos with Remotion: BGM beat/downbeat analysis, frame-locked storyboard, reusable animated scenes, synthesized SFX, still/contact-sheet QA, final MP4 verification. 适用于从音乐卡点制作 1–3 分钟无配音知识解说视频。"
whenToUse: "当用户要制作或继续制作带 BGM 卡点、中文字幕、音效的 1–3 分钟科普/知识解说视频，尤其是 Remotion + React 项目，或需要补齐节拍网格、分镜、场景、音效、QA 与渲染流程时使用。"
---

# 卡点科普视频制作系统

面向 1920×1080 / 30fps / 16:9 / 中文硬字幕 / 无配音 / BGM + 音效驱动的知识解说视频。**成片 16:9，封面按用户规定用竖版 3:4（1080×1440）**，两者画幅不同。核心不是“做动画”，而是把音乐时间轴变成一套可复用的生产契约：**重拍切场、普通拍出元素、一个场次一个组件、每帧可复现、先静帧 QA 再渲染成片**。

## 先读哪一份

| 需要做什么 | 读这里 |
|---|---|
| 理解完整方法论、叙事结构、视觉语法、这次项目的经验 | `references/method.md` |
| 写 `timing.ts`、场景组件、字幕、全局淡出、封面 | `references/remotion-patterns.md` |
| 分析 BPM/重拍、做节拍表、设计 BGM 与合成音效 | `references/audio-beats.md` |
| 逐场 QA、渲染、时长/帧数/音频校验、交付清单 | `references/qa-checklist.md` |
| 批量渲染静帧（bundle 一次，渲染多帧） | `scripts/qa-stills.mjs` |
| 从 WAV 生成 `beats.json` + `beat-map.md` | `scripts/analyze-beats.py` |
| 生成一套无采样的合成音效 | `scripts/synth-sfx.py` |

## 五条硬规则

1. **音乐是唯一时钟。** 先分析 BPM、逐拍、重拍，再写分镜；不要凭感觉填秒数。所有场次切点必须落在重拍帧上，误差 ≤ 0.5 帧。
2. **切场用重拍，场内元素用普通拍。** 场次时长默认 8 拍（约 4.3s）；短打/误区卡用 4 拍（约 2.1s）；结尾卡可 16 拍。元素出现落在 `BEATS`，不要用随机延时。
3. **一个场次只讲一个意思。** 每场一个标题、一个核心视觉、最多 2–3 个辅助元素、一句字幕；复杂概念拆成多个场次，不要在一帧里堆满。
4. **视觉语法全程不变。** 固定背景、字体、边距、字幕安全区、颜色语义；只换每场的“主角图形”。蓝=低温低压/室内/吸热，红橙=高温高压/室外/放热。
5. **QA 是流水线的一部分。** 先 typecheck，再逐场静帧 + 拼图检查，最后才渲染 1080p；渲染后必须验证 4350 帧、145.0s、音频非静音、片尾全黑。

## 标准流水线

### 0. 建立目录

```text
<project>/
  analysis/                 # track.wav, beats.json, beat-map.md, storyboard.md
  scripts/                  # analyze.py, make_sfx.py
  <video>/                  # Remotion 项目
    public/bgm.mp3
    public/sfx/*.wav
    src/timing.ts
    src/theme.ts
    src/anim.ts
    src/Root.tsx
    src/CompressorVideo.tsx  # 主 composition：场景表 + 音频 + 字幕 + Meta + 全局淡出
    src/components/          # Atmosphere, Subtitle, Meta, primitives...
    src/scenes/              # 每场一个组件
    out/                     # 成片、封面、qa/
```

### 1. 音乐分析：先得到帧级节拍网格

```bash
# 统一成 48kHz 单声道 WAV
ffmpeg -i bgm.mp3 -ar 48000 -ac 1 analysis/track.wav
# 生成 beats.json / beat-map.md（FPS=30）
python3 scripts/analyze-beats.py analysis/track.wav --fps 30 --title "曲名"
```

检查三件事：BPM 是否与听感一致、第一个重拍是否落在第一小节、`beats_sec` 相邻间隔是否稳定（约 0.534s，但换算到 30fps 会出现 15/16/17 帧的抖动，这是正常的）。

### 2. 锁定 timing 契约

```ts
export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const DURATION = 4350;          // 145.0s

export const BEATS = [8, 24, 40, ...] as const;       // 绝对帧
export const DOWNBEATS = [24, 88, 151, ...] as const; // 绝对帧
export const SCENE_STARTS = [0, 24, 88, ...] as const;

export const beatAt = (start: number, i: number) => {
  const idx = BEATS.findIndex((b) => b >= start);
  return BEATS[Math.min(BEATS.length - 1, idx + i)];
};
export const beatsWithin = (start: number, end: number) =>
  BEATS.filter((b) => b >= start && b < end).map((b) => b - start);
```

**不要用 `start + i * 16`。** 112.35 BPM 在 30fps 下不是整数帧/拍；必须从分析出的秒数四舍五入到帧，再固化成数组。

### 3. 写分镜表：画面、字幕、音效三列对齐

每个场次一行，至少包含：`# / 帧区间 / 秒 / 画面 / 上屏文字 / 音效`。场次入点全部取自 `DOWNBEATS`；场次内部关键动作标出拍序号（B1/B2/B4/B6），供实现和音效共用。

参考节奏：开场钩子 6 场（约 11s）→ 原理主线 7 场（约 30s）→ 深挖 20 场（约 70s）→ 收束 7 场（约 34s）。章节卡约每 30s 一次。

### 4. 建视觉系统

先做 `theme.ts`、`anim.ts`、`Atmosphere`、`Subtitle`、`Meta`、`primitives`，再写场景。固定：

- 深色底 `#03060a`，青/橙语义色，米白正文；
- 左文右图，左边距约 100–112px，右边距约 100px；
- 大标题 100–200px，英文 mono caption 13–17px；
- 底部字幕渐变安全区高约 268px，字幕基线约 bottom 76px；
- 顶部 Meta：左上栏目、右上主题、底部进度条、右下 `xx / 38`。

### 5. 场景实现

每场一个文件，只依赖相对帧和 `beatsWithin`：

```tsx
const START = 1235;
const END = 1363;
const B = beatsWithin(START, END);

export const Scene: React.FC = () => {
  const frame = useCurrentFrame();
  const enter = cutIn(frame);
  const p1 = reveal(frame, B[1], 12);
  const p2 = reveal(frame, B[2], 12);
  // 所有元素出现都对齐 B[i]，不要 setTimeout / 随机
  return <AbsoluteFill>...</AbsoluteFill>;
};
```

主 composition 用 `<Sequence from={START} durationInFrames={END - START}>` 挂载每一场；字幕和 Meta 放在场景之后，保证覆盖在所有场景之上。

### 6. 音效与混音

- BGM 使用前 `DURATION/FPS` 秒，volume 0.36，片尾 60–80 帧淡出。
- 每个关键动作一个音效；`SCENE_SFX` 用 `[场次内拍序号, 音效名, 音量]` 描述，由 `beatAt(start, beat)` 统一换算成绝对帧。
- 场次切点前 8 帧加 `whoosh_short`，让转场有“吸气”。
- 音效全部代码合成（numpy，48kHz，F 大调），不依赖采样；音量 0.2–0.5，避免与 BGM 叠加后削波。
- 成片音频 AAC 320kbps / 48kHz / 立体声；渲染后解码检查 peak < 0.99、RMS 不为 0。

### 7. QA 与渲染

必须按顺序过闸：

| 闸门 | 检查 | 通过标准 |
|---|---|---|
| 类型 | `pnpm typecheck` | 0 error |
| 占位 | `grep -rn "待制作\|TODO\|placeholder" src` | 无占位场景 |
| 静帧 | 每场 70% 处渲染 1 帧，拼 3×3/4×4 contact sheet | 无空白、无重叠、无出界、字幕不挡主体 |
| 入场 | 重点场次看 0–20 帧 | 元素不会先出现在空中，后补容器 |
| 字幕 | 24→4350 连续覆盖 | 无空段、无错字 |
| 音效 | `public/sfx` 与 cue 表一一对应 | 无 missing |
| 成片 | `ffprobe` | 4350 帧、145.0s、1920×1080、30fps、H.264+AAC |
| 音频 | 解码后 numpy | peak < 0.99，RMS > 0.02 |
| 片尾 | 最后 1s 抽帧 | 全黑，字幕/进度条也一起消失 |

渲染参考：

```bash
pnpm exec remotion render src/index.ts <CompositionId> out/final.mp4 \
  --concurrency=4 \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

### 8. 交付

- 成片：英文机读名 + 中文人名副本，内容一致（`md5`/`shasum` 校验）。
- 封面：**竖版 3:4**（用户规定，与 16:9 成片画幅不同）。用独立 `<Still>` 注册 3:4 尺寸（推荐 **1080×1440**，宽度与视频一致；标题在上、主体在下重新排版，别把 16:9 布局硬塞进 3:4）。导出 PNG/JPG，另出 810×1080 小尺寸版，并附中文名副本。例：`Cover34` → `out/cover-3x4-1080x1440.png`。
- 文档：`README.md`（交付清单、节拍、结构、命令）、`analysis/storyboard.md`（更新为已完成）、`analysis/beat-map.md`。
- QA 静帧：`out/qa/` 保留关键场次，方便复查。
- 清理旧占位静帧、临时测试视频、未使用的 bundle 缓存。

## 常见坑

- **误以为每拍固定 16 帧**：112.35 BPM 下会出现 15/16/17 帧，必须用分析值。
- **只给场景做淡出**：Remotion 里场景的黑色遮罩盖不住同级的 `Subtitle`/`Meta`；片尾淡出必须放在主 composition 的**最后一个子元素**。
- **占位场景混进成片**：静帧 QA 里出现“只有一行 `13 XxxScene 1108–1235`”就是占位，必须重做。
- **过期静帧**：同名 QA 图可能是旧版本；以最新时间戳/最新渲染为准，必要时全部重渲染。
- **字体/排版出界**：中文大标题用 `whiteSpace: nowrap` 前先量宽度；底部字幕区不要放主体图形。
- **ffprobe 报 `libavdevice.dylib` 找不到**：给 Remotion 自带 ffmpeg 设置 `DYLD_LIBRARY_PATH` 指向 compositor 目录。
- **磁盘满**：1080p 渲染 + 静帧 + 缓存会吃掉数 GB；渲染前清理旧 bundle/静帧，保留至少 2–3GB。
- **`pnpm` 不在 PATH**：用 DSH 自带 Node/pnpm 的绝对路径，或在命令里显式指定。

## 完成定义

- [ ] 38/38 场都有真实内容，没有占位文字
- [ ] 所有场次切点在 `DOWNBEATS`，场内元素在 `BEATS`
- [ ] typecheck 通过
- [ ] 每场至少 1 张 QA 静帧已检查
- [ ] 成片 4350 帧、145.0s、1920×1080、30fps
- [ ] 音频非静音、无削波
- [ ] 片尾淡出覆盖所有 overlay
- [ ] 中文名/英文名副本、封面、README、分镜表齐全

## 案例研究

这套流程来自一条 145 秒的《空调压缩机》中文科普视频：

- 成片：145.003s / 4350 帧 / 1920×1080 / 30fps / H.264 + AAC
- 结构：38 场，4 幕；开场 6 场 + 原理 7 场 + 深挖 20 场 + 收束 7 场
- 节拍：112.35 BPM，331 拍，83 个重拍，0.534059s/拍
- 声音：BGM + 29 个 numpy 合成音效；音频 peak 0.825 / RMS 0.120
- 视觉：深色科技风，青/橙语义色，左文右图，中文硬字幕

案例工程、BGM 和成片不随本仓库分发；BGM 版权归原作者。`examples/` 中只保留少量静帧用于展示。
