-- Deliberately wrong join for the audit replay only. No writes.
-- Denver and Fremont exchange rates while keeping their own household totals.
SELECT h.fips, h.county, h.period, h.households, h.rent, b.subscribed_pct,
       round(100 - b.subscribed_pct, 1) AS gap_pct,
       CAST(round(h.households * (1000 - round(b.subscribed_pct*10)) / 1000.0) AS INTEGER) AS gap_est
FROM housing h JOIN broadband b
  ON h.period = b.period AND b.fips = CASE h.fips
      WHEN '08031' THEN '08043'
      WHEN '08043' THEN '08031'
      ELSE h.fips END
ORDER BY h.fips;
