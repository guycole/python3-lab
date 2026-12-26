#!/usr/bin/python
#
# Title:inherit.py
#
class InheritBase():
    def __init__(self):
        print("InheritBase initialized")

    def base_method(self):
        print("InheritBase method called")

class Derived(InheritBase):
    def __init__(self):
        super().__init__()
        print("Derived initialized")

    def derived_method(self):
        print("Derived method called")

class Solution:

    def execute(self) -> None:
        derived = Derived()
        derived.base_method()
        derived.derived_method()

if __name__ == '__main__':
    print("main")

    solution = Solution()
    solution.execute()

#;;; Local Variables: ***
#;;; mode:python ***
#;;; End: ***