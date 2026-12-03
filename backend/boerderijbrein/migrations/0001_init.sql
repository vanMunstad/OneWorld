-- Nelis Boerderijbrein: canoniek model. Alle records dragen farm_id.
-- Tijden: timestamptz (UTC) + oorspronkelijke offset als tekst; bedrijfsdag in Europe/Amsterdam.

CREATE TABLE farm (
  id serial PRIMARY KEY,
  code text UNIQUE NOT NULL,
  name text NOT NULL,
  timezone text NOT NULL DEFAULT 'Europe/Amsterdam'
);

CREATE TABLE app_user (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  name text NOT NULL,
  role text NOT NULL CHECK (role IN ('eigenaar','medewerker','adviseur')),
  token text UNIQUE NOT NULL
);

CREATE TABLE source (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  code text NOT NULL,
  name text NOT NULL,
  adapter_id text NOT NULL,
  support_status text NOT NULL,
  expected_freshness_hours int,
  UNIQUE (farm_id, code)
);

CREATE TABLE raw_delivery (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  source_id int NOT NULL REFERENCES source(id),
  profile_id text NOT NULL,
  filename text NOT NULL,
  sha256 text NOT NULL,
  size_bytes int NOT NULL,
  storage_path text NOT NULL,
  received_at timestamptz NOT NULL,
  UNIQUE (farm_id, source_id, sha256)
);

CREATE TABLE import_run (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  delivery_id int REFERENCES raw_delivery(id),
  source_id int NOT NULL REFERENCES source(id),
  profile_id text NOT NULL,
  filename text NOT NULL,
  started_at timestamptz NOT NULL,
  finished_at timestamptz,
  status text NOT NULL,           -- verwerkt | al_geimporteerd | mislukt
  report jsonb NOT NULL DEFAULT '{}'
);

CREATE TABLE quarantine_row (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  import_run_id int NOT NULL REFERENCES import_run(id),
  row_number int NOT NULL,
  raw jsonb NOT NULL,
  reason text NOT NULL,
  resolved_at timestamptz
);

CREATE TABLE animal (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  internal_key text NOT NULL,       -- stabiele interne sleutel
  display_name text,
  birth_date date,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (farm_id, internal_key)
);

-- Identifiers en aliassen met bron en geldigheid. Stalnummers zijn herbruikbare aliassen.
CREATE TABLE animal_identifier (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  scheme text NOT NULL,             -- levensnummer | stalnummer | bronref:<source>
  value text NOT NULL,
  valid_from timestamptz,
  valid_to timestamptz,
  source_id int REFERENCES source(id),
  delivery_id int REFERENCES raw_delivery(id),
  CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from)
);
CREATE INDEX ON animal_identifier (farm_id, scheme, value);

CREATE TABLE animal_group (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  code text NOT NULL,
  name text NOT NULL,
  purpose text NOT NULL CHECK (purpose IN ('voergroep','huisvestingsgroep','analysecohort')),
  UNIQUE (farm_id, code)
);

CREATE TABLE membership (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  group_id int NOT NULL REFERENCES animal_group(id),
  valid_from timestamptz NOT NULL,
  valid_to timestamptz,
  recorded_at timestamptz NOT NULL,
  source_id int NOT NULL REFERENCES source(id),
  delivery_id int REFERENCES raw_delivery(id),
  source_record_id text NOT NULL,
  CHECK (valid_to IS NULL OR valid_to > valid_from),
  UNIQUE (farm_id, source_id, source_record_id)
);

CREATE TABLE ration_version (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  code text NOT NULL,
  version text NOT NULL,
  description text,
  source_id int NOT NULL REFERENCES source(id),
  UNIQUE (farm_id, code, version)
);

-- Aangeboden rantsoen aan een groep, met geldigheid. Geen gemeten individuele opname.
CREATE TABLE ration_offer (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  group_id int NOT NULL REFERENCES animal_group(id),
  ration_version_id int NOT NULL REFERENCES ration_version(id),
  valid_from timestamptz NOT NULL,
  valid_to timestamptz,
  recorded_at timestamptz NOT NULL,
  source_id int NOT NULL REFERENCES source(id),
  delivery_id int REFERENCES raw_delivery(id),
  source_record_id text NOT NULL,
  CHECK (valid_to IS NULL OR valid_to > valid_from),
  UNIQUE (farm_id, source_id, source_record_id)
);

