CREATE TABLE housing (
  fips TEXT PRIMARY KEY, county TEXT NOT NULL, period TEXT NOT NULL,
  households INTEGER NOT NULL CHECK (households > 0),
  rent INTEGER CHECK (rent >= 0)
);
CREATE TABLE broadband (
  fips TEXT PRIMARY KEY REFERENCES housing(fips),
  period TEXT NOT NULL,
  subscribed_pct REAL NOT NULL CHECK (subscribed_pct BETWEEN 0 AND 100)
);
CREATE VIEW county_gap AS
SELECT h.fips, h.county, h.period, h.households, h.rent,
       b.subscribed_pct, round(100 - b.subscribed_pct, 1) AS gap_pct,
       CAST(round(h.households * (1000 - round(b.subscribed_pct*10)) / 1000.0) AS INTEGER) AS gap_est
FROM housing h JOIN broadband b USING (fips, period);
