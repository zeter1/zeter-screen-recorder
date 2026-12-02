# Правила для screen_recorder/

Обязательны [корневые правила](../AGENTS.md). Перед изменением метода проверяй MRO, callers, self fields, поток и владельца. Подробные правила: [полный контракт](../Docs/AGENT_RULES_DETAILED.md).

- История/корзина: [history](../Docs/contracts/history.md); запись JSON только repository, UI отвечает за generation/rollback.
- Экспорт: [export](../Docs/contracts/export.md); staging, no overwrite, managed process, UI-only busy.
- Захват: [recording](../Docs/contracts/recording.md); не менять ddagrab/NVENC/CFR вместе с рефакторингом.
- Звук: [audio](../Docs/contracts/audio.md); не скрывать потерю обязательной дорожки.
- Процессы: [processes](../Docs/contracts/processes.md); ownership, gate, cleanup.
- UI/настройки: [ui](../Docs/contracts/ui.md), [settings](../Docs/contracts/settings.md).

Новые чистые модули не должны импортировать shared (runtime side effects), Tk или app без необходимости. Добавляй проверку отказа и не удаляй старый API без анализа callers.
