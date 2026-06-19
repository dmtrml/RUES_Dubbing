from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.errors import AppError


@dataclass(frozen=True)
class MultipartFile:
    filename: str
    content_type: str
    content: bytes


def parse_single_file_multipart(body: bytes, content_type: str) -> MultipartFile:
    boundary_match = re.search(r"boundary=(?P<boundary>[^;]+)", content_type)
    if boundary_match is None:
        raise AppError("INVALID_MULTIPART", "Не найден boundary multipart-запроса.")

    boundary = boundary_match.group("boundary").strip('"')
    delimiter = f"--{boundary}".encode()
    for part in body.split(delimiter):
        part = part.strip(b"\r\n")
        if not part or part == b"--" or b"\r\n\r\n" not in part:
            continue

        raw_headers, content = part.split(b"\r\n\r\n", 1)
        if content.endswith(b"\r\n"):
            content = content[:-2]
        if content.endswith(b"--"):
            content = content[:-2]

        headers = raw_headers.decode("utf-8", errors="replace")
        if 'name="file"' not in headers:
            continue

        filename_match = re.search(r'filename="(?P<filename>[^"]+)"', headers)
        if filename_match is None:
            raise AppError("INVALID_MULTIPART", "В multipart-файле нет имени файла.")

        content_type_match = re.search(
            r"Content-Type:\s*(?P<content_type>[^\r\n]+)",
            headers,
            flags=re.IGNORECASE,
        )
        return MultipartFile(
            filename=filename_match.group("filename"),
            content_type=content_type_match.group("content_type") if content_type_match else "",
            content=content,
        )

    raise AppError("INVALID_MULTIPART", "В multipart-запросе не найдено поле file.")
