-- PostGIS initialization script for PostgreSQL deployment
CREATE EXTENSION IF NOT EXISTS postgis;

-- Optional spatial view/index helpers applied after SQLAlchemy tables exist:
-- ALTER TABLE civic_issues ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);
-- CREATE INDEX IF NOT EXISTS idx_civic_issues_geom ON civic_issues USING GIST (geom);
-- ALTER TABLE geographic_reference_data ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);
-- CREATE INDEX IF NOT EXISTS idx_geo_ref_geom ON geographic_reference_data USING GIST (geom);
