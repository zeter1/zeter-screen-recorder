# Матрица проверок

Команда общего запуска: `python scripts/check_project.py --full`.
Все проверки изолируются в новой папке work/verification-*/source. Реальный экран и физические устройства runner не захватывает. Отчёт report.json содержит исходные SHA-256, команды, exit codes и статус. Непроверенные сценарии не считаются PASS.

| Область | Проверки |
|---|---|
| Базовые инварианты захвата, импорт, архитектура | verify_project.py |
| Настройки / область / A/V anchor | verify_audit_regressions.py, verify_settings_recovery.py |
| Точный порядок кадров и звук после смены сегмента | verify_capture_recovery.py |
| Очистка истории и сохранение текущего сеанса | verify_direct_save_v109.py, verify_recovery_v108.py |
| Безопасная финализация | verify_save_safety.py, verify_start_save_failures.py, verify_recording_boundaries.py |
| Переходы, публикация, watchdog | verify_recording_publication.py |
| Audio PCM/loopback conversion | verify_loopback_conversion.py |
| UI / latency / toolbar | verify_ui_responsiveness.py, verify_interaction_latency.py, verify_toolbar_tools.py, verify_recorder_redesign.py |
| Другие исправления | verify_important_fixes.py |
| Source manifest, trim, GUI dispatch, timer/shutdown | verify_ai_maintenance.py |
| Actual synthetic H.264 / HEVC trim | verify_trim_integration.py |
| RecordingState / фасады / 32 сочетания | verify_modular_contracts.py |
| Повторный disconnect, timeout, stop, fatal | verify_audio_recovery.py |

Для синтетической проверки GPU: python scripts/check_project.py --windows --nvenc.

## Отдельная live-проверка Windows
Для аппаратного PASS нужны фактический запуск целевой сборки, изолированная область с тестовым движением, pause/resume, сохранение, ffprobe, контроль дочерних процессов и ручное воспроизведение. Физический микрофон, системный звук, смена устройств/монитора, долгий тест 2–5 минут, NVENC и EXE подтверждаются только отдельными сценариями, а не результатами synthetic. Не записывать личные данные рабочего стола в тестовые артефакты.

| Сценарий | Критерий |
|---|---|
| Старт/стоп/пауза | Нет зависания, корректные переходы, файл воспроизводится |
| Длительная запись | Сопоставление wall clock/media, A/V и визуальное движение |
| Сбой FFmpeg / диска | Исходники/доступные сегменты сохранены, нет ложной публикации |
| Звук | Наличие ожидаемых дорожек, начало/конец и синхронизация |
| Выход | Нет принадлежащих сессии ffmpeg/ffprobe и живых worker, UI закрывается |
| EXE | Smoke exact build и live запуск отдельно |

## Проверка v60 (2026-12-01)

Windows 11 / Python 3.13.6 / GTX 1660 SUPER: 16 скриптов, compileall, изоляция, SHA-256 — PASS. Синтетические NVENC H.264/H.265 — PASS. Live: два сегмента из искусственной области 320×240, 30 FPS, H.264, пауза, сохранение 6.200 с, обрезка 5.200 с, idle 00:00:00, 122 различных хеша кадров, 37 исходников в manifest, дочерних процессов после выхода 0. В live harness отключены глобальные hotkeys, изменение реестра, трей, реальные аудиоустройства и глобальная очистка чужих процессов. Это не доказательство визуальной плавности длинной записи, полного экрана, звука, горячих клавиш или EXE.


## Проверка v61 (2026-12-01)

Среда: Windows 11 / Python 3.13.6 / GTX 1660 SUPER / 1920×1080 144 Гц.

| Критерий | Доказательство / статус |
|---|---|
| Автоматические тесты | 18 verify-скриптов, 152 unittest-теста, compileall, isolation и 60 SHA-256 исходников/тестов — PASS; synthetic NVENC H.264/H.265 — PASS |
| Совместимость | 91 перенесённый метод AST-идентичен; 532 сигнатуры функций класса совпали; 26 mixin в реальном MRO совпадают с AST-картой; 0 коллизий |
| Полный экран и 72 FPS | LIVE: 121.666667 с, два сегмента, 8760 кадров 1920×1080 H.264, 72/1 FPS, 144 FPS poll, полный decode exit=0, 0 ошибок; часы −0.051% по FFmpeg progress, PTS/DTS errors=0, output dup/drop=0 |
| Анализ движения | 8760 кадров, 242 moving windows, 0 low-cadence moving windows; субъективный просмотр и другие типы движения отдельно |
| Микрофон + системный звук | LIVE: Maono Wireless Mic RX через DShow и default CoreAudio loopback, 11.430353 с, AAC, расхождение длительностей A/V 17.324 мс, 2 WAV валидны и смешаны; смешанный звук mean −20.3 dB, max −5.1 dB |
| Отдельный вход микрофона | LIVE: открытие Maono и чтение 3 с PASS, отдельный сигнал практически цифровая тишина (mean −91.0 dB, max −90.3 dB); слышимый голос и акустический lip-sync NOT_VERIFIED |
| Восстановление CoreAudio | LIVE endpoint + SYNTHETIC fault: два настоящих COM сеанса, введённый HRESULT 0x88890004 между ними, 1 попытка / 1 успех, WAV valid, peak 12194 PCM16; физическое отключение устройства и смена default endpoint NOT_VERIFIED |
| Реальные глобальные горячие клавиши | LIVE: события Win32 keybd_event, старт/пауза/продолжение/стоп; keyboard.send внутри процесса подавляет собственный hook, первая попытка harness неверна; тест скриншот-hotkey фактического захвата отдельно |
| Трей, автозапуск | LIVE: Windows Shell_NotifyIconGetRect, временный тестовый Run ключ write/read/delete; при frozen EXE точный оригинальный Run value временно заменён тестовой командой и восстановлен; реальный вход/перезагрузка Windows NOT_RUN |
| EXE | PyInstaller 6.15.0 onefile, 167868082 bytes, SHA-256 66944e49d1c11558b9a68ef838f9d342c13f2bac8b7256bcf24fae727b620fa6; --packaging-smoke exit=0; 42 embedded Python files совпадают побайтно; LIVE: --tray, открытие главного окна через трей, штатный выход через меню, exit=0 |
| Выход | LIVE аудио и длинная запись: 0 оставшихся принадлежащих сессии дочерних процессов, трей закрыт, hooks сняты |

