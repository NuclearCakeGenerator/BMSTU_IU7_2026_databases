```sql
create or replace procedure gen_data(count int) as $$
    import csv
    import random
    import secrets
    from datetime import datetime, time, timedelta
    from pathlib import Path

    from faker import Faker

    fake = Faker("en_US")
    WORKING_HOURS_COUNT = 1000

    rows = []

    plan = plpy.prepare("INSERT INTO working_hours(time_range) VALUES(make_time_window($1, $2))", ["time", "time"])

    for schedule_id in range(1, count + 1):
        start_minutes, end_minutes = [random.randint(0, 1439), random.randint(0, 1439)]
        start_time = time(
            hour=start_minutes // 60,
            minute=start_minutes % 60,
        )
        end_time = time(
            hour=end_minutes // 60,
            minute=end_minutes % 60,
        )
        plpy.execute(plan, [start_time.strftime("%H:%M"), end_time.strftime("%H:%M")])


$$ language plpython3u;
```
