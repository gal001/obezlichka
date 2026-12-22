#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точка входа для obezlichka.exe (Windows, PyInstaller onefile).

Создаёт рабочую папку «ОБЕЗЛИЧКА» на рабочем столе (внутри INPUT и OUTPUT),
кладёт туда exceptions.txt из сборки (если файла ещё нет) и запускает
batch_process. Python и интернет не нужны.
"""
import os
import shutil
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _resource(name):
    """Путь к файлу, вложенному в сборку (--add-data)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, name)
    return p if os.path.exists(p) else None


def _desktop():
    home = os.path.expanduser("~")
    cands = [
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "OneDrive", "Рабочий стол"),
        os.path.join(home, "Desktop"),
        os.path.join(home, "Рабочий стол"),
    ]
    for c in cands:
        if os.path.isdir(c):
            return c
    return os.path.join(home, "Desktop")


def main():
    workdir = os.path.join(_desktop(), "ОБЕЗЛИЧКА")
    in_dir = os.path.join(workdir, "INPUT")
    out_dir = os.path.join(workdir, "OUTPUT")
    os.makedirs(in_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    ex_p = os.path.join(workdir, "exceptions.txt")
    if not os.path.exists(ex_p):
        src = _resource("exceptions.txt")
        if src:
            shutil.copyfile(src, ex_p)
    os.chdir(workdir)
    print("Обезличка: рабочая папка", workdir)
    print("Входные файлы:", in_dir)
    print("Результат:", out_dir)
    print()
    import anonymize
    anonymize.batch_process(in_dir, out_dir)
    print()
    input("Нажмите Enter, чтобы закрыть окно...")


if __name__ == "__main__":
    main()
