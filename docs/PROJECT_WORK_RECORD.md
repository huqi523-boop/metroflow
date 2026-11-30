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
| Current working branch | `wm` |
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
| 2026-11-30 | Oracle A | Added Oracle user, schema, constraint, index, connection and validation assets based on the 16-table main baseline |
| 2026-11-30 | Oracle B | Added snapshot migration, table and daily reconciliation, content-addressed file persistence and restart verification |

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

The complete current test suite contains 19 tests after adding Oracle schema contract checks.

## 8 Oracle A delivery

The Oracle work is based on the repository main baseline's 16-table schema. It does not count the repository's later 23-table SQLite extensions because those extensions are not part of `origin/main`.

| Added after main | Status |
| --- | --- |
| Non-DBA project-user and profile script | Prepared; live execution pending credentials |
| 16-table Oracle DDL | Prepared and statically checked |
| 16 primary keys, 17 foreign keys and 26 check constraints | Prepared and counted |
| 13 secondary indexes | Prepared and counted |
| 4 sequences and ID triggers | Prepared and counted |
| Oracle connection checker | Prepared; driver import verified |
| Constraint smoke test | Prepared; live Oracle execution pending |
| Oracle data dictionary | Completed |
| Oracle validation report | Completed |

The existing main ER diagram already represented the same 16 entities and 18 relationships, so no duplicate ER file was added.

## 9 B data migration and persistent files

Member B owns the migration and persistence implementation. It uses the same 16-table Oracle baseline and does not attempt to migrate the later SQLite-only extension tables.

| Added after main | Result |
| --- | --- |
| SQLite consistency snapshot | Backup API snapshot, quick check and SHA-256 recorded |
| Table migration | 16 baseline tables mapped in parent-to-child order |
| Recovery | Resume mode uses primary-key MERGE to avoid duplicate inserts |
| Session policy | Active login sessions skipped by default |
| Table reconciliation | Source, inserted and target row counts compared |
| Daily reconciliation | Six date-bearing tables compared by day and numeric totals |
| File persistence | SHA-256 object paths, atomic writes and JSON manifest |
| Restart traceability | Separate-process verification checks object presence, size and hash |
| Existing-resource test | Seven test files persisted; restart verification checked all seven |

The source snapshot and daily inventory logic were exercised against the isolated test state. A complete live Oracle migration remains pending because the real Oracle service and credentials are not available.

## 10 Validation evidence

| Check | Result |
| --- | --- |
| Python integration, Oracle contract and B migration tests | 23 passed |
| JavaScript syntax | Passed |
| Cloudflare proxy test | Passed |
| Oracle table set compared with `origin/main` | 16 of 16 matched |
| Oracle sensitive-file review | No Wallet, password file, cache or virtual environment committed |
| B source snapshot | 29,605,888-byte snapshot passed quick check |
| B persistent restart check | 7 of 7 objects present and hash-matched |
| A report visual QA | 10 pages inspected; no clipping or overlap |

## 11 Current boundaries

The record distinguishes implemented repository work from local runtime state and future team work.

| Area | Current state |
| --- | --- |
| Post-main application features | Implemented in source and covered by the current test suite |
| Oracle schema scripts | Committed on `wm`; live Oracle validation still requires credentials |
| B data migration | Implementation and local validation complete; live Oracle migration pending credentials |
| C Oracle runtime adapter | Not completed |
| D cloud deployment | Not completed |
| E stable Cloudflare cutover | Not completed |
| F final group report and video | A contribution report exists; group-wide assets remain outside this record |

## Source records

| Source | Role in this record |
| --- | --- |
| `docs/MEMORY.md` | Consolidated project memory for completed platform work |
| `docs/PROJECT_HANDOFF.md` | Detailed state and handoff history |
| `docs/README_CODE_CHANGES.md` | File-by-file comparison against the main baseline |
| `oracle/VALIDATION_REPORT.md` | Oracle implementation and verification status |
| `oracle/DATA_DICTIONARY.md` | Oracle table, key and constraint reference |
| `oracle/migration/VALIDATION_REPORT.md` | B-stage snapshot, reconciliation and persistence evidence |
| Git history | Repository-level commit evidence |
