import pytest

from src.index import InvertedIndex
from src.query import QueryEngine
from src.ranking import bm25
from src.tokenizer import CodeTokenizer


def make_index(files):
    index = InvertedIndex()
    for file_path, text in files.items():
        index.add_file(file_path, CodeTokenizer().tokenize(text))
    return index


def ranked_files(files, query):
    results = QueryEngine(make_index(files), CodeTokenizer()).search(query)
    return [result.file_path for result in results]


def test_bm25_gives_the_scores_worked_out_by_hand():
    # The settings are k1 = 1.2 and b = 0.75.
    # 3 files with 2, 4 and 6 words, so the average length is 4.
    index = make_index({
        "short.txt": "cat dog",
        "middle.txt": "cat cat dog bird",
        "long.txt": "dog dog dog dog dog dog",
    })
    # rarity(cat)  = ln(1 + (3 - 2 + 0.5) / (2 + 0.5)) = ln(1.6)    = 0.4700
    # rarity(bird) = ln(1 + (3 - 1 + 0.5) / (1 + 0.5)) = ln(2.6667) = 0.9808
    #
    # short.txt, query "cat": the word appears 1 time, the length is 2
    #   length_factor = 1 - 0.75 + 0.75 * 2 / 4       = 0.625
    #   frequency     = 1 * 2.2 / (1 + 1.2 * 0.625)   = 1.2571
    #   score         = 0.4700 * 1.2571               = 0.5909
    assert bm25(["cat"], "short.txt", index) == pytest.approx(0.5909, abs=0.0001)

    # middle.txt, query "cat bird": the length is 4, exactly average
    #   length_factor   = 1
    #   frequency(cat)  = 2 * 2.2 / (2 + 1.2)         = 1.375
    #   frequency(bird) = 1 * 2.2 / (1 + 1.2)         = 1
    #   score           = 0.4700 * 1.375 + 0.9808 * 1 = 1.6271
    assert bm25(["cat", "bird"], "middle.txt", index) == pytest.approx(1.6271, abs=0.0001)


def test_a_word_that_is_not_in_the_file_adds_nothing():
    index = make_index({"a.txt": "cat", "b.txt": "dog"})
    assert bm25(["dog"], "a.txt", index) == 0
    assert bm25(["missing"], "a.txt", index) == 0


def test_a_rare_word_counts_more_than_a_common_one():
    # Both files have both words and the same length. Only the counts differ.
    files = {
        "a_more_common.txt": "common common rare",
        "b_more_rare.txt": "common rare rare",
        "c.txt": "common",
        "d.txt": "common",
    }
    index = make_index(files)
    assert bm25(["rare"], "b_more_rare.txt", index) > bm25(["common"], "a_more_common.txt", index)
    # So the file with more of the rare word wins when we search for both
    words = ["common", "rare"]
    assert bm25(words, "b_more_rare.txt", index) > bm25(words, "a_more_common.txt", index)


def test_a_long_file_does_not_win_just_because_it_is_long():
    # The long file has the word more often, but it is mostly about other things
    files = {"a_long.txt": "cat cat " + "filler " * 200, "b_short.txt": "cat dog"}
    assert ranked_files(files, "cat") == ["b_short.txt", "a_long.txt"]


def test_exact_phrases_come_before_files_that_only_have_all_the_words():
    files = {
        "a_scattered.txt": "server http\n" * 20,
        "b_phrase.txt": "http server " + "filler " * 200,
        "c_one_word.txt": "http",
    }
    index = make_index(files)
    # By score alone, the scattered file would win
    words = ["http", "server"]
    assert bm25(words, "a_scattered.txt", index) > bm25(words, "b_phrase.txt", index)
    assert ranked_files(files, "http server") == ["b_phrase.txt", "a_scattered.txt"]


def test_bm25_also_orders_the_second_group():
    files = {
        "a_long.txt": "server http " + "filler " * 200,
        "b_short.txt": "server http",
    }
    assert ranked_files(files, "http server") == ["b_short.txt", "a_long.txt"]


def test_files_with_the_same_score_are_in_name_order():
    assert ranked_files({"b.txt": "cat", "a.txt": "cat"}, "cat") == ["a.txt", "b.txt"]


def test_without_a_phrase_we_show_where_each_word_first_appears():
    index = make_index({"a.txt": "server\nhttp\nserver http"})
    # Line 3 has the words in the wrong order, so this is not a phrase
    [result] = QueryEngine(index, CodeTokenizer()).search("http server")
    assert not result.is_phrase
    assert result.matches == [(1, 1), (2, 1)]


def test_removing_a_file_also_forgets_its_length():
    index = make_index({"a.txt": "cat dog", "b.txt": "cat"})
    index.remove_file("a.txt")
    assert index.file_lengths == {"b.txt": 1}
    assert index.total_words == 1
