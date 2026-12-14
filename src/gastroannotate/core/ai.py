"""Deteksi otomatis lewat layanan inferensi Roboflow.

Modul ini hanya berisi logika: memanggil API, membaca balasannya, dan
mengubahnya menjadi objek anotasi. Tidak ada API key di dalam kode. Kuncinya
dibaca dari setelan aplikasi milik pengguna, sehingga berkas ini aman dibagikan
dan tidak membocorkan kuota siapa pun.

Balasan Roboflow bisa berisi kotak saja atau poligon sekaligus, tergantung
model yang dipanggil. Bentuk objek mengikuti apa yang dikirim model: ada
``points`` berarti poligon, hanya ada ``x``/``y``/``width``/``height`` berarti
kotak.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .annotation import KIND_POLYGON, KIND_RECT, Shape

DEFAULT_API_URL = "https://serverless.roboflow.com"
DEFAULT_MODEL_ID = "kvasir-seg-d0wwf/1"

#: Batas waktu permintaan ke layanan inferensi, dalam detik.
REQUEST_TIMEOUT = 60.0


class AiError(Exception):
    """Pemanggilan layanan inferensi gagal, dengan pesan yang bisa dibaca."""


@dataclass
class AiSettings:
    api_key: str = ""
    api_url: str = DEFAULT_API_URL
    model_id: str = DEFAULT_MODEL_ID
    confidence: float = 0.4
    overlap: float = 0.3

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip()) and bool(self.model_id.strip())


@dataclass
class Prediction:
    """Satu objek hasil model, sudah dalam koordinat piksel gambar asli."""

    label: str
    kind: str
    points: list[list[float]]
    confidence: float


@dataclass
class AiResult:
    predictions: list[Prediction] = field(default_factory=list)
    image_width: int = 0
    image_height: int = 0
    raw_count: int = 0
    skipped: int = 0
    notes: list[str] = field(default_factory=list)


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_predictions(
    payload: dict[str, Any], image_width: int, image_height: int
) -> AiResult:
    """Ubah balasan Roboflow menjadi daftar Prediction.

    Koordinat dikembalikan model dalam piksel gambar yang dikirim, jadi tidak
    perlu dikalikan lebar atau tinggi. Objek di luar batas gambar dipotong.
    """
    result = AiResult(image_width=image_width, image_height=image_height)
    items = payload.get("predictions")
    if not isinstance(items, list):
        result.notes.append("Balasan layanan tidak berisi daftar predictions.")
        return result
    result.raw_count = len(items)

    for item in items:
        if not isinstance(item, dict):
            result.skipped += 1
            continue
        label = str(item.get("class") or item.get("class_name") or "").strip()
        if not label:
            result.skipped += 1
            continue
        confidence = _as_float(item.get("confidence"))

        points = _polygon_points(item)
        if points is not None:
            shape = Shape(label=label, kind=KIND_POLYGON, points=points)
            if len(points) < 3 or shape.area() <= 0:
                result.skipped += 1
                continue
            shape.clamp(image_width, image_height)
            result.predictions.append(
                Prediction(label=label, kind=KIND_POLYGON, points=shape.points, confidence=confidence)
            )
            continue

        box = _box_points(item)
        if box is not None:
            shape = Shape(label=label, kind=KIND_RECT, points=box)
            if shape.area() <= 0:
                result.skipped += 1
                continue
            shape.clamp(image_width, image_height)
            result.predictions.append(
                Prediction(label=label, kind=KIND_RECT, points=shape.points, confidence=confidence)
            )
            continue

        result.skipped += 1

    result.predictions.sort(key=lambda item: item.confidence, reverse=True)
    return result


def _polygon_points(item: dict[str, Any]) -> list[list[float]] | None:
    """Titik poligon dari kunci ``points``, atau None bila tidak ada."""
    raw = item.get("points")
    if not isinstance(raw, list) or len(raw) < 3:
        return None
    points: list[list[float]] = []
    for entry in raw:
        if isinstance(entry, dict):
            points.append([_as_float(entry.get("x")), _as_float(entry.get("y"))])
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            points.append([_as_float(entry[0]), _as_float(entry[1])])
        else:
            return None
    return points


def _box_points(item: dict[str, Any]) -> list[list[float]] | None:
    """Dua sudut berlawanan dari kotak ``x``, ``y``, ``width``, ``height``."""
    keys = ("x", "y", "width", "height")
    if not all(key in item for key in keys):
        return None
    x = _as_float(item.get("x"))
    y = _as_float(item.get("y"))
    width = _as_float(item.get("width"))
    height = _as_float(item.get("height"))
    # Roboflow mengirim titik tengah, bukan sudut kiri atas.
    half_w = width / 2.0
    half_h = height / 2.0
    return [[x - half_w, y - half_h], [x + half_w, y + half_h]]


def infer_image(
    image_path: Path,
    settings: AiSettings,
    opener: Any = None,
) -> AiResult:
    """Kirim satu gambar ke layanan inferensi dan kembalikan objeknya.

    ``opener`` dipakai pengujian untuk mengganti fungsi pembuka URL, sehingga
    tes tidak perlu jaringan.
    """
    if not settings.configured:
        raise AiError(
            "API key atau model belum diisi. Buka Alat, Pengaturan AI untuk mengisinya."
        )
    if not image_path.is_file():
        raise AiError(f"Berkas gambar tidak ditemukan: {image_path.name}")

    size = _image_size(image_path)
    if size is None:
        raise AiError(f"Ukuran gambar {image_path.name} tidak terbaca.")
    width, height = size

    payload = _post_image(image_path, settings, opener=opener)
    result = parse_predictions(payload, width, height)
    return result


def _image_size(path: Path) -> tuple[int, int] | None:
    from PySide6.QtGui import QImageReader

    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid() and size.width() > 0 and size.height() > 0:
        return int(size.width()), int(size.height())
    image = reader.read()
    if image.isNull():
        return None
    return int(image.width()), int(image.height())


def _endpoint(settings: AiSettings) -> str:
    base = settings.api_url.strip().rstrip("/") or DEFAULT_API_URL
    model = settings.model_id.strip().strip("/")
    return f"{base}/{model}"


def _endpoint_with_key(settings: AiSettings) -> str:
    """Alamat dengan kunci di query, dipakai bila header ditolak layanan."""
    key = urllib.parse.quote(settings.api_key.strip(), safe="")
    return f"{_endpoint(settings)}?api_key={key}"


def _build_request(url: str, body: bytes, boundary: str, settings: AiSettings) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
            "API-Key": settings.api_key.strip(),
            "Authorization": f"Bearer {settings.api_key.strip()}",
            "User-Agent": "GastroAnnotate",
        },
    )


def _post_image(image_path: Path, settings: AiSettings, opener: Any = None) -> dict[str, Any]:
    """Kirim gambar sebagai multipart/form-data tanpa pustaka tambahan.

    Cara pengiriman kunci berbeda antar server Roboflow: sebagian menerima
    header ``API-Key``, sebagian hanya menerima header ``Authorization`` atau
    parameter query ``api_key``. Kunci dicoba lewat header lebih dulu, lalu
    diulang lewat query bila layanan menjawab 401. Kunci tidak pernah
    ditulis ke berkas mana pun.
    """
    boundary = "----GastroAnnotateBoundary7d3f"
    suffix = image_path.suffix.lower().lstrip(".") or "png"
    mime = "image/jpeg" if suffix in {"jpg", "jpeg"} else f"image/{suffix}"

    fields = {
        "confidence": f"{settings.confidence:.2f}",
        "overlap": f"{settings.overlap:.2f}",
    }
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{image_path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(image_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    open_url = opener or urllib.request.urlopen
    last_error: AiError | None = None
    for url in (_endpoint(settings), _endpoint_with_key(settings)):
        request = _build_request(url, body, boundary, settings)
        try:
            with open_url(request, timeout=REQUEST_TIMEOUT) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = _http_detail(exc)
            last_error = AiError(f"Layanan menolak permintaan ({exc.code}). {detail}")
            if exc.code == 401:
                continue
            raise last_error from exc
        except urllib.error.URLError as exc:
            raise AiError(f"Tidak bisa menghubungi layanan inferensi. {exc.reason}") from exc
        except TimeoutError as exc:
            raise AiError("Permintaan melebihi batas waktu. Periksa koneksi lalu coba lagi.") from exc

        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AiError("Balasan layanan bukan JSON yang bisa dibaca.") from exc

    raise last_error or AiError("Layanan inferensi tidak merespons.")


def _http_detail(exc: urllib.error.HTTPError) -> str:
    try:
        text = exc.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - pesan tambahan bersifat opsional
        return ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text.strip()[:300]
    for key in ("message", "error", "detail"):
        value = data.get(key) if isinstance(data, dict) else None
        if value:
            return str(value)[:300]
    return text.strip()[:300]


def match_class(label: str, class_names: list[str]) -> str:
    """Cocokkan label model dengan kelas proyek, tanpa peduli huruf besar kecil.

    Model Roboflow kadang mengirim nama kelas (``polyp``), kadang hanya nomor
    indeks kelas (``"0"``). Nomor indeks dianggap mewakili kelas proyek pertama,
    karena model satu kelas selalu memakai indeks 0. Label yang tidak dikenali
    dikembalikan apa adanya supaya tidak ada objek yang hilang diam-diam.
    """
    if not class_names:
        return label
    target = label.strip().lower()
    if target.isdigit():
        index = int(target)
        if 0 <= index < len(class_names):
            return class_names[index]
    for name in class_names:
        if name.strip().lower() == target:
            return name
    for name in class_names:
        if target in name.strip().lower() or name.strip().lower() in target:
            return name
    return label
