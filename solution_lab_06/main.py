"""Лабораторная работа №6. Технология доступа к данным РБД.

Консольное приложение с меню из 10 функций.
Перед показом меню выполняется аутентификация в БД.
Пока что обработчики — заглушки, сообщающие, какой пункт был вызван.
"""

from dataclasses import dataclass
from getpass import getpass
from typing import Callable

import psycopg2
from psycopg2.extensions import connection as Connection


# --------------------------------------------------------------------------
# Аутентификация в базе данных
# --------------------------------------------------------------------------

@dataclass
class DbConfig:
    host: str = "127.0.0.1"
    port: int = 5433
    dbname: str = "lab_db"
    user: str = "student"
    password: str = "secretpassword"


MAX_LOGIN_ATTEMPTS = 3


def ask_text(prompt: str, default: str) -> str:
    """Запрашивает непустую строку; пустой ввод означает значение по умолчанию."""
    raw = input(f"{prompt} [{default}]: ").strip()
    return raw or default


def ask_port(default: int) -> int:
    """Запрашивает номер порта, пока не будет введено число от 1 до 65535."""
    while True:
        raw = input(f"Порт [{default}]: ").strip()
        if not raw:
            return default
        try:
            port = int(raw)
        except ValueError:
            print(f"Ошибка: '{raw}' не является целым числом.")
            continue
        if not 1 <= port <= 65535:
            print("Ошибка: порт должен быть в диапазоне 1..65535.")
            continue
        return port


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = input(f"{prompt} (y/n): ").strip().lower()
        if raw in ("y", "yes", "д", "да"):
            return True
        if raw in ("n", "no", "н", "нет"):
            return False
        print("Ошибка: введите 'y' или 'n'.")


def read_db_config(previous: DbConfig) -> DbConfig:
    """Запрашивает параметры подключения; предыдущие значения служат умолчаниями."""
    print()
    print("=" * 60)
    print("Подключение к базе данных (Enter — значение по умолчанию)")
    print("=" * 60)
    host = ask_text("Хост", previous.host)
    port = ask_port(previous.port)
    dbname = ask_text("База данных", previous.dbname)
    user = ask_text("Пользователь", previous.user)
    password = getpass("Пароль [по умолчанию]: ") or previous.password
    return DbConfig(host, port, dbname, user, password)


def authenticate() -> Connection | None:
    """Запрашивает учётные данные и подключается к БД.

    Возвращает соединение или None, если пользователь отказался
    от повторной попытки или исчерпал число попыток.
    """
    config = DbConfig()
    for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
        config = read_db_config(config)
        try:
            conn = psycopg2.connect(
                host=config.host,
                port=config.port,
                dbname=config.dbname,
                user=config.user,
                password=config.password,
                connect_timeout=5,
            )
        except psycopg2.OperationalError as e:
            print(f"Ошибка подключения: {str(e).strip()}")
            left = MAX_LOGIN_ATTEMPTS - attempt
            if left == 0:
                print("Превышено число попыток подключения.")
                return None
            if not ask_yes_no(f"Повторить попытку? Осталось попыток: {left}."):
                return None
            continue
        with conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database(), version();")
            user, db, version = cur.fetchone()
        print(f"Подключено: {user}@{config.host}:{config.port}/{db}")
        print(version)
        return conn
    return None


# --------------------------------------------------------------------------
# Выполнение запросов и вывод результатов
# --------------------------------------------------------------------------

MAX_ROWS_SHOWN = 50
MAX_CELL_WIDTH = 40

Columns = list[str]
Rows = list[tuple]


def format_cell(value: object) -> str:
    if value is None:
        text = "NULL"
    elif isinstance(value, (bytes, memoryview)):
        text = "\\x" + bytes(value).hex()
    else:
        text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 1] + "…"
    return text


def print_table(columns: Columns, rows: Rows) -> None:
    """Печатает результат запроса в виде выровненной таблицы."""
    shown = [[format_cell(v) for v in row] for row in rows[:MAX_ROWS_SHOWN]]
    widths = [len(c) for c in columns]
    for row in shown:
        widths = [max(w, len(cell)) for w, cell in zip(widths, row)]

    def line(cells: list[str]) -> str:
        return " | ".join(cell.ljust(w) for cell, w in zip(cells, widths))

    print(line(columns))
    print("-+-".join("-" * w for w in widths))
    for row in shown:
        print(line(row))

    total = len(rows)
    if total > MAX_ROWS_SHOWN:
        print(f"... показано {MAX_ROWS_SHOWN} из {total} строк")
    else:
        print(f"({total} строк)")


def execute(conn: Connection, sql: str, name: str) -> tuple[Columns, Rows] | None:
    """Выполняет SQL (можно несколько операторов через ';') в одной транзакции.

    Возвращает столбцы и строки результата последнего оператора
    (пустые, если он ничего не возвращает) или None при ошибке/пустом запросе.
    """
    if not sql.strip():
        print(f"Запрос {name} ещё не задан.")
        return None
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            if cur.description is None:
                print(f"Выполнено: {cur.statusmessage}")
                columns, rows = [], []
            else:
                columns = [d.name for d in cur.description]
                rows = cur.fetchall()
        conn.commit()
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Ошибка выполнения запроса: {str(e).strip()}")
        return None
    return columns, rows


