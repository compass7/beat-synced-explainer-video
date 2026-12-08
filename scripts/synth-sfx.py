#!/usr/bin/env python3
"""Synthesize a beat-synced explainer sound palette (no samples used).

Palette is tuned to the track's F-major tonality:
  metal / relay / motor -> compressor shell, start-up, strokes
  glass / marimba       -> heat particles, labels
  air / flow            -> refrigerant moving through the pipe
  low thud              -> blocked heat, scene cuts
"""
import math
import sys
import wave
from pathlib import Path

import numpy as np

SR = 48000
OUT = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path("public/sfx")
OUT.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(20261208)


def midi_hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def fade(x, ms=4):
    k = max(1, int(ms * SR / 1000))
    if len(x) < 2 * k:
        return x
    w = np.linspace(0, 1, k)
    y = x.copy()
    y[:k] *= w
    y[-k:] *= w[::-1]
    return y


def lowpass(x, cutoff, sr=SR):
    a = math.exp(-2 * math.pi * cutoff / sr)
    y = np.empty_like(x)
    z = 0.0
    for i, v in enumerate(x):
        z = (1 - a) * v + a * z
        y[i] = z
    return y


def highpass(x, cutoff, sr=SR):
    return x - lowpass(x, cutoff, sr)


def bandpass(x, lo, hi, sr=SR):
    return lowpass(highpass(x, lo, sr), hi, sr)


def reverb(x, wet=0.16, decay=1.4, seed=1):
    r = np.random.default_rng(seed)
    n_ir = int(decay * SR)
    t = np.arange(n_ir) / SR
    ir = r.normal(0, 1, n_ir) * np.exp(-t / (decay * 0.35))
    ir = lowpass(ir, 5200)
    ir[: int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))
    ir /= np.sqrt((ir ** 2).sum()) + 1e-9
    n = len(x) + n_ir - 1
    nfft = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return x * (1 - wet) + y * wet


def stereo(x, pan=0.0, width=0.08):
    left = x * math.sqrt((1 - pan) / 2)
    right = x * math.sqrt((1 + pan) / 2)
    if width:
        d = int(width * SR)
        right = np.concatenate([np.zeros(d), right[:-d]]) if d else right
        right[:d] = x[:d] * math.sqrt((1 + pan) / 2)
    return np.stack([left, right], axis=1)


def norm(out, amp):
    return out * amp / max(1e-9, np.abs(out).max())


