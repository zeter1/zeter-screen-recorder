# Воспроизводимость сборки

Windows x64, CPython 3.13: [constraints-win-py313.txt](../constraints-win-py313.txt) фиксирует наблюдаемый набор 17 runtime/build пакетов и их активных зависимостей. Coverage.py отдельно закреплён в [requirements-dev.txt](../requirements-dev.txt). Это не хешированный lock всех wheel и не доказательство побайтной воспроизводимости EXE. Python 3.12 сохраняет отдельную CI-матрицу до проверки совместимости.

В отдельном venv:
```powershell
python -m pip install -r requirements.txt -r requirements-dev.txt -c constraints-win-py313.txt
python -m pip install pyinstaller -c constraints-win-py313.txt
python -m pip check
python scripts/check_project.py --full --coverage --nvenc --gui-smoke
```

Сборка только в свежей source-only копии: scripts/build_windows_exe.ps1 удаляет build/dist внутри своего корня. Не использовать её для перезаписи прежних результатов. Записывать версии Python, PyInstaller, FFmpeg/FFprobe, хеши входных бинарников, хеши исходников и EXE. Проверять packaged smoke и isolated GUI smoke на точном EXE. Не публиковать release или Git без разрешения.

## Результат v68

Два полных isolated suite по 31 этапу PASS (исходное и чистое окружение), две успешные сборки и GUI smoke. Оба EXE включают одинаковые 58 исходников и два FFmpeg/FFprobe бинарника по SHA-256. EXE различаются размером и SHA, поэтому доказана функциональная воспроизводимость процесса, не побайтная. Чистая сборка выбрана в dist/v68-dispatch-contracts. Доказательства: work/v68-clean-build-lycfw74v/FINAL_ACCEPTANCE.json, build.log, archive_evidence.json; work/v68-build-p97vf28d/build_environment.json, clean_install_report.json, archive_evidence.json.

## Результат v72

Сборка 2026-12-01-diagnostic-integrity-v72: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v71. Новая source-only копия work/v72-build-33ciqwt0. Полная регрессия 35/35 PASS, packaging smoke exit 0, изолированный GUI 10/10 PASS; 60 встроенных исходников и 2 бинарника совпали по SHA-256. EXE dist\v72-diagnostic-integrity\Screen-Recorder-Pro-v72.exe; 235984756 bytes; SHA-256 f4b34c34065d73c3bab8cfa92edd1826abb00e278ecadb98d24d2d3c3fe848d4. Не доказана побайтная воспроизводимость повторной сборки; аппаратные устройства и remote CI не проверены. Отчёт work/v72-build-33ciqwt0/FINAL_ACCEPTANCE.json.

## Результат v73

Сборка 2026-12-01-diagnostic-jobs-v73: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v72. Fresh source-only copy work/v73-build-ccef7evo; 36/36 PASS; packaging smoke exit 0; isolated GUI 10/10; 60 встроенных исходников и 2 бинарника exact SHA-256. EXE dist\v73-diagnostic-jobs\Screen-Recorder-Pro-v73.exe; 235994365 bytes; SHA-256 f966233dbb6e35a7f7717e6a3e209905bf211ab9a99ff752f4f12749ef872892. Предыдущие v71/v72 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v73-build-ccef7evo/FINAL_ACCEPTANCE.json.

## Результат v74

Сборка 2026-12-01-webcam-ownership-v74: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v73. Fresh source-only copy work/v74-build-aqfcsevr; 37/37 PASS; packaging smoke exit 0; isolated GUI 10/10; 60 встроенных исходников и 2 бинарника exact SHA-256. EXE dist\v74-webcam-ownership\Screen-Recorder-Pro-v74.exe; 236001336 bytes; SHA-256 0dfef7545efe36044ba31dec383ac1e152b50073c672fe7d1edfb0b952a384b8. Предыдущие v71–v73 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v74-build-aqfcsevr/FINAL_ACCEPTANCE.json.

