"""patina.core.behind: errors come out, files are whole."""

from pathlib import Path

import pytest

from patina.core.behind import Behind, whole


def _write(path, text):
    if text is None:
        raise ValueError("no text for " + Path(path).name)
    whole(path, lambda p: p.write_text(text))


def test_all_is_written(tmp_path):
    with Behind(_write) as b:
        for i in range(6):
            b.put(tmp_path / f"{i}.txt", str(i))
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"{i}.txt" for i in range(6)]


def test_an_error_comes_out_and_the_rest_is_still_written(tmp_path):
    with pytest.raises(ValueError, match="1.txt"), Behind(_write) as b:
        for i, t in enumerate(("a", None, "c", "d")):
            b.put(tmp_path / f"{i}.txt", t)
    assert (tmp_path / "0.txt").exists() and not (tmp_path / "1.txt").exists()


def test_a_half_written_file_has_another_name(tmp_path):
    def broken(p):
        p.write_text("half")
        raise OSError("disk full")
    with pytest.raises(OSError):
        whole(tmp_path / "a.png", broken)
    assert list(tmp_path.iterdir()) == []
