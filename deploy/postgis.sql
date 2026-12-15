CREATE EXTENSION IF NOT EXISTS postgis;
-- Tables are initialized by SQLAlchemy on startup. Spatial index is added separately
-- after the first startup by deploy/index-postgis.sql.