## Результат v75

Сборка 2026-12-01-ui-edges-v75: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v74. Fresh source-only copy work/v75-build-_x27d2ft; 38/38 PASS; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 встроенных исходников и 2 бинарника exact SHA-256. EXE dist\v75-ui-edges\Screen-Recorder-Pro-v75.exe; 236003971 bytes; SHA-256 f0aac4aa5e5cffbabcf50379a9ce3ce224890ff270b307c8367410b83ae2cfe1. Предыдущие v71–v74 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v75-build-_x27d2ft/FINAL_ACCEPTANCE.json.

## Результат v76

Сборка 2026-12-02-annotation-ownership-v76: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v75. Fresh source-only copy work/v76-build-prv1c2e4; 39/39 PASS; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 встроенных исходников и 2 бинарника exact SHA-256. EXE dist\v76-annotation-ownership\Screen-Recorder-Pro-v76.exe; 236007851 bytes; SHA-256 46f052c4df1392fb971e9f59d195e6757edb736b16a5f9a234dfaf4b13179559. Предыдущие v71–v75 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v76-build-prv1c2e4/FINAL_ACCEPTANCE.json.

## Результат v77

Сборка 2026-12-02-annotation-geometry-v77: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v76. Fresh source-only copy work/v77-build-knf0i52w; 40/40 PASS; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v77-annotation-geometry\Screen-Recorder-Pro-v77.exe; 236014036 bytes; SHA-256 b6a917f9aeeb9056474c1a34591d239241639b025dda942d293b7e9eab16355e. Предыдущие v71–v76 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v77-build-knf0i52w/FINAL_ACCEPTANCE.json.

## Результат v78

Сборка 2026-12-02-toolbar-lifecycle-v78: закреплённое окружение v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v77. Fresh source-only copy work/v78-build-i5_fqprw; 41/41 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v78-toolbar-lifecycle\Screen-Recorder-Pro-v78.exe; 236020941 bytes; SHA-256 1ce5a67238bcd79a3ff4576b13cc886842981615b0c3ee28cd477d381d629792. Предыдущие v71–v77 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v78-build-i5_fqprw/FINAL_ACCEPTANCE.json.

## Результат v79

Сборка 2026-12-02-problem-log-lifecycle-v79: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v78. Fresh source-only copy work/v79-build-4r7k6j2u; 42/42 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v79-problem-log-lifecycle\Screen-Recorder-Pro-v79.exe; 236021941 bytes; SHA-256 de8f59fef2d71b713364cd35bd47f351db1d34d7fcc1b4a1f5e6317b0aa29cf3. Предыдущие v71–v78 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v79-build-4r7k6j2u/FINAL_ACCEPTANCE.json.

## Результат v80

Сборка 2026-12-02-problem-log-deletion-v80: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v79. Fresh source-only copy work/v80-build-65pf8qe9; 43/43 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v80-problem-log-deletion\Screen-Recorder-Pro-v80.exe; 236029821 bytes; SHA-256 1aebfdb2e5a1680caf0608b863a0485ad7925ed068220df063a7cc53a5d37bdd. Предыдущие v71–v79 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v80-build-65pf8qe9/FINAL_ACCEPTANCE.json.

## Результат v81

Сборка 2026-12-02-preflight-resilience-v81: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v80. Fresh source-only copy work/v81-build-f06pf7ry; 44/44 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v81-preflight-resilience\Screen-Recorder-Pro-v81.exe; 236033048 bytes; SHA-256 f23cb77be7b424a5867ac4cef903d36ddf83913a6a395c6e282a68439789eae9. Предыдущие v71–v80 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v81-build-f06pf7ry/FINAL_ACCEPTANCE.json.

## Результат v82

