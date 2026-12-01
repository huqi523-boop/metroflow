-- Run after importing rows with explicit integer IDs.

BEGIN;

SELECT setval(
    pg_get_serial_sequence('station', 'id'),
    COALESCE((SELECT max(id) FROM station), 1),
    EXISTS(SELECT 1 FROM station)
);

SELECT setval(
    pg_get_serial_sequence('metro_line', 'id'),
    COALESCE((SELECT max(id) FROM metro_line), 1),
    EXISTS(SELECT 1 FROM metro_line)
);

SELECT setval(
    pg_get_serial_sequence('batch', 'id'),
    COALESCE((SELECT max(id) FROM batch), 1),
    EXISTS(SELECT 1 FROM batch)
);

SELECT setval(
    pg_get_serial_sequence('release', 'id'),
    COALESCE((SELECT max(id) FROM release), 1),
    EXISTS(SELECT 1 FROM release)
);

SELECT setval(
    pg_get_serial_sequence('app_user', 'id'),
    COALESCE((SELECT max(id) FROM app_user), 1),
    EXISTS(SELECT 1 FROM app_user)
);

SELECT setval(
    pg_get_serial_sequence('network_log', 'id'),
    COALESCE((SELECT max(id) FROM network_log), 1),
    EXISTS(SELECT 1 FROM network_log)
);

COMMIT;
