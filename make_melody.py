"""
Elvaerwyn_2026 make_melody-mh2 plugin version py6 v1.7 (Patched Stability Release)
Dual-Purpose: Runs Standalone or Embedded as an MH2 Plugin.
Integrated Advanced Algorithmic Composition Controls and Real-time Oscilloscope Wave Visualizer.
License of Created Content: CC0 (Public Domain) - 100% Free for any use.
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
# 1. ADVANCED PROCEDURAL ADSR ARPEGGIATOR ENGINE (100% CC0)
# =========================================================================

def evaluate_wave_sample(t, frequency, morph_value):
    """Calculates a single mathematical wave sample, morphing seamlessly between types."""
    if frequency <= 0:
        return 0.0
    
    cycle = 2.0 * math.pi * frequency * t
    
    # Generate the base building-block raw wave shapes
    sine_val = math.sin(cycle)
    tri_val = 2.0 * abs(2.0 * (t * frequency - math.floor(t * frequency + 0.5))) - 1.0
    saw_val = 2.0 * (t * frequency - math.floor(0.5 + t * frequency))
    sq_val = 1.0 if math.sin(cycle) >= 0 else -1.0

    # Crossfade blending calculation mechanics (Wavetable Morphing)
    if morph_value <= 1.0:
        # Blend from Sine (0.0) to Triangle (1.0)
        return sine_val + (tri_val - sine_val) * morph_value
    elif morph_value <= 2.0:
        # Blend from Triangle (1.0) to Sawtooth (2.0)
        weight = morph_value - 1.0
        return tri_val + (saw_val - tri_val) * weight
    else:
        # Blend from Sawtooth (2.0) to Square (3.0)
        weight = morph_value - 2.0
        return saw_val + (sq_val - saw_val) * weight


def generate_step_bytes(frequencies, duration_seconds, morph_value, current_step, volume, sample_rate=44100, visual_callback=None, lfo_rate=0, lfo_depth=0, filter_cutoff=5000):
    """Generates 16-bit PCM bytes for a step, applying wavetable morphing, LFO wobble, and digital low-pass filtering."""
    num_samples = int(sample_rate * duration_seconds)
    active_freqs = [float(f) for f in frequencies if f and f > 0]
    
    if not active_freqs:
        return b"\x00" * (num_samples * 2)

    target_frequency = active_freqs[current_step % len(active_freqs)]

    # ADSR Envelope Values scaled to note length
    attack_samples = int(num_samples * 0.1)
    decay_samples = int(num_samples * 0.2)
    release_samples = int(num_samples * 0.2)
    sustain_volume = 0.7

    step_bytes = bytearray(num_samples * 2)
    visual_points = []
    sample_stride = max(1, num_samples // 120)
    time_offset = current_step * duration_seconds

    # ONE-POLE LOW-PASS FILTER INITIALIZATION COEFFS
    # Calculate a smoothing coefficient based on your filter slider Hz value
    cutoff = min(filter_cutoff, 20000)
    if cutoff >= 5000:
        # If the user turns the knob all the way up, completely disable the filter
        filter_active = False
        a0 = 1.0
        b1 = 0.0
    else:
        filter_active = True
        # Standard digital RC filtering coefficient calculation
        dt = 1.0 / sample_rate
        rc = 1.0 / (2.0 * math.pi * cutoff)
        a0 = dt / (rc + dt)
        b1 = rc / (rc + dt)
    
    # Store the previous sample coordinate to track digital history steps
    last_filtered_sample = 0.0

    for i in range(num_samples):
        t = i / sample_rate
        global_t = time_offset + t
        
        # UPGRADED ENGINE: Calculate dynamically morphed audio coordinates instead of static shapes
        raw_sample = evaluate_wave_sample(t, target_frequency, morph_value)

        # Apply basic volume ADSR envelope shapes
        if i < attack_samples:
            envelope = i / attack_samples
        elif i < (attack_samples + decay_samples):
            decay_progress = (i - attack_samples) / decay_samples
            envelope = 1.0 - (decay_progress * (1.0 - sustain_volume))
        elif i > (num_samples - release_samples):
            release_progress = (num_samples - i) / release_samples
            envelope = sustain_volume * release_progress
        else:
            envelope = sustain_volume

        # Calculate dynamic volume modulation wobble from your LFO slider
        if lfo_rate > 0 and lfo_depth > 0:
            lfo_wave = math.sin(2.0 * math.pi * lfo_rate * global_t)
            modulation_amount = (lfo_depth / 100.0) * 0.5
            lfo_multiplier = 1.0 + (lfo_wave * modulation_amount)
        else:
            lfo_multiplier = 1.0

        # Master gain application block before filtering
        amplitude = raw_sample * envelope * volume * lfo_multiplier
        
        # NEW FILTER ENGINE: Smooth out sharp waveform spikes to carve away harsh whistles
        if filter_active:
            current_filtered_sample = (a0 * amplitude) + (b1 * last_filtered_sample)
            last_filtered_sample = current_filtered_sample
            amplitude = current_filtered_sample

        # Quantize the float coordinates safely into signed 16-bit integers
        quantized = int(amplitude * 32367)
        quantized = max(-32768, min(32767, quantized))
        
        struct.pack_into("<h", step_bytes, i * 2, quantized)
        
        if i % sample_stride == 0:
            visual_points.append(amplitude)
            
    if visual_callback and visual_points:
        visual_callback(visual_points)
        
    return bytes(step_bytes)


def build_track_stream(chord_progression, bpm, morph_value, volume, sample_rate=44100, visual_callback=None, lfo_rate=0, lfo_depth=0, filter_cutoff=5000):
    """Compiles steps into a combined raw uncompressed PCM byte stream data array with morph and filter controls."""
    step_duration = (60.0 / bpm) / 4.0
    pcm_stream = b""
    
    global_step_counter = 0
    for chord in chord_progression:
        for subdivision in range(4):
            pcm_stream += generate_step_bytes(
                chord, step_duration, morph_value, global_step_counter, volume, sample_rate, 
                visual_callback, lfo_rate, lfo_depth, filter_cutoff
            )
            global_step_counter += 1
            
    return pcm_stream

def pack_wav_header(pcm_data, sample_rate=44100):
    """Packs raw audio byte streams inside a valid standalone RIFF/WAV layout container."""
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


def export_track_json(filepath, asset_name, mood, bpm, total_chords, layout_type, synth_type, master_seed):
    """Writes an unencumbered CC0 JSON metadata descriptor track index file."""
    meta_structure = {
        "asset_name": asset_name,
        "license": "CC0 (Public Domain)",
        "generator": "Make Melody Game Engine Panel",
        "audio_properties": {
            "format": "WAV",
            "channels": "Mono",
            "bitrate": "16-bit PCM",
            "wave_shape": synth_type,
            "sample_rate": 44100
        },
        "composition_meta": {
            "composition_seed": master_seed,
            "mood_preset": mood,
            "tempo_bpm": bpm,
            "generation_layout": layout_type,
            "sequence_length_beats": total_chords,
            "approx_duration_seconds": round((60.0 / bpm) * total_chords, 2)
        }
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(meta_structure, f, indent=4)


# =========================================================================
# 2. REAL-TIME OSCILLOSCOPE WAVEFORM VISUALIZER COMPONENT
# =========================================================================

class MusicalOscilloscopeCanvas(QtWidgets.QWidget):
    """Native QPainter canvas rendering dancing audio wave frequencies in real time."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.wave_amplitudes = []
        self.setMinimumHeight(160)
        self.setStyleSheet("background-color: #0d0d11; border: 1px solid #2d2d3a; border-radius: 6px;")

    def push_wave_frame(self, amplitudes):
        """Pushes a new packet of audio values to draw."""
        self.wave_amplitudes = amplitudes
        self.update()

    def clear_wave(self):
        """Flattens the wave graph when audio stops."""
        self.wave_amplitudes = []
        self.update()

    def paintEvent(self, event):
        """Draws the dynamic oscilloscope waveform array line maps."""
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        width = self.width()
        height = self.height()
        mid_y = height // 2

        # Draw a technical radar style scanning grid
        painter.setPen(QtGui.QColor("#1a1a24"))
        for i in range(1, 4):
            grid_y = int(height * (i / 4))
            painter.drawLine(0, grid_y, width, grid_y)
        for i in range(1, 8):
            grid_x = int(width * (i / 8))
            painter.drawLine(grid_x, 0, grid_x, height)

        # Baseline horizontal reference axis line
        painter.setPen(QtGui.QPen(QtGui.QColor("#2d2d3a"), 1, QtCore.Qt.DashLine))
        painter.drawLine(0, mid_y, width, mid_y)

        if not self.wave_amplitudes:
            painter.setPen(QtGui.QColor("#4e4e5a"))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "Oscilloscope Engine Offline\nClick Audition to Stream Audio Frequency Matrix")
            return

        # Build a vector path from data points
        path = QtGui.QPainterPath()
        num_points = len(self.wave_amplitudes)
        stride_x = width / max(1, num_points - 1)

        # Start vector rendering path from first coordinate point
        first_y = mid_y - int(self.wave_amplitudes[0] * (height * 0.45))
        path.moveTo(0, first_y)

        for idx in range(1, num_points):
            x_pos = idx * stride_x
            y_pos = mid_y - int(self.wave_amplitudes[idx] * (height * 0.45))
            path.lineTo(x_pos, y_pos)

        # Draw the neon glowing signature waveform path
        glow_pen = QtGui.QPen(QtGui.QColor(0, 230, 118, 40), 5) 
        painter.setPen(glow_pen)
        painter.drawPath(path)

        core_pen = QtGui.QPen(QtGui.QColor("#00E676"), 2) 
        painter.setPen(core_pen)
        painter.drawPath(path)