Сборка 2026-12-02-managed-popen-v82: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v81. Fresh source-only copy work/v82-build-2mnmgqqe; 45/45 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v82-managed-popen\Screen-Recorder-Pro-v82.exe; 236034033 bytes; SHA-256 d65ffd28650fe49813869add22650367aca9004008c16aff92edf62a359f88b0. Предыдущие v62–v81 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v82-build-2mnmgqqe/FINAL_ACCEPTANCE.json. После финального readback допускается безопасная очистка только подтверждённого дубликата EXE и архивов .pkg/.pyz/base_library.zip; отчёты и исходники остаются.

## Результат v83

Сборка 2026-12-02-process-cleanup-v83: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v82. Fresh source-only copy work/v83-build-qi_2tu8p; 46/46 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v83-process-cleanup\Screen-Recorder-Pro-v83.exe; 236035205 bytes; SHA-256 71b8d99d9db739e4328ed8dc01d5eccd17d5dbf1b65830b9bc3af0cd195d519a. Предыдущие v62–v82 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v83-build-qi_2tu8p/FINAL_ACCEPTANCE.json. После финального readback допускается безопасная очистка только подтверждённого дубликата EXE и архивов .pkg/.pyz/base_library.zip; отчёты и исходники остаются.

## Результат v84

Сборка 2026-12-02-capability-cache-v84: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v83. Fresh source-only copy work/v84-build-sb_pmw7j; 47/47 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v84-capability-cache\Screen-Recorder-Pro-v84.exe; 236033543 bytes; SHA-256 4933a06b524a68e099d5f878fc4e9336b0e8b6e346dbb54e5225dcf0e66dc12f. Предыдущие v62–v83 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v84-build-sb_pmw7j/FINAL_ACCEPTANCE.json. После финального readback допускается безопасная очистка только подтверждённого дубликата EXE и архивов .pkg/.pyz/base_library.zip; отчёты и исходники остаются.

## Результат v85

Сборка 2026-12-02-timer-lifecycle-v85: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v84. Fresh source-only copy work/v85-build-lk71718w; 48/48 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v85-timer-lifecycle\Screen-Recorder-Pro-v85.exe; 236035580 bytes; SHA-256 50adc3980b122f4ba9d8f8ed5210670fc7e3286d35a07bbd008fd90ed1251577. Предыдущие v62–v84 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v85-build-lk71718w/FINAL_ACCEPTANCE.json. После финального readback допускается безопасная очистка только подтверждённого дубликата EXE и архивов .pkg/.pyz/base_library.zip; отчёты и исходники остаются.

## Результат v86

Сборка 2026-12-02-screenshot-lifecycle-v86: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v85. Fresh source-only copy work/v86-build-jb0c0ypy; 49/49 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v86-screenshot-lifecycle\Screen-Recorder-Pro-v86.exe; 236045172 bytes; SHA-256 54f1eb5483912ac324686f3530662c2efd3e87a98627f5d23e0c2eaab0db83b4. Предыдущие v62–v85 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v86-build-jb0c0ypy/FINAL_ACCEPTANCE.json.

## Результат v87

Сборка 2026-12-02-hotkey-delivery-v87: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v86. Fresh source-only copy work/v87-build-jrojwe8_; 50/50 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v87-hotkey-delivery\Screen-Recorder-Pro-v87.exe; 236048571 bytes; SHA-256 12381dc06b14494c0e1273816fac96680636c3277dd949c46f4489a818b4123b. Предыдущие v62–v86 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v87-build-jrojwe8_/FINAL_ACCEPTANCE.json.

## Результат v88

Сборка 2026-12-02-gui-poll-lifecycle-v88: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v87. Fresh source-only copy work/v88-build-lnbwxy2f; 51/51 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v88-gui-poll-lifecycle\Screen-Recorder-Pro-v88.exe; 236050969 bytes; SHA-256 dd1d8d4764e369be4eddb829e4f65f28fcbd62a6963cfb2265459087e966e825. Предыдущие v62–v87 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v88-build-lnbwxy2f/FINAL_ACCEPTANCE.json.

