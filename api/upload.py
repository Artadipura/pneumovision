"""Streaming multipart reader that keeps the upload in memory.

Starlette's form parser spools file parts above 1 MB to a temporary file on disk, which PRD N3
forbids, and only applies size limits after the whole body is parsed. This reader enforces the
limit while streaming and never touches the filesystem.
"""

from fastapi import Request
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import MultipartParser, parse_options_header

from api.errors import InvalidUploadError, PayloadTooLargeError, UnsupportedMediaTypeError

# Allowance for boundaries and part headers on top of the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024


def _too_large(max_bytes: int) -> PayloadTooLargeError:
    return PayloadTooLargeError(f"Ukuran berkas melebihi batas {max_bytes // (1024 * 1024)} MB.")


class _FieldCollector:
    def __init__(self, field_name: str, max_bytes: int) -> None:
        self._field_name = field_name.encode()
        self._max_bytes = max_bytes
        self._header_name = bytearray()
        self._header_value = bytearray()
        self._headers: dict[bytes, bytes] = {}
        self._collecting = False
        self.data: bytearray | None = None

    def callbacks(self) -> dict[str, object]:
        return {
            "on_part_begin": self._on_part_begin,
            "on_header_field": self._on_header_field,
            "on_header_value": self._on_header_value,
            "on_header_end": self._on_header_end,
            "on_headers_finished": self._on_headers_finished,
            "on_part_data": self._on_part_data,
            "on_part_end": self._on_part_end,
        }

    def _on_part_begin(self) -> None:
        self._headers = {}
        self._collecting = False

    def _on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._header_name += data[start:end]

    def _on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._header_value += data[start:end]

    def _on_header_end(self) -> None:
        self._headers[bytes(self._header_name).lower()] = bytes(self._header_value)
        self._header_name.clear()
        self._header_value.clear()

    def _on_headers_finished(self) -> None:
        _, params = parse_options_header(self._headers.get(b"content-disposition", b""))
        if params.get(b"name") != self._field_name:
            return
        if self.data is not None:
            raise InvalidUploadError("Kirim tepat satu berkas gambar.")
        self.data = bytearray()
        self._collecting = True

    def _on_part_data(self, data: bytes, start: int, end: int) -> None:
        if not self._collecting or self.data is None:
            return
        if len(self.data) + (end - start) > self._max_bytes:
            raise _too_large(self._max_bytes)
        self.data += data[start:end]

    def _on_part_end(self) -> None:
        self._collecting = False


async def read_upload(request: Request, field_name: str, max_bytes: int) -> bytes:
    boundary = _multipart_boundary(request)
    max_body = max_bytes + MULTIPART_OVERHEAD_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_body:
        raise _too_large(max_bytes)

    collector = _FieldCollector(field_name, max_bytes)
    parser = MultipartParser(boundary, collector.callbacks())
    received = 0
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > max_body:
                raise _too_large(max_bytes)
            parser.write(chunk)
        parser.finalize()
    except MultipartParseError as exc:
        raise InvalidUploadError("Format unggahan tidak valid.") from exc

    if collector.data is None:
        raise InvalidUploadError(f"Berkas tidak ditemukan. Kirim gambar pada field '{field_name}'.")
    return bytes(collector.data)


def _multipart_boundary(request: Request) -> bytes:
    content_type, params = parse_options_header(request.headers.get("content-type", ""))
    boundary = params.get(b"boundary")
    if content_type.lower() != b"multipart/form-data" or not boundary:
        raise UnsupportedMediaTypeError("Kirim gambar sebagai multipart/form-data.")
    return boundary
