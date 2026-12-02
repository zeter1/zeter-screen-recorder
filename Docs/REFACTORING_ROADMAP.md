# Дорожная карта постепенного рефакторинга

Принятые решения: [ADR 001](ADR/001_incremental_refactoring.md), [ADR 002](ADR/002_audit_maintenance_v62.md), [ADR 003](ADR/003_services_v63.md), [ADR 004](ADR/004_desktop_audit_v64.md).

| Очередь | Задача | Gate |
|---|---|---|
| 1 | История и packet integrity (v62) | RED → GREEN, media fixture |
| 2 | Навигатор, паспорта, явные контракты (v62) | map --check, route/test validation |
| 3 | Анализ и отчёты диагностики, чистые UI правила (v62) | AST тела, сигнатуры, regression |
| 4 | Асинхронное сканирование истории (v63) | медленный/отключённый диск, generation token, GUI |
| 5 | v64: frame_analysis, capture_palette, geometry, selector_events и SelectorState; дальнейшие UI-фасады | реальный FFmpeg и Tk PASS; DPI, несколько мониторов открыты |
| 6 | v63: immutable RecordingSettingsSnapshot, существующие guards; дальнейшая миграция состояния | тест миграции/переходов, без дублирующих владельцев |
| 7 | Единое владение managed Popen и shutdown gate (v63) | shutdown races, timeout, 100 реальных процессов, без orphan |
| 8 | Полная аппаратная матрица и воспроизводимый релиз | live capture/audio/EXE, точные хеши |

Не менять цепочку ddagrab/NVENC/CFR одновременно со структурным переносом. Никаких массовых переименований, перестановки MRO или изменений настроек без доказательств. Каждый следующий этап самостоятельный и обратимый.

Точная обрезка реализована в v63; удаление в корзину и пины зависимостей остаются отдельными задачами. Классификация исключений: [EXCEPTION_MAP](generated/EXCEPTION_MAP.md), ручное ревью critical_path_review по одному сценарию.

Ревью критических контекстов и четыре исправления error paths: [EXCEPTION_REVIEW_V64](EXCEPTION_REVIEW_V64.md). Следующая очередь — проверка отказов аудио/COM и освобождения Windows hooks, затем остальные silent handlers. Для реального аппаратного прогона см. [HARDWARE_QA](HARDWARE_QA.md). Не считать наличие тестового сценария выполнением длительного теста.

v65: выполнены целевые fault-injection проверки hooks, preflight и meters; [ADR 005](ADR/005_resource_safety_v65.md). В аппаратной матрице поддерживается --continuous. Следующие аппаратные проверки: реальный microphone и hotplug, второй монитор, непрерывные 600+ секунд с явным согласованием занятости рабочего стола. Не считать все оставшиеся silent handlers исправленными.

v66: файловые операции вынесены в recording_files.py, история защищена backup/rollback, добавлен общий cleanup завершённого media process. Следующий шаг — выделять фоновые задания в отдельный сервис только после тестов dispatch/cancellation; не менять MRO массово.

v68: выделен bounded GUI dispatcher с совместимым фасадом. Backend WinAPI/keyboard и владение handle остаются в screenshots_hotkeys.py. Следующий шаг — выделять регистрацию backend и унифицировать export/probe worker lifecycle с явной отменой, после соответствующих fault-injection тестов; не менять стабильный захват и MRO.

v69: выделен общий сервис фоновых media jobs с GUI-owned slots и cooperative cancellation. Следующий шаг — применимость к history/device refresh после отдельных тестов generation/dispatch; не переносить все worker сразу. Регистрация WinAPI/keyboard остаётся в screenshots_hotkeys.py.

v70: history scan использует общий job lifecycle; device refresh сохраняет прежний GUI dispatch и non-daemon ownership, дополнен bounded retry и независимыми результатами. Следующие изолированные зоны: backend registration, webcam preview, annotation and diagnostics. Не мигрировать устройства на другой scheduler без доказанной необходимости.

