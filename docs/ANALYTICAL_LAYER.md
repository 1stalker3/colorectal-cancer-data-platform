# Analytical Layer — Colorectal Cancer Data Platform

## 1. Назначение

Документ описывает аналитический слой PostgreSQL для исследовательской платформы колоректального рака.

Аналитический слой предоставляет три представления:

- `research.v_case_clinical` — клиническая информация на уровне случая заболевания.
- `research.v_diagnosis_detail` — детализация отдельных клинических диагнозов.
- `research.v_patient_clinical_summary` — агрегированная информация на уровне пациента.

Представления построены поверх нормализованных таблиц схемы `research`.

**Текущий статус:**

- В `crc_schema_test` находятся исходные данные когорты: 1 study, 172 patients, 172 cases, 230 diagnoses, 545 samples и 10 387 files. Эти количества относятся к базовым таблицам, а не являются результатом проверки новой версии представлений.
- Миграции 001–009 применены к изолированной тестовой базе `crc_view_regression_test`.
- Регрессионные тесты аналитических представлений в `crc_view_regression_test` пройдены. Тестовые данные внутри проверок откатываются транзакцией.
- В `crc_research` миграции аналитического слоя не применялись.

## 2. Источник данных и исследовательская когорта

Основной источник клинических данных — GDC (Genomic Data Commons), проект TCGA-READ.

Текущая когорта содержит:

| Сущность | Количество |
|---|---:|
| Studies | 1 |
| Cases | 172 |
| Patients | 172 |
| Diagnoses | 230 |
| Samples | 545 |
| Files | 10 387 |

TCGA-READ нельзя автоматически интерпретировать как когорту, состоящую исключительно из опухолей прямой кишки. В проекте представлены несколько анатомических локализаций.

Распределение `primary_site`:

| Primary site | Cases |
|---|---:|
| Rectum | 91 |
| Rectosigmoid junction | 72 |
| Colon | 6 |
| Connective, subcutaneous and other soft tissues | 2 |
| Unknown | 1 |
| **Total** | **172** |

Для формирования более узких исследовательских когорт необходимо учитывать клиническую локализацию и характеристики диагноза, а не только принадлежность к TCGA-READ.

## 3. Архитектура аналитического слоя

### 3.1. Источники представлений

| Представление | Базовые таблицы |
|---|---|
| `v_case_clinical` | cases, diagnoses, patients, studies |
| `v_diagnosis_detail` | cases, diagnoses, patients, studies |
| `v_patient_clinical_summary` | cases, diagnoses, patients, samples, studies |

### 3.2. Гранулярность

| Представление | Одна строка соответствует | Ожидаемое количество строк |
|---|---|---:|
| `v_case_clinical` | Одному case | 172 |
| `v_diagnosis_detail` | Одному diagnosis | 230 |
| `v_patient_clinical_summary` | Одному patient | 172 |

Гранулярность является основным контрактом каждого представления. При изменении SQL необходимо повторно проверять количество строк, уникальность ключей и отсутствие нежелательного размножения записей.

### 3.3. Логика связей

`v_case_clinical`:

- Основная таблица — `research.cases`.
- `research.studies` подключается через INNER JOIN.
- `research.patients` подключается через LEFT JOIN.
- `research.diagnoses` подключается через LEFT JOIN с условием `diagnosis_is_primary_disease IS TRUE`.

`v_diagnosis_detail`:

- Основная таблица — `research.diagnoses`.
- `research.cases` и `research.studies` подключаются через INNER JOIN.
- `research.patients` подключается через LEFT JOIN.
- Сохраняются первичные, дополнительные и неклассифицированные диагнозы.

`v_patient_clinical_summary`:

- Основная таблица итоговой выборки — `research.patients`.
- `case_agg` отдельно агрегирует случаи пациента в JSONB-массив `cases`.
- `diagnosis_agg` отдельно агрегирует диагнозы.
- `sample_agg` отдельно агрегирует образцы.
- Образцы связываются со случаями по `samples.case_id = cases.case_id`.
- Группировка образцов выполняется по `cases.patient_id`, а не по `samples.patient_id`.
- Все три агрегата подключаются через LEFT JOIN.
- Для отсутствующих случаев возвращаются `case_count = 0` и `cases = []`.
- Для отсутствующих диагнозов и образцов используются COALESCE и типизированные пустые массивы.

Независимая предварительная агрегация случаев, диагнозов и образцов предотвращает размножение строк при наличии у пациента нескольких связанных записей. Представление сохраняет одну строку на пациента, в том числе если у него нет случаев, диагнозов или образцов.

