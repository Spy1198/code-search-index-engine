import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from main import main


@pytest.fixture
def project(tmp_path):
    """A small folder with two code files."""
    (tmp_path / "db.py").write_text("def open_database():\n    pass\n")
    (tmp_path / "web.py").write_text("class HTTPServer:\n    pass\n")
    return tmp_path


def run(capsys, *arguments):
    """Runs one command and returns what it printed."""
    main([str(argument) for argument in arguments])
    return capsys.readouterr().out


def index(capsys, folder):
    return run(capsys, "index", folder)


def search(capsys, folder, query):
    return run(capsys, "search", query, "--in", folder)


def test_index_then_search(project, capsys):
    assert "2 indexed, 0 unchanged, 0 removed, 0 skipped" in index(capsys, project)
    assert "db.py:1:5: def open_database():" in search(capsys, project, "open database")


def test_search_works_without_quotes_and_from_the_current_folder(project, capsys, monkeypatch):
    index(capsys, project)
    monkeypatch.chdir(project)
    assert "web.py:1:7: class HTTPServer:" in run(capsys, "search", "http", "server")


def test_search_with_no_match_says_so(project, capsys):
    index(capsys, project)
    assert "No files contain all of these words: banana" in search(capsys, project, "banana")


# --- Re-indexing ---

def test_unchanged_files_are_skipped(project, capsys):
    index(capsys, project)
    assert "0 indexed, 2 unchanged" in index(capsys, project)
    assert "db.py:1:5" in search(capsys, project, "open database")


def test_a_changed_file_is_indexed_again(project, capsys):
    index(capsys, project)
    (project / "db.py").write_text("def close_everything():\n    pass\n")
    assert "1 indexed, 1 unchanged" in index(capsys, project)
    assert "No files contain" in search(capsys, project, "open database")
    assert "db.py:1:5" in search(capsys, project, "close everything")


def test_a_change_that_keeps_the_same_size_is_noticed(project, capsys):
    index(capsys, project)
    (project / "db.py").write_text("def shut_database():\n    pass\n")
    os.utime(project / "db.py", (1, 1))  # make sure the modified time differs
    assert "1 indexed, 1 unchanged" in index(capsys, project)


def test_a_deleted_file_disappears_from_results(project, capsys):
    index(capsys, project)
    (project / "db.py").unlink()
    assert "1 removed" in index(capsys, project)
    assert "No files contain" in search(capsys, project, "open database")


def test_a_text_file_that_becomes_binary_disappears(project, capsys):
    index(capsys, project)
    (project / "db.py").write_bytes(b"open database\0")
    assert "1 removed, 1 skipped" in index(capsys, project)
    assert "No files contain" in search(capsys, project, "open database")


# --- Files and folders that are skipped ---

def test_a_binary_file_is_skipped(project, capsys):
    (project / "photo.bin").write_bytes(b"secretword\0\1\2")
    assert "2 indexed, 0 unchanged, 0 removed, 1 skipped" in index(capsys, project)
    assert "No files contain" in search(capsys, project, "secretword")


def test_a_very_large_file_is_skipped(project, capsys):
    (project / "big.txt").write_text("secretword " * 100_000)
    assert "1 skipped" in index(capsys, project)
    assert "No files contain" in search(capsys, project, "secretword")


@pytest.mark.parametrize("name", [".git", ".venv", "node_modules", ".codesearch"])
def test_some_folders_are_skipped(project, capsys, name):
    (project / "inner" / name).mkdir(parents=True)
    (project / "inner" / name / "file.py").write_text("secretword")
    index(capsys, project)
    assert "No files contain" in search(capsys, project, "secretword")


def test_a_link_is_skipped(project, capsys):
    (project / "broken_link.py").symlink_to(project / "missing.py")
    assert "2 indexed, 0 unchanged, 0 removed, 1 skipped" in index(capsys, project)


def test_a_file_that_is_not_valid_utf8_does_not_crash(project, capsys):
    (project / "old.py").write_bytes(b"name = 'caf\xe9'\nlatin_word = 1\n")
    assert "3 indexed" in index(capsys, project)
    assert "old.py:2:1: latin_word = 1" in search(capsys, project, "latin word")
    assert "old.py:1:1: name = 'caf\ufffd'" in search(capsys, project, "name")


# --- Ranking and how much is shown ---

def test_the_two_groups_are_labelled(project, capsys):
    (project / "other.py").write_text("database = open\n")
    index(capsys, project)
    output = search(capsys, project, "open database")
    assert output.index("Exact matches (1)") < output.index("db.py:1:5")
    assert output.index("db.py:1:5") < output.index("All the words, but not together (1)")
    assert output.index("All the words, but not together (1)") < output.index("other.py:1:1")


