"""Banda sonora original sintetizada para el Reel.

Preludio en Do mayor BWV 846 de J. S. Bach (dominio público), la base
armónica del "Ave María" de Bach-Gounod: un guiño mariano para la fiesta
de la Inmaculada. La interpretación se genera aquí nota a nota (piano
aditivo + colchón de cuerdas + reverberación de iglesia), así que no hay
grabación de terceros ni riesgo de que Instagram silencie el audio.

Uso:  python3 music.py salida.wav
Exporta también los tiempos de cada compás (timeline.json) para que el
montaje corte exactamente sobre los tiempos fuertes.
"""
import json
import sys

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
BPM = 72.0
SIXTEENTH = 60.0 / BPM / 4.0
rng = np.random.default_rng(1841)  # 8-XII-1841: nace el Oratorio de Don Bosco

# Voicings de los compases (MIDI). Compases 1-11 del preludio, luego G7 (c. 18)
BARS = [
    [60, 64, 67, 72, 76],  # C
    [60, 62, 69, 74, 77],  # Dm7/C
    [59, 62, 67, 74, 77],  # G7/B
    [60, 64, 67, 72, 76],  # C
    [60, 64, 69, 76, 81],  # Am/C
    [60, 62, 66, 69, 74],  # D7/C
    [59, 62, 67, 74, 79],  # G/B
    [59, 60, 64, 67, 72],  # Cmaj7/B
    [57, 60, 64, 67, 72],  # Am7
    [50, 57, 62, 66, 72],  # D7
    [55, 59, 62, 67, 71],  # G
    [43, 50, 55, 59, 65],  # G7 (ritardando)
]
FINAL = [36, 48, 55, 64, 67, 72, 76]  # Do final arpegiado y sostenido
# Colchón de cuerdas: notas largas por compás (raíz + tercera/quinta)
PAD = [
    [48, 55, 64], [50, 57, 65], [47, 55, 62], [48, 55, 64],
    [45, 57, 64], [50, 54, 62], [43, 55, 62], [47, 55, 64],
    [45, 52, 60], [50, 54, 60], [43, 50, 59], [43, 53, 59],
]


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def piano_note(midi, vel, dur, release=0.25):
    """Piano aditivo: armónicos inarmónicos, doble decaimiento, dos cuerdas."""
    f0 = midi_hz(midi)
    total = dur + release
    n = int(total * SR)
    t = np.arange(n) / SR
    # Notas graves suenan más tiempo
    t60 = np.interp(midi, [36, 60, 84], [9.0, 5.0, 2.2])
    tau1, tau2 = t60 / 14.0, t60 / 6.9
    B = 0.00035 * (1 + (midi - 40) / 60)
    out = np.zeros(n)
    bright = 0.55 + 0.45 * vel
    for k in range(1, 14):
        fk = k * f0 * np.sqrt(1 + B * k * k)
        if fk > 9000:
            break
        amp = (1.0 / k ** (1.55 - 0.35 * bright)) * (0.9 if k == 2 else 1.0)
        dk = 1 + 0.55 * (k - 1)
        env = 0.62 * np.exp(-t * dk / tau1) + 0.38 * np.exp(-t * dk / tau2)
        for det in (-0.9, 0.9):  # dos cuerdas levemente desafinadas (cents)
            ph = rng.uniform(0, 2 * np.pi)
            out += 0.5 * amp * env * np.sin(2 * np.pi * fk * 2 ** (det / 1200) * t + ph)
    # Ataque y apagado (apagador al terminar la nota)
    att = np.clip(t / 0.004, 0, 1)
    rel = np.where(t < dur, 1.0, np.exp(-(t - dur) / (release / 4)))
    # Golpe de martillo: ruido filtrado muy corto
    ham = rng.standard_normal(n) * np.exp(-t / 0.006) * 0.04 * vel
    sos = butter(2, [700 / (SR / 2), min(6000, max(1500, f0 * 8)) / (SR / 2)], btype="band", output="sos")
    out = out + sosfilt(sos, ham)
    return out * att * rel * vel


