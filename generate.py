import random, uuid, sys
from ids import *

VTYPE_CAR = """
    <vType id="car" accel="3" decel="5" sigma="0.5" length="5" minGap="2.5" maxSpeed="40" guiShape="passenger" />"""
VTYPE_BUS = """
    <vType id="bus" accel="3" decel="5" sigma="0.5" length="7" minGap="2.5" maxSpeed="40" guiShape="bus" />"""

def vehicle_string() -> str:
    id = uuid.uuid4()
    vehicle_type = "car"
    if random.random() < 0.1:
        vehicle_type = "bus"
    route = "r"+str( random.randint(0,len(routes)-1) )

    return """    <vehicle id="%i" type="%s" route="%s" depart="0" departLane="best"/>""" % (id, vehicle_type, route)

def generate_trip_file():
    with open("data/trips.rou.xml", "w+") as file:
        print("""<routes>%s""" % VTYPE_CAR, file=file)
        for route in routes:
            print("""    <trip id="%s" type="car" from="%s" to="%s" depart="0" departLane="best" departSpeed="max" />""" % (route.id, route.edges[0], route.edges[1]), file=file)

        print("</routes>", file=file)

def generate_scenario_1(num_vehicles):
    with open("data/scenario_1.rou.xml", "w+") as scenario:
        print("""<routes>%s""" % VTYPE_BUS, file=scenario)

        for i in range(num_vehicles):
            print(vehicle_string(), file=scenario)

        print("</routes>", file=scenario)

seed = 100
args = sys.argv[1:]
if len(args) == 2:
    if args[0] in ("-s","--seed"):
        seed = int(args[1])

print("Seed: " + str(seed))
random.seed(seed)
#generate_trip_file()
generate_scenario_1(1000)