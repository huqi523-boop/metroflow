-- Verify the MetroFlow 23-table PostgreSQL schema.

SELECT count(*) AS expected_23_tables
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
  AND table_name IN (
      'station', 'metro_line', 'station_line', 'edge', 'alias', 'calendar',
      'batch', 'batch_day', 'import_scope', 'import_audit',
      'station_flow', 'station_daily', 'od_flow', 'od_daily', 'peak_daily',
      'release', 'release_day', 'release_od_pair', 'release_peak_flow',
      'settings', 'app_user', 'session', 'network_log'
  );

SELECT con.contype AS constraint_type,
       count(*) AS constraint_count
FROM pg_constraint AS con
JOIN pg_namespace AS ns ON ns.oid = con.connamespace
WHERE ns.nspname = 'public'
  AND con.contype IN ('p', 'f', 'u', 'c')
GROUP BY con.contype
ORDER BY con.contype;

SELECT count(*) AS expected_22_secondary_indexes
FROM pg_indexes
WHERE schemaname = 'public'
  AND indexname LIKE 'idx_%';

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
ORDER BY table_name;
