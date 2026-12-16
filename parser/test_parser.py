"""Быстрые проверки нормализации: python -m unittest discover -s parser"""
import unittest

import parser as p


class NormalizationTest(unittest.TestCase):
    def test_broken_and_glued_subjects(self):
        for raw in ("Иностранныйязык", "Иностранный язык"):
            self.assertEqual(p.canonical_subject(raw), "Иностранный язык")
        self.assertEqual(p.canonical_subject("Физическ ая подготовка"), "Физическая подготовка")
        self.assertEqual(p.canonical_subject("У г оловный процесс"), "Уголовный процесс")

    def test_teacher(self):
        self.assertEqual(p.canonical_teacher("К а нд. п е д. наук Забиху ллин Ф.З."), "Канд.пед.наук Забихуллин Ф.З.")
        self.assertEqual(p.canonical_teacher("Д - рфилол. наук Салихова Э.А."), "Д-р филол.наук Салихова Э.А.")

    def test_types(self):
        for raw, expected in (("П З", "ПЗ"), ("Л К", "ЛК"), ("з а ч ет", "ЗАЧЕТ"), ("Зачетсоценкой", "ДИФ.ЗАЧ"),
                              ("ДИФ. ЗАЧ", "ДИФ.ЗАЧ"), ("Э К З А М Е Н", "ЭКЗАМЕН")):
            lesson, _ = p.parse_lesson_cell(f"Трудовое право\n{raw}")
            self.assertEqual(lesson["type"], expected, raw)

    def test_subgroups_are_merged(self):
        schedule = {}
        for room in ("413", "209", "413"):
            p.add_lesson(schedule, "ОЮБ-11-1", "17.12.2026", {
                "subject": "Иностранныйязык", "type": "ПЗ", "teacher": "Преподаватель Кривошеина М.А.",
                "time": "10.10-11.40", "room": room,
            })
        lessons = schedule["ОЮБ-11-1"]["2026-12-17"]["lessons"]
        self.assertEqual(len(lessons), 1)
        self.assertEqual(lessons[0]["room"], "209 / 413")

    def test_rooms_and_dates(self):
        self.assertEqual(p.clean_room("413\n209"), "413 / 209")
        self.assertIsNone(p.parse_date_from_text("1 магистратура"))


if __name__ == "__main__":
    unittest.main()
