-- Compare the two rankings. A tie receives the same rank.
SELECT county, households, gap_pct, gap_est,
       rank() OVER (ORDER BY gap_pct DESC) AS share_rank,
       rank() OVER (ORDER BY gap_est DESC) AS size_rank
FROM county_gap
ORDER BY size_rank, county;
