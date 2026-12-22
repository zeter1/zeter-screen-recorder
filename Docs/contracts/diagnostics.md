# Паспорт: диагностика

- [smoothness_diagnostics.py](../../screen_recorder/mixins/smoothness_diagnostics.py) сохраняет фасад: сбор progress, CPU/GPU, запуск и отмена анализа.
- [diagnostic_analysis.py](../../screen_recorder/diagnostic_analysis.py) — чтение декодированных кадров, отчёт и вердикт; [frame_analysis.py](../../screen_recorder/frame_analysis.py) — чистые расчёты статичных интервалов и cadence windows с явными аргументами и callback классификатора. Сохраняются прежние thresholds. stderr FFmpeg направлен во временный файл (не блокирует stdout); хвост ограничен 64 KiB, дескрипторы закрываются. Не считать незавершившийся процесс успешным.
- [diagnostic_views.py](../../screen_recorder/diagnostic_views.py) — компактные сводки и корреляция, без Tk/subprocess.
- [diagnostic_reports.py](../../screen_recorder/diagnostic_reports.py) — завершённые отчёты, отчёт плавности и AI problem summary; получает owner, сохраняет прежнюю схему и логические поля.
- [problem_logs.py](../../screen_recorder/mixins/problem_logs.py) владеет логами/лимитами/очисткой; [timing.py](../../screen_recorder/mixins/timing.py) — PTS/длительность.
- Не считать статичный экран доказанным рывком; ровные PTS не доказывают визуальную плавность. Отчёты и их схема описаны в [06_DIAGNOSTICS_AND_LOGS.md](../06_DIAGNOSTICS_AND_LOGS.md).
- Проверки: verify_project.py, verify_ai_maintenance.py, verify_recording_boundaries.py, verify_maintenance_v62.py.

Дополнительные проверки v63: verify_services_v63.py.

## v72: границы доказательств и контекста

Detached visual worker (update_shared_state=False) не читает активные session paths/FPS/timing: только explicit context, иначе оценочный fallback FPS 60. Предварительно отменённая задача не запускает FFmpeg. Нулевой exit без кадров или с неполным хвостом rawvideo получает no_decoded_frames / incomplete_rawvideo. Ненулевой exit сохраняет ffmpeg_error; отказ optional log сохраняется как ffmpeg_log_error в результате, не меняет decode status. Положительные утверждения PTS/DTS/dup/drop/stalls требуют наличия соответствующего измерения. Старые verdict status остаются совместимыми; анализ без движения/данных не доказывает плавность.

Проверки: verify_diagnostics_v72.py, verify_services_v63.py. Отмена во время блокирующего stdout.read ещё не является bounded cancellation; отдельная задача. Аппаратные тесты не выполнялись.

## v73: отмена и публикация отчётов

Visual rawvideo reader единолично читает/закрывает stdout, bounded queue maxsize=4 (плюс локальный кадр reader/consumer); consumer проверяет cancel каждые 0.1 с. Тайм-аут отсутствия полного кадра 30 с и отдельный exit timeout 30 с после EOF/лимита кадров. Используется managed terminate; при отказе cleanup_pending/reader_cleanup_pending, child registry не очищается без подтверждённого exit. Отмена не гарантирует мгновенного OS termination; cleanup имеет собственные bounded waits. Отмена не меняет статус сохранённого видео.

Post-save worker latest token: cancel только выставляет event, busy снимается завершением актуального worker или отказом запуска. Статусы post_visual_analysis_cancelled/failed/completed; при write failure primary report помечает report_write_errors или frozen event фиксирует невозможность его публикации. Detached decoder сохраняет ffmpeg_command/ffmpeg_stderr_tail в своём frame report, не вызывает live FFmpeg log. Отчёты post-save атомарны через same-directory staging+fsync+replace, без mkdir; каждый sidecar независимо, primary публикуется последним. Изменения additive, schema identifier сохранён. Основные правила PTS/CFR, visual thresholds и физический pipeline не менялись.

Проверки verify_diagnostic_jobs_v73.py (22 tests), verify_diagnostics_v72.py, verify_services_v63.py. Реальные synthetic Python children, mock fault injection и искусственное видео; без физических устройств.

## v79 — problem log lifecycle

GUI owns pending size/cleanup state. Size worker returns token with total (None on failure); stale/idle results cannot release a newer operation. Thread constructor/start and size status initialization failures release their claim. Workers use existing dispatch queue; diagnostics failures do not suppress result delivery. Cleanup refresh and failure warning are independent. Retention and deletion algorithm unchanged; no guarantee for a failed queue transport or indefinitely blocked filesystem. Regression verify_problem_logs_v79.py.

Приёмка v79: 42/42 twice, 28 targeted tests, 280 repeated executions, 500 stale-token cycles per run, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v79-build-4r7k6j2u/FINAL_ACCEPTANCE.json.

## v80 — безопасная очистка логов

Auto-retention still recognizes program-owned names; manual delete-all preserves existing scope (all regular files/directories in the log root except protected/unsafe). Current recording folder, diagnostic_log_paths and current diagnostic_latest are protected before scan and again before removal. Known active post-save diagnostics cancels cleanup. Root and all ancestors must be regular directories, all descendants regular files/directories without reparse flags or symlinks. Tree snapshots (device/inode/type; file size/mtime) are compared before removal; 100000-object validation limit and a final root/leaf check. This is path-based best-effort race detection, not an atomic guarantee against hostile TOCTOU. Unknown/unsafe/unreadable paths are not removed. Explicit deletion and same expiry decision for both retention classes do not need content classification. Otherwise 04 error evidence, current JSON embedded in prose, legacy error_text and streaming JSONL are evaluated; malformed/unreadable evidence aborts removal of that folder. 0 days means no age deletion, exact boundary is kept. Current archived standalone diagnostics keep normal retention (unchanged). Success requires lstat FileNotFoundError; failed/partial session deletion retains references. Live route must be closed before successful-session deletion; GUI status refresh is best effort. Existing synchronous successful-session removal remains synchronous, not bounded. Regression verify_problem_log_deletion_v80.py.

Приёмка v80: 43/43 twice, 32 targeted tests, 320 repeated executions, isolated Windows junction fixtures (deletion mocked), isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v80-build-65pf8qe9/FINAL_ACCEPTANCE.json.

## v105 — диагностика во время захвата

GUI снимает значения настроек и геометрию. Системные запросы и версии программ собираются в фоне до первого сегмента. Запись ответа привязана к сессии и её файлу. Файлы предыдущей сессии сбрасываются до попытки создания новой папки.

В отчёте отдельно считаются интервалы с неизменным счётчиком кадров и замедления при растущем счётчике. Для каждого процесса и сегмента приводятся максимальное и конечное отставание медиавремени от монотонных часов относительно первого замера. При отставании от 0,5 с либо устаревшем отчёте откладываются дополнительные опросы GPU и поиск процессов с высокой нагрузкой. По росту счётчика нельзя определить, менялось ли содержание экрана. См. [проверки](../../tests/verify_capture_v105.py).
