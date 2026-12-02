# ADR 009 — Background jobs v69

Контекст: 7 fault-injection RED: initial/re-poll scheduler errors, widget failure, stale callbacks, mutable command и shutdown busy. Дублированная логика media pollers создавала разные условия отказа.

Решение: выделить Job с GUI-owned slot, Events и Queue. Планировать after до запуска worker, сохранять ownership до завершения отменённого worker, отменять GUI delivery при exit, проверять token в критических этапах экспорта. Не прерывать чужие процессы и не подменять managed registry. Уведомление об ошибке не зависит от логирования. Сохранены FileToolsMixin API и modal trim поведение.

Ограничения: cooperative cancellation не прерывает blocking communicate/validate самостоятельно; уже начатая атомарная публикация может завершиться. Отменённый worker нельзя запускать повторно до окончания его функциональных эффектов. Сервис не владеет FFmpeg process registry. Остальные background workers не мигрировали. Проверки: verify_jobs_v69.py, прежние export tests, expanded isolated GUI smoke.
