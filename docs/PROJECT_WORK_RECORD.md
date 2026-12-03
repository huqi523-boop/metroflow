# MetroFlow Post Main Development Work Record

This document records work performed after the repository baseline, not work that already existed in the baseline.

## Purpose and counting rule

The comparison baseline is `huqi523-boop/metroflow`, branch `main`, commit `d58a94e`. The existing application, original six-page interface, original backend, original SQLite schema and original repository files belong to the baseline. They are not presented as new contributions in this record.

Only the following are counted: new implementation added after the baseline, existing files changed to support new behavior, new analysis capabilities, tests, technical documentation and verification evidence.

## Baseline reference

| Item | Value |
| --- | --- |
| Repository | `huqi523-boop/metroflow` |
| Baseline branch | `main` |
| Baseline commit | `d58a94e` |
| Current working branch | `mky` |
| Counting boundary | Work after the baseline only |

The baseline itself is retained so that changes can be reviewed, but baseline-only functionality is deliberately omitted from the completed-work sections.

## Work timeline after main

| Date | Workstream | Added after the baseline |
| --- | --- | --- |
| 2026-11-28 | Query performance | Added derived summary tables, query-path changes, benchmark tooling and measured acceleration |
| 2026-11-28 | Peak analysis | Added early and evening peak directional OD analysis and peak summary tables |
| 2026-11-28 | Heatmap | Added a 302 by 302 Canvas OD heatmap with selectable peak period and station highlighting |
| 2026-11-28 | Line and transfer | Added historical line catalog, station-line membership and minimum-transfer route calculation |
| 2026-11-28 | Access control | Added administrator, data operator and publication reviewer roles |
| 2026-11-28 | Analysis documentation | Added performance, peak, heatmap and transfer documentation |
| 2026-11-30 | Time filter | Restored the start and end time selectors to the visible second filter row |
| 2026-12-01 | PostgreSQL A | Delivered the 23-table RDS PostgreSQL schema and report on the separate `wm` branch |
| 2026-12-01 | PostgreSQL B | Added 23-table migration, 8-table daily reconciliation, content-addressed persistence and restart verification |

## 1 Query performance optimization

Full-date queries in the baseline-oriented implementation took about 17.76 seconds. I added derived structures and revised query paths for common analytical ranges.

| Added structure or change | Purpose |
| --- | --- |
| `station_daily` | Daily station aggregates for trend and ranking queries |
| `release_od_pair` | Release-level directional OD summary for full-range popular-pair queries |
| `peak_daily` | Daily morning and evening peak OD aggregation |
| `release_peak_flow` | Release-level peak OD summary |
| Import and release refresh logic | Generates derived summaries inside existing import and publication transactions |
| `tools/benchmark_queries.py` | Measures one-day, seven-day and full-range query performance |

The measured full 123-day query fell from 17.76 seconds to about 2.34 seconds. The performance report records the benchmark setup and query-plan findings.

## 2 Early and evening peak OD analysis

I added a dedicated peak-analysis path and interface behavior that were not present in the main baseline.

| Capability | Added behavior |
| --- | --- |
| Default periods | Morning 07:00 to 09:00 and evening 17:00 to 19:00 |
| Direction handling | A to B and B to A remain separate |
| Pair comparison | Forward, reverse, combined total and absolute direction difference |
| Flow balance | Top net-inflow and net-outflow stations |
| Filtering | Date range, workday type and selected station |
| API | `/api/peak` |

The formal-data peak totals measured during this work were 169,529,888 morning trips and 136,643,022 evening trips.

## 3 OD heatmap

I added a directional OD matrix that shows station-to-station intensity without creating roughly 90,000 DOM nodes.

| Capability | Added behavior |
| --- | --- |
| Matrix | 302 by 302 directional station matrix |
| Period switching | Morning and evening peak |
| Rendering | Browser Canvas |
| Scale | Logarithmic color intensity |
| Inspection | Hover details and station-related flow highlighting |
| Filtering | Reuses the selected date, calendar type, station and peak period |
| API | `/api/heatmap` |

The heatmap report records the data source, response shape and observed query time.

## 4 Historical lines and minimum-transfer routes

The line and transfer module was added after the baseline.

| Result | Value or behavior |
| --- | --- |
| Historical lines | 14 |
| Stations matched | 302 |
| Station-line relationships | 373 |
| Transfer stations | 55 |
| Route objective | Minimize transfer count first, then station count |
| Map behavior | Filter stations by line and show line membership |
| API | `/api/route` |

The route implementation uses the historical 2017 line view rather than a current-day network. The line catalog source and generated files are retained in the repository.

## 5 Multi-user roles

