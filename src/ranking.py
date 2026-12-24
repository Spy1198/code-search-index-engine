import math
from typing import List

from src.index import InvertedIndex

K1 = 1.2  # how quickly repeating a word stops helping
B = 0.75  # how much long files are held back: 0 is not at all, 1 is fully


def bm25(words: List[str], file_path: str, index: InvertedIndex) -> float:
    """Scores how well a file fits the query words. A higher score is better."""
    number_of_files = len(index.file_lengths)
    average_length = index.total_words / number_of_files
    # 1 for a file of average length, more than 1 for a longer one
    length_factor = 1 - B + B * index.file_lengths[file_path] / average_length

    score = 0.0
    for word in words:
        files_with_word = index.registry.get(word, {})
        count = len(files_with_word.get(file_path, []))
        # A word found in few files tells us more than a word found everywhere
        rarity = math.log(
            1 + (number_of_files - len(files_with_word) + 0.5) / (len(files_with_word) + 0.5)
        )
        # Grows with count, but more and more slowly: it never reaches K1 + 1
        frequency = count * (K1 + 1) / (count + K1 * length_factor)
        score += rarity * frequency
    return score
