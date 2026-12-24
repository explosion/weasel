import hashlib
from pathlib import Path
from typing import Iterable, Union

import srsly
from wasabi import msg


def get_hash(data, exclude: Iterable[str] = tuple()) -> str:
    """Get the hash for a JSON-serializable object.

    data: The data to hash.
    exclude (Iterable[str]): Top-level keys to exclude if data is a dict.
    RETURNS (str): The hash.
    """
    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if k not in exclude}
    data_str = srsly.json_dumps(data, sort_keys=True).encode("utf8")
    return hashlib.md5(data_str).hexdigest()


def get_checksum(path: Union[Path, str]) -> str:
    """Get the checksum for a file or directory given its file path. If a
    directory path is provided, this uses all files in that directory.

    path (Union[Path, str]): The file or directory path.
    RETURNS (str): The checksum.
    """
    path = Path(path)
    if not (path.is_file() or path.is_dir()):
        msg.fail(f"Can't get checksum for {path}: not a file or directory", exits=1)
    files = (
        [path]
        if path.is_file()
        else sorted(fp for fp in path.rglob("*") if fp.is_file())
    )
    checksum = hashlib.md5()
    for file_path in files:
        with file_path.open("rb") as file_:
            for chunk in iter(lambda: file_.read(1024 * 1024), b""):
                checksum.update(chunk)
    return checksum.hexdigest()
