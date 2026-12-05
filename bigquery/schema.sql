-- Lineage table for AI-generated art. push-bq creates this for you;
-- this file is here so you can show the schema on a slide.
-- Replace YOUR_PROJECT with your Google Cloud project id.

CREATE SCHEMA IF NOT EXISTS `YOUR_PROJECT.art_lineage`;

CREATE TABLE IF NOT EXISTS `YOUR_PROJECT.art_lineage.pieces` (
  piece_id        STRING NOT NULL,   -- id of this piece
  run_id          STRING,            -- id of the pipeline run that made it
  created_at      TIMESTAMP,
  kind            STRING,            -- original | remix
  prompt          STRING,            -- the original prompt
  instruction     STRING,            -- the edit instruction, for remixes
  model_requested STRING,            -- model we asked for
  model_version   STRING,            -- model version the API says it used
  response_id     STRING,            -- API response id, for audit
  generator       STRING,            -- gemini-api | offline-placeholder
  parent_id       STRING,            -- piece this one was made from (lineage edge)
  image_file      STRING,
  sha256          STRING,            -- fingerprint of the exact image file
  mime_type       STRING,
  width           INT64,
  height          INT64,
  watermark       STRING,            -- e.g. SynthID
  approved_by     STRING,            -- the human who signed off
  approved_at     TIMESTAMP,
  approval_note   STRING,
  source_images   ARRAY<STRUCT<      -- human-made inputs, with credit
    file_name STRING,
    sha256    STRING,
    owner     STRING,
    license   STRING,
    credit    STRING
  >>
);
