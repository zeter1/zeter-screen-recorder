# 02. Карта кода и архитектура

## Автоматический индекс

v63: history_scan.py (disk worker), frame_analysis.py (pure cadence), components/capture_palette.py (Tk-only), packaging_gui_smoke.py (изолированный smoke). [EXCEPTION_MAP](generated/EXCEPTION_MAP.md) — статическая triage-карта except/pass.

В v62 добавлены history_repository, settings_model, process_contracts, diagnostic_analysis, diagnostic_views, diagnostic_reports, region_geometry и hotkey_rules. Старые методы остаются в фасадах. Используй [AI_TASK_ROUTER](AI_TASK_ROUTER.md) и [generated/CODE_MAP.md](generated/CODE_MAP.md).

[generated/CODE_MAP.md](generated/CODE_MAP.md) и source_index.json содержат актуальные сигнатуры, строки, нормализованные UTF-8/LF хеши, прямые self-вызовы и MRO. Генератор не импортирует приложение. Ограничения AST описаны в индексе; динамические вызовы проверяй вручную.
Новые чистые модули: source_inventory.py (runtime inventory), media_export.py (VideoMetadata/trim command), diagnostic_rules.py (классификация нагрузки и движения). Публичные mixin-методы остаются совместимыми.

## Разделение GUI v61

| Facade | Выделенный модуль | Назначение |
|---|---|---|
| ui.py / UiMixin | ui_recordings.py / RecordingsUiMixin | История, карточка результата, действия с файлами |
| ui.py / UiMixin | ui_settings.py / SettingsUiMixin | Страница настроек, поиск, профили, формы |
| instant_buffer.py / InstantBufferMixin | capture_region_ui.py / CaptureRegionUiMixin | Выбор области и нормализация координат |
| instant_buffer.py / InstantBufferMixin | capture_overlays.py / CaptureOverlaysMixin | Оверлеи клавиш и курсора |
| recording_control.py | recording_state.py | Неизменяемый снимок флагов и guards паузы |

Сохранены фасады, сигнатуры и имена всех перенесённых методов; 91 тело метода совпало по AST. MRO в generated index теперь вычисляется C3 для именованных классов проекта, а не только по прямым базам. Новые классы не имеют собственного конструктора. При изменении истории записи мокать RECENT_RECORDINGS_PATH в ui_recordings, не в ui.

## Общая схема

Главный класс собирается через множественное наследование:

```python
class ScreenRecorderProWin11(
    UiMixin,
    FileToolsMixin,
    SettingsMixin,
    WebcamDevicesMixin,
    AudioDevicesMixin,
    ProcessMixin,
    ProblemLogsMixin,
    FfmpegSupportMixin,
    InstantBufferMixin,
    RecordingSessionMixin,
    SegmentAudioMixin,
    CaptureCommandsMixin,
    DxcamCaptureMixin,
    RecordingControlMixin,
    TimingMixin,
    SmoothnessDiagnosticsMixin,
    FinalizeMixin,
    OverlayControlsMixin,
    TimerStateMixin,
    ScreenshotsHotkeysMixin,
    TrayStartupMixin,
    LifecycleMixin,
):
    ...
```

`ScreenRecorderProWin11.__init__` создаёт почти всё общее состояние. Mixin-классы используют это состояние через `self`.

## Важное следствие mixin-архитектуры

Метод в одном mixin может вызывать метод из другого mixin и использовать поля, созданные в `app.py`.

Перед изменением или переносом метода обязательно:

```powershell
rg "имя_метода" .
rg "self\.имя_поля" screen_recorder
```

Не добавляй отдельный `__init__` в mixin без явного вызова из главного класса.

## Корневые файлы

| Файл | Ответственность |
|---|---|
| `ZeTer Screen Recorder.py` | Совместимый launcher. Не удалять. |
| `main.py` | Single instance, Tk root, mainloop, аварийное завершение процессов. |
| `verify_project.py` | Автоматическая компиляция, импорт и регрессионные проверки. |
| `requirements.txt` | Python-зависимости. |
| `.gitignore` | Исключение логов, настроек, временных файлов и сборок. |

## Пакет `screen_recorder`

### `screen_recorder/shared.py`

Содержит:

- общие импорты;
- опциональные зависимости и флаги доступности;
- `APP_NAME`, `APP_BUILD`, `DIAGNOSTIC_SCHEMA`;
- названия устройств и списки режимов;
- пути `APP_DIR`, `DATA_DIR`, `LOGS_DIR`, `TEMP_RECORDINGS_DIR`;
- `SingleInstanceGuard`;
- атомарную запись текста;
- нормализацию битрейта, FPS и размеров;
- определение герцовки и числа мониторов;
- сбор объединённого снимка модульных исходников.

Это import-hub проекта. Рефакторинг `shared.py` затрагивает почти все файлы.

### `screen_recorder/app.py`

Содержит:

- MRO главного класса;
- общие константы класса;
- всё состояние текущего процесса и записи;
- создание Tkinter-переменных;
- запуск UI, трея, аудиометров, горячих клавиш и фоновой подготовки.

Новые поля общего состояния обычно добавляются сюда.