**Особенность связи образцов:** принадлежность образца пациенту определяется через связанный случай: `samples.case_id → cases.case_id → cases.patient_id`. Поле `samples.patient_id` не используется в `sample_agg` для определения пациента. Поэтому образец с `samples.patient_id IS NULL` всё равно попадёт в сводку, если его `case_id` связан со случаем, у которого заполнен `patient_id`.

## 4. Представление v_case_clinical

### Назначение

Предоставляет клиническую информацию на уровне случая заболевания и его первичного диагноза.

### Поля

| Группа | Поля |
|---|---|
| Идентификаторы случая | `case_id`, `external_case_id`, `case_submitter_id` |
| Study | `study_id`, `study_source`, `study_accession`, `study_title` |
| Patient | `patient_id`, `external_patient_id`, `sex`, `vital_status` |
| Локализация | `primary_site` |
| Идентификаторы диагноза | `diagnosis_id`, `diagnosis_submitter_id` |
| Диагноз | `primary_diagnosis`, `tissue_or_organ_of_origin`, `site_of_resection_or_biopsy` |
| Классификация | `icd_10_code`, `morphology`, `classification_of_tumor`, `diagnosis_is_primary_disease` |
| Стадирование | `ajcc_pathologic_stage`, `ajcc_pathologic_t`, `ajcc_pathologic_n`, `ajcc_pathologic_m` |
| Временные характеристики | `age_at_diagnosis`, `year_of_diagnosis` |
| Дополнительные клинические сведения | `tumor_grade`, `last_known_disease_status` |

Всего: 29 столбцов.

### Особенности

Используется LEFT JOIN для первичного диагноза. Поэтому случай без диагноза, помеченного как первичный, сохраняется в представлении.

В тестовой базе:

- Всего строк: 172.
- Уникальных cases: 172.
- Cases с первичным диагнозом: 171.
- Cases без первичного диагноза: 1.
- Cases без пациента: 0.

Представление не предназначено для получения всех диагнозов случая. Для этого используется `v_diagnosis_detail`.

## 5. Представление v_diagnosis_detail

### Назначение

Предоставляет одну строку на каждый клинический диагноз с контекстом случая, пациента и исследования.

### Поля

| Группа | Поля |
|---|---|
| Идентификаторы диагноза | `diagnosis_id`, `external_diagnosis_id`, `diagnosis_submitter_id` |
| Идентификаторы случая | `case_id`, `external_case_id`, `case_submitter_id` |
| Локализация | `primary_site` |
| Patient | `patient_id`, `external_patient_id` |
| Study | `study_id`, `study_source`, `study_accession`, `study_title` |
| Диагноз | `primary_diagnosis`, `tissue_or_organ_of_origin`, `site_of_resection_or_biopsy` |
| Классификация | `icd_10_code`, `morphology`, `classification_of_tumor`, `diagnosis_is_primary_disease` |
| Стадирование | `ajcc_pathologic_stage`, `ajcc_pathologic_t`, `ajcc_pathologic_n`, `ajcc_pathologic_m` |
| Временные характеристики | `age_at_diagnosis`, `year_of_diagnosis` |
| Дополнительные сведения | `tumor_grade`, `last_known_disease_status` |

Всего: 28 столбцов.

### Особенности

Представление сохраняет все категории диагнозов:

- `diagnosis_is_primary_disease = TRUE` — первичный диагноз.
- `diagnosis_is_primary_disease = FALSE` — дополнительный диагноз.
- `diagnosis_is_primary_disease IS NULL` — неклассифицированный диагноз.

Каждая запись сохраняет собственные `diagnosis_id`, `age_at_diagnosis` и `year_of_diagnosis`.

Возраст хранится в исходных единицах — днях. Не следует усреднять возраст разных диагнозов одного пациента или автоматически преобразовывать его в возраст из demographic `age_at_index`.

В тестовой базе:

| Проверка | Результат |
|---|---:|
| Всего строк | 230 |
| Уникальных diagnosis_id | 230 |
| Первичных диагнозов | 171 |
| Дополнительных диагнозов | 58 |
| Неклассифицированных диагнозов | 1 |
| Диагнозов без пациента | 0 |

## 6. Представление v_patient_clinical_summary

### Назначение

Предоставляет агрегированную клиническую сводку на уровне пациента.

Всего: 33 столбца.

### Контракт типов PostgreSQL

