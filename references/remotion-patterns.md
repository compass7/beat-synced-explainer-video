# Remotion 实现模式

以下代码是可直接改造的骨架；把尖括号里的 ID/路径换成本项目即可。

## 1. `src/timing.ts`：所有时间的唯一来源

```ts
import { Easing, interpolate } from "remotion";

export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const DURATION = 4350; // 145.0s

/** 由 analysis/beats.json 的 beats_sec 逐项 round(sec*FPS) 生成 */
export const BEATS = [
  8, 24, 40, 56, 72, 88, 103, 119, 135, 151,
  // ...
] as const;

/** 由 downbeats_sec 生成，所有场次切点 */
export const DOWNBEATS = [
  24, 88, 151, 215, 279, 343, 406, 471,
  // ...
] as const;

/** 场次入点，用于场景计数和主 composition */
export const SCENE_STARTS = [
  0, 24, 88, 151, 215, 279, 343, 471, 598, 725,
  // ...
] as const;

export const SCENE_TOTAL = SCENE_STARTS.length;

/** 场次内第 i 个拍点的绝对帧（i 从 0 开始） */
export const beatAt = (start: number, i: number) => {
  const idx = BEATS.findIndex((b) => b >= start);
  return BEATS[Math.min(BEATS.length - 1, idx + i)];
};

/**
 * 场次内的拍点（相对帧），元素出现必须落在这些帧上。
 * 短场次（如 64 帧只有 4 拍）拍点不足时按拍周期补齐到至少 8 个，
 * 保证组件里的 at(0..7) 始终有效且严格递增——否则 interpolate 收到 [0,0] 会直接渲染失败。
 */
export const beatsWithin = (start: number, end: number) => {
  const found = BEATS.filter((b) => b >= start && b < end).map((b) => b - start);
  if (found.length === 0) return [0];
  const period = found.length > 1 ? found[1] - found[0] : 16;
  const out = [...found];
  while (out.length < 8) out.push(out[out.length - 1] + period);
  return out;
};

export type SoundCue = { frame: number; src: string; volume: number };

/** hits: [场次内拍序号, 音效名, 音量] */
const SCENE_SFX: { start: number; hits: [number, string, number][] }[] = [
  {
    start: 343,
    hits: [
      [0, "title_impact", 0.42],
      [0, "sub_boom", 0.26],
      [2, "data", 0.18],
      [4, "data", 0.18],
    ],
  },
  // ...
];

export const SOUND_CUES: SoundCue[] = [
  ...SCENE_SFX.flatMap(({ start, hits }) =>
    hits.map(([beat, src, volume]) => ({
      frame: beatAt(start, beat),
      src,
      volume,
    })),
  ),
  // 每次切场前 8 帧的 whoosh
  ...SCENE_SFX.map(({ start }) => ({
    frame: start - 8,
    src: "whoosh_short",
    volume: 0.22,
  })),
].sort((a, b) => a.frame - b.frame);

export const bgmVolume = (frame: number) =>
  interpolate(frame, [0, 10, DURATION - 80, DURATION - 12], [0, 0.36, 0.36, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.quad),
  });
```

要点：

- `BEATS` / `DOWNBEATS` 从分析数据生成，不手写。
- `beatAt` 用 `findIndex(b >= start)`，允许场次起点不是恰好的拍点（但本方法要求是）。
- `SCENE_SFX` 用场次内拍序号，场景和音效共享同一组拍点。

## 2. `src/Root.tsx`：注册 composition

```tsx
import React from "react";
import { Composition, Still } from "remotion";
import { Explainer } from "./Explainer";
import { Cover } from "./Cover";
import { Cover34 } from "./Cover34";
import { DURATION, FPS, HEIGHT, WIDTH } from "./timing";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="ExplainerFull"
      component={Explainer}
      durationInFrames={DURATION}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
    />
    <Composition
      id="Opening10s"
      component={Explainer}
      durationInFrames={300}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
    />
    {/* 封面按用户规定用竖版 3:4（见第 7 节），与成片画幅分开注册 */}
    <Still id="Cover34" component={Cover34} width={1080} height={1440} />
  </>
);
```

## 3. 主 composition：场景表 + 音频 + 覆盖层 + 全局淡出

