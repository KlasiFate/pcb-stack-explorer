# Проверка выделенного репозитория — 2026-12-04

- 14 тестов `python3 -m unittest -v test_sweep test_lowloss` пройдены в отдельной копии.
- `node verify_lowloss_report.cjs`: проверены все 3 225 строки, сортировка, фильтры, CSV, детализация стека и SVG.
- Численные данные и готовые HTML совпадают с исходным исследованием. В двух исторических FR4 JSON изменено только поле `catalog_path` на относительный путь.
- Проверены локальные ссылки начальной страницы и новой документации; зависимости от личного пути исходного проекта отсутствуют.
- Новые документы: контекст агента, порядок совместной работы, список компактных кандидатов, происхождение данных.

# Low-loss update — 2026-12-04

- Interactive UI checked in **real Chromium 140.0.7339.16** using Playwright and a local `file://` URL: header click/toggle, Shift-click priorities, synchronized selectors, filters, keyboard/mouse row selection, plot point selection, panel close/reset and real CSV download. All 3225 rows render; no console/page errors. Evidence: `lowloss-results/browser-check/browser-validation.json` and `interactive-table.png`; runner: `verify_lowloss_browser.cjs`. Screenshot visually inspected.
- Full table update: all 3225 feasible stack/geometry rows render at once. Three sort priorities and independent directions were checked, including rounded 0.1 dB/m buckets before width, raw-loss sorting, all other criteria, four frequencies and CSV order. Filter/stack-detail/empty-result checks pass. This remains a Node DOM-stub functional check, not a visual browser audit.
- The table update does not change calculation inputs or results; prior hashes of all calculation/CSV/validation data were checked unchanged before repackaging.
- 14 unit tests passed (`python3 -m unittest -v test_sweep test_lowloss`).
- 3225 stack/geometry rows checked against W/S/envelope and the numerical 85 Ω target.
- Outputs: 12900 feasible frequency rows (3225 × 4) and 7377 nominal stack recipes.
- Fine-mesh/domain/Wheeler-step checks for the best point of every family: [VALIDATION.md](lowloss-results/VALIDATION.md).
- Offline HTML functional smoke passed: frequency/material/Cu/loss/search filters, stack details, CSV export and SVG generation. This is a Node DOM-stub check, not a visual browser audit.
- All six material families retain conditional JLC full-stack/supply status.

---

# Проверка результата

- 9 автоматических тестов Python пройдены: ограничения геометрии, заводская медь, неизвестный Df, статус custom, энергетический баланс и физические инварианты.
- Проверены все найденные геометрии: 18 уникальных в заводском исследовании и 27 в custom (часть общая). W/S, 2W+S, заводские минимумы и отклонение от 85 Ω соответствуют конфигурации.
- На каждой посчитанной форме неизвестный реальный Df остаётся null; сценарные потери находятся в отдельных колонках.
- Сходимость пяти различных допустимых сечений: изменения Z ≤0,050 Ω, потерь меди ≤0,05%, Kdf ≤0,06% при проверенных численных уточнениях. Это не допуск физической модели.
- Фильтры, сортировка, выбор Df, выгрузка CSV и формирование SVG двух HTML-отчётов прошли smoke-проверку JavaScript в Node с имитацией DOM. Отдельный браузер для визуальной проверки не использовался.
- Скрипт проверки интерфейса: `node verify_report.cjs results/review.html custom-results/review.html`.
- Полная версия Python, NumPy/SciPy и контрольные суммы входов/модели сохранены в `environment.json`.
- Проект KiCad и старый калькулятор не изменялись.
