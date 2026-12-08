"""
Elvaerwyn_2026 make_melody_sfx-mh2 plugin version py6 v2.0
Dual-Purpose: Runs Standalone or Embedded as a MakeHuman 2 (MH2) Plugin.
Integrated Procedural Music Arpeggiator + Game SFX Synthesizer, Live Oscilloscope,
Preset Manager, and 4-File CC0 Asset Suite Baker (.wav, .json, .mhmat, .mhclo).
Output License: CC0 (Public Domain) - 100% Free for any use.
"""

import os
import sys
import math
import struct
import random
import json
import threading
from PySide6 import QtWidgets, QtCore, QtGui

# =========================================================================
# 1. UNIFIED PROCEDURAL MUSIC & GAME SFX DSP ENGINE (100% CC0)
# =========================================================================

SFX_PRESETS = {
    "Custom / Manual":       {"f0": 440,  "f1": 440,  "dur": 0.30, "morph": 0,   "noise": 0,  "cutoff": 5000, "lfo_r": 0,  "lfo_d": 0,  "vol": 45},
    "Coin / Cha-Ching":      {"f0": 987,  "f1": 1319, "dur": 0.22, "morph": 120, "noise": 0,  "cutoff": 4500, "lfo_r": 0,  "lfo_d": 0,  "vol": 45},
    "Oven / Service Bell":   {"f0": 1568, "f1": 1568, "dur": 0.38, "morph": 0,   "noise": 0,  "cutoff": 5000, "lfo_r": 6,  "lfo_d": 15, "vol": 45},
    "Water / Herb Splash":   {"f0": 280,  "f1": 820,  "dur": 0.22, "morph": 30,  "noise": 48, "cutoff": 1800, "lfo_r": 12, "lfo_d": 25, "vol": 45},
    "Mystery Secret Chord":  {"f0": 440,  "f1": 659,  "dur": 0.45, "morph": 160, "noise": 0,  "cutoff": 2600, "lfo_r": 5,  "lfo_d": 30, "vol": 45},
    "Laser / Sci-Fi Zap":    {"f0": 1450, "f1": 160,  "dur": 0.24, "morph": 240, "noise": 10, "cutoff": 3800, "lfo_r": 18, "lfo_d": 20, "vol": 45},
    "Jump / Spring Boing":   {"f0": 210,  "f1": 690,  "dur": 0.24, "morph": 80,  "noise": 0,  "cutoff": 3200, "lfo_r": 14, "lfo_d": 35, "vol": 45},
    "Firework / Explosion":  {"f0": 140,  "f1": 38,   "dur": 0.70, "morph": 200, "noise": 85, "cutoff": 950,  "lfo_r": 8,  "lfo_d": 40, "vol": 60},
    "UI Soft Click":         {"f0": 720,  "f1": 520,  "dur": 0.06, "morph": 50,  "noise": 5,  "cutoff": 3000, "lfo_r": 0,  "lfo_d": 0,  "vol": 35},
}


def evaluate_wave_sample(t, frequency, morph_value):
    """Calculates a single mathematical wave sample, morphing seamlessly between types."""
    if frequency <= 0:
        return 0.0

    cycle = 2.0 * math.pi * frequency * t
    sine_val = math.sin(cycle)
    tri_val = 2.0 * abs(2.0 * (t * frequency - math.floor(t * frequency + 0.5))) - 1.0
    saw_val = 2.0 * (t * frequency - math.floor(0.5 + t * frequency))
    sq_val = 1.0 if sine_val >= 0 else -1.0

    if morph_value <= 1.0:
        return sine_val + (tri_val - sine_val) * morph_value
    elif morph_value <= 2.0:
        weight = morph_value - 1.0
        return tri_val + (saw_val - tri_val) * weight
    else:
        weight = morph_value - 2.0
        return saw_val + (sq_val - saw_val) * weight