Аппаратные тесты проводились в изолированных папках с искусственным полноэкранным движением. Системный сигнал контролируемый; звуковые файлы не отправлялись наружу. При первом frozen smoke harness ошибочно читал diagnostic_latest.txt (это указатель), затем тест повторён с чтением полного лога и штатным выходом. Физический hotplug, акустический сигнал микрофона, реальная перезагрузка/вход и дальнейшая типизация всего общего состояния остаются отдельными проверками/этапами.

Локальные доказательства: work/chatgpt-v61-4cbc738f4529489db3233195b80c166a/; отчёты live_retry_long_report.json, live_retry_audio_report.json, audio_reopen_report.json, packaging_report.json, exe_gui_retry_report.json, candidate/work/verification-6wpu39dq/report.json. Папка work игнорируется Git.


## Проверка v62 (2026-12-01)

Сборка 2026-12-01-audit-maintenance-v62. Windows / Python 3.13.6.

| Критерий | Доказательство |
|---|---|
| RED → GREEN | verify_history_integrity.py: 3 исходных падения; после исправлений 3 PASS, включая реальный усечённый MKV и контрольный файл; fallback без FFprobe отдельно PASS |
| Автоматические тесты | 20 verify-скриптов, 163 unittest-теста, isolation, compileall, 73 SHA-256 исходников/тестов/скриптов в первом полном отчёте; H.264/H.265 synthetic NVENC PASS |
| Архитектура | 15 AST-идентичных перенесённых тел, прежние фасады; фактическое MRO совпадает с индексом, 0 коллизий |
| Нагрузка (synthetic) | 1000 записей истории с повреждённой строкой, 1000 concurrent register/unregister, 3200 проверок start guard |
| Навигация | 50 исходных модулей, 1767 self-call sites, 452 literal dynamic refs, 18 explicit delegation candidates; code map --check и локальные ссылки PASS |
| LIVE GPU | Реальный ddagrab/NVENC H.264, искусственная область 320x240 / 30 FPS, два сегмента, пауза, итог 6.200 с, trim 5.200 с, 121 различный хеш кадра, idle timer 00:00:00, manifest 50 файлов, 0 дочерних процессов после выхода. Никаких пользовательских записей и аудио |
| Ограничения | Физический микрофон/системный звук, hotplug, длительная запись, полный экран, несколько мониторов, физические hotkeys и автозапуск для v62 не повторены; предыдущий v61 evidence не повышается до v62 |

Доказательства: work/audit-v62-chatgpt/candidate/work/verification-pfqu75oc/report.json, work/audit-v62-chatgpt/live_v62_report.json, moved_body_hashes.json в той же audit-папке. Исходная копия: work/audit-v62-chatgpt/backup. Проверены реальные исходники, а не только отчёты v61.

### Финальная проверка после переноса v62

- Основной проект: work/verification-yc80oxot/report.json — 20 verify-скриптов, 163 unittest-теста, 22 PASS включая isolation/compileall; 74 SHA-256, SOURCE_HASHES_MATCH=True. Код завершения 0. Карта и docs check PASS; отрицательный контроль битой ссылки PASS.
- PyInstaller 6.15.0 / Python 3.13.6: onefile EXE, 167889819 байт, SHA-256 86cbdcfcdded4512ccb6c1df49f1d204dc8d8ce1828ecb3d78ffe5854f558c18. Smoke exit=0, 50 встроенных исходников совпали побайтно с проектом. GUI упакованного EXE отдельно не запускался. UPX отказался сжимать отдельные DLL, но сборка и проверка завершились успешно.
- Локальный артефакт: dist/Screen-Recorder-Pro-v62.exe, dist/Screen-Recorder-Pro-v62.sha256.txt. GitHub CI/публикация не запускались.
- Отчёты: work/audit-v62-chatgpt/packaging_report.json, live_v62_report.json, publication_manifest.json. Резервная копия исходного рабочего дерева: work/audit-v62-chatgpt/backup.

## v63 — 2026-12-01-services-v63

