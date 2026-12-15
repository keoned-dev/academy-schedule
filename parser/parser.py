from __future__ import annotations

import argparse
import io
import json
import re
import time
from datetime import datetime, date, timezone, timedelta
from urllib.parse import urljoin, unquote

import pdfplumber
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://bagsurb.ru/index.php/education/raspisanie-zanatij"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
    "Referer": BASE_URL,
}

WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS_RU = {
    "январ": 1,
    "феврал": 2,
    "март": 3,
    "апрел": 4,
    "ма": 5,
    "июн": 6,
    "июл": 7,
    "август": 8,
    "сентябр": 9,
    "октябр": 10,
    "ноябр": 11,
    "декабр": 12,
}

LESSON_TYPES = {
    "ЛК",
    "ПЗ",
    "ЛАБ",
    "СЕМ",
    "КОНС",
    "ЭКЗ",
    "ЗАЧ",
    "КР",
    "ДИФ.ЗАЧ",
    "ЗАЧЕТ",
    "ЗАЧЁТ",
    "ЭКЗАМЕН",
    "КОНСУЛЬТАЦИЯ",
}

PAIR_NUM_TO_TIME = {
    "1": "08.30-10.00",
    "2": "10.10-11.40",
    "3": "12.30-14.00",
    "4": "14.10-15.40",
    "5": "15.50-17.20",
    "6": "17.30-19.00",
    "7": "19.10-20.40",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def fetch(url: str, method: str = "GET", data: dict | None = None, timeout: int = 30) -> requests.Response:
    last_err = None
    for attempt in range(3):
        try:
            if method.upper() == "POST":
                resp = SESSION.post(url, data=data, timeout=timeout)
            else:
                resp = SESSION.get(url, timeout=timeout)
            resp.raise_for_status()
            return resp
        except Exception as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise last_err


def get_content_root(soup: BeautifulSoup) -> BeautifulSoup:
    for selector in ("#sp-main-body", "#sp-component", ".com-content-article", ".sp-page-builder", "main"):
        node = soup.select_one(selector)
        if node and node.get_text(strip=True):
            return node
    return soup


def collect_pdf_links() -> list[str]:
    print(f"Читаю главную страницу: {BASE_URL}")
    soup = BeautifulSoup(fetch(BASE_URL).text, "html.parser")

    forms = []
    for form in soup.find_all("form"):
        action = (form.get("action") or "").strip()
        inputs = {}
        for inp in form.find_all("input"):
            name = (inp.get("name") or "").strip()
            if name:
                inputs[name] = (inp.get("value") or "").strip()

        if {"f", "u", "o"}.issubset(inputs.keys()) or "view=article" in action:
            action_url = urljoin(BASE_URL, action) if action else BASE_URL
            label = re.sub(r"\s+", " ", form.get_text(" ", strip=True))
            forms.append((label, action_url, inputs))

    print(f"Найдено кнопок (POST-форм) расписания: {len(forms)}")

    pdf_urls: list[str] = []
    seen_pdfs: set[str] = set()

    for idx, (label, action_url, payload) in enumerate(forms, 1):
        try:
            resp = fetch(action_url, method="POST", data=payload)
            page_soup = BeautifulSoup(resp.text, "html.parser")
            root = get_content_root(page_soup)

            found_here = 0
            for a in root.find_all("a", href=True):
                href = a["href"].strip()
                if ".pdf" not in href.lower():
                    continue
                full_url = urljoin(action_url, href).replace(" ", "%20")
                base_pdf_key = full_url.split("?")[0]
                if base_pdf_key not in seen_pdfs:
                    seen_pdfs.add(base_pdf_key)
                    pdf_urls.append(full_url)
                    found_here += 1

            print(
                f"  [{idx}/{len(forms)}] {label} "
                f"(f={payload.get('f')}, u={payload.get('u')}, o={payload.get('o')}): +{found_here} PDF"
            )
        except Exception as e:
            print(f"  [{idx}/{len(forms)}] Ошибка при запросе формы ({payload}): {e}")

    print(f"Всего найдено уникальных PDF-файлов: {len(pdf_urls)}")
    return pdf_urls


def fix_spaced_letters(text: str) -> str:
    def _join(m: re.Match) -> str:
        return m.group(0).replace(" ", "")

    return re.sub(
        r"(?<![А-Яа-яЁёA-Za-z0-9])(?:[А-Яа-яЁё]\s){3,}[А-Яа-яЁё](?![А-Яа-яЁёA-Za-z0-9])",
        _join,
        text,
    )


def clean_room(raw_room: str | None) -> str:
    if not raw_room:
        return ""
    return re.sub(r"\s+", "", raw_room).strip()


def normalize_time(raw_time: str | None) -> str:
    if not raw_time:
        return ""
    s = re.sub(r"\s+", " ", raw_time).strip()
    m_pair = re.match(r"^(\d)\s*-?\s*я?\s*пара", s.lower())
    if m_pair:
        return PAIR_NUM_TO_TIME.get(m_pair.group(1), s)
    s_compact = re.sub(r"\s+", "", s)
    m_range = re.match(r"^(\d{1,2})[.:](\d{2})\s*[-–—]\s*(\d{1,2})[.:](\d{2})$", s_compact)
    if m_range:
        h1, m1, h2, m2 = m_range.groups()
        return f"{int(h1):02d}.{m1}-{int(h2):02d}.{m2}"
    return s_compact


def time_sort_key(time_str: str) -> tuple[int, int]:
    m = re.search(r"(\d{1,2})[.:](\d{2})", time_str)
    if m:
        return int(m.group(1)), int(m.group(2))
    return (99, 99)


def guess_year_for_month_day(day: int, month: int, ref_date: date | None = None) -> int:
    ref = ref_date or date.today()
    best_year = ref.year
    best_diff = 10_000
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try:
            cand = date(y, month, day)
        except ValueError:
            continue
        diff = abs((cand - ref).days)
        if diff < best_diff:
            best_diff = diff
            best_year = y
    return best_year


def parse_date_from_text(raw_text: str | None, ref_date: date | None = None) -> str | None:
    if not raw_text:
        return None

    cleaned = re.sub(r"\s+", "", raw_text)
    for candidate in (cleaned, cleaned[::-1]):
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", candidate)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= d <= 31 and 1 <= mo <= 12 and 2020 <= y <= 2035:
                return f"{d:02d}.{mo:02d}.{y}"
        m2 = re.search(r"(\d{2})\.(\d{2})\.(\d{2})(?!\d)", candidate)
        if m2:
            d, mo, y = int(m2.group(1)), int(m2.group(2)), 2000 + int(m2.group(3))
            if 1 <= d <= 31 and 1 <= mo <= 12 and 2020 <= y <= 2035:
                return f"{d:02d}.{mo:02d}.{y}"

    low = fix_spaced_letters(re.sub(r"\s+", " ", raw_text)).lower()
    m_ru = re.search(r"(\d{1,2})\s+([а-яё]{3,12})(?:\s+(\d{4}))?", low)
    if m_ru:
        day_num = int(m_ru.group(1))
        mon_word = m_ru.group(2)
        year_str = m_ru.group(3)
        month_num = None
        for prefix, num in MONTHS_RU.items():
            if mon_word.startswith(prefix):
                month_num = num
                break
        if month_num and 1 <= day_num <= 31:
            year_num = int(year_str) if year_str else guess_year_for_month_day(day_num, month_num, ref_date)
            try:
                dt = date(year_num, month_num, day_num)
                return dt.strftime("%d.%m.%Y")
            except ValueError:
                pass

    return None


def extract_vertical_cell_text(page: pdfplumber.page.Page, bbox: tuple[float, float, float, float]) -> str:
    x0, top, x1, bottom = bbox
    cell_chars = [
        c
        for c in page.chars
        if (x0 - 1.5) <= ((c["x0"] + c["x1"]) / 2) <= (x1 + 1.5)
        and (top - 1.5) <= ((c["top"] + c["bottom"]) / 2) <= (bottom + 1.5)
        and c.get("text", "").strip()
    ]
    if not cell_chars:
        return ""

    rotated_count = sum(1 for c in cell_chars if not c.get("upright", True))
    if rotated_count >= len(cell_chars) / 2:
        sorted_by_x = sorted(cell_chars, key=lambda c: c["x0"])
        columns: list[list[dict]] = []
        for ch in sorted_by_x:
            if not columns or abs(ch["x0"] - columns[-1][0]["x0"]) > 4.0:
                columns.append([ch])
            else:
                columns[-1].append(ch)
        lines = []
        for col in columns:
            col_sorted = sorted(col, key=lambda c: -c["top"])
            lines.append("".join(c["text"] for c in col_sorted))
        return " ".join(lines)

    cropped = page.within_bbox((max(0, x0), max(0, top), min(page.width, x1), min(page.height, bottom)))
    return cropped.extract_text() or ""


def parse_lesson_cell(raw_text: str | None, extract_inline_room: bool = False) -> tuple[dict | None, str]:
    if not raw_text or not raw_text.strip():
        return None, ""

    lines = [fix_spaced_letters(re.sub(r"\s+", " ", line).strip()) for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return None, ""

    inline_room = ""
    if extract_inline_room:
        joined_full = " ".join(lines)
        m_aud = re.search(
            r"(?:ауд\.?|а\.|каб\.?)\s*([А-Яа-яЁёA-Za-z0-9\-/]+(?:\s*к\.?\d+)?)",
            joined_full,
            flags=re.IGNORECASE,
        )
        if m_aud:
            inline_room = clean_room(m_aud.group(1))
            joined_full = (joined_full[: m_aud.start()] + " " + joined_full[m_aud.end() :]).strip()
            lines = [joined_full]
        elif re.search(r"\bспортзал\b", joined_full, flags=re.IGNORECASE):
            inline_room = "Спортзал"
        elif re.search(r"\b(ДОТ|дист\.?|онлайн)\b", joined_full, flags=re.IGNORECASE):
            inline_room = "ДОТ"
        else:
            m_tail = re.search(r"\s(\d{3}[а-яА-Яa-zA-Z]?)$", joined_full)
            if m_tail:
                inline_room = m_tail.group(1)
                joined_full = joined_full[: m_tail.start()].strip()
                lines = [joined_full]

    type_idx = None
    for idx, line in enumerate(lines):
        token = line.upper().strip(".,;:")
        if token in LESSON_TYPES:
            type_idx = idx
            break

    if type_idx is not None:
        subject = " ".join(lines[:type_idx]).strip()
        lesson_type = lines[type_idx].upper().strip(".,;:")
        teacher = ", ".join(lines[type_idx + 1 :]).strip()
    else:
        full_text = " ".join(lines)
        m_type = re.search(
            r"\b(ЛК|ПЗ|ЛАБ|СЕМ|КОНС|ЭКЗ|ЗАЧ|КР|Зачет|Зачёт|Экзамен|Консультация)\b",
            full_text,
        )
        if m_type:
            subject = full_text[: m_type.start()].strip(" ,-:")
            lesson_type = m_type.group(1).upper()
            teacher = full_text[m_type.end() :].lstrip(" ,.-:").rstrip()
        else:
            subject = full_text
            lesson_type = ""
            teacher = ""

    if not subject and not teacher:
        return None, ""

    return (
        {
            "subject": subject,
            "type": lesson_type,
            "teacher": teacher,
        },
        inline_room,
    )


def add_lesson(schedule: dict, group_name: str, date_str: str, lesson: dict) -> int:
    try:
        dt = datetime.strptime(date_str, "%d.%m.%Y")
        iso_date = dt.strftime("%Y-%m-%d")
        weekday = WEEKDAYS_RU[dt.weekday()]
    except ValueError:
        iso_date = date_str
        weekday = ""

    group_data = schedule.setdefault(group_name, {})
    day_data = group_data.setdefault(iso_date, {"date": date_str, "weekday": weekday, "lessons": []})

    if lesson not in day_data["lessons"]:
        day_data["lessons"].append(lesson)
        return 1
    return 0


def parse_horizontal_table(table: list[list[str | None]], header_idx: int, schedule: dict) -> int:
    added = 0
    header = table[header_idx]
    date_col = 0
    group_col = 1
    time_cols: list[tuple[int, str]] = []

    for col_idx, cell in enumerate(header):
        text = re.sub(r"\s+", " ", (cell or "")).strip()
        low = text.lower()
        if "день" in low or "дата" in low:
            date_col = col_idx
        elif "группа" in low:
            group_col = col_idx
        elif re.search(r"\d{1,2}[.:]\d{2}", text):
            time_cols.append((col_idx, normalize_time(text)))

    if not time_cols:
        return 0

    current_date: str | None = None
    for row in table[header_idx + 1 :]:
        if date_col < len(row):
            found = parse_date_from_text(row[date_col])
            if found:
                current_date = found

        if not current_date or group_col >= len(row):
            continue

        raw_group = re.sub(r"\s+", " ", (row[group_col] or "")).strip()
        if not raw_group:
            continue
        group_name = fix_spaced_letters(raw_group)

        for col_idx, time_str in time_cols:
            if col_idx >= len(row):
                continue
            lesson, inline_room = parse_lesson_cell(row[col_idx], extract_inline_room=True)
            if not lesson:
                continue
            lesson["time"] = time_str
            lesson["room"] = inline_room
            added += add_lesson(schedule, group_name, current_date, lesson)

    return added


def is_day_start_time(raw_time: str | None) -> bool:
    norm = normalize_time(raw_time)
    return norm.startswith("08.30")


def parse_vertical_table(
    page: pdfplumber.page.Page,
    table_obj: pdfplumber.table.Table,
    table: list[list[str | None]],
    header_idx: int,
    schedule: dict,
) -> int:
    added = 0
    header = table[header_idx]
    day_col = 0
    time_col = 1

    groups_cols: list[tuple[str, int, int | None]] = []
    for col_idx in range(len(header)):
        cell = fix_spaced_letters(re.sub(r"\s+", " ", (header[col_idx] or "")).strip())
        cell_low = cell.lower()
        if "дн" in cell_low or "дата" in cell_low:
            day_col = col_idx
        elif "пара" in cell_low or "время" in cell_low:
            time_col = col_idx
        elif cell and col_idx > time_col:
            room_col = None
            if col_idx + 1 < len(header) and not (header[col_idx + 1] or "").strip():
                room_col = col_idx + 1
            groups_cols.append((cell, col_idx, room_col))

    if not groups_cols:
        return 0

    header_row_obj = table_obj.rows[header_idx]
    if day_col < len(header_row_obj.cells) and header_row_obj.cells[day_col]:
        day_x0 = header_row_obj.cells[day_col][0]
        day_x1 = header_row_obj.cells[day_col][2]
    else:
        day_x0 = table_obj.bbox[0]
        day_x1 = day_x0 + 35.0

    header_bottom = header_row_obj.bbox[3]

    day_ranges: list[tuple[float, float, str]] = []
    for cell_bbox in table_obj.cells:
        cx0, ctop, cx1, cbottom = cell_bbox
        if abs(cx0 - day_x0) <= 6.0 and abs(cx1 - day_x1) <= 6.0 and ctop >= (header_bottom - 3.0):
            vtext = extract_vertical_cell_text(page, cell_bbox)
            found_date = parse_date_from_text(vtext)
            if found_date:
                day_ranges.append((ctop, cbottom, found_date))

    data_rows = table[header_idx + 1 :]
    data_row_objs = table_obj.rows[header_idx + 1 :]

    if not day_ranges and data_rows:
        blocks: list[list[int]] = []
        for idx, row in enumerate(data_rows):
            t_val = row[time_col] if time_col < len(row) else ""
            if not blocks or is_day_start_time(t_val):
                blocks.append([idx])
            else:
                blocks[-1].append(idx)
        for blk in blocks:
            b_top = data_row_objs[blk[0]].bbox[1]
            b_bot = data_row_objs[blk[-1]].bbox[3]
            vtext = extract_vertical_cell_text(page, (day_x0, b_top, day_x1, b_bot))
            found_date = parse_date_from_text(vtext)
            if found_date:
                day_ranges.append((b_top, b_bot, found_date))

    current_date: str | None = None
    for row_idx, row in enumerate(data_rows):
        row_obj = data_row_objs[row_idx]
        row_mid_y = (row_obj.bbox[1] + row_obj.bbox[3]) / 2.0

        matched_date = None
        for d_top, d_bot, d_str in day_ranges:
            if (d_top - 2.0) <= row_mid_y <= (d_bot + 2.0):
                matched_date = d_str
                break

        if not matched_date and day_col < len(row):
            matched_date = parse_date_from_text(row[day_col])

        if matched_date:
            current_date = matched_date

        if not current_date or time_col >= len(row):
            continue

        time_str = normalize_time(row[time_col])
        if not time_str:
            continue

        for group_name, subj_col, room_col in groups_cols:
            if subj_col >= len(row):
                continue
            lesson, inline_room = parse_lesson_cell(row[subj_col], extract_inline_room=(room_col is None))
            if not lesson:
                continue

            room = inline_room
            if room_col is not None and room_col < len(row):
                room = clean_room(row[room_col])

            lesson["time"] = time_str
            lesson["room"] = room
            added += add_lesson(schedule, group_name, current_date, lesson)

    return added


def parse_pdf(pdf_bytes: bytes, source_url: str, schedule: dict) -> int:
    added = 0
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            table_objs = page.find_tables()
            for tbl_obj in table_objs:
                table = tbl_obj.extract()
                if not table or len(table) < 2:
                    continue

                header_idx = None
                is_horizontal = False
                for i, row in enumerate(table[:5]):
                    row_joined = " ".join((c or "").lower() for c in row)
                    if "группа" in row_joined and ("дата" in row_joined or "день" in row_joined):
                        header_idx = i
                        is_horizontal = True
                        break
                    if "пара" in row_joined or "дн" in row_joined or "время" in row_joined:
                        header_idx = i
                        is_horizontal = False
                        break

                if header_idx is None:
                    continue

                if is_horizontal:
                    added += parse_horizontal_table(table, header_idx, schedule)
                else:
                    added += parse_vertical_table(page, tbl_obj, table, header_idx, schedule)
    return added


def main():
    argp = argparse.ArgumentParser(description="Парсер расписания БАГСУ")
    argp.add_argument("--output", default="schedule.json", help="Путь к выходному JSON")
    args = argp.parse_args()

    pdf_links = collect_pdf_links()
    if not pdf_links:
        raise SystemExit("Не найдено ни одного PDF — оставляем старый schedule.json без изменений.")

    schedule: dict = {}
    for i, url in enumerate(pdf_links, 1):
        filename = unquote(url.split("/")[-1].split("?")[0])
        print(f"[{i}/{len(pdf_links)}] Разбираю: {filename}", end=" ... ", flush=True)
        try:
            resp = fetch(url, timeout=30)
            count = parse_pdf(resp.content, url, schedule)
            print(f"+{count} пар")
        except Exception as e:
            print(f"ОШИБКА: {e}")

    if not schedule:
        raise SystemExit("Не удалось разобрать ни одной группы — отменяем перезапись schedule.json.")

    sorted_schedule = {}
    for group in sorted(schedule.keys()):
        sorted_days = {}
        for iso_date in sorted(schedule[group].keys()):
            day_info = schedule[group][iso_date]
            day_info["lessons"].sort(key=lambda x: time_sort_key(x.get("time", "")))
            sorted_days[iso_date] = day_info
        sorted_schedule[group] = sorted_days

    ufa_tz = timezone(timedelta(hours=5))
    now_ufa = datetime.now(ufa_tz).strftime("%d.%m.%Y %H:%M")

    output = {
        "updated_at": now_ufa,
        "groups_count": len(sorted_schedule),
        "groups_list": list(sorted_schedule.keys()),
        "groups": sorted_schedule,
    }

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\nГотово! Сохранено в {args.output} | Групп: {len(sorted_schedule)}")


if __name__ == "__main__":
    main()
