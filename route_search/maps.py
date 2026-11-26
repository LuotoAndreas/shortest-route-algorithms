"""Tutkimuksessa käytettävät kymmenen synteettistä tiekarttaa."""

from copy import deepcopy


ROWS = 60
COLS = 60


def horizontal(roads, row, first, last, width=1):
    for offset in range(width):
        if 0 <= row + offset < ROWS:
            roads.update((row + offset, col) for col in range(max(0, first), min(COLS - 1, last) + 1))


def vertical(roads, col, first, last, width=1):
    for offset in range(width):
        if 0 <= col + offset < COLS:
            roads.update((row, col + offset) for row in range(max(0, first), min(ROWS - 1, last) + 1))


def ring(roads, top, left, bottom, right, width=1):
    for offset in range(width):
        horizontal(roads, top + offset, left, right)
        horizontal(roads, bottom - offset, left, right)
        vertical(roads, left + offset, top, bottom)
        vertical(roads, right - offset, top, bottom)


def make_map(name, display_name, category, roads, start, goal):
    roads = set(roads)
    if start not in roads or goal not in roads:
        raise ValueError(f"Kartan {name} lähtö tai maali ei ole tiellä.")
    all_cells = {(row, col) for row in range(ROWS) for col in range(COLS)}
    return {
        "name": name,
        "display_name": display_name,
        "category": category,
        "rows": ROWS,
        "cols": COLS,
        "roads": roads,
        "obstacles": all_cells - roads,
        "start": start,
        "goal": goal,
    }


def grid_city():
    roads = set()
    for row in range(4, 57, 8):
        horizontal(roads, row, 2, 57)
    for col in range(4, 57, 8):
        vertical(roads, col, 2, 57)
    return make_map("grid_city", "Ruutukaavakaupunki", "säännöllinen ruutukaava", roads, (4, 4), (52, 52))


def ring_road_city():
    roads = set()
    ring(roads, 6, 6, 53, 53)
    for row in [14, 22, 30, 38, 46]:
        horizontal(roads, row, 6, 53)
    for col in [14, 22, 30, 38, 46]:
        vertical(roads, col, 6, 53)
    horizontal(roads, 30, 0, 59)
    vertical(roads, 30, 0, 59)
    return make_map("ring_road_city", "Ruutukaava ja kehätie", "kehätie ja keskusta", roads, (30, 6), (30, 53))


def dense_downtown():
    roads = set()
    for row in range(3, 58, 6):
        horizontal(roads, row, 2, 57)
    for col in range(3, 58, 6):
        vertical(roads, col, 2, 57)
    horizontal(roads, 27, 0, 59, 2)
    vertical(roads, 33, 0, 59, 2)
    return make_map("dense_downtown", "Tiheä keskusta", "tiheä katuverkko", roads, (3, 3), (57, 57))


def sparse_suburb():
    roads = set()
    for row in [8, 24, 42, 54]:
        horizontal(roads, row, 4, 55)
    for col in [5, 18, 35, 52]:
        vertical(roads, col, 4, 55)
    horizontal(roads, 14, 18, 30)
    horizontal(roads, 18, 35, 48)
    horizontal(roads, 32, 5, 15)
    horizontal(roads, 48, 35, 55)
    vertical(roads, 28, 8, 18)
    vertical(roads, 45, 24, 34)
    return make_map("sparse_suburb", "Harva esikaupunki", "harva katuverkko", roads, (8, 5), (54, 52))


def bottleneck_city():
    roads = set()
    for row in [6, 14, 22, 30, 38, 46, 54]:
        horizontal(roads, row, 3, 24)
        horizontal(roads, row, 35, 56)
    for col in [4, 12, 20]:
        vertical(roads, col, 4, 55)
    for col in [36, 44, 52]:
        vertical(roads, col, 4, 55)
    horizontal(roads, 22, 20, 44)
    horizontal(roads, 38, 20, 44)
    return make_map("bottleneck_city", "Pullonkaulakaupunki", "pullonkaulat", roads, (6, 4), (54, 52))