v71: release ownership и best-effort hotkey diagnostics выделены в независимый сервис. Native ctypes message loop и registration orchestration сохранены в facade, не менять без native integration evidence. Следующие зоны: webcam preview, annotation overlay, diagnostics.

v72: устранены 8 воспроизведённых случаев недостоверной визуальной диагностики, context leakage и pre-cancel launch. Следующий шаг — bounded cancellation и управление post-save worker; не менять protected timing/capture AST без воспроизведённого дефекта.

v73: исправления отмены и жизненного цикла post-save worker; отчёты сохраняются атомарно, защищены от false success. Следующий приоритет — webcam preview: GUI-only state, camera worker ownership, disconnect и bounded close. Не менять физический capture path.

v74: GUI-only webcam snapshot/poller, ownership gate и bounded reader. Следующие задачи: process isolation для действительно зависших native camera calls, annotation overlay и problem logs. Не менять физический capture path.

v75: remaining webcam timeout/pipe edges and first annotation lifecycle/geometry faults. Next annotation Escape ownership/stale queued events, virtual desktop geometry/DPI and robust drawing state; then problem logs. OpenCV process isolation remains separate architecture step, do not claim native cancellation.

Следующий этап v76: 6 подтверждённых RED в work/v75-ui-edges-5b1872xx/NEXT_ESCAPE_REPRO.py и NEXT_ESCAPE_RED.log. Не включать в PASS v75.

v76: annotation Escape generation, retryable failed cleanup and ownership of windows/variable traces/combo references. Next virtual desktop geometry/DPI and drawing input/cleanup semantics; then problem logs. OpenCV process isolation separate.

Следующий этап v77: 6 подтверждённых RED в work/v76-annotation-owner-h_6pz669/NEXT_GEOMETRY_REPRO.py и NEXT_GEOMETRY_RED.log. Не включать в PASS v76.

v77: six geometry/ownership/stroke RED fixed in v77, including deferred Canvas mapping. Next: remaining annotation cleanup, drawing/undo and deferred toolbar callbacks, then problem_logs.py, instant_buffer.py, screenshots/hotkeys, diagnostic failures. Real multi-monitor/DPI and OpenCV process isolation remain separate.

Следующий этап v78: 6 подтверждённых RED, work/v77-geometry-wi4zv9wh/NEXT_ANNOTATION_REPRO.py и NEXT_ANNOTATION_RED.log. Не включать в PASS v77.

v78: six toolbar/clear RED fixed in v78; owner/session/state guards, stop priority and fail-closed drawing release, autohide generations. Next review problem_logs.py and diagnostic write/lifecycle faults; native OpenCV isolation and physical DPI/hotplug separate. Remaining layout/feedback callbacks are not claimed fixed.

Следующий этап v79: 6 подтверждённых RED, work/v78-toolbar-zci87t4b/NEXT_PROBLEM_LOGS_REPRO.py и NEXT_PROBLEM_LOGS_RED.log. Не включать в PASS v78. No real log deletion in repro.

v79: six lifecycle RED fixed in v79. Next: isolated destructive-path audit (active diagnostic logs, reparse points, retention/error detection, failed deletion), then instant buffer. No physical capture/hook verification.

v80: seven deletion/retention RED fixed in v80; protected paths, reparse rejection, repeated identity checks, current/legacy classification and confirmed removal. Remaining atomic path safety and untracked detached diagnostic ownership are separate. Next: instant_buffer lifecycle and failure paths; preserve disabled DXcam and stable capture/audio.

v81: preflight and managed-run logging 20 RED fixed in v81, 46 tests; disk independent checks and shutdown gates. Remaining managed Popen logging/ownership and capability cache parsing are separate. Next: auto-stop/countdown lifecycle and targeted fault paths, screenshots/hotkeys, diagnostic coverage; preserve stable capture/audio and disabled DXcam.

v82: Popen logging and unconfirmed exit ownership, 11 RED fixed in v82, 29 targeted tests. Remaining caller-specific failure paths, capability cache semantics, preflight shutdown and countdown/auto-stop separate. After accepted build, recycle only verified duplicate EXE and PyInstaller binary intermediates; keep logs, reports, source, rollback, venv and releases.

