```sql
CREATE OR REPLACE FUNCTION export_database_json()
RETURNS JSONB
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    table_record RECORD;
    table_rows JSONB;
    database_json JSONB := '{}'::JSONB;
BEGIN
    FOR table_record IN
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
          AND table_name NOT LIKE 'pg_%'
        ORDER BY table_name
    LOOP
        EXECUTE format(
            'SELECT COALESCE(jsonb_agg(row_to_json(t)), ''[]''::JSONB) FROM (SELECT * FROM %I.%I LIMIT 5) AS t',
            'public',
            table_record.table_name
        )
        INTO table_rows;

        database_json := database_json || jsonb_build_object(
            table_record.table_name,
            table_rows
        );
    END LOOP;

    RETURN database_json;
END;
$$;

SELECT jsonb_pretty(export_database_json()) AS database_json;
```
