"""Auswertung der NAS-Ausgabe (ohne Home-Assistant-Abhaengigkeit)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
import re

# Liest nur. "-n standby" laesst schlafende Platten schlafen.
_COMMAND = r"""PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '@@mdstat'; cat /proc/mdstat
echo '@@df'; df -k
echo '@@meminfo'; cat /proc/meminfo
echo '@@loadavg'; cat /proc/loadavg
echo '@@uptime'; cat /proc/uptime
echo '@@temp'; cat /sys/class/thermal/thermal_zone0/temp
for d in $(grep -o 'sd[a-z]' /proc/mdstat | sort -u); do
n="-n standby"; case " @WAKE@ " in *" $d "*) n="";; esac
echo "@@disk $d"; smartctl $n -H -A /dev/$d
done
echo '@@end'"""


def build_command(wake: Iterable[str] = ()) -> str:
    """Lesebefehl; Platten in "wake" werden auch im Standby gelesen."""
    names = [name for name in wake if re.fullmatch(r"sd[a-z]", name)]
    return _COMMAND.replace("@WAKE@", " ".join(names))


ATTRIBUTES = {
    5: "reallocated",
    9: "hours",
    194: "temperature",
    197: "pending",
    198: "uncorrectable",
    199: "crc_errors",
}


class ParseError(Exception):
    """Ausgabe unvollstaendig oder unbekannt."""


@dataclass
class DiskData:
    """Werte einer Platte."""

    standby: bool = False
    health: str | None = None
    values: dict[str, int] = field(default_factory=dict)


@dataclass
class NasData:
    """Alle Werte der NAS."""

    raid: str
    used_tb: float | None = None
    free_tb: float | None = None
    used_pct: float | None = None
    ram_pct: float | None = None
    load: float | None = None
    chip_temp: float | None = None
    uptime: float | None = None
    disks: dict[str, DiskData] = field(default_factory=dict)


def _raid(text: str) -> str:
    states = re.findall(r"\[(\d+)/(\d+)\]\s+\[([U_]+)\]", text)
    if not states:
        raise ParseError("Kein RAID in /proc/mdstat gefunden")
    if re.search(r"(recovery|resync|reshape)\s*=", text):
        return "rebuild"
    if any(want != have or "_" in flags for want, have, flags in states):
        return "degraded"
    return "ok"


def _disk(text: str) -> DiskData:
    if re.search(r"in (STANDBY|SLEEP)", text):
        return DiskData(standby=True)
    disk = DiskData()
    if match := re.search(r"overall-health.*:\s*(\S+)", text):
        disk.health = match[1].rstrip("!")
    for line in text.splitlines():
        cols = line.split()
        if len(cols) >= 10 and cols[0].isdigit() and cols[2].startswith("0x"):
            key = ATTRIBUTES.get(int(cols[0]))
            raw = re.match(r"\d+", cols[9])
            if key and raw:
                disk.values[key] = int(raw[0])
    return disk


def parse(output: str) -> NasData:
    """Gesamte Ausgabe auswerten."""
    sections: dict[str, str] = {}
    for part in re.split(r"^@@", output.replace("\r", ""), flags=re.M)[1:]:
        name, _, body = part.partition("\n")
        sections[name.strip()] = body
    if "end" not in sections:
        raise ParseError("Ausgabe unvollstaendig")

    data = NasData(raid=_raid(sections.get("mdstat", "")))

    for line in sections.get("df", "").splitlines():
        cols = line.split()
        if len(cols) >= 6 and re.fullmatch(r"/i-data/[^/]+", cols[5]):
            used, free = int(cols[2]), int(cols[3])
            data.used_tb = round(used * 1024 / 1e12, 3)
            data.free_tb = round(free * 1024 / 1e12, 3)
            if used + free:
                data.used_pct = round(used * 100 / (used + free), 1)
            break

    mem = {
        k: int(v)
        for k, v in re.findall(r"^(\w+):\s+(\d+)", sections.get("meminfo", ""), re.M)
    }
    if total := mem.get("MemTotal"):
        free = sum(mem.get(k, 0) for k in ("MemFree", "Buffers", "Cached"))
        data.ram_pct = round((total - free) * 100 / total, 1)

    def number(section: str) -> float | None:
        try:
            return float(sections[section].split()[0])
        except (KeyError, IndexError, ValueError):
            return None

    data.load = number("loadavg")
    data.uptime = number("uptime")
    if (temp := number("temp")) is not None:
        data.chip_temp = round(temp / 1000, 1)

    for name, body in sections.items():
        if name.startswith("disk "):
            data.disks[name[5:]] = _disk(body)
    return data
