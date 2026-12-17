import argparse
import sys

from src.graph.graph import Graph
from src.models.drone import Drone
from src.parser.map_parser import ParseError, parse_file
from src.pathfinding.pathfinder import Pathfinder
from src.simulation.simulator import ReservationTable
from src.visualization.visualizer import TerminalVisualizer


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the Fly-in simulation."""
    parser = argparse.ArgumentParser(
        prog="python3 -m src",
        description=(
            "Fly-in: multi-agent drone routing with reservation-aware "
            "time-expanded pathfinding."
        ),
    )
    parser.add_argument("map_file", help="Path to the drone network map file")
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print only exact movement lines (D<id>-<zone>) without ANSI UI",
    )
    parser.add_argument(
        "--animate",
        action="store_true",
        help="Animate turn-by-turn playback in the terminal",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="Seconds between turns when --animate is active (default: 0.4)",
    )
    parser.add_argument(
        "--no-map",
        action="store_true",
        help="Hide the 2D coordinate overview in terminal mode",
    )
    return parser.parse_args(argv)


def simulate(
    graph: Graph,
    nb_drones: int,
    start_zone_name: str,
    end_zone_name: str,
) -> tuple[list[Drone], int]:
    """Compute conflict-free routes for all drones and return stats."""
    start_zone = graph.get_object_zone(start_zone_name)
    end_zone = graph.get_object_zone(end_zone_name)
    if start_zone is None or end_zone is None:
        return [], 0

    reservations = ReservationTable(graph)
    pathfinder = Pathfinder()
    drones: list[Drone] = []
    total_turns = 0

    for drone_id in range(1, nb_drones + 1):
        path = pathfinder.find_path(
            graph,
            start_zone,
            end_zone,
            nb_drones,
            reservations,
        )
        if not path:
            print(f"Drone {drone_id}: No path found", file=sys.stderr)
            continue

        drones.append(Drone(drone_id=drone_id, path=path))
        finish_turn = path[-1][1]
        total_turns = max(total_turns, finish_turn)

        for i, (zone, turn) in enumerate(path):
            reservations.reserve(zone.name, turn)
            if i == 0:
                continue
            prev_zone, _ = path[i - 1]
            if zone == prev_zone:
                continue
            movement_cost = zone.get_movement_cost()
            for t in range(turn - movement_cost + 1, turn + 1):
                reservations.reserve_connection(prev_zone.name, zone.name, t)

    return drones, total_turns


def main(argv: list[str] | None = None) -> None:
    """Run the Fly-in simulation from the command line."""
    args = parse_cli_args(argv)

    try:
        data = parse_file(args.map_file)
    except ParseError as exc:
        print(f"[ERROR]: {exc}", file=sys.stderr)
        sys.exit(1)

    graph = Graph(data.zones, data.connections)
    drones, total_turns = simulate(
        graph,
        data.nb_drones,
        data.start_zone.name,
        data.end_zone.name,
    )

    if not drones:
        print(
            "[ERROR]: No valid path found for any drone. "
            "The graph may be disconnected.",
            file=sys.stderr,
        )
        sys.exit(1)

    visualizer = TerminalVisualizer()
    visualizer.print_simulation(
        graph,
        drones,
        total_turns,
        raw_only=args.raw,
        animate=args.animate,
        delay=args.delay,
        show_map=not args.no_map,
    )


if __name__ == "__main__":
    main()