The baseline used a single administrator model. I added three roles and a user-management interface.

| Role | Import | Publish | Network maintenance | User management |
| --- | --- | --- | --- | --- |
| Administrator | Yes | Yes | Yes | Yes |
| Data operator | Yes | No | Yes | No |
| Publication reviewer | No | Yes | No | No |

The implementation added `app_user`, user-bound sessions, password reset, user deactivation and protection against disabling the final administrator. The current SQLite application schema grew to 23 tables because of this work and the earlier analytical extensions.

## 6 Visible time-range filter

The baseline filter placed the time range inside a collapsed advanced section. I moved the start and end time controls into a dedicated visible row in the main filter panel.

The change affects `static/index.html` and `static/style.css`. Validation confirmed that a 06:00 to 06:10 query returned 170 entries while the full day returned 290 entries in the test state.

## 7 Tests, tools and documentation

The baseline repository did not include the later integrated test and analysis documentation set. I added:

| Added evidence | Contents |
| --- | --- |
| `tests/test_integration.py` | Database, import, rollback, release, authentication, role, peak, heatmap, route and filter tests |
| `tools/benchmark_queries.py` | Query performance benchmark |
| `tools/build_line_catalog.py` | Historical line catalog generator |
| `docs/API.md` | Query and administration API reference |
| `docs/DATA_DICTIONARY.md` | Detailed database field and relationship reference |
| `docs/FORMAL_DATA_REGRESSION.md` | Formal import and integrity evidence |
| `docs/PERFORMANCE.md` | Index and query-performance results |
| `docs/PEAK_ANALYSIS.md` | Peak OD method and results |
| `docs/HEATMAP.md` | Matrix and API documentation |
| `docs/LINE_TRANSFER.md` | Historical line and route documentation |

The complete current B branch contains the application integration tests and the PostgreSQL migration contract tests.

## 8 A dependency

Member A delivered the PostgreSQL user, 23-table schema, constraints, indexes,
data dictionary and report independently on branch `wm`. The B branch does not
copy or modify A files. B assumes the target `public` schema already exists and
uses the same 23 entities and 31 relationships documented in the current ER model.

## 9 B PostgreSQL migration and persistent files

Member B owns the migration and persistence implementation. It maps all 23 tables
from a consistent SQLite snapshot to PostgreSQL.

| Added after main | Result |
| --- | --- |
| SQLite consistency snapshot | Backup API snapshot, quick check and SHA-256 recorded |
| Table migration | 23 PostgreSQL tables mapped in parent-to-child order |
| Recovery | Resume mode uses primary-key upsert and a checkpoint after each table |
| Session policy | Active login sessions skipped by default |
| Table reconciliation | Source, inserted and target row counts compared |
| Daily reconciliation | Eight date-bearing tables compared by day and numeric totals |
| File persistence | SHA-256 object paths, atomic writes and JSON manifest |
| Restart traceability | Separate-process verification checks object presence, size and hash |
| Formal snapshot | 9,437,163,520-byte snapshot passed quick check |
| Formal persistence | Two source files and two reports persisted; restart verification checked all four |

B now has a formally agreed scope of the latest 76 days. The corresponding closed
snapshot migrated all 23 tables into PostgreSQL 18.6 and passed both table and
655-case daily reconciliation.

A 7.4 MB one-day sample for 2017-05-04 passed SQLite quick and foreign-key checks,
retained all 23 tables, and validated through the same B dry-run contract.

## 10 Validation evidence

| Check | Result |
| --- | --- |
| Python integration and PostgreSQL B migration tests | 21 passed |
| JavaScript syntax | Passed |
| Cloudflare proxy test | Passed |
| B source contract | 23 of 23 tables and all required columns matched |
| B daily coverage | 8 date tables; 76 business days plus full 123-day calendar |
| B source snapshot | 9,437,163,520-byte formal snapshot passed quick check |
| B persistent restart check | 5 of 5 formal objects present and hash-matched |
| Live PostgreSQL migration | 23 of 23 tables passed; 655 of 655 daily checks passed |

## 11 Current boundaries

The record distinguishes implemented repository work from local runtime state and future team work.

| Area | Current state |
| --- | --- |
| Post-main application features | Implemented in source and covered by the current test suite |
| PostgreSQL A schema | Delivered separately on `wm`; 23 RDS tables observed |
| B data migration | Latest-76-day scope fully migrated and reconciled in PostgreSQL |
| C PostgreSQL runtime adapter | Not completed |
| D cloud deployment | Not completed |
| E stable Cloudflare cutover | Not completed |
| F final group report and video | A contribution report exists; group-wide assets remain outside this record |
