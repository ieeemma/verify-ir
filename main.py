from pprint import pprint
from parse import parse

with open("example", "r") as f:
    ir = parse(f.read())
    pprint(ir)
