# spark_processor.py
"""traffic.raw akışını 10 saniyelik pencerelerde özetler.

Özetler ClickHouse'a (HTTP) ve traffic.metrics topic'ine yazılır.
"""
import hashlib
import os
import time

import requests
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    LongType,
    StringType,
    StructField,
    StructType,
)

KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
RAW_TOPIC = os.getenv("KAFKA_RAW_TOPIC", "traffic.raw")
METRICS_TOPIC = os.getenv("KAFKA_METRICS_TOPIC", "traffic.metrics")
CLICKHOUSE_URL = os.getenv("CLICKHOUSE_URL", "http://clickhouse:8123/")
CLICKHOUSE_DATABASE = os.getenv("CLICKHOUSE_DATABASE", "default")
CLICKHOUSE_TABLE = os.getenv("CLICKHOUSE_TABLE", "traffic_metrics")
CHECKPOINT_DIR = os.getenv("CHECKPOINT_DIR", "/opt/checkpoints/traffic_metrics")

# Bu iki değer değişirse producer.py içindeki FLUSH_WAIT_SECONDS da güncellenmeli
WINDOW_DURATION = "10 seconds"
WATERMARK_DELAY = "5 seconds"
TRIGGER_INTERVAL = "5 seconds"

FLUSH_INTERSECTION_ID = "_flush"
ISO_FORMAT = "yyyy-MM-dd'T'HH:mm:ss'Z'"
INSERT_ATTEMPTS = 5

RAW_SCHEMA = StructType([
    StructField("timestamp", StringType()),
    StructField("run_id", StringType()),
    StructField("scenario", IntegerType()),
    StructField("controller_type", StringType()),
    StructField("intersection_id", StringType()),
    StructField("sim_step", LongType()),
    StructField("sim_time", DoubleType()),
    StructField("active_phase", IntegerType()),
    StructField("phase_name", StringType()),
    StructField("queue_length", IntegerType()),
    StructField("waiting_time", DoubleType()),
    StructField("vehicle_count", IntegerType()),
    StructField("mean_speed", DoubleType()),
    StructField("occupancy", DoubleType()),
    StructField("co2_emission", DoubleType()),
    StructField("throughput", IntegerType()),
    StructField("arrived_total", IntegerType()),
])


def create_spark():
    spark = (
        SparkSession.builder
        .appName("edirne-traffic-processor")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "3")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def read_events(spark):
    raw = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_SERVERS)
        .option("subscribe", RAW_TOPIC)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")
        .load()
    )
    return (
        raw
        .select(F.from_json(F.col("value").cast("string"), RAW_SCHEMA).alias("event"))
        .select("event.*")
        .withColumn("event_time", F.to_timestamp("timestamp"))
        .where(F.col("event_time").isNotNull() & F.col("intersection_id").isNotNull())
    )


def phase_share(phase):
    """Pencere içinde verilen fazın aktif olduğu adımların oranı (0-1)."""
    return F.avg(F.when(F.col("active_phase") == phase, 1.0).otherwise(0.0))


def aggregate(events):
    return (
        events
        .withWatermark("event_time", WATERMARK_DELAY)
        .groupBy(
            F.window("event_time", WINDOW_DURATION),
            "run_id",
            "scenario",
            "controller_type",
            "intersection_id",
        )
        .agg(
            F.avg("queue_length").alias("avg_queue_length"),
            F.sum("waiting_time").alias("waiting_sum"),
            F.sum("vehicle_count").alias("vehicle_sum"),
            F.avg("mean_speed").alias("avg_speed"),
            F.avg("occupancy").alias("avg_occupancy"),
            F.sum("co2_emission").alias("total_co2"),
            F.sum("throughput").alias("total_throughput"),
            F.count(F.lit(1)).alias("record_count"),
            phase_share(0).alias("phase_ns_green"),
            phase_share(1).alias("phase_ns_yellow"),
            phase_share(2).alias("phase_we_green"),
            phase_share(3).alias("phase_we_yellow"),
        )
        .select(
            F.date_format(F.col("window.start"), ISO_FORMAT).alias("window_start"),
            F.date_format(F.col("window.end"), ISO_FORMAT).alias("window_end"),
            "run_id",
            "scenario",
            "controller_type",
            "intersection_id",
            "avg_queue_length",
            # Araç başına ortalama bekleme (sn)
            F.when(
                F.col("vehicle_sum") > 0,
                F.col("waiting_sum") / F.col("vehicle_sum"),
            ).otherwise(F.lit(0.0)).alias("avg_waiting_time"),
            "avg_speed",
            "avg_occupancy",
            "total_co2",
            "total_throughput",
            "record_count",
            "phase_ns_green",
            "phase_ns_yellow",
            "phase_we_green",
            "phase_we_yellow",
        )
    )


def insert_clickhouse(json_rows):
    body = "\n".join(sorted(json_rows)).encode("utf-8")
    params = {
        "database": CLICKHOUSE_DATABASE,
        "query": f"INSERT INTO {CLICKHOUSE_TABLE} FORMAT JSONEachRow",
        "date_time_input_format": "best_effort",
        "async_insert": "0",
        # Aynı batch yeniden denenirse ClickHouse ikinci kopyayı yok sayar
        "insert_deduplication_token": hashlib.sha256(body).hexdigest(),
    }

    last_error = None
    for attempt in range(1, INSERT_ATTEMPTS + 1):
        try:
            response = requests.post(CLICKHOUSE_URL, params=params, data=body, timeout=15)
            if response.status_code == 200:
                return
            last_error = f"HTTP {response.status_code}: {response.text[:500]}"
        except requests.RequestException as exc:
            last_error = repr(exc)
        print(f"[clickhouse] deneme {attempt}/{INSERT_ATTEMPTS} başarısız: {last_error}", flush=True)
        time.sleep(2 * attempt)

    # Hata fırlatılınca batch checkpoint'e işlenmez; yeniden başlayınca tekrar denenir
    raise RuntimeError(f"ClickHouse'a yazılamadı: {last_error}")


def write_batch(batch_df, batch_id):
    rows = (
        batch_df
        .where(F.col("intersection_id") != FLUSH_INTERSECTION_ID)
        .select(
            F.col("intersection_id").alias("key"),
            F.to_json(F.struct("*")).alias("value"),
        )
        .persist()
    )
    try:
        json_rows = [row["value"] for row in rows.collect()]
        if not json_rows:
            return

        insert_clickhouse(json_rows)

        (
            rows.write
            .format("kafka")
            .option("kafka.bootstrap.servers", KAFKA_SERVERS)
            .option("topic", METRICS_TOPIC)
            .save()
        )
        print(f"[batch {batch_id}] {len(json_rows)} özet satırı yazıldı", flush=True)
    finally:
        rows.unpersist()


def main():
    spark = create_spark()
    metrics = aggregate(read_events(spark))
    query = (
        metrics.writeStream
        .queryName("traffic_metrics")
        .outputMode("append")
        .foreachBatch(write_batch)
        .option("checkpointLocation", CHECKPOINT_DIR)
        .trigger(processingTime=TRIGGER_INTERVAL)
        .start()
    )
    print("Spark akışı başladı", flush=True)
    query.awaitTermination()


if __name__ == "__main__":
    main()