```tsx
import React from "react";
import {
  AbsoluteFill, Audio, Easing, Sequence, interpolate, staticFile, useCurrentFrame,
} from "remotion";
import { Subtitle } from "./components/Subtitle";
import { Meta } from "./components/Meta";
import { COLORS, FONT_CN } from "./theme";
import { DURATION, SOUND_CUES, bgmVolume } from "./timing";

type SceneDef = { from: number; to: number; name: string; node: React.ReactNode };

const SCENES: SceneDef[] = [
  { from: 0, to: 24, name: "01 · 冷开场", node: <PreRoll /> },
  { from: 24, to: 88, name: "02 · 标题", node: <TitleScene /> },
  // ...
];

export const Explainer: React.FC = () => {
  const frame = useCurrentFrame();
  const endFade = interpolate(frame, [DURATION - 52, DURATION - 8], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.quad),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg0, fontFamily: FONT_CN }}>
      <Audio src={staticFile("bgm.mp3")} volume={bgmVolume} />

      {SOUND_CUES.map((cue, i) => (
        <Sequence key={`${cue.src}-${cue.frame}-${i}`} from={cue.frame} layout="none">
          <Audio src={staticFile(`sfx/${cue.src}.wav`)} volume={cue.volume} />
        </Sequence>
      ))}

      {SCENES.map((scene) => (
        <Sequence
          key={scene.name}
          from={scene.from}
          durationInFrames={scene.to - scene.from}
          name={scene.name}
        >
          {scene.node}
        </Sequence>
      ))}

      <Subtitle />
      <Meta />

      {/* 必须最后：盖住场景 + 字幕 + Meta，片尾才真正全黑 */}
      <AbsoluteFill
        style={{ backgroundColor: COLORS.bg0, opacity: endFade, pointerEvents: "none" }}
      />
    </AbsoluteFill>
  );
};
```

**顺序很重要**：场景 → 字幕/Meta → 全局淡出。把淡出放进某个场景内部，只会淡掉该场景，盖不住后面的 overlay。

## 4. 场景骨架

```tsx
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { cutIn, reveal, rise } from "../anim";
import { Atmosphere } from "../components/Atmosphere";
import { Headline, Kicker, MonoCaption, Subline } from "../components/primitives";
import { COLORS } from "../theme";
import { beatsWithin } from "../timing";

const START = 1490;
const END = 1618;
const B = beatsWithin(START, END); // [0, 16, 32, ...]

export const ExampleScene: React.FC = () => {
  const frame = useCurrentFrame(); // Sequence 内是相对帧
  const enter = cutIn(frame);
  const title = reveal(frame, B[1], 12);
  const detail = reveal(frame, B[3], 12);
  const number = interpolate(frame, [B[4], B[4] + 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <Atmosphere tint="cold" />

      <div style={{ position: "absolute", left: 112, top: 236, opacity: enter }}>
        <Kicker index="02" label="SUCTION" color={COLORS.cyan} />
        <Headline size={126} style={{ marginTop: 28 }}>
          吸气
        </Headline>
        <Subline size={48} style={{ marginTop: 24, ...rise(frame, B[1], 12) }}>
          活塞下行，<span style={{ color: COLORS.cyan }}>低温低压</span>气体进入
        </Subline>
        <MonoCaption style={{ marginTop: 26, opacity: title }}>
          LOW PRESSURE GAS
        </MonoCaption>
      </div>

      <div style={{ position: "absolute", left: 1200, top: 250, opacity: detail }}>
        {/* 主角图形：SVG / 组合组件 */}
      </div>
    </AbsoluteFill>
  );
};
```

## 5. `anim.ts`：短、准、可复现

```ts
import { Easing, interpolate } from "remotion";

export const reveal = (frame: number, at: number, dur = 10) =>
  interpolate(frame, [at, at + dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });

export const rise = (frame: number, at: number, dur = 12, dist = 18) => {
  const p = reveal(frame, at, dur);
  return { opacity: p, transform: `translateY(${(1 - p) * dist}px)` };
};

export const cutIn = (frame: number, dur = 8) =>
  interpolate(frame, [0, dur], [0.35, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
```

不要在场景里用 `Math.random()`；需要“随机感”时用 `seeded(i)` 或 `frame` 的正弦/余弦，保证任意帧可复现。

## 6. 字幕：区间表 + 关键词高亮

