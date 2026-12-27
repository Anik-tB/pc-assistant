import os

import pytest

from modules.file_tools import FileTools
from modules.tools import ToolError


@pytest.fixture
def files(config):
    trash = []
    tools = FileTools(config, trash=trash.append)
    tools.trash = trash
    return tools


def test_find(files, home):
    for name in ("a.pdf", "B.PDF", "report-2026.txt", "Downloads/c.pdf", "node_modules/d.pdf"):
        (home / name).parent.mkdir(exist_ok=True)
        (home / name).touch()
    assert len(files.find(extension=".pdf")["files"]) == 3
    assert len(files.find(name="REPORT")["files"]) == 1
    assert len(files.find(name="?.pdf", path="Downloads")["files"]) == 1
    files.max_results = 2
    assert files.find(extension="pdf")["message"].startswith("Found more than 2")
    with pytest.raises(ToolError):
        files.find()


def test_only_allowed_folders(files, home, tmp_path):
    (tmp_path / "outside.txt").write_text("x")
    os.symlink(tmp_path, home / "link")
    for path in ("/etc/passwd", "../outside.txt", "link/outside.txt", str(home) + "-other"):
        with pytest.raises(ToolError, match="outside"):
            files.read(path)


def test_private_files_stay_private(files, home):
    (home / ".ssh").mkdir()
    for name in (".ssh/id_rsa", ".env", ".env.local", "server.key", "my.kdbx"):
        (home / name).write_text("secret")
        with pytest.raises(ToolError, match="private"):
            files.read(name)
        with pytest.raises(ToolError, match="private"):
            files.delete(name)
    assert files.find(name="*")["files"] == []


def test_delete_goes_to_the_trash(files, home):
    (home / "old.txt").touch()
    files.delete("old.txt")
    assert files.trash == [str(home / "old.txt")] and (home / "old.txt").exists()
    for path in ("", ".", str(home)):
        with pytest.raises(ToolError, match="too important"):
            files.delete(path)


def test_tidy_overwrites_nothing(files, home):
    downloads = home / "Downloads"
    (downloads / "Pictures").mkdir()
    (downloads / "Pictures/a.jpg").write_text("old")
    for name in ("a.jpg", "b.pdf", "c.unknown", ".hidden.pdf"):
        (downloads / name).write_text("new")
    assert files.tidy("Downloads")["moved"] == {"Pictures": 1, "Documents": 1}
    assert (downloads / "Pictures/a.jpg").read_text() == "old" and (downloads / "Pictures/a (1).jpg").read_text() == "new"
    assert (downloads / "c.unknown").exists() and (downloads / ".hidden.pdf").exists()
    with pytest.raises(ToolError):
        files.tidy(str(home))


def test_read_and_create(files, home):
    (home / "big.txt").write_text("é" * 30_000, encoding="utf-8")
    assert files.read("big.txt")["message"].endswith("[shortened]")
    (home / "picture.png").write_bytes(b"\x89PNG\0")
    with pytest.raises(ToolError, match="not a text"):
        files.read("picture.png")
    files.create_folder("new/one")
    assert (home / "new/one").is_dir()
    with pytest.raises(ToolError, match="exists"):
        files.create_folder("new/one")


def test_largest(files, home):
    (home / "Downloads/film").write_bytes(b"x" * 5000)
    (home / "small").write_bytes(b"x")
    assert [i["name"] for i in files.largest()["items"]] == ["Downloads", "small"]
