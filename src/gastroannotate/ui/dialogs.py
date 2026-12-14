"""Dialog aplikasi: proyek baru, kelas, ekspor, impor mask, dan info."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.ai import DEFAULT_API_URL, DEFAULT_MODEL_ID, AiSettings
from ..core.exporter import ExportOptions
from ..core.importer import MaskImportOptions
from ..core.project import AnnotationClass, Project


def _error_label() -> QLabel:
    label = QLabel("")
    label.setProperty("role", "danger")
    label.setWordWrap(True)
    label.setVisible(False)
    return label


def _readable_ink(color: str) -> str:
    """Teks hitam atau putih, mana yang kontrasnya lebih tinggi."""
    rgb = QColor(color)
    if not rgb.isValid():
        return "#FFFFFF"

    def channel(value: int) -> float:
        normalized = value / 255.0
        if normalized <= 0.04045:
            return normalized / 12.92
        return ((normalized + 0.055) / 1.055) ** 2.4

    luminance = (
        0.2126 * channel(rgb.red())
        + 0.7152 * channel(rgb.green())
        + 0.0722 * channel(rgb.blue())
    )
    contrast_white = 1.05 / (luminance + 0.05)
    contrast_black = (luminance + 0.05) / 0.05
    return "#FFFFFF" if contrast_white >= contrast_black else "#000000"


def _browse_row(edit: QLineEdit, on_browse) -> QWidget:
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    layout.addWidget(edit, 1)
    button = QPushButton("Pilih…")
    button.clicked.connect(on_browse)
    layout.addWidget(button)
    return container


class NewProjectDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Proyek baru")
        self.setMinimumWidth(520)
        self._folder = QLineEdit()
        self._name = QLineEdit()
        self._error = _error_label()

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Folder proyek", _browse_row(self._folder, self._pick_folder))
        form.addRow("Nama proyek", self._name)

        note = QLabel(
            "Aplikasi akan memakai gambar di folder proyek (atau di dalam folder images/) "
            "dan menyimpan anotasi di folder annotations/. Berkas project.json dibuat otomatis."
        )
        note.setProperty("role", "muted")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Buat proyek")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(self._error)
        layout.addWidget(buttons)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih folder proyek")
        if folder:
            self._folder.setText(folder)
            if not self._name.text().strip():
                self._name.setText(Path(folder).name)

    def _accept(self) -> None:
        folder = Path(self._folder.text().strip())
        if not folder.is_dir():
            self._show_error("Folder proyek belum dipilih atau tidak ditemukan.")
            return
        self.accept()

    def _show_error(self, message: str) -> None:
        self._error.setText(message)
        self._error.setVisible(True)

    @property
    def project_path(self) -> Path:
        return Path(self._folder.text().strip())

    @property
    def project_name(self) -> str:
        return self._name.text().strip() or self.project_path.name


class ClassDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, existing: AnnotationClass | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ubah kelas" if existing else "Kelas baru")
        self.setMinimumWidth(420)
        self._color = existing.color if existing else "#E0654F"

        self._name = QLineEdit(existing.name if existing else "")
        self._name.setPlaceholderText("misalnya polyp, instrumen, lumen")
        self._color_button = QPushButton("Pilih warna")
        self._color_button.clicked.connect(self._pick_color)
        self._apply_color()
        self._instance = QCheckBox("Dihitung sebagai objek terpisah (instance)")
        self._instance.setChecked(existing.instance if existing else True)
        self._error = _error_label()

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Nama kelas", self._name)
        form.addRow("Warna", self._color_button)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Simpan")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addLayout(form)
        layout.addWidget(self._instance)
        hint = QLabel(
            "Matikan pilihan instance untuk kelas yang menutupi area luas, "
            "misalnya lumen, agar tidak dihitung sebagai objek terpisah saat ekspor."
        )
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(self._error)
        layout.addWidget(buttons)

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "Pilih warna kelas")
        if color.isValid():
            self._color = color.name()
            self._apply_color()

    def _apply_color(self) -> None:
        self._color_button.setStyleSheet(
            f"background: {self._color};"
            f" color: {_readable_ink(self._color)};"
            " border: 2px solid rgba(0, 0, 0, 0.25);"
        )
        self._color_button.setToolTip(f"Warna kelas: {self._color}")

    def _accept(self) -> None:
        if not self._name.text().strip():
            self._error.setText("Nama kelas tidak boleh kosong.")
            self._error.setVisible(True)
            return
        self.accept()

    def result_class(self) -> AnnotationClass:
        return AnnotationClass(
            name=self._name.text().strip(),
            color=self._color,
            instance=self._instance.isChecked(),
        )


class ExportDialog(QDialog):
    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ekspor dataset")
        self.setMinimumWidth(560)

        self._dest = QLineEdit(str(project.root / "ekspor"))
        self._coco = QCheckBox("COCO (deteksi dan segmentasi dalam satu berkas)")
        self._coco.setChecked(True)
        self._yolo_det = QCheckBox("YOLO deteksi (kotak)")
        self._yolo_det.setChecked(True)
        self._yolo_seg = QCheckBox("YOLO segmentasi (poligon)")
        self._masks = QCheckBox("Mask PNG (semantik dan instance)")
        self._masks.setChecked(True)
        self._manifest = QCheckBox("Manifest CSV")
        self._manifest.setChecked(True)
        self._split = QComboBox()
        self._split.addItem("Tanpa pembagian", "none")
        self._split.addItem("Latih 80 / validasi 10 / uji 10", "80:10:10")
        self._error = _error_label()

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Folder tujuan", _browse_row(self._dest, self._pick_folder))
        form.addRow("Pembagian data", self._split)

        note = QLabel(
            "Hanya gambar yang sudah punya berkas anotasi yang diekspor. "
            "Ekspor YOLO menyalin gambar ke folder images/ agar strukturnya sesuai "
            "kebutuhan pelatihan, jadi pilih salah satu atau sediakan ruang disk."
        )
        note.setProperty("role", "muted")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Ekspor")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addLayout(form)
        layout.addWidget(self._coco)
        layout.addWidget(self._yolo_det)
        layout.addWidget(self._yolo_seg)
        layout.addWidget(self._masks)
        layout.addWidget(self._manifest)
        layout.addWidget(note)
        layout.addWidget(self._error)
        layout.addWidget(buttons)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih folder tujuan ekspor")
        if folder:
            self._dest.setText(folder)

    def _accept(self) -> None:
        if not self._dest.text().strip():
            self._error.setText("Folder tujuan belum diisi.")
            self._error.setVisible(True)
            return
        if not any(
            box.isChecked()
            for box in (self._coco, self._yolo_det, self._yolo_seg, self._masks, self._manifest)
        ):
            self._error.setText("Pilih minimal satu format ekspor.")
            self._error.setVisible(True)
            return
        self.accept()

    def options(self) -> ExportOptions:
        return ExportOptions(
            dest=Path(self._dest.text().strip()),
            coco=self._coco.isChecked(),
            yolo_det=self._yolo_det.isChecked(),
            yolo_seg=self._yolo_seg.isChecked(),
            masks=self._masks.isChecked(),
            manifest=self._manifest.isChecked(),
            split=str(self._split.currentData()),
        )


class MaskImportDialog(QDialog):
    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Impor mask sebagai poligon")
        self.setMinimumWidth(540)

        self._source = QLineEdit()
        self._source.setPlaceholderText("Folder berisi mask PNG dengan nama sama seperti gambar")
        self._class = QComboBox()
        for item in project.classes:
            self._class.addItem(item.name)
        self._replace = QCheckBox("Timpa objek yang sudah ada di gambar tersebut")
        self._invert = QCheckBox("Balik warna mask (objek gelap di atas latar terang)")
        self._epsilon = QDoubleSpinBox()
        self._epsilon.setRange(0.1, 20.0)
        self._epsilon.setSingleStep(0.5)
        self._epsilon.setValue(1.5)
        self._epsilon.setSuffix(" px")
        self._min_area = QDoubleSpinBox()
        self._min_area.setRange(1.0, 100000.0)
        self._min_area.setSingleStep(10.0)
        self._min_area.setValue(24.0)
        self._min_area.setSuffix(" px²")
        self._error = _error_label()

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Folder mask", _browse_row(self._source, self._pick_folder))
        form.addRow("Kelas tujuan", self._class)
        form.addRow("Toleransi penyederhanaan", self._epsilon)
        form.addRow("Luas minimum kontur", self._min_area)

        note = QLabel(
            "Mask dibaca sebagai citra biner. Setiap kontur diubah menjadi poligon, "
            "lalu bisa dikoreksi di kanvas. Nama berkas mask harus sama dengan nama gambar."
        )
        note.setProperty("role", "muted")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Impor")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addLayout(form)
        layout.addWidget(self._replace)
        layout.addWidget(self._invert)
        layout.addWidget(note)
        layout.addWidget(self._error)
        layout.addWidget(buttons)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih folder mask")
        if folder:
            self._source.setText(folder)

    def _accept(self) -> None:
        text = self._source.text().strip()
        if not text:
            self._error.setText("Folder mask belum dipilih.")
            self._error.setVisible(True)
            return
        source = Path(text)
        if not source.is_dir():
            self._error.setText("Folder mask tidak ditemukan.")
            self._error.setVisible(True)
            return
        if not self._class.currentText():
            self._error.setText("Tambahkan kelas terlebih dahulu di panel Kelas objek.")
            self._error.setVisible(True)
            return
        self.accept()

    def options(self) -> MaskImportOptions:
        return MaskImportOptions(
            source=Path(self._source.text().strip()),
            class_name=self._class.currentText(),
            replace=self._replace.isChecked(),
            min_area=float(self._min_area.value()),
            epsilon=float(self._epsilon.value()),
            invert=self._invert.isChecked(),
        )


class AiSettingsDialog(QDialog):
    """Isi API key dan model inferensi. Kunci tidak pernah ditulis ke folder proyek."""

    def __init__(self, settings: AiSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pengaturan AI Deteksi")
        self.setMinimumWidth(560)

        self._key = QLineEdit(settings.api_key)
        self._key.setEchoMode(QLineEdit.EchoMode.Password)
        self._key.setPlaceholderText("API key Roboflow")
        self._show = QCheckBox("Tampilkan kunci")
        self._show.toggled.connect(self._toggle_echo)

        self._url = QLineEdit(settings.api_url or DEFAULT_API_URL)
        self._url.setPlaceholderText(DEFAULT_API_URL)
        self._model = QLineEdit(settings.model_id or DEFAULT_MODEL_ID)
        self._model.setPlaceholderText(DEFAULT_MODEL_ID)

        self._confidence = QDoubleSpinBox()
        self._confidence.setRange(0.01, 0.99)
        self._confidence.setSingleStep(0.05)
        self._confidence.setDecimals(2)
        self._confidence.setValue(settings.confidence)
        self._confidence.setToolTip(
            "Ambang keyakinan minimum. Objek di bawah nilai ini tidak ditampilkan model."
        )

        self._overlap = QDoubleSpinBox()
        self._overlap.setRange(0.0, 0.95)
        self._overlap.setSingleStep(0.05)
        self._overlap.setDecimals(2)
        self._overlap.setValue(settings.overlap)
        self._overlap.setToolTip(
            "Batas tumpang tindih antar kotak. Nilai lebih tinggi menyimpan lebih banyak "
            "kotak yang saling menutupi."
        )

        self._error = _error_label()

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("API key", self._key)
        form.addRow("", self._show)
        form.addRow("Alamat layanan", self._url)
        form.addRow("ID model", self._model)
        form.addRow("Ambang keyakinan", self._confidence)
        form.addRow("Batas tumpang tindih", self._overlap)

        note = QLabel(
            "Kunci disimpan di setelan aplikasi pada komputer ini, bukan di dalam folder "
            "proyek dan bukan di dalam kode. Setiap deteksi mengirim gambar yang sedang "
            "dibuka ke layanan Roboflow dan memakai kuota akun Anda."
        )
        note.setProperty("role", "muted")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Simpan")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(self._error)
        layout.addWidget(buttons)

    def _toggle_echo(self, shown: bool) -> None:
        self._key.setEchoMode(
            QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password
        )

    def _accept(self) -> None:
        if not self._key.text().strip():
            self._error.setText("API key masih kosong.")
            self._error.setVisible(True)
            return
        if not self._model.text().strip():
            self._error.setText("ID model masih kosong.")
            self._error.setVisible(True)
            return
        self.accept()

    def settings(self) -> AiSettings:
        return AiSettings(
            api_key=self._key.text().strip(),
            api_url=self._url.text().strip() or DEFAULT_API_URL,
            model_id=self._model.text().strip() or DEFAULT_MODEL_ID,
            confidence=float(self._confidence.value()),
            overlap=float(self._overlap.value()),
        )


class InfoDialog(QDialog):
    def __init__(self, title: str, heading: str, body: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(560)

        heading_label = QLabel(heading)
        heading_label.setProperty("role", "headline")
        heading_label.setWordWrap(True)

        body_label = QLabel(body)
        body_label.setWordWrap(True)
        body_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Tutup")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(heading_label)
        layout.addWidget(body_label)
        layout.addStretch(1)
        layout.addWidget(buttons)
