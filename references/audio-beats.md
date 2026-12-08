# 音频分析与音效设计

## 1. 音频预处理

```bash
# mp3 → 48kHz 单声道 WAV（分析用）
ffmpeg -i bgm.mp3 -ar 48000 -ac 1 analysis/track.wav

# macOS 没有 ffmpeg 时
afconvert -f WAVE -d LEI16@48000 -c 1 bgm.mp3 analysis/track.wav
```

成片仍然使用原始 mp3；`track.wav` 只用于分析。

## 2. 节拍分析算法

`scripts/analyze-beats.py` 的流程：

1. **STFT**：`n_fft=2048`，`hop=512`，Hann 窗，反射 padding。
2. **对数频带**：45Hz–16kHz，72 个几何间隔频带；对每个频带取均值。
3. **Onset envelope**：`log1p(10 * band)` 后沿时间做正向差分，取正值；频带权重从 1.35 线性降到 0.55（低频重一些）；归一化到 98 分位；3 帧滑动平均。
4. **BPM 估计**：对 onset envelope 做自相关；在 60–200 BPM 内按 0.05 BPM 步长扫描，取自相关峰值；在峰值的 92% 范围内优先 80–175 BPM，避免倍频/半频误判。
5. **周期细化**：在估计 BPM ±3 内按 0.01 BPM 细化，取自相关最大。
6. **节拍跟踪**：Ellis 风格动态规划；每个候选拍点的分数是 onset 强度，转移惩罚为 `-8 * log((delta/period)^2)`，允许 0.70–1.35 倍周期。
7. **重拍相位**：对每个拍点计算低/中/高频 novelty，权重 0.55/0.30/0.15；按 4 拍相位求均值，取最大相位作为 downbeat。
8. **输出**：`beats.json`（秒 + 帧）和 `beat-map.md`（表格）。

### 结果检查

```json
{
  "tempo_bpm_refined": 112.35,
  "beat_period_sec": 0.534059,
  "beats_sec": [0.2554, 0.7895, 1.3235, ...],
  "downbeats_sec": [0.7895, 2.9257, 5.0394, ...],
  "downbeat_phase_mod4": 1
}
```

检查：

- BPM 和听感是否一致（用脚打拍子，10 拍约 5.34s）；
- 第一个重拍是否落在第一小节强拍；
- 相邻拍间隔是否稳定在 0.53–0.54s；
- `downbeats_sec` 是否每 4 拍一个；
- 最后一拍是否落在片尾前。

## 3. 秒 → 帧：必须逐拍换算

```python
frames = [round(sec * FPS) for sec in beats_sec]
```

112.35 BPM 的 1 拍 = 0.534059s = 16.0218 帧（30fps）。所以：

```text
拍间隔在 15/16/17 帧之间交替，平均 16.02 帧
```

错误做法：

```ts
const frame = start + i * 16; // 30 秒后累计漂移约 1 帧/秒
```

正确做法：把分析出的每个拍点单独 `round`，固化成 `BEATS` 数组；场景内用 `beatsWithin` 取相对拍点。

## 4. BGM 音量曲线

```ts
export const bgmVolume = (frame: number) =>
  interpolate(frame, [0, 10, DURATION - 80, DURATION - 12], [0, 0.36, 0.36, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.quad),
  });
```

- 开头 10 帧淡入，避免爆音；
- 主体 0.36，给 SFX 留动态余量；
- 片尾 80 帧淡出，比画面淡出（52 帧）稍早开始，听感更自然。

## 5. 音效分层

本案的调色板（F 大调）：

| 类别 | 音色 | 用途 |
|---|---|---|
| 玻璃琴 / 马林巴 | 泛音 + 快速衰减 | 热量粒子、标签、结论 |
| 金属 / 继电器 / 电机 | 噪声瞬态 + 低频 hum | 压缩机壳体、启动、冲程 |
| 气流 / 噪声 | 带通噪声 + 幅度包络 | 冷媒流动、节流泄压 |
| 低频 thud / sub | 下滑正弦 + click | 屏障、切点、冲击 |
| 铃 / ding | 高频玻璃琴单音 | 正确、完成、关键词 |
| wrong | 小二度不协和双音 | 误区卡 |

合成要点：

- 每个音效都有 **attack**（几 ms）和 **decay**（0.1–2s），不要突然开始/结束；
- 噪声类先做 bandpass（如 flow 520–3600Hz、valve 2.5–12kHz）；
- 低频类用 `sin(2π * cumsum(f)/SR)` 做滑音，不要直接 `sin(2πf t)` 改 f；
- 立体声用 pan + 少量 delay（width 0.02–0.18），不要把所有音效放正中；
- 每个音效归一化到目标 amp，再统一混音；
- 短 reverb（0.9–1.4s，wet 0.10）让音效不干，但不要糊。

`scripts/synth-sfx.py` 是可运行的完整调色板，输出 48kHz 立体声 WAV。

## 6. 音效 cue 表

```ts
const SCENE_SFX = [
  {
    start: 1490,
    hits: [
      [0, "pump_soft", 0.4],
      [2, "flow", 0.3],
      [4, "pop", 0.3],
      [6, "pump_soft", 0.34],
    ],
  },
];
```

规则：

- `hits` 的第一个数是**场次内拍序号**，不是绝对帧；
- 视觉关键动作和音效必须用同一个 `B[i]`；
- 场次切点前 8 帧统一 `whoosh_short`；
- 同一帧最多叠 2–3 个音效，音量总和控制在 0.8 以下；
- 标题卡用 `title_impact + sub_boom`，数据用 `data`，压缩用 `pump`，热量用 `heat_pip_n`，误区用 `wrong + ding`，结尾用 `sparkle`。

## 7. 混音检查

渲染后解码成 PCM，算 peak / RMS：

```python
import wave, numpy as np
w = wave.open("final.wav", "rb")
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
print("peak", float(np.abs(x).max()), "rms", float(np.sqrt((x * x).mean())))
```

健康范围：

- peak < 0.99（本案 0.825）；
- RMS 0.08–0.16（本案 0.120）；
- 每 15s 的 RMS 不要出现 0（静音）或突然翻倍（削波/爆音）；
- 片尾最后 1s RMS 应接近 0，与画面淡出同步。

## 8. 本案指标

- 112.35 BPM，0.534059s/拍；
- 83 个重拍，331 拍；
- 第一个重拍 0.789s → 第 24 帧；
- 最后一个重拍 136.812s → 第 4104 帧；
- 成片 145.003s / 4350 帧；
- 音频 AAC 320kbps / 48kHz / 立体声；
- peak 0.825 / RMS 0.120。