## Результат v89

Сборка 2026-12-02-shutdown-cleanup-v89: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v88. Fresh source-only copy work/v89-build-re07g5gi; 52/52 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v89-shutdown-cleanup\Screen-Recorder-Pro-v89.exe; 236050928 bytes; SHA-256 ecc65ae9401147206fd708e94c79cbc8f32c3532f90dbf1e8285753dccc9d6a9. Предыдущие v62–v88 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v89-build-re07g5gi/FINAL_ACCEPTANCE.json.

## Результат v90

Сборка 2026-12-02-shutdown-poll-v90: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v89. Fresh source-only copy work/v90-build-7px1vcrp; 53/53 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v90-shutdown-poll\Screen-Recorder-Pro-v90.exe; 236051380 bytes; SHA-256 71b8be8407b0975615f28fdd909016d17b269b3f43068cbd61eb580aa414ae58. Предыдущие v62–v89 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v90-build-7px1vcrp/FINAL_ACCEPTANCE.json.

## Результат v91

Сборка 2026-12-02-pause-exit-v91: v68-clean-build-venv, pip check PASS, набор пакетов и SHA-256 FFmpeg/FFprobe совпали с v90. Fresh source-only copy work/v91-build-9uyjmxop; 54/54 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v91-pause-exit\Screen-Recorder-Pro-v91.exe; 236051825 bytes; SHA-256 15a32cf341c0a5a716fe3d8d97b7e6bcc832d6e09f3e998bdcd0c5ffac4eaad7. Предыдущие v62–v90 EXE не изменены. Побайтная повторяемость и live hardware не доказаны. Отчёт work/v91-build-9uyjmxop/FINAL_ACCEPTANCE.json.

## v92 result

Build 2026-12-02-finalize-exit-v92: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v91. Fresh source-only copy work/v92-build-fs22i064; 55/55 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v92-finalize-exit\Screen-Recorder-Pro-v92.exe; 236056916 bytes; SHA-256 1eef0ccd6eac488c932f4cabae2f65820a2391a478dc2c906ea1af4a2c940c4d. Previous v62-v91 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v92-build-fs22i064/FINAL_ACCEPTANCE.json.

## v93 result

Build 2026-12-02-worker-diagnostics-v93: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v92. Fresh source-only copy work/v93-build-mdcdooac; 56/56 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v93-worker-diagnostics\Screen-Recorder-Pro-v93.exe; 236056971 bytes; SHA-256 652171a8b8ad4b0e8f2ef1e1259c6fe06b7740817d61a8f5c5c44a7d7a343ecf. Previous v62-v92 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v93-build-mdcdooac/FINAL_ACCEPTANCE.json.

## v94 result

Build 2026-12-02-worker-handoff-v94: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v93. Fresh source-only copy work/v94-build-bsf5rbig; 57/57 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v94-worker-handoff\Screen-Recorder-Pro-v94.exe; 236060323 bytes; SHA-256 998b49e63cf84f02dd37e0253345babdf0fd8a6f99bd8e70ad4d0b8f551e10e4. Previous v62-v93 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v94-build-bsf5rbig/FINAL_ACCEPTANCE.json.

## v95 result

Build 2026-12-02-stop-launch-v95: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v94. Fresh source-only copy work/v95-build-2sc44b6e; 58/58 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v95-stop-launch\Screen-Recorder-Pro-v95.exe; 236065171 bytes; SHA-256 0612a3cbbd6ad2e2d6574375fe1cf9929175c954448dfa69a8157e4ecc7a6631. Previous v62-v94 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v95-build-2sc44b6e/FINAL_ACCEPTANCE.json.

## v96 result

