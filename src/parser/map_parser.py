from src.models.connection import Connection
from src.models.zone import Zone, ZoneType


class ParseError(Exception):
    """Raised when the map file contains invalid syntax."""

    pass


class MapData:
    """Holds all parsed data from a map file."""

    def __init__(
        self,
        nb_drones: int,
        start_zone: Zone,
        end_zone: Zone,
        zones: dict[str, Zone],
        connections: list[Connection],
    ) -> None:
        self.nb_drones = nb_drones
        self.start_zone = start_zone
        self.end_zone = end_zone
        self.zones = zones
        self.connections = connections


class MetadataParser:
    """Encapsulates parsing logic for metadata key-value strings."""

    @staticmethod
    def parse(metadata_str: str) -> dict[str, str]:
        """Parses '[key=val key2=val2]' into a dictionary."""
        if not metadata_str.strip():
            return {}
        if not metadata_str.startswith("[") or not metadata_str.endswith("]"):
            raise ParseError("Invalid metadata brackets")

        cleaned = metadata_str[1:-1].strip()
        if "[" in cleaned or "]" in cleaned:
            raise ParseError("Metadata contains unmatched or extra brackets")

        data: dict[str, str] = {}
        tokens = cleaned.split()
        for token in tokens:
            if "=" not in token or token.count("=") > 1:
                raise ParseError(f"Invalid metadata format: '{token}'")
            key, value = token.split("=", 1)
            if not key or not value:
                raise ParseError(
                    f"Missing key or value for metadata '{token}'"
                )
            if key in data:
                raise ParseError(f"Duplicate metadata '{key}'")
            data[key] = value

        return data