def bridge_city():
    roads = set()
    for row in [8, 18, 28, 38, 48]:
        horizontal(roads, row, 3, 20)
        horizontal(roads, row, 39, 56)
    for col in [5, 13, 20]:
        vertical(roads, col, 5, 51)
    for col in [39, 47, 55]:
        vertical(roads, col, 5, 51)
    horizontal(roads, 28, 20, 39)
    horizontal(roads, 48, 20, 39)
    return make_map("bridge_city", "Silta ja varayhteys", "kapea yhteys", roads, (8, 5), (38, 55))


def cul_de_sac_suburb():
    roads = set()
    vertical(roads, 30, 4, 56)
    for row in [8, 30, 52]:
        horizontal(roads, row, 6, 54)
    for row in [14, 20, 26, 36, 42, 48]:
        horizontal(roads, row, 30, 50)
    for row in [18, 24, 40, 46]:
        horizontal(roads, row, 10, 30)
    for col in [12, 18, 24, 42, 48]:
        vertical(roads, col, 8, 14)
        vertical(roads, col, 52, 56)
    # Tämä kokoojakatu mahdollistaa viisi peräkkäistä reitin säilyttävää tiesulkua.
    vertical(roads, 42, 14, 52)
    return make_map("cul_de_sac_suburb", "T-risteykset ja umpikadut", "asuinalue", roads, (8, 6), (52, 54))


def roundabout_city():
    roads = set()
    ring(roads, 25, 25, 35, 35)
    vertical(roads, 30, 0, 25)
    vertical(roads, 30, 35, 59)
    horizontal(roads, 30, 0, 25)
    horizontal(roads, 30, 35, 59)
    for row in [8, 18, 42, 52]:
        horizontal(roads, row, 6, 54)
    for col in [8, 18, 42, 52]:
        vertical(roads, col, 6, 54)
    horizontal(roads, 18, 18, 30)
    horizontal(roads, 42, 30, 42)
    vertical(roads, 18, 18, 30)
    vertical(roads, 42, 30, 42)
    return make_map("roundabout_city", "Liikenneympyräkaupunki", "liikenneympyrä", roads, (8, 8), (52, 52))


def mixed_city():
    roads = set()
    for row in [6, 14, 22, 30, 38, 46, 54]:
        horizontal(roads, row, 3, 30)
    for col in [4, 12, 20, 28]:
        vertical(roads, col, 4, 55)
    vertical(roads, 38, 6, 54)
    vertical(roads, 50, 6, 54)
    horizontal(roads, 10, 38, 56)
    horizontal(roads, 24, 30, 56)
    horizontal(roads, 36, 38, 56)
    horizontal(roads, 50, 30, 56)
    horizontal(roads, 30, 28, 38)
    vertical(roads, 38, 24, 30)
    horizontal(roads, 24, 38, 50)
    return make_map("mixed_city", "Sekaverkko", "sekoitettu katuverkko", roads, (6, 4), (50, 56))


def multi_district_city():
    roads = set()
    for row in [6, 14, 22]:
        horizontal(roads, row, 4, 24)
    for col in [5, 14, 23]:
        vertical(roads, col, 5, 23)
    for row in [36, 44, 52]:
        horizontal(roads, row, 4, 24)
    for col in [5, 14, 23]:
        vertical(roads, col, 35, 53)
    for row in [18, 30, 42]:
        horizontal(roads, row, 36, 56)
    for col in [37, 46, 55]:
        vertical(roads, col, 16, 44)
    vertical(roads, 14, 22, 36)
    horizontal(roads, 30, 14, 46)
    vertical(roads, 46, 18, 42)
    return make_map("multi_district_city", "Monikeskuksinen kaupunki", "useita kaupunginosia", roads, (6, 5), (42, 55))


BUILDERS = (
    grid_city,
    ring_road_city,
    dense_downtown,
    sparse_suburb,
    bottleneck_city,
    bridge_city,
    cul_de_sac_suburb,
    roundabout_city,
    mixed_city,
    multi_district_city,
)


def get_maps():
    return [deepcopy(builder()) for builder in BUILDERS]


# Käyttöliittymän pienet karttasovittimet. Tutkimus käyttää suoraan get_maps()-funktiota.
def get_city_map(name):
    return next(city_map for city_map in get_maps() if city_map["name"] == name)


def get_city_map_by_index(index):
    maps = get_maps()
    return maps[index % len(maps)]


def get_city_map_count():
    return len(BUILDERS)


