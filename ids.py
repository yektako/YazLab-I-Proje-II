from dataclasses import dataclass

@dataclass
class route:
    id: str
    edges: tuple

def get_route_str(route: route) -> str:
    return "r" + str( routes.index(route) )

tls_1_e = 5164299063
tls_1_w = 5164299062
tls_1_n = 5164299064
tls_1_nn = 1813039306
tls_1_s = 5164299061
tls_1_ss = 10922362360

tls_2_e = 1813039269
tls_2_w = 14395790837
tls_2_n = 2241131676
tls_2_nn = 5696743886
tls_2_s = 5156319806
tls_2_ss = 7792416004

tls_3_e = 10922317200
tls_3_w = 10922374626
tls_3_n = 10922317195
tls_3_nn = 10922362402
tls_3_s = 2241019740
tls_3_ss = 10922374607


edge_w_w = "598560437#3" # batıdan başlayıp batıya giden
edge_w_e = "1370923770#0"
edge_e_w = "1488813705#1" # doğudan başlayıp batıya giden
edge_e_e = "1488814252#0"

edge_sw_n = "214601043"
edge_sw_s = "-214601043"
edge_nw_n = "1487714423#0" # kuzeybatıdan başlayıp kuzeye giden
edge_nw_s = "-1487714423#0"

edge_sm_n = "-214606789#4"
edge_sm_s = "214606789#4"
edge_nm_n = "260775766"
edge_nm_s = "1487712089"

edge_se_n = "214601077"
edge_se_s = "1488508476"
edge_ne_n = "1487709028"
edge_ne_s = "-1487709028"

edges = [
    edge_w_w,edge_w_e,edge_e_w,edge_e_e,
    edge_sw_n,edge_sw_s,edge_nw_n,edge_nw_s,
    edge_sm_n,edge_sm_s,edge_nm_n,edge_nm_s,
    edge_se_n,edge_se_s,edge_ne_n,edge_ne_s
]

# Batıdan doğuya
route_w_e = route( "w_e", (edge_w_e, edge_e_e) )

# Doğudan batıya
route_e_w = route( "e_w", (edge_e_w, edge_w_w) )

# Güneyden kuzeye
route_sw_n = route( "sw_n", (edge_sw_n, edge_nw_n) )
route_sm_n = route( "sm_n", (edge_sm_n, edge_nm_n) )
route_se_n = route( "se_n", (edge_se_n, edge_ne_n) )

# Kuzeyden güneye
route_nw_s = route( "nw_s", (edge_nw_s, edge_sw_s) )
route_nm_s = route( "nm_s", (edge_nm_s, edge_sm_s) )
route_ne_s = route( "ne_s", (edge_ne_s, edge_se_s) )

# Güneyden batıya
route_sw_w = route( "sw_w", (edge_sw_n, edge_w_w) )
route_sm_w = route( "sm_w", (edge_sm_n, edge_w_w) )
route_se_w = route( "se_w", (edge_se_n, edge_w_w) )

# Kuzeyden batıya
route_nw_w = route( "nw_w", (edge_nw_s, edge_w_w) )
route_nm_w = route( "nm_w", (edge_nm_s, edge_w_w) )
route_ne_w = route( "ne_w", (edge_ne_s, edge_w_w) )

# Güneyden doğuya
route_sw_e = route( "sw_e", (edge_sw_n, edge_e_e) )
route_sm_e = route( "sm_e", (edge_sm_n, edge_e_e) )
route_se_e = route( "se_e", (edge_se_n, edge_e_e) )

# Kuzeyden doğuya
route_nw_e = route( "nw_e", (edge_nw_s, edge_e_e) )
route_nm_e = route( "nm_e", (edge_nm_s, edge_e_e) )
route_ne_e = route( "ne_e", (edge_ne_s, edge_e_e) )

routes = [
    route_w_e,route_e_w,
    route_sw_n,route_sm_n,route_se_n,
    route_nw_s,route_nm_s,route_ne_s,
    route_sw_w,route_sm_w,route_se_w,
    route_nw_w,route_nm_w,route_ne_w,
    route_sw_e,route_sm_e,route_se_e,
    route_nw_e,route_nm_e,route_ne_e
]