- Full isolated verification: 21 verification scripts, 172 unittest cases, 23 checks including isolation and compilation; PASS, SHA-256 unchanged. Evidence: work/audit-v63-chatgpt/candidate/work/verification-lc28utr8/report.json.
- Real Windows Tk tests: asynchronous history with stale result rejection; palette controls; process ownership (100 real short process launches, timeout, shutdown race). Precise H.264/AAC trim on non-keyframe fixture; input SHA unchanged. Diagnostic analyzer real fixture and cancellation.
- Controlled live cropped recording: 320x240, 30 FPS, H.264 NVENC, pause/resume, 21.666667 s; precise trim 20.133008 s (expected 20.1267 s), 524 distinct frame hashes, no remaining owned children. Evidence: work/audit-v63-chatgpt/live_v63_report.json.
- Final runtime full-screen controlled test: 1920x1080, 72 FPS, 31.958333 s, pause/resume, 2179 distinct frame hashes, completed diagnostics, timer reset, no remaining owned children. Evidence: work/audit-v63-chatgpt/live_fullscreen_v63_report.json. Both live tests used a synthetic visible scene, no microphone or personal desktop content.
- Frozen EXE packaging smoke and real isolated GUI smoke: PASS; main window, history worker, settings, setup, precise-trim menu; shutdown clean; Windows autorun unchanged. 54 embedded Python sources byte-identical to candidate. SHA-256: 19bcbf9c759b19f5f694533967161f50b5cf53e618c68c3d23dced490d79b5b7. Evidence: work/audit-v63-chatgpt/packaging_report.json.
- GUI smoke intentionally disables global hooks, tray, capture devices, migration and preflight; it does not certify these features in the frozen EXE. Physical audio/device removal, multiple displays and sustained 10–60 minute recording not tested.
- First full run exposed a Tk test fixture cleanup race; explicit owner-thread cleanup corrected it, repeated tests and final full suite passed. No UPX used in the final package.

## v64 — 2026-12-01-desktop-audit-v64

- Full isolated verification: 24 PASS including isolation/compileall; 179 unittest tests; hashes match (84 files). Evidence: work/audit-v64-chatgpt/candidate/work/verification-613vj0ao/report.json.
- Four RED → GREEN failure regressions: settings legacy migration, hotkey diagnostic failure, failed child cleanup and late ownership. Four AST-identical selector event handlers; actual Tk draw/arrow/undo/reverse drag and state isolation.
- Controlled live source test: 1920x1080, 72 FPS, 61.861111 seconds, two segments with pause/resume, 4454 decoded frames, 4142 distinct frame hashes. Initial QA script postcheck failed due to a variable shadowing bug, fixed in script; actual saved media independently decoded/probed successfully. Evidence: work/audit-v64-chatgpt/live_minute_readback.json. No claim of a complete end-to-end harness PASS for the first run.
- EXE packaging smoke PASS; SHA-256 adfc44238035beb9e2455b1a8ab498ec58515baabfa9298f881507b86a7fe410, 56 embedded source files exact. Desktop smoke partial: main window, history, settings, actual hotkey registration, Windows tray registration/minimize, menu callback restore, cleanup PASS; delivery of actual key events NOT_VERIFIED (no foreground); desktop exit=35, 0 registered owned children; autorun unchanged. Evidence: work/audit-v64-chatgpt/packaging_report.json.
- One physical 1920x1080/144 Hz monitor available. Physical microphone, hotplug, multi-monitor/DPI and uninterrupted 10–60 minute recording not verified. See HARDWARE_QA.md.

## v65 — 2026-12-01-resource-safety-v65

- Full isolated verification: 25 PASS including isolation/compileall; 187 unittest tests; hashes match (85 files). Evidence: work/audit-v65-chatgpt/candidate/work/verification-54h3gst_/report.json.
- Eight fault-injection regression scenarios: failed hotkey release/unhook, nonzero FFmpeg version check and preflight, failed preflight thread start, meter cleanup dispatch failure, stale meter generation, independent source startup. All PASS; synthetic failures, not physical hardware failures.
- Live continuous source test: 1920x1080, 72 FPS, H.264 NVENC, 45.888889 seconds, 3087 distinct decoded frame hashes, diagnostics complete, timer reset, 0 remaining owned children, no dialogs. Exact evidence: work/audit-v65-chatgpt/candidate/work/live-synthetic-nugb65hb/live_report.json.
- The recording was a synthetic scene without audio. Physical microphone, hotplug, multi-monitor/DPI and uninterrupted 600+ seconds are not verified; see HARDWARE_QA.md.

- Exact EXE packaging smoke and GUI smoke: PASS; 234922952 bytes, SHA-256 cbeb88f03a1b4234c35aa3a2355f3a55cd1e9ab4b140d1bb246c1e7679b80420, 56 embedded source files exact. Desktop smoke partial: actual hook registration/release, tray registration/minimize/restore/stop PASS; key event delivery NOT_VERIFIED (no foreground). Windows autorun unchanged; 0 remaining owned children. Evidence: work/audit-v65-chatgpt/packaging_report.json.

## v66

`verify_data_safety_v66.py`: повреждённый JSON без backup, восстановление из backup, ошибка записи, отказ Thread.start, замена файла после подтверждения, отказ корзины, неподтверждённый exit FFmpeg/FFprobe. Синтетические проверки, не live devices. Реальную корзину проверять только на специально созданном fixture.

## v67: покрытие

