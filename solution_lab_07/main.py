"""ЛР № 7. Запросы к объектам, JSON и PostgreSQL на Python."""

import argparse
import json
import os
from warnings import catch_warnings, filterwarnings
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, make_dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path

import psycopg2
from psycopg2 import sql
from sqlalchemy import MetaData, cast, create_engine, func, literal, select, union_all
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL
from sqlalchemy.exc import SAWarning, SQLAlchemyError


@dataclass(slots=True)
class AccessZone:
    id: int
    zone_name: str
    security_level: int
    outer_zone_id: int | None
    device_model: bytes | memoryview | None
    city: str


@dataclass(slots=True)
class Passage:
    id: int
    passage_time: datetime
    direction: str
    is_granted: bool
    person_id: int | None
    card_id: int | None
    zone_id: int | None


def load_zones(cursor):
    cursor.execute("""
        SELECT id, zone_name, security_level, outer_zone_id, device_model, city
        FROM public.access_zones
        ORDER BY id
    """)
    return [AccessZone(*row) for row in cursor]


def preview(title, rows):
    print(f"\n{title}")
    for row in islice(rows, 5):
        print(row)


def object_queries(zones):
    restricted = sorted(
        ((zone.security_level, zone.zone_name) for zone in zones if zone.security_level >= 3),
        key=lambda item: (-item[0], item[1]),
    )
    preview("1. Зоны с уровнем от 3", restricted)

    labels = [
        label
        for zone in zones
        if len(label := f"{zone.city}: {zone.zone_name}") >= 20
    ]
    preview("2. Подписи зон длиной от 20 символов", labels)

    zones_by_id = {zone.id: zone for zone in zones}
    names = (
        (zone.zone_name, zones_by_id[zone.outer_zone_id].zone_name)
        for zone in zones
        if zone.outer_zone_id in zones_by_id
    )
    preview("3. Вложенные зоны с найденной внешней зоной", names)

    # 4. GROUP ... BY ... INTO: группируем зоны по городу, затем фильтруем группы.
    zones_per_city = Counter(zone.city for zone in zones)
    preview("4. Города с несколькими зонами", (
        (city, count) for city, count in sorted(zones_per_city.items()) if count > 1
    ))

    # 5. Повторный FROM: для каждой зоны разворачиваем её дочерние зоны.
    children_by_parent = {}
    for zone in zones:
        children_by_parent.setdefault(zone.outer_zone_id, []).append(zone)
    preview("5. Пары внешних и вложенных зон", (
        (parent.zone_name, child.zone_name)
        for parent in zones
        for child in children_by_parent.get(parent.id, ())
    ))


def export_json(cursor, path):
    # PostgreSQL собирает строки в JSON. BYTEA становится строкой, NULL — JSON null.
    cursor.execute("""
        SELECT jsonb_pretty(COALESCE(jsonb_agg(to_jsonb(zone) ORDER BY zone.id), '[]'::jsonb))
        FROM public.access_zones AS zone
    """)
    (document,) = cursor.fetchone()
    path.write_text(document + "\n", encoding="utf-8")
    print(f"\nВыгрузка: {path}")


