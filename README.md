# ZeTer Screen Recorder

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Docs/branding/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="Docs/branding/banner-light.svg">
  <img alt="ZeTer Screen Recorder — фирменный баннер с символом записи и звуковой волной" src="Docs/branding/banner-light.svg" width="960">
</picture>

**Записывайте экран. Объясняйте наглядно. Делитесь результатом.**

ZeTer Screen Recorder — переносимое приложение для Windows, которое объединяет запись экрана со звуком, скриншоты с разметкой и обработку готового видео. Подходит для видеоинструкций, демонстраций программ и фиксации ошибок.

**Русский** · [English](README_EN.md)

[![Windows x64](https://img.shields.io/badge/Windows-x64-64748b?style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/releases)
[![Validate project](https://github.com/zeter1/zeter-screen-recorder/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/zeter1/zeter-screen-recorder/actions/workflows/validate.yml)

**[Скачать EXE · Windows x64](https://github.com/zeter1/zeter-screen-recorder/releases/latest/download/ZeTer-Screen-Recorder.exe)** · [Все релизы](https://github.com/zeter1/zeter-screen-recorder/releases) · [История изменений](CHANGELOG.md) · [Сообщить об ошибке](https://github.com/zeter1/zeter-screen-recorder/issues/new/choose)

[Быстрый старт](#quick-start) · [Возможности](#features) · [Интерфейс](#screenshots) · [Горячие клавиши](#hotkeys) · [Устранение неполадок](#troubleshooting) · [Разработка](#development) · [Поддержка](#support)

<a id="quick-start"></a>

## Быстрый старт

Переносимая сборка · Python и FFmpeg уже включены.

1. Скачайте `ZeTer-Screen-Recorder.exe` из [последнего стабильного релиза](https://github.com/zeter1/zeter-screen-recorder/releases/latest) (Assets). Устанавливать Python и FFmpeg отдельно не нужно.
2. Запустите EXE из доступной для записи папки. На вкладке «Запись экрана» выберите монитор или область, источники звука и папку сохранения.
3. Нажмите «Проверить звук», затем «Начать запись». Для паузы и завершения используйте кнопки или горячие клавиши.
4. Дождитесь сохранения видео. Откройте результат или найдите его на вкладке «Последние записи».

> **Важно:** приложение рассчитано на Windows x64 (основная среда разработки — Windows 11). Для NVENC требуется совместимая видеокарта NVIDIA и драйвер. Если NVENC недоступен, выберите CPU x264/x265; при проблемах с Desktop Duplication попробуйте режим GDI. Перед важной записью сделайте короткую проверку видео и обоих источников звука, если они нужны.

Стабильный релиз и текущий исходный код могут отличаться. Сборки с пометкой **Pre-release** предназначены для тестирования. EXE не подписан коммерческим сертификатом: SmartScreen может предупредить о новом или редко скачиваемом файле. Скачивайте файлы из официального репозитория.

<details>
<summary>Проверить SHA-256 скачанного EXE</summary>

Скачайте также [файл контрольной суммы](https://github.com/zeter1/zeter-screen-recorder/releases/latest/download/ZeTer-Screen-Recorder.sha256.txt) из того же релиза. В PowerShell, в папке скачивания:

```powershell
Get-FileHash -Algorithm SHA256 .\ZeTer-Screen-Recorder.exe
Get-Content .\ZeTer-Screen-Recorder.sha256.txt
```

Сравните полученный хеш с полем `sha256=` в файле. Совпадение подтверждает целостность относительно опубликованной суммы, но не заменяет цифровую подпись.

</details>

<a id="features"></a>

## Возможности

### Для каких задач

| Сценарий | Что пригодится |
| --- | --- |
| Видеоинструкция | Микрофон, подсветка курсора, аннотации и предпросмотр камеры |
| Демонстрация программы | Захват отдельной области, системный звук, пауза и продолжение |
| Сообщение об ошибке | Короткая запись или скриншот со стрелками; диагностические журналы при необходимости |

### Основные инструменты

| Подсистема | Что умеет |
| --- | --- |
| Захват экрана | Монитор или область; FFmpeg Desktop Duplication (`ddagrab`), автоматический режим с GDI fallback или GDI вручную |
| Кодирование | NVIDIA NVENC H.264/H.265 (HEVC), CPU x264/x265; профили качества, FPS и битрейт |
| Видео | MP4, MKV, AVI, MOV; пауза и продолжение со сборкой сегментов в итоговый файл |
| Звук | Микрофон и системный звук Windows, проверка уровней; резервный CoreAudio loopback |
| Скриншоты | Выбор области на замороженном изображении рабочего стола, стрелки и рисование, копирование в буфер обмена |
| Управление | Настраиваемые глобальные горячие клавиши, плавающая панель, отсчёт перед стартом, автоостановка, трей и автозапуск |
| Настройки | Профили качества, поиск параметров, оценка размера записи, видимость, размер и подсветка курсора |
| Дополнительно | Аннотации поверх экрана, предпросмотр веб-камеры |
| Последние записи | История, открытие видео и папки, скрытие записи из списка без удаления, удаление через корзину |
| Обработка результата | Обрезка начала/конца, точная обрезка с экспортом H.264/AAC MP4, создание GIF без перезаписи исходного видео |
| Диагностика | Журналы FFmpeg, таймингов, плавности, аудио и завершения процессов |

<a id="screenshots"></a>

## Интерфейс программы

[![Главное окно ZeTer Screen Recorder v104: выбор монитора или области, источники звука и управление записью](Docs/screenshots/01-screen-recording.png)](Docs/screenshots/01-screen-recording.png)

*Главное окно v104 — выберите, что записать, проверьте звук и начните запись.*

| Последние записи | Настройки |
| --- | --- |
| [![История и действия с видео](Docs/screenshots/02-recent-recordings.png)](Docs/screenshots/02-recent-recordings.png) | [![Настройки качества и управления](Docs/screenshots/03-settings.png)](Docs/screenshots/03-settings.png) |

**О программе** — версия приложения и контакты разработчика.

[![Вкладка «О программе»](Docs/screenshots/04-about.png)](Docs/screenshots/04-about.png)

*Скриншоты v104. Нажмите на изображение, чтобы увеличить.*

<a id="hotkeys"></a>

## Горячие клавиши

Значения по умолчанию для новой конфигурации; их можно изменить в настройках.

| Действие | Клавиша |
| --- | --- |
| Старт / стоп записи | `Ctrl+Shift+R` |
| Пауза / продолжение | `Ctrl+Alt+P` |
| Скриншот области | `F10` |

Также реализована нативная обработка Print Screen при соответствующей настройке. Если сочетание конфликтует с другим приложением, измените его в настройках.

### Как сделать скриншот

Нажмите `F10` (или назначенную клавишу), выделите область на замороженном изображении экрана, при необходимости добавьте рисунок или стрелку и скопируйте снимок в буфер обмена. Вставьте его через `Ctrl+V` в подходящее приложение.

### Как обработать видео

После сохранения откройте «Последние записи». В меню дополнительных действий карточки последнего видео выберите нужный инструмент.

| Инструмент | Когда использовать |
| --- | --- |
| Быстрая обрезка | Убрать начало или конец без перекодирования; точность зависит от ключевых кадров |
| Точная обрезка (MP4) | Обрезать ближе к указанному времени; видео перекодируется в H.264, звук — в AAC, если он присутствует |
| GIF | Создать короткую анимацию для демонстрации; формат GIF не содержит звука |

При экспорте создаётся отдельный файл, исходная запись не перезаписывается. Точная обрезка ограничена дискретностью кадров и аудиосэмплов. Подробнее: [контракт экспорта](Docs/contracts/export.md).

<a id="troubleshooting"></a>

## Если что-то не работает

| Симптом | Что проверить |
| --- | --- |
| Нет изображения или захват прерывается | Выбранный монитор/область, драйвер GPU, доступность `ddagrab`; попробуйте GDI |
| Не работает NVENC | Совместимость GPU и FFmpeg, драйвер; попробуйте CPU x264 |
| Нет звука | Включены ли нужные источники, верно ли выбраны устройства; проверьте короткую запись |
| Не сохраняется видео | Доступность папки, свободное место; дождитесь финализации и изучите журнал |
| Рывки или рассинхронизация | Снизьте FPS/нагрузку, проверьте частоту монитора; соберите диагностический отчёт |

Подробности: [устранение неполадок](Docs/08_TROUBLESHOOTING.md), [известные ограничения](Docs/KNOWN_ISSUES.md), [поддержка](SUPPORT.md).

<a id="development"></a>

## Запуск из исходников

Понадобятся Git, Python x64 (CI проверяет 3.12 и 3.13), FFmpeg и FFprobe для Windows в `PATH`. Ниже — изолированное окружение Python 3.13 с зафиксированными версиями зависимостей.

```powershell
git clone https://github.com/zeter1/zeter-screen-recorder.git
cd zeter-screen-recorder
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints-win-py313.txt
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe main.py
```

Альтернативная точка входа: `python "ZeTer Screen Recorder.py"` (в активированном окружении). Для Python 3.12 создайте окружение соответствующей версии и установите `requirements.txt` без constraints для 3.13.

## Как устроен проект

Python, Tkinter/ttk, FFmpeg/FFprobe, WinAPI, NVIDIA NVENC; Pillow, NumPy, OpenCV, pystray и другие зависимости перечислены в [requirements.txt](requirements.txt).

```mermaid
flowchart TD
    V["Экран / выбранная область"] --> B["FFmpeg: ddagrab или gdigrab"]
    B --> T["Видеокадры и временная шкала"]
    T --> E["NVENC или CPU x264/x265"]
    E --> S["Сегменты записи"]
    A["Микрофон / системный звук"] --> L["FFmpeg или CoreAudio loopback"]
    L --> S
    S --> F["Проверка и финализация"]
    F --> O["MP4 / MKV / AVI / MOV"]
```

Схема показывает общий путь медиа: экран → кодирование → сегменты; микрофон и системный звук обрабатываются параллельно. FFmpeg смешивает звук при записи либо подключает сохранённый WAV при CoreAudio fallback. После остановки выполняются проверка и финализация.

Это упрощённая схема: основной оптимизированный путь использует `ddagrab + NVENC` с временными метками по реальному времени; аудио и восстановление сегментов имеют отдельные контракты. DXcam в текущей конфигурации отключён.

| Где искать | Назначение |
| --- | --- |
| [main.py](main.py), [screen_recorder/app.py](screen_recorder/app.py) | Вход и композиция приложения |
| [screen_recorder/shared.py](screen_recorder/shared.py) | Константы, параметры и пути |
| [screen_recorder/mixins/](screen_recorder/mixins/) | Интерфейс, захват, FFmpeg, аудио, управление записью, финализация |
| [screen_recorder/components/](screen_recorder/components/) | Аннотации, предпросмотр камеры, аудиокомпоненты и UI |
| [screen_recorder/recording_state.py](screen_recorder/recording_state.py), [recording_files.py](screen_recorder/recording_files.py) | Состояние и файлы записи |
| [screen_recorder/gui_dispatch.py](screen_recorder/gui_dispatch.py), [background_jobs.py](screen_recorder/background_jobs.py) | Доставка результатов в GUI и фоновые задачи |
| [screen_recorder/media_export.py](screen_recorder/media_export.py), [history_repository.py](screen_recorder/history_repository.py) | Экспорт и история |
| [scripts/](scripts/), [tests/](tests/) | Сборка, проверки и регрессии |
| [Docs/](Docs/README.md) | Архитектурные контракты и инструкции |

### Инженерные решения

- **Видеоконвейер:** один механизм CFR, временные метки по реальному времени и отсутствие `hwdownload` в оптимизированной связке `ddagrab + NVENC`.
- **Отзывчивость UI:** операции захвата, экспорта и диагностики отделяются от Tk-потока; результаты передаются через управляемую доставку.
- **Сохранность данных:** сегменты, контролируемая финализация, защита исходных файлов и атомарная запись настроек/истории.
- **Восстановление:** предусмотрены отдельные сценарии обработки сбоев захвата; пропущенный при сбое звук восстановить невозможно.

## Проверки и сборка EXE

В окружении Python 3.13 из предыдущего раздела:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c constraints-win-py313.txt
.\.venv\Scripts\python.exe scripts/check_docs.py
.\.venv\Scripts\python.exe scripts/check_architecture.py
.\.venv\Scripts\python.exe scripts/generate_code_map.py --check
.\.venv\Scripts\python.exe scripts/audit_silent_exceptions.py --check
.\.venv\Scripts\python.exe scripts/check_project.py --full --coverage
```

GitHub Actions запускает проверки на Windows с Python 3.12 и 3.13. Сборка через PyInstaller включает Python, зависимости, FFmpeg/FFprobe и встроенные исходники, а скрипт выполняет headless smoke-test и вычисляет SHA-256.

Для локальной сборки используйте **отдельную свежую копию исходников**: скрипт очищает `build/` и `dist/`. После подготовки окружения:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller -c constraints-win-py313.txt
.\.venv\Scripts\Activate.ps1
.\scripts\build_windows_exe.ps1
```

Результат: `dist/ZeTer-Screen-Recorder.exe` и `dist/ZeTer-Screen-Recorder.sha256.txt`. См. [воспроизводимость сборки](Docs/BUILD_REPRODUCIBILITY.md).

**Границы проверок:** CI, синтетические и headless тесты не доказывают качество захвата реальных мониторов, звук конкретных устройств, NVENC, плавность, DPI, hotplug и длительную запись. Для этого предусмотрена отдельная [матрица тестирования](Docs/TEST_MATRIX.md) и [аппаратная QA](Docs/HARDWARE_QA.md).

## Документация для разработчиков

Навигация обоих README использует одинаковые явные якоря `<a id="..."></a>`. `scripts/check_docs.py` проверяет их наличие, уникальность и соответствие между языковыми версиями. Регрессионная проверка: `python scripts/check_project.py --test verify_docs_navigation.py`.

- [Обзор проекта](Docs/01_PROJECT_OVERVIEW.md) · [Карта кода](Docs/generated/CODE_MAP.md)
- [Видеоконвейер](Docs/03_RECORDING_PIPELINE.md) · [Аудиоконвейер](Docs/04_AUDIO_PIPELINE.md)
- [Потоки и процессы](Docs/05_THREADING_AND_PROCESSES.md) · [Диагностика](Docs/06_DIAGNOSTICS_AND_LOGS.md)
- [Разработка и тестирование](Docs/07_DEVELOPMENT_AND_TESTING.md) · [Чек-лист релиза](Docs/09_RELEASE_CHECKLIST.md)
- [AGENTS.md](AGENTS.md) · [Маршрутизатор задач ИИ](Docs/AI_TASK_ROUTER.md) — обязательные правила для ChatGPT/Codex и разработчиков.

<a id="support"></a>

## Поддержка, конфиденциальность и лицензия

- [Создать issue](https://github.com/zeter1/zeter-screen-recorder/issues/new/choose) — укажите версию, Windows, GPU, настройки записи и шаги воспроизведения.
- [SUPPORT.md](SUPPORT.md) — какие данные нужны для диагностики.
- [SECURITY.md](SECURITY.md) — как сообщить об уязвимости и защитить личные данные. Перед публикацией логов удалите личные пути, сведения об устройствах и чувствительные данные; не публикуйте приватные записи.

Записи, снимки и логи могут содержать конфиденциальную информацию. Снимок попадает в системный буфер обмена; проверьте содержимое перед вставкой или отправкой.

Исходный код доступен для ознакомления и портфолио. Открытая лицензия не предоставлена; публичность репозитория не означает разрешение на свободное распространение или переработку.

## Контакты для связи

Дмитрий Колесниченко · [GitHub](https://github.com/zeter1) · [Логотип SVG](Docs/branding/logo.svg)

- [Email](mailto:zeter11@gmail.com) · [Telegram](https://t.me/zeter1) · [Telegram-группа](https://t.me/zeterchat) · [Сайт](https://dkoles.com/)
- [LinkedIn](https://www.linkedin.com/in/zeter/) · [Facebook](https://www.facebook.com/zeter1) · [VK](https://vk.ru/zeter1) · [Instagram](https://www.instagram.com/zeter1992/) · [TenChat](https://tenchat.ru/zeter) · [X](https://x.com/zeter1) · [Threads](https://www.threads.com/@zeter1992) · [OK](https://ok.ru/zeter1)
