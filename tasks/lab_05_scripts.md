# 1. Выгрузка данных из реляционных таблиц в JSON

```sql
CREATE TABLE IF NOT EXISTS employee_documents (
    employee_id INT PRIMARY KEY,
    document_json JSONB NOT NULL
);

TRUNCATE TABLE employee_documents;

INSERT INTO employee_documents (employee_id, document_json)
SELECT
    e.id,
    jsonb_build_object(
        'employee', jsonb_build_object(
            'id', e.id,
            'first_name', e.first_name,
            'last_name', e.last_name,
            'email', e.email,
            'access_level', e.access_level,
            'hired_at', e.hired_at
        ),
        'cards', COALESCE(
            (
                SELECT jsonb_agg(
                    jsonb_build_object(
                        'assignment_id', ca.id,
                        'assignment_active', ca.is_active_assignment,
                        'card_id', c.id,
                        'uid_card', encode(c.uid_card, 'hex'),
                        'card_status', c.card_status,
                        'issue_date', c.issue_date,
                        'expire_date', c.expire_date
                    )
                    ORDER BY ca.id
                )
                FROM card_assignments AS ca
                JOIN access_cards AS c ON c.id = ca.card_id
                WHERE ca.owner_id = e.id
            ),
            '[]'::JSONB
        )
    )
FROM employees AS e;

SELECT employee_id, document_json
FROM employee_documents
ORDER BY employee_id;
```

# 2. Загрузка и сохранение JSON-документа

```sql
COPY (
    SELECT jsonb_agg(document_json ORDER BY employee_id)
    FROM employee_documents
) TO '/tmp/employee_documents.json';

CREATE TABLE IF NOT EXISTS employee_documents_raw (
    document_text TEXT
);

TRUNCATE TABLE employee_documents_raw;

COPY employee_documents_raw (document_text)
FROM '/tmp/employee_documents.json';

CREATE TABLE IF NOT EXISTS employee_documents_import (
    employee_id INT PRIMARY KEY,
    document_json JSONB NOT NULL
);

TRUNCATE TABLE employee_documents_import;

INSERT INTO employee_documents_import (employee_id, document_json)
SELECT
    ((document.value->'employee')->>'id')::INT,
    document.value
FROM employee_documents_raw
CROSS JOIN LATERAL jsonb_array_elements(document_text::JSONB) AS document(value)
ON CONFLICT (employee_id)
DO UPDATE SET document_json = EXCLUDED.document_json;

SELECT *
FROM employee_documents_import
ORDER BY employee_id;
```

# 3. Таблица с JSON-атрибутом

```sql
CREATE TABLE IF NOT EXISTS employee_profile_json (
    employee_id INT PRIMARY KEY,
    profile_json JSONB NOT NULL,
    CONSTRAINT fk_employee_profile_json
        FOREIGN KEY (employee_id)
        REFERENCES employees (id)
        ON DELETE CASCADE
);

TRUNCATE TABLE employee_profile_json;

INSERT INTO employee_profile_json (employee_id, profile_json)
SELECT
    employee_id,
    jsonb_build_object(
        'status', 'active',
        'access_level', (document_json->'employee')->'access_level',
        'cards', document_json->'cards'
    )
FROM employee_documents;

SELECT *
FROM employee_profile_json
ORDER BY employee_id;
```

# 4. Извлечение данных из JSON-документа

```sql
SELECT
    employee_id,
    document_json->'employee'->>'first_name' AS first_name,
    document_json->'employee'->>'last_name' AS last_name,
    document_json->'employee'->>'email' AS email,
    (document_json->'employee'->>'access_level')::INT AS access_level,
    document_json->'cards' AS cards
FROM employee_documents
ORDER BY employee_id;

SELECT
    employee_id,
    card.value->>'card_id' AS card_id,
    card.value->>'uid_card' AS uid_card,
    card.value->>'card_status' AS card_status
FROM employee_documents
CROSS JOIN LATERAL jsonb_array_elements(document_json->'cards') AS card(value)
ORDER BY employee_id, card_id;
```

# 5. Проверка существования ключа или атрибута

```sql
SELECT
    employee_id,
    document_json
FROM employee_documents
WHERE document_json ? 'cards';

SELECT
    employee_id,
    document_json
FROM employee_documents
WHERE document_json->'employee' ? 'email';

SELECT
    employee_id,
    card.value->>'card_id' AS card_id,
    card.value->>'card_status' AS card_status
FROM employee_documents
CROSS JOIN LATERAL jsonb_array_elements(document_json->'cards') AS card(value)
WHERE card.value ? 'card_status'
  AND card.value->>'card_status' = 'active'
ORDER BY employee_id, card_id;
```

# 6. Обновление JSON-документа

```sql
UPDATE employee_documents
SET document_json = jsonb_set(
    document_json,
    '{employee,access_level}',
    '10'::JSONB,
    true
)
WHERE employee_id = 1;

UPDATE employee_documents
SET document_json = jsonb_set(
    document_json,
    '{employee,reviewed}',
    'true'::JSONB,
    true
);

UPDATE employee_profile_json
SET profile_json = profile_json || '{"status":"archived"}'::JSONB
WHERE employee_id = 1;

SELECT
    employee_id,
    document_json->'employee' AS employee_json,
    document_json->'cards' AS cards_json
FROM employee_documents
WHERE employee_id = 1;
```

# 7. Развертывание JSON-массивов в строки таблицы

```sql
CREATE TABLE IF NOT EXISTS employee_cards_json (
    employee_id INT,
    card_id INT,
    uid_card VARCHAR,
    card_status VARCHAR,
    issue_date TIMESTAMP,
    expire_date TIMESTAMP,
    assignment_id INT,
    assignment_active BOOLEAN,
    CONSTRAINT fk_employee_cards_json
        FOREIGN KEY (employee_id)
        REFERENCES employees (id)
        ON DELETE CASCADE
);

TRUNCATE TABLE employee_cards_json;

INSERT INTO employee_cards_json (
    employee_id,
    card_id,
    uid_card,
    card_status,
    issue_date,
    expire_date,
    assignment_id,
    assignment_active
)
SELECT
    employee_id,
    (card.value->>'card_id')::INT,
    card.value->>'uid_card',
    card.value->>'card_status',
    (card.value->>'issue_date')::TIMESTAMP,
    NULLIF(card.value->>'expire_date', '')::TIMESTAMP,
    (card.value->>'assignment_id')::INT,
    (card.value->>'assignment_active')::BOOLEAN
FROM employee_documents
CROSS JOIN LATERAL jsonb_array_elements(document_json->'cards') AS card(value);

SELECT *
FROM employee_cards_json
ORDER BY employee_id, card_id;
```
