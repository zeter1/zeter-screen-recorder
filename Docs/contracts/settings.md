# Паспорт: настройки

- [settings_model.py](../../screen_recorder/settings_model.py) — AppSettings TypedDict (не runtime validator), правила NUMERIC_SETTINGS, parse_setting_number, normalize_setting_bool. Старые импорты из settings.py сохранены.
- [settings.py](../../screen_recorder/mixins/settings.py) — load_settings, normalize_loaded_settings, save_settings, default/reset; [ui_settings.py](../../screen_recorder/mixins/ui_settings.py) — Tk.
- Частичные legacy-словари и неизвестные ключи сохраняются. Не заменить runtime dict неизменяемым объектом без миграции. Не затирать хороший backup повреждённым основным JSON. Геометрия и настройки устройств нормализуются независимо.
- В GUI читаются Tk variables; в worker — обычные snapshots. TypedDict описывает известные нормализованные ключи, не создаёт новый источник истины. freeze_recording_settings создаёт immutable MappingProxyType из скаляров и tuple ключей, используемый в recording_settings_snapshot. Диагностический потребитель делает dict(snapshot); runtime settings.json по-прежнему dict.
- Проверки: verify_settings_recovery.py, verify_ui_responsiveness.py, verify_project.py, verify_maintenance_v62.py.

Дополнительные проверки v63: verify_services_v63.py.

v64: отказ записи при legacy migration возвращает нормализованные настройки в памяти и регистрирует settings_legacy_migration_failed, не сообщая об успешной публикации. verify_settings_recovery.py проверяет повторную попытку и сохранность оригинала.

## v69

Расширенный реальный Tk smoke (packaging_gui_smoke.py, только isolated marker) проверяет построение lazy вкладок при первом поиске, приоритет видео для запроса «битрейт», активацию найденного элемента, пустой поиск, lock/readonly, отклонение неверной draft и deferred commit валидного срока хранения с readback из тестового JSON. Устройства, hooks, tray и миграция отключены. Пять проверок settings_checks дополняют пять основных сценариев.
