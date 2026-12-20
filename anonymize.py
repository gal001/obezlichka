import difflib
import os
import re
import shutil
import textwrap
import subprocess
import tempfile

import docx
from pypdf import PdfReader

from rules import load_exceptions, DocumentAnonymizer, get_nlp, nlp_error


def _replace_range(runs, spans, i1, i2, ins):
    """Заменяет old[i1:i2] на ins в нужных runs, остальные не трогает."""
    if i1 == i2:
        k = next((k for k, (a, b) in enumerate(spans) if a < i1 <= b), None)
        if k is None:
            k = next((k for k, (a, b) in enumerate(spans) if a >= i1), len(runs) - 1)
        t = runs[k].text or ""
        off = max(0, min(len(t), i1 - spans[k][0]))
        runs[k].text = t[:off] + ins + t[off:]
        return
    touching = [k for k, (a, b) in enumerate(spans) if b > i1 and a < i2]
    if not touching:
        touching = [next((k for k, (a, b) in enumerate(spans) if a >= i1), len(runs) - 1)]
    f, l = touching[0], touching[-1]
    a0, a1 = spans[f][0], spans[l][0]
    prefix = (runs[f].text or "")[:i1 - a0]
    suffix = (runs[l].text or "")[i2 - a1:]
    runs[f].text = prefix + ins + suffix
    for k in range(f + 1, l + 1):
        runs[k].text = ""


def _set_paragraph_text(p, new_text):
    """Меняет текст абзаца, сохраняя формат (размер шрифта, жирность и т.п.).

    p.text = ... стирает все runs и их формат — поэтому правим только изменившиеся куски
    (по difflib) и кладём их в затронутые runs."""
    old = p.text
    if old == new_text:
        return
    runs = p.runs
    total = sum(len(r.text or "") for r in runs)
    if not runs or total != len(old):
        p.text = new_text  # сложный случай (поля/гиперссылки) — как раньше
        return
    if len(runs) == 1:
        runs[0].text = new_text
        return
    sm = difflib.SequenceMatcher(None, old, new_text, autojunk=False)
    for tag, i1, i2, j1, j2 in reversed(sm.get_opcodes()):
        if tag == "equal":
            continue
        pos, spans = 0, []
        for r in runs:
            t = r.text or ""
            spans.append((pos, pos + len(t)))
            pos += len(t)
        _replace_range(runs, spans, i1, i2, new_text[j1:j2])


def _clean_paragraphs(paras, anon):
    """Чистит список абзацев как один текст (соседние абзацы видят переносы друг друга),
    затем раскладывает результат обратно по абзацам по карте difflib."""
    ps = [p for p in paras if p.text and p.text.strip()]
    if not ps:
        return
    old_lines = [p.text for p in ps]
    old = "\n".join(old_lines)
    new = anon.clean_text(old)
    if new == old:
        return
    new_lines = new.split("\n")
    # Посрочное сравнение (быстро на длинных документах); внутри изменённого блока
    # абзацы сопоставляются точно (малый блок) или по похожести строк (крупный).
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    result = list(old_lines)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        chunk = new_lines[j1:j2]
        n_old = i2 - i1
        if len(chunk) == n_old:
            for k in range(n_old):
                result[i1 + k] = chunk[k]
            continue
        if not chunk:
            for k in range(i1, i2):
                result[k] = ""
            continue
        old_block = "\n".join(old_lines[i1:i2])
        new_block = "\n".join(chunk)
        if len(old_block) + len(new_block) <= 8000:
            # точное сопоставление по символам внутри небольшого изменённого блока
            ops = difflib.SequenceMatcher(None, old_block, new_block, autojunk=False).get_opcodes()

            def mpos(x, is_end):
                for tag2, a1, a2, b1, b2 in ops:
                    if tag2 == "equal" and a1 <= x <= a2:
                        return b1 + (x - a1)
                for tag2, a1, a2, b1, b2 in ops:
                    if tag2 != "equal" and a1 <= x <= a2:
                        return b2 if is_end else b1
                return len(new_block)

            pos_b = 0
            prev_ne = 0
            for k in range(i1, i2):
                s, e = pos_b, pos_b + len(old_lines[k])
                pos_b = e + 1
                ns = max(mpos(s, False), prev_ne)
                ne = max(mpos(e, True), ns)
                prev_ne = ne
                result[k] = new_block[ns:ne]
            continue
        # крупный блок — эвристика по похожести строк
        used = set()
        assigned = []
        last_j = -1
        for k in range(i1, i2):
            ol = old_lines[k]
            best_r, best_j = 0.0, None
            for j in range(last_j + 1, len(chunk)):
                if j in used:
                    continue
                r = difflib.SequenceMatcher(None, ol, chunk[j], autojunk=False).ratio()
                if r > best_r:
                    best_r, best_j = r, j
            if best_j is not None and best_r > 0.5:
                used.add(best_j)
                assigned.append(chunk[best_j])
                last_j = best_j
            else:
                assigned.append(anon.clean_text(ol))
        leftovers = [chunk[j] for j in range(len(chunk)) if j not in used and chunk[j]]
        if leftovers:
            idx = next((q for q in range(len(assigned) - 1, -1, -1) if assigned[q]), 0)
            assigned[idx] = (assigned[idx] + " " + " ".join(leftovers)).strip()
        for q, k in enumerate(range(i1, i2)):
            result[k] = assigned[q]
    # ремонт разорванных тегов: «[АДРЕС_» в конце абзаца + «1]» в следующем
    for i in range(len(result) - 1):
        a, b = result[i], result[i + 1]
        lb = a.rfind("[")
        if lb != -1 and a.find("]", lb) == -1 and b:
            jb = b.find("]")
            if jb != -1 and "[" not in b[:jb]:
                result[i] = a + b[:jb + 1]
                result[i + 1] = b[jb + 1:]
    for p, txt in zip(ps, result):
        if txt != p.text:
            _set_paragraph_text(p, txt)


