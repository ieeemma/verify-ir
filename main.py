from parse import parse
from check import Check

with open("example", "r") as f:
    ir = parse(f.read())
    Check.check(ir)
