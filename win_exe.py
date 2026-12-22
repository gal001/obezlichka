#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точка входа для obezlichka.exe (Windows, PyInstaller onefile).

Создаёт рабочую папку «ОБЕЗЛИЧКА» на рабочем столе (внутри INPUT и OUTPUT),
кладёт туда exceptions.txt из сборки (если файла ещё нет) и показывает меню
с краткой схемой работы.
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


def _open_folder(path):
    try:
        os.startfile(path)  # Windows
    except Exception as e:
        print("Не удалось открыть папку:", path, "|", e)


def _show_readme():
    src = _resource("README-SHORT.txt")
    if src:
        with open(src, encoding="utf-8") as f:
            print()
            print(f.read())
    else:
        print("Краткая инструкция не найдена в сборке.")


def _menu(workdir):
    print()
    print("=" * 62)
    print("  ОБЕЗЛИЧКА — обезличивание документов")
    print("=" * 62)
    print("  Папка:  %s" % workdir)
    print()
    print("  СХЕМА РАБОТЫ:  INPUT  →  obezlichka.exe  →  OUTPUT")
    print("  1. Положите документы в INPUT (.docx, .doc, .txt, .pdf).")
    print("  2. Выберите пункт 1 в меню.")
    print("  3. Готовые файлы появятся в OUTPUT.")
    print()
    print("  1 — Обработать документы из INPUT")
    print("  2 — Открыть папку INPUT")
    print("  3 — Открыть папку OUTPUT")
    print("  4 — Показать краткую инструкцию (README)")
    print("  0 — Выход")
    print("-" * 62)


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

    while True:
        _menu(workdir)
        try:
            choice = input("Ваш выбор: ").strip()
        except EOFError:
            break
        if choice == "1":
            import anonymize
            print()
            anonymize.batch_process(in_dir, out_dir)
            print()
            try:
                input("Нажмите Enter...")
            except EOFError:
                break
        elif choice == "2":
            _open_folder(in_dir)
        elif choice == "3":
            _open_folder(out_dir)
        elif choice == "4":
            _show_readme()
            print()
            try:
                input("Нажмите Enter...")
            except EOFError:
                break
        elif choice == "0":
            break
        else:
            print("Нет такого пункта. Введите 0, 1, 2, 3 или 4.")


if __name__ == "__main__":
    main()
