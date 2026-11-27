```sql
drop function get_largest_table_nullable_columns;

CREATE OR REPLACE FUNCTION get_largest_table_nullable_columns()
RETURNS TABLE (
    target_table TEXT,
    rows_cnt BIGINT,
    column_name TEXT,
    data_type TEXT
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    tbl RECORD;
    row_cnt BIGINT;
    max_rows BIGINT := -1;
    largest_table TEXT := NULL;
BEGIN
    FOR tbl IN
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
    LOOP
        EXECUTE format('SELECT count(*) FROM %I.%I', 'public', tbl.table_name)
        INTO row_cnt;

        IF row_cnt > max_rows THEN
            max_rows := row_cnt;
            largest_table := tbl.table_name;
        END IF;
    END LOOP;

    IF largest_table IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT
        largest_table,
        max_rows,
        c.column_name::TEXT,
        c.data_type::TEXT
    FROM information_schema.columns AS c
    WHERE c.table_schema = 'public'
      AND c.table_name = largest_table
      AND c.is_nullable = 'YES'
    ORDER BY c.ordinal_position;
END;
$$;

SELECT * FROM get_largest_table_nullable_columns();
```
