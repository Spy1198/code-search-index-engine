from typing import Dict, List, Tuple

from src.index import InvertedIndex
from src.tokenizer import CodeTokenizer


class QueryEngine:
    def __init__(self, index: InvertedIndex, tokenizer: CodeTokenizer):
        self.index = index
        self.tokenizer = tokenizer

    def phrase_search(self, phrase: str) -> Dict[str, List[Tuple[int, int]]]:
        """Finds the query words next to each other, in order, on one line.

        Returns { file_path: [(line, column) where each match starts] }.
        """
        # Split the query exactly like the code was split
        words = [word for word, _, _, _ in self.tokenizer.tokenize(phrase)]
        if not words:
            return {}

        results = {}
        for file_path in self.index.registry.get(words[0], {}):
            matches = self._matches_in_file(words, file_path)
            if matches:
                results[file_path] = matches
        return results

    def _matches_in_file(self, words: List[str], file_path: str) -> List[Tuple[int, int]]:
        # For each query word, the set of (line, position) where it appears here
        spots_for_each_word = []
        for word in words:
            places = self.index.registry.get(word, {}).get(file_path, [])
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