`python -m pip install -r requirements-dev.txt` (в отдельном окружении), затем `python scripts/check_project.py --full --coverage`. Coverage.py измеряет строки/ветви только screen_recorder в тестовых Python-процессах и их потоках; не отслеживает произвольные дочерние subprocess и не доказывает аппаратную работу. Итог work/verification-*/coverage.json и totals в report.json. Не устанавливать произвольный глобальный порог без анализа baseline. Новые fault-injection tests: verify_fault_paths_v67.py.

## v68

verify_dispatch_v68.py: bounded FIFO, concurrent callback dedupe, generation, 100 synthetic start/pause/resume/stop handler cycles. verify_stress_v68.py: 32 owned processes + 4 timeouts, three actual FFmpeg exports with collisions/full decode, fsync ENOSPC injection and controlled child crash before replace. verify_architecture_v68.py: machine-readable contract plus negative mutations. `--gui-smoke` opt-in runs separate source-only Tk fixture and validates 5 scenarios, coverage relative paths combined. No real recording/audio. [Build constraints](BUILD_REPRODUCIBILITY.md).

v69: verify_jobs_v69.py — 11 fault/race cases (initial scheduler, repoll, stale callback, command mutation, status failure, thread start, cancellation during validation/collision). --gui-smoke: пять основных + пять реальных settings scenarios; readback только isolated JSON. Отдельно проверять live capture/hotkeys.

v70: verify_refresh_v70.py — 13 cases: scheduler/hint failures, cancellation, coalescing, invalidation, device Thread.start retry, logger/parse/apply failures, deferred recording, stale/duplicate completion, shutdown. Без физического захвата. verify_services_v63.py сохраняет real Tk heartbeat/slow scan fixture.

v71: verify_hotkeys_v71.py — 16 synthetic cases (10 RED); release/diagnostic failures, old callback/result, shutdown, mock native registration/message loop/timeout/failed quit, retry. Не запускать глобальные hooks при обычной regression. Native physical integration NOT_VERIFIED.

v72: verify_diagnostics_v72.py — 12 synthetic cases (8 RED), включая empty/partial decode, отказ логирования, отсутствие измерений, detached paths/FPS, предварительную отмену и 25 повторных смен session paths. Реальное синтетическое видео проверяет verify_services_v63.py; физические устройства отдельно.

Приёмка v72: 35/35 PASS; 272 unittest cases по логам + отдельные скриптовые проверки; GUI собранной EXE 10/10; 0 owned children; 60 embedded Python sources и FFmpeg/FFprobe exact. Доказательства: work/v72-build-33ciqwt0/FINAL_ACCEPTANCE.json, archive_evidence.json, dist/gui_smoke_report.json; work/verification-rnz7mz3q/report.json. Аппаратные тесты NOT_VERIFIED.

v73: verify_diagnostic_jobs_v73.py — 22 tests (9 подтверждённых RED), blocked pipe and confirmed process.wait real child, idle/exit timeout, failed terminate ownership, worker start/cancel/close/exception, stale completion, atomic fsync/replace failures, independent sidecars, bounded queue, 12 повторных таймаутов и проверка отсутствия reader/child leaks. Физические устройства не запускаются.

Приёмка v73: 36/36 PASS; 294 unittest cases по логам + отдельные скриптовые проверки; GUI собранной EXE 10/10; 0 owned children; 60 embedded Python sources и FFmpeg/FFprobe exact. Доказательства: work/v73-build-ccef7evo/FINAL_ACCEPTANCE.json, archive_evidence.json, dist/gui_smoke_report.json; work/verification-zcgyd1rf/report.json. Аппаратные тесты NOT_VERIFIED.

v74: verify_webcam_v74.py — 27 tests, первоначальные 10 RED -> GREEN; blocked mock read/constructor, sole release, stale settings/GUI callbacks, scheduler/thread start failures, bounded queue, conversion, partial/EOF, failed terminate ownership, cancellation реального synthetic Python child. Без физической камеры, микрофона, screen capture или hooks. Полная регрессия 37/37 PASS; 321 unittest cases; source-only GUI 10/10; frozen EXE 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. Отдельный source-only Tk webcam smoke 7/7 с fake cv2, двумя владельцами и искусственным кадром. Доказательства: work/verification-bs7gvxfd/report.json; work/v74-build-aqfcsevr/FINAL_ACCEPTANCE.json; work/v74-webcam-wkyu5tig/webcam_gui_smoke.json. [Coverage](COVERAGE_BASELINE_V74.md). Физические устройства и frozen webcam preview NOT_VERIFIED.

v75: verify_ui_edges_v75.py — 16 tests, 14 RED on v74 and 2 positive controls. Timed-out conversion, immediate/late stdout close failure, reader start + close failure, late successful close, empty/half-open rect, stroke discontinuity, destroyed/reentrant callbacks, valid/stale webcam toggle, independent reset and withdraw, logging failure. Synthetic mocks; real Tk existing toolbar tests separate. No live hardware. Full 38/38 PASS; 337 unittest; 10 повторов 16 edge tests PASS; source-only webcam GUI 7/7, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V75.md). Evidence: work/verification-l24zr88o/report.json; work/v75-build-_x27d2ft/FINAL_ACCEPTANCE.json; work/v75-ui-edges-5b1872xx/repeat_evidence.json. Next-stage 6 RED not fixed.

