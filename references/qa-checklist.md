# QA 与交付清单

按顺序过；任何一项失败先修，不要带着问题渲染整片。以下命令以 145 秒 / 4350 帧版本为例，换项目时替换 `DURATION`/路径/版本号。

## 1. 预检（30 秒）

```bash
cd <video>
pnpm typecheck

# 占位/调试文字
grep -rn "待制作\|TODO\|FIXME\|placeholder\|XxxScene 1108" src || true

# 场景数、场次入点数
grep -c "from: " src/*.tsx

# 音效文件 vs cue 表（人工或脚本核对）
ls public/sfx
```

通过标准：

- `tsc --noEmit` 0 error；
- 没有占位文本、没有 `JET_CYCLE` 之类的未定义常量；
- `SCENE_STARTS` 数量与 `SCENES` 数量一致；
- 每个 `src` 音效名都能在 `public/sfx` 找到 `.wav`；
- 字幕区间从第一个有字幕的帧连续覆盖到 `DURATION`，无 gap。

## 2. 静帧 QA（10 分钟）

每场取 70% 处一帧（所有元素已出现），批量渲染：

```bash
node scripts/qa-stills.mjs /path/to/project ExplainerFull out/qa \
  60 430 1180 1480 2210 3460 4100 4300
```

不要一场一场调用 `remotion still`；每次都会重新 bundle。`qa-stills.mjs` 只 bundle 一次。

### contact sheet

```python
from PIL import Image, ImageDraw
import glob, os, re

files = sorted(glob.glob("out/qa/qa-*.png"), key=lambda f: int(re.findall(r"(\d+)", f)[-1]))
W, H, cols = 480, 270, 3
for s in range(0, len(files), 9):
    chunk = files[s:s + 9]
    sheet = Image.new("RGB", (cols * W, 3 * H), (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(chunk):
        im = Image.open(f).convert("RGB").resize((W, H))
        x, y = (i % cols) * W, (i // cols) * H
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + W - 1, y + 22], fill=(0, 0, 0))
        d.text((x + 6, y + 6), os.path.basename(f), fill=(255, 255, 255))
    sheet.save(f"/tmp/qa-sheet-{s // 9 + 1}.jpg", quality=88)
```

逐张看，重点找：

- **空白/占位**：只有背景、或出现“13 XxxScene 1108–1235”这种调试文字；
- **重叠**：标题压到图形、标签互相压、字幕压主体；
- **出界**：文字被裁、图形超出 1920×1080；
- **入场错误**：0–20 帧内出现“管道已伸到空中，但目标水箱还没出现”；
- **语义错误**：颜色/箭头/数字和字幕矛盾；
- **场次计数**：右下角 `xx / 38` 是否正确。

## 3. 重点场次抽查

除了 70% 帧，以下位置再看 1–2 帧：

- 开场 0–30 帧：黑场 → 轮廓 → 标题，是否有爆闪；
- 每个章节卡的前 12 帧：标题是否砸入、副标题是否在拍点；
- 新增/复杂场景：入场、主体、收尾各一帧；
- 每个误区和数字卡：❌/✅ 是否同时可读；
- 片尾 4290–4349：淡出是否连字幕/Meta 一起收黑。

## 4. 成片渲染

```bash
pnpm exec remotion render src/index.ts ExplainerFull out/final.mp4 \
  --concurrency=4 \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

渲染前：

- 至少留 2–3GB 磁盘；
- 关闭不必要的 Chrome/Studio；
- 确认 `public/bgm.mp3` 和 `public/sfx/*.wav` 都在；
- 确认 `remotion.config.ts` 是 h264 / yuv420p / crf18 / aac 320k。

## 5. 成片校验

### 5.1 流信息

```bash
FFDIR=$(ls -d "$PWD"/node_modules/.pnpm/@remotion+compositor-darwin-arm64@*/node_modules/@remotion/compositor-darwin-arm64 2>/dev/null | head -1)
DYLD_LIBRARY_PATH="$FFDIR" "$FFDIR/ffprobe" -v error \
  -show_entries format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,channels,sample_rate \
  -of default=nw=1 out/final.mp4