CREATE TABLE device (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  source_id int NOT NULL REFERENCES source(id),
  code text NOT NULL,
  kind text NOT NULL,
  UNIQUE (farm_id, source_id, code)
);

-- Waarnemingen. Bronwaarde en broneenheid naast genormaliseerde waarde.
CREATE TABLE observation (
  id bigserial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  metric text NOT NULL,             -- melk_massa_kg | melk_volume_l | herkauwen_min_dag
  value numeric NOT NULL,
  unit text NOT NULL,
  value_raw text NOT NULL,
  unit_raw text NOT NULL,
  observed_at timestamptz NOT NULL,
  observed_offset text,             -- oorspronkelijke offset, bv +01:00
  business_date date NOT NULL,      -- Europe/Amsterdam
  device_id int REFERENCES device(id),
  source_id int NOT NULL REFERENCES source(id),
  delivery_id int NOT NULL REFERENCES raw_delivery(id),
  source_record_id text NOT NULL,
  content_hash text NOT NULL,
  recorded_at timestamptz NOT NULL, -- wanneer bekend in dit systeem
  superseded_by bigint REFERENCES observation(id),
  superseded_at timestamptz
);
CREATE UNIQUE INDEX observation_current_uq ON observation (farm_id, source_id, source_record_id) WHERE superseded_at IS NULL;
CREATE INDEX ON observation (farm_id, metric, business_date) WHERE superseded_at IS NULL;
CREATE INDEX ON observation (animal_id, business_date);

CREATE TABLE farm_event (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  kind text NOT NULL,               -- afkalven | afvoer | aanvoer
  event_time timestamptz NOT NULL,
  recorded_at timestamptz NOT NULL, -- wanneer het feit bekend werd
  source_id int NOT NULL REFERENCES source(id),
  delivery_id int REFERENCES raw_delivery(id),
  source_record_id text NOT NULL,
  details jsonb NOT NULL DEFAULT '{}',
  superseded_by int REFERENCES farm_event(id),
  superseded_at timestamptz
);
CREATE UNIQUE INDEX farm_event_current_uq ON farm_event (farm_id, source_id, source_record_id) WHERE superseded_at IS NULL;

-- Afgeleide vensters per dier (reproduceerbare berekening met versie).
CREATE TABLE observation_window (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  metric text NOT NULL,
  analysis_date date NOT NULL,
  calc_id text NOT NULL,            -- berekening + versie
  baseline_from date NOT NULL,
  baseline_to date NOT NULL,
  window_from date NOT NULL,
  window_to date NOT NULL,
  baseline_mean numeric,
  window_mean numeric,
  ratio numeric,
  coverage_status text NOT NULL,    -- voldoende | onvoldoende | onvergelijkbaar
  coverage_reason text,
  deviating boolean,                -- NULL = onbekend
  delivery_ids int[] NOT NULL DEFAULT '{}',
  device_ids int[] NOT NULL DEFAULT '{}',
  computed_at timestamptz NOT NULL,
  computed_job_id bigint,
  UNIQUE (farm_id, animal_id, metric, analysis_date, calc_id)
);

CREATE TABLE signal (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  kind text NOT NULL,               -- groep | individueel | gegevens
  rule_id text NOT NULL,
  rule_version text NOT NULL,
  subject_key text NOT NULL,        -- bv groep:NOORD of dier:12
  status text NOT NULL,             -- actief | ingetrokken
  urgency text NOT NULL,            -- urgent | normaal
  title text NOT NULL,
  reference_date date NOT NULL,
  analysis jsonb NOT NULL,
  graph_snapshot_version int,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  retracted_at timestamptz,
  retract_reason text,
  workflow_status text NOT NULL DEFAULT 'nieuw'  -- nieuw | gezien
);
CREATE UNIQUE INDEX signal_active_uq ON signal (farm_id, rule_id, subject_key) WHERE status = 'actief';

