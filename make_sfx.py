"""
Elvaerwyn_2026 make_sfx-mh2 
"""

import os
import sys
import math
import random
import struct
from PySide6 import QtWidgets, QtCore

# --- PROCEDURAL GAME SFX ENGINE (USES YOUR WAVETABLE + FILTER + NOISE + PITCH SWEEP) ---
SFX_PRESETS = {
    "Coin / Cha-Ching":      {"f0": 987.0,  "f1": 1318.5, "dur": 0.22, "morph": 1.2, "noise": 0.0,  "cutoff": 4500, "vol": 0.45},
    "Oven / Service Bell":   {"f0": 1568.0, "f1": 1568.0, "dur": 0.35, "morph": 0.0, "noise": 0.0,  "cutoff": 5000, "vol": 0.45},
    "Water / Herb Splash":   {"f0": 280.0,  "f1": 820.0,  "dur": 0.20, "morph": 0.3, "noise": 0.45, "cutoff": 1800, "vol": 0.45},
    "Mystery Secret Chord":  {"f0": 440.0,  "f1": 659.25, "dur": 0.42, "morph": 1.6, "noise": 0.0,  "cutoff": 2600, "vol": 0.45},
    "Laser / Sci-Fi Zap":    {"f0": 1400.0, "f1": 180.0,  "dur": 0.24, "morph": 2.4, "noise": 0.1,  "cutoff": 3800, "vol": 0.45},
    "Jump / Spring Boing":   {"f0": 220.0,  "f1": 680.0,  "dur": 0.22, "morph": 0.8, "noise": 0.0,  "cutoff": 3200, "vol": 0.45},
    "Firework / Boom":       {"f0": 140.0,  "f1": 38.0,   "dur": 0.65, "morph": 2.0, "noise": 0.85, "cutoff": 950,  "vol": 0.55},
    "UI Soft Click":         {"f0": 720.0,  "f1": 520.0,  "dur": 0.06, "morph": 0.5, "noise": 0.05, "cutoff": 3000, "vol": 0.35},
}


def synthesize_sfx_pcm(f0, f1, duration, morph_val, noise_mix, cutoff_hz, volume, sample_rate=44100):
    """Generates 16-bit PCM bytes with pitch sweep, wavetable morph, white noise, and RC low-pass filter."""
    num_samples = max(1, int(sample_rate * duration))
    pcm = bytearray(num_samples * 2)

    # One-pole RC low-pass filter (matching your make_melody filter engine)
    filter_active = cutoff_hz < 5000
    if filter_active:
        dt = 1.0 / sample_rate
        rc = 1.0 / (2.0 * math.pi * max(40.0, float(cutoff_hz)))
        a0 = dt / (rc + dt)
        b1 = rc / (rc + dt)
    else:
        a0, b1 = 1.0, 0.0

    last_sample = 0.0
    phase = 0.0

    for i in range(num_samples):
        progress = i / num_samples
        # Exponential/linear frequency sweep
        freq = f0 + (f1 - f0) * progress
        phase += (2.0 * math.pi * freq) / sample_rate
        cycles = phase / (2.0 * math.pi)

        # Base waveforms
        sine_v = math.sin(phase)
        tri_v = 2.0 * abs(2.0 * (cycles - math.floor(cycles + 0.5))) - 1.0
        saw_v = 2.0 * (cycles - math.floor(0.5 + cycles))
        sq_v = 1.0 if sine_v >= 0 else -1.0

        if morph_val <= 1.0:
            tone = sine_v + (tri_v - sine_v) * morph_val
        elif morph_val <= 2.0:
            tone = tri_v + (saw_v - tri_v) * (morph_val - 1.0)
        else:
            tone = saw_v + (sq_v - saw_v) * (morph_val - 2.0)

        # Mix with white noise for splashes, sizzles, and booms
        noise = random.uniform(-1.0, 1.0)
        raw = tone * (1.0 - noise_mix) + noise * noise_mix

        # Fast attack, smooth decay envelope
        attack = min(1.0, i / max(1, int(num_samples * 0.05)))
        decay = max(0.0, 1.0 - progress)
        amp = raw * attack * decay * volume

        if filter_active:
            amp = (a0 * amp) + (b1 * last_sample)
            last_sample = amp

        q = max(-32768, min(32767, int(amp * 32367)))
        struct.pack_into("<h", pcm, i * 2, q)

    return bytes(pcm)


def pack_wav(pcm_data, sample_rate=44100):
    data_size = len(pcm_data)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + data_size, b"WAVE", b"fmt ",
        16, 1, 1, sample_rate, sample_rate * 2, 2, 16, b"data", data_size
    )
    return header + pcm_data