def document_queries(path):
    zones = json.loads(path.read_text(encoding="utf-8"))

    # Чтение: работаем со словарями из файла. Запрос к БД здесь не выполняется.
    restricted = [zone for zone in zones if zone["security_level"] >= 3]
    preview("JSON: зоны с уровнем от 3", restricted)

    # Обновление: словарь из выборки — тот же объект, который лежит в документе.
    if zones:
        zone = restricted[0] if restricted else zones[0]
        zone["security_level"] += 1
        print(f"JSON: обновлена зона {zone['id']}")
    else:
        print("JSON: обновление пропущено, таблица зон пуста")

    # Добавление: ID вычисляем для этого файла, новую строку в PostgreSQL не пишем.
    new_id = max((zone["id"] for zone in zones), default=0) + 1
    zones.append({
        "id": new_id, "zone_name": "Учебная зона JSON", "security_level": 1,
        "outer_zone_id": None, "device_model": None, "city": "Москва",
    })
    path.write_text(json.dumps(zones, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"JSON: добавлена зона {new_id}, документ сохранён")


def database_queries(cursor):
    # Однотабличная выборка. Здесь фильтрация и сортировка идут на сервере.
    cursor.execute("""
        SELECT id, zone_name, security_level, outer_zone_id, device_model, city
        FROM public.access_zones
        WHERE security_level >= %s
        ORDER BY security_level DESC, id
        LIMIT 5
    """, (3,))
    preview("SQL: зоны с уровнем от 3", (AccessZone(*row) for row in cursor))

    # LEFT JOIN сохраняет проходы с NULL в zone_id или person_id.
    cursor.execute("""
        SELECT p.id, p.passage_time, p.direction, p.is_granted,
               p.person_id, p.card_id, p.zone_id, z.zone_name, e.first_name
        FROM public.passages AS p
        LEFT JOIN public.access_zones AS z ON z.id = p.zone_id
        LEFT JOIN public.employees AS e ON e.id = p.person_id
        ORDER BY p.id DESC
        LIMIT 5
    """)
    # Первые семь полей описывают событие. Остальные пришли из связанных таблиц.
    preview("SQL: события прохода, зоны и сотрудники", (
        (Passage(*fields), zone_name, first_name)
        for *fields, zone_name, first_name in cursor
    ))

    # Все три изменения относятся к одной новой строке, ID получаем от PostgreSQL.
    cursor.execute("""
        INSERT INTO public.access_zones (zone_name, security_level, city)
        VALUES (%s, %s, %s)
        RETURNING id, zone_name, security_level
    """, ("Учебная зона SQL", 1, "Москва"))
    inserted = cursor.fetchone()
    print("INSERT:", inserted)

    cursor.execute("""
        UPDATE public.access_zones SET security_level = %s
        WHERE id = %s
        RETURNING id, zone_name, security_level
    """, (2, inserted[0]))
    print("UPDATE:", cursor.fetchone())

    cursor.execute("""
        DELETE FROM public.access_zones
        WHERE id = %s
        RETURNING id, zone_name, security_level
    """, (inserted[0],))
    print("DELETE:", cursor.fetchone())


def procedure_query(cursor):
    cursor.execute("CALL public.open_rejected_passages_cursor(%s)", ("lab07_rejected",))
    (portal,) = cursor.fetchone()
    cursor.execute(sql.SQL("FETCH FORWARD 5 FROM {}").format(sql.Identifier(portal)))
    preview("CALL: отклонённые проходы", cursor)
    cursor.execute(sql.SQL("CLOSE {}").format(sql.Identifier(portal)))


def defense_queries(connection, path):
    metadata = MetaData(schema="public")
    with catch_warnings():
        filterwarnings("ignore", message=r"Did not recognize type 'time_window'.*",
                       category=SAWarning)
        metadata.reflect(bind=connection)
    tables = metadata.sorted_tables
    if not tables:
        raise ValueError("В схеме public нет таблиц. Сначала инициализируйте базу.")

    collections = {}
    for table in tables:
        entity = make_dataclass(table.name, list(table.columns.keys()), slots=True)
        collections[table.name] = [entity(*row) for row in connection.execute(select(table))]

    print("Коллекции объектов:")
    for table, rows in collections.items():
        print(f"  {table}: {len(rows)}")
        if rows:
            print(f"    Пример: {rows[0]}")

    table_queries = []
    for table in tables:
        rows = select(table).order_by(*table.primary_key.columns).limit(5).subquery()
        table_queries.append(
            select(
                literal(table.name).label("table_name"),
                func.coalesce(
                    func.jsonb_agg(func.to_jsonb(rows.table_valued())),
                    cast(literal("[]"), JSONB),
                ).label("records"),
            ).select_from(rows)
        )

    per_table = union_all(*table_queries).subquery("tables_data")
    query = select(
        func.jsonb_pretty(func.jsonb_object_agg(per_table.c.table_name, per_table.c.records))
    )
    document = connection.execute(query).scalar_one()
    path.write_text(document + "\n", encoding="utf-8")
    print(f"Выгрузка всех таблиц: {path}")
    return collections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--defense", action="store_true", help="выполнить задание на защиту")
    parser.add_argument("--json", type=Path,
                        help="путь для выгрузки (существующий файл будет перезаписан)")
    args = parser.parse_args()
    default_name = "database.json" if args.defense else "zones.json"
    json_path = args.json or Path(__file__).with_name(default_name)
    # PGHOST, PGPORT, PGDATABASE, PGUSER и PGPASSWORD можно переопределить.
    settings = {
        "host": os.getenv("PGHOST", "127.0.0.1"),
        "port": os.getenv("PGPORT", "5433"),
        "dbname": os.getenv("PGDATABASE", "lab_db"),
        "user": os.getenv("PGUSER", "student"),
        "password": os.getenv("PGPASSWORD", "secretpassword"),
    }
    try:
        if args.defense:
            url = URL.create(
                "postgresql+psycopg2",
                host=settings["host"], port=int(settings["port"]),
                database=settings["dbname"], username=settings["user"],
                password=settings["password"],
            )
            engine = create_engine(url, connect_args={"connect_timeout": 5})
            try:
                # Обе части задания читают один снимок базы в транзакции только для чтения.
                with engine.connect().execution_options(
                    isolation_level="REPEATABLE READ", postgresql_readonly=True,
                ) as connection:
                    defense_queries(connection, json_path)
            finally:
                engine.dispose()
            return

        with closing(psycopg2.connect(**settings, connect_timeout=5)) as connection:
            with connection, connection.cursor() as cursor:
                zones = load_zones(cursor)
                print(f"Загружено зон: {len(zones)}")
                object_queries(zones)
                export_json(cursor, json_path)

            document_queries(json_path)

            # При исключении контекст транзакции откатит демонстрационные изменения.
            with connection, connection.cursor() as cursor:
                database_queries(cursor)
                procedure_query(cursor)
    except (psycopg2.Error, SQLAlchemyError, OSError, ValueError) as exc:
        parser.exit(1, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()

