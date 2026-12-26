import random, uuid, sys, os, subprocess
from ids import *

VTYPE_CAR = """
    <vType id="car" accel="3" decel="5" sigma="0.5" length="5" minGap="2.5" maxSpeed="40" color="0.8,0.8,0.1" guiShape="passenger" />"""
VTYPE_BUS = """
    <vType id="bus" accel="3" decel="5" sigma="0.5" length="7" minGap="2.5" maxSpeed="40" color="1,0.4,0.2" guiShape="bus" />"""

def vehicle_string(route_str: str) -> str:
    id = uuid.uuid4()
    vehicle_type = "car"
    if random.random() < 0.1:
        vehicle_type = "bus"
    route = route_str
    depart = random.randint(0,600)
    if random.random() > 0.8: depart += random.randint(0,400)

    return """    <vehicle id="%i" type="%s" route="%s" depart="%i" departLane="best"/>""" % (id, vehicle_type, route, depart)

def generate_trip_file():
    with open("data/trips.rou.xml", "w+") as file:
        print("""<routes>%s%s""" % (VTYPE_CAR,VTYPE_BUS), file=file)
        for i, route in enumerate(routes):
            vehicle_type = "car"
            if i == 0: vehicle_type = "bus"
            print("""    <trip id="%s" type="%s" from="%s" to="%s" depart="0" departLane="best" departSpeed="max" />""" % (route.id, vehicle_type, route.edges[0], route.edges[1]), file=file)

        print("</routes>", file=file)

# Birinci Senaryo: rastgele rotalar
def generate_scenario_1(num_vehicles):
    with open("data/scenario_1.unsorted.rou.xml", "w+") as scenario:
        print("<routes>", file=scenario)

        for i in range(num_vehicles):
            route = random.choice(routes)
            route_str = get_route_str(route)
            print(vehicle_string(route_str), file=scenario)

        print("</routes>", file=scenario)

# İkinci Senaryo: Yan yollardan ana yola yoğun katılım
def generate_scenario_2(num_vehicles):
    with open("data/scenario_2.unsorted.rou.xml", "w+") as scenario:
        print("<routes>", file=scenario)

        for i in range(num_vehicles):
            route_str = ""
            rand = random.random()
            if rand > 0.15:
                route = random.choice((
                    route_sw_e,route_sm_e,route_se_e,
                    route_nw_e,route_nm_e,route_ne_e
                ))
                route_str = get_route_str(route)
            elif rand > 0.05:
                route = random.choice((route_w_e,route_e_w))
                route_str = get_route_str(route)
            else:
                route = random.choice(routes)
                route_str = get_route_str(route)
            print(vehicle_string(route_str), file=scenario)

        print("</routes>", file=scenario)

# Üçüncü Senaryo: Kuzey/güney arası yoğun trafik
def generate_scenario_3(num_vehicles):
    with open("data/scenario_3.unsorted.rou.xml", "w+") as scenario:
        print("<routes>", file=scenario)

        for i in range(num_vehicles):
            route_str = ""
            rand = random.random()
            if rand > 0.15:
                route = random.choice((
                    route_sw_n,route_sm_n,route_se_n,
                    route_nw_s,route_nm_s,route_ne_s
                ))
                route_str = get_route_str(route)
            elif rand > 0.05:
                route = random.choice((route_w_e,route_e_w))
                route_str = get_route_str(route)
            else:
                route = random.choice(routes)
                route_str = get_route_str(route)
            print(vehicle_string(route_str), file=scenario)

        print("</routes>", file=scenario)

seed = 100
args = sys.argv[1:]
if len(args) == 2:
    if args[0] in ("-s","--seed"):
        seed = int(args[1])

print("Seed: " + str(seed))
random.seed(seed)
#generate_trip_file()
generate_scenario_1(2000)
generate_scenario_2(2000)
generate_scenario_3(2000)

sumo_path = os.getenv("SUMO_HOME")
if sumo_path:
    sort_path = os.path.join(sumo_path,"tools","route","sort_routes.py")
    print(sort_path)
    output_dirname = os.path.dirname(sys.argv[0])
    output_abspath = os.path.abspath(output_dirname)
    for i in range(1,4):
        input_path = os.path.join(output_abspath,"data","scenario_%i.unsorted.rou.xml" % i)
        output_path = os.path.join(output_abspath,"data","scenario_%i.rou.xml" % i)
        if os.path.exists(output_path): os.remove(output_path)
        subprocess.run([sys.executable, sort_path, "--big","-o",output_path,input_path])
        if os.path.exists(input_path): os.remove(input_path)
        print(output_path)
    print("Araçlar ayrılma süresine göre sıralandı")
else:
    print("SUMO araçları bulunamadı")