def generate_step_bytes(frequencies, duration_seconds, morph_value, current_step, volume, sample_rate=44100, visual_callback=None, lfo_rate=0, lfo_depth=0, filter_cutoff=5000):
    """Generates 16-bit PCM bytes for a musical step with wavetable morphing, LFO wobble, and RC low-pass filtering."""
    num_samples = int(sample_rate * duration_seconds)
    active_freqs = [float(f) for f in frequencies if f and f > 0]

    if not active_freqs:
        return b"\x00" * (num_samples * 2)

    target_frequency = active_freqs[current_step % len(active_freqs)]

    attack_samples = int(num_samples * 0.1)
    decay_samples = int(num_samples * 0.2)
    release_samples = int(num_samples * 0.2)
    sustain_volume = 0.7

    step_bytes = bytearray(num_samples * 2)
    visual_points = []
    sample_stride = max(1, num_samples // 120)
    time_offset = current_step * duration_seconds

    cutoff = min(filter_cutoff, 20000)
    if cutoff >= 5000:
        filter_active = False
        a0, b1 = 1.0, 0.0
    else:
        filter_active = True
        dt = 1.0 / sample_rate
        rc = 1.0 / (2.0 * math.pi * max(40.0, float(cutoff)))
        a0 = dt / (rc + dt)
        b1 = rc / (rc + dt)

    last_filtered_sample = 0.0

    for i in range(num_samples):
        t = i / sample_rate
        global_t = time_offset + t
        raw_sample = evaluate_wave_sample(t, target_frequency, morph_value)

        if i < attack_samples:
            envelope = i / max(1, attack_samples)
        elif i < (attack_samples + decay_samples):
            decay_progress = (i - attack_samples) / max(1, decay_samples)
            envelope = 1.0 - (decay_progress * (1.0 - sustain_volume))
        elif i > (num_samples - release_samples):
            release_progress = (num_samples - i) / max(1, release_samples)
            envelope = sustain_volume * release_progress
        else:
            envelope = sustain_volume

        if lfo_rate > 0 and lfo_depth > 0:
            lfo_wave = math.sin(2.0 * math.pi * lfo_rate * global_t)
            lfo_multiplier = 1.0 + (lfo_wave * (lfo_depth / 100.0) * 0.5)
        else:
            lfo_multiplier = 1.0

        amplitude = raw_sample * envelope * volume * lfo_multiplier

        if filter_active:
            current_filtered_sample = (a0 * amplitude) + (b1 * last_filtered_sample)
            last_filtered_sample = current_filtered_sample
            amplitude = current_filtered_sample

        quantized = max(-32768, min(32767, int(amplitude * 32367)))
        struct.pack_into("<h", step_bytes, i * 2, quantized)

        if i % sample_stride == 0:
            visual_points.append(amplitude)

    if visual_callback and visual_points:
        visual_callback(visual_points)

    return bytes(step_bytes)


def generate_sfx_bytes(f0, f1, duration_seconds, morph_value, noise_mix, volume, sample_rate=44100, visual_callback=None, lfo_rate=0, lfo_depth=0, filter_cutoff=5000):
    """Generates 16-bit PCM bytes for a custom Game SFX with pitch sweep, wavetable morph, white noise, LFO, and low-pass filter."""
    num_samples = max(1, int(sample_rate * duration_seconds))
    sfx_bytes = bytearray(num_samples * 2)
    visual_points = []
    sample_stride = max(1, num_samples // 140)

    cutoff = min(filter_cutoff, 20000)
    if cutoff >= 5000:
        filter_active = False
        a0, b1 = 1.0, 0.0
    else:
        filter_active = True
        dt = 1.0 / sample_rate
        rc = 1.0 / (2.0 * math.pi * max(40.0, float(cutoff)))
        a0 = dt / (rc + dt)
        b1 = rc / (rc + dt)

    last_filtered_sample = 0.0
    phase = 0.0

    for i in range(num_samples):
        t = i / sample_rate
        progress = i / num_samples
        freq = f0 + (f1 - f0) * progress
        phase += (2.0 * math.pi * freq) / sample_rate
        cycles = phase / (2.0 * math.pi)

        sine_val = math.sin(phase)
        tri_val = 2.0 * abs(2.0 * (cycles - math.floor(cycles + 0.5))) - 1.0
        saw_val = 2.0 * (cycles - math.floor(0.5 + cycles))
        sq_val = 1.0 if sine_val >= 0 else -1.0

        if morph_value <= 1.0:
            tone = sine_val + (tri_val - sine_val) * morph_value
        elif morph_value <= 2.0:
            tone = tri_val + (saw_val - tri_val) * (morph_value - 1.0)
        else:
            tone = saw_val + (sq_val - saw_val) * (morph_value - 2.0)

        noise = random.uniform(-1.0, 1.0)
        raw_sample = tone * (1.0 - noise_mix) + noise * noise_mix

        attack = min(1.0, i / max(1, int(num_samples * 0.05)))
        decay = max(0.0, 1.0 - progress)
        envelope = attack * decay

        if lfo_rate > 0 and lfo_depth > 0:
            lfo_wave = math.sin(2.0 * math.pi * lfo_rate * t)
            lfo_multiplier = 1.0 + (lfo_wave * (lfo_depth / 100.0) * 0.5)
        else:
            lfo_multiplier = 1.0

        amplitude = raw_sample * envelope * volume * lfo_multiplier

        if filter_active:
            current_filtered_sample = (a0 * amplitude) + (b1 * last_filtered_sample)
            last_filtered_sample = current_filtered_sample
            amplitude = current_filtered_sample

        quantized = max(-32768, min(32767, int(amplitude * 32367)))
        struct.pack_into("<h", sfx_bytes, i * 2, quantized)

        if i % sample_stride == 0:
            visual_points.append(amplitude)

    if visual_callback and visual_points:
        visual_callback(visual_points)

    return bytes(sfx_bytes)

def build_track_stream(chord_progression, bpm, morph_value, volume, sample_rate=44100, visual_callback=None, lfo_rate=0, lfo_depth=0, filter_cutoff=5000):
    step_duration = (60.0 / bpm) / 4.0
    pcm_stream = b""
    global_step_counter = 0
    for chord in chord_progression:
        for _ in range(4):
            pcm_stream += generate_step_bytes(
                chord, step_duration, morph_value, global_step_counter, volume, sample_rate,
                visual_callback, lfo_rate, lfo_depth, filter_cutoff
            )
            global_step_counter += 1
    return pcm_stream

def pack_wav_header(pcm_data, sample_rate=44100):
    num_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * num_channels * (bits_per_sample // 8)
    block_align = num_channels * (bits_per_sample // 8)
    data_size = len(pcm_data)
    chunk_size = 36 + data_size

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", chunk_size, b"WAVE", b"fmt ",
        16, 1, num_channels, sample_rate,
        byte_rate, block_align, bits_per_sample,
        b"data", data_size
    )
    return header + pcm_data

# =========================================================================
# 2. REAL-TIME OSCILLOSCOPE WAVEFORM VISUALIZER COMPONENT
# =========================================================================

class MusicalOscilloscopeCanvas(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.wave_amplitudes = []
        self.setMinimumHeight(180)
        self.setStyleSheet("background-color: #0d0d11; border: 1px solid #2d2d3a; border-radius: 6px;")

    def push_wave_frame(self, amplitudes):
        self.wave_amplitudes = amplitudes
        self.update()

    def clear_wave(self):
        self.wave_amplitudes = []
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        width = self.width()
        height = self.height()
        mid_y = height // 2

        painter.setPen(QtGui.QColor("#1a1a24"))
        for i in range(1, 4):
            grid_y = int(height * (i / 4))
            painter.drawLine(0, grid_y, width, grid_y)
        for i in range(1, 8):
            grid_x = int(width * (i / 8))
            painter.drawLine(grid_x, 0, grid_x, height)

        painter.setPen(QtGui.QPen(QtGui.QColor("#2d2d3a"), 1, QtCore.Qt.DashLine))
        painter.drawLine(0, mid_y, width, mid_y)

        if not self.wave_amplitudes:
            painter.setPen(QtGui.QColor("#4e4e5a"))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "Oscilloscope Engine Ready\nClick Audition Music or Audition SFX to Stream Waveforms")
            return

        path = QtGui.QPainterPath()
        num_points = len(self.wave_amplitudes)
        stride_x = width / max(1, num_points - 1)

        first_y = mid_y - int(self.wave_amplitudes[0] * (height * 0.45))
        path.moveTo(0, first_y)

        for idx in range(1, num_points):
            x_pos = idx * stride_x
            y_pos = mid_y - int(self.wave_amplitudes[idx] * (height * 0.45))
            path.lineTo(x_pos, y_pos)

        painter.setPen(QtGui.QPen(QtGui.QColor(0, 230, 118, 40), 5))
        painter.drawPath(path)

        painter.setPen(QtGui.QPen(QtGui.QColor("#00E676"), 2))
        painter.drawPath(path)
# =========================================================================
# 3. FULL ADVANCED UNIFIED MUSIC + SFX CONSOLE WORKSPACE UI WIDGET
# =========================================================================

class MakeMelodySFXWidget(QtWidgets.QWidget):
    wave_received_signal = QtCore.Signal(list)

    def __init__(self, parent=None, app_ref=None, glob_ref=None):
        super().__init__(parent)
        self.app = app_ref
        self.glob = glob_ref
        self.preview_thread = None
        self.is_playing_preview = False

        self.wave_received_signal.connect(self._update_oscilloscope_canvas)
        self.init_ui()

    def init_ui(self):
        main_layout = QtWidgets.QHBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(12)

        # Left Column: Tabbed Music vs Game SFX Controls
        left_panel = QtWidgets.QWidget()
        left_vbox = QtWidgets.QVBoxLayout(left_panel)
        left_vbox.setContentsMargins(0, 0, 0, 0)
        left_vbox.setSpacing(6)

        left_vbox.addWidget(QtWidgets.QLabel("Asset / Suite Identifier:", self))
        self.name_input = QtWidgets.QLineEdit("level_one_theme", self)
        left_vbox.addWidget(self.name_input)

        self.mode_tabs = QtWidgets.QTabWidget(self)
        left_vbox.addWidget(self.mode_tabs, 1)

        # --- TAB 1: MUSIC ARPEGGIATOR CONTROLS ---
        music_scroll = QtWidgets.QScrollArea()
        music_scroll.setWidgetResizable(True)
        music_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        music_widget = QtWidgets.QWidget()
        m_layout = QtWidgets.QVBoxLayout(music_widget)
        m_layout.setAlignment(QtCore.Qt.AlignTop)

        self.morph_slider, self.morph_display = self._make_slider(m_layout, "Wavetable Morph (0-300):", 0, 300, 0, "#E91E63")
        self.filter_slider, self.filter_display = self._make_slider(m_layout, "Low-Pass Filter (Hz):", 80, 5000, 5000, "#FF5722")

        m_layout.addWidget(QtWidgets.QLabel("Musical Mood Scale:"))
        self.mood_dropdown = QtWidgets.QComboBox()
        self.mood_dropdown.addItems([
            "Happy Pentatonic Scale", "Melancholic Ambient Minor", "Cyberpunk Industrial Rest",
            "Epic Fantasy Dorian", "Mystical Egyptian Hijaz", "Bright Celestial Lydian", "Spooky Gothic Diminished"
        ])
        m_layout.addWidget(self.mood_dropdown)

        m_layout.addWidget(QtWidgets.QLabel("Arrangement Pattern:"))
        self.layout_dropdown = QtWidgets.QComboBox()
        self.layout_dropdown.addItems(["Short Rhythmic Loop (Repeating Phrases)", "Long Recording (Full Evolving Progressions)"])
        m_layout.addWidget(self.layout_dropdown)

        m_layout.addWidget(QtWidgets.QLabel("Melodic Trajectory:"))
        self.direction_dropdown = QtWidgets.QComboBox()
        self.direction_dropdown.addItems(["Smart Human Alternation", "Strict Ascending Run", "Strict Descending Cascade", "Pendulum Wave Motion"])
        m_layout.addWidget(self.direction_dropdown)

        m_layout.addWidget(QtWidgets.QLabel("Melody Seed (0 = Random):"))
        self.seed_input = QtWidgets.QLineEdit("0")
        m_layout.addWidget(self.seed_input)

        self.bpm_slider, self.bpm_display = self._make_slider(m_layout, "Tempo (BPM):", 60, 200, 120, "#0288D1")
        self.length_slider, self.length_display = self._make_slider(m_layout, "Loop Length (Beats):", 4, 64, 16, "#E65100")
        self.density_slider, self.density_display = self._make_slider(m_layout, "Note Density (%):", 20, 100, 100, "#9C27B0")
        self.complexity_slider, self.complexity_display = self._make_slider(m_layout, "Octave Complexity (%):", 0, 100, 20, "#FF9800")
        self.vol_slider, self.vol_display = self._make_slider(m_layout, "Master Volume (%):", 5, 100, 35, "#2E7D32")
        self.lfo_rate_slider, self.lfo_rate_display = self._make_slider(m_layout, "LFO Speed (Hz):", 0, 20, 0, "#009688")
        self.lfo_depth_slider, self.lfo_depth_display = self._make_slider(m_layout, "LFO Depth (%):", 0, 100, 0, "#009688")

        music_scroll.setWidget(music_widget)
        self.mode_tabs.addTab(music_scroll, "🎵 Music Generator")

        # --- TAB 2: GAME SFX SYNTHESIZER CONTROLS ---
        sfx_scroll = QtWidgets.QScrollArea()
        sfx_scroll.setWidgetResizable(True)
        sfx_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        sfx_widget = QtWidgets.QWidget()
        s_layout = QtWidgets.QVBoxLayout(sfx_widget)
        s_layout.setAlignment(QtCore.Qt.AlignTop)

        s_layout.addWidget(QtWidgets.QLabel("Quick Game SFX Preset:"))
        self.sfx_preset_dropdown = QtWidgets.QComboBox()
        self.sfx_preset_dropdown.addItems(list(SFX_PRESETS.keys()))
        self.sfx_preset_dropdown.currentTextChanged.connect(self.apply_sfx_preset)
        s_layout.addWidget(self.sfx_preset_dropdown)

        self.sfx_f0_slider, _ = self._make_slider(s_layout, "Start Pitch (Hz):", 30, 2500, 987, "#E91E63")
        self.sfx_f1_slider, _ = self._make_slider(s_layout, "End Pitch Sweep (Hz):", 30, 2500, 1319, "#E91E63")
        self.sfx_dur_slider, _ = self._make_slider(s_layout, "SFX Duration (ms):", 40, 1500, 220, "#0288D1")
        self.sfx_morph_slider, _ = self._make_slider(s_layout, "Wavetable Morph (0-300):", 0, 300, 120, "#9C27B0")
        self.sfx_noise_slider, _ = self._make_slider(s_layout, "White Noise Mix (%):", 0, 100, 0, "#FF9800")
        self.sfx_cutoff_slider, _ = self._make_slider(s_layout, "Low-Pass Filter (Hz):", 80, 5000, 4500, "#FF5722")
        self.sfx_lfo_rate_slider, _ = self._make_slider(s_layout, "LFO Wobble Speed (Hz):", 0, 25, 0, "#009688")
        self.sfx_lfo_depth_slider, _ = self._make_slider(s_layout, "LFO Wobble Depth (%):", 0, 100, 0, "#009688")
        self.sfx_vol_slider, _ = self._make_slider(s_layout, "SFX Output Volume (%):", 5, 100, 45, "#2E7D32")

        sfx_scroll.setWidget(sfx_widget)
        self.mode_tabs.addTab(sfx_scroll, "🔊 Game SFX Studio")

        # Shared Preset Manager & Routing Controls
        preset_row = QtWidgets.QHBoxLayout()
        self.save_preset_btn = QtWidgets.QPushButton("💾 Save Preset (.json)")
        self.save_preset_btn.clicked.connect(self.save_instrument_preset)
        self.load_preset_btn = QtWidgets.QPushButton("📂 Load Preset (.json)")
        self.load_preset_btn.clicked.connect(self.load_instrument_preset)
        preset_row.addWidget(self.save_preset_btn)
        preset_row.addWidget(self.load_preset_btn)
        left_vbox.addLayout(preset_row)

        left_vbox.addWidget(QtWidgets.QLabel("Save Destination Workspace Routing:"))
        self.save_mode_dropdown = QtWidgets.QComboBox()
        self.save_mode_dropdown.addItems([
            "Auto-Detect Environment (Hybrid Routing)",
            "Force Local Project Workspace (data/sounds)",
            "Force MakeHuman 2 Global Path"
        ])
        left_vbox.addWidget(self.save_mode_dropdown)

        main_layout.addWidget(left_panel, 1)

        # Right Column: Live Oscilloscope & Operations
        right_panel = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(QtWidgets.QLabel("Real-time Audio Stream Matrix (Oscilloscope Tracker Map):"))

        self.visual_canvas = MusicalOscilloscopeCanvas(self)
        right_layout.addWidget(self.visual_canvas, 1)

        preview_row = QtWidgets.QHBoxLayout()
        self.play_btn = QtWidgets.QPushButton("▶ Live Audition (Active Tab)")
        self.play_btn.setStyleSheet("font-weight: bold; background-color: #2E7D32; color: white; padding: 8px;")
        self.play_btn.clicked.connect(self.start_live_audition)

        self.stop_btn = QtWidgets.QPushButton("⏹ Stop")
        self.stop_btn.setStyleSheet("font-weight: bold; background-color: #C62828; color: white; padding: 8px;")
        self.stop_btn.clicked.connect(self.stop_live_audition)

        preview_row.addWidget(self.play_btn, 3)
        preview_row.addWidget(self.stop_btn, 1)
        right_layout.addLayout(preview_row)

        self.generate_btn = QtWidgets.QPushButton("⚡ Bake Complete 4-File CC0 Asset Suite (.wav + .json + .mhmat + .mhclo)")
        self.generate_btn.setStyleSheet("font-weight: bold; background-color: #0288D1; color: white; padding: 10px; border-radius: 4px;")
        self.generate_btn.clicked.connect(self.process_generation)
        right_layout.addWidget(self.generate_btn)

        main_layout.addWidget(right_panel, 1)

    def _make_slider(self, parent_layout, label_text, lo, hi, default, hex_col):
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(label_text))
        val_lbl = QtWidgets.QLabel(str(default))
        val_lbl.setStyleSheet(f"font-weight: bold; color: {hex_col};")
        row.addWidget(val_lbl, 0, QtCore.Qt.AlignRight)
        parent_layout.addLayout(row)

        sl = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(default)
        sl.valueChanged.connect(lambda v, l=val_lbl: l.setText(str(v)))
        parent_layout.addWidget(sl)
        return sl, val_lbl

    def apply_sfx_preset(self, preset_name):
        if preset_name not in SFX_PRESETS:
            return
        p = SFX_PRESETS[preset_name]
        self.sfx_f0_slider.setValue(p["f0"])
        self.sfx_f1_slider.setValue(p["f1"])
        self.sfx_dur_slider.setValue(int(p["dur"] * 1000))
        self.sfx_morph_slider.setValue(p["morph"])
        self.sfx_noise_slider.setValue(p["noise"])
        self.sfx_cutoff_slider.setValue(p["cutoff"])
        self.sfx_lfo_rate_slider.setValue(p["lfo_r"])
        self.sfx_lfo_depth_slider.setValue(p["lfo_d"])
        self.sfx_vol_slider.setValue(p["vol"])
        clean_id = preset_name.lower().replace(" / ", "_").replace(" ", "_").replace("-", "_")
        self.name_input.setText(f"sfx_{clean_id}")

    def resolve_target_directory(self, suite_name):
        if "__file__" in globals() or "__file__" in locals():
            script_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            script_dir = os.getcwd()

        save_selection = self.save_mode_dropdown.currentText()
        if save_selection == "Force Local Project Workspace (data/sounds)":
            return os.path.join(script_dir, "data", "sounds", suite_name)
        elif save_selection == "Force MakeHuman 2 Global Path":
            mh2_root = os.path.dirname(os.path.dirname(script_dir))
            return os.path.join(mh2_root, "data", "sounds", suite_name)
        else:
            if getattr(self, "app", None) or getattr(self, "glob", None):
                mh2_root = os.path.dirname(os.path.dirname(script_dir))
                return os.path.join(mh2_root, "data", "sounds", suite_name)
            return os.path.join(script_dir, "data", "sounds", suite_name)

    def generate_single_dynamic_step(self, chord, last_note, pendulum_state):
        direction_style = self.direction_dropdown.currentText()
        density_val = self.density_slider.value() / 100.0
        complexity_val = self.complexity_slider.value() / 100.0

        valid_notes = [float(n) for n in chord if isinstance(n, (int, float)) and n > 0]
        if not valid_notes or (random.random() > density_val):
            return [0.0], last_note, pendulum_state

        valid_notes.sort()
        if direction_style == "Strict Ascending Run":
            chosen_note = valid_notes[0] if last_note is None else min(valid_notes, key=lambda x: x if x > last_note else float("inf"))
        elif direction_style == "Strict Descending Cascade":
            chosen_note = valid_notes[-1] if last_note is None else min(valid_notes, key=lambda x: x if x < last_note else float("inf"))
        elif direction_style == "Pendulum Wave Motion":
            chosen_note = valid_notes[-1] if pendulum_state else valid_notes[0]
            pendulum_state = not pendulum_state
        else:
            preferred = [n for n in valid_notes if n != last_note]
            chosen_note = random.choice(preferred if preferred else valid_notes)

        if chosen_note == float("inf") or chosen_note is None:
            chosen_note = random.choice(valid_notes)

        last_note = chosen_note
        if random.random() < complexity_val:
            chosen_note *= random.choice([0.5, 2.0])

        while chosen_note > 800.0:
            chosen_note /= 2.0

        clamped_chord = []
        for note in valid_notes:
            n_val = note
            while n_val > 800.0:
                n_val /= 2.0
            clamped_chord.append(n_val)

        return [round(chosen_note, 2)] + [float(n) for n in clamped_chord if n != chosen_note], last_note, pendulum_state

    def compile_song_progression(self):
        chord_presets = {
            "Happy Pentatonic Scale": [[261.63, 329.63, 392.00], [293.66, 349.23, 440.00], [349.23, 440.00, 523.25], [392.00, 493.88, 587.33]],
            "Melancholic Ambient Minor": [[220.00, 261.63, 329.63], [293.66, 349.23, 440.00], [261.63, 329.63, 392.00], [196.00, 246.94, 293.66]],
            "Cyberpunk Industrial Rest": [[110.00, 155.56], [116.54, 164.81], [110.00, 146.83]],
            "Epic Fantasy Dorian": [[293.66, 349.23, 440.00], [329.63, 392.00, 493.88], [392.00, 493.88, 587.33], [349.23, 440.00, 523.25]],
            "Mystical Egyptian Hijaz": [[220.00, 277.18, 329.63], [233.08, 293.66, 349.23], [293.66, 349.23, 440.00], [196.00, 246.94, 329.63]],
            "Bright Celestial Lydian": [[261.63, 329.63, 392.00], [293.66, 369.99, 440.00], [392.00, 493.88, 587.33], [440.00, 523.25, 659.25]],
            "Spooky Gothic Diminished": [[220.00, 261.63, 311.13], [233.08, 277.18, 329.63], [293.66, 349.23, 415.30]]
        }
        chosen_pool = chord_presets[self.mood_dropdown.currentText()]
        target_length = self.length_slider.value()
        layout_style = self.layout_dropdown.currentText()

        try:
            input_seed = int(self.seed_input.text().strip())
        except ValueError:
            input_seed = 0
        if input_seed == 0:
            input_seed = random.randint(10000, 99999)
        random.seed(input_seed)

        if "Short Rhythmic Loop" in layout_style:
            loop_pattern = [random.choice(chosen_pool) for _ in range(max(4, target_length // 2))]
            base_progression = (loop_pattern * (target_length // len(loop_pattern) + 1))[:target_length]
        else:
            base_progression = [random.choice(chosen_pool) for _ in range(target_length)]

        song_progression = []
        last_note, p_state = None, True
        for chord in base_progression:
            step, last_note, p_state = self.generate_single_dynamic_step(chord, last_note, p_state)
            song_progression.append(step)

        random.seed()
        return song_progression, input_seed

    # =========================================================================
    # 4. LIVE AUDITION STREAMING (MUSIC OR GAME SFX TAB)
    # =========================================================================

    def start_live_audition(self):
        if self.is_playing_preview:
            return
        self.is_playing_preview = True
        self.play_btn.setEnabled(False)
        self.play_btn.setText("🔊 Streaming...")

        active_tab = self.mode_tabs.currentIndex()
        self.preview_thread = threading.Thread(
            target=self._audition_worker, args=(active_tab,), daemon=True
        )
        self.preview_thread.start()

    def _play_wav_bytes_blocking(self, wav_bytes, idx=0):
        script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
        tmp_path = os.path.join(script_dir, f"_audition_tmp_{idx}.wav")
        with open(tmp_path, "wb") as f:
            f.write(wav_bytes)
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(tmp_path, winsound.SND_FILENAME)
        else:
            cmd = "afplay" if sys.platform == "darwin" else "aplay"
            os.system(f"{cmd} '{tmp_path}' > /dev/null 2>&1")
        try:
            os.remove(tmp_path)
        except Exception:
            pass

    def _audition_worker(self, tab_index):
        try:
            def pipe_wave(points):
                self.wave_received_signal.emit(points)

            if tab_index == 1:
                # Tab 1: Game SFX Audition
                raw_pcm = generate_sfx_bytes(
                    self.sfx_f0_slider.value(),
                    self.sfx_f1_slider.value(),
                    self.sfx_dur_slider.value() / 1000.0,
                    self.sfx_morph_slider.value() / 100.0,
                    self.sfx_noise_slider.value() / 100.0,
                    self.sfx_vol_slider.value() / 100.0,
                    visual_callback=pipe_wave,
                    lfo_rate=self.sfx_lfo_rate_slider.value(),
                    lfo_depth=self.sfx_lfo_depth_slider.value(),
                    filter_cutoff=self.sfx_cutoff_slider.value(),
                )
                self._play_wav_bytes_blocking(pack_wav_header(raw_pcm), 0)
            else:
                # Tab 0: Music Arpeggiator Stream
                chord_presets = {
                    "Happy Pentatonic Scale": [[261.63, 329.63, 392.00], [293.66, 349.23, 440.00], [349.23, 440.00, 523.25], [392.00, 493.88, 587.33]],
                    "Melancholic Ambient Minor": [[220.00, 261.63, 329.63], [293.66, 349.23, 440.00], [261.63, 329.63, 392.00], [196.00, 246.94, 293.66]],
                    "Cyberpunk Industrial Rest": [[110.00, 155.56], [116.54, 164.81], [110.00, 146.83]],
                    "Epic Fantasy Dorian": [[293.66, 349.23, 440.00], [329.63, 392.00, 493.88], [392.00, 493.88, 587.33], [349.23, 440.00, 523.25]],
                    "Mystical Egyptian Hijaz": [[220.00, 277.18, 329.63], [233.08, 293.66, 349.23], [293.66, 349.23, 440.00], [196.00, 246.94, 329.63]],
                    "Bright Celestial Lydian": [[261.63, 329.63, 392.00], [293.66, 369.99, 440.00], [392.00, 493.88, 587.33], [440.00, 523.25, 659.25]],
                    "Spooky Gothic Diminished": [[220.00, 261.63, 311.13], [233.08, 277.18, 329.63], [293.66, 349.23, 415.30]]
                }
                total_steps = self.length_slider.value()
                last_note, p_state = None, True
                step_idx = 0
                while self.is_playing_preview and step_idx < total_steps:
                    pool = chord_presets[self.mood_dropdown.currentText()]
                    chord = pool[step_idx % len(pool)]
                    bpm = self.bpm_slider.value()
                    dyn_step, last_note, p_state = self.generate_single_dynamic_step(chord, last_note, p_state)
                    raw_pcm = build_track_stream(
                        [dyn_step], bpm,
                        self.morph_slider.value() / 100.0,
                        self.vol_slider.value() / 100.0,
                        visual_callback=pipe_wave,
                        lfo_rate=self.lfo_rate_slider.value(),
                        lfo_depth=self.lfo_depth_slider.value(),
                        filter_cutoff=self.filter_slider.value(),
                    )
                    self._play_wav_bytes_blocking(pack_wav_header(raw_pcm), step_idx)
                    step_idx += 1
        except Exception as err:
            print(f"[Audio Stream Error]: {err}")
        finally:
            self.is_playing_preview = False
            QtCore.QMetaObject.invokeMethod(self, "_reset_ui_after_audition", QtCore.Qt.QueuedConnection)

    @QtCore.Slot(list)
    def _update_oscilloscope_canvas(self, points):
        self.visual_canvas.push_wave_frame(points)

    @QtCore.Slot()
    def _reset_ui_after_audition(self):
        self.play_btn.setEnabled(True)
        self.play_btn.setText("▶ Live Audition (Active Tab)")
        self.visual_canvas.clear_wave()
    def stop_live_audition(self):
        self.is_playing_preview = False
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        self.visual_canvas.clear_wave()

    # =========================================================================
    # 5. COMPLETE 4-FILE CC0 ASSET SUITE BAKER & JSON PRESET MANAGER
    # =========================================================================

    def process_generation(self):
        self.stop_live_audition()
        suite_name = self.name_input.text().strip().lower().replace(" ", "_")
        if not suite_name:
            QtWidgets.QMessageBox.warning(self, "Invalid Input", "Please enter a valid asset name.")
            return

        target_dir = self.resolve_target_directory(suite_name)
        os.makedirs(target_dir, exist_ok=True)
        is_sfx = (self.mode_tabs.currentIndex() == 1)

        try:
            if is_sfx:
                raw_pcm = generate_sfx_bytes(
                    self.sfx_f0_slider.value(),
                    self.sfx_f1_slider.value(),
                    self.sfx_dur_slider.value() / 1000.0,
                    self.sfx_morph_slider.value() / 100.0,
                    self.sfx_noise_slider.value() / 100.0,
                    self.sfx_vol_slider.value() / 100.0,
                    lfo_rate=self.sfx_lfo_rate_slider.value(),
                    lfo_depth=self.sfx_lfo_depth_slider.value(),
                    filter_cutoff=self.sfx_cutoff_slider.value(),
                )
                meta = {
                    "asset_name": suite_name,
                    "type": "Game SFX",
                    "license": "CC0 (Public Domain)",
                    "preset": self.sfx_preset_dropdown.currentText(),
                    "f0_hz": self.sfx_f0_slider.value(),
                    "f1_hz": self.sfx_f1_slider.value(),
                    "duration_ms": self.sfx_dur_slider.value(),
                    "noise_mix": self.sfx_noise_slider.value(),
                }
                wav_name = f"{suite_name}.wav"
            else:
                prog, seed = self.compile_song_progression()
                raw_pcm = build_track_stream(
                    prog, self.bpm_slider.value(),
                    self.morph_slider.value() / 100.0,
                    self.vol_slider.value() / 100.0,
                    lfo_rate=self.lfo_rate_slider.value(),
                    lfo_depth=self.lfo_depth_slider.value(),
                    filter_cutoff=self.filter_slider.value(),
                )
                meta = {
                    "asset_name": suite_name,
                    "type": "Music Loop",
                    "license": "CC0 (Public Domain)",
                    "seed": seed,
                    "mood": self.mood_dropdown.currentText(),
                    "bpm": self.bpm_slider.value(),
                }
                wav_name = f"{suite_name}_track.wav"

            with open(os.path.join(target_dir, wav_name), "wb") as f:
                f.write(pack_wav_header(raw_pcm))

            with open(os.path.join(target_dir, "asset_manifest.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=4)

            with open(os.path.join(target_dir, f"{suite_name}.mhmat"), "w", encoding="utf-8") as f:
                f.write(f"# MakeHuman Material definition for {suite_name}\n# License: CC0\nname {suite_name}Material\nshader default\nlit true\ndiffuse 0.2 0.5 0.9\n")

            with open(os.path.join(target_dir, f"{suite_name}.mhclo"), "w", encoding="utf-8") as f:
                f.write(f"# MakeHuman Clothing File\n# License: CC0\nname {suite_name}\nauthor MakeMelodySFXEngine\nv_num 0\nuuid 0\nmaterial {suite_name}.mhmat\nx_scale 0 0 0\ny_scale 0 0 0\nz_scale 0 0 0\nverts start\n")

            QtWidgets.QMessageBox.information(self, "Bake Successful", f"Exported complete 4-file CC0 suite to:\n{target_dir}")
        except Exception as err:
            QtWidgets.QMessageBox.critical(self, "Bake Error", f"Failed to export suite: {err}")

    def save_instrument_preset(self):
        script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
        local_dir = os.path.join(script_dir, "data", "sounds")
        os.makedirs(local_dir, exist_ok=True)
        filepath, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Audio Preset", local_dir, "JSON Preset (*.json)")
        if not filepath:
            return
        data = {
            "active_tab": self.mode_tabs.currentIndex(),
            "music": {
                "morph": self.morph_slider.value(), "filter": self.filter_slider.value(),
                "mood": self.mood_dropdown.currentText(), "layout": self.layout_dropdown.currentText(),
                "direction": self.direction_dropdown.currentText(), "bpm": self.bpm_slider.value(),
                "length": self.length_slider.value(), "density": self.density_slider.value(),
                "complexity": self.complexity_slider.value(), "vol": self.vol_slider.value(),
                "lfo_r": self.lfo_rate_slider.value(), "lfo_d": self.lfo_depth_slider.value(),
            },
            "sfx": {
                "f0": self.sfx_f0_slider.value(), "f1": self.sfx_f1_slider.value(),
                "dur": self.sfx_dur_slider.value(), "morph": self.sfx_morph_slider.value(),
                "noise": self.sfx_noise_slider.value(), "cutoff": self.sfx_cutoff_slider.value(),
                "lfo_r": self.sfx_lfo_rate_slider.value(), "lfo_d": self.sfx_lfo_depth_slider.value(),
                "vol": self.sfx_vol_slider.value(),
            }
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

    def load_instrument_preset(self):
        script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
        local_dir = os.path.join(script_dir, "data", "sounds")
        filepath, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Load Audio Preset", local_dir, "JSON Preset (*.json)")
        if not filepath:
            return
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.mode_tabs.setCurrentIndex(data.get("active_tab", 0))
        if "music" in data:
            m = data["music"]
            self.morph_slider.setValue(m.get("morph", 0))
            self.filter_slider.setValue(m.get("filter", 5000))
            self.mood_dropdown.setCurrentText(m.get("mood", "Happy Pentatonic Scale"))
            self.layout_dropdown.setCurrentText(m.get("layout", "Short Rhythmic Loop (Repeating Phrases)"))
            self.direction_dropdown.setCurrentText(m.get("direction", "Smart Human Alternation"))
            self.bpm_slider.setValue(m.get("bpm", 120))
            self.length_slider.setValue(m.get("length", 16))
            self.density_slider.setValue(m.get("density", 100))
            self.complexity_slider.setValue(m.get("complexity", 20))
            self.vol_slider.setValue(m.get("vol", 35))
            self.lfo_rate_slider.setValue(m.get("lfo_r", 0))
            self.lfo_depth_slider.setValue(m.get("lfo_d", 0))
        if "sfx" in data:
            s = data["sfx"]
            self.sfx_f0_slider.setValue(s.get("f0", 987))
            self.sfx_f1_slider.setValue(s.get("f1", 1319))
            self.sfx_dur_slider.setValue(s.get("dur", 220))
            self.sfx_morph_slider.setValue(s.get("morph", 120))
            self.sfx_noise_slider.setValue(s.get("noise", 0))
            self.sfx_cutoff_slider.setValue(s.get("cutoff", 4500))
            self.sfx_lfo_rate_slider.setValue(s.get("lfo_r", 0))
            self.sfx_lfo_depth_slider.setValue(s.get("lfo_d", 0))
            self.sfx_vol_slider.setValue(s.get("vol", 45))


# =========================================================================
# 6. MH2 PLUGIN PANEL RUNTIME DOCK CONNECTORS & STANDALONE BOOT
# =========================================================================

def load_extension(app_reference, glob_reference):
    ui_instance = MakeMelodySFXWidget(app_ref=app_reference, glob_ref=glob_reference)
    main_window = next((w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, QtWidgets.QMainWindow)), None)
    if main_window:
        dock = QtWidgets.QDockWidget("Make Melody & SFX Studio", main_window)
        dock.setObjectName("MH2_MakeMelodySFX_Dock")
        dock.setWidget(ui_instance)
        dock.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea)
        main_window.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        dock.show()
    return ui_instance

def unload_extension():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMainWindow):
            dock = w.findChild(QtWidgets.QDockWidget, "MH2_MakeMelodySFX_Dock")
            if dock:
                w.removeDockWidget(dock)
                dock.deleteLater()
                break


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = QtWidgets.QMainWindow()
    window.setWindowTitle("Make Melody & Game SFX Studio v2.0 (Standalone / MH2 Plugin)")
    window.setMinimumSize(940, 580)
    window.setCentralWidget(MakeMelodySFXWidget())
    window.show()
    sys.exit(app.exec())