CREATE TABLE signal_revision (
  id serial PRIMARY KEY,
  signal_id int NOT NULL REFERENCES signal(id),
  revision int NOT NULL,
  created_at timestamptz NOT NULL,
  status text NOT NULL,
  analysis jsonb NOT NULL,
  note text,
  UNIQUE (signal_id, revision)
);

CREATE TABLE evidence (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  signal_id int NOT NULL REFERENCES signal(id),
  revision int NOT NULL,
  kind text NOT NULL,               -- waarneming | venster | lidmaatschap | rantsoen | levering | berekening | graafvraag
  ref_table text,
  ref_id bigint,
  description text NOT NULL,
  payload jsonb NOT NULL DEFAULT '{}'
);

CREATE TABLE data_issue (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  source_id int REFERENCES source(id),
  kind text NOT NULL,
  issue_key text NOT NULL,
  title text NOT NULL,
  details jsonb NOT NULL DEFAULT '{}',
  status text NOT NULL DEFAULT 'open',
  created_at timestamptz NOT NULL,
  resolved_at timestamptz,
  UNIQUE (farm_id, issue_key)
);

CREATE TABLE task (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  signal_id int REFERENCES signal(id),
  title text NOT NULL,
  description text,
  status text NOT NULL CHECK (status IN ('concept','nieuw','gezien','toegewezen','in_uitvoering','afgerond','afgewezen')),
  owner_user_id int REFERENCES app_user(id),
  due_date date,
  postpone_reason text,
  protocol_id int,
  created_by int NOT NULL REFERENCES app_user(id),
  created_at timestamptz NOT NULL,
  confirmed_at timestamptz,
  confirmed_by int REFERENCES app_user(id)
);

CREATE TABLE task_animal (
  task_id int NOT NULL REFERENCES task(id),
  animal_id int NOT NULL REFERENCES animal(id),
  PRIMARY KEY (task_id, animal_id)
);

CREATE TABLE task_history (
  id serial PRIMARY KEY,
  task_id int NOT NULL REFERENCES task(id),
  at timestamptz NOT NULL,
  by_user_id int NOT NULL REFERENCES app_user(id),
  from_status text,
  to_status text NOT NULL,
  note text
);

CREATE TABLE outcome (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  task_id int NOT NULL REFERENCES task(id),
  text text NOT NULL,
  observed_at timestamptz NOT NULL,
  recorded_by int NOT NULL REFERENCES app_user(id),
  recorded_at timestamptz NOT NULL
);

CREATE TABLE note (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  animal_id int NOT NULL REFERENCES animal(id),
  text text NOT NULL,
  status text NOT NULL CHECK (status IN ('concept','bevestigd')),
  author_id int NOT NULL REFERENCES app_user(id),
  created_at timestamptz NOT NULL,
  confirmed_at timestamptz
);

CREATE TABLE protocol (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  code text NOT NULL,
  title text NOT NULL,
  body text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('ervaring','werkinstructie','protocol_dierenarts')),
  version text NOT NULL,
  owner text NOT NULL,
  approved_by text,
  valid_from date NOT NULL,
  valid_to date,
  scope text NOT NULL,
  UNIQUE (farm_id, code, version)
);

-- Duurzame opdrachten (outbox). Wijziging + opdracht in één transactie.
CREATE TABLE job (
  id bigserial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  kind text NOT NULL,
  payload jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  started_at timestamptz,
  done_at timestamptz,
  attempts int NOT NULL DEFAULT 0,
  last_error text
);
CREATE INDEX ON job (done_at, id);

CREATE TABLE graph_snapshot (
  id serial PRIMARY KEY,
  farm_id int NOT NULL REFERENCES farm(id),
  version int NOT NULL,
  checkpoint_job_id bigint NOT NULL,   -- alle jobs t/m dit id zijn verwerkt
  data_cutoff timestamptz,             -- nieuwste recorded_at in de projectie
  created_at timestamptz NOT NULL,
  triple_count int NOT NULL,
  content_hash text NOT NULL,
  shacl_conforms boolean NOT NULL,
  shacl_report text,
  turtle text NOT NULL,
  UNIQUE (farm_id, version)
);
