-- infra/clickhouse/init.sql

CREATE TABLE IF NOT EXISTS default.traffic_metrics
(
    window_start      DateTime('UTC'),
    window_end        DateTime('UTC'),
    run_id            String,
    scenario          UInt8,
    controller_type   LowCardinality(String),
    intersection_id   LowCardinality(String),
    avg_queue_length  Float64,              -- duran araç sayısı
    avg_waiting_time  Float64,              -- araç başına saniye
    avg_speed         Nullable(Float64),    -- m/s, pencerede araç yoksa NULL
    avg_occupancy     Float64,              -- 0-1 arası oran
    total_co2         Float64,              -- mg
    total_throughput  UInt64,               -- varışını tamamlayan araç
    record_count      UInt64,
    phase_ns_green    Float64,              -- pencere içindeki faz payları (0-1)
    phase_ns_yellow   Float64,
    phase_we_green    Float64,
    phase_we_yellow   Float64,
    inserted_at       DateTime('UTC') DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(window_start)
ORDER BY (run_id, intersection_id, window_start)
SETTINGS non_replicated_deduplication_window = 1000;

-- İleride adaptif kontrolcünün kararları buraya yazılacak
CREATE TABLE IF NOT EXISTS default.control_decisions
(
    decision_time     DateTime64(3, 'UTC'),
    run_id            String,
    scenario          UInt8,
    controller_type   LowCardinality(String),
    intersection_id   LowCardinality(String),
    sim_step          UInt32,
    previous_phase    UInt8,
    next_phase        UInt8,
    green_duration    Float64,              -- karar verilen yeşil süre (adım)
    queue_ns          Float64,
    queue_we          Float64,
    reason            String,
    inserted_at       DateTime('UTC') DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(decision_time)
ORDER BY (run_id, intersection_id, decision_time);
