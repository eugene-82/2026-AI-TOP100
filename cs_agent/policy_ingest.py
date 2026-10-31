"""Offline source extraction helpers. No network, macros, or document execution."""

import hashlib
import re
import stat
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_extract(
    archive, destination, allowed_suffixes=(".pdf", ".xlsx"), max_total_bytes=25_000_000
):
    """Preflight the entire archive before writing only regular PDF/XLSX members."""
    destination = Path(destination).resolve()
    planned, seen = [], set()
    with ZipFile(archive) as zipped:
        infos = zipped.infolist()
        if len(infos) > 100 or sum(i.file_size for i in infos) > max_total_bytes:
            raise ValueError("Archive exceeds extraction limits")
        for info in infos:
            # ZipInfo normalizes Windows backslashes and truncates NUL in filename;
            # inspect the archive's original string before trusting that projection.
            name = info.orig_filename
            path = PurePosixPath(name)
            if (
                not name
                or "\\" in name
                or path.is_absolute()
                or any(p in ("..", ".", "") for p in name.split("/"))
                or any(re.search(r'[<>:"|?*\x00-\x1f]', p) for p in path.parts)
                or any(p.endswith((".", " ")) for p in path.parts)
                or any(
                    re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", p, re.I)
                    for p in path.parts
                )
                or info.flag_bits & 1
                or info.is_dir()
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                or path.suffix.lower() not in allowed_suffixes
                or info.file_size > 15_000_000
                or info.file_size / max(info.compress_size, 1) > 200
                or name.casefold() in seen
            ):
                raise ValueError("Unsafe archive member: " + name)
            target = (destination / Path(*path.parts)).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("Archive path escapes destination")
            if target.exists() and (
                not target.is_file()
                or sha256(target) != hashlib.sha256(zipped.read(info)).hexdigest()
            ):
                raise ValueError("Refusing to replace an existing different file")
            seen.add(name.casefold())
            planned.append((info, target))
        inventory = []
        for info, target in planned:
            content = zipped.read(info)  # CRC is checked by zipfile.
            if len(content) != info.file_size:
                raise ValueError("Archive size mismatch")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                with target.open("xb") as output:
                    output.write(content)
            inventory.append(
                {
                    "member": info.filename,
                    "bytes": len(content),
                    "sha256": sha256(target),
                }
            )
    return inventory
