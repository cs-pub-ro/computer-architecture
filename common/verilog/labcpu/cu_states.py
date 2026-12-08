"""Read LabCPU's named state constants and their Verilog case-item blocks."""

import re

NUMBER = r"(?:\d*'[sS]?[hHbBoOdD][0-9A-Fa-f_]+|\d[\d_]*)"


def number(literal):
    literal = literal.lower().replace("_", "")
    if "'" not in literal:
        return int(literal)
    digits = literal.split("'")[1].removeprefix("s")
    return int(digits[1:], {"b": 2, "o": 8, "d": 10, "h": 16}[digits[0]])


def read_states(source):
    # Mask comments and strings without moving the editor's character offsets.
    source = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"',
                    lambda m: re.sub(r"[^\n]", " ", m[0]), source)
    constants = re.findall(rf"\bl_p_state_(\w+)\s*=\s*({NUMBER})\s*[,;]", source)
    values = {name: number(value) for name, value in constants if name != "width"}
    blocks = {}
    label = rf"\bl_p_state_(\w+)\s*(?:\+\s*({NUMBER})\s*)?:\s*begin\b"
    depth = 0
    active = None
    for token in re.finditer(label + r"|\bbegin\b|\bend\b", source):
        if token[1] in values:
            address = values[token[1]] + (number(token[2]) if token[2] else 0)
            active = (address, token.start(), depth)
            depth += 1
        elif token[0] == "end":
            depth -= 1
            if active and active[2] == depth:
                address, start, _ = active
                blocks[address] = (start, token.end(), source.count("\n", 0, start) + 1)
                active = None
        else:
            depth += 1
    return values, blocks
