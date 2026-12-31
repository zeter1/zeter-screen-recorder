# AGENTS.md — ZeTer Screen Recorder

Главный контракт для ИИ и разработчика. Windows / Python / Tkinter / FFmpeg. Отвечай по-русски. Не ломай стабильную запись ради косметики.

## Быстрый вход (обязательно)

1. Проверь git status и текущий APP_BUILD в screen_recorder/shared.py. Не откатывай чужие изменения.
2. Открой [индекс](Docs/README.md), [маршрутизатор](Docs/AI_TASK_ROUTER.md) и нужный паспорт. Используй `python scripts/inspect_project.py task <method>` (подставь имя), symbol/callers/state/impact; не читай мегабайтный JSON целиком.
3. Проверь соответствующий раздел [полных обязательных правил](Docs/AGENT_RULES_DETAILED.md), [границы потоков](Docs/STATE_AND_DEPENDENCIES.md) и [известные проблемы](Docs/KNOWN_ISSUES.md). Для исходников также [screen_recorder/AGENTS.md](screen_recorder/AGENTS.md).
4. Воспроизведи RED на изолированной копии, проверь callers, MRO, динамические ссылки и данные. Минимальный patch, GREEN и соседние регрессии. Структурный перенос отдельно от изменения поведения.
5. Обнови APP_BUILD один раз на принятую группу, CHANGELOG, паспорта и карту. Не меняй диагностическую схему без необходимости. Не публикуй/коммить без разрешения.

## Неприкосновенные инварианты

- ddagrab + NVENC: без hwdownload, dup_frames=1. Цепочка `settb=expr=1/1000000,setpts=RTCTIME-RTCSTART,fps=<OUTPUT_FPS>:round=near,settb=expr=1/39600,setpts=PTS-STARTPTS`, выход `-fps_mode passthrough`. Ровно один CFR-механизм; не добавлять -r или setpts=N*ticks. 144 Гц / 72 FPS → poll 144. DXCAM_CAPTURE_ENABLED=False. Не менять эту цепочку без отдельного доказательства и теста.
- Ровные PTS не доказывают визуальную плавность. Проверяй содержимое кадров, wall clock, нагрузку, progress и субъективную оценку; статичная сцена сама по себе не рывок.
- Tk только GUI-поток; snapshot обычных значений перед worker, очередь для результатов, GUI применяет через after. Долгие операции не блокируют UI. Не менять MRO, не добавлять mixin __init__, не массово менять wildcard imports.
- Managed Popen/run через start_managed_process/run_managed_process; terminate_process_tree; не терять ownership до подтверждённого exit. Shutdown gate, timeout, stderr, returncode. Для hooks/meter см. ADR 005; для экспорта ADR 006.
- Сохранение атомарное, legacy settings/history совместимы; валидный backup не затирать повреждённым JSON. Корзина без unlink fallback. Не перезаписывать исходные видео, не стирать пользовательские данные. Пути с кириллицей, portable EXE и writable fallback.
- Микрофон/Line In/Focusrite Analogue не системный звук. CoreAudio loopback WAV fallback; отсутствие обязательного звука не скрывать. Микрофон mono→stereo. Проверять начало/конец и длительность дорожек.
- Диагностика: ошибка с контекстом/traceback, FFmpeg stderr и команды, JSONL этапов. Ограничения размеров, не объявлять ошибки успехом. Не заменять except/pass механически.
- Не использовать git reset --hard, git add ., массовую перезапись, не трогать runtime, release bundles, чужие изменения. Не запускать live-приложение или полноэкранный QA без проверки side effects и согласия на занятие рабочего стола.

## Проверки и доказательства

См. [контракт изоляции](agents/VERIFICATION_EXECUTION.md) и [матрицу](Docs/TEST_MATRIX.md). Рабочую копию приложения напрямую не импортировать. Из корня:

```powershell
python scripts/check_project.py --full
python scripts/generate_code_map.py
python scripts/generate_code_map.py --check
python scripts/audit_silent_exceptions.py --check
python scripts/check_docs.py
```

quick/ui/audio — тематически; --nvenc проверяет синтетический GPU, не реальный захват. Не считать STATIC/SYNTHETIC/WINDOWS_UI/LIVE/EXE взаимозаменяемыми. Укажи точный build, exit codes, hashes, ограничения и rollback. Не считать наличие теста его выполнением.

Для оценки тестов используй `python scripts/check_project.py --full --coverage` с requirements-dev.txt в изолированном окружении. Покрытие не заменяет проверку инвариантов. v67: optional logging не должен мешать регистрации WAV, доставке результата worker и сохранению данных; при неудачном чтении истории не писать её до успешного повторного чтения.

v68: перед изменением горячих клавиш или worker dispatch открой [контракт dispatch](Docs/contracts/dispatch.md). Проверяй `python scripts/check_architecture.py`; [машиночитаемые правила](Docs/architecture_contract.json) нельзя обновлять механически ради зелёного теста. Для расширенного покрытия используй opt-in `--gui-smoke` (отдельная копия, без capture/hooks). [Воспроизводимость сборки](Docs/BUILD_REPRODUCIBILITY.md).

v69: export/probe jobs используют background_jobs.py; GUI scheduler до запуска, cancel не освобождает право повторного старта до завершения worker, stale callback не может изменить новый slot, worker не трогает Tk. [Контракт](Docs/contracts/export.md). Не считать cooperative cancellation мгновенной остановкой FFmpeg.

v70: history refresh использует background_jobs с release_before_delivery=True только после завершения worker. Device refresh оставляет общий GUI dispatch, pending/notice сохраняются при отказе запуска и retry ограничен 1 секундой. Не менять физическую цепочку аудио из-за рефакторинга discovery.

v71: hotkey_lifecycle.release_keyboard_handles сохраняет failed handles, освобождает остальные; optional logging не влияет на ownership. Старые registration/capture generations игнорируются при callback и delivery. Не включать fallback при живом незавершённом native thread. [Контракт](Docs/contracts/dispatch.md).

## Защита презентационного README

- README.md, README_EN.md, Docs/branding/ и Docs/screenshots/ — презентационное оформление владельца. Не переписывай, не упрощай, не заменяй баннеры, скриншоты, порядок разделов или контакты без отдельного явного разрешения владельца именно на README.
- Задачи разработки, исправления ошибок, сборки и публикации такого разрешения не дают. При изменении функций предложи точечную правку владельцу; технические сведения веди в Docs/, историю изменений — только в CHANGELOG.md.
- При разрешённой правке сохраняй паритет RU/EN, проверяй относительные ссылки, якоря, изображения и обе темы GitHub. Не выдавай макеты за реальные скриншоты, а CI — за аппаратную QA.

## Обязательный CHANGELOG: пояснения для пользователя

- Единственный журнал — `CHANGELOG.md`. Прочитайте [правила](Docs/CHANGELOG_GUIDE.md) и [шаблон](Docs/CHANGELOG_TEMPLATE.md).
- Каждую принятую значимую правку опишите на русском: причина, результат и польза, детали, совместимость, фактические проверки и ограничения. Технические имена сохраняйте; соблюдайте существующие правила версии.
- Сверьте с diff; выполните `python tools/check_changelog_contract.py`. Не меняйте README и версию приложения ради редакции истории.
