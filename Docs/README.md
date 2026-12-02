# Документация проекта Screen Recorder Pro

Эта папка помогает Codex и разработчику быстро понять проект и вносить изменения без регрессий.

## Быстрый вход ИИ

- [generated/EXCEPTION_MAP.md](generated/EXCEPTION_MAP.md) — инвентаризация silent except по категориям для ревью.
- [ADR 003](ADR/003_services_v63.md) — worker истории, владение процессами, точный экспорт и safe GUI smoke.

- [AI_TASK_ROUTER.md](AI_TASK_ROUTER.md) — компактные запросы к карте, маршруты и паспорта подсистем.
- [KNOWN_ISSUES.md](KNOWN_ISSUES.md) — подтверждённые дефекты и открытые риски.
- [REFACTORING_ROADMAP.md](REFACTORING_ROADMAP.md) — порядок безопасных переносов.
- [ADR 002](ADR/002_audit_maintenance_v62.md) — контракты и решения v62.

- [AI_QUICK_START.md](AI_QUICK_START.md) — маршрутизация по задачам.
- [STATE_AND_DEPENDENCIES.md](STATE_AND_DEPENDENCIES.md) — владельцы состояния и границы потоков.
- [generated/CODE_MAP.md](generated/CODE_MAP.md) — автоматически обновляемый индекс.
- [TEST_MATRIX.md](TEST_MATRIX.md) — проверки и границы доказательств.
- [ADR 001](ADR/001_incremental_refactoring.md) — стратегия рефакторинга.

## Рекомендуемый порядок чтения

1. [`../AGENTS.md`](../AGENTS.md) — обязательные правила работы.
2. [`01_PROJECT_OVERVIEW.md`](01_PROJECT_OVERVIEW.md) — назначение и текущая стабильная база.
3. [`02_CODE_MAP.md`](02_CODE_MAP.md) — где находится каждая подсистема.
4. [`03_RECORDING_PIPELINE.md`](03_RECORDING_PIPELINE.md) — путь кадра и критические инварианты плавности.
5. [`04_AUDIO_PIPELINE.md`](04_AUDIO_PIPELINE.md) — микрофон, системный звук и выравнивание.
6. [`05_THREADING_AND_PROCESSES.md`](05_THREADING_AND_PROCESSES.md) — Tkinter, потоки и FFmpeg-процессы.
7. [`06_DIAGNOSTICS_AND_LOGS.md`](06_DIAGNOSTICS_AND_LOGS.md) — структура логов 00–15 и правила интерпретации.
8. [`07_DEVELOPMENT_AND_TESTING.md`](07_DEVELOPMENT_AND_TESTING.md) — безопасный workflow и проверки.
9. [`08_TROUBLESHOOTING.md`](08_TROUBLESHOOTING.md) — диагностика типовых проблем.
10. [`09_RELEASE_CHECKLIST.md`](09_RELEASE_CHECKLIST.md) — проверка перед выдачей новой версии.

## Быстрый выбор документа по задаче

| Задача | Сначала открыть |
|---|---|
| Рывки, FPS, ускорение видео | `03_RECORDING_PIPELINE.md`, `06_DIAGNOSTICS_AND_LOGS.md` |
| Нет системного звука | `04_AUDIO_PIPELINE.md`, `08_TROUBLESHOOTING.md` |
| Ошибка при старте записи | `02_CODE_MAP.md`, `08_TROUBLESHOOTING.md` |
| Зависание GUI или оставшийся ffmpeg.exe | `05_THREADING_AND_PROCESSES.md` |
| Настройки, пути, перенос проекта | `01_PROJECT_OVERVIEW.md`, `02_CODE_MAP.md` |
| Рефакторинг модулей | `02_CODE_MAP.md`, `07_DEVELOPMENT_AND_TESTING.md` |
| Подготовка новой версии | `09_RELEASE_CHECKLIST.md` |

## v64

- [EXCEPTION_REVIEW_V64.md](EXCEPTION_REVIEW_V64.md) — контексты критических silent handlers, реальные дефекты и следующие проверки.
- [HARDWARE_QA.md](HARDWARE_QA.md) — безопасные режимы desktop/long recording QA.
- [ADR 004](ADR/004_desktop_audit_v64.md) — границы event handlers, state, failure paths.

## v65

- [ADR 005](ADR/005_resource_safety_v65.md) — контракты владения hooks, preflight и индикаторами звука.
- [HARDWARE_QA](HARDWARE_QA.md) — новый режим непрерывного теста.

## v66

- [ADR 006](ADR/006_data_safety_v66.md) — история, корзина, владение процессом.
- [EXCEPTION_REVIEW_V66](EXCEPTION_REVIEW_V66.md) — реестр критических контекстов и границы ревью.

- [Полные правила ИИ](AGENT_RULES_DETAILED.md) — сохранённый подробный контракт; короткий AGENTS.md служит входом.

## v67

- [ADR 007](ADR/007_fault_paths_v67.md) — обязательные эффекты независимо от диагностики и retry чтения.
- [TEST_MATRIX](TEST_MATRIX.md) — измерение покрытия.
- [Измеренный baseline покрытия v67](COVERAGE_BASELINE_V67.md) — модули для приоритетных тестов.

## v68

