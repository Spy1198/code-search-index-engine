import re
from typing import Iterator, Tuple


class CodeTokenizer:
    """Splits code into small lowercase words: getUserName -> get, user, name."""

    # [^\W\d_A-Z] means "a letter that is not a capital A-Z". Unlike [a-z],
    # it also accepts accented letters such as é.
    WORD_REGEX = re.compile(
        r"[A-Z]+(?![^\W\d_A-Z])"   # capitals not followed by a small letter: HTTP
        r"|[A-Z]?[^\W\d_A-Z]+"     # an optional capital, then small letters: Server
        r"|\d+"                    # a number: 42
    )

    def tokenize(self, text: str) -> Iterator[Tuple[str, int, int, int]]:
        """Yields (word, line, position, column) for every word in the text.

        position counts words from 0: the 1st word is 0, the 2nd is 1, and so on.
        line and column start at 1, like in a text editor.
        """
        position = 0
        for line_number, line in enumerate(text.splitlines(), start=1):
            for match in self.WORD_REGEX.finditer(line):
                yield match.group().lower(), line_number, position, match.start() + 1
                position += 1
