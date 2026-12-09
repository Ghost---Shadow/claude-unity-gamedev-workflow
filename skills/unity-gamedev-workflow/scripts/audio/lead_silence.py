"""Lists the clips with the most silence before they start: for a sound that plays late after its moment.

    python lead_silence.py <folder> [how many]

Needs: Python 3, numpy and ffmpeg on PATH. Reads .ogg, .wav and .mp3 under the folder through ffmpeg.
"""
import subprocess, sys, os, numpy as np

root = sys.argv[1]
rate = 22050
rows = []
for dp, dn, fn in os.walk(root):
    for f in fn:
        if not f.lower().endswith(('.ogg', '.wav', '.mp3')):
            continue
        p = os.path.join(dp, f)
        try:
            raw = subprocess.run(['ffmpeg', '-v', 'quiet', '-i', p, '-f', 's16le', '-ac', '1', '-ar', str(rate), '-'],
                                 capture_output=True, check=True).stdout
        except Exception as e:
            continue
        y = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if len(y) == 0:
            continue
        peak = np.abs(y).max()
        if peak < 1e-4:
            rows.append((len(y) / rate, len(y) / rate, p, peak))
            continue
        # leading silence: first sample above -50 dB of the clip's own peak, and above an absolute floor
        thr = max(peak * 0.0032, 0.0008)
        idx = np.argmax(np.abs(y) > thr)
        rows.append((idx / rate, len(y) / rate, p, peak))
rows.sort(reverse=True)
for lead, dur, p, peak in rows[:int(sys.argv[2]) if len(sys.argv) > 2 else 40]:
    print(f'{lead:6.3f}s lead of {dur:6.2f}s  peak {peak:.2f}  {os.path.relpath(p, root)}')