def string_pad(midis, dur, gain):
    n = int((dur + 1.6) * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for m in midis:
        f0 = midi_hz(m)
        for det in (-6, 0, 6):  # ensamble: tres voces desafinadas
            vib = 1 + 0.0025 * np.sin(2 * np.pi * (4.8 + det / 10) * t + rng.uniform(0, 6))
            ph = 2 * np.pi * np.cumsum(f0 * 2 ** (det / 1200) * vib) / SR
            for k in range(1, 8):
                out += (1.0 / k ** 1.4) * np.sin(k * ph)
    env = np.clip(t / 1.1, 0, 1) ** 2
    env *= np.where(t < dur, 1.0, np.exp(-(t - dur) / 0.55))
    sos = butter(2, 2400 / (SR / 2), output="sos")
    return sosfilt(sos, out * env) * gain


def church_ir(seconds=3.4, rt60=2.6):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    irs = []
    for ch in range(2):
        noise = rng.standard_normal(n)
        lo = sosfilt(butter(2, 1800 / (SR / 2), output="sos"), noise)
        hi = noise - lo
        decay_lo = np.exp(-6.91 * t / rt60)
        decay_hi = np.exp(-6.91 * t / (rt60 * 0.45))
        ir = lo * decay_lo + 0.35 * hi * decay_hi
        ir[: int(0.018 * SR)] *= np.linspace(0, 1, int(0.018 * SR))  # pre-delay suave
        irs.append(ir / np.sqrt(np.sum(ir ** 2)))
    return irs


def main(out_wav, timeline_json):
    events = []  # (tiempo, midi, vel, dur)
    bar_starts = []
    t = 0.0
    nbars = len(BARS)
    for b, v in enumerate(BARS):
        bar_starts.append(t)
        # dinámica: p -> mf -> p ; ritardando en el último compás
        dyn = 0.55 + 0.35 * np.sin(np.pi * min(1.0, (b + 0.5) / (nbars - 0.5)))
        for half in range(2):
            pattern = [0, 1, 2, 3, 4, 2, 3, 4]
            half_start = t
            for i, idx in enumerate(pattern):
                step = SIXTEENTH
                if b == nbars - 1:  # ritardando progresivo
                    step *= 1 + 0.45 * ((half * 8 + i) / 15) ** 1.6
                accent = 1.0 if i == 0 else (0.82 if i == 1 else 0.7 + 0.08 * (i % 2 == 1))
                jitter = rng.normal(0, 0.006)
                events.append([t + jitter, v[idx], dyn * accent * rng.uniform(0.93, 1.05), None, half_start, idx])
                t += step
            # duración: cada nota suena hasta el fin del medio compás (pedal)
            for e in events[-8:]:
                e[3] = t - e[0] + (0.05 if e[5] <= 1 else 0.0)
    final_t = t
    bar_starts.append(final_t)
    total = final_t + 7.5
    mix = np.zeros(int(total * SR) + SR)

    for et, m, vel, dur, *_ in events:
        s = piano_note(m, vel, dur)
        i = int(max(0, et) * SR)
        mix[i:i + len(s)] += s

    # Acorde final arpegiado, larga resonancia
    for k, m in enumerate(FINAL):
        vel = [0.42, 0.58, 0.7, 0.78, 0.76, 0.74, 0.7][k]  # graves suaves: se pierden en el celular
        s = piano_note(m, vel, 6.5, release=0.6)
        i = int((final_t + 0.07 * k) * SR)
        mix[i:i + len(s)] += s

    # Cuerdas: entran suaves desde el compás 3, crecen y acompañan el final
    pad = np.zeros_like(mix)
    for b, notes in enumerate(PAD):
        if b < 2:
            continue
        dur = bar_starts[b + 1] - bar_starts[b] + 0.25
        g = 0.010 + 0.012 * np.sin(np.pi * (b - 2) / (len(PAD) - 2))
        s = string_pad(notes, dur, g)
        i = int(bar_starts[b] * SR)
        pad[i:i + len(s)] += s[: len(pad) - i]
    s = string_pad([48, 55, 64, 67], 5.0, 0.015)
    i = int(final_t * SR)
    pad[i:i + len(s)] += s[: len(pad) - i]

    # Limpia retumbes bajo la nota más grave (C2 = 65 Hz): evita "golpes" en audífonos
    dry = sosfilt(butter(4, 55 / (SR / 2), btype="high", output="sos"), mix + pad)
    irl, irr = church_ir()
    wet_l = fftconvolve(dry, irl)[: len(dry)]
    wet_r = fftconvolve(dry, irr)[: len(dry)]
    # Imagen estéreo: graves al centro, agudos levemente abiertos
    left = 0.78 * dry + 0.32 * wet_l
    right = 0.78 * dry + 0.32 * wet_r
    st = np.stack([left, right], axis=1)
    # Fade out final y normalización de picos (-1 dBFS); el loudness lo fija ffmpeg
    n = st.shape[0]
    fade = np.ones(n)
    fs = int((total - 2.2) * SR)
    fade[fs:] = np.linspace(1, 0, n - fs) ** 1.5
    st *= fade[:, None]
    st = st[: int(total * SR)]
    st /= np.max(np.abs(st)) / 0.89
    pcm = (st * 32767).astype(np.int16)

    import wave
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    with open(timeline_json, "w") as f:
        json.dump({"bars": bar_starts, "final": final_t, "total": total}, f, indent=1)
    print("bars:", [round(x, 3) for x in bar_starts], "total:", round(total, 2))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "musica.wav"
    tl = sys.argv[2] if len(sys.argv) > 2 else "timeline.json"
    main(out, tl)