v76: verify_annotation_v76.py — 16 tests, 15 RED on v75 and 1 positive control. Mock unhook/owner retention, stale queued/callback Escape, generation, partial startup, failed window destroy/withdraw independence, retry and shutdown gates, log failure; real offscreen Tk fixture status trace removal/retry and owned audio combo references (3 tests). No physical hooks/capture. Full 39/39 PASS; 353 unittest; 10 повторов 16 annotation tests PASS; queue stress 100 cycles/2000 events PASS; source-only general/settings GUI 10/10, frozen general/settings GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V76.md). Evidence: work/verification-z0pox62q/report.json; work/v76-build-prv1c2e4/FINAL_ACCEPTANCE.json; work/v76-annotation-owner-h_6pz669/repeat_evidence.json and escape_queue_stress.json. Next-stage 6 RED not fixed.

v77: verify_annotation_v77.py — 23 tests, six original RED -> GREEN; 10 x 23 repeats PASS, stroke stress 500 cycles, real isolated Tk negative-origin and synthetic stroke/geometry relocation. No physical capture/hooks. Candidate regression evidence: work/v77-geometry-wi4zv9wh/source/work/verification-gbmxbl1m/report.json; RED_CLEAN.log, GREEN_CLEAN.log and repeat_evidence.json in stage. Final acceptance separate.

Приёмка v77: 40/40 PASS, 376 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. Legacy toolbar fixture adapted to production bounded offscreen geometry and actual mapping (7/7). [Coverage](COVERAGE_BASELINE_V77.md). Evidence: work/verification-vb0s3rp9/report.json, work/v77-build-knf0i52w/FINAL_ACCEPTANCE.json.

Next-stage v78: 6/6 reproduced RED on v77 source-only copy; recording start/stop/pause are mocks, no physical capture. Do not include in v77 accepted regression.

v78: verify_annotation_v78.py — 29 tests, original six RED unchanged AST test bodies; 10 x 29 repeats PASS, 500 action/autohide replacement cycles each, real isolated offscreen Tk windows hide before mocked deferred stop. Prior recording_publication fixture adapted to actual deferred methods (no real recording). Candidate evidence: work/v78-toolbar-zci87t4b/RED.log, GREEN.log, repeat_evidence.json and candidate_full.log. Full source-only candidate regression 41/41 PASS, final acceptance separate.

Приёмка v78: 41/41 PASS in candidate and promoted source-only regression, 405 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. Legacy recording_publication mock adapted to actual deferred methods with delivery assertion; 106/106 target tests. [Coverage](COVERAGE_BASELINE_V78.md). Evidence: work/verification-o2xygnsz/report.json, work/v78-build-i5_fqprw/FINAL_ACCEPTANCE.json.

Next-stage v79: 6/6 reproduced RED on v78 source-only copy, injected status/thread/diagnostic/worker/refresh failures. No real deletion or dialogs. Do not include in v78 accepted regression.

v79: verify_problem_logs_v79.py — 28 tests (six original RED bodies AST-identical), 10 x 28 repeats PASS, 500 stale-token cycles per run, neighboring suites 57/57 PASS, source-only candidate full regression 42/42 PASS. Evidence: work/v79-problem-logs-074fdq5n/RED.log, GREEN-original.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v79: 42/42 PASS in candidate and promoted source-only regression, 433 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V79.md). Evidence: work/verification-omm2uk_f/report.json, work/v79-build-4r7k6j2u/FINAL_ACCEPTANCE.json.

v80: verify_problem_log_deletion_v80.py — 32 tests (8 original test bodies AST-identical, 7 RED), 10 x 32 repeats PASS, neighboring suites 89/89 PASS; genuine isolated Windows junction fixtures with deletion mocked, real deletion only on synthetic temporary fixtures, race/partial failure injected. Full source-only candidate regression 43/43 PASS. Evidence: work/v80-deletion-q843x7dj/RED.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v80: 43/43 PASS in candidate and promoted source-only regression, 465 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V80.md). Evidence: work/verification-a7pkv4he/report.json, work/v80-build-65pf8qe9/FINAL_ACCEPTANCE.json.

v81: verify_preflight_v81.py — 46 tests (21 RED/positive-control methods unchanged, 20 reproduced failures), 10 x 46 repeats PASS, neighboring suites 121/121 PASS; mocked capability/warmup and disk-volume failures, real bounded Python child/timeout, thread admission and registry shutdown negative controls. Full source-only candidate regression 44/44 PASS. Evidence: work/v81-preflight-fix-frsye3au/RED.log, RED_all.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v81: 44/44 PASS in candidate and promoted source-only regression, 511 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V81.md). Evidence: work/verification-z1n2of_9/report.json, work/v81-build-f06pf7ry/FINAL_ACCEPTANCE.json.

v82: verify_managed_popen_v82.py — 29 tests (13 original RED/positive-control methods unchanged, 11 reproduced failures), 10 x 29 repeats PASS, neighboring suites 136/136 PASS, real synthetic Python child, handle delivery, live/unknown poll retention, expected nonzero exit, spawn error and shutdown admission/termination. Candidate full 45/45 PASS. Evidence: work/v82-popen-fix-oq_9p0jq/RED.log, RED_all.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v82: 45/45 PASS in candidate and promoted source-only regression, 540 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V82.md). Evidence: work/verification-bubfwrl9/report.json, work/v82-build-2mnmgqqe/FINAL_ACCEPTANCE.json.

