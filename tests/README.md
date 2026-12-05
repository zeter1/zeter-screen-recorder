# Regression tests / Регрессионные проверки

All 63 existing verification scripts are stored here. Run them through the isolated verification runner from the repository root:

    python scripts/check_project.py --full
    python scripts/check_project.py --test verify_project.py

Do not run the scripts directly in the working copy. The runner preserves the original test bytes and copies them into the root of a disposable execution tree, retaining legacy imports and relative fixture paths. Reports and source SHA-256 evidence are written under work/.

Все существующие проверки сохранены без изменения содержимого. Запускайте их через изолированный runner; не импортируйте приложение из рабочей копии.
