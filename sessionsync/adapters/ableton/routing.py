"""Each computer keeps its own mixer routing.

A Live Set stores, per track, which input it listens to (your guitar is channel 12
on *your* interface), whether it monitors, and where it plays out. Those are facts
about one person's hardware, not about the song. If they travelled with the song,
whoever pushed last would rewire everyone else's mixer.

So every Pull keeps what this computer already had: before a pulled set replaces
the local one its routing is noted, and afterwards written back into the new set.
Tracks this computer has never seen keep the song's values. Routing to the main
mix or to a group stays with the song; only hardware outputs are personal.
"""

from __future__ import annotations

import gzip
import xml.etree.ElementTree as ET

INPUTS = ("AudioInputRouting", "MidiInputRouting")
OUTPUTS = ("AudioOutputRouting", "MidiOutputRouting")
TRACKS = ("AudioTrack", "MidiTrack")
MONITORING = ("MainSequencer", "FreezeSequencer")


def _tracks(root: ET.Element):
    tracks = root.find("LiveSet/Tracks")
    return [t for t in tracks if t.tag in TRACKS] if tracks is not None else []


def _name(track: ET.Element) -> str:
    e = track.find("Name/EffectiveName")
    return e.get("Value", "") if e is not None else ""


def _keys(track: ET.Element) -> tuple[str, str]:
    return (f"id:{track.get('Id')}", f"name:{_name(track)}")


def _hardware_out(element: ET.Element) -> bool:
    target = element.find("Target")
    return target is not None and "/External" in (target.get("Value") or "")


def _parse(data: bytes) -> ET.Element | None:
    try:
        raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
        return ET.fromstring(raw)
    except (OSError, EOFError, ET.ParseError):
        return None


def extract(data: bytes) -> dict:
    """{track key: {element tag: its XML}} for the personal routing in a set."""
    root = _parse(data)
    profile: dict = {}
    if root is None:
        return profile
    for track in _tracks(root):
        chain = track.find("DeviceChain")
        if chain is None:
            continue
        mine: dict = {}
        for tag in INPUTS:
            e = chain.find(tag)
            if e is not None:
                mine[tag] = ET.tostring(e, encoding="unicode")
        for tag in OUTPUTS:
            e = chain.find(tag)
            if e is not None and _hardware_out(e):
                mine[tag] = ET.tostring(e, encoding="unicode")
        for seq in MONITORING:
            e = chain.find(f"{seq}/MonitoringEnum")
            if e is not None:
                mine[f"{seq}/MonitoringEnum"] = e.get("Value")
        profile[_keys(track)[0]] = {"name": _name(track), "routing": mine}
    return profile


def apply(data: bytes, profile: dict) -> bytes:
    """`data` with this computer's routing written back in. Unchanged if there is
    nothing to apply."""
    if not profile:
        return data
    root = _parse(data)
    if root is None:
        return data
    by_name = {p["name"]: p["routing"] for p in profile.values() if p.get("name")}
    changed = False
    for track in _tracks(root):
        chain = track.find("DeviceChain")
        mine = (profile.get(_keys(track)[0]) or {}).get("routing") or by_name.get(_name(track))
        if chain is None or not mine:
            continue
        for tag, value in mine.items():
            if "/" in tag:  # a monitoring setting
                e = chain.find(tag)
                if e is not None and e.get("Value") != value:
                    e.set("Value", value)
                    changed = True
                continue
            new = ET.fromstring(value)
            for i, old in enumerate(list(chain)):
                if old.tag == tag:
                    if ET.tostring(old, encoding="unicode") != value:
                        new.tail = old.tail
                        chain.remove(old)
                        chain.insert(i, new)
                        changed = True
                    break
        # An output that was hardware here but is not in the song (or the reverse) is left alone.
    if not changed:
        return data
    xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8", xml_declaration=False)
    return gzip.compress(xml, 9, mtime=0)
