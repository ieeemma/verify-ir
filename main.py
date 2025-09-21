from parse import parse
from check import Check, TypeError

with open("example", "r") as f:
    src = f.read()
    ir = parse(src)
    try:
        Check.check(ir)
    except TypeError as e:
        print(e.pretty(src))
        exit(1)