v83: verify_process_cleanup_v83.py — 25 tests (13 original RED/positive-control methods unchanged, 12 reproduced failures), 10 x 25 repeats PASS, neighboring suites 131/131 PASS, real synthetic Python children and injected cleanup failures, mocked PID fallback only. Candidate full 46/46 PASS. Evidence: work/v83-cleanup-fix-kj1okj3k/RED.log, RED_all.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v83: 46/46 PASS in candidate and promoted source-only regression, 565 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V83.md). Evidence: work/verification-ui5jy6ao/report.json, work/v83-build-qi_2tu8p/FINAL_ACCEPTANCE.json.

v84: verify_capabilities_v84.py — 33 tests (21 original RED/positive-control methods unchanged, 19 reproduced failures), 10 x 33 repeats PASS, neighboring suites 141/141 PASS, real bounded FFmpeg -encoders/-filters/-devices/-h encoder=NAME introspection, no hardware capture. Candidate full 47/47 PASS. Evidence: work/v84-capability-fix-nmojoy6e/RED.log, RED_all.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v84: 47/47 PASS in candidate and promoted source-only regression, 598 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V84.md). Evidence: work/verification-9u2659y1/report.json, work/v84-build-sb_pmw7j/FINAL_ACCEPTANCE.json.

v85: verify_timers_v85.py — 36 tests (21 original RED/positive-control methods unchanged, 18 reproduced failures), 10 x 36 repeats PASS, neighboring suites 112/112 PASS, four real hidden Tk scenarios and fake clock/GUI failure injections, no capture. Candidate full 48/48 PASS. Evidence: work/v85-timers-fix-h_igoq30/RED.log, RED_all.log, GREEN.log, candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v85: 48/48 PASS in candidate and promoted source-only regression, 634 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V85.md). Evidence: work/verification-273kvg88/report.json, work/v85-build-lk71718w/FINAL_ACCEPTANCE.json.

v86: verify_screenshots_v86.py — 33 tests (original RED methods unchanged, complete RED suite byte-identical), 10 x 33 repeats PASS, candidate full 49/49 PASS. Synthetic PIL, mocked capture/clipboard/GUI. Evidence: work/v86-delivery-red-wg8mrhur/RED.log, work/v86-screenshot-fix-62tb0ybu/candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v86: 49/49 PASS in candidate and promoted source-only regression, 667 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V86.md). Evidence: work/verification-3l2l1v0j/report.json, work/v86-build-jb0c0ypy/FINAL_ACCEPTANCE.json.

v87: verify_hotkey_delivery_v87.py — 26 tests (22 RED, 4 controls, original methods unchanged), 10 x 26 repeats PASS, neighboring 101/101 PASS, candidate full 50/50 PASS. Initial candidate v65 regression FAIL preserved; revised candidate fixes normalization order, no weakened tests. Evidence: work/v87-hotkey-red-expanded-5g4gmxdz/RED.log, work/v87-hotkey-fix-revised-pu09v4gw/candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v87: 50/50 PASS in candidate and promoted source-only regression, 693 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V87.md). Evidence: work/verification-wfdb4ouw/report.json, work/v87-build-jrojwe8_/FINAL_ACCEPTANCE.json.

v88: verify_gui_poll_v88.py — 15 tests, 12 RED, 3 controls, original methods unchanged, 10 x 15 repeats PASS, neighboring 116/116 PASS, hidden Tk poll PASS, candidate full 51/51 PASS. Evidence: work/v88-poll-red-expanded-28pwwgr7/RED.log, work/v88-poll-fix-_ezgp6vu/candidate.diff, repeat_evidence.json, hidden_tk_poll.log, candidate_report_path.txt. Final acceptance separate.

Приёмка v88: 51/51 PASS in candidate and promoted source-only regression, 708 unittest, hidden Tk poll PASS, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V88.md). Evidence: work/verification-rcls__97/report.json, work/v88-build-lnbwxy2f/FINAL_ACCEPTANCE.json.

v89: verify_shutdown_cleanup_v89.py — 24 tests, 20 RED, 4 controls, original methods unchanged, 10 x 24 repeats PASS, neighboring 187/187 PASS, candidate full 52/52 PASS. Evidence: work/v89-shutdown-red-expanded-u7x7nh1d/RED.log, work/v89-shutdown-fix-o2hllaal/candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

Приёмка v89: 52/52 PASS in candidate and promoted source-only regression, 732 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V89.md). Evidence: work/verification-3oiwylpu/report.json, work/v89-build-re07g5gi/FINAL_ACCEPTANCE.json.

v90: verify_shutdown_poll_v90.py — 15 tests, 10 RED, 5 controls, original methods unchanged, 10 x 15 repeats PASS, neighboring 202/202 PASS, hidden Tk completion smoke PASS, candidate full 53/53 PASS. Evidence: work/v90-shutdown-poll-red-expanded-ln708g4p/RED.log, work/v90-shutdown-poll-fix-8vziicy1/candidate.diff, repeat_evidence.json, hidden_tk_shutdown.log, candidate_report_path.txt. Final acceptance separate.

Приёмка v90: 53/53 PASS in candidate and promoted source-only regression, 747 unittest, hidden Tk completion smoke PASS, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V90.md). Evidence: work/verification-3uqlpqrq/report.json, work/v90-build-7px1vcrp/FINAL_ACCEPTANCE.json.

