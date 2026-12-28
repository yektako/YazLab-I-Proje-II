# producer.py
"""Kavşak ölçümlerini TraCI ile toplayıp Kafka'ya gönderir.

Kafka kapalıysa veya erişilemezse mesajlar atlanır, simülasyon devam eder.
"""
import json
import logging
import os
import time
from datetime import datetime, timezone

import traci

from ids import (
    edge_w_w, edge_w_e, edge_e_w, edge_e_e,
    edge_sw_n, edge_sw_s, edge_nw_n, edge_nw_s,
    edge_sm_n, edge_sm_s, edge_nm_n, edge_nm_s,
    edge_se_n, edge_se_s, edge_ne_n, edge_ne_s,
)

INTERSECTION_EDGES = {
    # roundabout_1
    "K1": (edge_w_w, edge_w_e, edge_sw_n, edge_sw_s, edge_nw_n, edge_nw_s),
    # roundabout_2
    "K2": (edge_sm_n, edge_sm_s, edge_nm_n, edge_nm_s),
    # roundabout_3
    "K3": (edge_e_w, edge_e_e, edge_se_n, edge_se_s, edge_ne_n, edge_ne_s),
}

# controller.py içindeki roundabout.state değerlerinin karşılıkları
PHASE_NAMES = {
    0: "NS_GREEN",
    1: "NS_YELLOW",
    2: "WE_GREEN",
    3: "WE_YELLOW",
}

RAW_TOPIC = "traffic.raw"
CONNECT_ATTEMPTS = 5
CONNECT_WAIT_SECONDS = 2
RECONNECT_COOLDOWN_SECONDS = 30

# Spark bir pencereyi ancak daha yeni bir olay görünce kapatır. Simülasyon
# bitince bu süre kadar beklenip bir işaret mesajı gönderilir; böylece son
# pencereler de yazılır. Değer, spark_processor.py içindeki pencere (10 sn) ile
# watermark (5 sn) toplamından büyük olmalıdır.
FLUSH_WAIT_SECONDS = 10
FLUSH_INTERSECTION_ID = "_flush"

logging.getLogger("kafka").setLevel(logging.ERROR)


def env_bool(name, default: bool):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_float(name, default: float):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError:
        print(f"[telemetri] {name}={value!r} sayı değil, {default} kullanılıyor")
        return default

def env_int(name, default: int):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError:
        print(f"[telemetri] {name}={value!r} sayı değil, {default} kullanılıyor")
        return default


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class KafkaSender:
    """Kafka hatalarını simülasyona yansıtmayan ince bir gönderici."""

    def __init__(self, servers, topic):
        self.servers = [s.strip() for s in servers.split(",") if s.strip()]
        self.topic = topic
        self.producer = None
        self.next_retry = 0.0
        self.sent = 0
        self.dropped = 0

    def connect(self):
        for attempt in range(1, CONNECT_ATTEMPTS + 1):
            if self._try_connect():
                return True
            if attempt < CONNECT_ATTEMPTS:
                time.sleep(CONNECT_WAIT_SECONDS)
        print("[telemetri] Kafka yok, simülasyon Kafka olmadan devam ediyor")
        return False

    def send(self, key, message):
        if self.producer is None:
            if time.monotonic() < self.next_retry or not self._try_connect():
                self.dropped += 1
                return
        
        try:
            if self.producer is None: return
            future = self.producer.send(
                self.topic,
                key=key.encode("utf-8"),
                value=json.dumps(message, ensure_ascii=False).encode("utf-8"),
            )
            future.add_errback(self._on_delivery_error)
            self.sent += 1
        except Exception as exc:
            self.dropped += 1
            print(f"[telemetri] Kafka gönderimi başarısız: {exc!r}")
            self._disconnect()

    def close(self):
        if self.producer is not None:
            try:
                self.producer.flush(timeout=10)
            except Exception as exc:
                print(f"[telemetri] Kafka flush tamamlanamadı: {exc!r}")
            self._disconnect()
        print(f"[telemetri] Gönderilen: {self.sent}, kaybedilen: {self.dropped}")

    def _try_connect(self):
        try:
            from kafka import KafkaProducer

            self.producer = KafkaProducer(
                bootstrap_servers=self.servers,
                acks="all",
                linger_ms=50,
                max_block_ms=1000,
            )
            print(f"[telemetri] Kafka bağlantısı kuruldu: {self.servers}")
            return True
        except Exception as exc:
            self.producer = None
            self.next_retry = time.monotonic() + RECONNECT_COOLDOWN_SECONDS
            print(f"[telemetri] Kafka'ya bağlanılamadı: {exc!r}")
            return False

    def _disconnect(self):
        producer, self.producer = self.producer, None
        self.next_retry = time.monotonic() + RECONNECT_COOLDOWN_SECONDS
        if producer is not None:
            try:
                producer.close(timeout=2)
            except Exception:
                pass

    def _on_delivery_error(self, exc):
        self.sent -= 1
        self.dropped += 1
        if self.dropped == 1:
            print(f"[telemetri] Mesaj Kafka'ya teslim edilemedi: {exc!r}")


