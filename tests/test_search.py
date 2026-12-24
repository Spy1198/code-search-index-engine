from src.index import InvertedIndex
from src.query import QueryEngine
from src.tokenizer import CodeTokenizer


def make_index(files):
    """Index a dict of { file_path: text }."""
    index = InvertedIndex()
    for file_path, text in files.items():
        index.add_file(file_path, CodeTokenizer().tokenize(text))
    return index


def search_index(index, query):
    """Returns { file_path: [(line, column), ...] } for the exact phrase matches."""
    results = QueryEngine(index, CodeTokenizer()).search(query)
    return {result.file_path: result.matches for result in results if result.is_phrase}


def search(code, query):
    """Index one small file and return its matches as [(line, column), ...]."""
    return search_index(make_index({"file.py": code}), query).get("file.py", [])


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


# --- Bug 4: real columns ---

def test_column_is_the_real_column_in_the_line():
    assert search("    x = foo", "foo") == [(1, 9)]


def test_a_form_feed_character_does_not_start_a_new_line():
    # Some old source files contain \f. Text editors do not count it as a new line.
    assert search("a\f\nfoo", "foo") == [(2, 1)]


# --- Bug 5: remove_file ---

class NoScanDict(dict):
    """A dict that fails the test if anyone loops over all of it."""

    def __iter__(self):
        raise AssertionError("scanned every word in the index")

    keys = values = items = __iter__


def test_remove_file_does_not_scan_the_whole_index():
    index = make_index({"a.py": "shared apple", "b.py": "shared banana"})
    index.registry = NoScanDict(index.registry)

    index.remove_file("a.py")

    assert search_index(index, "shared") == {"b.py": [(1, 1)]}
    assert "apple" not in index.registry
    assert "banana" in index.registry


def test_removing_an_unknown_file_does_nothing():
    InvertedIndex().remove_file("missing.py")


def test_adding_a_file_again_replaces_its_old_words():
    index = make_index({"a.py": "old"})
    index.add_file("a.py", CodeTokenizer().tokenize("new"))
    assert search_index(index, "old") == {}
    assert search_index(index, "new") == {"a.py": [(1, 1)]}