# =========================================================================
# 3. FULL ADVANCED CONSOLE WORKSPACE UI WIDGET
# =========================================================================

class MakeMelodyWidget(QtWidgets.QWidget):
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
        """Constructs full workspace game sound composition panels."""
        main_layout = QtWidgets.QHBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(12)

        # Left Column: Configuration Controls Panel
        ctrl_scroll = QtWidgets.QScrollArea(self)
        ctrl_scroll.setWidgetResizable(True)
        ctrl_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        ctrl_widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(ctrl_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.setAlignment(QtCore.Qt.AlignTop)

        layout.addWidget(QtWidgets.QLabel("Game Track / Suite Identifier:", self))
        self.name_input = QtWidgets.QLineEdit("level_one_theme", self)
        layout.addWidget(self.name_input)

        # UPGRADED CONTROL: Continuous Wavetable Morphing Slider
        morph_container = QtWidgets.QHBoxLayout()
        morph_container.addWidget(QtWidgets.QLabel("Wavetable Morph (Sine->Tri->Saw->Square):", self))
        self.morph_display = QtWidgets.QLabel("Sine (0.0)", self)
        self.morph_display.setStyleSheet("font-weight: bold; color: #E91E63;")
        morph_container.addWidget(self.morph_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(morph_container)

        self.morph_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.morph_slider.setRange(0, 300)  # Represents 0.00 to 3.00 continuous blend
        self.morph_slider.setValue(0)
        
        def update_morph_label(val):
            v = val / 100.0
            if v < 1.0:
                self.morph_display.setText(f"Sine ➔ Tri ({v:.2f})")
            elif v < 2.0:
                self.morph_display.setText(f"Tri ➔ Saw ({v:.2f})")
            else:
                self.morph_display.setText(f"Saw ➔ Sq ({v:.2f})")
        self.morph_slider.valueChanged.connect(update_morph_label)
        layout.addWidget(self.morph_slider)

        # NEW CONTROL: Low-Pass Filter Cutoff Knob (Slider)
        filter_container = QtWidgets.QHBoxLayout()
        filter_container.addWidget(QtWidgets.QLabel("Low-Pass Filter Cutoff (Hz):", self))
        self.filter_display = QtWidgets.QLabel("Off (20000 Hz)", self)
        self.filter_display.setStyleSheet("font-weight: bold; color: #FF5722;")
        filter_container.addWidget(self.filter_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(filter_container)

        self.filter_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.filter_slider.setRange(80, 5000)  # Smooth control from deep bass up to crisp highs
        self.filter_slider.setValue(5000)
        self.filter_slider.valueChanged.connect(lambda val: self.filter_display.setText(f"{val} Hz" if val < 5000 else "Off (20000 Hz)"))
        layout.addWidget(self.filter_slider)

        layout.addWidget(QtWidgets.QLabel("Game Scene Musical Mood Scale:", self))
        self.mood_dropdown = QtWidgets.QComboBox(self)
        self.mood_dropdown.addItems([
            "Happy Pentatonic Scale", "Melancholic Ambient Minor", "Cyberpunk Industrial Rest",
            "Epic Fantasy Dorian", "Mystical Egyptian Hijaz", "Bright Celestial Lydian", "Spooky Gothic Diminished"
        ])
        layout.addWidget(self.mood_dropdown)

        layout.addWidget(QtWidgets.QLabel("Arrangement Arrangement Pattern:", self))
        self.layout_dropdown = QtWidgets.QComboBox(self)
        self.layout_dropdown.addItems(["Short Rhythmic Loop (Repeating Phrases)", "Long Recording (Full Evolving Progressions)"])
        layout.addWidget(self.layout_dropdown)

        layout.addWidget(QtWidgets.QLabel("Melodic Trajectory / Direction Motion Path:", self))
        self.direction_dropdown = QtWidgets.QComboBox(self)
        self.direction_dropdown.addItems(["Smart Human Alternation", "Strict Ascending Run", "Strict Descending Cascade", "Pendulum Wave Motion"])
        layout.addWidget(self.direction_dropdown)

        layout.addWidget(QtWidgets.QLabel("Melody Generation Seed Integer (0 for Random):", self))
        self.seed_input = QtWidgets.QLineEdit("0", self)
        layout.addWidget(self.seed_input)

        bpm_container = QtWidgets.QHBoxLayout()
        bpm_container.addWidget(QtWidgets.QLabel("Tempo Speed (BPM):", self))
        self.bpm_display = QtWidgets.QLabel("120", self)
        self.bpm_display.setStyleSheet("font-weight: bold; color: #0288D1;")
        bpm_container.addWidget(self.bpm_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(bpm_container)

        self.bpm_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.bpm_slider.setRange(60, 200)
        self.bpm_slider.setValue(120)
        self.bpm_slider.valueChanged.connect(lambda val: self.bpm_display.setText(str(val)))
        layout.addWidget(self.bpm_slider)

        length_container = QtWidgets.QHBoxLayout()
        length_container.addWidget(QtWidgets.QLabel("Track Loop Length (Beats):", self))
        self.length_display = QtWidgets.QLabel("16", self)
        self.length_display.setStyleSheet("font-weight: bold; color: #E65100;")
        length_container.addWidget(self.length_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(length_container)

        self.length_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.length_slider.setRange(4, 64)
        self.length_slider.setValue(16)
        self.length_slider.valueChanged.connect(lambda val: self.length_display.setText(str(val)))
        layout.addWidget(self.length_slider)


        density_container = QtWidgets.QHBoxLayout()
        density_container.addWidget(QtWidgets.QLabel("Note Density (Rests vs Play):", self))
        self.density_display = QtWidgets.QLabel("100%", self)
        self.density_display.setStyleSheet("font-weight: bold; color: #9C27B0;")
        density_container.addWidget(self.density_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(density_container)

        self.density_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.density_slider.setRange(20, 100)
        self.density_slider.setValue(100)
        self.density_slider.valueChanged.connect(lambda val: self.density_display.setText(f"{val}%"))
        layout.addWidget(self.density_slider)

        complexity_container = QtWidgets.QHBoxLayout()
        complexity_container.addWidget(QtWidgets.QLabel("Vertical Octave Jump Complexity:", self))
        self.complexity_display = QtWidgets.QLabel("20%", self)
        self.complexity_display.setStyleSheet("font-weight: bold; color: #FF9800;")
        complexity_container.addWidget(self.complexity_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(complexity_container)

        self.complexity_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.complexity_slider.setRange(0, 100)
        self.complexity_slider.setValue(20)
        self.complexity_slider.valueChanged.connect(lambda val: self.complexity_display.setText(f"{val}%"))
        layout.addWidget(self.complexity_slider)

        vol_container = QtWidgets.QHBoxLayout()
        vol_container.addWidget(QtWidgets.QLabel("Master Volume Output Level:", self))
        self.vol_display = QtWidgets.QLabel("30%", self)
        self.vol_display.setStyleSheet("font-weight: bold; color: #2E7D32;")
        vol_container.addWidget(self.vol_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(vol_container)

        self.vol_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.vol_slider.setRange(5, 100)
        self.vol_slider.setValue(30)
        self.vol_slider.valueChanged.connect(lambda val: self.vol_display.setText(f"{val}%"))
        layout.addWidget(self.vol_slider)

        # New Slider: LFO Modulator Speed (Rate)
        lfo_rate_container = QtWidgets.QHBoxLayout()
        lfo_rate_container.addWidget(QtWidgets.QLabel("LFO Modulator Speed (Hz):", self))
        self.lfo_rate_display = QtWidgets.QLabel("0 Hz (Off)", self)
        self.lfo_rate_display.setStyleSheet("font-weight: bold; color: #009688;")
        lfo_rate_container.addWidget(self.lfo_rate_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(lfo_rate_container)

        self.lfo_rate_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.lfo_rate_slider.setRange(0, 20)  # 0 to 20 cycles per second
        self.lfo_rate_slider.setValue(0)
        self.lfo_rate_slider.valueChanged.connect(lambda val: self.lfo_rate_display.setText(f"{val} Hz" if val > 0 else "0 Hz (Off)"))
        layout.addWidget(self.lfo_rate_slider)

        # New Slider: LFO Modulator Depth (How strong the wobble is)
        lfo_depth_container = QtWidgets.QHBoxLayout()
        lfo_depth_container.addWidget(QtWidgets.QLabel("LFO Modulator Depth:", self))
        self.lfo_depth_display = QtWidgets.QLabel("0%", self)
        self.lfo_depth_display.setStyleSheet("font-weight: bold; color: #009688;")
        lfo_depth_container.addWidget(self.lfo_depth_display, 0, QtCore.Qt.AlignRight)
        layout.addLayout(lfo_depth_container)

        self.lfo_depth_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.lfo_depth_slider.setRange(0, 100)
        self.lfo_depth_slider.setValue(0)
        self.lfo_depth_slider.valueChanged.connect(lambda val: self.lfo_depth_display.setText(f"{val}%"))
        layout.addWidget(self.lfo_depth_slider)

        # NEW CONTROL ROW: Preset Manager Actions
        preset_layout = QtWidgets.QHBoxLayout()
        self.save_preset_btn = QtWidgets.QPushButton("💾 Save Preset", self)
        self.save_preset_btn.clicked.connect(self.save_instrument_preset)
        self.load_preset_btn = QtWidgets.QPushButton("📂 Load Preset", self)
        self.load_preset_btn.clicked.connect(self.load_instrument_preset)
        preset_layout.addWidget(self.save_preset_btn)
        preset_layout.addWidget(self.load_preset_btn)
        layout.addLayout(preset_layout)

        # Path Target Directives (This is where your original block continues!)
        layout.addWidget(QtWidgets.QLabel("Save Destination Workspace Routing:", self))
        self.save_mode_dropdown = QtWidgets.QComboBox(self)
        self.save_mode_dropdown.addItems([
            "Auto-Detect Environment (Hybrid Routing)",
            "Force Local Project Workspace (data/sounds)",
            "Force MakeHuman 2 Global Path"
        ])
        layout.addWidget(self.save_mode_dropdown)

        ctrl_scroll.setWidget(ctrl_widget)
        main_layout.addWidget(ctrl_scroll, 1)

        # Right Column: Analysis Visualizer and Operations Panel (Kept Safe!)
        right_panel = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(QtWidgets.QLabel("Real-time Audio Stream Matrix (Oscilloscope Tracker Map):"))
        
        self.visual_canvas = MusicalOscilloscopeCanvas(self)
        right_layout.addWidget(self.visual_canvas, 1)

        preview_buttons = QtWidgets.QHBoxLayout()
        self.play_btn = QtWidgets.QPushButton("▶ Live Audition Preview", self)
        self.play_btn.setStyleSheet("font-weight: bold; background-color: #2E7D32; color: white; padding: 6px;")
        self.play_btn.clicked.connect(self.start_live_audition)
        
        self.stop_btn = QtWidgets.QPushButton("⏹ Stop", self)
        self.stop_btn.setStyleSheet("font-weight: bold; background-color: #C62828; color: white; padding: 6px;")
        self.stop_btn.clicked.connect(self.stop_live_audition)
        
        preview_buttons.addWidget(self.play_btn)
        preview_buttons.addWidget(self.stop_btn)
        right_layout.addLayout(preview_buttons)

        self.generate_btn = QtWidgets.QPushButton("⚡ Bake Complete CC0 Game Music Asset Suite", self)
        self.generate_btn.setStyleSheet("font-weight: bold; background-color: #0288D1; color: white; padding: 8px; border-radius: 4px;")
        self.generate_btn.clicked.connect(self.process_generation)
        right_layout.addWidget(self.generate_btn)

        main_layout.addWidget(right_panel, 1)


    def resolve_target_directory(self, suite_name):
        """Resolves target folder layout routing directories cleanly, using MH2 fallback rules."""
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
            if getattr(self, 'app', None) or getattr(self, 'glob', None):
                mh2_root = os.path.dirname(os.path.dirname(script_dir))
                return os.path.join(mh2_root, "data", "sounds", suite_name)
            return os.path.join(script_dir, "data", "sounds", suite_name)


    def generate_single_dynamic_step(self, chord, last_note, pendulum_state):
        """Calculates a single step on the fly, instantly reading live slider settings."""
        direction_style = self.direction_dropdown.currentText()
        density_val = self.density_slider.value() / 100.0
        complexity_val = self.complexity_slider.value() / 100.0

        valid_notes = [float(n) for n in chord if isinstance(n, (int, float)) and n > 0]
        if not valid_notes or (random.random() > density_val):
            return [0.0], last_note, pendulum_state

        valid_notes.sort()

        # FIX: Ensure absolute single index positions are selected in every single branch path
        if direction_style == "Strict Ascending Run":
            chosen_note = valid_notes[0] if last_note is None else min(valid_notes, key=lambda x: x if x > last_note else float('inf'))
        elif direction_style == "Strict Descending Cascade":
            chosen_note = valid_notes[-1] if last_note is None else min(valid_notes, key=lambda x: x if x < last_note else float('inf'))
        elif direction_style == "Pendulum Wave Motion":
            # FIX: Grab the first element index [0] instead of pulling the whole list block object
            chosen_note = valid_notes[-1] if pendulum_state else valid_notes[0]
            pendulum_state = not pendulum_state
        else:
            preferred = [n for n in valid_notes if n != last_note]
            chosen_note = random.choice(preferred if preferred else valid_notes)

        # FIX: Handle scale target boundary line fallback drops safely
        if chosen_note == float('inf') or chosen_note is None:
            chosen_note = random.choice(valid_notes)

        last_note = chosen_note
        if random.random() < complexity_val:
            chosen_note *= random.choice([0.5, 2.0])

        # FIX: Lower the absolute safety ceiling filter parameter to 800Hz to prevent ear piercing whines
        MAX_SAFETY_CEILING = 800.0
        
        # Cleanly scale down the active base pitch if it gets too high
        while chosen_note > MAX_SAFETY_CEILING:
            chosen_note /= 2.0

        # Cleanly scale down all remaining chord tones so they don't break the safety ceiling rule
        clamped_chord = []
        for note in valid_notes:
            n_val = note
            while n_val > MAX_SAFETY_CEILING:
                n_val /= 2.0
            clamped_chord.append(n_val)

        dynamic_step = [round(chosen_note, 2)] + [float(n) for n in clamped_chord if n != chosen_note]
        return dynamic_step, last_note, pendulum_state


    def compile_song_progression(self):
        """Builds a complete snapshot progression array layout for standard file writing."""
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
        if input_seed != 0:
            random.seed(input_seed)
        else:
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
    # 4. PIPELINE HANDLERS & ASYNCHRONOUS BACKGROUND OPERATIONS
    # =========================================================================

    def start_live_audition(self):
        """Spins up an active dynamic generation worker thread to stream audio updates."""
        if self.is_playing_preview:
            return
            
        self.is_playing_preview = True
        self.play_btn.setEnabled(False)
        self.play_btn.setText("🔊 Live Streaming...")

        self.current_visual_step = 0
        self.estimated_total_steps = self.length_slider.value()

        self.preview_thread = threading.Thread(target=self.audio_stream_generation_worker, daemon=True)
        self.preview_thread.start()

    def audio_stream_generation_worker(self):
        """Generates audio dynamically one step at a time, instantly adjusting to slider tweaks."""
        try:
            chord_presets = {
                "Happy Pentatonic Scale": [[261.63, 329.63, 392.00], [293.66, 349.23, 440.00], [349.23, 440.00, 523.25], [392.00, 493.88, 587.33]],
                "Melancholic Ambient Minor": [[220.00, 261.63, 329.63], [293.66, 349.23, 440.00], [261.63, 329.63, 392.00], [196.00, 246.94, 293.66]],
                "Cyberpunk Industrial Rest": [[110.00, 155.56], [116.54, 164.81], [110.00, 146.83]],
                "Epic Fantasy Dorian": [[293.66, 349.23, 440.00], [329.63, 392.00, 493.88], [392.00, 493.88, 587.33], [349.23, 440.00, 523.25]],
                "Mystical Egyptian Hijaz": [[220.00, 277.18, 329.63], [233.08, 293.66, 349.23], [293.66, 349.23, 440.00], [196.00, 246.94, 329.63]],
                "Bright Celestial Lydian": [[261.63, 329.63, 392.00], [293.66, 369.99, 440.00], [392.00, 493.88, 587.33], [440.00, 523.25, 659.25]],
                "Spooky Gothic Diminished": [[220.00, 261.63, 311.13], [233.08, 277.18, 329.63], [293.66, 349.23, 415.30]]
            }

            last_note, p_state = None, True
            
            while self.is_playing_preview and self.current_visual_step < self.estimated_total_steps:
                pool = chord_presets[self.mood_dropdown.currentText()]
                current_chord = pool[self.current_visual_step % len(pool)]
                
                # UPGRADED PARAMETERS: Actively read the new morph, filter, and modulation sliders
                bpm = self.bpm_slider.value()
                volume = self.vol_slider.value() / 100.0
                morph_val = self.morph_slider.value() / 100.0
                filter_cutoff = self.filter_slider.value()
                lfo_rate = self.lfo_rate_slider.value()
                lfo_depth = self.lfo_depth_slider.value()

                dynamic_step, last_note, p_state = self.generate_single_dynamic_step(current_chord, last_note, p_state)
                
                def pipe_coordinates(points):
                    self.wave_received_signal.emit(points)

                # RENDER AUDIO: Use the upgraded build_track_stream with morphing and filtering parameters
                raw_pcm = build_track_stream(
                    [dynamic_step], bpm, morph_val, volume, 
                    visual_callback=pipe_coordinates, lfo_rate=lfo_rate, lfo_depth=lfo_depth, filter_cutoff=filter_cutoff
                )
                step_wav = pack_wav_header(raw_pcm)


                if sys.platform == "win32":
                    import winsound
                    winsound.PlaySound(step_wav, winsound.SND_MEMORY)
                else:
                    script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in locals() else os.getcwd()
                    temp_path = os.path.join(script_dir, f"step_{self.current_visual_step}.wav")
                    with open(temp_path, "wb") as f:
                        f.write(step_wav)
                    play_cmd = "afplay" if sys.platform == "darwin" else "aplay"
                    # FIX: Use background execution context operators to stop threading thread blocking bottlenecks
                    os.system(f"{play_cmd} '{temp_path}' > /dev/null 2>&1 &")
                    
                    # Calculate duration to keep sync loop accurate
                    step_duration = (60.0 / bpm)
                    QtCore.QThread.msleep(int(step_duration * 1000))
                    
                    try:
                        os.remove(temp_path)
                    except Exception:
                        pass

                self.current_visual_step += 1
        except Exception as err:
            print(f"[Make Melody Audio Stream Error]: {err}")
        finally:
            self.is_playing_preview = False
            QtCore.QMetaObject.invokeMethod(self, "_reset_ui_after_audition", QtCore.Qt.QueuedConnection)

    @QtCore.Slot(list)
    def _update_oscilloscope_canvas(self, amplitude_points):
        """Receives running stream measurements via cross-thread signals to repaint the visualizer."""
        self.visual_canvas.push_wave_frame(amplitude_points)

    @QtCore.Slot()
    def _reset_ui_after_audition(self):
        """Helper method executed safely on the main GUI thread to clear button states."""
        self.play_btn.setEnabled(True)
        self.play_btn.setText("▶ Live Audition Preview")
        self.visual_canvas.clear_wave()

    def stop_live_audition(self):
        """Halts active audio previews and forces active tracking loops to close down."""
        self.is_playing_preview = False
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        else:
            if sys.platform == "darwin":
                os.system("killall afplay 2>/dev/null")
            else:
                os.system("killall aplay 2>/dev/null")
        self.visual_canvas.clear_wave()

    def process_generation(self):
        """Compiles, structures, and writes your complete 4-file asset pack suite."""
        self.stop_live_audition()
        suite_name = self.name_input.text().strip().lower().replace(" ", "_")
        if not suite_name:
            QtWidgets.QMessageBox.warning(self, "Invalid Input", "Please enter a valid asset name context.")
            return

        target_dir = self.resolve_target_directory(suite_name)
        try:
            os.makedirs(target_dir, exist_ok=True)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Folder Fault", f"Could not map folders: {e}")
            return

        song_progression, finalized_seed = self.compile_song_progression()
        target_bpm = self.bpm_slider.value()
        target_length = self.length_slider.value()
        layout_style = self.layout_dropdown.currentText()
        master_volume = self.vol_slider.value() / 100.0

        try:
            # 1. Output the structured JSON descriptor manifest metadata file
            # Fix: Save 'morph_value' instead of the old synth type string text
            json_path = os.path.join(target_dir, "track_manifest.json")
            export_track_json(
                json_path, 
                suite_name, 
                self.mood_dropdown.currentText(), 
                target_bpm, 
                target_length, 
                layout_style, 
                f"Morphed Wave ({self.morph_slider.value()/100.0:.2f})", 
                finalized_seed
            )

            # 2. UPGRADED ENGINE ASSET BAKING PIPELINE
            # Read the active states of your new sliders before compiling the final asset files
            morph_val = self.morph_slider.value() / 100.0
            filter_cutoff = self.filter_slider.value()
            lfo_rate = self.lfo_rate_slider.value()
            lfo_depth = self.lfo_depth_slider.value()

            audio_filename = f"{suite_name}_track.wav"
            audio_path = os.path.join(target_dir, audio_filename)
            
            # Fix: Call your updated build_track_stream function with all the new controls
            raw_pcm = build_track_stream(
                song_progression, target_bpm, morph_val, master_volume,
                lfo_rate=lfo_rate, lfo_depth=lfo_depth, filter_cutoff=filter_cutoff
            )
            wav_bytes = pack_wav_header(raw_pcm)
            
            with open(audio_path, "wb") as f:
                f.write(wav_bytes)

            # 3. Output the Material asset file (.mhmat)
            mat_file = os.path.join(target_dir, f"{suite_name}.mhmat")
            mhmat_data = f"# MakeHuman Material definition for {suite_name}\n# License: CC0 (Public Domain)\nname {suite_name}Material\nshader default\nlit true\nbackfaceCull true\ndiffuse 0.2 0.5 0.9\n"
            with open(mat_file, "w", encoding="utf-8") as f:
                f.write(mhmat_data)

            # 4. Output the Clothing Layout file (.mhclo)
            clo_file = os.path.join(target_dir, f"{suite_name}.mhclo")
            mhclo_data = f"# MakeHuman Clothing File\n# License: CC0 (Public Domain)\nname {suite_name}\nauthor MakeMelodyEngine\nv_num 0\nuuid 0\nmaterial {suite_name}.mhmat\nx_scale 0 0 0\ny_scale 0 0 0\nz_scale 0 0 0\nverts start\n"
            with open(clo_file, "w", encoding="utf-8") as f:
                f.write(mhclo_data)

            self.visual_canvas.push_wave_frame([random.uniform(-0.1, 0.1) for _ in range(40)])

            QtWidgets.QMessageBox.information(
                self, "Bake Successful",
                f"Make Melody Generated Game Track Successfully!\n\nAll 4 Custom Suite Assets Generated."
            )
        except Exception as err:
            QtWidgets.QMessageBox.critical(self, "Pipeline Error", f"Failed compilation asset packing layout process: {err}")

    def save_instrument_preset(self):
        """Dumps all active console parameters into the actual local data/sounds folder on your storage drive."""
        if "__file__" in globals() or "__file__" in locals():
            script_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            import sys
            script_dir = os.path.dirname(os.path.abspath(sys.argv))
            
        if "system32" in script_dir.lower():
            user_documents = os.path.expanduser("~/Documents")
            script_dir = os.path.join(user_documents, "makehuman2", "plugins")

        local_preset_dir = os.path.join(script_dir, "data", "sounds")
        
        try:
            os.makedirs(local_preset_dir, exist_ok=True)
        except Exception:
            pass

        file_filter = "Melody Preset Files (*.json)"
        filepath, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save Synth Preset Config", local_preset_dir, file_filter
        )
        if not filepath:
            return

        # FIX: Removed the broken self.synth_dropdown target entirely
        preset_snapshot = {
            "morph_value": self.morph_slider.value(),
            "filter_cutoff": self.filter_slider.value(),
            "mood_scale": self.mood_dropdown.currentText(),
            "arrangement": self.layout_dropdown.currentText(),
            "trajectory": self.direction_dropdown.currentText(),
            "bpm": self.bpm_slider.value(),
            "loop_length": self.length_slider.value(),
            "density": self.density_slider.value(),
            "complexity": self.complexity_slider.value(),
            "volume": self.vol_slider.value(),
            "lfo_rate": self.lfo_rate_slider.value(),
            "lfo_depth": self.lfo_depth_slider.value()
        }

        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(preset_snapshot, f, indent=4)
            QtWidgets.QMessageBox.information(self, "Preset Saved", "Your settings were saved locally!")
        except Exception as err:
            QtWidgets.QMessageBox.critical(self, "Save Failed", f"Could not export parameters: {err}")

    def load_instrument_preset(self):
        """Parses an exported configuration descriptor snapshot back into active UI dials."""
        if "__file__" in globals() or "__file__" in locals():
            script_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            import sys
            script_dir = os.path.dirname(os.path.abspath(sys.argv))
            
        if "system32" in script_dir.lower():
            user_documents = os.path.expanduser("~/Documents")
            script_dir = os.path.join(user_documents, "makehuman2", "plugins")

        local_preset_dir = os.path.join(script_dir, "data", "sounds")

        file_filter = "Melody Preset Files (*.json)"
        filepath, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Load Synth Preset Config", local_preset_dir, file_filter
        )
        if not filepath:
            return

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            # FIX: Removed self.synth_dropdown target entirely!
            # Instead, handle loading old styles by mapping them, or load the new morph value directly
            if "synth_type" in data:
                old_type = data.get("synth_type", "Sine Wave")
                mapping = {"Sine Wave": 0, "Triangle Wave": 100, "Sawtooth Wave": 200, "Square Wave": 300}
                self.morph_slider.setValue(mapping.get(old_type, 0))
            else:
                self.morph_slider.setValue(data.get("morph_value", 0))

            # Update the rest of the sliders safely
            self.filter_slider.setValue(data.get("filter_cutoff", 5000))
            self.mood_dropdown.setCurrentText(data.get("mood_scale", "Happy Pentatonic Scale"))
            self.layout_dropdown.setCurrentText(data.get("arrangement", "Short Rhythmic Loop (Repeating Phrases)"))
            self.direction_dropdown.setCurrentText(data.get("trajectory", "Smart Human Alternation"))

            self.bpm_slider.setValue(data.get("bpm", 120))
            self.length_slider.setValue(data.get("loop_length", 16))
            self.density_slider.setValue(data.get("density", 100))
            self.complexity_slider.setValue(data.get("complexity", 20))
            self.vol_slider.setValue(data.get("volume", 30))
            self.lfo_rate_slider.setValue(data.get("lfo_rate", 0))
            self.lfo_depth_slider.setValue(data.get("lfo_depth", 0))

            QtWidgets.QMessageBox.information(self, "Preset Loaded", "Synth parameters configured completely!")
        except Exception as err:
            QtWidgets.QMessageBox.critical(self, "Load Failed", f"Could not parse preset file: {err}")

# =========================================================================
# 5. MH2 PLUGIN PANEL RUNTIME DOCK CONNECTORS
# =========================================================================

def load_extension(app_reference, glob_reference):
    """Hooks our complete synthesizer suite directly inside the MH2 Sidebar Panels."""
    print("[Make Melody] Initializing Advanced Polyphonic Sound Engine Hook...")
    ui_instance = MakeMelodyWidget(app_ref=app_reference, glob_ref=glob_reference)
    
    main_window = None
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, QtWidgets.QMainWindow):
            main_window = widget
            break

    if main_window:
        dock = QtWidgets.QDockWidget("Make Melody Workspace", main_window)
        dock.setObjectName("MH2_MakeMelody_Dock")
        dock.setWidget(ui_instance)
        dock.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea)
        main_window.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        dock.show()
        
    return ui_instance


def unload_extension():
    """Unloads core structures out of memory tree frames cleanly on refresh triggers."""
    print("[Make Melody] Detaching Sound Suite Extension Panels Cleanly...")
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, QtWidgets.QMainWindow):
            dock = widget.findChild(QtWidgets.QDockWidget, "MH2_MakeMelody_Dock")
            if dock:
                widget.removeDockWidget(dock)
                dock.deleteLater()
                break

# =========================================================================
# Standalone Boot Context Execution
# =========================================================================
if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = QtWidgets.QMainWindow()
    window.setWindowTitle("Make Melody Master Console Dev Standalone")
    window.setMinimumSize(880, 540)
    window.setCentralWidget(MakeMelodyWidget())
    window.show()
    sys.exit(app.exec())
