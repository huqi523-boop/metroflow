#!/usr/bin/env python3
"""Insert, validate, and roll back a minimal closed sample in an Oracle schema."""

from __future__ import annotations

from datetime import date

try:
    import oracledb
except ImportError:
    raise SystemExit("python-oracledb is required: pip install -r oracle/A/requirements.txt")

from connection_check import connect_options


def expect_database_error(label, operation):
    try:
        operation()
    except oracledb.DatabaseError:
        print(f"expected failure: {label}")
    else:
        raise AssertionError(f"Expected constraint failure: {label}")


def main():
    with oracledb.connect(**connect_options()) as connection:
        with connection.cursor() as cursor:
            try:
                cursor.execute(
                    "INSERT INTO STATION(ID, NAME, LON, LAT) VALUES (:1, :2, :3, :4)",
                    (990001, "TEST STATION A", 121.400000000, 31.200000000),
                )
                cursor.execute(
                    "INSERT INTO STATION(ID, NAME, LON, LAT) VALUES (:1, :2, :3, :4)",
                    (990002, "TEST STATION B", 121.500000000, 31.300000000),
                )
                cursor.execute(
                    "INSERT INTO METRO_LINE(ID, NAME, COLOR) VALUES (:1, :2, :3)",
                    (1, "Test Line", "#123456"),
                )
                cursor.execute(
                    """
                    INSERT INTO STATION_LINE(STATION_ID, LINE_ID, STATION_ORDER)
                    VALUES (:1, :2, :3)
                    """,
                    (990001, 1, 1),
                )
                cursor.execute("INSERT INTO EDGE(A, B) VALUES (:1, :2)", (990001, 990002))
                cursor.execute(
                    "INSERT INTO ALIAS(CODE, STATION_ID) VALUES (:1, :2)",
                    ("TEST-ALIAS", 990001),
                )
                cursor.execute(
                    "INSERT INTO CALENDAR(DAY, WORKDAY) VALUES (:1, :2)",
                    (date(2099, 1, 1), 0),
                )
                cursor.execute(
                    """
                    INSERT INTO BATCH(ID, KIND, FILENAME, SOURCE, SHA256, DEMO, STATUS,
                                      "ROWS", ERRORS, ISSUES)
                    VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10)
                    """,
                    (
                        990001, "station", "test.csv", "oracle-smoke-test",
                        "0" * 64, 1, "ready", 1, 0, "[]",
                    ),
                )
                cursor.execute(
                    "INSERT INTO BATCH_DAY(BATCH, DAY, \"ROWS\") VALUES (:1, :2, :3)",
                    (990001, date(2099, 1, 1), 1),
                )
                cursor.execute(
                    "INSERT INTO IMPORT_SCOPE(BATCH, \"START\", \"END\") VALUES (:1, :2, :3)",
                    (990001, None, None),
                )
                cursor.execute(
                    """
                    INSERT INTO IMPORT_AUDIT(
                        BATCH, SOURCE_ROWS, STORED_ROWS, SOURCE_TOTAL, STORED_TOTAL
                    ) VALUES (:1, :2, :3, :4, :5)
                    """,
                    (990001, 1, 1, 1, 1),
                )
                cursor.execute(
                    """
                    INSERT INTO STATION_FLOW(
                        BATCH, DAY, MINUTE, STATION_ID, ENTRIES, EXITS
                    ) VALUES (:1, :2, :3, :4, :5, :6)
                    """,
                    (990001, date(2099, 1, 1), 360, 990001, 1, 0),
                )
                cursor.execute(
                    """
                    INSERT INTO STATION_DAILY(
                        BATCH, DAY, STATION_ID, ENTRIES, EXITS
                    ) VALUES (:1, :2, :3, :4, :5)
                    """,
                    (990001, date(2099, 1, 1), 990001, 1, 0),
                )
                cursor.execute(
                    """
                    INSERT INTO OD_FLOW(
                        BATCH, DAY, MINUTE, ORIGIN, DESTINATION, TRIPS
                    ) VALUES (:1, :2, :3, :4, :5, :6)
                    """,
                    (990001, date(2099, 1, 1), 360, 990001, 990002, 1),
                )
                cursor.execute(
                    """
                    INSERT INTO OD_DAILY(BATCH, DAY, ORIGIN, DESTINATION, TRIPS)
                    VALUES (:1, :2, :3, :4, :5)
                    """,
                    (990001, date(2099, 1, 1), 990001, 990002, 1),
                )
                cursor.execute(
                    """
                    INSERT INTO PEAK_DAILY(
                        BATCH, DAY, PERIOD, ORIGIN, DESTINATION, TRIPS
                    ) VALUES (:1, :2, :3, :4, :5, :6)
                    """,
                    (990001, date(2099, 1, 1), "morning", 990001, 990002, 1),
                )
                cursor.execute(
                    "INSERT INTO RELEASE(ID, LABEL, DEMO) VALUES (:1, :2, :3)",
                    (990001, "ORACLE SMOKE TEST", 1),
                )
                cursor.execute(
                    """
                    INSERT INTO RELEASE_DAY(RELEASE_ID, KIND, DAY, BATCH)
                    VALUES (:1, :2, :3, :4)
                    """,
                    (990001, "station", date(2099, 1, 1), 990001),
                )
                cursor.execute(
                    """
                    INSERT INTO RELEASE_OD_PAIR(RELEASE_ID, ORIGIN, DESTINATION, TRIPS)
                    VALUES (:1, :2, :3, :4)
                    """,
                    (990001, 990001, 990002, 1),
                )
                cursor.execute(
                    """
                    INSERT INTO RELEASE_PEAK_FLOW(
                        RELEASE_ID, PERIOD, ORIGIN, DESTINATION, TRIPS
                    ) VALUES (:1, :2, :3, :4, :5)
                    """,
                    (990001, "morning", 990001, 990002, 1),
                )
                cursor.execute(
                    "INSERT INTO SETTINGS(\"KEY\", \"VALUE\") VALUES (:1, :2)",
                    ("smoke-test", "enabled"),
                )
                cursor.execute(
                    """
                    INSERT INTO APP_USER(ID, USERNAME, PASSWORD, ROLE, ACTIVE)
                    VALUES (:1, :2, :3, :4, :5)
                    """,
                    (990001, "smoke-admin", "test-only-password-hash", "admin", 1),
                )
                cursor.execute(
                    "INSERT INTO \"SESSION\"(TOKEN, USER_ID, EXPIRES) VALUES (:1, :2, :3)",
                    ("f" * 64, 990001, 4102444800),
                )
                cursor.execute(
                    "INSERT INTO NETWORK_LOG(ID, DETAIL) VALUES (:1, :2)",
                    (990001, '{"action":"oracle-smoke-test"}'),
                )

                expect_database_error(
                    "EDGE A < B",
                    lambda: cursor.execute("INSERT INTO EDGE(A, B) VALUES (:1, :2)", (990002, 990001)),
                )
                expect_database_error(
                    "negative STATION_FLOW entries",
                    lambda: cursor.execute(
                        """
                        INSERT INTO STATION_FLOW(
                            BATCH, DAY, MINUTE, STATION_ID, ENTRIES, EXITS
                        ) VALUES (:1, :2, :3, :4, :5, :6)
                        """,
                        (990001, date(2099, 1, 1), 370, 990001, -1, 0),
                    ),
                )
                expect_database_error(
                    "invalid station foreign key",
                    lambda: cursor.execute(
                        """
                        INSERT INTO OD_DAILY(BATCH, DAY, ORIGIN, DESTINATION, TRIPS)
                        VALUES (:1, :2, :3, :4, :5)
                        """,
                        (990001, date(2099, 1, 1), 999999999, 990002, 1),
                    ),
                )
                expect_database_error(
                    "10-minute boundary",
                    lambda: cursor.execute(
                        """
                        INSERT INTO OD_FLOW(
                            BATCH, DAY, MINUTE, ORIGIN, DESTINATION, TRIPS
                        ) VALUES (:1, :2, :3, :4, :5, :6)
                        """,
                        (990001, date(2099, 1, 1), 367, 990001, 990002, 1),
                    ),
                )
                expect_database_error(
                    "invalid application role",
                    lambda: cursor.execute(
                        """
                        INSERT INTO APP_USER(ID, USERNAME, PASSWORD, ROLE, ACTIVE)
                        VALUES (:1, :2, :3, :4, :5)
                        """,
                        (990002, "invalid-role", "hash", "guest", 1),
                    ),
                )
            finally:
                connection.rollback()

    print("Oracle 23-table constraint smoke test passed; all test rows rolled back.")


if __name__ == "__main__":
    main()