| Столбцы | Тип PostgreSQL |
|---|---|
| `patient_id`, `case_count`, `study_id`, `diagnosis_count`, `primary_diagnosis_count`, `additional_diagnosis_count`, `unclassified_diagnosis_count`, `sample_count`, `tumor_sample_count`, `normal_sample_count` | `BIGINT` |
| `external_patient_id`, `sex`, `vital_status`, `study_source`, `study_accession` | `VARCHAR` |
| `study_title` | `TEXT` |
| `cases` | `JSONB` |
| `diagnosis_ids`, `sample_ids` | `BIGINT[]` |
| `age_at_diagnosis_days`, `primary_diagnosis_years` | `INTEGER[]` |
| `primary_diagnoses`, `additional_diagnoses`, `unclassified_diagnoses` | `TEXT[]` |
| `icd_10_codes`, `primary_morphologies`, `primary_stages`, `additional_icd_10_codes`, `additional_morphologies`, `unclassified_morphologies`, `external_sample_ids`, `sample_types`, `tissue_types` | `VARCHAR[]` |

Типы соответствуют фактическому описанию столбцов `research.v_patient_clinical_summary` в `crc_view_regression_test`.

### Идентификаторы и контекст

- `patient_id`
- `external_patient_id`
- `sex`
- `vital_status`
- `case_count`
- `cases` — JSONB-массив объектов со сведениями о случаях пациента.
- `study_id`
- `study_source`
- `study_accession`
- `study_title`

Каждый объект в `cases` содержит `case_id`, `external_case_id`, `submitter_id`, `primary_site` и `study_id`. Если у пациента нет связанных случаев, возвращается пустой JSONB-массив `[]`.

### Счётчики диагнозов

- `diagnosis_count`
- `primary_diagnosis_count`
- `additional_diagnosis_count`
- `unclassified_diagnosis_count`

### Идентификаторы и атрибуты диагнозов

- `diagnosis_ids`
- `primary_diagnoses`
- `icd_10_codes`
- `primary_morphologies`
- `primary_stages`
- `age_at_diagnosis_days`
- `primary_diagnosis_years`
- `additional_diagnoses`
- `additional_icd_10_codes`
- `additional_morphologies`
- `unclassified_diagnoses`
- `unclassified_morphologies`

### Счётчики и атрибуты образцов

- `sample_count`
- `tumor_sample_count`
- `normal_sample_count`
- `sample_ids`
- `external_sample_ids`
- `sample_types`
- `tissue_types`

### Правила агрегации диагнозов

Первичные диагнозы агрегируются отдельно от дополнительных и неклассифицированных.

Для первичных и дополнительных диагнозов используются DISTINCT-массивы клинических атрибутов. Поэтому эти массивы предназначены для сводного анализа, а не для восстановления точного соответствия каждого значения отдельному `diagnosis_id`.

`diagnosis_ids` сохраняет идентификаторы всех диагнозов пациента.

Для неклассифицированных диагнозов используются отдельные массивы `unclassified_diagnoses` и `unclassified_morphologies`.

Для получения полной связи каждого диагноза с его идентификаторами и возрастом следует использовать `v_diagnosis_detail`.

### Правила агрегации образцов

- `sample_count` — общее количество образцов.
- `tumor_sample_count` — образцы с `tissue_type = 'Tumor'`.
- `normal_sample_count` — образцы с `tissue_type = 'Normal'`.
- `sample_ids` — внутренние идентификаторы.
- `external_sample_ids` — внешние идентификаторы GDC.
- `sample_types` — уникальные типы образцов.
- `tissue_types` — уникальные типы тканей.

Текущая классификация:

| Sample type | Tissue type | Количество |
|---|---|---:|
| Primary Tumor | Tumor | 336 |
| Blood Derived Normal | Normal | 190 |
| Solid Tissue Normal | Normal | 18 |
| Recurrent Tumor | Tumor | 1 |
| **Total** | | **545** |

### Пациенты без образцов

Пациентская сводка строится от таблицы `research.patients`, а образцы подключаются через LEFT JOIN.

Поэтому пациент без образцов не исключается из результата.

Проверенный пример:

- Patient: `TCGA-AF-3912`
- Primary site: `Rectosigmoid junction`
- Diagnosis count: 1
- Sample count: 0
- Массивы образцов: пустые массивы.

Для отсутствующих агрегированных значений используются COALESCE и типизированные пустые массивы.

## 7. Клиническая полнота и ограничения

### 7.1. Пропуски в первичных диагнозах

