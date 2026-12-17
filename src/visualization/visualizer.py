import sys
import time

from src.graph.graph import Graph
from src.models.drone import Drone
from src.models.zone import Zone, ZoneType


class TerminalVisualizer:
    """Handles terminal output and visualization using ANSI codes."""

    COLORS = {
        "red": "\033[91m",
        "green": "\033[92m",
        "yellow": "\033[93m",
        "blue": "\033[94m",
        "magenta": "\033[95m",
        "cyan": "\033[96m",
        "white": "\033[97m",
        "black": "\033[30m",
        "dim": "\033[90m",
        "reset": "\033[0m",
        "bold": "\033[1m",
    }

    ZONE_BADGES = {
        ZoneType.NORMAL: "",
        ZoneType.PRIORITY: " ★",
        ZoneType.RESTRICTED: " ⏳",
        ZoneType.BLOCKED: " ✖",
    }

    def compute_movements(
        self, drones: list[Drone]
    ) -> dict[int, list[str]]:
        """Compute exact movement command strings grouped by turn."""
        movements_by_turn: dict[int, list[str]] = {}
        for drone in drones:
            path = drone.path
            for i, (zone, turn) in enumerate(path):
                if i == 0:
                    continue
                prev_zone, _ = path[i - 1]
                if zone == prev_zone:
                    continue

                if zone.get_movement_cost() == 2:
                    movements_by_turn.setdefault(turn - 1, []).append(
                        f"D{drone.drone_id}-{prev_zone.name}-{zone.name}"
                    )
                movements_by_turn.setdefault(turn, []).append(
                    f"D{drone.drone_id}-{zone.name}"
                )
        return movements_by_turn

    def compute_turn_states(
        self, drones: list[Drone], total_turns: int
    ) -> tuple[
        dict[int, dict[int, Zone]],
        dict[int, list[tuple[int, Zone, Zone]]],
    ]:
        """Compute drone zone occupancy and in-transit flights per turn."""
        positions: dict[int, dict[int, Zone]] = {
            t: {} for t in range(total_turns + 1)
        }
        in_transit: dict[int, list[tuple[int, Zone, Zone]]] = {
            t: [] for t in range(total_turns + 1)
        }

        for drone in drones:
            path = drone.path
            if not path:
                continue
            current_idx = 0
            for turn in range(total_turns + 1):
                while (
                    current_idx + 1 < len(path)
                    and path[current_idx + 1][1] <= turn
                ):
                    current_idx += 1

                cur_zone, cur_t = path[current_idx]
                if current_idx + 1 < len(path):
                    next_zone, next_t = path[current_idx + 1]
                    if (
                        next_zone != cur_zone
                        and next_t - cur_t > 1
                        and cur_t < turn < next_t
                    ):
                        in_transit[turn].append(
                            (drone.drone_id, cur_zone, next_zone)
                        )
                        continue
                positions[turn][drone.drone_id] = cur_zone

        return positions, in_transit

    def print_simulation(
        self,
        graph: Graph,
        drones: list[Drone],
        total_turns: int,
        raw_only: bool = False,
        animate: bool = False,
        delay: float = 0.4,
        show_map: bool = True,
    ) -> None:
        """Print the simulation turn by turn in raw or visual ANSI mode."""
        movements_by_turn = self.compute_movements(drones)

        if raw_only:
            for turn in range(1, total_turns + 1):
                self.print_turn_movements(
                    turn, movements_by_turn.get(turn, [])
                )
            return

        positions, in_transit = self.compute_turn_states(drones, total_turns)

        if animate:
            sys.stdout.write("\033[2J\033[H")
        self.print_turn_state(
            0,
            graph,
            positions[0],
            in_transit[0],
            movements=[],
            show_map=show_map,
        )
        if animate and delay > 0:
            time.sleep(delay)

        for turn in range(1, total_turns + 1):
            movements = movements_by_turn.get(turn, [])
            if animate:
                sys.stdout.write("\033[2J\033[H")
            self.print_turn_movements(turn, movements)
            self.print_turn_state(
                turn,
                graph,
                positions[turn],
                in_transit[turn],
                movements=movements,
                show_map=show_map,
            )
            if animate and delay > 0:
                time.sleep(delay)

        self.print_summary(drones, total_turns, movements_by_turn)

    def print_turn_movements(self, turn: int, movements: list[str]) -> None:
        """Print the movements for a turn in exact specification format."""
        if movements:
            print(" ".join(movements))

    def _render_ascii_map(
        self, graph: Graph, zone_drones: dict[str, list[int]]
    ) -> str:
        """Render a compact 2D coordinate overview of hubs and drone counts."""
        zones = list(graph.zones.values())
        if not zones:
            return ""
        xs = sorted({z.x for z in zones})
        ys = sorted({z.y for z in zones})
        if len(xs) > 12 or len(ys) > 12:
            return ""

        x_idx = {x: i for i, x in enumerate(xs)}
        y_idx = {y: i for i, y in enumerate(ys)}
        by_pos = {(x_idx[z.x], y_idx[z.y]): z for z in zones}

        col_w = 14
        lines: list[str] = []
        for row_i in range(len(ys)):
            row_cells: list[str] = []
            for col_i in range(len(xs)):
                z = by_pos.get((col_i, row_i))
                if z is None:
                    row_cells.append(" " * col_w)
                    continue
                color_name = z.color.lower() if z.color else "white"
                color = self.COLORS.get(color_name, self.COLORS["white"])
                count = len(zone_drones[z.name])
                tag = f"[{z.name[:8]}]"
                if count > 0:
                    tag += f"({count})"
                pad = max(0, col_w - len(tag))
                row_cells.append(
                    f"{color}{tag}{self.COLORS['reset']}" + " " * pad
                )
            lines.append("  " + "".join(row_cells).rstrip())
        return "\n".join(lines)

    def print_turn_state(
        self,
        turn: int,
        graph: Graph,
        drone_positions: dict[int, Zone],
        transit_list: list[tuple[int, Zone, Zone]],
        movements: list[str] | None = None,
        show_map: bool = True,
    ) -> None:
        """Visualize the map, zone occupancy, and in-transit drones."""
        print(
            f"\n{self.COLORS['bold']}=== Turn {turn} "
            f"State ==={self.COLORS['reset']}"
        )

        zone_drones: dict[str, list[int]] = {
            zone.name: [] for zone in graph.zones.values()
        }
        for drone_id, zone in drone_positions.items():
            zone_drones[zone.name].append(drone_id)

        if show_map:
            ascii_map = self._render_ascii_map(graph, zone_drones)
            if ascii_map:
                print(ascii_map)
                print(
                    f"{self.COLORS['dim']}"
                    + "·" * 44
                    + f"{self.COLORS['reset']}"
                )

        for zone in graph.zones.values():
            color_name = zone.color.lower() if zone.color else "white"
            color_code = self.COLORS.get(color_name, self.COLORS["white"])
            drones_here = sorted(zone_drones[zone.name])
            badge = self.ZONE_BADGES.get(zone.zone_type, "")
            cap = (
                "∞" if (zone.is_start or zone.is_end) else str(zone.max_drones)
            )
            zone_str = (
                f"{color_code}[{zone.name}]{badge}{self.COLORS['reset']} "
                f"{self.COLORS['dim']}(cap:{cap}){self.COLORS['reset']}"
            )

            if drones_here:
                drones_str = (
                    f" {self.COLORS['cyan']}Drones: "
                    + ", ".join(f"D{d}" for d in drones_here)
                    + self.COLORS["reset"]
                )
            else:
                drones_str = ""

            print(f"  {zone_str}{drones_str}")

        if transit_list:
            print(
                f"  {self.COLORS['yellow']}In transit (restricted):"
                f"{self.COLORS['reset']}"
            )
            for drone_id, src, dst in sorted(transit_list):
                print(
                    f"    {self.COLORS['yellow']}D{drone_id}: "
                    f"{src.name} -> {dst.name}{self.COLORS['reset']}"
                )

        print("-" * 44 + "\n")

    def print_summary(
        self,
        drones: list[Drone],
        total_turns: int,
        movements_by_turn: dict[int, list[str]],
    ) -> None:
        """Print final simulation metrics and completion banner."""
        total_moves = sum(len(m) for m in movements_by_turn.values())
        avg_turns = (
            sum(d.path[-1][1] for d in drones if d.path) / len(drones)
            if drones
            else 0.0
        )
        print(
            f"{self.COLORS['bold']}{self.COLORS['green']}"
            f"Simulation finished in {total_turns} turns!"
            f"{self.COLORS['reset']}"
        )
        print(
            f"  Drones delivered : {len(drones)}\n"
            f"  Total move ops   : {total_moves}\n"
            f"  Avg arrival turn : {avg_turns:.2f}"
        )
