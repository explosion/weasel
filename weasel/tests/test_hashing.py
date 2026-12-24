import hashlib
from contextlib import contextmanager
from pathlib import Path

import pytest

from weasel.util import get_checksum


@pytest.mark.parametrize("as_directory", [False, True])
def test_get_checksum_reads_bounded_chunks(tmp_path, monkeypatch, as_directory):
    data = bytes(range(256)) * 8192 + b"tail"
    path = tmp_path / "data.bin"
    path.write_bytes(data)
    original_open = Path.open
    read_sizes = []

    class BoundedReader:
        def __init__(self, stream):
            self.stream = stream

        def read(self, size=-1):
            assert 0 < size <= 1024 * 1024, "file reads must be bounded"
            read_sizes.append(size)
            return self.stream.read(size)

        def readinto(self, buffer):
            assert 0 < len(buffer) <= 1024 * 1024, "file reads must be bounded"
            read_sizes.append(len(buffer))
            return self.stream.readinto(buffer)

        def __getattr__(self, name):
            return getattr(self.stream, name)

    @contextmanager
    def bounded_open(path, *args, **kwargs):
        with original_open(path, *args, **kwargs) as stream:
            yield BoundedReader(stream)

    monkeypatch.setattr(Path, "open", bounded_open)
    target = tmp_path if as_directory else path
    assert get_checksum(target) == hashlib.md5(data).hexdigest()
    assert read_sizes


@pytest.mark.parametrize("as_string", [False, True])
@pytest.mark.parametrize(
    "size", [0, 1, 1024 * 1024 - 1, 1024 * 1024, 1024 * 1024 + 1, 2 * 1024 * 1024 + 3]
)
def test_get_checksum_file(tmp_path, size, as_string):
    data = (bytes(range(256)) * (size // 256 + 1))[:size]
    path = tmp_path / "data.bin"
    path.write_bytes(data)
    assert (
        get_checksum(str(path) if as_string else path) == hashlib.md5(data).hexdigest()
    )


@pytest.mark.parametrize("as_string", [False, True])
def test_get_checksum_directory_uses_sorted_file_contents(tmp_path, as_string):
    (tmp_path / "z-last.bin").write_bytes(b"last")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b.bin").write_bytes(b"nested")
    (tmp_path / "a-first.bin").write_bytes(b"first")
    (tmp_path / ".hidden").write_bytes(b"hidden")
    (tmp_path / "empty.bin").touch()
    (tmp_path / "empty-directory").mkdir()
    expected = hashlib.md5(b"hiddenfirstnestedlast").hexdigest()
    assert get_checksum(str(tmp_path) if as_string else tmp_path) == expected


def test_get_checksum_empty_directory(tmp_path):
    assert get_checksum(tmp_path) == hashlib.md5(b"").hexdigest()


def test_get_checksum_invalid_path(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc_info:
        get_checksum(tmp_path / "missing")
    assert exc_info.value.code == 1
    assert "not a file or directory" in capsys.readouterr().out