class TrafficProducer:
    """traci.start() çağrısından sonra oluşturulmalıdır."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.run_id = os.getenv("RUN_ID") or datetime.now().strftime("local_%Y%m%d_%H%M%S")
        self.controller_type = os.getenv("CONTROLLER_TYPE") or "fixed"
        self.enabled = env_bool("ENABLE_KAFKA", False)
        self.sender = None
        self.edges = {}
        self.edge_owner = {}
        self.destinations = {}
        self.step_length = 1.0

        if not self.enabled:
            print("[telemetri] ENABLE_KAFKA kapalı, veri gönderilmeyecek")
            return

        self._load_edges()
        self.step_length = traci.simulation.getDeltaT()
        self.sender = KafkaSender(
            os.getenv("KAFKA_BOOTSTRAP_SERVERS") or "kafka:9092",
            RAW_TOPIC,
        )
        self.sender.connect()

    def publish_step(self, step, roundabouts):
        """Her kavşak için bir JSON mesajı gönderir."""
        if not self.enabled or self.sender is None:
            return

        arrivals, arrived_total = self._count_arrivals()
        timestamp = utc_now_iso()
        sim_time = traci.simulation.getTime()

        for intersection_id, controller in roundabouts.items():
            message = {
                "timestamp": timestamp,
                "run_id": self.run_id,
                "scenario": self.scenario,
                "controller_type": self.controller_type,
                "intersection_id": intersection_id,
                "sim_step": step,
                "sim_time": sim_time,
                "active_phase": controller.state,
                "phase_name": PHASE_NAMES.get(controller.state, "UNKNOWN"),
                "throughput": arrivals[intersection_id],
                "arrived_total": arrived_total,
            }
            message.update(self._read_edges(self.edges[intersection_id]))
            self.sender.send(intersection_id, message)

    def finish(self):
        """Simülasyon normal bittiğinde son Spark pencerelerini kapattırır."""
        if not self.enabled or self.sender is None:
            return
        print(f"[telemetri] Son pencereler için {FLUSH_WAIT_SECONDS} sn bekleniyor")
        time.sleep(FLUSH_WAIT_SECONDS)
        self.sender.send(FLUSH_INTERSECTION_ID, {
            "timestamp": utc_now_iso(),
            "run_id": self.run_id,
            "scenario": self.scenario,
            "controller_type": self.controller_type,
            "intersection_id": FLUSH_INTERSECTION_ID,
        })

    def close(self):
        if self.sender is not None:
            self.sender.close()

    def _load_edges(self):
        known_edges = set(traci.edge.getIDList())
        for intersection_id, edges in INTERSECTION_EDGES.items():
            missing = [edge for edge in edges if edge not in known_edges]
            if missing:
                print(f"[telemetri] {intersection_id}: ağda bulunmayan kenarlar atlandı: {missing}")
            self.edges[intersection_id] = [edge for edge in edges if edge in known_edges]
            for edge in self.edges[intersection_id]:
                self.edge_owner[edge] = intersection_id

    def _count_arrivals(self):
        """Varışları, aracın rotasının bittiği kenarın kavşağına yazar.

        getArrivedNumber() tüm ağ için tek sayı döndürür; kavşak bazına
        inebilmek için her aracın hedef kenarı kalkışta saklanır.
        """
        for vehicle_id in traci.simulation.getDepartedIDList():
            try:
                vehicle_route = traci.vehicle.getRoute(vehicle_id)
            except traci.TraCIException:
                continue
            if vehicle_route:
                self.destinations[vehicle_id] = vehicle_route[-1]

        counts = dict.fromkeys(INTERSECTION_EDGES, 0)
        for vehicle_id in traci.simulation.getArrivedIDList():
            destination = self.destinations.pop(vehicle_id, None)
            owner = self.edge_owner.get(destination)
            if owner is not None:
                counts[owner] += 1

        return counts, traci.simulation.getArrivedNumber()

    def _read_edges(self, edges):
        queue_length = 0
        waiting_time = 0.0
        vehicle_count = 0
        weighted_speed = 0.0
        occupancy_sum = 0.0
        co2_emission = 0.0

        for edge in edges:
            count = traci.edge.getLastStepVehicleNumber(edge)
            vehicle_count += count
            queue_length += traci.edge.getLastStepHaltingNumber(edge)
            waiting_time += traci.edge.getWaitingTime(edge)
            occupancy_sum += traci.edge.getLastStepOccupancy(edge)
            # mg/s değerini adım uzunluğuyla çarparak bu adımın mg değerini bul
            co2_emission += traci.edge.getCO2Emission(edge) * self.step_length
            # Boş kenar hız sınırını döndürdüğü için ortalamaya katılmaz
            if count > 0:
                weighted_speed += traci.edge.getLastStepMeanSpeed(edge) * count

        return {
            "queue_length": queue_length,                                             # duran araç
            "waiting_time": round(waiting_time, 3),                                   # toplam sn
            "vehicle_count": vehicle_count,
            "mean_speed": round(weighted_speed / vehicle_count, 3) if vehicle_count else None,  # m/s
            "occupancy": round(occupancy_sum / len(edges), 5) if edges else 0.0,      # 0-1
            "co2_emission": round(co2_emission, 3),                                   # mg
        }