v91: verify_pause_exit_v91.py — 17 tests, 14 RED, 3 controls, original methods unchanged, 10 x 17 repeats PASS, neighboring 219/219 PASS, hidden Tk pause exit smoke PASS, candidate full 54/54 PASS. Evidence: work/v91-pause-exit-red-expanded-h082zqja/RED.log, work/v91-pause-exit-fix-iwgrg50l/candidate.diff, repeat_evidence.json, hidden_tk_pause_exit.log, candidate_report_path.txt. Final acceptance separate.

Приёмка v91: 54/54 PASS in candidate and promoted source-only regression, 764 unittest, hidden Tk pause exit smoke PASS, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V91.md). Evidence: work/verification-61riqcdy/report.json, work/v91-build-9uyjmxop/FINAL_ACCEPTANCE.json.

v92: verify_finalize_exit_v92.py - 20 tests, 17 RED, 3 controls, original methods unchanged, 10 x 20 repeats PASS, neighboring 239/239 PASS, hidden Tk finalization exit smoke PASS, candidate full 55/55 PASS. Evidence: work/v92-finalize-exit-red-verified-ytels7ha/RED.log, work/v92-finalize-exit-fix-8xozzd8m/candidate.diff, repeat_evidence.json, hidden_tk_finalize_exit.log, candidate_report_path.txt. Final acceptance separate.

v92 acceptance: 55/55 PASS in candidate and promoted source-only regression, 784 unittest, hidden Tk finalization exit smoke PASS, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V92.md). Evidence: work/verification-dz4vp0ku/report.json, work/v92-build-fs22i064/FINAL_ACCEPTANCE.json.

v93: verify_worker_diagnostics_v93.py - 16 tests, 13 RED, 3 controls, 10 x 16 repeats PASS, neighboring 238/238 PASS, candidate full 56/56 PASS. Evidence: work/v93-worker-diagnostics-red-b8ozi7uj/RED.log, work/v93-worker-diagnostics-fix-s_zxuoca/candidate.diff, repeat_evidence.json, candidate_report_path.txt. Final acceptance separate.

v93 acceptance: 56/56 PASS in candidate and promoted source-only regression, 800 unittest, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V93.md). Evidence: work/verification-nbk9746f/report.json, work/v93-build-mdcdooac/FINAL_ACCEPTANCE.json.

v94: verify_worker_handoff_v94.py - 14 tests, 11 RED, 3 controls, 10 x 14 repeats PASS, neighboring 256/256 PASS, hidden Tk worker handoff 3/3, candidate full 57/57 PASS. Four old fixture files retain all test methods and assertion ASTs. Evidence: work/v94-worker-handoff-red-expanded-byvzai3v/RED.log, work/v94-worker-handoff-fix-yqfll90c/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_worker_handoff.log, candidate_report_path.txt. Final acceptance separate.

v94 acceptance: 57/57 PASS in candidate and promoted source-only regression, 814 unittest, hidden Tk worker handoff 3/3, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V94.md). Evidence: work/verification-7w12wlfl/report.json, work/v94-build-bsf5rbig/FINAL_ACCEPTANCE.json.

v95: verify_stop_launch_v95.py - 25 tests, 22 RED, 3 controls, 10 x 25 repeats PASS, neighboring 321/321 PASS, hidden Tk stop launch 3/3, candidate full 58/58 PASS. All 54 prior test files byte-identical; only production method stop_recording changed. Evidence: work/v95-stop-launch-red-expanded-fgjk9gur/RED.log, work/v95-stop-launch-fix-reviewed-0lc0zz07/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_stop_launch.log, candidate_report_path.txt. Final acceptance separate.

v95 acceptance: 58/58 PASS in candidate and promoted source-only regression, 839 unittest, hidden Tk stop launch 3/3, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V95.md). Evidence: work/verification-cd02oya7/report.json, work/v95-build-2sc44b6e/FINAL_ACCEPTANCE.json.

v96: verify_pause_handoff_v96.py - 15 tests, 12 RED, 3 controls, 10 x 15 repeats PASS, neighboring 339/339 PASS, hidden Tk pause handoff 4/4, candidate full 59/59 PASS. One old fixture migrated, assertion ASTs unchanged; 54 other old test files byte-identical. Evidence: work/v96-pause-handoff-red-oh5jahbd/RED.log, work/v96-pause-handoff-fix-4p_3mlc4/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_pause_handoff.log, candidate_report_path.txt. Final acceptance separate.

v96 acceptance: 59/59 PASS in candidate and promoted source-only regression, 854 unittest, hidden Tk pause handoff 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V96.md). Evidence: work/verification-gtzow0sc/report.json, work/v96-build-4ttosy8r/FINAL_ACCEPTANCE.json.

v97: verify_pause_launch_v97.py - 23 tests, 20 RED, 3 controls, 10 x 23 repeats PASS, neighboring 362/362 PASS, hidden Tk pause launch 4/4, candidate full 60/60 PASS. All 56 previous test files byte-identical; only production method pause_recording changed. Evidence: work/v97-pause-launch-red-sik1o4ao/RED.log, work/v97-pause-launch-fix-4x9ebcc8/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_pause_launch.log, candidate_report_path.txt. Final acceptance separate.

v97 acceptance: 60/60 PASS in candidate and promoted source-only regression, 877 unittest, hidden Tk pause launch 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V97.md). Evidence: work/verification-ntiz_hx9/report.json, work/v97-build-x5f6qg5s/FINAL_ACCEPTANCE.json.

