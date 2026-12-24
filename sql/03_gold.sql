-- One row per labelled text (one per template). `ask` = it asks AI for something, shows it or sells it.
CREATE OR REPLACE VIEW workspace.prompt_tracker.gold_items AS
SELECT s.text_id, s.source, s.item_type, s.item_types, s.arms, s.found_by, s.copies, s.first_created_at,
  l.signal, l.output_type, l.category, transform(l.engines, e -> lower(e)) AS engines,
  CASE WHEN l.category IN ('portrait_photo_edit', 'art_design') THEN 'Images and design'
    WHEN l.category = 'video_creation' THEN 'Video'
    WHEN l.category IN ('business_productivity', 'marketing_social', 'career_jobs', 'ecommerce_product', 'finance_investing') THEN 'Work and selling'
    WHEN l.category = 'coding_data' THEN 'Coding and data'
    WHEN l.category IN ('writing_storytelling', 'translation_language') THEN 'Writing and language'
    WHEN l.category IN ('education_research', 'general_question') THEN 'Learning and questions'
    WHEN l.category = 'prompting_itself' THEN 'Prompting tips'
    WHEN l.category IN ('health_wellness', 'personal_life', 'roleplay_companionship') THEN 'Personal life'
    ELSE 'Unclear' END AS theme,
  CASE s.source WHEN 'wildchat' THEN 'Real ChatGPT chats' WHEN 'tiktok' THEN 'TikTok' ELSE initcap(s.source) END AS source_name,
  l.signal NOT IN ('not_ai', 'discussion') AS ask,
  array_contains(s.arms, 'engine') OR s.source = 'facebook' AS neutral_arm,
  s.source = 'wildchat' OR exists(s.found_by, f -> lower(f) LIKE '%chatgpt%') AS chatgpt_only
FROM (
  -- Chats: scripts send the same request with new details each time. Five or more sharing their first 30 letters count once.
  SELECT *, count(*) OVER (PARTITION BY source, opening) >= 5 AS bulk,
    row_number() OVER (PARTITION BY source, opening ORDER BY text_id) AS bulk_rank
  FROM (SELECT *, left(regexp_replace(lower(text), '[^\\p{L}]+', ''), 30) AS opening
        FROM workspace.prompt_tracker.silver_items WHERE is_template_rep)
) s JOIN workspace.prompt_tracker.labels l USING (text_id)
WHERE NOT (s.source = 'wildchat' AND s.bulk AND s.bulk_rank > 1);

-- Category share within each source. Task searches are left out: we chose those topics.
CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_category_share AS
SELECT source, category, count(*) AS n, count(*) / sum(count(*)) OVER (PARTITION BY source) AS share
FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm GROUP BY 1, 2;

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_output_share AS
SELECT source, scope, output_type, count(*) AS n, count(*) / sum(count(*)) OVER (PARTITION BY source, scope) AS share
FROM (SELECT *, explode(IF(chatgpt_only, array('all_tools', 'chatgpt_only'), array('all_tools'))) AS scope
      FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm)
GROUP BY 1, 2, 3;

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_theme_share AS
SELECT source_name, theme, count(*) AS n, count(*) / sum(count(*)) OVER (PARTITION BY source_name) AS share
FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm GROUP BY 1, 2;

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_visual_share AS
SELECT source_name, count(*) AS n, avg(IF(output_type IN ('image', 'video'), 1, 0)) AS visual_share,
  avg(IF(output_type = 'unclear', 1, 0)) AS unclear_share
FROM workspace.prompt_tracker.gold_items WHERE ask AND neutral_arm AND chatgpt_only GROUP BY 1;

-- Tools named in posts found through topic searches, which never mention a tool.
CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_tool_mentions AS
SELECT source_name, tool, count(DISTINCT text_id) AS posts FROM (
  SELECT source_name, text_id, explode(engines) AS e FROM workspace.prompt_tracker.gold_items
  WHERE ask AND NOT neutral_arm AND source IN ('reddit', 'instagram'))
LATERAL VIEW explode(array(CASE WHEN e RLIKE 'chatgpt|^gpt' THEN 'ChatGPT' WHEN e RLIKE 'claude' THEN 'Claude'
  WHEN e RLIKE 'gemini|nano ?banana' THEN 'Gemini' WHEN e RLIKE 'midjourney' THEN 'Midjourney' WHEN e RLIKE 'grok' THEN 'Grok'
  WHEN e RLIKE 'copilot' THEN 'Copilot' WHEN e RLIKE 'deepseek' THEN 'DeepSeek' WHEN e RLIKE 'perplexity' THEN 'Perplexity' END)) t AS tool
WHERE tool IS NOT NULL GROUP BY 1, 2;

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_related_searches AS
SELECT text AS phrase, IF(array_contains(item_types, 'also_search'), 'People also search for', 'People also ask') AS kind,
  copies AS found_on_searches
FROM workspace.prompt_tracker.silver_items
WHERE source = 'google' AND (array_contains(item_types, 'also_search') OR array_contains(item_types, 'also_ask'));

CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_actor_performance AS
SELECT split_part(actor, '/', 2) AS actor, count(*) AS runs, sum(items) AS items, sum(items) / sum(run_secs) * 60 AS items_per_min,
  sum(list_price_usd) AS list_price_usd, sum(usage_usd) AS usage_usd,
  try_divide(sum(list_price_usd), sum(items)) * 1000 AS list_per_1k, try_divide(sum(usage_usd), sum(items)) * 1000 AS usage_per_1k
FROM workspace.prompt_tracker.bronze_runs GROUP BY 1;

-- What real chats want done, and what Reddit help requests are stuck on (see 05_details.sql.tmpl).
CREATE OR REPLACE TABLE workspace.prompt_tracker.gold_details AS
SELECT g.source, g.category, d.kind, count(*) AS n
FROM workspace.prompt_tracker.gold_items g JOIN workspace.prompt_tracker.details d USING (text_id)
WHERE g.source = 'wildchat' OR g.signal = 'help_request' GROUP BY 1, 2, 3;
