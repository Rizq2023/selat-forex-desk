#!/usr/bin/env python3
"""Entrypoint make.fun: salin PREDICTED.json ke direktori output grader.

Grader menjalankan program dengan cwd sembarang dan repo read-only di /bot;
output writable hanya lewat env MAKEFUN_OUTPUT_DIR (fallback /output).
File disalin byte-identik dan ditulis ulang sekali lagi supaya salinan
kedua juga identik (cek grader menjalankan entrypoint dua kali).
"""
import os
import shutil
import sys


def find_bind_file():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "PREDICTED.json"),
                      "/bot/PREDICTED.json",
                      os.path.join(os.getcwd(), "PREDICTED.json")):
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError("PREDICTED.json tidak ditemukan di samping entrypoint")


def main():
    src = find_bind_file()
    with open(src, "rb") as fh:
        payload = fh.read()
    if not payload.strip():
        raise ValueError("PREDICTED.json kosong")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "PREDICTED.json")
    for _ in range(2):
        with open(dst, "wb") as fh:
            fh.write(payload)
        os.chmod(dst, 0o644)
    # verifikasi read-back: byte yang tertulis harus sama persis sumbernya
    with open(dst, "rb") as fh:
        written = fh.read()
    if written != payload:
        raise IOError("salinan PREDICTED.json tidak byte-identik dengan sumber")
    print(f"PREDICTED.json {len(payload)} byte -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