## Компоненты

### `components/audio_loopback.py`

`WasapiLoopbackWaveRecorder` — нативная запись системного звука Windows через CoreAudio loopback, когда FFmpeg не поддерживает WASAPI.

Критические функции:

- COM/CoreAudio инициализация;
- чтение пакетов;
- преобразование в PCM16 stereo;
- добивка тишины по реальным часам;
- гарантированное закрытие WAV и COM-объектов.

### `components/webcam_preview.py`

`WebcamPreviewWindow`:

- отдельное поверхностное окно вебкамеры;
- OpenCV как основной путь;
- FFmpeg rawvideo как fallback;
- очередь последнего кадра;
- изменение размера и полноэкранный режим.

### `components/annotation_overlay.py`

`AnnotationOverlay`:

- плавающий индикатор;
- панель записи/паузы/стопа;
- выбор области;
- рисование поверх экрана;
- управление геометрией и topmost;
- запрет вызовов Tkinter из фонового потока.

## Mixin-модули

| Модуль | Основные задачи и методы |
|---|---|
| `ui.py` | Главное окно, элементы управления и фасад UI. |
| `ui_settings.py` | Страница настроек, поиск и формы. |
| `ui_recordings.py` | История и карточка записей. |
| `file_tools.py` | Открытие файлов/папок, GIF, обрезка, ffprobe duration. |
| `settings.py` | Чтение, миграция, backup и атомарное сохранение настроек. |
| `webcam_devices.py` | Поиск и выбор DirectShow-вебкамер. |
| `audio_devices.py` | DShow/WASAPI-устройства, default endpoints, аудиометры. |
| `processes.py` | Managed subprocess, watchdog, завершение дерева процессов. |
| `problem_logs.py` | Логи запуска и сессии, файлы 00–15, traceback. |
| `ffmpeg_support.py` | Проверка FFmpeg, кодеров, фильтров, backend и temp root. |
| `instant_buffer.py` | Фоновая подготовка, буфер DXcam, место на диске и отсчёт. |
| `capture_region_ui.py` | Выбор области и Canvas-панель пометок скриншота. |
| `capture_overlays.py` | Оверлеи клавиш и курсора. |
| `recording_session.py` | `start_recording`, старт сегмента, запуск FFmpeg. |
| `segment_audio.py` | Источники аудио, CoreAudio fallback, mux и A/V alignment. |
| `capture_commands.py` | Геометрия, ddagrab, crop, FPS, фильтры, кодеры, команды. |
| `dxcam_capture.py` | Отключённый DXcam-контур и raw frame обработка. |
| `recording_control.py` | Пауза, resume, stop, validation, cleanup. |
| `timing.py` | Анализ PTS/DTS, packet cadence, FPS и drift. |
| `smoothness_diagnostics.py` | FFmpeg progress, нагрузка, GPU, визуальный cadence, AI report. |
| `finalize.py` | Проверка сегментов текущей записи, склейка и подготовка итогового файла. |
| `overlay_controls.py` | Плавающая панель, область, webcam overlay, key overlay. |
| `timer_state.py` | Таймер записи и GUI-состояния. |
| `screenshots_hotkeys.py` | Замороженный кадр, карандаш/стрелки, обрезка, clipboard и горячие клавиши. |
| `tray_startup.py` | Трей, Run registry и автозапуск. |
| `lifecycle.py` | Безопасное закрытие приложения. |

## Куда вносить типовые изменения

| Запрос | Основной файл | Часто связанные файлы |
|---|---|---|
| Изменить FPS/плавность | `capture_commands.py` | `timing.py`, `smoothness_diagnostics.py`, `verify_project.py` |
| Ошибка старта FFmpeg | `recording_session.py` | `ffmpeg_support.py`, `processes.py`, `problem_logs.py` |
| Пауза/стоп/сохранение | `recording_control.py` | `finalize.py`, `segment_audio.py` |
| Нет системного звука | `audio_devices.py`, `segment_audio.py` | `audio_loopback.py`, `ffmpeg_support.py` |
| Ошибка в настройках | `settings.py` | `ui_settings.py`, `ui.py`, `shared.py` |
| Зависает интерфейс | профильный UI/mixin | `processes.py`, `app.py` |
| Остаётся ffmpeg.exe | `processes.py`, `lifecycle.py` | `main.py`, `recording_control.py` |
| Плохие/неполные логи | `problem_logs.py` | `smoothness_diagnostics.py`, `timing.py` |
| Трей/автозапуск | `tray_startup.py` | `main.py`, `shared.py` |
| Скриншот | `screenshots_hotkeys.py` | `capture_region_ui.py`, `tray_startup.py` |

## Известный архитектурный долг

- `shared.py` импортируется через wildcard почти всеми mixin-файлами.
- Главный объект содержит большое общее состояние.
- Некоторые зависимости между mixin не выражены типами или интерфейсами.
- Полный автоматический gate — `scripts/check_project.py --full`; аппаратный smoke test отдельно. См. [матрицу](TEST_MATRIX.md).

Не исправляй весь архитектурный долг во время локальной функциональной задачи.
