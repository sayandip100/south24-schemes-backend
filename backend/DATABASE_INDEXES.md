# Database indexing and fetch optimization

Targeted indexes are declared on Django models and applied through migrations:

| Index | Query supported |
| --- | --- |
| entry_asof_id_idx | Report as_of_date range filtering |
| entry_unit_asof_idx | Unit/department-scoped reports within a date range |
| entry_period_asof_idx | Period reports with optional date ranges |
| entry_scheme_asof_idx | Scheme reports with optional date ranges |
| entry_recent_idx | Most recently updated entry lists |
| entry_unit_recent_idx | Recent entries within a unit |
| project_unit_recent_idx | Assigned Major Works unit projects, newest first |
| assignment_user_module_idx | Permission checks by user and SCHEMES/MAJOR_WORKS module |
| field_version_order_idx | Historical form parameters in display order |

Existing primary-key, username/code/UUID uniqueness, foreign-key indexes and business uniqueness constraints remain intact. EntryValue already has an (entry_id, field_id) unique index supporting answer fetches and correlated status checks. No wide text-value index is added. Small department/scheme lookup tables and low-selectivity boolean flags are not given speculative standalone indexes.

Entry list ordering now uses updated_at DESC, id DESC so timestamps tied across entries have stable pagination. Assigned schemes fetch their templates, candidate versions, and assigned units in batches: queries stay at four for both one and many schemes, with active versions taking precedence over draft versions. Assignment scope and inactive-template behavior remain enforced.

New indexes do not force PostgreSQL to use them. For empty/small tables the planner may correctly select sequential scans. Real latency improvement must be measured with representative saved entries and EXPLAIN (ANALYZE, BUFFERS) after data grows. Indexes occupy storage and add write overhead; these choices follow current API filter and ordering paths rather than indexing every field. Department and cross-table name sorting can still require a sort; unfiltered full exports still read all matching data.

The initial installation uses standard transactional index migrations because the entry/project tables are empty and assignment/form tables are small. Plan concurrent index creation before deploying equivalent changes to a populated production database under sustained writes. Existing migrations remain unchanged.

For future performance checks, inspect pg_stat_user_indexes and actual query plans before adding or removing indexes. Do not use enable_seqscan=off in application connections, and do not benchmark using private credential data.