class GameSFXStudio(QtWidgets.QWidget):
    """Standalone or MH2-dockable Game SFX Synthesizer & Exporter."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Elvaerwyn CC0 Game SFX Synthesizer & Soundboard")
        self.resize(520, 440)
        self.init_ui()

    def init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        layout.addWidget(QtWidgets.QLabel("<b>1. One-Click Game SFX Presets (Audition & Load Parameters):</b>"))
        grid = QtWidgets.QGridLayout()
        for idx, name in enumerate(SFX_PRESETS.keys()):
            btn = QtWidgets.QPushButton(f"🔊 {name}")
            btn.clicked.connect(lambda checked=False, n=name: self.apply_and_play_preset(n))
            grid.addWidget(btn, idx // 2, idx % 2)
        layout.addLayout(grid)

        layout.addWidget(QtWidgets.QLabel("<b>2. Custom SFX Sculpting Knobs:</b>"))
        self.f0_slider = self._add_slider(layout, "Start Pitch (Hz):", 40, 2500, 987)
        self.f1_slider = self._add_slider(layout, "End Pitch (Hz):", 40, 2500, 1318)
        self.dur_slider = self._add_slider(layout, "Duration (ms):", 40, 1500, 220)
        self.morph_slider = self._add_slider(layout, "Wave Morph (0-300):", 0, 300, 120)
        self.noise_slider = self._add_slider(layout, "Noise Mix (%):", 0, 100, 0)
        self.cutoff_slider = self._add_slider(layout, "Low-Pass Cutoff (Hz):", 100, 5000, 4500)

        btn_row = QtWidgets.QHBoxLayout()
        play_btn = QtWidgets.QPushButton("▶ Audition Custom SFX")
        play_btn.setStyleSheet("background-color: #2E7D32; color: white; font-weight: bold; padding: 8px;")
        play_btn.clicked.connect(self.audition_current)

        export_btn = QtWidgets.QPushButton("💾 Export .WAV File")
        export_btn.setStyleSheet("background-color: #0288D1; color: white; font-weight: bold; padding: 8px;")
        export_btn.clicked.connect(self.export_wav_file)

        btn_row.addWidget(play_btn)
        btn_row.addWidget(export_btn)
        layout.addLayout(btn_row)

    def _add_slider(self, parent_layout, label_txt, lo, hi, default):
        row = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel(f"{label_txt} {default}")
        sl = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(default)
        sl.valueChanged.connect(lambda v, l=lbl, t=label_txt: l.setText(f"{t} {v}"))
        row.addWidget(lbl, 1)
        row.addWidget(sl, 2)
        parent_layout.addLayout(row)
        return sl

    def apply_and_play_preset(self, name):
        p = SFX_PRESETS[name]
        self.f0_slider.setValue(int(p["f0"]))
        self.f1_slider.setValue(int(p["f1"]))
        self.dur_slider.setValue(int(p["dur"] * 1000))
        self.morph_slider.setValue(int(p["morph"] * 100))
        self.noise_slider.setValue(int(p["noise"] * 100))
        self.cutoff_slider.setValue(int(p["cutoff"]))
        self.audition_current()

    def build_current_wav(self):
        pcm = synthesize_sfx_pcm(
            self.f0_slider.value(),
            self.f1_slider.value(),
            self.dur_slider.value() / 1000.0,
            self.morph_slider.value() / 100.0,
            self.noise_slider.value() / 100.0,
            self.cutoff_slider.value(),
            0.45
        )
        return pack_wav(pcm)

    def audition_current(self):
        wav_bytes = self.build_current_wav()
        script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
        tmp_wav = os.path.join(script_dir, "_sfx_preview.wav")
        with open(tmp_wav, "wb") as f:
            f.write(wav_bytes)
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(tmp_wav, winsound.SND_FILENAME | winsound.SND_ASYNC)

    def export_wav_file(self):
        script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
        out_dir = os.path.join(script_dir, "data", "sounds")
        os.makedirs(out_dir, exist_ok=True)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Game SFX (.wav)", os.path.join(out_dir, "custom_sfx.wav"), "WAV Audio (*.wav)")
        if path:
            with open(path, "wb") as f:
                f.write(self.build_current_wav())
            QtWidgets.QMessageBox.information(self, "SFX Exported", f"Saved CC0 WAV file to:\n{path}")


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    w = GameSFXStudio()
    w.show()
    sys.exit(app.exec())
