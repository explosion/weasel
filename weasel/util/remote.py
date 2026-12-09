import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Optional, Union

from wasabi import msg

if TYPE_CHECKING:
    from cloudpathlib import CloudPath


def upload_file(src: Path, dest: Union[str, Path, "CloudPath"]) -> None:
    """Upload a file.

    src (Path): The source path.
    dest (Union[str, Path, CloudPath]): The destination path or URL.
    """
    import smart_open

    # Create parent directories for local paths
    if isinstance(dest, Path):
        if not dest.parent.exists():
            dest.parent.mkdir(parents=True)

    dest = str(dest)
    if dest.startswith("az://"):
        dest = dest.replace("az", "azure", 1)
    transport_params = _transport_params(dest)
    with smart_open.open(
        dest, mode="wb", transport_params=transport_params
    ) as output_file:
        with src.open(mode="rb") as input_file:
            output_file.write(input_file.read())


def download_file(
    src: Union[str, Path, "CloudPath"], dest: Path, *, force: bool = False
) -> None:
    """Download a file. HTTP(S) URLs are fetched with httpx2, and anything
    else (local paths, cloud storage) is read with smart_open.

    src (Union[str, Path, CloudPath]): The source path or URL.
    dest (Path): The destination path.
    force (bool): Whether to force download even if file exists.
        If False, the download will be skipped.
    RAISES (httpx2.HTTPError): If an HTTP(S) download fails.
    """
    import smart_open

    if dest.exists() and not force:
        return None
    src = str(src)
    if src.split("://", 1)[0].lower() in ("http", "https"):
        _download_http(src, dest)
        return None
    if src.startswith("az://"):
        src = src.replace("az", "azure", 1)
    transport_params = _transport_params(src)
    with smart_open.open(
        src, mode="rb", compression="disable", transport_params=transport_params
    ) as input_file:
        with dest.open(mode="wb") as output_file:
            shutil.copyfileobj(input_file, output_file)


def _download_http(url: str, dest: Path) -> None:
    """Stream an HTTP(S) URL to dest. The body is saved byte for byte, without
    content decoding, and is written to a temporary file that only replaces
    dest once the download has completed, so a failed download never leaves
    a partial file behind.
    """
    import httpx2

    tmp_dest = dest.with_name(f".{dest.name}.part")
    try:
        with httpx2.stream(
            "GET",
            url,
            headers={"Accept-Encoding": "identity"},
            follow_redirects=True,
            timeout=httpx2.Timeout(60.0),
        ) as response:
            response.raise_for_status()
            with tmp_dest.open(mode="wb") as output_file:
                for chunk in response.iter_raw():
                    output_file.write(chunk)
        os.replace(tmp_dest, dest)
    finally:
        if tmp_dest.exists():
            tmp_dest.unlink()


def _transport_params(url: str) -> Optional[Dict[str, Any]]:
    if url.startswith("azure://"):
        connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if not connection_string:
            msg.fail(
                "Azure storage requires a connection string, which was not provided.",
                "Assign it to the environment variable AZURE_STORAGE_CONNECTION_STRING.",
            )
            sys.exit(1)
        from azure.storage.blob import BlobServiceClient

        return {"client": BlobServiceClient.from_connection_string(connection_string)}
    return None
