-- Trap check: the Lakehouse SQL analytics endpoint should reject this.
-- Expected error: "Recursive CTEs are unsupported in this version of Synapse SQL".
-- The query uses no table, so it runs before any data is loaded.
WITH walk (n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM walk WHERE n < 3
)
SELECT n FROM walk;