def test_ten_files_are_shown_unless_we_ask_for_another_number(tmp_path, capsys):
    for number in range(12):
        (tmp_path / f"file{number}.py").write_text("banana")
    index(capsys, tmp_path)
    output = search(capsys, tmp_path, "banana")
    assert output.count(": banana") == 10
    assert "Showing 10 of 12 files" in output
    assert run(capsys, "search", "banana", "--in", tmp_path, "--files", 3).count(": banana") == 3
    everything = run(capsys, "search", "banana", "--in", tmp_path, "--files", 100)
    assert everything.count(": banana") == 12
    assert "Showing" not in everything


def test_only_the_first_lines_of_a_file_are_shown(tmp_path, capsys):
    (tmp_path / "many.py").write_text("banana\n" * 8)
    index(capsys, tmp_path)
    output = search(capsys, tmp_path, "banana")
    assert output.count(": banana") == 5
    assert "many.py: 3 more" in output
    assert run(capsys, "search", "banana", "--in", tmp_path, "--lines", 8).count(": banana") == 8


@pytest.mark.parametrize("number", ["0", "-1", "many"])
def test_the_number_of_files_must_be_positive(project, number):
    with pytest.raises(SystemExit):
        main(["search", "database", "--in", str(project), "--files", number])


# --- The saved index ---

def test_the_index_folder_hides_itself_from_git(project, capsys):
    index(capsys, project)
    assert (project / ".codesearch" / ".gitignore").read_text() == "*\n"


def test_the_index_can_be_saved_somewhere_else(project, capsys, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    run(capsys, "index", project, "--index-in", other)
    assert not (project / ".codesearch").exists()
    assert "db.py:1:5" in search(capsys, other, "open database")


def test_an_index_of_another_folder_is_not_reused(project, capsys, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    (other / "new.py").write_text("banana")
    index(capsys, project)
    run(capsys, "index", other, "--index-in", project)
    assert "No files contain" in search(capsys, project, "open database")
    assert "new.py:1:1: banana" in search(capsys, project, "banana")


def test_search_says_when_a_file_changed_after_indexing(project, capsys):
    index(capsys, project)
    (project / "db.py").write_text("")
    assert "db.py: changed since it was indexed" in search(capsys, project, "open database")


# --- Clear error messages ---

def test_searching_from_the_wrong_folder_shows_the_commands_to_run(tmp_path, monkeypatch):
    folder = tmp_path / "my project"  # the space checks that names are quoted
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setattr("sys.argv", ["main.py"])
    with pytest.raises(SystemExit) as error:
        main(["search", "http", "server"])
    message = str(error.value)
    assert f"No index found in {folder}" in message
    assert "python main.py search 'http server' --in <folder>" in message
    assert f"python main.py index '{folder}'" in message


def test_searching_in_a_missing_folder_gives_a_clear_message(project):
    with pytest.raises(SystemExit, match="Not a folder"):
        main(["search", "database", "--in", str(project / "missing")])


@pytest.mark.parametrize("bad_content", ["not json", "[]", json.dumps({"version": -1})])
def test_a_damaged_index_gives_a_clear_message_and_can_be_rebuilt(project, capsys, bad_content):
    index(capsys, project)
    (project / ".codesearch" / "index.json").write_text(bad_content)
    with pytest.raises(SystemExit, match="cannot be read(.|\n)* index "):
        main(["search", "database", "--in", str(project)])
    assert "2 indexed" in index(capsys, project)


def test_indexing_a_missing_folder_gives_a_clear_message(project):
    with pytest.raises(SystemExit, match="Not a folder"):
        main(["index", str(project / "missing")])


def test_a_query_without_words_gives_a_clear_message(project, capsys):
    index(capsys, project)
    with pytest.raises(SystemExit, match="no words"):
        search(capsys, project, "()")


def test_a_reader_that_stops_early_causes_no_error(project, capsys):
    (project / "many.py").write_text("word\n" * 50_000)
    index(capsys, project)
    main_file = Path(__file__).parent.parent / "main.py"
    process = subprocess.Popen(
        [sys.executable, main_file, "search", "word", "--in", project, "--lines", "50000"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    process.stdout.readline()
    process.stdout.close()  # this is what "| head -1" does
    errors = process.stderr.read()
    process.stderr.close()
    assert process.wait() == 0
    assert errors == b""