class MapParser:
    """Encapsulates state and logic required to parse a map file."""

    def __init__(self, file_name: str) -> None:
        self.file_name = file_name
        self.nb_drones: int | None = None
        self.start_zone: Zone | None = None
        self.end_zone: Zone | None = None
        self.zones: dict[str, Zone] = {}
        self.connections: list[Connection] = []

        self._seen_connections: set[frozenset[str]] = set()
        self._deferred_connections: list[tuple[int, str]] = []
        self._check_nb_drones: bool = True

    @classmethod
    def parse_file(cls, file_name: str) -> MapData:
        """Convenience factory method to parse a file in a single step."""
        return cls(file_name).parse()

    def parse(self) -> MapData:
        """Executes the parsing pipeline and returns a MapData instance."""
        lines = self._read_file()

        for line_num, line in lines:
            self._parse_line(line_num, line)

        self._process_deferred_connections()
        nb_drones, start_zone, end_zone = self._validate_completeness()

        return MapData(
            nb_drones=nb_drones,
            start_zone=start_zone,
            end_zone=end_zone,
            zones=self.zones,
            connections=self.connections,
        )

    def _read_file(self) -> list[tuple[int, str]]:
        """Reads file, removes comments, and strips empty lines."""
        try:
            with open(self.file_name, "r") as f:
                raw_lines = f.read().splitlines()
        except FileNotFoundError:
            raise ParseError("File not found")
        except PermissionError:
            raise ParseError("Permission denied while reading the file")
        except OSError as e:
            raise ParseError(f"Cannot read file: {e}")

        if not raw_lines:
            raise ParseError("file is empty")

        sanitized_lines = []
        for i, line in enumerate(raw_lines, start=1):
            if not line or line.startswith("#"):
                continue
            if "#" in line:
                line = line[: line.find("#")]
            line = line.strip()
            if line:
                sanitized_lines.append((i, line))

        if not sanitized_lines:
            raise ParseError("file is empty")

        return sanitized_lines

    def _parse_line(self, line_num: int, line: str) -> None:
        """Routes a single key-value line to its corresponding handler."""
        if ": " not in line:
            raise ParseError(f"Line {line_num}: Invalid line '{line}'")

        key, value = line.split(": ", 1)
        key, value = key.strip(), value.strip()

        if not key:
            raise ParseError(f"Line {line_num}: missing key before ':'")
        if not value:
            raise ParseError(f"Line {line_num}: missing value after ':'")

        if key == "nb_drones":
            self._handle_nb_drones(line_num, value)
        elif key in ("hub", "start_hub", "end_hub"):
            self._check_nb_drones = False
            self._handle_hub(line_num, key, value)
        elif key == "connection":
            self._check_nb_drones = False
            self._deferred_connections.append((line_num, value))
        else:
            raise ParseError(f"Line {line_num}: invalid syntax")

    def _handle_nb_drones(self, line_num: int, value: str) -> None:
        if self.nb_drones is not None:
            raise ParseError(
                f"Line {line_num}: Multiple nb_drones definitions"
            )
        if not self._check_nb_drones:
            raise ParseError(
                f"Line {line_num}: Must define the nb_drones in first line"
            )

        try:
            val = int(value)
            if val <= 0:
                raise ParseError(
                    f"Line {line_num}: 'nb_drones' must be greater than 0"
                )
            self.nb_drones = val
        except ValueError:
            raise ParseError(
                f"Line {line_num}: 'nb_drones' must be a positive integer"
            )

    def _handle_hub(self, line_num: int, key: str, value: str) -> None:
        zone = self._parse_hub_definition(line_num, key, value)

        if key == "start_hub":
            if self.start_zone is not None:
                raise ParseError(
                    f"Line {line_num}: Multiple start_hub definitions"
                )
            self.start_zone = zone
        elif key == "end_hub":
            if self.end_zone is not None:
                raise ParseError(
                    f"Line {line_num}: Multiple end_hub definitions"
                )
            self.end_zone = zone

        self.zones[zone.name] = zone

    def _parse_hub_definition(
        self, line_num: int, key: str, value: str
    ) -> Zone:
        zone_part, metadata_str = self._extract_metadata_string(value)
        md = MetadataParser.parse(metadata_str)

        allowed = {"zone", "color", "max_drones"}
        for k in md:
            if k not in allowed:
                raise ParseError(f"Line {line_num}: Invalid metadata")

        parts = zone_part.split()
        if len(parts) != 3:
            raise ParseError(f"Line {line_num}: invalid hub definition")

        name = parts[0]
        if "-" in name:
            raise ParseError(
                f"Line {line_num}: Zone names cannot contain '-'"
            )
        if name in self.zones:
            raise ParseError(
                f"Line {line_num}: duplicate zone name '{name}'"
            )

        try:
            x, y = int(parts[1]), int(parts[2])
        except ValueError:
            raise ParseError(
                f"Line {line_num}: coordinates must be integers"
            )

        for zone in self.zones.values():
            if zone.x == x and zone.y == y:
                raise ParseError(
                    f"Line {line_num}: another zone already exists "
                    f"at coordinates ({x}, {y})"
                )

        zone_type_str = md.get("zone", "normal")
        try:
            zone_type = ZoneType(zone_type_str)
        except ValueError:
            raise ParseError(
                f"Line {line_num}: invalid zone type '{zone_type_str}'"
            )

        if key in ("start_hub", "end_hub"):
            return Zone(
                name,
                x,
                y,
                zone_type,
                md.get("color", "blue"),
                is_start=(key == "start_hub"),
                is_end=(key == "end_hub"),
            )
        else:
            max_drones_s = md.get("max_drones", "1")
            try:
                max_drones = int(max_drones_s)
            except ValueError:
                raise ParseError(
                    f"Line {line_num}: max_drones must be an integer"
                )
            if max_drones <= 0:
                raise ParseError(
                    f"Line {line_num}: max_drones must be positive"
                )
            return Zone(
                name, x, y, zone_type, md.get("color", "blue"), max_drones
            )

    def _process_deferred_connections(self) -> None:
        for line_num, value in self._deferred_connections:
            conn = self._parse_connection_definition(line_num, value)
            self.connections.append(conn)

    def _parse_connection_definition(
        self, line_num: int, value: str
    ) -> Connection:
        conn_part, meta_str = self._extract_metadata_string(value)
        md = MetadataParser.parse(meta_str)

        parts = conn_part.split()
        if len(parts) != 1:
            raise ParseError(
                f"Line {line_num}: invalid connection definition"
            )

        names = parts[0]
        if "-" not in names:
            raise ParseError(
                f"Line {line_num}: connection must be in "
                "the form zone1-zone2"
            )

        c_parts = names.split("-")
        if len(c_parts) != 2:
            raise ParseError(f"Line {line_num}: Invalid connection syntax")

        allowed = {"max_link_capacity"}
        for k in md:
            if k not in allowed:
                raise ParseError(
                    f"Line {line_num}: unknown metadata '{k}'"
                )

        zone1, zone2 = c_parts
        if zone1 not in self.zones:
            raise ParseError(f"Line {line_num}: unknown zone '{zone1}'")
        if zone2 not in self.zones:
            raise ParseError(f"Line {line_num}: unknown zone '{zone2}'")
        if zone1 == zone2:
            raise ParseError(
                f"Line {line_num}: a zone cannot connect to itself"
            )

        conn_pair = frozenset([zone1, zone2])
        if conn_pair in self._seen_connections:
            raise ParseError(
                f"Line {line_num}: Duplicate connection '{zone1}-{zone2}'"
            )
        self._seen_connections.add(conn_pair)

        capacity_str = md.get("max_link_capacity", "1")
        try:
            m_lk_cap = int(capacity_str)
        except ValueError:
            raise ParseError(
                f"Line {line_num}: max_link_capacity must be an integer"
            )
        if m_lk_cap <= 0:
            raise ParseError(
                f"Line {line_num}: max_link_capacity must be positive"
            )

        return Connection(self.zones[zone1], self.zones[zone2], m_lk_cap)

    @staticmethod
    def _extract_metadata_string(value: str) -> tuple[str, str]:
        """Separates core value string from trailing bracket metadata."""
        j = value.find("[")
        if j != -1:
            return value[:j].strip(), value[j:]
        return value.strip(), ""

    def _validate_completeness(self) -> tuple[int, Zone, Zone]:
        """Verifies that all required map entities were parsed."""
        if self.nb_drones is None:
            raise ParseError("Missing 'nb_drones' line")
        if self.start_zone is None:
            raise ParseError("Missing 'start_hub' line")
        if self.end_zone is None:
            raise ParseError("Missing 'end_hub' line")
        if not self.connections:
            raise ParseError("Missing 'connections' lines")

        return self.nb_drones, self.start_zone, self.end_zone


def parse_file(file_name: str) -> MapData:
    """Backward-compatible top-level functional wrapper."""
    return MapParser.parse_file(file_name)
