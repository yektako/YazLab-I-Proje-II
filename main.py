# main.py
import os, sys, time, uuid, random, argparse
import traci
from sumolib import checkBinary
from ids import *
from controller import *
from producer import TrafficProducer, env_float, env_bool, env_int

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

args_gui = env_bool("GUI",False)
args_scenario = env_int("SCENARIO",1)
args_adaptive = env_bool("ADAPTIVE",False)
args_end_time = env_int("END_TIME",600)

if args_gui:
    sumoBinary = checkBinary('sumo-gui')
else:
    sumoBinary = checkBinary('sumo')

start_route_files = "data/edirne.rou.xml"
is_scenario = False
if args_scenario is not None:
    is_scenario = True
    match args_scenario:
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

traci.start([sumoBinary, "-c", "data/edirne.sumocfg", "--no-step-log", "true", "--route-files", start_route_files])

roundabout_1 = roundabout(
    key = "K1",
    tls_w = tls_1_w,
    tls_e = tls_1_e,
    tls_s = tls_1_s,
    tls_n = tls_1_n,
    tls_ss = tls_1_ss,
    tls_nn = tls_1_nn
)
roundabout_2 = roundabout(
    key = "K2",
    tls_w = tls_2_w,
    tls_e = tls_2_e,
    tls_s = tls_2_s,
    tls_n = tls_2_n,
    tls_ss = tls_2_ss,
    tls_nn = tls_2_nn
)
roundabout_3 = roundabout(
    key = "K3",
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
telemetry = TrafficProducer(scenario = args_scenario or 0)
step_delay = env_float("STEP_DELAY", 0.0)

if args_adaptive:
    if telemetry.enabled:
        for ra in roundabouts.values():
            ra.is_adaptive = True
        print("Adaptif kontrol açık")
    else:
        print("Telemetri kapalı, adaptif kontrol yapılamıyor")
else:
    print("Adaptif kontrol kapalı")

step = 0
step_printed = True
end_time = args_end_time
min_vehicles = 300
total_arrived = 0
try:
    while traci.simulation.getMinExpectedNumber() > 0 and traci.simulation.getTime() < end_time:
        traci.simulationStep()
        if not is_scenario:
            if traci.simulation.getMinExpectedNumber() < min_vehicles:
                add_vehicle_random()

        # Kontrolcü güncellenmeden ölçülür: kaydedilen faz, az önce
        # simüle edilen adımda geçerli olan fazdır.
        telemetry.publish_step(step, roundabouts)

        if args_adaptive:
            update_all_roundabouts(step,roundabouts)
        else:
            roundabout_1.update_fixed(step)
            roundabout_2.update_fixed(step)
            roundabout_3.update_fixed(step)

        total_arrived += traci.simulation.getArrivedNumber()
        step += 1

        if step % 50 == 0 and not step_printed:
            step_printed = True
            print("Simülasyon çalışıyor: %i. adım" % (step))
        elif step_printed:
            step_printed = False

        if step_delay > 0:
            time.sleep(step_delay)

    print("%i. adımda simülasyon tamamlandı" % (step))
    traci.close()
    telemetry.finish()
finally:
    telemetry.close()
