"""Each computer keeps its own mixer inputs; Live 12's "Main" becomes Live 11's "Master"."""

import gzip
import xml.etree.ElementTree as ET

from sessionsync.adapters.ableton import routing, versions
from sessionsync.core.repository import Repository


def routing_xml(tag: str, target: str, upper: str, lower: str = "") -> str:
    return (f'<{tag}><Target Value="{target}"/><UpperDisplayString Value="{upper}"/>'
            f'<LowerDisplayString Value="{lower}"/></{tag}>')


def a_set(inputs: dict, out_target="AudioOut/Master", out_upper="Master", monitor="2", major="11.0_11300") -> bytes:
    """A set with one audio track per entry: {name: input channel}."""
    tracks = ""
    for i, (name, channel) in enumerate(inputs.items(), 1):
        tracks += (
            f'<AudioTrack Id="{i}"><Name><EffectiveName Value="{name}"/></Name><DeviceChain>'
            + routing_xml("AudioInputRouting", f"AudioIn/External/M{channel}", "Ext. In", str(channel + 1))
            + routing_xml("AudioOutputRouting", out_target, out_upper)
            + f'<MainSequencer><MonitoringEnum Value="{monitor}"/></MainSequencer>'
            + "</DeviceChain></AudioTrack>"
        )
    xml = f'<Ableton MinorVersion="{major}"><LiveSet><Tracks>{tracks}</Tracks></LiveSet></Ableton>'
    return gzip.compress(xml.encode(), mtime=0)


def tracks_of(data: bytes) -> dict:
    root = ET.fromstring(gzip.decompress(data))
    return {t.find("Name/EffectiveName").get("Value"): t for t in root.find("LiveSet/Tracks")}


def test_my_inputs_replace_the_pushers_inputs():
    mine = a_set({"Guitar": 12, "Vox": 20}, monitor="1")
    sams = a_set({"Guitar": 0, "Vox": 3}, monitor="2")
    out = routing.apply(sams, routing.extract(mine))
    t = tracks_of(out)
    assert t["Guitar"].find("DeviceChain/AudioInputRouting/Target").get("Value") == "AudioIn/External/M12"
    assert t["Vox"].find("DeviceChain/AudioInputRouting/LowerDisplayString").get("Value") == "21"
    assert t["Vox"].find("DeviceChain/MainSequencer/MonitoringEnum").get("Value") == "1"


def test_main_mix_and_group_outputs_stay_with_the_song():
    mine = a_set({"Guitar": 12}, out_target="AudioOut/External/S1", out_upper="Ext. Out")
    song = a_set({"Guitar": 0})  # routed to Master in the song
    profile = routing.extract(mine)
    # a hardware output is personal, so it comes back...
    assert tracks_of(routing.apply(song, profile))["Guitar"].find(
        "DeviceChain/AudioOutputRouting/Target").get("Value") == "AudioOut/External/S1"
    # ...but a track I routed to Master has no stored output, so the song's output stands
    stored = routing.extract(a_set({"Guitar": 12}))["id:1"]["routing"]
    assert "AudioOutputRouting" not in stored


def test_a_track_this_computer_has_never_seen_keeps_the_songs_routing():
    profile = routing.extract(a_set({"Guitar": 12}))
    out = routing.apply(a_set({"Guitar": 0, "Sax": 5}), profile)
    t = tracks_of(out)
    assert t["Sax"].find("DeviceChain/AudioInputRouting/Target").get("Value") == "AudioIn/External/M5"
    assert t["Guitar"].find("DeviceChain/AudioInputRouting/Target").get("Value") == "AudioIn/External/M12"


def test_nothing_to_apply_returns_the_same_bytes():
    data = a_set({"Guitar": 12})
    assert routing.apply(data, routing.extract(data)) == data
    assert routing.apply(data, {}) == data


def test_live12_main_becomes_master_for_live11_and_back():
    root = ET.fromstring(gzip.decompress(a_set({"G": 1}, "AudioOut/Main", "Main", "12.0_12300")))
    assert versions.fix_routing_names(root, 11)
    out = root.find("LiveSet/Tracks/AudioTrack/DeviceChain/AudioOutputRouting")
    assert (out.find("Target").get("Value"), out.find("UpperDisplayString").get("Value")) == ("AudioOut/Master", "Master")
    assert versions.fix_routing_names(root, 12)
    assert out.find("Target").get("Value") == "AudioOut/Main"
    assert not versions.fix_routing_names(root, 12)


def test_a_pull_keeps_my_inputs_and_fixes_main(monkeypatch, tmp_path):
    """Sam's Live 12-style set arrives; the pulled copy has my channels and a Master output."""
    monkeypatch.setattr(versions, "LOCALIZE", True)
    project = tmp_path / "Proj"
    project.mkdir()
    mine_file = project / "Song.als"
    mine_file.write_bytes(a_set({"Guitar": 12}))
    repo = Repository.__new__(Repository)  # only the routing helpers are under test
    repo.project_root = project
    store: dict = {}

    class State:
        def _get(self, key, default=None):
            return store.get(key, default)

        def _set(self, key, value):
            store[key] = value

        def add_twin(self, *a):
            pass

    class Cache:
        def remember(self, *a):
            pass

    repo.state, repo.hash_cache = State(), Cache()
    repo._note_routing(mine_file)  # what a pull does just before it replaces the file
    mine_file.write_bytes(a_set({"Guitar": 0}, "AudioOut/Main", "Main"))

    class Entry:
        sha256 = "x"

    repo._for_this_computer(mine_file, Entry())
    t = tracks_of(mine_file.read_bytes())["Guitar"]
    assert t.find("DeviceChain/AudioInputRouting/Target").get("Value") == "AudioIn/External/M12"
    assert t.find("DeviceChain/AudioOutputRouting/Target").get("Value") == "AudioOut/Master"