Результат аудита пациентской сводки:

| Показатель | Пациентов |
|---|---:|
| Всего пациентов | 172 |
| Без диагнозов | 0 |
| Без первичного диагноза | 1 |
| Без первичного ICD-10 | 1 |
| Без первичной стадии | 10 |
| Без возраста первичного диагноза | 1 |
| Без года первичного диагноза | 1 |

Показатели пересекаются: один пациент может одновременно иметь несколько отсутствующих атрибутов.

Всего пациентов с хотя бы одним из перечисленных проблемных признаков — 11.

### 7.2. Выявленные случаи

`TCGA-AF-3912`:

- Нет диагноза, помеченного как первичный.
- Имеется запись диагноза, не классифицированная как первичная или дополнительная.
- Необходимо сохранять исходный признак классификации.

`TCGA-F5-6810`:

- Первичный диагноз — `Not Reported`.
- Отсутствует ICD-10.
- Отсутствует стадия.
- Отсутствует возраст постановки диагноза.
- Отсутствует год постановки диагноза.

Ещё девять пациентов имеют пропуск стадии без перечисленного сочетания остальных пропусков.

### 7.3. Правила обработки пропусков

Запрещено автоматически:

- выводить ICD-10 только из `primary_site`;
- определять стадию по другим клиническим полям без документированной методики;
- назначать первичность неклассифицированному диагнозу;
- заменять `Unknown` или `Not Reported` предположительными значениями;
- усреднять возраст разных диагнозов одного пациента;
- считать отсутствие значения доказательством отсутствия клинического признака.

Исходные значения и неопределённость должны сохраняться.

## 8. Возраст и временные характеристики

В платформе используются разные возрастные поля:

- `demographic.age_at_index` — возраст из демографической записи, в годах.
- `diagnosis.age_at_diagnosis` — возраст на момент постановки конкретного диагноза, в днях.

Это разные показатели, их нельзя смешивать.

В `v_patient_clinical_summary` поле `age_at_diagnosis_days` агрегирует значения только первичных диагнозов.

В `v_diagnosis_detail` возраст доступен отдельно для каждой записи диагноза, включая дополнительные диагнозы.

## 9. Результаты технической валидации

### 9.1. v_case_clinical

| Проверка | Результат |
|---|---:|
| Строки | 172 |
| Уникальные cases | 172 |
| С первичным диагнозом | 171 |
| Без первичного диагноза | 1 |
| Без пациента | 0 |

### 9.2. v_diagnosis_detail

| Проверка | Результат |
|---|---:|
| Строки | 230 |
| Уникальные диагнозы | 230 |
| Первичные диагнозы | 171 |
| Дополнительные диагнозы | 58 |
| Неклассифицированные диагнозы | 1 |
| Без пациента | 0 |

### 9.3. v_patient_clinical_summary

| Проверка | Результат |
|---|---:|
| Строки | 172 |
| Уникальные пациенты | 172 |
| Диагнозы | 230 |
| Опухолевые образцы | 337 |
| Нормальные образцы | 208 |
| Все образцы | 545 |

### 9.4. Проверки массивов и счётчиков

| Проверка | Расхождения |
|---|---:|
| Размер `diagnosis_ids` против `diagnosis_count` | 0 |
| Размер `sample_ids` против `sample_count` | 0 |
| Сумма категорий диагнозов против общего количества | 0 |
| Сумма категорий образцов против общего количества | 0 |
| Размер `sample_ids` против `external_sample_ids` | 0 |

Все пять проверок прошли успешно.

## 10. Примеры исследовательских запросов

### 10.1. Распределение пациентов по локализации

```sql
SELECT
    case_data->>'primary_site' AS primary_site,
    COUNT(DISTINCT patient_id) AS patient_count
FROM research.v_patient_clinical_summary
CROSS JOIN LATERAL jsonb_array_elements(cases) AS case_data
GROUP BY case_data->>'primary_site'
ORDER BY patient_count DESC;
```

### 10.2. Распределение первичных диагнозов

```sql
SELECT
    primary_diagnoses,
    COUNT(*) AS patient_count
FROM research.v_patient_clinical_summary
GROUP BY primary_diagnoses
ORDER BY patient_count DESC;
```

### 10.3. Распределение стадий

```sql
SELECT
    unnest(primary_stages) AS stage,
    COUNT(*) AS patient_count
FROM research.v_patient_clinical_summary
GROUP BY stage
ORDER BY stage;
```

### 10.4. Количество опухолевых и нормальных образцов

