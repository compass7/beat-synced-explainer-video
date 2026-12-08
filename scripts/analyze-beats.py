#!/usr/bin/env python3
"""Beat / downbeat analysis for a background track (numpy only).

Usage:
    python analyze-beats.py track.wav --out-dir analysis --fps 30 --title "Track name"

Writes beats.json and beat-map.md next to the WAV by default.
"""
import argparse
import json
import math
import wave
from pathlib import Path

import numpy as np

WAV = Path("track.wav")
OUT = Path("beats.json")
MAP = Path("beat-map.md")
FPS = 30
TITLE = "BGM"


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(n)
    assert sw == 2, sw
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return sr, x


def stft_mag(x, n_fft=2048, hop=512):
    pad = n_fft // 2
    xp = np.pad(x, (pad, pad), mode="reflect")
    win = np.hanning(n_fft).astype(np.float32)
    frames = 1 + (len(xp) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.fft.rfft(xp[idx] * win, axis=1)
    return np.abs(spec).astype(np.float32), hop


def log_band(spec, sr, n_fft, bands=72, fmin=45, fmax=16000):
    freqs = np.fft.rfftfreq(n_fft, 1 / sr)
    edges = np.geomspace(fmin, min(fmax, sr / 2 - 100), bands + 1)
    out = np.zeros((spec.shape[0], bands), dtype=np.float32)
    for i in range(bands):
        m = (freqs >= edges[i]) & (freqs < edges[i + 1])
        if m.any():
            out[:, i] = spec[:, m].mean(axis=1)
    return out, edges


def moving_average(x, n):
    if n <= 1:
        return x
    k = np.ones(n, dtype=np.float32) / n
    return np.convolve(x, k, mode="same")


def onset_envelope(x, sr):
    spec, hop = stft_mag(x)
    spec_bands, edges = log_band(spec, sr, 2048)
    logb = np.log1p(10.0 * spec_bands)
    diff = np.diff(logb, axis=0, prepend=logb[:1])
    diff = np.maximum(diff, 0)
    weights = np.linspace(1.35, 0.55, spec_bands.shape[1]).astype(np.float32)
    env = (diff * weights).sum(axis=1)
    env = env / (np.percentile(env, 98) + 1e-9)
    env = moving_average(env, 3)
    return env.astype(np.float32), hop, spec_bands, edges


def tempo_estimate(env, fps, bpm_min=60, bpm_max=200):
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[len(e) - 1:]
    ac /= ac[0] + 1e-9
    best = []
    for bpm in np.arange(bpm_min, bpm_max + 0.01, 0.05):
        lag_f = 60.0 * fps / bpm
        i = int(math.floor(lag_f))
        frac = lag_f - i
        if i + 2 >= len(ac):
            continue
        val = (1 - frac) * ac[i] + frac * ac[i + 1]
        best.append((float(val), float(bpm)))
    best.sort(reverse=True)
    top = best[0]
    near = [b for b in best if b[0] >= top[0] * 0.92 and 80 <= b[1] <= 175]
    chosen = near[0] if near else top
    return chosen, best[:12]


def refine_period(env, fps, bpm):
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[len(e) - 1:]
    ac /= ac[0] + 1e-9
    best = (None, -1)
    for bpm_i in np.arange(bpm - 3, bpm + 3, 0.01):
        lag = 60 / bpm_i * fps
        i = int(lag)
        frac = lag - i
        if i + 1 >= len(ac):
            continue
        val = (1 - frac) * ac[i] + frac * ac[i + 1]
        if val > best[1]:
            best = (float(bpm_i), float(val))
    return best


def track_beats(env, fps, bpm):
    """Dynamic-programming beat tracker (Ellis-style)."""
    period = 60.0 / bpm
    pf = period * fps
    score = moving_average(env, 2) ** 0.75
    n = len(score)
    tight = 8.0
    back = np.full(n, -1, dtype=np.int32)
    cum = score.copy()
    lo = max(1, int(round(pf * 0.70)))
    hi = max(lo + 1, int(round(pf * 1.35)))
    for t in range(n):
        a = max(0, t - hi)
        b = t - lo
        if b < a:
            continue
        lags = np.arange(a, b + 1)
        pen = -tight * (np.log((t - lags) / pf) ** 2)
        vals = cum[a:b + 1] + pen
        k = int(np.argmax(vals))
        if vals[k] > cum[t]:
            cum[t] = vals[k] + score[t]
            back[t] = a + k
    tail = max(0, n - int(round(pf * 1.5)))
    end = tail + int(np.argmax(cum[tail:]))
    beats = []
    t = end
    while t >= 0:
        beats.append(t)
        if back[t] < 0:
            break
        t = int(back[t])
    beats = beats[::-1]
    return [b / fps for b in beats]


def downbeat_candidates(beats, bands, edges, fps, hop):
    bf = np.array([int(round(b / (hop / fps))) for b in beats])
    bf = np.clip(bf, 1, len(bands) - 1)
    logb = np.log1p(10 * bands)
    low = logb[:, edges[:-1] < 220].mean(axis=1)
    mid = logb[:, (edges[:-1] >= 220) & (edges[:-1] < 2500)].mean(axis=1)
    high = logb[:, edges[:-1] >= 2500].mean(axis=1)
    novelty = np.zeros((len(bf), 3), dtype=np.float32)
    for i, f in enumerate(bf):
        novelty[i, 0] = max(0, low[f] - low[max(0, f - 3)])
        novelty[i, 1] = max(0, mid[f] - mid[max(0, f - 3)])
        novelty[i, 2] = max(0, high[f] - high[max(0, f - 3)])
    w = np.array([0.55, 0.30, 0.15])
    s = novelty @ w
    s = (s - s.mean()) / (s.std() + 1e-9)
    phases = []
    for ph in range(4):
        idx = np.arange(len(s)) % 4 == ph
        phases.append(float(s[idx].mean()))
    phase = int(np.argmax(phases))
    return phase, phases, s


def tc(sec):
    return f"{int(sec // 60)}:{sec % 60:06.3f}"


def write_map(data, downbeats, beats):
    bpm = data["tempo_bpm_refined"]
    lines = [
        "# 节拍分析 / Beat Map",
        "",
        f"- 曲目：{TITLE}",
        f"- 时长：{data['duration_sec']:.1f}s",
        f"- 速度：**{bpm:.2f} BPM**（约 {60000 / bpm:.1f} ms / 拍）",
        "- 拍号：4/4（每小节 4 拍，约 %.3fs）" % (240 / bpm),
        f"- 第一个重拍（小节第 1 拍）：**{downbeats[0]:.3f}s**",
        f"- 重拍总数：{len(downbeats)}",
        f"- 逐拍数：{len(beats)}（每拍约 {data['beat_period_sec']:.4f}s）",
        "",
        "> 说明：重拍 = 4/4 拍号下每小节第 1 拍（downbeat）。成片的所有画面切点都落在重拍上；",
        "> 时间已按 30fps 对齐到最近的帧（误差 ≤ 0.5 帧）。",
        "",
        "## 全曲重拍",
        "",
        "| # | 小节 | 秒 | 时间码 | 30fps 帧 |",
        "|---:|---:|---:|---|---:|",
    ]
    for i, d in enumerate(downbeats, 1):
        lines.append(f"| {i} | {i} | {d:.3f} | {tc(d)} | {round(d * FPS)} |")
    lines += ["", "## 开场段落（前 10 秒）的逐拍", "", "| 拍 | 秒 | 30fps 帧 | 是否重拍 |", "|---:|---:|---:|:---:|"]
    for i, b in enumerate(beats):
        if b > 10.5:
            break
        is_down = any(abs(b - d) < 0.02 for d in downbeats)
        lines.append(f"| {i + 1} | {b:.3f} | {round(b * FPS)} | {'★' if is_down else ''} |")
    MAP.write_text("\n".join(lines) + "\n")


def parse_args():
    p = argparse.ArgumentParser(description="Beat / downbeat analysis (numpy only)")
    p.add_argument("wav", help="input WAV (preferably 48kHz mono)")
    p.add_argument("--out-dir", default=None, help="output directory (default: WAV directory)")
    p.add_argument("--fps", type=int, default=30, help="video frame rate")
    p.add_argument("--title", default="BGM", help="track title for beat-map.md")
    return p.parse_args()


def main():
    global WAV, OUT, MAP, FPS, TITLE
    args = parse_args()
    WAV = Path(args.wav).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else WAV.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    OUT = out_dir / "beats.json"
    MAP = out_dir / "beat-map.md"
    FPS = args.fps
    TITLE = args.title
    sr, x = read_wav(WAV)
    env, hop, bands, edges = onset_envelope(x, sr)
    fps = sr / hop
    est, top = tempo_estimate(env, fps)
    refined, acval = refine_period(env, fps, est[1])
    beats = track_beats(env, fps, refined)
    beats = [b for b in beats if 0.25 <= b <= len(x) / sr - 1.2]
    if len(beats) > 8:
        period = float(np.median(np.diff(beats)))
    else:
        period = 60 / refined
    phase, phases, strengths = downbeat_candidates(beats, bands, edges, fps, hop)
    downbeats = [beats[i] for i in range(phase, len(beats), 4)]
    data = {
        "duration_sec": len(x) / sr,
        "sample_rate": sr,
        "tempo_bpm_estimate": round(est[1], 3),
        "tempo_bpm_refined": round(refined, 3),
        "autocorr_score": round(acval, 5),
        "beat_period_sec": round(period, 6),
        "downbeat_phase_mod4": phase,
        "phase_scores": [round(v, 4) for v in phases],
        "beats_sec": [round(b, 4) for b in beats],
        "downbeats_sec": [round(b, 4) for b in downbeats],
        "top_tempo_candidates": [{"bpm": round(b, 3), "score": round(s, 5)} for s, b in top],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    write_map(data, downbeats, beats)
    print(json.dumps({k: v for k, v in data.items() if k not in ("beats_sec", "downbeats_sec")}, ensure_ascii=False, indent=2))
    print("beats", len(beats), "downbeats", len(downbeats))
    print("first beats", [round(b, 3) for b in beats[:12]])
    print("first downbeats", [round(b, 3) for b in downbeats[:10]])


if __name__ == "__main__":
    main()
