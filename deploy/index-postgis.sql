CREATE INDEX IF NOT EXISTS users_location_geography
ON users USING gist ((ST_SetSRID(ST_MakePoint(lng,lat),4326)::geography));
