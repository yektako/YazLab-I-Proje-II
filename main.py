import sys, time, uuid, random
import traci
from sumolib import checkBinary
from ids import *

class roundabout:
    def __init__(self,tls_w,tls_e,tls_s,tls_n,tls_ss,tls_nn) -> None:
        self.tls_w = tls_w
        self.tls_e = tls_e
        self.tls_s = tls_s
        self.tls_n = tls_n
        self.tls_ss = tls_ss
        self.tls_nn = tls_nn
        self.state = 1
        self.static_duration = 25
        self.yellow_duration = 5
        self.is_changing = False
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

    def update(self,step):
        if step % self.static_duration == 0:
            self.update_state()
            
        elif step % self.static_duration == self.yellow_duration:
            self.update_state()

        elif self.is_changing:
            self.is_changing = False
        

def add_route(route: route):
    traci.route.add(route.id, route.edges)

def add_all_routes():
    for route in routes:
        add_route(route)

def add_vehicle(route: route):
    traci.vehicle.add(
        vehID = uuid.uuid4(),
        routeID = route.id,
        typeID = "DEFAULT_VEHTYPE",
        depart = "now",
        departLane = "best",
        departSpeed = "max",
    )

def add_vehicle_random():
    route = random.choice(routes)
    add_vehicle(route)


sumoBinary = checkBinary('sumo-gui')
#traci.start([sumoBinary, "-c", "edirne.sumocfg", "--tripinfo-output", "tripinfo.xml"])
traci.start([sumoBinary, "-c", "edirne.sumocfg"])

print("Simülasyon başladı")

add_all_routes()
add_vehicle(route_w_e)

roundabout_1 = roundabout(
    tls_w = tls_1_w,
    tls_e = tls_1_e,
    tls_s = tls_1_s,
    tls_n = tls_1_n,
    tls_ss = tls_1_ss,
    tls_nn = tls_1_nn
)
roundabout_2 = roundabout(
    tls_w = tls_2_w,
    tls_e = tls_2_e,
    tls_s = tls_2_s,
    tls_n = tls_2_n,
    tls_ss = tls_2_ss,
    tls_nn = tls_2_nn
)
roundabout_3 = roundabout(
    tls_w = tls_3_w,
    tls_e = tls_3_e,
    tls_s = tls_3_s,
    tls_n = tls_3_n,
    tls_ss = tls_3_ss,
    tls_nn = tls_3_nn
)

step = 0
step_timestamp = time.time()
while traci.simulation.getMinExpectedNumber() > 0:
    if traci.simulation.getMinExpectedNumber() < 300:
        add_vehicle_random()

    if time.time() - step_timestamp > 0.1:
        traci.simulationStep()
        step_timestamp = time.time()
        step += 1

    roundabout_1.update(step)
    roundabout_2.update(step)
    roundabout_3.update(step)

print("Kapatılıyor")
traci.close()