def glass(freqs, dur=2.4, amp=1.0, pan=0.0, bright=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for fi, f in enumerate(freqs):
        detune = 1 + (fi % 2) * 0.0017
        for j, (ratio, a, tau) in enumerate([
            (1.0, 1.00, 0.85), (2.006, 0.46, 0.5), (2.76, 0.30, 0.36),
            (4.08, 0.16, 0.24), (5.43, 0.12, 0.18), (7.91, 0.07, 0.12),
        ]):
            out += a * np.sin(2 * np.pi * f * detune * ratio * t + j * 0.7) * np.exp(-t / tau)
    out *= 1 - np.exp(-t / 0.003)
    spark = RNG.normal(0, 1, n) * np.exp(-t / 0.012) * 0.05 * bright
    out = highpass(out + spark, 120)
    return stereo(fade(norm(out, amp), 6), pan=pan)


def marimba(freq, dur=0.8, amp=1.0, pan=0.0, hard=0.55):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = (
        1.0 * np.sin(2 * np.pi * freq * t) * np.exp(-t / 0.26)
        + 0.45 * np.sin(2 * np.pi * freq * 3.93 * t + 0.2) * np.exp(-t / 0.10)
        + 0.18 * np.sin(2 * np.pi * freq * 9.24 * t + 0.8) * np.exp(-t / 0.05)
    )
    click = bandpass(RNG.normal(0, 1, n), 1800, 9000) * np.exp(-t / 0.004) * 0.18 * hard
    out = out + click
    out *= 1 - np.exp(-t / 0.002)
    return stereo(fade(norm(out, amp), 4), pan=pan, width=0.02)


def sub_boom(dur=1.35, f0=92, f1=36, amp=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.12)
    phase = 2 * np.pi * np.cumsum(f) / SR
    out = np.sin(phase) * np.exp(-t / 0.42)
    out += 0.22 * np.sin(2 * phase) * np.exp(-t / 0.22)
    click = RNG.normal(0, 1, n) * np.exp(-t / 0.008) * 0.25
    out += lowpass(click, 900)
    return stereo(fade(norm(out, amp), 8), width=0.0)


def whoosh(dur=1.1, up=True, amp=0.8, pan=0.0):
    n = int(dur * SR)
    noise = RNG.normal(0, 1, n)
    out = np.zeros(n)
    blocks = 28
    edges = np.linspace(0, n, blocks + 1, dtype=int)
    for i in range(blocks):
        a, b = edges[i], edges[i + 1]
        u = i / max(1, blocks - 1)
        center = 220 * (18 ** (u if up else 1 - u))
        seg = bandpass(noise[a:b], max(80, center * 0.45), min(16000, center * 2.2))
        w = np.hanning(b - a) if b - a > 2 else 1
        out[a:b] = seg * w
    out *= np.sin(np.linspace(0, np.pi, n)) ** 1.4
    return stereo(fade(norm(out, amp), 10), pan=pan, width=0.1)


def riser(dur=1.25, amp=0.7):
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / dur
    f = 110 * (16 ** (u ** 1.2))
    phase = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(phase) * (u ** 1.8) * 0.32
    noise = bandpass(RNG.normal(0, 1, n), 900, 9000) * (u ** 2.2) * 0.55
    return stereo(fade(norm(tone + noise, amp), 8), width=0.12)


def data(dur=0.16, amp=0.4):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.sin(2 * np.pi * 1180 * t) * np.exp(-t / 0.035)
    out += 0.4 * np.sin(2 * np.pi * 2360 * t) * np.exp(-t / 0.018)
    out += bandpass(RNG.normal(0, 1, n), 3000, 13000) * np.exp(-t / 0.003) * 0.2
    return stereo(fade(norm(out, amp), 2), pan=0.15, width=0.02)


def warm_hit(amp=0.9):
    chord = [53, 57, 60, 65]
    parts = []
    for i, note in enumerate(chord):
        parts.append(glass([midi_hz(note)], dur=2.6, amp=0.36, pan=-0.2 + i * 0.13, bright=0.7))
    n = max(len(p) for p in parts)
    out = np.zeros((n, 2))
    for p in parts:
        out[: len(p)] += p
    boom = sub_boom(dur=1.8, f0=85, f1=30, amp=0.5)
    m = min(len(out), len(boom))
    out[:m] += boom[:m]
    return (norm(out, amp)).astype(np.float32)


def compressor_start(dur=1.7, amp=0.5):
    """Relay click, then the motor spins up from standstill."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    click = bandpass(RNG.normal(0, 1, n), 1200, 8000) * np.exp(-t / 0.006) * 0.7
    second = bandpass(RNG.normal(0, 1, n), 700, 5000) * np.exp(-np.maximum(0, t - 0.07) / 0.005) * (t > 0.07) * 0.4
    f = 34 + 26 * (1 - np.exp(-t / 0.4))
    phase = 2 * np.pi * np.cumsum(f) / SR
    hum = np.sin(phase) * 0.55 + 0.28 * np.sin(2 * phase + 0.3) + 0.12 * np.sin(3 * phase + 0.7)
    env = np.clip(t / 0.25, 0, 1) * np.exp(-np.maximum(0, t - 1.05) / 0.3)
    air = bandpass(RNG.normal(0, 1, n), 400, 3200) * 0.14
    out = click + second + (hum * 0.7 + air) * env
    return stereo(fade(norm(out, amp), 5), width=0.06)


def pump(dur=0.75, amp=0.6, pan=0.0):
    """One piston stroke: low thump plus a burst of compressed gas."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 52 + 98 * np.exp(-t / 0.05)
    phase = 2 * np.pi * np.cumsum(f) / SR
    thump = np.sin(phase) * np.exp(-t / 0.17)
    thump += 0.3 * np.sin(2 * phase) * np.exp(-t / 0.08)
    hiss = bandpass(RNG.normal(0, 1, n), 1800, 9500) * np.exp(-np.maximum(0, t - 0.03) / 0.13) * (t > 0.03) * 0.4
    knock = bandpass(RNG.normal(0, 1, n), 300, 2200) * np.exp(-t / 0.012) * 0.35
    return stereo(fade(norm(thump + hiss + knock, amp), 4), pan=pan, width=0.05)


def barrier(dur=0.95, amp=0.5, pan=0.0):
    """Heat that cannot cross: falling tone on a dull thud."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 95 + 190 * np.exp(-t / 0.3)
    phase = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(phase) * np.exp(-t / 0.3) * 0.6
    tone += 0.25 * np.sin(2 * phase + 0.4) * np.exp(-t / 0.16)
    thud = np.sin(2 * np.pi * 68 * t) * np.exp(-t / 0.13) * 0.8
    knock = bandpass(RNG.normal(0, 1, n), 300, 2500) * np.exp(-t / 0.02) * 0.5
    return stereo(fade(norm(tone + thud + knock, amp), 4), pan=pan, width=0.05)


def flow(dur=1.9, amp=0.4, pan=0.0):
    """Refrigerant moving through the pipe."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = bandpass(RNG.normal(0, 1, n), 520, 3600)
    swell = np.sin(np.linspace(0, np.pi, n)) ** 1.2
    mod = 0.72 + 0.28 * np.sin(2 * np.pi * 5.5 * t)
    bubbles = np.zeros(n)
    for k in range(7):
        start = int((0.08 + k * 0.22 + RNG.uniform(0, 0.06)) * SR)
        length = int(0.07 * SR)
        if start + length >= n:
            break
        tt = np.arange(length) / SR
        ff = RNG.uniform(420, 900)
        bubbles[start:start + length] += np.sin(2 * np.pi * ff * tt) * np.sin(np.linspace(0, np.pi, length)) * 0.5
    return stereo(fade(norm(noise * swell * mod + bubbles * swell, amp), 20), pan=pan, width=0.18)


def valve(dur=0.9, amp=0.5):
    """节流装置：压力骤降 —— 泄压嘶声加音高下滑。"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t / 0.18) + 140
    phase = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(phase) * np.exp(-t / 0.22) * 0.5
    hiss = bandpass(RNG.normal(0, 1, n), 2500, 12000) * np.exp(-t / 0.16) * 0.6
    knock = bandpass(RNG.normal(0, 1, n), 400, 3000) * np.exp(-t / 0.01) * 0.5
    return stereo(fade(norm(tone + hiss + knock, amp), 4), width=0.08)


def tick(amp=0.3):
    """压力表指针 / 计数的一格。"""
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    out = np.sin(2 * np.pi * 2100 * t) * np.exp(-t / 0.008)
    out += 0.5 * np.sin(2 * np.pi * 3300 * t) * np.exp(-t / 0.005)
    out += bandpass(RNG.normal(0, 1, n), 4000, 14000) * np.exp(-t / 0.002) * 0.3
    return stereo(fade(norm(out, amp), 2), pan=0.1, width=0.01)


def pop(freq=520, amp=0.45, pan=0.0):
    """分子 / 气泡的一下。"""
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    f = freq * (1 + 0.9 * np.exp(-t / 0.02))
    phase = 2 * np.pi * np.cumsum(f) / SR
    out = np.sin(phase) * np.exp(-t / 0.05)
    return stereo(fade(norm(out, amp), 3), pan=pan, width=0.03)


def wrong(amp=0.5):
    """误区卡片：低沉的不协和双音。"""
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    out = np.sin(2 * np.pi * 196 * t) * np.exp(-t / 0.16)
    out += np.sin(2 * np.pi * 207.6 * t) * np.exp(-t / 0.16)
    out += 0.4 * np.sin(2 * np.pi * 98 * t) * np.exp(-t / 0.2)
    return stereo(fade(norm(lowpass(out, 2400), amp), 4), width=0.03)


def spin(dur=1.0, up=True, amp=0.4):
    """变频：电机转速升高或降低。"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / dur
    f = 60 * (1 + 2.2 * u) if up else 60 * (3.2 - 2.2 * u)
    phase = 2 * np.pi * np.cumsum(f) / SR
    hum = np.sin(phase) * 0.6 + 0.3 * np.sin(2 * phase + 0.3) + 0.15 * np.sin(3 * phase)
    env = np.sin(np.linspace(0, np.pi, n)) ** 0.6
    air = bandpass(RNG.normal(0, 1, n), 500, 4000) * 0.12
    return stereo(fade(norm((hum + air) * env, amp), 8), width=0.06)


def sparkle(amp=0.45):
    """结尾卡：上行琶音。"""
    notes = [77, 81, 84, 89, 93]
    step = int(0.085 * SR)
    total = int(2.4 * SR)
    out = np.zeros((total, 2))
    for i, note in enumerate(notes):
        part = glass([midi_hz(note)], dur=1.8, amp=0.5, pan=-0.3 + i * 0.15, bright=1.0)
        start = i * step
        m = min(len(part), total - start)
        out[start:start + m] += part[:m]
    return norm(out, amp)


def save(name, data):
    data = np.asarray(data, dtype=np.float32)
    if data.ndim == 1:
        data = stereo(data)
    left = reverb(data[:, 0], wet=0.10, decay=0.9, seed=11)
    right = reverb(data[:, 1], wet=0.10, decay=0.9, seed=23)
    data = np.stack([left, right], axis=1)
    peak = float(np.abs(data).max())
    if peak > 0.98:
        data = data / peak * 0.98
    pcm = np.clip(data * 32767, -32768, 32767).astype("<i2")
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"{name:18s} {len(data) / SR:5.2f}s peak={float(np.abs(data).max()):.2f}")