v83: managed process cleanup 12 RED fixed in v83, 25 targeted tests, primary outcome independent from ordinary cleanup failures, no PID fallback after observed exit/unknown poll. Remaining capability parser/cache semantics, preflight shutdown, countdown/auto-stop, caller-specific failure paths and critical handlers. Keep post-acceptance safe recycling of verified duplicate/archives.

v84: capability cache/parsing 19 RED fixed in v84, 33 targeted tests. Remaining explicit-choice and automatic retry policy, version-cache and atomic preflight stop/cache boundary, countdown/auto-stop, caller-specific failure paths and critical handlers. Keep post-acceptance safe recycling of verified duplicate/archives.

v85: timer lifecycle 18 RED fixed in v85, 36 targeted tests. Remaining screenshot/hotkey and diagnostic failure paths, native OpenCV isolation, version cache and preflight atomicity, synchronous countdown and disk I/O, critical handlers. Keep post-acceptance safe recycling of verified duplicate/archives.

v86: screenshot lifecycle 31 RED fixed in v86, 33 targeted tests. Remaining native OpenCV isolation, total poll scheduler failure, diagnostics and critical handlers.

v87: hotkey delivery 22 RED fixed in v87, 26 targeted tests. Remaining global poll scheduler failure, native OpenCV isolation, diagnostic critical handlers, synchronous GUI waits.

v88: GUI poll lifecycle 12 RED fixed in v88, 15 targeted tests. Remaining total scheduler failure, native OpenCV isolation, critical handlers, synchronous GUI waits.

v89: shutdown cleanup 20 RED fixed in v89, 24 targeted tests. Remaining shutdown completion scheduler, native OpenCV isolation and critical handlers.

v90: shutdown completion poll 10 RED fixed in v90, 15 targeted tests. Remaining pause-transition retry lifecycle, native OpenCV isolation and critical handlers.

v91: deferred pause exit 14 RED fixed in v91, 17 targeted tests. Remaining deferred finalization handoff, native OpenCV isolation and critical handlers.

v92: finalization exit handoff 17 RED fixed in v92, 20 targeted tests. Remaining worker result delivery, native OpenCV isolation and critical handlers.

v93: worker diagnostics 13 RED fixed in v93, 16 targeted tests. Remaining worker result transport/ownership, native OpenCV isolation and critical handlers.

v94: stop worker GUI handoff 11 RED fixed in v94, 14 targeted tests. Remaining full poll failure, launch failure and other worker paths, native OpenCV isolation and critical handlers.

v95: stop worker launch 22 RED fixed in v95, 25 targeted tests. Remaining full poll failure, other worker launch/dispatch paths, native OpenCV isolation and critical handlers.

v96: pause worker GUI handoff 12 RED fixed in v96, 15 targeted tests. Remaining pause launch failure, other worker paths, full poll failure, native isolation and critical handlers.

v97: pause worker launch 20 RED fixed in v97, 23 targeted tests. Remaining other launch/dispatch paths, full poll failure, native isolation and critical handlers.

v98: resume transition completion 18 RED fixed in v98, 22 targeted tests. Remaining automatic restart launch/dispatch, native startup cleanup, full poll failure and critical handlers.

v99: automatic restart completion 17 RED fixed in v99, 22 targeted tests. Remaining restart worker launch, result transport, native cleanup, full poll failure and critical handlers.

v100: automatic restart launch 18 RED fixed in v100, 21 targeted tests. Remaining result publication, recurring poll, native cleanup and critical handlers.

v101: automatic restart poll 13 RED fixed in v101, 16 targeted tests. Remaining worker result publication, total scheduler failure, native cleanup and critical handlers.

v102: automatic restart worker publication 9 RED fixed in v102, 12 targeted tests. Remaining permanent publication loss, total scheduler failure, native cleanup and critical handlers.

v103: 3 RED fixed in v103, 15 targeted tests. Remaining simultaneous loss of all GUI scheduling, native hangs, actual stop launch failure, other critical exception paths.
