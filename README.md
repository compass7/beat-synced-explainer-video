# beat-synced-explainer-video

把一首 BGM 变成 1–3 分钟、帧级卡点的中文知识解说视频。

A reusable [DeepSeek Harness](https://github.com/deepseek-ai) skill for producing **1920×1080 / 30fps / Chinese hard-subtitled / no voiceover / BGM + SFX** explainer videos with **Remotion + React + TypeScript**.

![封面示例](examples/cover.jpg)

## 它解决什么问题

大多数“卡点视频”最后都会变成：音乐是音乐，画面是画面，靠手工对时间。这个 skill 把流程反过来：

```text
音乐分析 → 帧级节拍网格 → 分镜表（画面/字幕/音效）→ 视觉系统
        → 逐场 React 组件 → 音效 cue 表 → 静帧 QA → 成片 → 校验/交付
```

所有层共享同一组 `BEATS` / `DOWNBEATS`：

- **切场用重拍**，误差 ≤ 0.5 帧；
- **场内元素用普通拍**，不用随机延时；
- **一个场次一个纯组件**，只依赖相对帧；
- **音效 cue 与画面共享拍点**，不会“画面对了、声音早了”；
- **先静帧 QA 再渲染**，避免占位场景混进成片。

## 示例画面

| 抽水机类比 | 五个零件 |
|---|---|
| ![抽水机类比](examples/pump-analogy.jpg) | ![五个零件](examples/five-parts.jpg) |

## 仓库内容

| 文件 | 作用 |
|---|---|
| [`SKILL.md`](SKILL.md) | 技能入口：五条硬规则、8 步流水线、QA 闸门、常见坑 |
| [`references/method.md`](references/method.md) | 完整方法论：时间轴、叙事、视觉、工程、声音、QA、成本 |
| [`references/remotion-patterns.md`](references/remotion-patterns.md) | `timing.ts`、主 composition、场景骨架、字幕、封面、全局淡出 |
| [`references/audio-beats.md`](references/audio-beats.md) | BPM/重拍算法、秒→帧、BGM 曲线、SFX 分层与混音 |
| [`references/qa-checklist.md`](references/qa-checklist.md) | 静帧拼图、成片校验、抽帧、交付清单 |
| [`scripts/analyze-beats.py`](scripts/analyze-beats.py) | 从 WAV 生成 `beats.json` + `beat-map.md` |
| [`scripts/synth-sfx.py`](scripts/synth-sfx.py) | 生成 29 个无采样合成音效（48kHz 立体声） |
| [`scripts/qa-stills.mjs`](scripts/qa-stills.mjs) | bundle 一次，批量渲染几十张静帧 |

## 安装

### 作为 WorkBuddy 用户级 skill（本机已采用）

```bash
cp -R beat-synced-explainer-video ~/.workbuddy/skills/
```

WorkBuddy 监听 `~/.workbuddy/skills`，下一次会话即可在技能目录看到该 skill。Python 依赖：

```bash
~/.workbuddy/binaries/python/envs/default/bin/pip install -r requirements.txt
```

### 作为 DSH 用户级 skill

```bash
git clone git@github.com:compass7/beat-synced-explainer-video.git \
  ~/.dsh/skills/beat-synced-explainer-video
```

或 HTTPS：

```bash
git clone https://github.com/compass7/beat-synced-explainer-video.git \
  ~/.dsh/skills/beat-synced-explainer-video
```

DSH 会监听 `~/.dsh/skills`，下一次会话即可在技能目录看到 `beat-synced-explainer-video`。

### 作为项目级 skill

```bash
git clone <repo-url> <project>/.dsh/skills/beat-synced-explainer-video
```

项目级技能只在该项目工作区生效，优先级高于用户级。

### 非 DSH 环境

直接读 [`SKILL.md`](SKILL.md) 和 `references/`；脚本是独立的 Python/Node 工具，不依赖 DSH。

## 快速使用

```bash
# 1. 分析 BGM（先转 48kHz 单声道 WAV）
python3 scripts/analyze-beats.py analysis/track.wav \
  --out-dir analysis --fps 30 --title "曲名"

# 2. 生成一套合成音效
python3 scripts/synth-sfx.py public/sfx

# 3. 批量渲染静帧（bundle 一次）
node scripts/qa-stills.mjs . ExplainerFull out/qa 60 430 1180 1480 2210 3460

# 4. 在 Remotion 项目中按 SKILL.md 写 timing / 场景 / 字幕 / 音频
```

`analyze-beats.py` 只用 numpy，输出：

```json
{
  "tempo_bpm_refined": 112.35,
  "beat_period_sec": 0.534059,
  "beats_sec": [0.2554, 0.7895, 1.3235],
  "downbeats_sec": [0.7895, 2.9257, 5.0394]
}
```

`qa-stills.mjs` 解决 `remotion still` 每次重复 bundle 的问题：一次 bundle，渲染几十张静帧。

## 环境要求

- Python 3.10+，`numpy`，`Pillow`（拼 contact sheet 用）
- Node.js 20+，pnpm
- Remotion 4.x，Google Chrome
- ffmpeg（预处理音频；Remotion 自带版本可用于校验）

```bash
pip install -r requirements.txt
```

## 案例指标

这套流程用于一条 145 秒《空调压缩机》中文科普视频：

| 指标 | 值 |
|---|---|
| 成片 | 145.003s / 4350 帧 / 1920×1080 / 30fps |
| 结构 | 38 场，4 幕；开场 6 + 原理 7 + 深挖 20 + 收束 7 |
| 节拍 | 112.35 BPM，331 拍，83 个重拍，0.534059s/拍 |
| 音频 | AAC 320kbps / 48kHz / 立体声；peak 0.825 / RMS 0.120 |
| 体积 | 约 34MB（H.264 CRF18） |
| 渲染 | M1 / 8GB / Chrome / concurrency 4，约 10 分钟 |

案例工程、BGM 和成片不随本仓库分发；BGM 版权归原作者。`examples/` 只保留少量静帧用于展示。

## 设计原则

1. **音乐是唯一时钟**：先分析再写分镜，不凭感觉填秒数。
2. **一个场次只讲一个意思**：一个标题、一个核心视觉、一句字幕。
3. **视觉语法全程不变**：固定背景、字体、边距、字幕安全区、颜色语义。
4. **每帧可复现**：不用 `Math.random()` / `Date.now()`，所有动画从 `frame` 计算。
5. **QA 是流水线的一部分**：typecheck → 静帧 → contact sheet → 成片 → ffprobe/音频/抽帧。

## License

[MIT](LICENSE) © 2026 compass7

示例静帧随仓库以 MIT 分发；案例中的 BGM、成片和第三方素材不包含在本仓库中。

---

## English

A reusable DSH skill for producing beat-synced 1080p Chinese explainer videos with Remotion. It covers BGM beat/downbeat analysis, a frame-locked storyboard, reusable animated scenes, synthesized SFX, still/contact-sheet QA, and final MP4 verification.

Clone into `~/.dsh/skills/beat-synced-explainer-video`, then load the skill by name. The Python/Node scripts also work standalone.
