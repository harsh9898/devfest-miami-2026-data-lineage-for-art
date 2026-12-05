-- Lineage queries. Replace YOUR_PROJECT with your Google Cloud project id.

-- 1. The receipt for one piece.
SELECT *
FROM `YOUR_PROJECT.art_lineage.pieces`
WHERE piece_id = 'PUT_PIECE_ID_HERE';

-- 2. Every piece that used a given artist's work (credit check).
SELECT p.piece_id, p.kind, s.owner, s.license, p.approved_by, p.created_at
FROM `YOUR_PROJECT.art_lineage.pieces` AS p,
     UNNEST(p.source_images) AS s
WHERE s.owner = 'YOUR_NAME'
ORDER BY p.created_at;

-- 3. Trace a remix back to its original (recursive lineage, like tracing a
--    dashboard number back to its raw table).
WITH RECURSIVE chain AS (
  SELECT piece_id, parent_id, kind,
         COALESCE(instruction, prompt) AS what,
         model_version, approved_by, 0 AS depth
  FROM `YOUR_PROJECT.art_lineage.pieces`
  WHERE piece_id = 'PUT_REMIX_ID_HERE'
  UNION ALL
  SELECT p.piece_id, p.parent_id, p.kind,
         COALESCE(p.instruction, p.prompt),
         p.model_version, p.approved_by, c.depth + 1
  FROM `YOUR_PROJECT.art_lineage.pieces` AS p
  JOIN chain AS c ON p.piece_id = c.parent_id
)
SELECT depth, piece_id, kind, what, model_version, approved_by
FROM chain
ORDER BY depth;

-- 4. Governance check: anything not yet approved by a human.
SELECT piece_id, kind, created_at
FROM `YOUR_PROJECT.art_lineage.pieces`
WHERE approved_by IS NULL
ORDER BY created_at;

-- 5. Which model versions made what (useful when a model changes).
SELECT model_version, COUNT(*) AS pieces,
       COUNTIF(approved_by IS NOT NULL) AS approved
FROM `YOUR_PROJECT.art_lineage.pieces`
GROUP BY model_version
ORDER BY pieces DESC;
