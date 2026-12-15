# Расписание Академии (БАГСУ)

Android-приложение и автопарсер расписания занятий с сайта `bagsurb.ru`.

## Структура репозитория
- `parser/` — Python-парсер PDF-расписаний.
- `android/` — Android-приложение на Kotlin + Jetpack Compose.
- `schedule.json` — актуальная база расписания по всем группам.
- `.github/workflows/update_schedule.yml` — автообновление `schedule.json` каждые 3 часа.
- `.github/workflows/build_apk.yml` — облачная сборка `.apk` при каждом обновлении папки `android/`.

## Обратная связь
- Telegram: [@keoned](https://t.me/keoned)
- Email: `keoned.biz@gmail.com`
