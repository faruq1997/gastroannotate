# GastroAnnotate

[![Lisensi: GPL v3](https://img.shields.io/badge/lisensi-GPLv3-0e6e5c)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0e6e5c)](pyproject.toml)
[![PySide6](https://img.shields.io/badge/antarmuka-PySide6-0e6e5c)](https://doc.qt.io/qtforpython-6/)
[![Tes](https://img.shields.io/badge/tes-77%20lulus-0e6e5c)](tests)
[![Versi 0.1.0](https://img.shields.io/badge/versi-0.1.0-0e6e5c)](docs/manual.html)

Aplikasi desktop untuk melabeli citra endoskopi gastrointestinal: kotak untuk deteksi, poligon untuk segmentasi instance. Deteksi AI bisa dijalankan per gambar sebagai titik awal, hasilnya tetap dikoreksi manual. Bagian dari **Solid Innovation Project**.

![Tampilan tema gelap](dokumentasi/jendela-gelap.png)

Tampilan di atas memakai dataset uji sintetis, bukan citra klinis. [Versi tema terang](dokumentasi/jendela-terang.png).

## Cara memasang

### Paket siap pakai (disarankan)

Unduh dari halaman [Rilis](https://github.com/faruq1997/gastroannotate/releases). Python tidak perlu dipasang, semua pustaka sudah ikut di dalam paket.

| Sistem | Berkas | Cara pakai |
| --- | --- | --- |
| Windows 10/11 | `GastroAnnotate.exe` | Satu berkas, tinggal unduh dan klik dua kali. Tidak perlu diekstrak. Pembukaan pertama butuh beberapa detik karena isinya dibongkar ke folder sementara. |
| Windows 10/11 | `GastroAnnotate-windows.zip` | Ekstrak ke folder tetap, misalnya `D:\Aplikasi\GastroAnnotate`, lalu jalankan `GastroAnnotate.exe` di dalamnya. Lebih cepat dibuka, dan jangan dijalankan langsung dari dalam zip. |
| macOS 11+ | `GastroAnnotate-macos.dmg` | Buka dmg, seret aplikasi ke folder Applications. Pada pembukaan pertama, klik kanan lalu **Open**, karena bundelnya hanya ditandatangani ad-hoc. |

Folder proyek bisa langsung dibuka sebagai argumen:

```powershell
GastroAnnotate.exe "D:\Data\Kvasir-SEG"
```

### Dari kode sumber

Butuh Python 3.10 atau lebih baru. Langkah lengkapnya ada di [Menjalankan dari sumber](#menjalankan-dari-sumber).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m gastroannotate
```

### Membangun paket sendiri

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

```bash
bash packaging/build_macos.sh
```

Perintah Windows menghasilkan dua bentuk sekaligus: arsip folder portabel dan EXE satu berkas. PyInstaller tidak bisa membuat paket lintas sistem: build Windows dijalankan di Windows, build macOS di macOS. Lihat [Membangun paket portabel](#membangun-paket-portabel).

## Dokumentasi

- **Buku manual lengkap** dalam bahasa Indonesia: [docs/manual.html](docs/manual.html). Bisa dibuka di peramban, dicetak, atau dibuka dari aplikasi lewat menu **Bantuan, Buku manual** (`F1`).
- [Panduan singkat dan pintasan](#pintasan) di README ini untuk hal yang paling sering dipakai.
- Lisensi: GNU General Public License v3. Lihat [LICENSE](LICENSE).

## Status

Versi 0.1.0, fokus pada gambar diam (JPG, PNG, BMP, TIFF, WEBP). Yang sudah bekerja: membuat dan mengubah objek, menyimpan otomatis, ekspor COCO, YOLO, dan mask PNG, impor mask menjadi poligon, deteksi AI per gambar lewat Roboflow, serta dua tema tampilan.

Yang belum ada dan sengaja ditunda:

- Video endoskopi dan navigasi per sekuens
- Deteksi AI untuk seluruh proyek sekaligus, dan pelabelan otomatis tanpa koreksi
- Kolaborasi banyak anotator dan perbandingan antar-anotator
- Pemrosesan batch di luar impor mask

## Kebutuhan

- Python 3.10 atau lebih baru untuk menjalankan dari sumber
- Windows 10/11 atau macOS 11 atau lebih baru untuk versi paket
- Untuk pelatihan model di luar aplikasi: format ekspor sudah cocok dengan Ultralytics dan pycocotools

## Menjalankan dari sumber

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m gastroannotate
```

macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m gastroannotate
```

Folder proyek bisa langsung dibuka lewat argumen:

```bash
.venv/bin/python -m gastroannotate "/jalur/ke/proyek"
```

## Struktur proyek

```
proyek/
  project.json
  images/            gambar asli, tidak pernah diubah aplikasi
  annotations/       satu berkas JSON per gambar
```

`project.json` boleh disunting manual. Kunci yang tidak dikenal dipertahankan saat aplikasi menyimpan ulang.

| Kunci | Isi |
|---|---|
| `nama_proyek` | Nama yang muncul di judul jendela |
| `folder_gambar` | `images`, atau `.` bila gambar berada langsung di akar proyek |
| `folder_anotasi` | Biasanya `annotations` |
| `kelas` | Daftar kelas: `nama`, `warna`, `instance` |
| `versi_format` | Versi format berkas proyek |

## Format anotasi

Setiap gambar punya satu berkas JSON dengan struktur yang sama seperti LabelMe, ditambah satu kunci milik aplikasi. Artinya berkasnya masih bisa dibuka di LabelMe, dan anotasi LabelMe yang lama bisa dibaca.

```json
{
  "version": "5.2.1",
  "shapes": [
    {
      "label": "polyp",
      "points": [[120.0, 88.0], [260.0, 90.0], [250.0, 210.0]],
      "shape_type": "polygon",
      "group_id": null,
      "flags": {}
    }
  ],
  "imagePath": "frame_001.png",
  "imageHeight": 540,
  "imageWidth": 720,
  "gastroannotate": { "format": 1, "app": "GastroAnnotate" }
}
```

Koordinat selalu dalam piksel gambar asli, tidak ternormalisasi. Kotak disimpan sebagai dua sudut berlawanan dengan `shape_type: "rectangle"`.

## Alur kerja

1. **Proyek baru**, pilih folder yang berisi gambar, atau **Buka proyek** untuk folder yang sudah punya `project.json`.
2. Pilih kelas di panel kanan, atau tekan `1` sampai `9`.
3. Tekan `R` lalu tarik untuk kotak, atau `P` lalu klik titik demi titik untuk poligon.
4. Anotasi tersimpan otomatis 0,7 detik setelah perubahan terakhir. `Ctrl+S` menyimpan segera.
5. **Ekspor dataset** (`Ctrl+E`) menulis semua format yang dibutuhkan pelatihan.

## Pintasan

| Tombol | Fungsi |
|---|---|
| `V` / `R` / `P` | Alat pilih, kotak, poligon |
| `1` sampai `9` | Pindah kelas aktif |
| `A` / `D` | Gambar sebelumnya / berikutnya |
| `Delete` | Hapus objek terpilih |
| `Ctrl+Shift+Delete` | Hapus semua objek di gambar ini |
| `Ctrl+Shift+A` | Deteksi objek pada gambar ini dengan AI |
| `Ctrl+Z` / `Ctrl+Shift+Z` | Urungkan / ulangi |
| `Ctrl+S` | Simpan sekarang |
| Roda mouse | Zoom di posisi kursor |
| `Space` atau tombol tengah | Geser kanvas |
| `F` / `Ctrl+0` | Sesuaikan layar / ukuran asli |
| `Esc` | Batalkan gambar yang sedang dibuat |

## Ekspor

Semua hasil masuk ke folder tujuan sesuai pilihan di dialog ekspor.

| Format | Lokasi | Isi |
|---|---|---|
| COCO | `coco/annotations.json` | Kotak dan poligon segmentasi, satu berkas |
| YOLO deteksi | `yolo_deteksi/` | `images/`, `labels/` berisi lima kolom, `data.yaml` |
| YOLO segmentasi | `yolo_segmentasi/` | `images/`, `labels/` berisi koordinat poligon, `data.yaml` |
| Mask PNG | `mask_semantik/`, `mask_instance/` | Indeks kelas dan ID objek per piksel |
| Manifest | `manifest.csv` | Jumlah objek per gambar dan per kelas |
| Pembagian data | `pembagian/train.txt` dan seterusnya | Daftar nama berkas per bagian |

Catatan penting:

- Hanya gambar yang sudah punya berkas anotasi yang diekspor. Gambar tanpa berkas anotasi berarti belum diperiksa, bukan berarti tidak ada objek.
- Ekspor YOLO menyalin gambar ke folder `images/` supaya strukturnya sesuai kebutuhan Ultralytics. Bila memilih deteksi dan segmentasi sekaligus, gambar tersalin dua kali.
- Berkas `data.yaml` memakai `path: .`, jadi folder hasil ekspor bisa dipindahkan tanpa menyunting YAML. Bila tidak ada pembagian validasi, `val` memakai `train` dan hal itu ditulis sebagai komentar di berkasnya.
- Pembagian data memisahkan gambar yang berisi objek dan yang kosong, lalu mengacaknya dengan benih tetap.

## Impor mask menjadi poligon

Mask biner yang sudah ada (misalnya dari Kvasir-SEG) bisa langsung diubah menjadi poligon yang tinggal dikoreksi:

1. **Berkas, Impor mask sebagai poligon** (`Ctrl+I`).
2. Pilih folder mask. Nama berkas mask harus sama dengan nama gambar.
3. Pilih kelas tujuan, atur toleransi penyederhanaan dan luas minimum kontur.

Kontur diambil dengan `findContours`, disederhanakan dengan `approxPolyDP`, lalu disimpan sebagai poligon. Nyalakan **Balik warna mask** bila objek berwarna gelap di atas latar terang.

## Deteksi AI per gambar

Deteksi AI memanggil model Roboflow untuk gambar yang sedang dibuka, lalu menambahkan hasilnya sebagai objek yang tinggal dikoreksi. Ini bukan pengganti anotasi manual, hanya mempercepat langkah pertama.

![Hasil deteksi AI](dokumentasi/ai-deteksi.png)

Data pada tangkapan layar di atas sintetis, bukan citra klinis.

### Mengisi API key

API key disimpan di setelan aplikasi pada komputer Anda, bukan di dalam kode dan bukan di dalam folder proyek. Berkas proyek yang Anda bagikan tidak pernah memuat kunci Anda.

1. Buka **Alat, Pengaturan AI**.
2. Tempel API key Roboflow.
3. Periksa alamat layanan dan ID model. Bawaannya `https://serverless.roboflow.com` dan `kvasir-seg-d0wwf/1`.
4. Atur ambang keyakinan (bawaan 0,40) dan batas tumpang tindih (bawaan 0,30).

Setelan disimpan lewat QSettings dalam berkas INI di folder konfigurasi pengguna, sama seperti tema aplikasi. Tidak ada kunci yang ditulis ke repo.

### Menjalankan deteksi

1. Buka gambar yang ingin dideteksi.
2. Tekan `Ctrl+Shift+A`, atau pilih **Alat, Deteksi polip dengan AI**.
3. Periksa ringkasan yang muncul, lalu koreksi objek hasilnya di kanvas.

Seluruh hasil satu kali deteksi masuk sebagai satu langkah riwayat, jadi satu kali `Ctrl+Z` membatalkan semuanya sekaligus.

### Bentuk objek mengikuti model

| Balasan model | Disimpan sebagai |
|---|---|
| Ada titik tepi objek (`points`) | Poligon |
| Hanya kotak (`x`, `y`, `width`, `height`) | Kotak |

Model bawaan `kvasir-seg-d0wwf/1` dilatih sebagai pendeteksi objek (YOLOv8n), walaupun namanya memuat kata seg. Model itu mengembalikan kotak, bukan tepi polip, dan label kelasnya berupa nomor `0` yang dipetakan aplikasi ke kelas proyek pertama. Untuk poligon, ganti ID model di pengaturan dengan model segmentasi.

Deteksi AI butuh koneksi internet dan memakai kuota akun Roboflow Anda. Fitur lain berjalan tanpa jaringan.

## Membangun paket portabel

PyInstaller tidak bisa membuat paket lintas sistem. Build Windows harus dijalankan di Windows, build macOS di macOS. Hasilnya folder mandiri yang tidak butuh Python terpasang.

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

Satu perintah itu menghasilkan dua bentuk:

| Hasil | Bentuk | Kapan dipakai |
|---|---|---|
| `dist\GastroAnnotate-windows.zip` (72 MB) | Folder portabel berisi `GastroAnnotate.exe` dan pustaka pendamping (folder 193 MB) | Dibagikan lewat zip. Paling cepat dibuka karena berkasnya sudah ada di disk. |
| `dist\GastroAnnotate.exe` (72 MB) | Satu berkas mandiri | Dibagikan sebagai satu berkas. Praktis, tetapi setiap kali dijalankan isinya dibongkar ke folder sementara, jadi pembukaan pertama lebih lambat beberapa detik. |

Keduanya memakai daftar modul yang sama. Berkas yang tidak dipakai (videoio OpenCV, QtQuick, QtQml, QtPdf, opengl32sw, terjemahan Qt) dibuang lewat daftar di berkas spec. Buku manual ikut disalin ke dalam paket, sehingga menu Bantuan tetap bekerja tanpa koneksi. [Tampilan aplikasi hasil build](dokumentasi/aplikasi-portable.png).

Untuk membuat EXE satu berkas saja tanpa menunggu build folder:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows_onefile.ps1
```

Versi satu berkas memakai `packaging/gastroannotate_onefile.spec`, versi folder memakai `packaging/gastroannotate.spec`. Daftar modul yang dibuang sengaja dibuat sama di keduanya.

Setelah build, periksa dulu isi paketnya sebelum dibagikan:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\periksa_paket.ps1
```

Pemeriksa itu membaca langsung isi arsip PyInstaller dan memastikan Qt, numpy, cv2, dan buku manual benar-benar ikut, bukan hanya melihat ukuran berkas. Pemeriksaan yang sama dijalankan otomatis di GitHub Actions sebelum paket diunggah. Alasannya nyata: rilis v0.1.0 pernah terbit dengan EXE 8,4 MB yang tidak memuat Qt sama sekali, sehingga tidak bisa dibuka. Penyebabnya daftar modul wajib yang kosong di berkas spec. Sekarang daftar itu diisi lewat `gastroannotate.brand.import_roots()` dan dijaga oleh `tests/test_packaging.py`.

macOS:

```bash
bash packaging/build_macos.sh
```

Hasil: `dist/GastroAnnotate.app` dan `dist/GastroAnnotate-macos.dmg`, ditandatangani ad-hoc. Untuk dibagikan ke mesin lain tanpa peringatan Gatekeeper, gunakan sertifikat Apple dan notarization.

Untuk dua sistem sekaligus, jalankan kedua perintah di GitHub Actions dengan matriks `windows-latest` dan `macos-latest`. Berkas [.github/workflows/build.yml](.github/workflows/build.yml) sudah menyiapkan itu: tes dijalankan di kedua sistem, lalu paket dibangun. Dorong tag berawalan `v` untuk membuat rilis beserta ketiga berkas paket:

```bash
git tag v0.1.0
git push origin v0.1.0
```

## Pengujian

```bash
.venv/bin/python -m pytest -q
```

Pratinjau antarmuka dengan dataset sintetis, menghasilkan tangkapan layar di `build/pratinjau/`. Perintah ini butuh sesi grafis dan tidak berjalan di mode offscreen.

```bash
.venv/bin/python tools/preview_ui.py
```

## Struktur kode

```
src/gastroannotate/
  app.py                 titik masuk aplikasi
  brand.py               nama dan versi
  core/
    annotation.py        model objek, baca dan tulis JSON
    project.py           folder proyek, kelas, statistik
    history.py           urungkan dan ulangi
    maskio.py            rasterisasi objek menjadi mask
    exporter.py          COCO, YOLO, mask PNG, manifest
    importer.py          mask ke poligon, JSON LabelMe
    ai.py                panggilan inferensi Roboflow, tanpa API key di kode
  ui/
    mainwindow.py        jendela utama dan alur kerja
    canvas.py            kanvas, zoom, geser, draft bentuk
    items.py             item objek dan titik sudut
    tools.py             alat pilih, kotak, poligon
    panels.py            panel gambar, kelas, objek
    dialogs.py           dialog proyek, kelas, ekspor, impor, setelan AI
    theme.py             dua palet warna dan stylesheet
tests/                   pengujian data, ekspor, impor, AI, dan antarmuka
packaging/               spec PyInstaller dan skrip build
docs/manual.html         buku manual lengkap dalam bahasa Indonesia
tools/preview_ui.py      pratinjau antarmuka
tools/preview_ai.py      pratinjau hasil deteksi AI
tools/check_manual.py    pemeriksaan tautan dan gambar manual
.github/workflows/       tes dan build otomatis di Windows dan macOS
```

## Catatan desain

Setiap keputusan visual harus bisa dijelaskan dalam satu baris. Tema gelap menjadi bawaan karena mata memeriksa tepi objek lebih lama di latar gelap, dan tema terang tersedia untuk ruangan terang. Aksen teal dipakai karena citra endoskopi didominasi merah dan merah muda, sehingga teal tetap terbaca di atas jaringan. Aksen hanya muncul pada alat aktif, aksi utama, dan fokus keyboard. Tidak ada animasi dekoratif, gradien, atau bayangan, karena semuanya bersaing dengan bentuk objek yang sedang dinilai.

Tema dan ukuran jendela disimpan lewat QSettings dalam berkas INI di folder konfigurasi pengguna. Folder proyek tetap mandiri: tidak ada data aplikasi yang ditulis ke dalamnya selain `project.json` dan anotasi. API key Roboflow juga disimpan di sana, bukan di kode, sehingga repo ini aman dibagikan dan tidak memuat kuota siapa pun.

Panggilan inferensi memakai `urllib` bawaan Python, tanpa pustaka tambahan. Cara pengiriman kunci berbeda antar server Roboflow: sebagian menerima header `API-Key`, sebagian hanya menerima header `Authorization` atau parameter query `api_key`. Kunci dicoba lewat header lebih dulu, lalu diulang lewat query bila layanan menjawab 401, dan pesan galatnya diterjemahkan menjadi kalimat yang bisa ditindaklanjuti.

## Pemeriksaan tambahan

```bash
.venv/bin/python tools/check_manual.py
```

Memeriksa `docs/manual.html`: semua tautan daftar isi menunjuk ke bagian yang ada, semua gambar benar-benar tersedia, tidak ada em dash, dan atribut bahasa terpasang.

---

Bagian dari **Solid Innovation Project**.