```tsx
type Segment = { start: number; end: number; kicker: string; text: string; accent?: string };

const SEGMENTS: Segment[] = [
  { start: 24, end: 88, kicker: "00 / 开场", text: "空调压缩机，凭什么把热量搬出去？", accent: "搬出去" },
  { start: 88, end: 151, kicker: "00 / 吸热", text: "26°C 的房间里，热量被吸进室内机", accent: "吸进室内机" },
  // ...
];

const accentText = (text: string, accent?: string) => {
  if (!accent) return text;
  const i = text.indexOf(accent);
  if (i < 0) return text;
  return (
    <>
      {text.slice(0, i)}
      <span style={{ color: COLORS.amber, fontWeight: 700 }}>{accent}</span>
      {text.slice(i + accent.length)}
    </>
  );
};

export const Subtitle: React.FC = () => {
  const frame = useCurrentFrame();
  const seg = SEGMENTS.find((s) => frame >= s.start && frame < s.end);
  if (!seg) return null;
  const local = frame - seg.start;
  const enter = spring({
    frame: local,
    fps: 30,
    config: { damping: 20, stiffness: 160, mass: 0.55 },
    durationInFrames: 18,
  });

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 268,
        background: "linear-gradient(to top, rgba(2,6,9,.9), rgba(2,6,9,.55) 42%, rgba(2,6,9,0))" }} />
      <div style={{ position: "absolute", left: 100, right: 100, bottom: 76,
        display: "flex", gap: 24, opacity: interpolate(local, [0, 3], [0.45, 1], { extrapolateRight: "clamp" }),
        transform: `translateY(${(1 - enter) * 22}px)` }}>
        <div style={{ width: 4, height: 56, marginTop: 13, background: COLORS.orange,
          boxShadow: "0 0 16px rgba(255,122,61,.6)" }} />
        <div style={{ maxWidth: 1600 }}>
          <div style={{ fontFamily: FONT_MONO, fontSize: 16, letterSpacing: 3,
            color: COLORS.muted, marginBottom: 8 }}>{seg.kicker}</div>
          <div style={{ fontFamily: FONT_CN, fontSize: 50, lineHeight: 1.18,
            fontWeight: 500, color: COLORS.cream, textShadow: "0 4px 28px rgba(0,0,0,.65)" }}>
            {accentText(seg.text, seg.accent)}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
```

检查：`SEGMENTS` 从 24 到 `DURATION` 连续，无 gap；最后一组 `end` 必须等于 `DURATION`。

## 7. 封面 Still（竖版 3:4，用户规定）

**成片是 16:9（1920×1080），但封面按用户规定做竖版 3:4**——两者画幅不同，别混。封面用独立 Still 注册为 3:4 尺寸，推荐 **1080×1440**（宽度与视频一致）：

```tsx
// Cover34.tsx —— 3:4 竖版封面组件，按 1080×1440 重新排版（标题在上、主体在下）
export const Cover34: React.FC = () => (
  <AbsoluteFill style={{ width: 1080, height: 1440, backgroundColor: COLORS.bg0, fontFamily: FONT_CN, overflow: "hidden" }}>
    <Atmosphere tint="cold" />
    {/* 顶部：栏目条；上部：大标题 + 副标题 + 结论徽章 */}
    {/* 下部：整机/主体图形 */}
  </AbsoluteFill>
);

// Root.tsx
<Still id="Cover34" component={Cover34} width={1080} height={1440} />
```

关键：**不要直接把 16:9 的 Cover 组件塞进 3:4 画布**——绝对定位会出界。要按 3:4 竖版重新排版（缩小标题字号、上移标题区、主体移到下方）。

`remotion still src/index.ts Cover34 out/cover-3x4-1080x1440.png` 导出 PNG，再压 810×1080 小尺寸版本，并做中文名副本。别从成片里截一帧当封面（有字幕/Meta/进度条）。若同时保留 16:9 封面，用不同 Still id 区分（如 `Cover` 与 `Cover34`）。

## 8. 渲染配置

`remotion.config.ts` 推荐：

```ts
import { Config } from "@remotion/cli/config";

Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setCodec("h264");
Config.setPixelFormat("yuv420p");
Config.setCrf(18);
Config.setAudioCodec("aac");
Config.setAudioBitrate("320k");
Config.setConcurrency(4);
```

```bash
pnpm exec remotion render src/index.ts ExplainerFull out/final.mp4 \
  --concurrency=4 \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

1080p、静态 SVG 为主的项目，M1/8GB 用 concurrency 4 约 10 分钟渲完 4350 帧。若出现 GPU 瓦片/闪烁，再退回 `--gl=swiftshader --concurrency=1`。

## 9. 静帧批量 QA

`scripts/qa-stills.mjs` 只 bundle 一次，适合一次渲染 20–40 张：

```bash
node scripts/qa-stills.mjs /path/to/project ExplainerFull out/qa 60 430 1180 1480 2210 3460 4100
```

输出 `out/qa/qa-<frame>.png`。之后用 Pillow 拼 3×3/4×4 contact sheet，文件名标注帧号。

## 10. 常见 Remotion 坑

- `useCurrentFrame` 在 `<Sequence>` 内是相对的；场景代码不要写绝对帧。
- 场景组件不要依赖 `Date.now()`、随机数、`window` 尺寸；渲染时必须确定。
- 字体通过 `fontFamily` 字符串指定；macOS 用 PingFang SC，别指望渲染机一定有某个字体。
- 复杂 SVG 里 `useId()` 的 id 要清洗 `:`，否则 CSS `url(#...)` 可能失效。
- `Audio` 的 `volume` 可以是函数；BGM 用函数做淡入淡出，SFX 用固定值。
- 片尾淡出放在主 composition 最后，不要放在场景内部。
