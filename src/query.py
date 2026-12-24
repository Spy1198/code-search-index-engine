from typing import List, NamedTuple, Tuple

from src.index import InvertedIndex
from src.ranking import bm25
from src.tokenizer import CodeTokenizer


class Result(NamedTuple):
    file_path: str
    is_phrase: bool  # True if the words appear next to each other, in order
    matches: List[Tuple[int, int]]  # the (line, column) of each place to show
    score: float


class QueryEngine:
    def __init__(self, index: InvertedIndex, tokenizer: CodeTokenizer):
        self.index = index
        self.tokenizer = tokenizer

    def search(self, query: str) -> List[Result]:
        """Finds the files that contain all the query words, best file first."""
        # Split the query exactly like the code was split
        words = [word for word, _, _, _ in self.tokenizer.tokenize(query)]
        if not words:
            return []

        # Start with the files that have the first word, then keep only
        # those that also have the second word, the third word, and so on
        files = set(self.index.registry.get(words[0], {}))
        for word in words[1:]:
            files &= set(self.index.registry.get(word, {}))

        results = []
        for file_path in files:
            matches = self._phrase_matches(words, file_path)
            is_phrase = bool(matches)
            if not is_phrase:
                matches = self._first_places(words, file_path)
            score = bm25(words, file_path, self.index)
            results.append(Result(file_path, is_phrase, matches, score))

        # Python sorts these from left to right: phrases first (False comes before
        # True), then the highest score, then the file name if the scores are equal
        results.sort(key=lambda result: (not result.is_phrase, -result.score, result.file_path))
        return results

    def _phrase_matches(self, words: List[str], file_path: str) -> List[Tuple[int, int]]:
        """Finds where the words appear next to each other, in order, on one line."""
        # For each query word, the set of (line, position) where it appears here
        spots_for_each_word = []
        for word in words:
            places = self.index.registry[word][file_path]
            spots_for_each_word.append({(line, position) for line, position, _ in places})

        matches = []
        for line, position, column in self.index.registry[words[0]][file_path]:
            # Word 0 is at `position`, so word 1 must be at position + 1, and so on
            if all(
                (line, position + i) in spots
                for i, spots in enumerate(spots_for_each_word)
            ):
                matches.append((line, column))
        return matches

    def _first_places(self, words: List[str], file_path: str) -> List[Tuple[int, int]]:
        """Finds the first place where each word appears."""
        places = set()
        for word in words:
            line, _, column = self.index.registry[word][file_path][0]
            places.add((line, column))
        return sorted(places)
