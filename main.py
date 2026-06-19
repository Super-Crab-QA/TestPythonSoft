"""Portable screen OCR translator desktop app for Windows 11.

Run with: python main.py
Build portable folder with: pyinstaller screen_translator.spec
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from dataclasses import dataclass
from typing import List, Optional

from PyQt5.QtCore import QPoint, QRect, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

try:
    from deep_translator import GoogleTranslator
except ImportError:  # pragma: no cover - shown to users at runtime
    GoogleTranslator = None


@dataclass
class TextBlock:
    """Recognized and translated text placed relative to the capture rectangle."""

    text: str
    left: int
    top: int
    width: int
    height: int


LANGUAGES = {
    "English": "en",
    "Russian": "ru",
    "German": "de",
    "French": "fr",
    "Spanish": "es",
    "Italian": "it",
    "Japanese": "ja",
    "Chinese (simplified)": "zh-CN",
    "Korean": "ko",
    "Portuguese": "pt",
}


class WindowsOcrEngine:
    """Uses the Windows 11 built-in OCR engine through WinRT.

    The OCR runtime is part of Windows, so the portable executable does not need
    Tesseract or another separately installed native OCR package.
    """

    async def recognize_png(self, image_path: str) -> List[TextBlock]:
        try:
            from winsdk.windows.graphics.imaging import BitmapDecoder
            from winsdk.windows.media.ocr import OcrEngine
            from winsdk.windows.storage import StorageFile
        except ImportError as exc:  # pragma: no cover - depends on packaged app
            raise RuntimeError("The bundled 'winsdk' package is required for Windows OCR.") from exc

        if os.name != "nt":
            raise RuntimeError("Built-in OCR is available only on Windows 10/11.")

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise RuntimeError("Windows OCR engine is unavailable. Install at least one Windows OCR language pack.")

        file = await StorageFile.get_file_from_path_async(os.path.abspath(image_path))
        stream = await file.open_read_async()
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        result = await engine.recognize_async(bitmap)

        blocks: List[TextBlock] = []
        for line in result.lines:
            if not line.text.strip():
                continue
            left = min(word.bounding_rect.x for word in line.words)
            top = min(word.bounding_rect.y for word in line.words)
            right = max(word.bounding_rect.x + word.bounding_rect.width for word in line.words)
            bottom = max(word.bounding_rect.y + word.bounding_rect.height for word in line.words)
            blocks.append(TextBlock(line.text.strip(), int(left), int(top), int(right - left), int(bottom - top)))
        return blocks


class CaptureFrame(QMainWindow):
    """Transparent resizable overlay that defines the OCR capture area."""

    moved_or_resized = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OCR capture area")
        self.setGeometry(120, 120, 640, 260)
        self._drag_pos: Optional[QPoint] = None
        self._resize_origin: Optional[QPoint] = None
        self._resize_rect: Optional[QRect] = None
        self._border_alpha = 170
        self._always_on_top = True
        self._apply_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(160, 80)

    def _apply_flags(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self._always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()

    def set_border_opacity(self, value: float) -> None:
        self._border_alpha = int(max(0.05, min(1.0, value)) * 255)
        self.update()

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        self._apply_flags()

    def capture_rect(self) -> QRect:
        return self.frameGeometry()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(30, 144, 255, 24))
        pen = QPen(QColor(30, 144, 255, self._border_alpha), 4)
        painter.setPen(pen)
        painter.drawRect(self.rect().adjusted(2, 2, -2, -2))
        painter.fillRect(self.width() - 20, self.height() - 20, 18, 18, QColor(30, 144, 255, self._border_alpha))

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() != Qt.LeftButton:
            return
        if event.pos().x() > self.width() - 28 and event.pos().y() > self.height() - 28:
            self._resize_origin = event.globalPos()
            self._resize_rect = self.geometry()
        else:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._resize_origin and self._resize_rect:
            delta = event.globalPos() - self._resize_origin
            self.resize(max(self.minimumWidth(), self._resize_rect.width() + delta.x()), max(self.minimumHeight(), self._resize_rect.height() + delta.y()))
            self.moved_or_resized.emit()
        elif self._drag_pos:
            self.move(event.globalPos() - self._drag_pos)
            self.moved_or_resized.emit()
        elif event.pos().x() > self.width() - 28 and event.pos().y() > self.height() - 28:
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self.setCursor(Qt.SizeAllCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._drag_pos = None
        self._resize_origin = None
        self._resize_rect = None
        self.moved_or_resized.emit()


class OcrTranslateWorker(QThread):
    completed = pyqtSignal(list, str)
    failed = pyqtSignal(str)

    def __init__(self, image_path: str, target_language: str) -> None:
        super().__init__()
        self.image_path = image_path
        self.target_language = target_language

    def run(self) -> None:
        if GoogleTranslator is None:
            self._cleanup()
            self.failed.emit("Missing translation dependency. Install or bundle deep-translator.")
            return
        try:
            words = asyncio.run(WindowsOcrEngine().recognize_png(self.image_path))
            source_text = " ".join(block.text for block in words)
            translated_blocks = self._translate_blocks(words)
            self.completed.emit(translated_blocks, source_text)
        except Exception as exc:  # keep worker failures visible in the UI
            self.failed.emit(str(exc))
        finally:
            self._cleanup()

    def _translate_blocks(self, blocks: List[TextBlock]) -> List[TextBlock]:
        translator = GoogleTranslator(source="auto", target=self.target_language)
        translated: List[TextBlock] = []
        for block in blocks:
            translated_text = translator.translate(block.text) or block.text
            translated.append(TextBlock(translated_text, block.left, block.top, block.width, block.height))
        return translated

    def _cleanup(self) -> None:
        try:
            os.remove(self.image_path)
        except OSError:
            pass


class TranslationCanvas(QWidget):
    """Draws translated blocks at their source-relative positions."""

    def __init__(self) -> None:
        super().__init__()
        self.blocks: List[TextBlock] = []
        self.setMinimumSize(400, 220)
        self.setAutoFillBackground(True)

    def set_blocks(self, blocks: List[TextBlock], size: QRect) -> None:
        self.blocks = blocks
        self.setMinimumSize(max(300, size.width()), max(160, size.height()))
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(250, 250, 250))
        painter.setPen(QColor(25, 25, 25))
        painter.setFont(QFont("Segoe UI", 11))
        for block in self.blocks:
            rect = QRect(block.left, block.top, max(block.width, 70), max(block.height + 8, 24))
            painter.drawText(rect, Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, block.text)


class ControlWindow(QMainWindow):
    def __init__(self, capture_frame: CaptureFrame) -> None:
        super().__init__()
        self.capture_frame = capture_frame
        self.worker: Optional[OcrTranslateWorker] = None
        self.setWindowTitle("Screen OCR Translator")
        self.setGeometry(820, 120, 560, 520)
        self._always_on_top = True
        self._build_ui()
        self._apply_flags()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_translation)
        self.timer.start(1000)

    def _build_ui(self) -> None:
        root = QWidget(self)
        layout = QVBoxLayout(root)

        controls = QGridLayout()
        self.language_box = QComboBox()
        self.language_box.addItems(LANGUAGES.keys())
        self.language_box.setCurrentText("English")
        controls.addWidget(QLabel("Target language:"), 0, 0)
        controls.addWidget(self.language_box, 0, 1)

        self.top_check = QCheckBox("Control window always on top")
        self.top_check.setChecked(True)
        self.top_check.toggled.connect(self.set_always_on_top)
        controls.addWidget(self.top_check, 1, 0, 1, 2)

        self.frame_top_check = QCheckBox("Capture frame always on top")
        self.frame_top_check.setChecked(True)
        self.frame_top_check.toggled.connect(self.capture_frame.set_always_on_top)
        controls.addWidget(self.frame_top_check, 2, 0, 1, 2)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("Frame opacity:"))
        self.opacity_spin = QDoubleSpinBox()
        self.opacity_spin.setRange(0.05, 1.0)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.setValue(0.67)
        self.opacity_spin.valueChanged.connect(self.capture_frame.set_border_opacity)
        opacity_row.addWidget(self.opacity_spin)
        controls.addLayout(opacity_row, 3, 0, 1, 2)

        controls.addWidget(QLabel("Refresh interval: 0.1–3.0 s"), 4, 0, 1, 2)
        self.interval_slider = QSlider(Qt.Horizontal)
        self.interval_slider.setRange(100, 3000)
        self.interval_slider.setSingleStep(100)
        self.interval_slider.setValue(1000)
        self.interval_slider.valueChanged.connect(self._change_interval)
        controls.addWidget(self.interval_slider, 5, 0, 1, 2)

        self.status = QLabel("Ready")
        controls.addWidget(self.status, 6, 0, 1, 2)
        layout.addLayout(controls)

        self.canvas = TranslationCanvas()
        frame = QFrame()
        frame.setFrameShape(QFrame.StyledPanel)
        frame_layout = QVBoxLayout(frame)
        frame_layout.addWidget(self.canvas)
        layout.addWidget(frame, stretch=1)

        manual = QPushButton("Translate now")
        manual.clicked.connect(self.update_translation)
        layout.addWidget(manual)
        self.setCentralWidget(root)

    def _apply_flags(self) -> None:
        flags = Qt.Window
        if self._always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        self._apply_flags()

    def _change_interval(self, value: int) -> None:
        self.timer.setInterval(value)
        self.status.setText(f"Refresh every {value / 1000:.1f} s")

    def update_translation(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        target = LANGUAGES[self.language_box.currentText()]
        image_path = self._capture_to_temp_png()
        if image_path is None:
            self.status.setText("Unable to capture screen area")
            return
        self.worker = OcrTranslateWorker(image_path, target)
        self.worker.completed.connect(self._show_translation)
        self.worker.failed.connect(self._show_error)
        self.status.setText("Recognizing and translating...")
        self.worker.start()

    def _capture_to_temp_png(self) -> Optional[str]:
        screen = QApplication.primaryScreen()
        if screen is None:
            return None
        rect = self.capture_frame.capture_rect()
        pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        handle, path = tempfile.mkstemp(prefix="screen_ocr_", suffix=".png")
        os.close(handle)
        if not pixmap.save(path, "PNG"):
            os.remove(path)
            return None
        return path

    def _show_translation(self, blocks: List[TextBlock], source_text: str) -> None:
        self.canvas.set_blocks(blocks, self.capture_frame.capture_rect())
        self.status.setText(f"Updated: {len(blocks)} text fragments")

    def _show_error(self, message: str) -> None:
        self.status.setText(message)


def main() -> int:
    app = QApplication(sys.argv)
    capture_frame = CaptureFrame()
    control_window = ControlWindow(capture_frame)
    capture_frame.show()
    control_window.show()
    if os.name != "nt":
        QMessageBox.warning(control_window, "Windows OCR required", "Built-in OCR works out of the box on Windows 10/11. This platform can run the UI but cannot perform OCR.")
    if GoogleTranslator is None:
        QMessageBox.warning(control_window, "Translation dependency missing", "Bundle dependencies from requirements.txt before running translation.")
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
