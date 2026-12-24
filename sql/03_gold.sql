-- One row per labelled text (one per template). `ask` = it asks AI for something, shows it or sells it.
CREATE OR REPLACE VIEW workspace.prompt_tracker.gold_items AS
SELECT s.text_id, s.source, s.item_type, s.item_types, s.arms, s.found_by, s.copies, s.first_created_at,
  l.signal, l.output_type, l.category, transform(l.engines, e -> lower(e)) AS engines,
  l.signal NOT IN ('not_ai', 'discussion') AS ask,
  array_contains(s.arms, 'engine') OR s.source = 'facebook' AS neutral_arm,
  s.source = 'wildchat' OR exists(s.found_by, f -> lower(f) LIKE '%chatgpt%') AS chatgpt_only
FROM workspace.prompt_tracker.silver_items s JOIN workspace.prompt_tracker.labels l USING (text_id)
WHERE s.is_template_rep;

-- Category share within each source. Task searches are left out: we chose those topics.
CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_category_share AS
SELECT source, category, count(*) AS n, count(*) / sum(count(*)) OVER (PARTITION BY source) AS share
FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm GROUP BY 1, 2;

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_output_share AS
SELECT source, scope, output_type, count(*) AS n, count(*) / sum(count(*)) OVER (PARTITION BY source, scope) AS share
FROM (SELECT *, explode(IF(chatgpt_only, array('all_tools', 'chatgpt_only'), array('all_tools'))) AS scope
      FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm)
GROUP BY 1, 2, 3;