v98: verify_resume_transition_v98.py - 22 tests, 18 RED, 4 controls, 10 x 22 repeats PASS, neighboring 384/384 PASS, hidden Tk resume transition 4/4 (including two synthetic deferred stop/save integrations), candidate full 61/61 PASS. All 57 previous test files byte-identical; only production method resume_recording changed. Evidence: work/v98-resume-transition-red-5fw3n9uv/RED.log, work/v98-resume-transition-fix-ibnl8vjl/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_resume_transition.log, candidate_report_path.txt. Final acceptance separate.

v98 acceptance: 61/61 PASS in candidate and promoted source-only regression, 899 unittest, hidden Tk resume transition 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V98.md). Evidence: work/verification-yzgoprj3/report.json, work/v98-build-ew16ojbl/FINAL_ACCEPTANCE.json.

v99: verify_restart_completion_v99.py - 22 tests, 17 RED, 5 controls, 10 x 22 repeats PASS, neighboring 406/406 PASS, hidden Tk restart completion 4/4 (including two synthetic salvage/save integrations), candidate full 62/62 PASS. All 58 previous test files byte-identical; only production method _finish_automatic_segment_restart changed. Evidence: work/v99-restart-completion-red-verified-hir6nnii/RED.log, work/v99-restart-completion-fix-9aqq4qkw/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_restart_completion.log, candidate_report_path.txt. Initial RED with 3 fixture errors preserved separately. Final acceptance separate.

v99 acceptance: 62/62 PASS in candidate and promoted source-only regression, 921 unittest, hidden Tk restart completion 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V99.md). Evidence: work/verification-i0w52beq/report.json, work/v99-build-n48ikigh/FINAL_ACCEPTANCE.json.

v100: verify_restart_launch_v100.py - 21 tests, 18 RED, 3 controls, 10 x 21 repeats PASS, neighboring 427/427 PASS, hidden Tk restart launch 4/4 (two synthetic salvage/save integrations), candidate full 63/63 PASS. All 59 previous test files byte-identical; only request_automatic_segment_restart changed. Evidence: work/v100-restart-launch-red-hj9z3c8d/RED.log, work/v100-restart-launch-fix-7co9_12o/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_restart_launch.log, candidate_report_path.txt. Final acceptance separate.

v100 acceptance: 63/63 PASS in candidate and promoted source-only regression, 942 unittest, hidden Tk restart launch 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V100.md). Evidence: work/verification-6ve0xs7e/report.json, work/v100-build-htli6r2v/FINAL_ACCEPTANCE.json.

v101: verify_restart_poll_v101.py - 16 tests, 13 RED, 3 controls, 10 x 16 repeats PASS, neighboring 427/427 PASS, hidden Tk restart poll 4/4, candidate full 64/64 PASS. All 60 previous test files byte-identical; only _poll_automatic_segment_restart_result changed. Evidence: work/v101-restart-poll-red-verified-eqzttvbp/RED.log, work/v101-restart-poll-fix-vtg01kdg/candidate.diff, AST_REVIEW.json, repeat_evidence.json, hidden_tk_restart_poll.log, candidate_report_path.txt. Final acceptance separate.

v101 acceptance: 64/64 PASS in candidate and promoted source-only regression, 958 unittest, hidden Tk restart poll 4/4, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V101.md). Evidence: work/verification-1o_zwwvx/report.json, work/v101-build-m8i5auan/FINAL_ACCEPTANCE.json.

v102: verify_restart_worker_v102.py - 12 tests, 9 RED, 3 controls, 10 x 12 repeats PASS, neighboring 443/443 PASS, hidden Tk restart worker 5/5, candidate full 65/65 PASS. Previous test files byte-identical; only _automatic_segment_restart_worker changed. Evidence: work/v102-restart-worker-red-19y_9sai/RED.log, work/v102-restart-worker-fix-m0pca5ik/AST_REVIEW.json, repeat_evidence.json, hidden_tk_restart_worker.log, candidate_report_path.txt. Final acceptance separate.

v102 acceptance: 65/65 PASS in candidate and promoted source-only regression, 970 unittest, hidden Tk restart worker 5/5, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V102.md). Evidence: work/verification-ch80ophl/report.json, work/v102-build-0ipuamrz/FINAL_ACCEPTANCE.json.

v103: verify_restart_delivery_v103.py - 15 tests, 3 RED, 2 original controls, 10 x 15 repeats PASS, neighboring 455/455 PASS, clean hidden Tk 6/6, candidate full 66/66 PASS. Previous 62 test files byte-identical; protected AST unchanged. Evidence: work/v103-restart-delivery-red-mlqulec8/{RED_PUBLICATION,RED_SCHEDULER}.log; work/v103-restart-delivery-revised-i__dknz2/AST_REVIEW.json, REVIEW.md, repeat_evidence.json, hidden-tk-clean.log, candidate_report_path.txt. Final acceptance separate.

v103 acceptance: 66/66 PASS in candidate and promoted source-only regression, 985 unittest, clean hidden Tk restart delivery 6/6, source-only general/settings GUI 10/10, frozen general/settings GUI 10/10, 0 owned children; 60 embedded sources + FFmpeg/FFprobe exact. [Coverage](COVERAGE_BASELINE_V103.md). Evidence: work/verification-v6dmzv2b/report.json, work/v103-build-piuosdas/FINAL_ACCEPTANCE.json.
