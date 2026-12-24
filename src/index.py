from typing import Dict, Iterable, List, Set, Tuple

# One place where a word appears: (line, position, column)
Place = Tuple[int, int, int]


class InvertedIndex:
    """Remembers, for every word, which files contain it and where."""

    def __init__(self):
        # { word: { file_path: [places] } }
        self.registry: Dict[str, Dict[str, List[Place]]] = {}
        # { file_path: {words in that file} }, so remove_file knows where to look
        self.words_in_file: Dict[str, Set[str]] = {}
        # How many words each file has, and all files together, for the ranking
        self.file_lengths: Dict[str, int] = {}
        self.total_words = 0

    def add_file(self, file_path: str, words: Iterable[Tuple[str, int, int, int]]) -> None:
        """Adds a file's words, replacing whatever was known about it before."""
        self.remove_file(file_path)
        for word, line, position, column in words:
            self.add_location(word, file_path, line, position, column)

    def add_location(self, word: str, file_path: str, line: int, position: int, column: int) -> None:
        """Records one place where a word appears."""
        if word not in self.registry:
            self.registry[word] = {}
        if file_path not in self.registry[word]:
            self.registry[word][file_path] = []
        self.registry[word][file_path].append((line, position, column))

        if file_path not in self.words_in_file:
            self.words_in_file[file_path] = set()
        self.words_in_file[file_path].add(word)

        self.file_lengths[file_path] = self.file_lengths.get(file_path, 0) + 1
        self.total_words += 1

    def remove_file(self, file_path: str) -> None:
        """Forgets a file, looking only at the words that file contains."""
        for word in self.words_in_file.pop(file_path, set()):
            del self.registry[word][file_path]
            # If no other file uses this word, forget the word too
            if not self.registry[word]:
                del self.registry[word]
        self.total_words -= self.file_lengths.pop(file_path, 0)