```

通过标准（以 145s 版为例）：

```text
duration=145.003
video: h264, 1920x1080, 30/1
audio: aac, 48000 Hz, 2 ch
```

### 5.2 帧数

```bash
DYLD_LIBRARY_PATH="$FFDIR" "$FFDIR/ffprobe" -v error \
  -select_streams v:0 -count_frames \
  -show_entries stream=nb_read_frames -of default=nw=1 out/final.mp4
```

必须等于 `DURATION`（145s → 4350）。

### 5.3 音频非静音/不削波

```bash
DYLD_LIBRARY_PATH="$FFDIR" "$FFDIR/ffmpeg" -hide_banner -loglevel error -y \
  -i out/final.mp4 -vn -acodec pcm_s16le -ar 48000 -ac 2 /tmp/final.wav
```

```python
import wave, numpy as np
w = wave.open("/tmp/final.wav", "rb")
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
print("duration", w.getnframes() / w.getframerate())
print("peak", float(np.abs(x).max()), "rms", float(np.sqrt((x * x).mean())))
for s in range(0, 146, 15):
    seg = x[int(s * 48000):int(min(s + 15, 145) * 48000)]
    if len(seg):
        print(s, float(np.sqrt((seg * seg).mean())))
```

健康值：peak < 0.99，RMS 0.08–0.16，15s 分段无 0。

### 5.4 抽帧目检

```bash
for t in 0.5 2.0 11.4 36.9 39.3 49.3 73.7 111.3 136.7 143.3 144.8; do
  DYLD_LIBRARY_PATH="$FFDIR" "$FFDIR/ffmpeg" -hide_banner -loglevel error -y \
    -ss "$t" -i out/final.mp4 -frames:v 1 "out/qa/final-${t}.png"
done
```

看三件事：没有黑场/空场、字幕没有错位、片尾最后 1s 全黑。

## 6. 交付

```bash
# 中文人名副本（APFS 用 clone，不占双份空间）
cp -c out/final.mp4 "out/<中文名>.mp4"
# 封面按用户规定为竖版 3:4（1080×1440），不是 16:9
cp -c out/cover-3x4-1080x1440.png "out/<中文名>_封面_3x4.png"

# 一致性
md5 out/final.mp4 "out/<中文名>.mp4"
```

交付清单：

- [ ] 成片（16:9）+ 中文名副本（MD5 一致）
- [ ] **3:4 竖版封面** PNG/JPG（1080×1440）+ 810×1080 小尺寸版 + 中文名副本；用独立 Still 重新排版，不是 16:9 布局硬塞
- [ ] `README.md`：交付文件、节拍、结构、命令
- [ ] `analysis/storyboard.md` 状态改为“已完成”
- [ ] `analysis/beat-map.md`、`beats.json`
- [ ] `out/qa/` 关键静帧
- [ ] 清理旧占位静帧/测试视频/缓存

## 7. 常见失败模式

| 现象 | 原因 | 处理 |
|---|---|---|
| 某场全黑/只有背景 | 场景是占位或未挂载 | 查 `SCENES` 和对应文件 |
| 渲染直接报错 | 未定义常量/TS 错误 | 先 `typecheck` |
| 片尾画面黑了但字幕还在 | 淡出遮罩在场景内部 | 移到主 composition 最后 |
| 所有分镜都差半拍 | 用了固定 16 帧/拍 | 用分析出的 `BEATS` |
| 静帧和成片不一致 | 静帧是旧版本 | 重新渲染，别用旧图 |
| `ffprobe` 报 dylib 缺失 | Remotion ffmpeg 未设 `DYLD_LIBRARY_PATH` | 指向 compositor 目录 |
| 渲染到一半磁盘满 | 缓存/静帧/旧视频占用 | 清 `remotion-webpack-bundle-*`、旧 QA、临时 WAV |
| 字体不对/出界 | 渲染机没有 PingFang SC，或 nowrap 超宽 | 换系统字体回退，量宽度 |
| 音频有爆音 | 同帧多个 SFX 叠加过载 | 降音量/加 limiter/错开 1–2 帧 |
| 渲染报 `inputRange must be strictly monotonically increasing but got [0,0]` | 短场次（如 4 拍 / 64 帧）拍点数少于组件用到的 `at(i)`，`beats[i] ?? 0` 越界返回 0，和 `at(0)` 构成 `[0,0]` | 让 `beatsWithin` 在拍点不足时按拍周期补齐到至少 8 个，保证 `at(0..7)` 严格递增；详见 remotion-patterns.md |
