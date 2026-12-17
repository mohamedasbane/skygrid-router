*Built as part of the 1337 / 42 curriculum by masbane.*

# SkyGrid Router

> Multi-agent drone fleet pathfinding engine using time-expanded Dijkstra and space-time reservation tables to route swarms across capacity-limited, priority, and restricted airspace.

Given a weighted graph of airspace hubs, zone types (`normal`, `priority`, `restricted`, `blocked`), hub occupancy limits (`max_drones`), and link bandwidth limits (`max_link_capacity`), **SkyGrid Router** plans conflict-free space-time trajectories for an entire fleet of drones from `start_hub` to `end_hub` in as few turns as possible.

---

## How It Works

```text
Map File (.txt)
   │
   ▼
MapParser ──▶ validates syntax, coordinates, metadata & deferred links
   │
   ▼
Graph ──────▶ undirected airspace network with blocked-zone filtering
   │
   ▼
Pathfinder + ReservationTable
   │          • Time-expanded Dijkstra search over (zone, turn) states
   │          • Enforces zone capacities & bidirectional link capacities
   │          • Handles 2-turn transit into restricted zones
   │          • Breaks arrival-turn ties in favor of priority corridors
   │          • Supports wait actions when bottlenecks saturate
   ▼
TerminalVisualizer
              • 2D ANSI coordinate overview + zone roster + in-transit tracking
              • Animated turn-by-turn playback (--animate) or raw spec output (--raw)
```

---

## Quick Start

No external runtime dependencies are required (Python 3.10+ standard library only).

```bash
# Run with default showcase map (priority, restricted & blocked zones)
make run

# Run animated turn-by-turn playback in your terminal
make demo

# Run with a specific map
make run MAP=maps/04_complex_network.txt

# Raw evaluator-compatible output (movement commands only)
python3 -m src maps/01_simple.txt --raw

# Run automated unit tests & static checks
make test
make lint
```

### Included Sample Maps

| Map | Scenario |
| --- | -------- |
| `maps/01_simple.txt` | 3-drone diamond network with balanced corridors |
| `maps/02_priority_vs_restricted.txt` | 4 drones navigating `priority`, 2-turn `restricted`, and `blocked` airspace |
| `maps/03_bottleneck_capacity.txt` | 5 drones through a single-capacity bridge testing wait & link reservations |
| `maps/04_complex_network.txt` | 8-drone multi-corridor stress network with mixed zone types and capacities |

---

## Map File Format

```ini
nb_drones: 4

start_hub: base 0 1 [color=green]
hub: fast_lane 1 0 [zone=priority color=cyan max_drones=1]
hub: heavy_zone 1 1 [zone=restricted color=yellow max_drones=2]
hub: no_fly 1 2 [zone=blocked color=red max_drones=1]
end_hub: depot 3 1 [color=magenta]

connection: base-fast_lane [max_link_capacity=1]
connection: base-heavy_zone [max_link_capacity=2]
connection: fast_lane-depot
connection: heavy_zone-depot [max_link_capacity=2]
```

### Zone Types

| Type | Movement Cost | Behavior |
| ---- | ------------- | -------- |
| `normal` | 1 turn | Standard airspace hub |
| `priority` | 1 turn | Preferred over normal hubs when arrival turns tie |
| `restricted` | 2 turns | Occupies link for 2 turns (`D<id>-<src>-<dst>` then `D<id>-<dst>`) |
| `blocked` | Impassable | Excluded from routing graph |

---

## CLI Options

| Flag | Description |
| ---- | ----------- |
| `--raw` | Output only exact movement instructions (`D1-hub1 D2-hub2`) |
| `--animate` | Clear and animate each turn live in the terminal |
| `--delay SEC` | Pause duration between animation frames (default `0.4`) |
| `--no-map` | Omit the 2D coordinate overview from terminal frames |

---

## Project Structure

```text
Fly-in/
├── src/
│   ├── __main__.py                  # CLI entry point & fleet simulation loop
│   ├── models/
│   │   ├── zone.py                  # Zone & ZoneType enum
│   │   ├── connection.py            # Bidirectional Connection with capacity
│   │   └── drone.py                 # Drone entity with planned route
│   ├── graph/
│   │   └── graph.py                 # Adjacency graph & neighbor queries
│   ├── parser/
│   │   └── map_parser.py            # Strict MapParser & MetadataParser
│   ├── pathfinding/
│   │   └── pathfinder.py            # Time-expanded Dijkstra pathfinder
│   ├── simulation/
│   │   └── simulator.py             # Space-time ReservationTable
│   └── visualization/
│       └── visualizer.py            # ANSI terminal visualizer & 2D map view
├── maps/                            # Curated runnable scenario maps
├── tests/
│   └── test_fly_in.py               # Automated test suite
├── Makefile
└── requirements.txt
```
