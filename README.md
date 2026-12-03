**Язык / Language:** **Русский** · [English](README_EN.md)

# ZeTer Screen Recorder

**ZeTer Screen Recorder** записывает экран и делает скриншоты в Windows. Можно захватить весь монитор или выбранную область, записать звук Windows и микрофон, приостановить запись и продолжить её в том же видео. Записью можно управлять горячими клавишами, не переключаясь на окно программы.

Скриншот можно выделить и разметить стрелками или рисунком прямо в приложении. Программа использует FFmpeg и поддерживает аппаратное кодирование NVIDIA NVENC. Если совместимой видеокарты нет, можно кодировать видео на процессоре.

## Скачать и запустить на Windows

> Windows-сборки помечены **Prerelease**: это предварительные версии для тестирования. Сборка в Releases может отличаться от текущих исходников.

Готовая программа записывает экран с микрофоном/системным звуком и создаёт скриншоты.

1. Откройте [GitHub Releases](https://github.com/zeter1/zeter-screen-recorder/releases) и разверните **Assets** у выбранной сборки.
2. Скачайте и запустите `ZeTer-Screen-Recorder.exe`.
3. Выберите область или монитор, звук и папку сохранения, затем начните запись.

Python, FFmpeg/ffprobe и Python-зависимости включены в EXE. Для NVIDIA NVENC нужна совместимая видеокарта NVIDIA; также предусмотрено программное CPU-кодирование. Перед важной записью проверьте короткий ролик с выбранными источниками звука.

GitHub Actions собирает EXE через PyInstaller и запускает регрессионные проверки и headless smoke-test собранной программы. Рядом опубликован `ZeTer-Screen-Recorder.sha256.txt`. Headless-проверка не подтверждает захват конкретного экрана/устройства, плавность или синхронизацию звука.

> Пока EXE не подписан коммерческим code-signing сертификатом, Windows SmartScreen может показать предупреждение для нового/редко скачиваемого файла.

## Скриншоты

| Запись экрана | Последние записи |
| --- | --- |
| [![Запись экрана](Docs/screenshots/01-screen-recording.png)](Docs/screenshots/01-screen-recording.png) | [![Последние записи](Docs/screenshots/02-recent-recordings.png)](Docs/screenshots/02-recent-recordings.png) |

| Настройки | О программе |
| --- | --- |
| [![Настройки](Docs/screenshots/03-settings.png)](Docs/screenshots/03-settings.png) | [![О программе](Docs/screenshots/04-about.png)](Docs/screenshots/04-about.png) |

## Что демонстрирует проект

- построение Windows screen-capture pipeline поверх FFmpeg и Desktop Duplication (`ddagrab`);
- работу с GPU-кодированием NVIDIA NVENC и CPU fallback;
- захват и синхронизацию нескольких источников аудио;
- WinAPI-интеграцию: глобальные hotkeys, Print Screen, tray и автозапуск;
- управление жизненным циклом FFmpeg и дочерних процессов при длительной записи;
- модульную архитектуру крупного Tkinter-приложения через специализированные mixin-модули;
- отдельную диагностику таймингов, плавности, аудиоустройств, команд FFmpeg и завершения процессов;
- автоматические структурные и регрессионные проверки через отдельные `verify_*.py`.

## Основные возможности

- запись экрана через FFmpeg Desktop Duplication (`ddagrab`) с резервным переходом на GDI;
- аппаратное кодирование NVIDIA NVENC и программное CPU-кодирование;
- захват микрофона и системного звука Windows;
- резервный CoreAudio loopback для системного звука;
- глобальные горячие клавиши и нативная обработка Print Screen;
- скриншот выделенной области по замороженному изображению рабочего стола;
- инструменты рисования и стрелок поверх скриншота;
- пауза и продолжение записи с последующей сборкой сегментов;
- предпросмотр веб-камеры;
- слой аннотаций;
- системный трей и автозапуск Windows;
- безопасное управление FFmpeg и очистка временных процессов;
- структурированные диагностические логи.

## Установка из исходников

### 1. Установите Python

Используйте актуальную x64-версию Python для Windows.

### 2. Установите FFmpeg

`ffmpeg.exe` и `ffprobe.exe` должны быть доступны через `PATH`.

### 3. Скачайте проект

```bash
git clone https://github.com/zeter1/zeter-screen-recorder.git
cd zeter-screen-recorder
```

### 4. Установите зависимости

```powershell
python -m pip install -r requirements.txt
```

## Запуск из исходников

```powershell
python "ZeTer Screen Recorder.py"
```

или:

```powershell
python main.py
```

## Как пользоваться

1. Запустите программу.
2. Выберите монитор или область, FPS, формат, кодирование и папку сохранения.
3. Настройте микрофон и системный звук.
4. При наличии NVIDIA GPU можно выбрать NVENC.
5. Начните запись кнопкой или глобальной горячей клавишей.
6. Во время записи используйте паузу, аннотации и другие инструменты.
7. Остановите запись — программа завершит FFmpeg, обработает сегменты и опубликует итоговый файл.
8. Для скриншота используйте Print Screen или назначенную горячую клавишу, затем выберите область и при необходимости добавьте рисунок или стрелку.

## Конвейер записи

```text
Desktop Duplication / ddagrab
→ кадры D3D11 в памяти GPU
→ временные метки по реальному времени
→ нормализация CFR
→ NVIDIA NVENC / CPU fallback
→ MP4 / MKV / AVI / MOV
```

## Архитектура

```text
main.py
ZeTer Screen Recorder.py
verify_project.py
verify_capture_recovery.py
verify_save_safety.py
verify_recording_publication.py
Docs/
screen_recorder/
├── app.py
├── shared.py
├── components/
│   ├── annotation_overlay.py
│   ├── audio_loopback.py
│   └── webcam_preview.py
└── mixins/
    ├── audio_devices.py
    ├── capture_commands.py
    ├── finalize.py
    ├── instant_buffer.py
    ├── problem_logs.py
    ├── processes.py
    ├── recording_control.py
    ├── recording_session.py
    ├── screenshots_hotkeys.py
    ├── segment_audio.py
    ├── settings.py
    ├── smoothness_diagnostics.py
    ├── timing.py
    ├── tray_startup.py
    └── ui.py
```

Класс приложения собирается из mixin-модулей, которые разделяют интерфейс, запись, аудио, FFmpeg-команды, скриншоты, диагностику и финализацию.

## Проверка проекта

```powershell
python -m compileall -q .
python verify_project.py
python verify_capture_recovery.py
python verify_save_safety.py
python verify_recording_publication.py
```

GitHub Actions выполняет эти проверки на Windows runner и проверяет наличие FFmpeg/FFprobe.

## Надёжность и диагностика

- контролируемое завершение дочерних процессов;
- тайм-ауты и проверка return code;
- recovery для части прерванных capture/finalization сценариев;
- защита уже созданного результата от небезопасной перезаписи;
- ограничение размера логов;
- очистка временных файлов;
- отдельная диагностика таймингов, плавности и аудиоустройств.

## Ограничения и уровень проверки

- проект предназначен для Windows;
- Desktop Duplication, NVENC, реальные мониторы, аудиоустройства, hotkeys и webcam требуют runtime-проверки на реальном Windows-компьютере;
- CI проверяет кодовые инварианты и FFmpeg-интеграцию, но не может полностью эмулировать конкретное оборудование пользователя;
- доступность `ddagrab`/NVENC зависит от FFmpeg, GPU и драйвера.

## Разработка с помощью ИИ

`AGENTS.md` и папка `Docs/` содержат архитектурные правила и процедуры проверки для ChatGPT/Codex. AI-generated изменения рассматриваются как предложения и проходят те же проверки, что и обычные изменения кода.

## Поддержка

- [Поддержка и диагностические данные](SUPPORT.md)
- [Security / privacy](SECURITY.md)
- Bug Report: `.github/ISSUE_TEMPLATE/bug_report.yml`

## Лицензия

Открытая лицензия в настоящий момент не предоставлена. Репозиторий опубликован для портфолио и ознакомления с исходным кодом.

## Контакты для связи:

- [zeter11@gmail.com](mailto:zeter11@gmail.com)
- [https://t.me/zeter1](https://t.me/zeter1)
- [https://www.linkedin.com/in/zeter/](https://www.linkedin.com/in/zeter/)
- [https://www.facebook.com/zeter1](https://www.facebook.com/zeter1)
- [https://vk.ru/zeter1](https://vk.ru/zeter1)
- [https://www.instagram.com/zeter1992/](https://www.instagram.com/zeter1992/)
- [https://tenchat.ru/zeter](https://tenchat.ru/zeter)
- [https://x.com/zeter1](https://x.com/zeter1)
- [https://www.threads.com/@zeter1992](https://www.threads.com/@zeter1992)
- [https://ok.ru/zeter1](https://ok.ru/zeter1)
- [https://t.me/zeterchat](https://t.me/zeterchat) - Telegram-группа для общения
- [https://dkoles.com/](https://dkoles.com/) - сайт.
