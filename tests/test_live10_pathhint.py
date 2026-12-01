"""A Live 10 FileRef holds the folders twice: <RelativePath> and <SearchHint><PathHint>.
Only the first says where the file is in the project; mixing in the second hid every sample."""

import gzip
from pathlib import Path

from sessionsync.adapters.ableton.adapter import AbletonAdapter
from sessionsync.core.hashing import hash_file

SET = """<?xml version="1.0" encoding="UTF-8"?>
<Ableton MajorVersion="4" MinorVersion="10.1.30" Creator="Ableton Live 10.1.30"><LiveSet><Tracks><AudioTrack><AudioClip>
<SampleRef><FileRef>
<HasRelativePath Value="true" /><RelativePathType Value="3" />
<RelativePath><RelativePathElement Id="6" Dir="Samples" /><RelativePathElement Id="7" Dir="Recorded" /></RelativePath>
<Name Value="Take 1.aif" /><Type Value="2" /><Data>00</Data><RefersToFolder Value="false" />
<SearchHint><PathHint>
<RelativePathElement Id="12" Dir="Users" /><RelativePathElement Id="13" Dir="noah" />
<RelativePathElement Id="16" Dir="Samples" /><RelativePathElement Id="17" Dir="Recorded" />
</PathHint></SearchHint>
</FileRef></SampleRef>
</AudioClip></AudioTrack></Tracks></LiveSet></Ableton>
"""


def test_live10_sample_is_found_where_the_relative_path_says(tmp_path: Path):
    (tmp_path / "Samples" / "Recorded").mkdir(parents=True)
    (tmp_path / "Samples" / "Recorded" / "Take 1.aif").write_bytes(b"audio")
    (tmp_path / "Song.als").write_bytes(gzip.compress(SET.encode()))
    plan = AbletonAdapter().plan_push(tmp_path, hash_file=hash_file)
    assert "Samples/Recorded/Take 1.aif" in plan.files
    assert not plan.missing and not plan.unused
