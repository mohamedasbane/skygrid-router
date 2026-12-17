"""Unit tests for Fly-in map parser, pathfinder, reservations & visualizer."""

from pathlib import Path
import tempfile
import unittest

from src.__main__ import simulate
from src.graph.graph import Graph
from src.models.zone import ZoneType
from src.parser.map_parser import ParseError, parse_file
from src.visualization.visualizer import TerminalVisualizer

MAPS_DIR = Path(__file__).resolve().parent.parent / "maps"


class TestFlyIn(unittest.TestCase):
    """End-to-end and component tests for Fly-in."""

    def test_all_sample_maps_solve_without_conflicts(self) -> None:
        for map_file in sorted(MAPS_DIR.glob("*.txt")):
            with self.subTest(map=map_file.name):
                data = parse_file(str(map_file))
                graph = Graph(data.zones, data.connections)
                drones, total_turns = simulate(
                    graph,
                    data.nb_drones,
                    data.start_zone.name,
                    data.end_zone.name,
                )
                self.assertEqual(len(drones), data.nb_drones)
                self.assertGreater(total_turns, 0)

                # Every drone starts at start_zone and ends at end_zone
                for drone in drones:
                    self.assertEqual(drone.path[0][0], data.start_zone)
                    self.assertEqual(drone.path[-1][0], data.end_zone)
                    for zone, _ in drone.path:
                        self.assertNotEqual(zone.zone_type, ZoneType.BLOCKED)

                # Verify zone capacity constraints at every turn
                vis = TerminalVisualizer()
                positions, _ = vis.compute_turn_states(drones, total_turns)
                for turn, pos_map in positions.items():
                    counts: dict[str, int] = {}
                    for zone in pos_map.values():
                        counts[zone.name] = counts.get(zone.name, 0) + 1
                    for z_name, cnt in counts.items():
                        zone_obj = graph.get_object_zone(z_name)
                        assert zone_obj is not None
                        if not (zone_obj.is_start or zone_obj.is_end):
                            self.assertLessEqual(
                                cnt,
                                zone_obj.max_drones,
                                f"Overflow at {z_name} turn {turn}",
                            )

    def test_priority_zone_preferred_on_tie(self) -> None:
        content = (
            "nb_drones: 1\n"
            "start_hub: s 0 0\n"
            "hub: normal_h 1 0 [zone=normal]\n"
            "hub: prio_h 1 1 [zone=priority]\n"
            "end_hub: e 2 0\n"
            "connection: s-normal_h\n"
            "connection: s-prio_h\n"
            "connection: normal_h-e\n"
            "connection: prio_h-e\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "prio.txt"
            p.write_text(content, encoding="utf-8")
            data = parse_file(str(p))
            graph = Graph(data.zones, data.connections)
            drones, turns = simulate(graph, 1, "s", "e")
            self.assertEqual(turns, 2)
            visited_names = [z.name for z, _ in drones[0].path]
            self.assertEqual(visited_names, ["s", "prio_h", "e"])

    def test_restricted_zone_produces_in_transit_turn(self) -> None:
        content = (
            "nb_drones: 1\n"
            "start_hub: s 0 0\n"
            "hub: r 1 0 [zone=restricted]\n"
            "end_hub: e 2 0\n"
            "connection: s-r\n"
            "connection: r-e\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rest.txt"
            p.write_text(content, encoding="utf-8")
            data = parse_file(str(p))
            graph = Graph(data.zones, data.connections)
            drones, turns = simulate(graph, 1, "s", "e")
            self.assertEqual(turns, 3)
            vis = TerminalVisualizer()
            moves = vis.compute_movements(drones)
            self.assertEqual(moves[1], ["D1-s-r"])
            self.assertEqual(moves[2], ["D1-r"])
            self.assertEqual(moves[3], ["D1-e"])
            _, in_transit = vis.compute_turn_states(drones, turns)
            self.assertEqual(len(in_transit[1]), 1)
            self.assertEqual(in_transit[1][0][0], 1)

    def test_parser_rejects_invalid_maps(self) -> None:
        bad_cases = [
            "",
            "hub: a 0 0\nnb_drones: 2\n",
            "nb_drones: 0\nstart_hub: s 0 0\n"
            "end_hub: e 1 0\nconnection: s-e\n",
            "nb_drones: 1\nstart_hub: s 0 0\n"
            "end_hub: e 0 0\nconnection: s-e\n",
            "nb_drones: 1\nstart_hub: s 0 0\n"
            "end_hub: e 1 0\nconnection: s-s\n",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for idx, body in enumerate(bad_cases):
                p = Path(tmp) / f"bad_{idx}.txt"
                p.write_text(body, encoding="utf-8")
                with self.assertRaises(ParseError):
                    parse_file(str(p))


if __name__ == "__main__":
    unittest.main()