def _clean_container(container, anon):
    """Абзацы + таблицы (в т.ч. вложенные)."""
    _clean_paragraphs(container.paragraphs, anon)
    for t in getattr(container, "tables", []):
        for r in t.rows:
            for c in r.cells:
                _clean_container(c, anon)


def process_docx(in_p, out_p, anon):
    d = docx.Document(in_p)
    _clean_container(d, anon)
    # Колонтитулы и титульные страницы: там часто ФИО, адрес, телефон.
    for sec in d.sections:
        for part in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer,
                     sec.even_page_header, sec.even_page_footer):
            try:
                _clean_container(part, anon)
            except Exception:
                pass
    d.save(out_p)


def find_soffice():
    """Ищет LibreOffice (soffice) в PATH и стандартных местах установки."""
    for name in ("soffice", "libreoffice"):
        p = shutil.which(name)
        if p:
            return p
    for c in (r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\LibreOffice\program\soffice.exe"),
              "/usr/bin/soffice",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if c and os.path.exists(c):
            return c
    return None


def _convert_doc_soffice(in_p, tmpdir):
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("нет MS Word и LibreOffice: сохраните файл как .docx")
    res = subprocess.run(
        [soffice, "--headless", "--norestore", "--convert-to", "docx", "--outdir", tmpdir, in_p],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
    )
    out_docx = os.path.join(tmpdir, os.path.splitext(os.path.basename(in_p))[0] + ".docx")
    if not os.path.exists(out_docx):
        err = (res.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError("LibreOffice не сконвертировал файл" + (": " + err if err else ""))
    return out_docx


def _convert_doc_word(in_p, tmpdir):
    """Конвертация .doc -> .docx через MS Word. None, если Word/win32com недоступны."""
    try:
        import win32com.client
    except ImportError:
        return None
    out_docx = os.path.join(tmpdir, "word_out.docx")
    try:
        word = win32com.client.Dispatch("Word.Application")
    except Exception:
        return None
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(os.path.abspath(in_p))
        doc.SaveAs2(os.path.abspath(out_docx), FileFormat=16)
        doc.Close()
    except Exception:
        return None
    finally:
        try:
            word.Quit()
        except Exception:
            pass
    return out_docx if os.path.exists(out_docx) else None


def process_doc(in_p, out_p, anon):
    """Старый .doc: через MS Word (win32com), если нет — через LibreOffice."""
    tmpdir = tempfile.mkdtemp(prefix="anon_doc_")
    try:
        tmp_docx = _convert_doc_word(in_p, tmpdir) or _convert_doc_soffice(in_p, tmpdir)
        process_docx(tmp_docx, out_p, anon)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _format_txt(txt, width=100):
    """Простое форматирование txt: абзацы через пустую строку, перенос строк по width."""
    lines = [l.strip() for l in txt.splitlines()]
    paras, cur = [], []
    for ln in lines:
        if not ln:
            if cur:
                paras.append(" ".join(cur))
                cur = []
            continue
        if cur:
            prev = cur[-1]
            starts_lower = ln[:1].islower()
            prev_open = (not re.search(r'[.!?…:;»"]$', prev)) and not prev.isupper()
            if starts_lower or prev_open:
                cur.append(ln)
                continue
            paras.append(" ".join(cur))
        cur = [ln]
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(textwrap.fill(p, width=width) for p in paras)


def batch_process(in_dir="INPUT", out_dir="OUTPUT"):
    os.makedirs(in_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    exc = load_exceptions("exceptions.txt")
    _, _, tagger = get_nlp()
    if tagger is None:
        print("ВНИМАНИЕ: natasha не загрузилась (%s)." % (nlp_error() or "модель недоступна"))
        print("Работают только регулярные правила (телефон, ИНН, СНИЛС, паспорт, счёт, кадастр, почта).")
        print("ФИО, адреса и названия организаций из текста заменены НЕ будут (кроме ООО/ПАО «...» — они ловятся регуляркой).")
        print("Установите зависимости: pip install -r requirements.txt")
    else:
        try:
            from rules import RULES_VERSION
            print("Правила (rules.py):", RULES_VERSION)
        except Exception:
            pass
        print("natasha загружена, словарь исключений: %d строк" % len(exc))
    ok, errors = 0, []
    total_stats = {}
    for fn in sorted(os.listdir(in_dir)):
        if fn.startswith("~$"):
            continue
        in_p = os.path.join(in_dir, fn)
        if not os.path.isfile(in_p):
            continue
        low, base = fn.lower(), os.path.splitext(fn)[0]
        anon = DocumentAnonymizer(exc)
        try:
            if low.endswith('.docx'):
                process_docx(in_p, os.path.join(out_dir, fn), anon)
            elif low.endswith('.doc'):
                process_doc(in_p, os.path.join(out_dir, base + ".docx"), anon)
            elif low.endswith('.txt'):
                # Блокнот Windows часто пишет cp1251 — читаем и его, иначе ПД не заменятся
                with open(in_p, 'rb') as fi:
                    raw = fi.read()
                try:
                    text = raw.decode('utf-8-sig')
                except UnicodeDecodeError:
                    text = raw.decode('cp1251', errors='replace')
                with open(os.path.join(out_dir, fn), 'w', encoding='utf-8') as fo:
                    # весь текст сразу: ФИО/адрес/организация с переносом строки ловятся (аудит)
                    fo.write(anon.clean_text(text))
            elif low.endswith('.pdf'):
                empty_pages = 0
                parts = []
                for i, pg in enumerate(PdfReader(in_p).pages, 1):
                    txt = pg.extract_text() or ""
                    if txt.strip():
                        parts.append("--- стр. %d ---\n" % i + _format_txt(anon.clean_text(txt)))
                    else:
                        empty_pages += 1
                with open(os.path.join(out_dir, base + ".txt"), "w", encoding="utf-8") as fo:
                    fo.write("\n\n".join(parts) + ("\n" if parts else ""))
                if empty_pages:
                    print("ВНИМАНИЕ: %s: %d стр. без текста (скан?) — там ПД не обезличены" % (fn, empty_pages))
            else:
                print("Пропуск:", fn)
                continue
            ok += 1
            for k, v in anon.stats.items():
                total_stats[k] = total_stats.get(k, 0) + v
            print("OK:", fn, "| замен:", sum(anon.stats.values()))
        except Exception as e:
            errors.append(fn)
            print("Ошибка:", fn, "-", e)
    print("---")
    print("Итого: обработано %d, ошибок %d" % (ok, len(errors)))
    if total_stats:
        print("Замены: " + ", ".join("%s=%d" % (k, v) for k, v in sorted(total_stats.items())))


if __name__ == "__main__":
    batch_process()