Build 2026-12-02-pause-handoff-v96: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v95. Fresh source-only copy work/v96-build-4ttosy8r; 59/59 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v96-pause-handoff\Screen-Recorder-Pro-v96.exe; 236067215 bytes; SHA-256 802a6ace8fda1fcc1918780ff3b132cee66344095a5b2d427711e5cb848f7670. Previous v62-v95 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v96-build-4ttosy8r/FINAL_ACCEPTANCE.json.

## v97 result

Build 2026-12-02-pause-launch-v97: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v96. Fresh source-only copy work/v97-build-x5f6qg5s; 60/60 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v97-pause-launch\Screen-Recorder-Pro-v97.exe; 236068329 bytes; SHA-256 be9fb44da89d1284a303eca8fd4efd17159d816f28af282c3bf97c61a950d2d0. Previous v62-v96 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v97-build-x5f6qg5s/FINAL_ACCEPTANCE.json.

## v98 result

Build 2026-12-02-resume-transition-v98: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v97. Fresh source-only copy work/v98-build-ew16ojbl; 61/61 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v98-resume-transition\Screen-Recorder-Pro-v98.exe; 236070644 bytes; SHA-256 401cab399c9dfd4319ccf5ec8bc7f7438d8da28b885c59170a89951e26f59cbd. Previous v62-v97 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v98-build-ew16ojbl/FINAL_ACCEPTANCE.json.

## v99 result

Build 2026-12-02-restart-completion-v99: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v98. Fresh source-only copy work/v99-build-n48ikigh; 62/62 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v99-restart-completion\Screen-Recorder-Pro-v99.exe; 236072458 bytes; SHA-256 e2ee1499291f09ba82de8abf98ba979d07b8e344c0eed131a7b88c3c7df4c192. Previous v62-v98 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v99-build-n48ikigh/FINAL_ACCEPTANCE.json.

## v100 result

Build 2026-12-02-restart-launch-v100: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v99. Fresh source-only copy work/v100-build-htli6r2v; 63/63 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v100-restart-launch\Screen-Recorder-Pro-v100.exe; 236074747 bytes; SHA-256 09ccae1c542ef767ec83428dbc90adb77098c471c5c60330c1e7c5cc1591e525. Previous v62-v99 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v100-build-htli6r2v/FINAL_ACCEPTANCE.json.

## v101 result

Build 2026-12-02-restart-poll-v101: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v100. Fresh source-only copy work/v101-build-m8i5auan; 64/64 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v101-restart-poll\Screen-Recorder-Pro-v101.exe; 236075584 bytes; SHA-256 1e923d48390ebb1caceed09231bdd7e965461e75eefc9bb894d36b8b447d04e8. Previous v62-v100 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v101-build-m8i5auan/FINAL_ACCEPTANCE.json.

## v102 result

Build 2026-12-02-restart-worker-v102: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v101. Fresh source-only copy work/v102-build-0ipuamrz; 65/65 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v102-restart-worker\Screen-Recorder-Pro-v102.exe; 236077340 bytes; SHA-256 86569dd4e7806459c32d1422d83879a06013105ecc6f7c925a9e7454b0bb539b. Previous v62-v101 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v102-build-0ipuamrz/FINAL_ACCEPTANCE.json.

## v103 result

Build 2026-12-02-restart-delivery-v103: v68-clean-build-venv, pip check PASS, package set and FFmpeg/FFprobe hashes identical to v102. Fresh source-only copy work/v103-build-piuosdas; 66/66 PASS twice; packaging smoke exit 0; isolated frozen general/settings GUI 10/10; 60 embedded sources and 2 binaries exact SHA-256. EXE dist\v103-restart-delivery\Screen-Recorder-Pro-v103.exe; 236078489 bytes; SHA-256 3e066d4c708e14079ff4d8732f7dfd005e5baa0aef754619cc4c35f3fd51d34b. Previous v62-v102 EXEs unchanged. Byte-for-byte rebuild and live hardware not verified. Evidence: work/v103-build-piuosdas/FINAL_ACCEPTANCE.json.
