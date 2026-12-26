-- Energie-uurwaarden van de stal (zon, melkkoeling, overig verbruik, tank). Correcties behouden historie.
CREATE TABLE energy_hour (
  id bigserial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  hour_start timestamptz NOT NULL,
  observed_offset text,
  business_date date NOT NULL,
  solar_kwh numeric NOT NULL CHECK (solar_kwh >= 0),
  cooling_kwh numeric NOT NULL CHECK (cooling_kwh >= 0),
  other_kwh numeric NOT NULL CHECK (other_kwh >= 0),
  tank_temp_c numeric,               -- NULL = niet gemeten, dus onbekend
  source_id int NOT NULL REFERENCES source(id),
  delivery_id int NOT NULL REFERENCES raw_delivery(id),
  source_record_id text NOT NULL,
  content_hash text NOT NULL,
  recorded_at timestamptz NOT NULL,
  superseded_at timestamptz
);
CREATE UNIQUE INDEX energy_hour_record ON energy_hour (farm_id, source_id, source_record_id) WHERE superseded_at IS NULL;
CREATE UNIQUE INDEX energy_hour_time ON energy_hour (farm_id, hour_start) WHERE superseded_at IS NULL;
CREATE INDEX energy_hour_day ON energy_hour (farm_id, business_date) WHERE superseded_at IS NULL;