def main():
    # Title / cuts
    save("title_impact", warm_hit(0.95))
    save("cut_whoosh", whoosh(0.9, up=True, amp=0.55))
    save("whoosh_short", whoosh(0.42, up=True, amp=0.6))
    save("whoosh_long", whoosh(1.8, up=True, amp=0.4))
    save("riser", riser(1.2, 0.55))
    save("sub_boom", sub_boom(1.3, 90, 34, 0.8))
    save("data", data(0.16, 0.34))

    # Compressor
    save("compressor_start", compressor_start(1.7, 0.5))
    save("pump", pump(0.75, 0.6))
    save("pump_soft", pump(0.6, 0.4, pan=-0.15))

    # Heat / refrigerant
    for i, note in enumerate([65, 69, 72, 77, 69, 72, 77, 81]):
        save(f"heat_pip_{i}", marimba(midi_hz(note), 0.7, 0.5, pan=-0.3 + (i % 4) * 0.2))
    save("flow", flow(1.9, 0.4))
    save("barrier", barrier(0.95, 0.5))

    # Cycle parts / detail beats
    save("valve", valve(0.9, 0.5))
    save("tick", tick(0.3))
    save("pop", pop(520, 0.42))
    save("pop_hi", pop(880, 0.36, pan=0.2))
    save("wrong", wrong(0.5))
    save("ding", glass([midi_hz(84)], dur=1.8, amp=0.42, bright=1.0))
    save("spin_up", spin(1.0, up=True, amp=0.4))
    save("spin_down", spin(1.0, up=False, amp=0.4))
    save("sparkle", sparkle(0.45))


if __name__ == "__main__":
    main()
