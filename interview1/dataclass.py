#!/usr/bin/python
#
# Title:dataclass.py
#
from dataclasses import dataclass

@dataclass
class Book:
    title: str
    author: str
    pages: int

class Solution:

    def execute(self) -> None:
        book = Book("Dune", "Frank Herbert", 611)
        print(book)
        print(book.title)
        print(book.author)
        print(book.pages)

if __name__ == '__main__':
    print("main")

    solution = Solution()
    solution.execute()

#;;; Local Variables: ***
#;;; mode:python ***
#;;; End: ***