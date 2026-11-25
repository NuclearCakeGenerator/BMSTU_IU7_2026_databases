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
# Обработчики пунктов меню
# --------------------------------------------------------------------------


SCALAR_QUERY = """
"""


def handle_scalar_query(conn: Connection) -> None:
    """1. Скалярный запрос: возвращает ровно одно значение (одна строка, один столбец)."""
    if not SCALAR_QUERY.strip():
        print("Запрос SCALAR_QUERY ещё не задан.")
        return

    try:
        with conn.cursor() as cur:
            cur.execute(SCALAR_QUERY)
            row = cur.fetchone()
        conn.commit()
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Ошибка выполнения запроса: {str(e).strip()}")
        return

    if row is None:
        print("Запрос не вернул ни одной строки.")
        return
    print(f"Результат: {row[0]}")


def handle_join_query(conn: Connection) -> None:
    print("[заглушка] 2. Запрос с несколькими соединениями (JOIN)") # TODO: implement


def handle_cte_window_query(conn: Connection) -> None:
    print("[заглушка] 3. Запрос с ОТВ (CTE) и оконными функциями") # TODO: implement


def handle_metadata_query(conn: Connection) -> None:
    print("[заглушка] 4. Запрос к метаданным") # TODO: implement


def handle_scalar_function(conn: Connection) -> None:
    print("[заглушка] 5. Вызов скалярной функции") # TODO: implement


def handle_table_function(conn: Connection) -> None:
    print("[заглушка] 6. Вызов многооператорной / табличной функции") # TODO: implement


def handle_stored_procedure(conn: Connection) -> None:
    print("[заглушка] 7. Вызов хранимой процедуры") # TODO: implement


def handle_system_function(conn: Connection) -> None:
    print("[заглушка] 8. Вызов системной функции / процедуры") # TODO: implement


def handle_create_table(conn: Connection) -> None:
    print("[заглушка] 9. Создание таблицы") # TODO: implement


def handle_insert_data(conn: Connection) -> None:
    print("[заглушка] 10. Вставка данных в созданную таблицу") # TODO: implement


# --------------------------------------------------------------------------
# Меню
# --------------------------------------------------------------------------

MenuItem = tuple[str, Callable[[Connection], None]]

MENU: dict[int, MenuItem] = {
    1: ("Выполнить скалярный запрос", handle_scalar_query),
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
