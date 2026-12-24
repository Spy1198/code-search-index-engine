import subprocess
import sys
from pathlib import Path

from main import TextEditorIndexEngine
from src.index import InvertedIndex

PROJECT_FOLDER = Path(__file__).parent.parent


def search(code, query):
    """Index one small file and return its matches as [(line, column), ...]."""
    engine = TextEditorIndexEngine()
    engine.save_and_index_file("file.py", code)
    return engine.query_engine.phrase_search(query).get("file.py", [])


# --- Bug 1: word order ---

def test_words_in_the_right_order_match():
    assert search("database_connection", "database connection") == [(1, 1)]


def test_words_in_the_wrong_order_do_not_match():
    assert search("database_connection", "connection database") == []


def test_one_word_cannot_match_twice():
    assert search("user", "user user") == []


def test_words_with_another_word_between_them_do_not_match():
    assert search("get_big_name", "get name") == []


def test_a_phrase_does_not_continue_on_the_next_line():
    assert search("database\nconnection", "database connection") == []


# --- Bug 2: splitting names into words ---

def test_capital_letters_are_split_from_the_next_word():
    assert search("class HTTPServer:", "http server") == [(1, 7)]


def test_camel_case_is_split():
    assert search("getUserName2", "user name 2") == [(1, 4)]


def test_accented_letters_stay_inside_their_word():
    assert search("naïve_café = 1", "café") == [(1, 7)]


# --- Bug 3: queries must be split the same way as code ---

def test_query_can_be_pasted_from_code():
    code = "def init_database_connection():"
    assert search(code, "init_database_connection()") == [(1, 5)]


def test_query_without_any_words_finds_nothing():
    assert search("x = ()", "()") == []


# --- Bug 4: main.py ran everything twice ---

def test_main_runs_each_search_once():
    result = subprocess.run(
        [sys.executable, "main.py"],
        cwd=PROJECT_FOLDER, capture_output=True, encoding="utf-8", check=True,
    )
    assert result.stdout.count("phrase: 'database connection'") == 1


# --- Bug 5: real columns ---

def test_column_is_the_real_column_in_the_line():
    assert search("    x = foo", "foo") == [(1, 9)]


# --- Bug 6: remove_file ---

class NoScanDict(dict):
    """A dict that fails the test if anyone loops over all of it."""

    def __iter__(self):
        raise AssertionError("scanned every word in the index")

    keys = values = items = __iter__


def test_remove_file_does_not_scan_the_whole_index():
    engine = TextEditorIndexEngine()
    engine.save_and_index_file("a.py", "shared apple")
    engine.save_and_index_file("b.py", "shared banana")
    engine.index.registry = NoScanDict(engine.index.registry)

    engine.index.remove_file("a.py")

    assert engine.query_engine.phrase_search("shared") == {"b.py": [(1, 1)]}
    assert "apple" not in engine.index.registry
    assert "banana" in engine.index.registry


def test_removing_an_unknown_file_does_nothing():
    InvertedIndex().remove_file("missing.py")


def test_saving_a_file_again_replaces_its_old_words():
    engine = TextEditorIndexEngine()
    engine.save_and_index_file("a.py", "old")
    engine.save_and_index_file("a.py", "new")
    assert engine.query_engine.phrase_search("old") == {}
    assert engine.query_engine.phrase_search("new") == {"a.py": [(1, 1)]}
