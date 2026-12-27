# main.py
import sys, time, uuid, random, argparse
import traci
from sumolib import checkBinary
from ids import *
from controller import *
from producer import TrafficProducer, env_float

def add_route(route: route):
    route_id = get_route_str(route)
    traci.route.add(route_id, route.edges)

def add_all_routes():
    for route in routes:
        add_route(route)

def add_vehicle(route: route):
    route_id = get_route_str(route)
    traci.vehicle.add(
        vehID = uuid.uuid4(),
        routeID = route_id,
        typeID = "DEFAULT_VEHTYPE",
        depart = "now",
        departLane = "best",
        departSpeed = "max",
    )

def add_vehicle_random():
    route = random.choice(routes)
    add_vehicle(route)

parser = argparse.ArgumentParser()
parser.add_argument("-s","--scenario", type=int, help="Çalıştırılacak senaryo")
parser.add_argument("-g","--gui", action="store_true", help="Grafiksel uygulamada aç")
args = parser.parse_args()

if args.gui:
    sumoBinary = checkBinary('sumo-gui')
else:
    sumoBinary = checkBinary('sumo')

start_route_files = "data/edirne.rou.xml"
is_scenario = False
if args.scenario is not None:
    is_scenario = True
    match args.scenario:
        case 1:
            start_route_files += ",data/scenario_1.rou.xml"
            print("Birinci senaryo: Rastgele trafik")
        case 2:
            start_route_files += ",data/scenario_2.rou.xml"
            print("İkinci senaryo: Yan yollardan ana yola yoğun katılım")
        case 3:
            start_route_files += ",data/scenario_3.rou.xml"
            print("Üçüncü senaryo: Kuzey/güney arası yoğun trafik")

print("Simülasyon başlatılıyor")

traci.start([sumoBinary, "-c", "data/edirne.sumocfg", "--route-files", start_route_files])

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

roundabouts = {
    "K1": roundabout_1,
    "K2": roundabout_2,
    "K3": roundabout_3,
}

# Senaryo verilmediyse 0 (rastgele araç üretimi) olarak kaydedilir
telemetry = TrafficProducer(scenario = args.scenario or 0)
step_delay = env_float("STEP_DELAY", 0.0)

step = 0
end_time = 1000
min_vehicles = 300
try:
    while traci.simulation.getMinExpectedNumber() > 0 and traci.simulation.getTime() < end_time:
        traci.simulationStep()
        if not is_scenario:
            if traci.simulation.getMinExpectedNumber() < min_vehicles:
                add_vehicle_random()

        # Kontrolcü güncellenmeden ölçülür: kaydedilen faz, az önce
        # simüle edilen adımda geçerli olan fazdır.
        telemetry.publish_step(step, roundabouts)

        roundabout_1.update(step)
        roundabout_2.update(step)
        roundabout_3.update(step)

        step += 1

        if step_delay > 0:
            time.sleep(step_delay)

    print("Simülasyon tamamlandı")
    traci.close()
    telemetry.finish()
finally:
    telemetry.close()
