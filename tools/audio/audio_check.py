"""Quick objective check of generated audio (Claude cannot listen): length, peak, NaN, loudness per slice.
Run with the sound-effect env (has soundfile + numpy):
  ~/ai-studio/sfx-env/bin/python -I audio_check.py FILE [FILE ...] [--slice 0.5]
MP3 files are converted with macOS afconvert first.
Read the result: near-zero RMS slices = silence (fade or broken output); peak >= 0.99 = clipping;
a flat RMS curve on a sound that should pulse (footsteps, knocks) suggests it came out as a continuous texture.
"""
import os, subprocess, sys, tempfile
import numpy as np, soundfile

args = sys.argv[1:]
step = float(args[args.index("--slice") + 1]) if "--slice" in args else 0.5
files = [a for i, a in enumerate(args) if a != "--slice" and (i == 0 or args[i - 1] != "--slice")]
for f in files:
    path = os.path.expanduser(f)
    if path.lower().endswith(".mp3"):
        tmp = os.path.join(tempfile.mkdtemp(), "a.wav")
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", path, tmp], check=True)
        path = tmp
    a, sr = soundfile.read(path, always_2d=True)
    n = max(1, int(sr * step))
    rms = [round(float(np.sqrt((a[i:i + n] ** 2).mean())), 3) for i in range(0, len(a), n)]
    print(f"{os.path.basename(f)}: {len(a)/sr:.1f}s sr={sr} ch={a.shape[1]} peak={abs(a).max():.2f} nan={bool(np.isnan(a).any())}")
    print(f"  rms per {step}s: {rms}")
