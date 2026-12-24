CREATE OR REPLACE TABLE workspace.prompt_tracker.bronze_items AS
SELECT source, coalesce(arm, 'engine') AS arm, regexp_extract(_metadata.file_path, '/raw/([^/]+)/', 1) AS phase,
       run_id, CAST(collected_at AS TIMESTAMP) AS collected_at, parse_json(payload) AS payload,
       _metadata.file_path AS file_path
FROM read_files('/Volumes/workspace/prompt_tracker/landing/raw/', format => 'json', recursiveFileLookup => true,
                schema => 'source STRING, arm STRING, run_id STRING, collected_at STRING, payload STRING');

CREATE OR REPLACE TABLE workspace.prompt_tracker.bronze_runs AS
SELECT * EXCEPT (_rescued_data) FROM read_files('/Volumes/workspace/prompt_tracker/landing/ledger/', format => 'json');

-- One row per distinct text per source; usernames are never carried past bronze.
CREATE OR REPLACE TABLE workspace.prompt_tracker.silver_items AS
SELECT *, text_id = min(text_id) OVER (PARTITION BY source, template_id) AS is_template_rep FROM (
WITH base AS (
  SELECT source, arm, phase,
    CASE source WHEN 'reddit' THEN payload:dataType::STRING WHEN 'wildchat' THEN 'conversation' ELSE 'post' END AS item_type,
    payload:id::STRING AS item_id,
    CASE source
      WHEN 'reddit' THEN IF(payload:dataType::STRING = 'post',
        concat_ws('\n', payload:title::STRING, payload:selftext::STRING), payload:body::STRING)
      WHEN 'tiktok' THEN payload:desc::STRING
      WHEN 'instagram' THEN payload:caption::STRING
      ELSE payload:text::STRING END AS text,
    CASE source WHEN 'reddit' THEN payload:source::STRING WHEN 'tiktok' THEN payload:searchQuery::STRING
      WHEN 'wildchat' THEN payload:model::STRING ELSE payload:source::STRING END AS found_by,
    try_cast(coalesce(payload:created_at::STRING, payload:createdAt::STRING, payload:timestamp::STRING) AS TIMESTAMP) AS created_at,
    coalesce(payload:permalink::STRING, payload:url::STRING) AS url
  FROM workspace.prompt_tracker.bronze_items WHERE source NOT IN ('google', 'google_serp', 'google_related')
  UNION ALL
  SELECT b.source, b.arm, b.phase, 'suggestion', NULL, s.value::STRING,
    variant_get(parse_json(b.payload:content::STRING), '$[0]', 'STRING'), NULL, NULL
  FROM workspace.prompt_tracker.bronze_items b,
    LATERAL variant_explode(variant_get(parse_json(b.payload:content::STRING), '$[1]', 'VARIANT')) s
  WHERE b.source = 'google' AND b.payload:ok::BOOLEAN
  UNION ALL
  SELECT 'google', arm, phase, payload:kind::STRING, NULL, payload:text::STRING, payload:query::STRING, NULL, NULL
  FROM workspace.prompt_tracker.bronze_items WHERE source = 'google_related'
)
SELECT sha2(concat(source, '|', lower(regexp_replace(trim(text), '\\s+', ' '))), 256) AS text_id,
  source, min(item_type) AS item_type, collect_set(item_type) AS item_types, any_value(text) AS text,
  collect_set(arm) AS arms, collect_set(phase) AS phases,
  -- same opening once digits and punctuation are gone = one repeated template
  any_value(sha2(left(regexp_replace(lower(text), '[^\\p{L}]+', ''), 120), 256)) AS template_id,
  count(DISTINCT coalesce(item_id, found_by)) AS copies, collect_set(found_by) AS found_by,
  min(created_at) AS first_created_at, any_value(url) AS url
FROM base WHERE length(trim(text)) >= 3
GROUP BY 1, 2);
