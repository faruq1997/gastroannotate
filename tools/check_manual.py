"""Pemeriksaan berkas docs/manual.html: tautan, gambar, dan karakter terlarang."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    path = ROOT / "docs" / "manual.html"
    if not path.is_file():
        print("manual.html tidak ditemukan")
        return 1
    html = path.read_text(encoding="utf-8")

    problems: list[str] = []
    if "\u2014" in html or "\u2013" in html:
        problems.append("ada em dash atau en dash")
    if 'lang="id"' not in html:
        problems.append('atribut lang="id" tidak ada')
    if "<title>" not in html:
        problems.append("judul halaman tidak ada")

    ids = set(re.findall(r'id="([^"]+)"', html))
    links = set(re.findall(r'href="#([^"]+)"', html))
    for missing in sorted(links - ids):
        problems.append(f"tautan tanpa sasaran: #{missing}")
    for orphan in sorted(ids - links):
        problems.append(f"bagian tanpa tautan daftar isi: #{orphan}")

    images = re.findall(r'<img src="([^"]+)"', html)
    if not images:
        problems.append("tidak ada gambar")
    for source in images:
        target = (path.parent / source).resolve()
        if not target.is_file():
            problems.append(f"gambar hilang: {source}")
        if not re.search(r'alt="[^"]{15,}"', html):
            problems.append("gambar tanpa teks alternatif yang memadai")

    print(f"ukuran berkas      : {len(html)} karakter")
    print(f"bagian h2          : {html.count('<h2')}")
    print(f"subbagian h3       : {html.count('<h3')}")
    print(f"tautan daftar isi  : {len(links)}")
    print(f"gambar             : {len(images)}")
    print(f"tabel              : {html.count('<table')}")
    if problems:
        print("\nMASALAH:")
        for item in problems:
            print(" -", item)
        return 1
    print("\nmanual.html lolos pemeriksaan")
    return 0


if __name__ == "__main__":
    sys.exit(main())
