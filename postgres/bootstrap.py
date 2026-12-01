from __future__ import annotations

import getpass
import sys

try:
    import psycopg
    from psycopg import sql
except ImportError:
    print("缺少 psycopg。请先运行:")
    print(r".\.venv\Scripts\python.exe -m pip install -r postgres\requirements.txt")
    raise SystemExit(2)


def prompt(text: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{text}{suffix}: ").strip()
    return value or (default or "")


def connect(
    host: str,
    port: int,
    database: str,
    user: str,
    password: str,
    sslmode: str,
):
    return psycopg.connect(
        host=host,
        port=port,
        dbname=database,
        user=user,
        password=password,
        sslmode=sslmode,
        connect_timeout=15,
        autocommit=True,
        application_name="metroflow_postgres_bootstrap",
    )


def object_exists(cursor, catalog_query: str, name: str) -> bool:
    cursor.execute(catalog_query, (name,))
    return cursor.fetchone() is not None


def main() -> int:
    print("MetroFlow PostgreSQL 初始化")
    print("请输入阿里云 RDS PostgreSQL 的连接信息。密码不会保存。\n")

    host = prompt("RDS 地址")
    port = int(prompt("端口", "5432"))
    sslmode = prompt("SSL 模式", "prefer")
    admin_database = prompt("管理数据库", "postgres")
    admin_user = prompt("管理账号")
    admin_password = getpass.getpass("管理账号密码（输入时不显示）: ")

    project_role = prompt("项目账号", "metroflow_app")
    project_database = prompt("项目数据库", "metroflow")
    project_password = getpass.getpass("项目账号密码（输入时不显示）: ")
    project_password_again = getpass.getpass("再次输入项目账号密码: ")

    if project_password != project_password_again:
        print("两次输入的项目账号密码不一致。")
        return 2
    if not project_password:
        print("项目账号密码不能为空。")
        return 2

    try:
        with connect(
            host,
            port,
            admin_database,
            admin_user,
            admin_password,
            sslmode,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT current_user, current_database(), version()"
                )
                user, database, version = cursor.fetchone()
                print(f"\n管理连接成功: {user}@{database}")
                print(version.splitlines()[0])

                exists = object_exists(
                    cursor,
                    "SELECT 1 FROM pg_roles WHERE rolname = %s",
                    project_role,
                )
                if exists:
                    print(f"项目账号 {project_role} 已存在，不修改其密码。")
                else:
                    cursor.execute(
                        sql.SQL(
                            "CREATE ROLE {} LOGIN PASSWORD %s "
                            "NOSUPERUSER NOCREATEDB NOCREATEROLE "
                            "NOREPLICATION NOBYPASSRLS"
                        ).format(sql.Identifier(project_role)),
                        (project_password,),
                    )
                    print(f"已创建项目账号: {project_role}")

                exists = object_exists(
                    cursor,
                    "SELECT 1 FROM pg_database WHERE datname = %s",
                    project_database,
                )
                if exists:
                    print(f"项目数据库 {project_database} 已存在。")
                else:
                    cursor.execute(
                        sql.SQL(
                            "CREATE DATABASE {} OWNER {} "
                            "ENCODING 'UTF8' TEMPLATE template0"
                        ).format(
                            sql.Identifier(project_database),
                            sql.Identifier(project_role),
                        )
                    )
                    print(f"已创建项目数据库: {project_database}")

        print("\n使用项目账号进行最终连接测试...")
        with connect(
            host,
            port,
            project_database,
            project_role,
            project_password,
            sslmode,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT current_database(), current_user, "
                    "current_setting('server_version')"
                )
                database, user, version = cursor.fetchone()
                print(f"连接成功: {database} | {user} | PostgreSQL {version}")

        print("\n初始化完成。下一步是创建 23 张 PostgreSQL 表。")
        return 0
    except psycopg.errors.InsufficientPrivilege as error:
        print("\n管理账号权限不足，不能创建账号或数据库。")
        print(error)
        print("请确认使用的是 RDS 高权限账号，或在控制台“账号管理”中创建项目账号。")
        return 1
    except psycopg.Error as error:
        print("\n连接或初始化失败:")
        print(error)
        print(
            "请检查 RDS 地址、端口、账号、密码、SSL，以及本机 IP "
            "是否已加入 RDS 白名单。"
        )
        return 1
    except ValueError as error:
        print(f"\n输入格式错误: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