- [ADR 008](ADR/008_dispatch_contracts_v68.md) и [контракт dispatcher](contracts/dispatch.md).
- [Машиночитаемые ограничения](architecture_contract.json) и [воспроизводимость сборки](BUILD_REPRODUCIBILITY.md).
- [Измеренный baseline покрытия v68](COVERAGE_BASELINE_V68.md) — отчёт expanded GUI scope и оставшиеся зоны.

## v69

- [ADR 009](ADR/009_background_jobs_v69.md) — жизненный цикл задач, отмена и GUI delivery.
- [Контракт экспорта](contracts/export.md), [настройки](contracts/settings.md).
- [Измеренный baseline покрытия v69](COVERAGE_BASELINE_V69.md) — расширенные GUI checks и оставшиеся зоны.

## v70

- [ADR 010](ADR/010_refresh_safety_v70.md) — history/device refresh и отказоустойчивость.
- [Контракт истории](contracts/history.md), [аудио](contracts/audio.md).
- [Измеренный baseline покрытия v70](COVERAGE_BASELINE_V70.md).

## v71

- [ADR 011](ADR/011_hotkey_ownership_v71.md) — ownership, stale capture и native timeout.
- [Контракт dispatcher](contracts/dispatch.md).
- [Измеренный baseline покрытия v71](COVERAGE_BASELINE_V71.md).

## v72

- [Контракт диагностики](contracts/diagnostics.md) — достоверность decode, detached context, измерения и отмена.
- [Измеренный baseline покрытия v72](COVERAGE_BASELINE_V72.md).

## v73

- [Контракт диагностики](contracts/diagnostics.md) — bounded reader, cancel/timeout, terminal reports и atomic write.
- [Измеренный baseline покрытия v73](COVERAGE_BASELINE_V73.md).

## v74

- [Контракт UI/webcam](contracts/ui.md), [известные ограничения](KNOWN_ISSUES.md), [матрица проверок](TEST_MATRIX.md).

- [Измеренный baseline покрытия v74](COVERAGE_BASELINE_V74.md).

## v75

- [UI/webcam and annotation contract](contracts/ui.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).

- [Измеренный baseline покрытия v75](COVERAGE_BASELINE_V75.md).

## v76

- [UI/annotation ownership](contracts/ui.md), [Escape dispatch](contracts/dispatch.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).

- [Измеренный baseline покрытия v76](COVERAGE_BASELINE_V76.md).

## v77

- [UI/annotation geometry](contracts/ui.md), [dispatch](contracts/dispatch.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v77](COVERAGE_BASELINE_V77.md).

## v78

- [UI/annotation toolbar lifecycle](contracts/ui.md), [dispatch](contracts/dispatch.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v78](COVERAGE_BASELINE_V78.md).

## v79

- [Problem log lifecycle](contracts/diagnostics.md), [dispatch](contracts/dispatch.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Measured candidate coverage](COVERAGE_BASELINE_V79.md).

## v80

- [Problem log deletion and retention](contracts/diagnostics.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v80](COVERAGE_BASELINE_V80.md).

## v81

- [Preflight and process contract](contracts/processes.md), [recording](contracts/recording.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v81](COVERAGE_BASELINE_V81.md).

## v82

- [Managed process contract](contracts/processes.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v82](COVERAGE_BASELINE_V82.md).

## v83

- [Managed process contract](contracts/processes.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v83](COVERAGE_BASELINE_V83.md).

## v84

- [Managed process and capability contract](contracts/processes.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v84](COVERAGE_BASELINE_V84.md).

## v85

- [Timer lifecycle contract](contracts/processes.md), [known issues](KNOWN_ISSUES.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v85](COVERAGE_BASELINE_V85.md).

## v86

- [Screenshot dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v86](COVERAGE_BASELINE_V86.md).

## v87

- [Hotkey dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v87](COVERAGE_BASELINE_V87.md).

## v88

- [GUI dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v88](COVERAGE_BASELINE_V88.md).

## v89

- [GUI dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v89](COVERAGE_BASELINE_V89.md).

## v90

- [GUI dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v90](COVERAGE_BASELINE_V90.md).

## v91

- [GUI dispatch contract](contracts/dispatch.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Измеренный baseline покрытия v91](COVERAGE_BASELINE_V91.md).

## v92

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [UI contract](contracts/ui.md), [tests](TEST_MATRIX.md).
- [Measured v92 coverage](COVERAGE_BASELINE_V92.md).

## v93

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v93 coverage](COVERAGE_BASELINE_V93.md).

## v94

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v94 coverage](COVERAGE_BASELINE_V94.md).

## v95

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v95 coverage](COVERAGE_BASELINE_V95.md).

## v96

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v96 coverage](COVERAGE_BASELINE_V96.md).

## v97

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v97 coverage](COVERAGE_BASELINE_V97.md).

## v98

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v98 coverage](COVERAGE_BASELINE_V98.md).

## v99

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v99 coverage](COVERAGE_BASELINE_V99.md).

## v100

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v100 coverage](COVERAGE_BASELINE_V100.md).

## v101

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v101 coverage](COVERAGE_BASELINE_V101.md).

## v102

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v102 coverage](COVERAGE_BASELINE_V102.md).

## v103

- [GUI dispatch contract](contracts/dispatch.md), [Recording contract](contracts/recording.md), [tests](TEST_MATRIX.md).
- [Measured v103 coverage](COVERAGE_BASELINE_V103.md).