```sql
SELECT
    SUM(tumor_sample_count) AS tumor_samples,
    SUM(normal_sample_count) AS normal_samples,
    SUM(sample_count) AS total_samples
FROM research.v_patient_clinical_summary;
```

### 10.5. Пациенты с несколькими диагнозами

```sql
SELECT
    external_patient_id,
    diagnosis_count,
    primary_diagnosis_count,
    additional_diagnosis_count,
    unclassified_diagnosis_count,
    diagnosis_ids
FROM research.v_patient_clinical_summary
WHERE diagnosis_count > 1
ORDER BY diagnosis_count DESC, external_patient_id;
```

### 10.6. Детализация диагнозов конкретного пациента

```sql
SELECT
    external_patient_id,
    diagnosis_id,
    diagnosis_submitter_id,
    primary_diagnosis,
    diagnosis_is_primary_disease,
    icd_10_code,
    morphology,
    ajcc_pathologic_stage,
    age_at_diagnosis,
    year_of_diagnosis
FROM research.v_diagnosis_detail
WHERE external_patient_id = 'TCGA-AF-2689'
ORDER BY diagnosis_id;
```

### 10.7. Поиск пациентов без первичной стадии

```sql
SELECT
    external_patient_id,
    primary_diagnoses,
    icd_10_codes
FROM research.v_patient_clinical_summary
WHERE primary_diagnosis_count > 0
  AND cardinality(primary_stages) = 0
ORDER BY external_patient_id;
```

## 11. Миграции и состояние окружений

| Миграция | Назначение |
|---|---|
| `005_case_primary_site.sql` | Добавление `cases.primary_site` |
| `006_v_case_clinical.sql` | Представление на уровне случая |
| `007_v_diagnosis_detail.sql` | Представление на уровне диагноза |
| `008_v_patient_clinical_summary.sql` | Первоначальная сводка на уровне пациента |
| `009_v_patient_clinical_summary_multi_case.sql` | Агрегация нескольких cases в сводке пациента |

Миграции 001–009 применены к изолированной чистой тестовой базе PostgreSQL `crc_view_regression_test`. Динамические регрессионные тесты аналитических представлений пройдены. Тестовые записи создаются внутри транзакции и откатываются, поэтому после тестирования база не содержит постоянной когорты.

В `crc_schema_test` подтверждено наличие исходных данных в базовых таблицах: 1 study, 172 patients, 172 cases, 230 diagnoses, 545 samples и 10 387 files. Это подтверждение наличия данных, а не проверка актуальной реализации представлений из миграции 009.

Production-база `crc_research` этими миграциями не изменялась.

Перед переносом изменений в production необходимы отдельная проверка миграций, резервное копирование и повторная валидация.
## 12. Ограничения текущей реализации
1. Проект TCGA-READ содержит несколько анатомических локализаций.
2. Клинические поля неполны; отсутствие значения не означает отсутствие признака.
3. v_case_clinical показывает только диагнозы, помеченные как первичные.
4. v_diagnosis_detail является основным представлением для полной детализации диагнозов.
5. DISTINCT-массивы пациентской сводки не сохраняют точную связь каждого уникального значения с отдельным диагнозом.
6. Возраст на момент постановки диагноза хранится в днях.
7. Демографический возраст и возраст диагноза имеют разное происхождение и смысл.
8. Текущие представления предназначены для исследовательской аналитики, а не для клинического принятия решений.
9. Аналитический слой не выполняет автоматическую клиническую нормализацию и не восстанавливает отсутствующие значения.
## 13. Следующие этапы развития
Рекомендуемая последовательность:
1. Зафиксировать документацию и SQL-контракты текущих представлений.
2. Добавить автоматические regression-тесты для количества строк, уникальности и агрегатных инвариантов.
3. Разработать отдельный слой когорт с явно заданными критериями включения.
4. Продолжить исследование связей samples, assays и files.
5. Спроектировать аналитические представления для молекулярных данных после изучения семантики assay и доступных типов файлов.
6. Подготовить воспроизводимые исследовательские запросы и отчёты.
7. Отдельно спланировать перенос проверенных миграций в production.
Статус документа: сформирован по SQL-определениям миграций, аудиту исходных данных в `crc_schema_test` и регрессионному тестированию миграций 001–009 в `crc_view_regression_test`.

Последняя проверенная версия аналитического слоя: миграции 001–009. Проверка актуальных представлений на полной когорте в отдельной тестовой базе ещё требуется.
