CREATE TABLE IF NOT EXISTS workspace.prompt_tracker.labels (
  text_id STRING, source STRING, model STRING, signal STRING, output_type STRING, category STRING,
  engines ARRAY<STRING>, error STRING, labelled_at TIMESTAMP);
