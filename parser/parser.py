from __future__ import annotations

import argparse
import io
import json
import re
import time
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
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

WEEKDAY_HINTS = {
    "пнд": 0,
    "понед": 0,
    "втр": 1,
    "втор": 1,
    "срд": 2,
    "сред": 2,
    "чтв": 3,
    "четв": 3,
    "птн": 4,
    "пятн": 4,
    "сбт": 5,
    "субб": 5,
    "вск": 6,
    "воскр": 6,
}

MONTHS_RU = {
    "январ": 1,
    "феврал": 2,
    "март": 3,
    "апрел": 4,
    "мая": 5,
    "май": 5,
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
    "5": "16.10-17.40",
    "6": "17.50-19.20",
    "7": "19.30-21.00",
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


def pdf_version(url: str) -> int:
    m = re.search(r"[?&]v=(\d+)", url)
    return int(m.group(1)) if m else 0


def collect_pdf_links(errors: list[str]) -> list[str]:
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

    seen_pdfs: dict[str, str] = {}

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
                if base_pdf_key not in seen_pdfs or pdf_version(full_url) > pdf_version(seen_pdfs[base_pdf_key]):
                    if base_pdf_key not in seen_pdfs:
                        found_here += 1
                    seen_pdfs[base_pdf_key] = full_url

            print(
                f"  [{idx}/{len(forms)}] {label} "
                f"(f={payload.get('f')}, u={payload.get('u')}, o={payload.get('o')}): +{found_here} PDF"
            )
        except Exception as e:
            errors.append(f"форма {label}: {e}")
            print(f"  [{idx}/{len(forms)}] Ошибка при запросе формы ({payload}): {e}")

    pdf_urls = sorted(seen_pdfs.values(), key=pdf_version)
    print(f"Всего найдено уникальных PDF-файлов: {len(pdf_urls)}")
    return pdf_urls


# ---------------------------------------------------------------------------
# Нормализация названий: сравниваем тексты без пробелов и знаков.
# ---------------------------------------------------------------------------

def text_key(value: str | None) -> str:
    return re.sub(r"[^а-яa-z0-9]", "", (value or "").lower().replace("ё", "е"))


def load_subjects(path: Path = Path(__file__).with_name("subjects.txt")) -> dict[str, str]:
    if not path.exists():
        print(f"ВНИМАНИЕ: нет файла {path.name}, названия дисциплин не выравниваются")
        return {}
    names = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return {text_key(n): n for n in names if n and not n.startswith("#")}


SUBJECTS = load_subjects()
UNKNOWN_SUBJECTS: set[str] = set()
CURRENT_SOURCE = ""
PROVENANCE: dict[tuple[str, str, str], list[str]] = {}

TEACHER_RE = re.compile(
    r"(?:(?P<degree>Д-р|Канд\.)(?P<field>[а-яё/]+\.)наук"
    r"|(?P<post>Ст\.преподаватель|Преподаватель|Доцент|Профессор))"
    r"[,.]*(?P<surname>[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)"
    r"(?P<i1>[А-ЯЁ])\.(?:(?P<i2>[А-ЯЁ])\.?)?"
)


def canonical_subject(subject: str) -> str:
    subject = re.sub(r"(?<=[а-яё])- (?=[а-яё])", "-", subject).strip(" ,;:")
    key = text_key(subject)
    if key in SUBJECTS:
        return SUBJECTS[key]
    if key:
        UNKNOWN_SUBJECTS.add(subject)
    return subject


def canonical_teacher(teacher: str) -> str:
    """'К а нд. п е д. наук Забиху ллин Ф.З.' -> 'Канд.пед.наук Забихуллин Ф.З.'"""
    compact = re.sub(r"\s+", "", teacher or "")
    matches = list(TEACHER_RE.finditer(compact))
    # Если хоть что-то не распознано, оставляем исходный текст, чтобы ничего не потерять
    if not matches or TEACHER_RE.sub("", compact).strip(".,;/"):
        return teacher.strip()
    result = []
    for m in matches:
        gap = " " if m["degree"] == "Д-р" else ""
        title = f"{m['degree']}{gap}{m['field']}наук" if m["degree"] else m["post"]
        initials = f"{m['i1']}." + (f"{m['i2']}." if m["i2"] else "")
        result.append(f"{title} {m['surname']} {initials}")
    return ", ".join(result)


def split_rooms(value: str | None) -> list[str]:
    return [r.strip() for r in re.split(r"\s+/\s+", value or "") if r.strip()]


def fix_spaced_letters(text: str) -> str:
    """Исправляет артефакты разрядки и склейки слов из Word/PDF."""
    if not text:
        return ""

    # 1. Полная разрядка вроде 'У п р а в л е н и е' или 'С п о р т з а л'
    text = re.sub(
        r"(?<![А-Яа-яЁёA-Za-z0-9])(?:[А-Яа-яЁё]\s){3,}[А-Яа-яЁё](?![А-Яа-яЁёA-Za-z0-9])",
        lambda m: m.group(0).replace(" ", ""),
        text,
    )

    # 2. Разрядка в начале слова: 'У г оловный' -> 'Уголовный', 'Ф и з ическая' -> 'Физическая'
    text = re.sub(
        r"(?<![А-Яа-яЁё])([А-ЯЁ])\s([а-яё])\s([а-яё])\s([а-яё]{2,})",
        r"\1\2\3\4",
        text,
    )
    text = re.sub(
        r"(?<![А-Яа-яЁё])([А-ЯЁ])\s([бгджзйлмнпртфхцчшщъыьэюя])\s([а-яё]{2,})",
        r"\1\2\3",
        text,
    )

    # 3. Разорванные типы занятий и учёные степени
    replacements = [
        (r"(?<![А-Яа-яЁё])П\s+З(?![А-Яа-яЁё])", "ПЗ"),
        (r"(?<![А-Яа-яЁё])Л\s+К(?![А-Яа-яЁё])", "ЛК"),
        (r"(?<![А-Яа-яЁё])Л\s+А\s+Б(?![А-Яа-яЁё])", "ЛАБ"),
        (r"(?<![А-Яа-яЁё])С\s+Е\s+М(?![А-Яа-яЁё])", "СЕМ"),
        (r"(?<![А-Яа-яЁё])Э\s+К\s+З(?![А-Яа-яЁё])", "ЭКЗ"),
        (r"(?<![А-Яа-яЁё])з\s*а\s*ч\s*[её]\s*т(?![А-Яа-яЁё])", "зачет"),
        (r"(?<![А-Яа-яЁё])э\s*к\s*з\s*а\s*м\s*е\s*н(?![А-Яа-яЁё])", "экзамен"),
        (r"(?<![А-Яа-яЁё])к\s*о\s*н\s*с\s*у\s*л\s*ь\s*т\s*а\s*ц\s*и\s*я(?![А-Яа-яЁё])", "консультация"),
        (r"(?<![А-Яа-яЁё])Д\s*-\s*р(?![А-Яа-яЁё])", "Д-р"),
        (r"(?<![А-Яа-яЁё])н\s+аук(?![А-Яа-яЁё])", "наук"),
        (r"(?<![А-Яа-яЁё])К\s+анд\.", "Канд."),
        (r"\bI\s+V\b", "IV"),
        (r"\bI\s+I\s+I\b", "III"),
        (r"\bI\s+I\b", "II"),
    ]
    for pat, repl in replacements:
        text = re.sub(pat, repl, text, flags=re.IGNORECASE if repl in ("зачет", "экзамен", "консультация") else 0)

    # 4. Слипшиеся слова на стыке строчной и заглавной ('ИсторияРоссии' -> 'История России')
    text = re.sub(r"([а-яё])([А-ЯЁ])", r"\1 \2", text)

    # 5. Лишние пробелы перед знаками препинания и внутри скобок
    text = re.sub(r"\s+([.,;:)])", r"\1", text)
    text = re.sub(r"(\()\s+", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def clean_room(raw_room: str | None) -> str:
    if not raw_room:
        return ""
    lines = [re.sub(r"(?<!\d)(\d)[ \t]+(\d)[ \t]+(\d)(?!\d)", r"\1\2\3", ln) for ln in raw_room.splitlines()]
    normalized = "\n".join(lines)
    # Две подгруппы в одной ячейке: '413\n209' не должно склеиваться в '413209'
    numbers = re.findall(r"(?<!\d)\d{3}(?:[ \t]?[ЦцA-Za-zА-Яа-яЁё](?![A-Za-zА-Яа-яЁё]))?(?!\d)", normalized)
    if len(numbers) > 1:
        return " / ".join(re.sub(r"\s+", "", n) for n in numbers)
    return re.sub(r"\s+", "", normalized).strip(".,;:")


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


def is_valid_time_slot(time_str: str) -> bool:
    """Проверяет, что строка действительно является временем пары, а не заголовком 'Пара'."""
    if not time_str:
        return False
    low = time_str.lower()
    if low in ("пара", "время", "часы"):
        return False
    return bool(re.search(r"\d{1,2}[.:]\d{2}", time_str))


def time_sort_key(time_str: str) -> tuple[int, int]:
    m = re.search(r"(\d{1,2})[.:](\d{2})", time_str)
    if m:
        return int(m.group(1)), int(m.group(2))
    return (99, 99)


def is_plausible_schedule_date(d: date, ref_date: date | None = None) -> bool:
    """Отсекает фантомные даты прошлых лет (например, 2020/2021 из-за обрезанного года)."""
    ref = ref_date or date.today()
    delta = (d - ref).days
    return -180 <= delta <= 240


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
    """Извлекает дату ДД.ММ.ГГГГ (только 4-значный год или словесная дата, без фантомного DD.MM.YY)."""
    if not raw_text:
        return None

    # 1. Цифровой формат строго с 4-значным годом (прямой и перевёрнутый)
    cleaned = re.sub(r"\s+", "", raw_text)
    for candidate in (cleaned, cleaned[::-1]):
        for m in re.finditer(r"(?<!\d)(\d{2})[.,]?(\d{2})[.,]?(\d{4})(?!\d)", candidate):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            try:
                dt = date(y, mo, d)
            except ValueError:
                continue
            if is_plausible_schedule_date(dt, ref_date):
                return dt.strftime("%d.%m.%Y")

    # 2. Словесный формат: 'Пятница 11 декабря' / '11 декабря 2026'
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
                if is_plausible_schedule_date(dt, ref_date):
                    return dt.strftime("%d.%m.%Y")
            except ValueError:
                pass

    return None


def extract_weekday_hint(raw_text: str | None) -> int | None:
    if not raw_text:
        return None
    low = re.sub(r"\s+", "", raw_text).lower()
    for candidate in (low, low[::-1]):
        for key, wd in WEEKDAY_HINTS.items():
            if key in candidate:
                return wd
    letters = re.sub(r"[^а-яё]", "", low)
    short_hints = {"пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}
    for candidate in (letters, letters[::-1]):
        for key, wd in short_hints.items():
            if key in candidate:
                return wd
    return None

def _group_rotated_chars_into_columns(chars: list[dict]) -> list[list[dict]]:
    """Группирует повёрнутые символы в вертикальные колонки по перекрытию X-интервалов (чтобы '.' не отрывалась от цифр)."""
    sorted_chars = sorted(chars, key=lambda c: (c["x0"], c["x1"]))
    columns: list[dict] = []
    for ch in sorted_chars:
        cx0, cx1 = ch["x0"], ch["x1"]
        placed = False
        for col in columns:
            # Перекрываются по X или совпадают по правой/левой границе (базовой линии)
            overlaps = min(cx1, col["x1"]) >= max(cx0, col["x0"]) - 1.0
            same_baseline = abs(cx1 - col["x1"]) <= 3.0 or abs(cx0 - col["x0"]) <= 3.0
            if overlaps or same_baseline:
                col["chars"].append(ch)
                col["x0"] = min(col["x0"], cx0)
                col["x1"] = max(col["x1"], cx1)
                placed = True
                break
        if not placed:
            columns.append({"x0": cx0, "x1": cx1, "chars": [ch]})
    return [col["chars"] for col in columns]


def extract_vertical_date_clusters(
    page: pdfplumber.page.Page,
    bbox: tuple[float, float, float, float],
    ref_date: date | None = None,
) -> tuple[list[tuple[float, float, str]], str]:
    """
    Читает все символы в области колонки 'дн' (игнорируя внутренние линии таблицы)
    и возвращает список найденных дат с их Y-границами [(y_top, y_bot, 'DD.MM.YYYY'), ...] + сырой текст.
    """
    x0, top, x1, bottom = bbox
    cell_chars = [
        c
        for c in page.chars
        if (x0 - 2.0) <= ((c["x0"] + c["x1"]) / 2.0) <= (x1 + 2.0)
        and (top - 2.0) <= ((c["top"] + c["bottom"]) / 2.0) <= (bottom + 2.0)
        and c.get("text", "").strip()
    ]
    if not cell_chars:
        return [], ""

    def _is_rotated_char(c: dict) -> bool:
        if not c.get("upright", True):
            return True
        m = c.get("matrix")
        return bool(m and len(m) >= 4 and (abs(m[1]) > abs(m[0]) or abs(m[2]) > abs(m[3])))

    rotated_count = sum(1 for c in cell_chars if _is_rotated_char(c))
    if rotated_count >= len(cell_chars) / 2.0:
        # Сначала кластеризуем по Y, чтобы разделить разные даты, если в одном блоке их несколько
        by_y = sorted(cell_chars, key=lambda c: c["top"])
        y_clusters: list[list[dict]] = []
        for ch in by_y:
            if not y_clusters:
                y_clusters.append([ch])
            else:
                prev_max_bot = max(x["bottom"] for x in y_clusters[-1])
                if ch["top"] - prev_max_bot > 16.0:
                    y_clusters.append([ch])
                else:
                    y_clusters[-1].append(ch)

        found_dates: list[tuple[float, float, str]] = []
        all_texts: list[str] = []

        for cluster in y_clusters:
            cols = _group_rotated_chars_into_columns(cluster)
            col_texts = []
            for col in cols:
                col_sorted = sorted(col, key=lambda c: -((c["top"] + c["bottom"]) / 2.0))
                col_texts.append("".join(c["text"] for c in col_sorted))
            cluster_text = " ".join(col_texts)
            all_texts.append(cluster_text)

            c_top = min(c["top"] for c in cluster)
            c_bot = max(c["bottom"] for c in cluster)
            d_str = parse_date_from_text(cluster_text, ref_date)
            if d_str:
                found_dates.append((c_top, c_bot, d_str))

        full_text = " | ".join(all_texts)
        # Если по кластерам дату не нашло (например, дата сама была разорвана >16pt), пробуем склеить весь блок целиком
        if not found_dates:
            cols = _group_rotated_chars_into_columns(cell_chars)
            whole_text = " ".join(
                "".join(c["text"] for c in sorted(col, key=lambda c: -((c["top"] + c["bottom"]) / 2.0)))
                for col in cols
            )
            d_str = parse_date_from_text(whole_text, ref_date)
            if d_str:
                found_dates.append((top, bottom, d_str))
            full_text = whole_text

        return found_dates, full_text

    # Горизонтальный текст
    cropped = page.within_bbox((max(0, x0), max(0, top), min(page.width, x1), min(page.height, bottom)))
    text = cropped.extract_text(x_tolerance_ratio=0.18) or ""
    d_str = parse_date_from_text(text, ref_date)
    if d_str:
        return [(top, bottom, d_str)], text
    return [], text


def normalize_lesson_type(raw_type: str) -> str:
    t = raw_type.upper().strip(".,;:")
    if t in ("ЗАЧЁТ", "ЗАЧ"):
        return "ЗАЧЕТ"
    if t in ("КОНСУЛЬТАЦИЯ",):
        return "КОНС"
    if t in ("ЭКЗ",):
        return "ЭКЗАМЕН"
    return t


def parse_lesson_cell(raw_text: str | None, extract_inline_room: bool = False) -> tuple[dict | None, str]:
    """Разбирает ячейку занятия. Возвращает (lesson_dict, inline_room)."""
    if not raw_text or not raw_text.strip():
        return None, ""

    lines = [fix_spaced_letters(re.sub(r"\s+", " ", line).strip()) for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return None, ""

    inline_room = ""
    if extract_inline_room:
        joined_full = " ".join(lines)

        # 1. Явное 'ауд. 404', 'ауд. 102Ц', 'каб. 205' (никогда не цепляет инициалы преподавателя!)
        m_aud = re.search(
            r"(?<![А-Яа-яЁё])(?:ауд\.?|каб\.?)\s*(\d{2,4}[А-Яа-яЁёA-Za-z\-/]*|Спортзал|ДОТ)",
            joined_full,
            flags=re.IGNORECASE,
        )
        # 2. Строго строчное 'а. 404' перед цифрой (инициалы 'А.В.', 'А.Г.', 'О.А.' не трогает!)
        m_short_a = re.search(
            r"(?<![А-Яа-яЁё])а\.\s*(\d{2,4}[А-Яа-яЁёA-Za-z\-/]*)",
            joined_full,
        )
        if m_aud:
            inline_room = clean_room(m_aud.group(1))
            joined_full = (joined_full[: m_aud.start()] + " " + joined_full[m_aud.end() :]).strip()
            lines = [fix_spaced_letters(joined_full)]
        elif m_short_a:
            inline_room = clean_room(m_short_a.group(1))
            joined_full = (joined_full[: m_short_a.start()] + " " + joined_full[m_short_a.end() :]).strip()
            lines = [fix_spaced_letters(joined_full)]
        elif re.search(r"\bспортзал\b", joined_full, flags=re.IGNORECASE):
            inline_room = "Спортзал"
        elif re.search(r"\b(ДОТ|дист\.?|онлайн)\b", joined_full, flags=re.IGNORECASE):
            inline_room = "ДОТ"
        else:
            # Номер аудитории в самом конце строки: '... 404' или '... 102Ц'
            m_tail = re.search(r"\s+(\d{3}[А-Яа-яЁёA-Za-z]?)$", joined_full)
            if m_tail:
                inline_room = clean_room(m_tail.group(1))
                joined_full = joined_full[: m_tail.start()].strip()
                lines = [fix_spaced_letters(joined_full)]

    full_text = " ".join(lines).strip()

    # 1. Многословные типы занятий ('зачет с оценкой', 'диф. зачет', 'защита курсовых работ')
    def spaced(word: str) -> str:
        return r"\s*".join("[её]" if ch == "е" else ch for ch in word)

    m_multi = re.search(
        rf"(?<![А-Яа-яЁё])({spaced('зачетсоценкой')}|{spaced('диф')}\s*\.?\s*{spaced('зач')}(?:\s*[её]\s*т)?"
        rf"|{spaced('защитакурсовыхработ')}|{spaced('защитакр')})(?![А-Яа-яЁё])",
        full_text,
        flags=re.IGNORECASE,
    )
    if m_multi:
        subject = full_text[: m_multi.start()].strip(" ,-:")
        matched_low = re.sub(r"\s+", "", m_multi.group(1).lower())
        lesson_type = "ДИФ.ЗАЧ" if ("оценк" in matched_low or "диф" in matched_low) else "КР"
        teacher = full_text[m_multi.end() :].lstrip(" ,.-:").rstrip()
    else:
        # 2. Тип занятия на отдельной строке
        type_idx = None
        for idx, line in enumerate(lines):
            token = line.upper().strip(".,;:")
            if token in LESSON_TYPES:
                type_idx = idx
                break

        if type_idx is not None:
            subject = " ".join(lines[:type_idx]).strip()
            lesson_type = normalize_lesson_type(lines[type_idx])
            teacher = ", ".join(lines[type_idx + 1 :]).strip()
        else:
            # 3. Тип занятия внутри строки (регистронезависимо для зачет/экзамен/консультация)
            m_type = re.search(
                r"(?<![А-Яа-яЁё])(ЛК|ПЗ|ЛАБ|СЕМ|КОНС|ЭКЗ|ЗАЧ|КР|зачет|зачёт|экзамен|консультация)(?![А-Яа-яЁё])",
                full_text,
                flags=re.IGNORECASE,
            )
            if m_type:
                raw_tok = m_type.group(1)
                # Для коротких 2-3 буквенных аббревиатур (ЛК/ПЗ/КР/ЗАЧ/ЭКЗ) требуем верхний регистр,
                # чтобы случайно не сработать на обычные слова; полные слова принимаем в любом регистре.
                if len(raw_tok) <= 3 and not raw_tok.isupper():
                    m_type = None

            if m_type:
                subject = full_text[: m_type.start()].strip(" ,-:")
                lesson_type = normalize_lesson_type(m_type.group(1))
                teacher = full_text[m_type.end() :].lstrip(" ,.-:").rstrip()
            else:
                # 4. Нет явного типа, но есть учёная степень/должность преподавателя — отделяем преподавателя
                m_teach = re.search(
                    r"(?<![А-Яа-яЁё])(Д-р\s|Канд\.|Профессор\b|Доцент\b|Ст\.\s*преподаватель\b|Преподаватель\b)",
                    full_text,
                )
                if m_teach and m_teach.start() > 2:
                    subject = full_text[: m_teach.start()].strip(" ,-:")
                    lesson_type = ""
                    teacher = full_text[m_teach.start() :].strip()
                else:
                    subject = full_text
                    lesson_type = ""
                    teacher = ""

    # Если 'с оценкой' попало в начало поля teacher после переноса строки — переносим в тип ДИФ.ЗАЧ
    if re.match(r"^с\s+оценкой\b", teacher, flags=re.IGNORECASE):
        teacher = re.sub(r"^с\s+оценкой[\s,.:;-]*", "", teacher, flags=re.IGNORECASE).strip()
        if lesson_type in ("ЗАЧЕТ", "ЗАЧ", ""):
            lesson_type = "ДИФ.ЗАЧ"

    subject = fix_spaced_letters(subject)
    teacher = fix_spaced_letters(teacher)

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

    lesson["subject"] = canonical_subject(lesson.get("subject", ""))
    lesson["teacher"] = canonical_teacher(lesson.get("teacher", ""))
    lesson["room"] = " / ".join(split_rooms(lesson.get("room")))

    group_data = schedule.setdefault(group_name, {})
    day_data = group_data.setdefault(iso_date, {"date": date_str, "weekday": weekday, "lessons": []})

    PROVENANCE.setdefault((group_name, iso_date, lesson.get("time", "")), []).append(
        f"{CURRENT_SOURCE}: {lesson['subject']} | {lesson.get('type', '')} | ауд. {lesson['room'] or '-'}"
    )

    current_pdf = CURRENT_SOURCE.split(", стр.")[0]
    lesson["_pdf"] = current_pdf

    for existing in day_data["lessons"]:
        same = (
            existing.get("time") == lesson.get("time")
            and text_key(existing.get("subject")) == text_key(lesson["subject"])
            and text_key(existing.get("teacher")) == text_key(lesson["teacher"])
        )
        types_ok = not existing.get("type") or not lesson.get("type") or existing["type"] == lesson["type"]
        if not (same and types_ok):
            continue
        existing["type"] = existing.get("type") or lesson.get("type", "")
        if existing.get("_pdf") == current_pdf:
            # Внутри одного PDF — это подгруппы, склеиваем аудитории
            rooms = split_rooms(existing.get("room"))
            rooms += [r for r in split_rooms(lesson["room"]) if r not in rooms]
            existing["room"] = " / ".join(sorted(rooms))
        elif lesson["room"]:
            # Пришла более свежая версия PDF — перезаписываем аудиторию
            existing["room"] = lesson["room"]
            existing["_pdf"] = current_pdf
        return 0

    day_data["lessons"].append(lesson)
    return 1


def resolve_grid(table_obj, table):
    """
    Разворачивает объединённые ячейки: в каждой позиции сетки лежит текст той ячейки,
    которая реально накрывает эту точку (иначе pdfplumber отдаёт None и пара теряется).
    """
    texts = {}
    for row_obj, row in zip(table_obj.rows, table):
        for bbox, text in zip(row_obj.cells, row):
            if bbox:
                texts[bbox] = text

    n_cols = max(len(r.cells) for r in table_obj.rows)
    col_x = [min(r.cells[i][0] for r in table_obj.rows if i < len(r.cells) and r.cells[i]) for i in range(n_cols)]
    col_edges = col_x + [table_obj.bbox[2]]
    centers = [(col_edges[i] + col_edges[i + 1]) / 2.0 for i in range(n_cols)]
    tops = [r.bbox[1] for r in table_obj.rows] + [table_obj.bbox[3]]

    grid, boxes, row_boxes = [], [], []
    for r in range(len(table_obj.rows)):
        y = (tops[r] + tops[r + 1]) / 2.0
        line = [
            next((b for b in texts if b[0] <= x <= b[2] and b[1] <= y <= b[3]), None)
            for x in centers
        ]
        boxes.append(line)
        grid.append([texts.get(b) if b else None for b in line])
        row_boxes.append((table_obj.bbox[0], tops[r], table_obj.bbox[2], tops[r + 1]))

    return SimpleNamespace(text=grid, boxes=boxes, row_boxes=row_boxes, centers=centers)


def safe_extract_table(tbl_obj: pdfplumber.table.Table) -> list[list[str | None]]:
    try:
        return tbl_obj.extract(x_tolerance_ratio=0.16)
    except TypeError:
        return tbl_obj.extract(x_tolerance=1.5)


def parse_horizontal_table(
    table: list[list[str | None]],
    header_idx: int,
    schedule: dict,
    ref_date: date | None = None,
    data_rows: list[list[str | None]] | None = None,
) -> int:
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
    for row in (data_rows or table)[header_idx + 1 :]:
        if date_col < len(row):
            found = parse_date_from_text(row[date_col], ref_date)
            if found:
                current_date = found

        if not current_date or group_col >= len(row):
            continue

        raw_group = re.sub(r"\s+", " ", (row[group_col] or "")).strip()
        if not raw_group or raw_group.lower() == "группа":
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


def resolve_next_weekday_date(prev_date_str: str, target_wd: int) -> str | None:
    try:
        prev_dt = datetime.strptime(prev_date_str, "%d.%m.%Y").date()
    except ValueError:
        return None
    diff = (target_wd - prev_dt.weekday()) % 7
    if diff == 0:
        diff = 7
    if 1 <= diff <= 6:
        return (prev_dt + timedelta(days=diff)).strftime("%d.%m.%Y")
    return None


def parse_vertical_table(
    page: pdfplumber.page.Page,
    table_obj: pdfplumber.table.Table,
    table: list[list[str | None]],
    header_idx: int,
    schedule: dict,
    ref_date: date | None = None,
    carry_state: dict | None = None,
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
        elif cell and col_idx > time_col and not text_key(cell).startswith(("ауд", "каб")):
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

    # 1. Собираем цельные (неразрезанные) объединённые ячейки колонки 'дн' с валидной датой
    merged_cell_dates: list[tuple[float, float, str]] = []
    for cell_bbox in table_obj.cells:
        cx0, ctop, cx1, cbottom = cell_bbox
        if abs(cx0 - day_x0) <= 6.0 and abs(cx1 - day_x1) <= 6.0 and ctop >= (header_bottom - 3.0):
            clusters, _ = extract_vertical_date_clusters(page, cell_bbox, ref_date)
            if len(clusters) == 1:
                merged_cell_dates.append((ctop, cbottom, clusters[0][2]))

    def find_merged_date(mid_y: float) -> str | None:
        for ctop, cbot, d_str in merged_cell_dates:
            if (ctop - 1.5) <= mid_y <= (cbot + 1.5):
                return d_str
        return None

    grid = resolve_grid(table_obj, table)

    # 2. Фильтруем валидные строки с парами (отбрасываем повторные шапки вроде 'Пара' / 'ОГБ-21-3')
    valid_entries: list[tuple] = []
    for r in range(header_idx + 1, len(table)):
        raw_row = grid.text[r]
        if time_col >= len(raw_row):
            continue
        time_str = normalize_time(raw_row[time_col])
        if not is_valid_time_slot(time_str):
            continue
        row_info = SimpleNamespace(
            bbox=grid.row_boxes[r], boxes=grid.boxes[r], time_box=grid.boxes[r][time_col]
        )
        valid_entries.append((raw_row, row_info, time_str, time_sort_key(time_str)))

    if not valid_entries:
        return 0

    # 3. ВСЕГДА разбиваем строки на дневные блоки:
    #    новый день начинается, когда время пары уменьшается/повторяется ИЛИ меняется дата в объединённой ячейке 'дн'.
    blocks: list[list[int]] = []
    for idx, (_, row_obj, _, t_key) in enumerate(valid_entries):
        mid_y = (row_obj.bbox[1] + row_obj.bbox[3]) / 2.0
        cur_merged = find_merged_date(mid_y)
        if idx == 0:
            blocks.append([idx])
        else:
            prev_row_obj = valid_entries[idx - 1][1]
            prev_t_key = valid_entries[idx - 1][3]
            prev_mid_y = (prev_row_obj.bbox[1] + prev_row_obj.bbox[3]) / 2.0
            prev_merged = find_merged_date(prev_mid_y)

            # Две строки подгрупп с общей (объединённой) ячейкой времени — это один слот, а не новый день
            time_reset = t_key <= prev_t_key and row_obj.time_box != prev_row_obj.time_box
            merged_changed = (cur_merged is not None) and (prev_merged is not None) and (cur_merged != prev_merged)
            if time_reset or merged_changed:
                blocks.append([idx])
            else:
                blocks[-1].append(idx)

    # 4. Для КАЖДОГО дневного блока определяем точную дату (читая всю вертикальную полосу блока целиком,
    #    чтобы разрезанные горизонтальными линиями даты склеились обратно!).
    last_date: str | None = carry_state.get("date") if carry_state else None
    last_time: tuple[int, int] | None = carry_state.get("time") if carry_state else None

    for blk_idx, blk in enumerate(blocks):
        b_top = valid_entries[blk[0]][1].bbox[1]
        b_bot = valid_entries[blk[-1]][1].bbox[3]

        # Проверяем, все ли строки блока уже однозначно покрыты merged_cell_dates
        row_dates: list[str | None] = []
        for idx in blk:
            row_obj = valid_entries[idx][1]
            mid_y = (row_obj.bbox[1] + row_obj.bbox[3]) / 2.0
            row_dates.append(find_merged_date(mid_y))

        if any(d is None for d in row_dates):
            # Читаем все символы в колонке 'дн' по всей высоте блока (игнорируя внутренние линии)
            clusters, raw_blk_text = extract_vertical_date_clusters(
                page, (day_x0, b_top, day_x1, b_bot), ref_date
            )
            if not clusters:
                # Небольшой допуск ±10pt на случай, если текст слегка вылез за границу строки
                clusters, raw_blk_text = extract_vertical_date_clusters(
                    page, (day_x0, b_top - 10.0, day_x1, b_bot + 10.0), ref_date
                )

            if len(clusters) == 1:
                row_dates = [clusters[0][2]] * len(blk)
            elif len(clusters) > 1:
                # В одном блоке оказалось 2+ даты (например, экзамены с 1 парой в день на разное время)
                assigned: list[str | None] = []
                for idx in blk:
                    row_obj = valid_entries[idx][1]
                    mid_y = (row_obj.bbox[1] + row_obj.bbox[3]) / 2.0
                    # Ищем кластер, перекрывающий строку, либо ближайший по Y-центру
                    best = min(
                        clusters,
                        key=lambda cl: 0.0 if (cl[0] - 2.0 <= mid_y <= cl[1] + 2.0) else abs(((cl[0] + cl[1]) / 2.0) - mid_y),
                    )
                    assigned.append(best[2])
                row_dates = assigned
            else:
                # Дату целиком не прочли — пробуем по подсказке дня недели ('втр'/'срд'...) от предыдущей даты
                wd_hint = extract_weekday_hint(raw_blk_text)
                inferred = resolve_next_weekday_date(last_date, wd_hint) if (last_date and wd_hint is not None) else None
                if inferred:
                    row_dates = [inferred] * len(blk)
                elif blk_idx == 0 and last_date and last_time and valid_entries[blk[0]][3] > last_time:
                    # Продолжение того же дня на следующей странице PDF
                    row_dates = [last_date] * len(blk)

        for local_i, idx in enumerate(blk):
            d_str = row_dates[local_i]
            if not d_str:
                continue

            row, row_info, time_str, t_key = valid_entries[idx]
            last_date = d_str
            last_time = t_key

            for group_name, subj_col, room_col in groups_cols:
                if subj_col >= len(row):
                    continue
                raw_subj = row[subj_col]
                if not raw_subj or not raw_subj.strip():
                    continue
                if fix_spaced_letters(re.sub(r"\s+", " ", raw_subj).strip()) == group_name:
                    continue

                # Потоковая лекция: ячейка тянется на несколько групп, аудитория — после последней из них
                cell_box = row_info.boxes[subj_col]
                covered = [g for g in groups_cols if cell_box and cell_box[0] <= grid.centers[g[1]] <= cell_box[2]]
                if covered:
                    room_col = covered[-1][2]
                if room_col is not None and cell_box and grid.centers[room_col] <= cell_box[2]:
                    room_col = None

                lesson, inline_room = parse_lesson_cell(raw_subj, extract_inline_room=(room_col is None))
                if not lesson:
                    continue

                room = inline_room
                if room_col is not None and room_col < len(row):
                    room = clean_room(row[room_col])

                lesson["time"] = time_str
                lesson["room"] = room
                added += add_lesson(schedule, group_name, d_str, lesson)

    if carry_state is not None:
        carry_state["date"] = last_date
        carry_state["time"] = last_time

    return added


def parse_pdf_with_gemini(pdf_bytes: bytes, source_url: str, schedule: dict) -> int:
    import os, re, base64, json, hashlib
    from datetime import datetime

    global CURRENT_SOURCE
    fname = unquote(source_url.split("/")[-1])
    CURRENT_SOURCE = f"{fname} OCR"

    # Папка кэша ocr_cache/ в корне репозитория
    repo_root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    cache_dir = os.path.join(repo_root, "ocr_cache")
    os.makedirs(cache_dir, exist_ok=True)

    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
    safe_name = re.sub(r"[^\w\-.]+", "_", os.path.splitext(fname)[0]).strip("_") or pdf_hash[:12]
    cache_path = os.path.join(cache_dir, f"{safe_name}.json")

    def save_to_schedule(items_list: list) -> int:
        count = 0
        for it in items_list:
            if not isinstance(it, dict):
                continue
            group = str(it.get("group", "")).strip()
            date_str = str(it.get("date", "")).strip()
            time_str = str(it.get("time", "")).strip()
            subject = str(it.get("subject", "")).strip()
            if not (group and date_str and time_str and subject):
                continue
            lesson = {
                "time": time_str,
                "subject": subject,
                "type": str(it.get("type", "")).strip(),
                "teacher": str(it.get("teacher", "")).strip(),
                "room": str(it.get("room", "")).strip(),
            }
            count += add_lesson(schedule, group, date_str, lesson)
        return count

    # 1. Проверяем кэш: если PDF уже распознан (или зафиксирован вручную), Gemini не вызываем
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if isinstance(cached, dict) and isinstance(cached.get("items"), list):
                if cached.get("locked") is True or cached.get("sha256") == pdf_hash:
                    print("(из кэша)", end=" ")
                    return save_to_schedule(cached["items"])
        except Exception as e:
            print(f"(ошибка чтения кэша {safe_name}.json: {e})", end=" ")
            return 0

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("(нет GEMINI_API_KEY)", end=" ")
        return 0

    b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
    known_groups = set(schedule.keys())
    lat_to_cyr = str.maketrans("ABEKMHOPCTXabekmhopctx", "АВЕКМНОРСТХавекмнорстх")

    def normalize_group(g: str) -> str:
        g = re.sub(r"\s+", "", g.strip()).translate(lat_to_cyr).upper()
        g = re.sub(r"^ОЗБ-", "ОЭБ-", g)
        if g not in known_groups:
            for kg in known_groups:
                if len(kg) == len(g) and sum(a != b for a, b in zip(kg, g)) == 1:
                    if re.sub(r"\D", "", kg) == re.sub(r"\D", "", g):
                        return kg
        return g

    def normalize_date(d: str) -> str:
        d = d.strip().replace("/", ".").replace("-", ".")
        m = re.match(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$", d)
        if m:
            return f"{int(m.group(3)):02d}.{int(m.group(2)):02d}.{m.group(1)}"
        m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", d)
        if m:
            yr = m.group(3)
            if len(yr) == 2:
                yr = "20" + yr
            return f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{yr}"
        return d

    def normalize_time(t: str) -> str:
        t = re.sub(r"\s+", "", t.strip()).replace(":", ".")
        m = re.match(r"^(\d{1,2})\.(\d{2})[-–—](\d{1,2})\.(\d{2})$", t)
        if m:
            return f"{int(m.group(1)):02d}.{m.group(2)}-{int(m.group(3)):02d}.{m.group(4)}"
        return t

    def sort_key(it: dict):
        d = it.get("date", "")
        try:
            iso = datetime.strptime(d, "%d.%m.%Y").strftime("%Y-%m-%d")
        except ValueError:
            iso = d
        return (it.get("group", ""), iso, it.get("time", ""), it.get("subject", ""))

    def clean_items(raw_items) -> list:
        if isinstance(raw_items, dict):
            for v in raw_items.values():
                if isinstance(v, list):
                    raw_items = v
                    break
        if not isinstance(raw_items, list):
            return []

        cleaned = []
        seen = set()
        for it in raw_items:
            if not isinstance(it, dict):
                continue
            group = normalize_group(str(it.get("group", "")))
            date_str = normalize_date(str(it.get("date", "")))
            time_str = normalize_time(str(it.get("time", "")))
            subject = re.sub(r"\s+", " ", str(it.get("subject", ""))).strip()
            if not (group and date_str and time_str and subject):
                continue

            ltype = str(it.get("type", "")).strip().upper()
            if ltype in ("113", "13", "ПЗ.", "П/З"):
                ltype = "ПЗ"
            elif ltype in ("ЛК.", "ЛЕК"):
                ltype = "ЛК"

            teacher = re.sub(r"\s+", " ", str(it.get("teacher", ""))).strip()
            room = re.sub(r"\s+", " ", str(it.get("room", ""))).strip()
            room = re.sub(r"(?i)спортз\s*ал|спортз\b", "Спортзал", room)

            key = (group, date_str, time_str, subject.lower(), room.lower())
            if key in seen:
                continue
            seen.add(key)

            cleaned.append({
                "group": group,
                "date": date_str,
                "time": time_str,
                "subject": subject,
                "type": ltype,
                "teacher": teacher,
                "room": room,
            })
        cleaned.sort(key=sort_key)
        return cleaned

    def validate_items(items: list) -> list:
        errors = []
        if not items:
            return ["пустой список пар"]

        slots = {}
        teachers = {}
        dates = set()
        empty_rooms = 0

        for it in items:
            g, d, t = it["group"], it["date"], it["time"]
            subj, teacher, room = it["subject"], it["teacher"], it["room"]
            subj_l, room_l = subj.lower(), room.lower()

            try:
                datetime.strptime(d, "%d.%m.%Y")
                dates.add(d)
            except ValueError:
                errors.append(f"кривая дата '{d}' у {g}")

            if not room:
                empty_rooms += 1

            if "физическ" in subj_l and room_l and "спорт" not in room_l and "дот" not in room_l:
                errors.append(f"{g} {d} {t}: физра в странной аудитории '{room}'")
            if "спорт" in room_l and "физическ" not in subj_l:
                errors.append(f"{g} {d} {t}: '{subj}' не может быть в '{room}'")

            slots.setdefault((g, d, t), set()).add(subj)

            if teacher and room_l:
                teachers.setdefault((d, t, teacher.lower()), set()).add(room)

        for (g, d, t), subjs in slots.items():
            if len(subjs) > 1 and not all("иностранн" in s.lower() for s in subjs):
                errors.append(f"{g} {d} {t}: 2 разных предмета в одном слоте ({'; '.join(sorted(subjs))})")

        for (d, t, tch), rooms in teachers.items():
            if len(rooms) > 1:
                errors.append(f"{d} {t}: преподаватель '{tch}' одновременно в разных ауд. ({', '.join(sorted(rooms))})")

        if len(items) >= 5 and empty_rooms > len(items) * 0.3:
            errors.append(f"у {empty_rooms} из {len(items)} пар пропущена аудитория")

        m = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})", fname)
        if m and (int(m.group(2)) - int(m.group(1)) >= 4) and len(dates) < 5:
            errors.append(f"найдено только {len(dates)} дней ({', '.join(sorted(dates))}) для недели {m.group(0)}")

        return errors

    def call_gemini(prompt_text: str):
        payload = {
            "contents": [{
                "parts": [
                    {"inlineData": {"mimeType": "application/pdf", "data": b64_pdf}},
                    {"text": prompt_text},
                ]
            }],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0,
                "thinkingConfig": {"thinkingBudget": 4096},
            },
        }
        for model in ("gemini-2.5-pro", "gemini-2.5-flash"):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            try:
                r = requests.post(url, json=payload, timeout=180)
                if r.status_code != 200:
                    print(f"({model}: HTTP {r.status_code})", end=" ")
                    continue
                parts_out = r.json()["candidates"][0]["content"]["parts"]
                raw = "".join(p.get("text", "") for p in parts_out if not p.get("thought")).strip()
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
                return clean_items(json.loads(raw))
            except Exception as e:
                print(f"({model}: {e})", end=" ")
        return None

    base_prompt = (
        "Перед тобой скан таблицы расписания университета.\n"
        "Извлеки ВСЕ пары для ВСЕХ групп и ВСЕХ дней (с понедельника по пятницу/субботу) в JSON-массив объектов с полями:\n"
        "group (например 'ОГБ-11-3', 'ОЭБ-11-1', 'ОЮБ-11-1', 'ОЮБ-11-2'), "
        "date (СТРОГО 'ДД.ММ.ГГГГ', например '21.12.2026'), "
        "time (СТРОГО 'ЧЧ.ММ-ЧЧ.ММ', например '08.30-10.00'), "
        "subject (название дисциплины), "
        "type ('ЛК', 'ПЗ', 'ЛАБ', 'ЗАЧЕТ', 'ЭКЗАМЕН', 'КОНС' или ''), "
        "teacher (преподаватель), "
        "room (аудитория или 'Спортзал' / 'ДОТ').\n\n"
        "СТРОГИЕ ПРАВИЛА:\n"
        "1) У каждой группы своя колонка пары и сразу справа от неё своя колонка аудитории. НЕ смешивай соседние колонки групп.\n"
        "2) Пустые ячейки пропускай. НЕ копируй пары из соседней группы или соседнего времени.\n"
        "3) 'Физическая подготовка' всегда в 'Спортзал', а другие предметы в 'Спортзал' не бывают.\n"
        "4) '113' или '13' в типе занятия — это 'ПЗ'. 'ОЗБ-11-1' не бывает, это 'ОЭБ-11-1'."
    )

    items = call_gemini(base_prompt)
    if items is None:
        return 0

    errors = validate_items(items)

    if errors:
        print(f"(проверка: {len(errors)} ош., перепроверяю...)", end=" ")
        fix_prompt = (
            base_prompt
            + "\n\nВ предыдущей попытке распознавания нашлись следующие ошибки:\n- "
            + "\n- ".join(errors[:15])
            + "\n\nПерепроверь проблемные ячейки и все дни строго по скану PDF и верни ПОЛНЫЙ исправленный JSON-массив.\n"
            + f"Предыдущий JSON:\n{json.dumps(items, ensure_ascii=False)}"
        )
        items2 = call_gemini(fix_prompt)
        if items2:
            errors2 = validate_items(items2)
            if len(errors2) <= len(errors):
                items, errors = items2, errors2

    if errors:
        print(f"\n  [!] ВНИМАНИЕ ({fname}) остались сомнения: " + " | ".join(errors[:5]))

    # 2. Сохраняем результат в ocr_cache/<имя>.json (отсортировано по группам и датам)
    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "source": fname,
                    "sha256": pdf_hash,
                    "locked": False,
                    "items": items,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception as e:
        print(f"(не удалось сохранить кэш: {e})", end=" ")

    return save_to_schedule(items)


def parse_pdf(pdf_bytes: bytes, source_url: str, schedule: dict, ref_date: date | None = None) -> int:
    added = 0
    carry_state: dict = {"date": None, "time": None}
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            global CURRENT_SOURCE
            CURRENT_SOURCE = f"{unquote(source_url.split('/')[-1])}, стр. {page.page_number}"
            table_objs = page.find_tables()
            for tbl_obj in table_objs:
                table = safe_extract_table(tbl_obj)
                if not table or len(table) < 2:
                    continue

                header_idx = None
                is_horizontal = False
                for i, row in enumerate(table[:5]):
                    # Только короткие ячейки: заголовок вроде '...дневной формы' не должен считаться шапкой
                    keys = [k for k in (text_key(c) for c in row) if 0 < len(k) <= 15]
                    has = lambda *words: any(w in k for k in keys for w in words)
                    if has("группа") and has("дата", "день"):
                        header_idx, is_horizontal = i, True
                        break
                    if has("пара", "время", "дата", "день") or any(k.startswith("дн") for k in keys):
                        header_idx = i
                        break

                if header_idx is None:
                    continue

                if is_horizontal:
                    added += parse_horizontal_table(
                        table, header_idx, schedule, ref_date=ref_date,
                        data_rows=resolve_grid(tbl_obj, table).text,
                    )
                else:
                    added += parse_vertical_table(
                        page,
                        tbl_obj,
                        table,
                        header_idx,
                        schedule,
                        ref_date=ref_date,
                        carry_state=carry_state,
                    )
    if added == 0:
        added += parse_pdf_with_gemini(pdf_bytes, source_url, schedule)
    return added


def main():
    argp = argparse.ArgumentParser(description="Парсер расписания БАГСУ")
    argp.add_argument("--output", default="schedule.json", help="Путь к выходному JSON")
    argp.add_argument("--pdf", nargs="+", help="Разобрать локальные PDF вместо скачивания с сайта")
    argp.add_argument("--allow-partial", action="store_true", help="Записать JSON, даже если часть PDF не загрузилась")
    args = argp.parse_args()

    errors: list[str] = []
    pdf_links = args.pdf or collect_pdf_links(errors)
    if not pdf_links:
        raise SystemExit("Не найдено ни одного PDF — оставляем старый schedule.json без изменений.")

    import hashlib

    schedule: dict = {}
    seen_hashes: set[str] = set()
    for i, url in enumerate(pdf_links, 1):
        filename = unquote(url.split("/")[-1].split("?")[0])
        print(f"[{i}/{len(pdf_links)}] Разбираю: {filename}", end=" ... ", flush=True)
        try:
            content = Path(url).read_bytes() if args.pdf else fetch(url, timeout=30).content
            file_hash = hashlib.md5(content).hexdigest()
            if file_hash in seen_hashes:
                print("дубликат (пропущен)")
                continue
            seen_hashes.add(file_hash)
            count = parse_pdf(content, url, schedule)
            print(f"+{count} пар")
        except Exception as e:
            errors.append(f"{filename}: {e}")
            print(f"ОШИБКА: {e}")
    if not schedule:
        raise SystemExit("Не удалось разобрать ни одной группы — отменяем перезапись schedule.json.")

    if errors and not args.allow_partial:
        raise SystemExit("Часть расписаний не загрузилась, schedule.json не меняем:\n  " + "\n  ".join(errors))

    print("\nСлоты, куда попало несколько записей (проверьте по PDF):")
    for (group, iso_date, slot), records in sorted(PROVENANCE.items()):
        if len(set(records)) > 1:
            print(f"  {group} {iso_date} {slot}\n    " + "\n    ".join(records))
    if UNKNOWN_SUBJECTS:
        print("\nНет в subjects.txt (добавьте в правильном написании):\n  " + "\n  ".join(sorted(UNKNOWN_SUBJECTS)))

    sorted_schedule = {}
    for group in sorted(schedule.keys()):
        sorted_days = {}
        for iso_date in sorted(schedule[group].keys()):
            day_info = schedule[group][iso_date]
            day_info["lessons"].sort(key=lambda x: time_sort_key(x.get("time", "")))
            for l in day_info["lessons"]:
                l.pop("_pdf", None)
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
    for check_group in ("ОЮБ-11-1", "ОГБ-11-3", "ОГБ-21-3"):
        if check_group in sorted_schedule:
            days_summary = ", ".join(
                f"{info['weekday']} {info['date'][:5]} ({len(info['lessons'])})"
                for info in sorted_schedule[check_group].values()
            )
            print(f"  Проверка {check_group}: {days_summary}")


if __name__ == "__main__":
    main()
