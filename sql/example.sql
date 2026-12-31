-- Ties share a rank. A positive change means count puts the county closer to first.
WITH ranks AS (
    SELECT county, households, gap_pct, gap_est,
           rank() OVER (ORDER BY gap_pct DESC) AS share_rank,
           rank() OVER (ORDER BY gap_est DESC) AS size_rank
    FROM county_gap
)
SELECT *, share_rank - size_rank AS rank_gain_by_count
FROM ranks
ORDER BY size_rank, county;
