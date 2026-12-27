"""Finding and tidying files, only inside the allowed folders."""

import fnmatch
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .tools import ToolError

# Never shown or touched: keys and passwords
PRIVATE_NAMES = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store", ".netrc", ".pgpass",
                 ".git-credentials", ".npmrc", ".pypirc", "id_rsa", "id_ed25519", "keyrings", ".mozilla", ".thunderbird"}
PRIVATE_ENDINGS = (".pem", ".key", ".pfx", ".p12", ".kdbx", ".keystore", ".jks")

KINDS = {
    "Pictures": "jpg jpeg png gif webp bmp svg heic tiff raw",
    "Videos": "mp4 mkv mov avi webm m4v",
    "Music": "mp3 flac wav ogg m4a aac opus",
    "Documents": "pdf doc docx odt rtf txt md epub xls xlsx ods csv ppt pptx odp",
    "Archives": "zip rar 7z tar gz bz2 xz zst",
    "Programs": "exe msi deb rpm appimage dmg pkg iso apk",
}
KIND_OF = {ending: kind for kind, endings in KINDS.items() for ending in endings.split()}


def is_private(path: Path) -> bool:
    name = path.name.lower()
    return (any(part.lower() in PRIVATE_NAMES for part in path.parts) or name.endswith(PRIVATE_ENDINGS)
            or name == ".env" or name.startswith(".env."))


class FileTools:
    def __init__(self, config: Dict[str, Any], trash: Optional[Callable[[str], None]] = None) -> None:
        files = config["files"]
        self.allowed = [Path(p).expanduser().resolve() for p in files["allowed_dirs"]]
        self.excluded = set(files["excluded_dirs"])
        self.max_results = int(files["max_results"])
        self.data = Path(config["data_dir"]).resolve()
        self._trash = trash

    def resolve(self, given: Optional[str], must_exist: bool = True) -> Path:
        """Follows links first, so that a link cannot lead out of the allowed folders."""
        if not self.allowed:
            raise ToolError("No folder is allowed in the settings (files.allowed_dirs)")
        path = Path(given).expanduser() if given else self.allowed[0]
        if not path.is_absolute():
            path = self.allowed[0] / path
        path = path.resolve()
        if not any(path == root or root in path.parents for root in self.allowed):
            raise ToolError(f"{path} is outside the allowed folders")
        if is_private(path) or path == self.data or self.data in path.parents:
            raise ToolError(f"{path} is private")
        if must_exist and not path.exists():
            raise ToolError(f"{path} does not exist")
        return path

    def _walk(self, root: Path):
        for folder, names, files in os.walk(root):
            names[:] = sorted(n for n in names if n not in self.excluded and n.lower() not in PRIVATE_NAMES
                              and Path(folder, n) != self.data)
            yield Path(folder), files

    def find(self, name: str = "", extension: str = "", path: str = "") -> Dict[str, Any]:
        if not name and not extension:
            raise ToolError("Say a name or an ending to search for")
        root = self.resolve(path)
        ending = f".{extension.lower().lstrip('.*')}" if extension else ""
        pattern = name.lower() if any(c in name for c in "*?[") else f"*{name.lower()}*"
        found: List[Dict[str, Any]] = []
        more = False
        for folder, files in self._walk(root):
            for file in files:
                low = file.lower()
                full = folder / file
                if not low.endswith(ending) or not fnmatch.fnmatchcase(low, pattern) or is_private(full):
                    continue
                if len(found) >= self.max_results:
                    more = True
                    break
                try:
                    stat = full.lstat()
                except OSError:
                    continue
                found.append({"path": str(full), "size_mb": round(stat.st_size / 1024 ** 2, 2), "modified": int(stat.st_mtime)})
            if more:
                break
        count = f"more than {len(found)}" if more else str(len(found))
        lines = "\n".join(f["path"] for f in found[:20])
        return {"message": f"Found {count} files" + (f":\n{lines}" if lines else ""), "files": found}

    def largest(self, path: str = "") -> Dict[str, Any]:
        root = self.resolve(path)
        sizes: Dict[str, int] = {}
        for folder, files in self._walk(root):
            parts = folder.relative_to(root).parts
            for file in files:
                try:
                    size = (folder / file).lstat().st_size
                except OSError:
                    continue
                key = parts[0] if parts else file
                sizes[key] = sizes.get(key, 0) + size
        top = sorted(sizes.items(), key=lambda s: s[1], reverse=True)[:12]
        return {"message": f"Largest in {root}:\n" + "\n".join(f"{size / 1024 ** 3:8.2f} GB  {name}" for name, size in top),
                "items": [{"name": n, "bytes": s} for n, s in top]}

    def read(self, path: str) -> Dict[str, Any]:
        file = self.resolve(path)
        if not file.is_file():
            raise ToolError(f"{file} is not a file")
        with file.open("rb") as handle:
            data = handle.read(20_001)
        if b"\0" in data:
            raise ToolError(f"{file.name} is not a text file")
        text = data[:20_000].decode("utf-8", errors="replace")
        return {"message": text + ("\n[shortened]" if len(data) > 20_000 else "")}

    def create_folder(self, path: str) -> str:
        folder = self.resolve(path, must_exist=False)
        if folder.exists():
            raise ToolError(f"{folder} exists already")
        folder.mkdir(parents=True)
        return f"Created {folder}"

    def delete(self, path: str) -> str:
        """Into the trash, never for good."""
        target = self.resolve(path)
        if target in self.allowed or any(target in root.parents for root in self.allowed) or target in self.data.parents:
            raise ToolError(f"{target} is too important to delete")
        if self._trash is None:
            from send2trash import send2trash
            self._trash = send2trash
        self._trash(str(target))
        return f"Moved {target} to the trash"

    def tidy(self, path: str) -> Dict[str, Any]:
        """Sorts the files directly in a folder into Pictures, Documents, ..."""
        root = self.resolve(path)
        if not root.is_dir():
            raise ToolError(f"{root} is not a folder")
        if root in self.allowed:
            raise ToolError("Choose a folder such as Downloads, not the whole allowed folder")
        moved: Dict[str, int] = {}
        for file in sorted(root.iterdir()):
            kind = KIND_OF.get(file.suffix.lower().lstrip("."))
            if not kind or file.is_symlink() or not file.is_file() or file.name.startswith("."):
                continue
            target = root / kind / file.name
            target.parent.mkdir(exist_ok=True)
            number = 1
            while target.exists():
                target = root / kind / f"{file.stem} ({number}){file.suffix}"
                number += 1
            shutil.move(str(file), str(target))
            moved[kind] = moved.get(kind, 0) + 1
        if not moved:
            return {"message": f"Nothing to tidy in {root}"}
        return {"message": f"Tidied {root}: " + ", ".join(f"{n} to {k}" for k, n in moved.items()), "moved": moved}
