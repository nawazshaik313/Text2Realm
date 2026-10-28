"""Procedural background music, generated from sine waves and noise (no copyright issues)."""
import numpy as np

SR = 44100
MOODS = {
    "calm":      dict(bpm=76, scale=[62, 64, 66, 69, 71, 74], chords=[(50, 57, 62), (55, 62, 66), (52, 59, 64), (50, 57, 62)], drums=0.0, arp=True),
    "upbeat":    dict(bpm=118, scale=[62, 64, 66, 69, 71, 74, 76], chords=[(50, 57, 62), (55, 62, 67), (57, 64, 69), (50, 57, 62)], drums=1.0, arp=True),
    "inspiring": dict(bpm=96, scale=[60, 62, 64, 67, 69, 72], chords=[(48, 55, 60), (53, 60, 65), (57, 64, 69), (55, 62, 67)], drums=0.5, arp=True),
    "playful":   dict(bpm=126, scale=[65, 67, 69, 72, 74, 77], chords=[(53, 60, 65), (58, 65, 70), (60, 67, 72), (53, 60, 65)], drums=0.8, arp=True),
    "suspense":  dict(bpm=70, scale=[57, 58, 60, 63, 64], chords=[(45, 52, 57), (46, 53, 58), (45, 52, 57), (44, 51, 56)], drums=0.3, arp=False),
}


def _note(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def generate(mood, duration, seed=7):
    cfg = MOODS.get(mood, MOODS["inspiring"])
    n = int(duration * SR)
    out = np.zeros(n + SR * 3, np.float32)
    rng = np.random.default_rng(seed)
    beat = 60.0 / cfg["bpm"]

    def add(sig, t0, g):
        s = int(t0 * SR)
        e = min(len(out), s + len(sig))
        if s < len(out):
            out[s:e] += sig[: e - s] * g

    melody = rng.choice(len(cfg["scale"]), size=64)
    b = 0
    while b * beat < duration:
        t0 = b * beat
        if b % 4 == 0:  # pad chord per bar
            tt = np.arange(int(4 * beat * SR)) / SR
            ch = cfg["chords"][(b // 4) % len(cfg["chords"])]
            pad = sum(np.sin(2 * np.pi * _note(m) * tt) + 0.3 * np.sin(2 * np.pi * _note(m) * 2.001 * tt) for m in ch) / len(ch)
            env = np.minimum(1, tt / 0.4) * np.minimum(1, (tt[-1] - tt) / 0.6 + 0.01)
            add(pad * env, t0, 0.12)
        if cfg["arp"]:
            tt = np.arange(int(beat * SR)) / SR
            f = _note(cfg["scale"][melody[b % 64]] + (12 if (b // 8) % 2 else 0))
            add((np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 5), t0, 0.08)
        if cfg["drums"] > 0:
            k = np.arange(int(0.22 * SR)) / SR
            add(np.sin(2 * np.pi * 65 * k * (1 - k * 2)) * np.exp(-k * 22), t0, 0.35 * cfg["drums"])
            if b % 2 == 1:
                add(rng.standard_normal(len(k)).astype(np.float32) * np.exp(-k * 30), t0, 0.06 * cfg["drums"])
            add(rng.standard_normal(len(k) // 3).astype(np.float32) * np.exp(-k[: len(k) // 3] * 80), t0 + beat / 2, 0.03 * cfg["drums"])
        b += 1
    if mood == "suspense":  # low drone + heartbeat
        tt = np.arange(n) / SR
        out[:n] += (np.sin(2 * np.pi * 55 * tt) * 0.5 + np.sin(2 * np.pi * 82.4 * tt) * 0.25).astype(np.float32) * 0.15
    out = out[:n]
    fade = int(min(2.0, duration / 4) * SR)
    out[:int(0.5 * SR)] *= np.linspace(0, 1, int(0.5 * SR))
    out[-fade:] *= np.linspace(1, 0, fade)
    m = np.max(np.abs(out)) or 1
    return out / m