def run_query(conn: Connection, sql: str, name: str) -> None:
    """Выполняет запрос и печатает результат таблицей (если он есть)."""
    result = execute(conn, sql, name)
    if result is None:
        return
    columns, rows = result
    if columns:
        print_table(columns, rows)


def run_scalar(conn: Connection, sql: str, name: str) -> None:
    """Выполняет запрос, который должен вернуть ровно одно значение, и печатает его."""
    result = execute(conn, sql, name)
    if result is None:
        return
    columns, rows = result
    if not columns or not rows:
        print("Запрос не вернул ни одного значения.")
        return
    if len(rows) > 1 or len(columns) > 1:
        print(f"Предупреждение: ожидалось одно значение, получено "
              f"{len(rows)} строк x {len(columns)} столбцов. Показано первое.")
    print(f"{columns[0]} = {format_cell(rows[0][0])}")


# --------------------------------------------------------------------------
# Обработчики пунктов меню
# --------------------------------------------------------------------------


SCALAR_QUERY = """
select avg(owned_cards) as avg_owned_cards
from (
select e.id, count(ca.id) as owned_cards
from employees e left join card_assignments ca on e.id = ca.owner_id
group by e.id
);
"""


def handle_scalar_query(conn: Connection) -> None:
    """1. Скалярный запрос: возвращает ровно одно значение (одна строка, один столбец)."""
    run_scalar(conn, SCALAR_QUERY, "SCALAR_QUERY")



JOIN_QUERY = """
select p.passage_time, e.first_name, ac.uid_card, az.zone_name, az.city
from passages p 
join employees e on p.person_id = e.id
join access_cards ac on ac.id = p.card_id 
join access_zones az on az.id = p.zone_id 
limit 10;
"""


def handle_join_query(conn: Connection) -> None:
    """2. Запрос с несколькими соединениями (JOIN)."""
    run_query(conn, JOIN_QUERY, "JOIN_QUERY")


# ОТВ: число проходов каждого сотрудника и доля отказов.
# Оконные функции: RANK() сотрудников по числу проходов внутри города
# и доля проходов сотрудника от всех проходов города (SUM() OVER (PARTITION BY city)).
CTE_WINDOW_QUERY = """
with accept_rate as (
select e.id, e.first_name, az.city, count(*) as passages_cnt, count(*) filter (where p.is_granted = false)::numeric / count(*) as reject_rate
from employees e
inner join passages p on e.id = p.person_id
inner join access_zones az on az.id = p.zone_id
group by e.id, az.city
)
select ar.id,
    first_name,
    city,
    passages_cnt,
    ROUND(reject_rate, 2) AS reject_rate,
    RANK() OVER (
        PARTITION BY city 
        ORDER BY passages_cnt DESC
    ) AS rank_in_city,
    ROUND(
        passages_cnt::numeric / SUM(passages_cnt) OVER (PARTITION BY city), 
        4
    ) AS city_passages_share
from accept_rate ar;
"""


def handle_cte_window_query(conn: Connection) -> None:
    """3. Запрос с ОТВ (CTE) и оконными функциями."""
    run_query(conn, CTE_WINDOW_QUERY, "CTE_WINDOW_QUERY")


# Все столбцы пользовательских таблиц схемы public:
# таблица, столбец, тип данных, допускает ли NULL, значение по умолчанию
# (information_schema.columns).
METADATA_QUERY = """
select * from information_schema."columns" c;
"""


def handle_metadata_query(conn: Connection) -> None:
    """4. Запрос к метаданным."""
    run_query(conn, METADATA_QUERY, "METADATA_QUERY")


# Вызов last_card_user() из ЛР3: id сотрудника, последним прошедшего по карте
# (можно сразу подтянуть его имя из employees).
SCALAR_FUNCTION_QUERY = """
select * from last_card_user();
"""


def handle_scalar_function(conn: Connection) -> None:
    """5. Вызов скалярной функции из ЛР3."""
    run_scalar(conn, SCALAR_FUNCTION_QUERY, "SCALAR_FUNCTION_QUERY")


# Вызов табличной функции из ЛР3: rejected_passages() — отклонённые проходы
TABLE_FUNCTION_QUERY = """
select * from rejected_passages();
"""


def handle_table_function(conn: Connection) -> None:
    """6. Вызов многооператорной или табличной функции из ЛР3."""
    run_query(conn, TABLE_FUNCTION_QUERY, "TABLE_FUNCTION_QUERY")


# Вызов процедуры mark_expired_cards() из ЛР3, затем подсчёт карт
STORED_PROCEDURE_QUERY = """
call mark_expired_cards();
select count(*) filter (where card_status = 'expired')
from access_cards;
"""


