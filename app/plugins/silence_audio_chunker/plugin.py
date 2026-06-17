from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugins.silence_audio_chunker.silence_chunker import (
    create_chunk_plan,
    format_timestamp,
    split_chunks,
    write_json_plan,
)


ROOT = Path(__file__).resolve().parents[3]


class SilenceAudioChunkerWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._last_plan = None

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        source_row = QHBoxLayout()
        self.source_input = QLineEdit()
        browse_source_btn = QPushButton("Browse")
        browse_source_btn.clicked.connect(self.browse_source)
        source_row.addWidget(self.source_input, stretch=1)
        source_row.addWidget(browse_source_btn)
        form.addRow("Media File:", source_row)

        output_row = QHBoxLayout()
        self.output_dir_input = QLineEdit(str(ROOT / "app_data" / "silence_chunks"))
        browse_output_btn = QPushButton("Browse")
        browse_output_btn.clicked.connect(self.browse_output_dir)
        output_row.addWidget(self.output_dir_input, stretch=1)
        output_row.addWidget(browse_output_btn)
        form.addRow("Output Dir:", output_row)

        self.detector_combo = QComboBox()
        self.detector_combo.addItem("ffmpeg silencedetect", "ffmpeg")
        self.detector_combo.addItem("original jumpcutter-style", "jumpcutter")
        form.addRow("Detector:", self.detector_combo)

        self.target_duration = QDoubleSpinBox()
        self.target_duration.setRange(5.0, 3600.0)
        self.target_duration.setDecimals(1)
        self.target_duration.setValue(30.0)
        form.addRow("Target Seconds:", self.target_duration)

        self.silence_threshold = QDoubleSpinBox()
        self.silence_threshold.setRange(-90.0, -5.0)
        self.silence_threshold.setDecimals(1)
        self.silence_threshold.setValue(-35.0)
        form.addRow("Silence dB:", self.silence_threshold)

        self.min_silence = QDoubleSpinBox()
        self.min_silence.setRange(0.05, 10.0)
        self.min_silence.setDecimals(2)
        self.min_silence.setValue(0.45)
        form.addRow("Min Silence:", self.min_silence)

        self.magnitude_threshold_ratio = QDoubleSpinBox()
        self.magnitude_threshold_ratio.setRange(0.001, 1.0)
        self.magnitude_threshold_ratio.setDecimals(3)
        self.magnitude_threshold_ratio.setSingleStep(0.005)
        self.magnitude_threshold_ratio.setValue(0.02)
        form.addRow("JC Magnitude Ratio:", self.magnitude_threshold_ratio)

        self.failure_tolerance_ratio = QDoubleSpinBox()
        self.failure_tolerance_ratio.setRange(0.0, 2.0)
        self.failure_tolerance_ratio.setDecimals(3)
        self.failure_tolerance_ratio.setSingleStep(0.01)
        self.failure_tolerance_ratio.setValue(0.1)
        form.addRow("JC Failure Ratio:", self.failure_tolerance_ratio)

        self.space_on_edges = QDoubleSpinBox()
        self.space_on_edges.setRange(0.0, 5.0)
        self.space_on_edges.setDecimals(2)
        self.space_on_edges.setValue(0.1)
        form.addRow("JC Edge Trim:", self.space_on_edges)

        self.max_kept_silence = QDoubleSpinBox()
        self.max_kept_silence.setRange(0.0, 60.0)
        self.max_kept_silence.setDecimals(2)
        self.max_kept_silence.setValue(4.0)
        form.addRow("Cut Silence Over:", self.max_kept_silence)

        self.edge_keep = QDoubleSpinBox()
        self.edge_keep.setRange(0.0, 3.0)
        self.edge_keep.setDecimals(2)
        self.edge_keep.setValue(0.12)
        form.addRow("Edge Keep:", self.edge_keep)

        self.sample_rate = QSpinBox()
        self.sample_rate.setRange(0, 192000)
        self.sample_rate.setValue(16000)
        self.sample_rate.setSpecialValueText("source")
        form.addRow("Split Sample Rate:", self.sample_rate)

        self.split_files = QCheckBox("Write chunk audio files")
        self.split_files.setChecked(False)
        form.addRow("Split:", self.split_files)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        plan_btn = QPushButton("Create Timing Plan")
        plan_btn.clicked.connect(self.create_plan)
        button_row.addWidget(plan_btn)

        split_btn = QPushButton("Plan and Split")
        split_btn.clicked.connect(self.plan_and_split)
        button_row.addWidget(split_btn)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel("Status: Idle")
        main_layout.addWidget(self.status_label)

        self.output_text = QTextEdit()
        self.output_text.setReadOnly(True)
        main_layout.addWidget(self.output_text, stretch=1)

    def browse_source(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio/Video",
            str(ROOT),
            (
                "Media files (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac "
                "*.mp4 *.mkv *.mov *.avi *.webm *.wmv *.flv *.mpeg *.mpg *.m4v);;All files (*.*)"
            ),
        )
        if selected:
            self.source_input.setText(selected)

    def browse_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            self.output_dir_input.text().strip() or str(ROOT),
        )
        if selected:
            self.output_dir_input.setText(selected)

    def create_plan(self) -> None:
        self._run(split=False)

    def plan_and_split(self) -> None:
        self._run(split=True)

    def _run(self, split: bool) -> None:
        source = Path(self.source_input.text().strip())
        if not source.exists():
            QMessageBox.warning(self, "Missing Media", "Select an existing audio/video file first.")
            return

        try:
            plan = create_chunk_plan(
                source,
                detector=self.detector_combo.currentData(),
                silence_threshold_db=self.silence_threshold.value(),
                min_silence_duration=self.min_silence.value(),
                magnitude_threshold_ratio=self.magnitude_threshold_ratio.value(),
                failure_tolerance_ratio=self.failure_tolerance_ratio.value(),
                space_on_edges=self.space_on_edges.value(),
                target_duration=self.target_duration.value(),
                max_kept_silence=self.max_kept_silence.value(),
                edge_keep=self.edge_keep.value(),
            )
            output_dir = Path(self.output_dir_input.text().strip()) / source.stem
            json_path = output_dir / "chunk_plan.json"
            write_json_plan(plan, json_path)
            outputs = []
            if split or self.split_files.isChecked():
                outputs = split_chunks(
                    plan,
                    output_dir,
                    sample_rate=self.sample_rate.value(),
                )
        except Exception as exc:
            QMessageBox.critical(self, "Chunking Failed", str(exc))
            self.status_label.setText("Status: Failed")
            return

        self._last_plan = plan
        lines = [
            f"Source: {plan.source_path}",
            f"Duration: {plan.duration:.3f}s",
            f"Silence ranges: {len(plan.silence_ranges)}",
            f"Speech ranges: {len(plan.speech_ranges)}",
            f"Chunks: {len(plan.chunks)}",
            f"JSON plan: {json_path}",
            "",
        ]
        for index, chunk in enumerate(plan.chunks, start=1):
            lines.append(
                f"{index:04d} {format_timestamp(chunk.start)} -> "
                f"{format_timestamp(chunk.end)} ({chunk.duration:.3f}s)"
            )
        if outputs:
            lines.extend(["", f"Split files: {len(outputs)}", f"Split dir: {output_dir}"])
        lines.extend(["", "JSON:", json.dumps(plan.to_dict(), indent=2)])
        self.output_text.setPlainText("\n".join(lines))
        self.status_label.setText(f"Status: Planned {len(plan.chunks)} chunks")


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="silence_audio_chunker",
        name="Silence Audio Chunker",
        description=(
            "Detect silence with ffmpeg, create ASR-friendly chunk timings, "
            "and optionally split chunks. CLI: python -m app.plugins.silence_audio_chunker.cli <media>"
        ),
        create_widget=SilenceAudioChunkerWidget,
    )
