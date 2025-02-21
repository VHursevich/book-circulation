WITH RECURSIVE months(first, cutoff) AS (
  SELECT first_month, as_of FROM report WHERE first_month <= as_of
  UNION ALL
  SELECT date(first,'+1 month'), cutoff FROM months WHERE date(first,'+1 month') <= cutoff
), spans AS (
  SELECT first,
     max(first,date(due,'+1 day')) AS a,
     min(date(first,'+1 month','-1 day'),coalesce(returned,cutoff),cutoff) AS b
  FROM months CROSS JOIN loans
)
SELECT first, coalesce(sum(CASE WHEN b>=a THEN CAST(julianday(b)-julianday(a)+1 AS INTEGER) END),0)
FROM months LEFT JOIN spans USING(first) GROUP BY first ORDER BY first;
