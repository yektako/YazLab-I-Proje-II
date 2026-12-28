import traci
import json, time, math
from kafka import KafkaConsumer
from kafka.structs import TopicPartition

def safe_json_loads(raw_bytes: bytes | None):
    if raw_bytes is None:
        return None
    try:
        return json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        print(f"JSON hatası: {e}")
        return None

consumer = KafkaConsumer(
    "traffic.metrics",
    bootstrap_servers=["kafka:9092"],
    auto_offset_reset="latest",
    value_deserializer=safe_json_loads,
    enable_auto_commit=False,
    fetch_max_wait_ms=20,
    group_id=f"roundabout_consumer_{int(time.time())}"
)

consumer.subscribe(["traffic.metrics"])
while not consumer.assignment():
    consumer.poll(timeout_ms=200)

consumer.seek_to_end()

class roundabout:
    def __init__(self,key,tls_w,tls_e,tls_s,tls_n,tls_ss,tls_nn) -> None:
        self.key = key
        self.tls_w = tls_w
        self.tls_e = tls_e
        self.tls_s = tls_s
        self.tls_n = tls_n
        self.tls_ss = tls_ss
        self.tls_nn = tls_nn
        self.state = 1
        self.static_duration = 25
        self.yellow_duration = 5
        self.phase_elapsed = 0
        self.min_green_steps = 8
        self.max_green_steps = 35
        self.wait_gain_steps_per_s = 1.5
        self.last_wait = 0
        self.is_changing = False
        self.is_adaptive = False
        self.set_state(0)
        
    def set_phase(self, light_id, phase):
        traci.trafficlight.setPhase(light_id, phase)
        traci.trafficlight.setPhaseDuration(light_id, 1e9)

    def set_state(self,state):
        if state == 0:
            self.state = 0
            self.set_phase(self.tls_w,2) # 0: yeşil, 1: sarı, 2: kırmızı
            self.set_phase(self.tls_e,2)
            self.set_phase(self.tls_s,0)
            self.set_phase(self.tls_n,0)
            self.set_phase(self.tls_ss,0)
            self.set_phase(self.tls_nn,0)
        elif state == 1:
            self.state = 1
            self.set_phase(self.tls_w,2)
            self.set_phase(self.tls_e,2)
            self.set_phase(self.tls_s,1)
            self.set_phase(self.tls_n,1)
            self.set_phase(self.tls_ss,0)
            self.set_phase(self.tls_nn,0)
        elif state == 2:
            self.state = 2
            self.set_phase(self.tls_w,0)
            self.set_phase(self.tls_e,0)
            self.set_phase(self.tls_s,2)
            self.set_phase(self.tls_n,2)
            self.set_phase(self.tls_ss,0)
            self.set_phase(self.tls_nn,0)
        elif state == 3:
            self.state = 3
            self.set_phase(self.tls_w,1)
            self.set_phase(self.tls_e,1)
            self.set_phase(self.tls_s,2)
            self.set_phase(self.tls_n,2)
            self.set_phase(self.tls_ss,0)
            self.set_phase(self.tls_nn,0)

    def update_state(self):
        if not self.is_changing:
            self.state += 1
            if self.state > 3: self.state = 0
            self.set_state(self.state)
            self.is_changing = True

    def update_fixed(self,step):
        if step % self.static_duration == 0:
            self.update_state()
            
        elif step % self.static_duration == self.yellow_duration:
            self.update_state()

        elif self.is_changing:
            self.is_changing = False

    def update_adaptive(self,step,metric):
        if self.is_changing:
            self.is_changing = False
            return

        self.phase_elapsed += 1

        if self.state % 2 == 1:
            if self.phase_elapsed >= self.yellow_duration:
                self.phase_elapsed = 0
                self.current_green_target = self.min_green_steps
                self.update_state()
            return

        avg_wait_time = metric
        wait = max(0.0, float(avg_wait_time))
        if metric == 0:
            wait = self.last_wait
            self.last_wait /= 1.5
        else:
            self.last_wait = max(self.last_wait,metric)/1.1
        
        desired_green = int(
            round(self.min_green_steps + wait * self.wait_gain_steps_per_s)
        )
        desired_green = max(self.min_green_steps, min(self.max_green_steps, desired_green))

        if self.phase_elapsed >= self.min_green_steps:
            if self.phase_elapsed >= desired_green or self.phase_elapsed >= self.max_green_steps:
                self.phase_elapsed = 0
                self.update_state()

def update_all_roundabouts(step,roundabouts: dict[str,roundabout]):
    records = consumer.poll(timeout_ms=50)
    avg_waiting_time = 0
    for tp, msgs in records.items():
        for msg in msgs:
            data = msg.value
            try:
                avg_waiting_time = data["avg_waiting_time"]
            except KeyError:
                pass
        consumer.commit()

    for ra in roundabouts.values():
        ra.update_adaptive(step,avg_waiting_time)