def handle_stored_procedure(conn: Connection) -> None:
    """7. Вызов хранимой процедуры из ЛР3."""
    run_query(conn, STORED_PROCEDURE_QUERY, "STORED_PROCEDURE_QUERY")


# Системные функции: current_user
SYSTEM_FUNCTION_QUERY = """
select current_user;
"""


def handle_system_function(conn: Connection) -> None:
    """8. Вызов системной функции или процедуры."""
    run_query(conn, SYSTEM_FUNCTION_QUERY, "SYSTEM_FUNCTION_QUERY")


# Таблица инцидентов с картами доступа
CREATE_TABLE_QUERY = """
CREATE TABLE IF NOT EXISTS card_incidents (
    id            INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    card_id       INT NOT NULL
                  REFERENCES access_cards (id) ON DELETE CASCADE,
    reported_by   INT
                  REFERENCES employees (id) ON DELETE SET NULL,
    incident_type VARCHAR(16) NOT NULL
                  CHECK (incident_type IN ('lost', 'stolen', 'damaged', 'other')),
    reported_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    note          VARCHAR
);
"""


def handle_create_table(conn: Connection) -> None:
    """9. Создание таблицы, соответствующей тематике БД."""
    run_query(conn, CREATE_TABLE_QUERY, "CREATE_TABLE_QUERY")


# INSERT ... SELECT: зарегистрировать инцидент для каждой отозванной карты
# (card_status = 'revoked') от имени её владельца; RETURNING * — показать вставленное.
INSERT_DATA_QUERY = """
INSERT INTO card_incidents (card_id, reported_by, incident_type, note)
SELECT DISTINCT ON (c.id)
    c.id,
    ca.owner_id,
    'lost',
    'Карта отозвана, владелец сообщил об утере'
FROM access_cards AS c
    LEFT JOIN card_assignments AS ca ON ca.card_id = c.id
WHERE c.card_status = 'revoked'
    AND NOT EXISTS (
        SELECT 1 FROM card_incidents AS ci WHERE ci.card_id = c.id
    )
ORDER BY c.id, ca.is_active_assignment DESC, ca.id DESC
RETURNING *;
"""


def handle_insert_data(conn: Connection) -> None:
    """10. Вставка данных в созданную таблицу (INSERT или COPY)."""
    run_query(conn, INSERT_DATA_QUERY, "INSERT_DATA_QUERY")


# --------------------------------------------------------------------------
# Меню
# --------------------------------------------------------------------------

MenuItem = tuple[str, Callable[[Connection], None]]

MENU: dict[int, MenuItem] = {
    1: ("Выполнить скалярный запрос (найти среднее кол-во имеющихся карт у каждого сотрудника)", handle_scalar_query),
    2: ("Выполнить запрос с несколькими соединениями (JOIN)", handle_join_query),
    3: ("Выполнить запрос с ОТВ (CTE) и оконными функциями", handle_cte_window_query),
    4: ("Выполнить запрос к метаданным", handle_metadata_query),
    5: ("Вызвать скалярную функцию", handle_scalar_function),
    6: ("Вызвать многооператорную или табличную функцию", handle_table_function),
    7: ("Вызвать хранимую процедуру", handle_stored_procedure),
    8: ("Вызвать системную функцию или процедуру", handle_system_function),
    9: ("Создать таблицу в базе данных", handle_create_table),
    10: ("Выполнить вставку данных в созданную таблицу", handle_insert_data),
}
EXIT_CHOICE = 0


def print_menu() -> None:
    print()
    print("=" * 60)
    print("Меню")
    print("=" * 60)
    for number, (title, _) in MENU.items():
        print(f"{number:>3}. {title}")
    print(f"{EXIT_CHOICE:>3}. Выход")
    print("-" * 60)


def read_choice() -> int:
    """Запрашивает номер пункта, пока не будет введено корректное значение."""
    valid = {EXIT_CHOICE, *MENU}
    while True:
        raw = input("Выберите пункт меню: ").strip()
        if not raw:
            print("Ошибка: пустой ввод. Введите номер пункта.")
            continue
        try:
            choice = int(raw)
        except ValueError:
            print(f"Ошибка: '{raw}' не является целым числом.")
            continue
        if choice not in valid:
            print(f"Ошибка: пункта {choice} нет. Допустимо от {min(valid)} до {max(valid)}.")
            continue
        return choice


def run_menu(conn: Connection) -> None:
    while True:
        print_menu()
        choice = read_choice()
        if choice == EXIT_CHOICE:
            return

        _, handler = MENU[choice]
        try:
            handler(conn)
        except KeyboardInterrupt:
            print("\nОперация прервана пользователем.")


def main() -> None:
    conn = None
    try:
        conn = authenticate()
        if conn is None:
            print("Не удалось подключиться к базе данных.")
            return
        run_menu(conn)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        if conn is not None:
            conn.close()
            print("Соединение с базой данных закрыто.")
        print("Завершение работы.")


if __name__ == "__main__":
    main()
