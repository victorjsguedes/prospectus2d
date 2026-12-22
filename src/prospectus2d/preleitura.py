"""Amostragem e seleção explícita das colunas de entrada."""
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
import csv
import re
import shlex
import unicodedata

SEPARATORS = {"Tab": "\t", "Space": " ", "Comma": ",", "Semicolon": ";"}
ROLES = ("Distance", "Elevation", "Property")


def read_rows(path):
    with Path(path).open("rb") as source:
        for line_no, raw in enumerate(source, 1):
            try:
                line = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                line = raw.decode("cp1252")
            line = line.rstrip("\r\n")
            if line.strip() and not line.lstrip().startswith("#"):
                yield line_no, line


def split(line, sep):
    if sep == " ":
        lexer = shlex.shlex(line, posix=True)
        lexer.whitespace_split = True
        lexer.quotes = '"'
        lexer.commenters = ""
        lexer.escape = ""
        return list(lexer)
    return next(csv.reader([line], delimiter=sep, skipinitialspace=True))


def descriptor(line):
    # Espaços separam palavras; delimitadores consecutivos reservam uma coluna.
    result = []
    empty = True
    for token in re.findall(r'"(?:[^"]|"")*"|[^,;\s"]+|[,;\t]', line):
        if token in (",", ";", "\t"):
            if empty:
                result.append("")
            empty = True
        else:
            result.append(token.strip('"').replace('""', '"'))
            empty = False
    if empty:
        result.append("")
    return result


@dataclass(frozen=True)
class Mapping:
    sep: str
    header: bool
    columns: tuple
    block: tuple = (0, 1)


def numeric(s):
    try:
        float(s.replace(",", "."))
        return True
    except ValueError:
        return False


def guess_separator(rows):
    for sep in (";", "\t"):
        if sum(sep in row for _, row in rows) > len(rows)/2:
            return sep
    widths = {}
    for sep in (",", " "):
        sizes = Counter(len(split(s, sep)) for _, s in rows)
        widths[sep] = max((v for k,v in sizes.items() if k > 1), default=0)
    if widths[","] == widths[" "] and widths[" "]:
        # Decimal commas inside whitespace-delimited numeric columns.
        if any(all(numeric(v) for v in split(s, " ")) and len(split(s," ")) > 1
               and not re.search(r",\s", s) for _,s in rows):
            return " "
    return max(widths, key=widths.get)


def guess(rows, kind, *, depth=False):
    if not rows:
        raise ValueError("Empty file.")
    if kind == 2:
        first = descriptor(rows[0][1])
        header = not any(numeric(v) for v in first)
        coords = rows[1+int(header):]
        if not coords:
            raise ValueError("Missing coordinates after the NoData Polygon descriptor.")
        sep = guess_separator(coords[:6])
        data = split(coords[0][1], sep)
        desc = descriptor(rows[int(header)][1])
        numbers = [i for i, v in enumerate(desc) if numeric(v)]
        block = tuple((numbers + [0, 1])[:2])
        names = []
    else:
        sep = guess_separator(rows)
        first = split(rows[0][1], sep)
        header = not any(numeric(v) for v in first)
        data = split(rows[min(int(header), len(rows)-1)][1], sep)
        names = first if header else []
        block = (0, 1)
    count = 3 if kind == 0 else 2
    vertical = ("depth", "profund", "y") if depth else ("elev", "alt", "cota", "north", "y")
    keys = (("dist", "east", "x"), vertical,
            ("resist", "veloc", "prop", "rho", "z"))
    names = ["".join(c for c in unicodedata.normalize("NFD", name.casefold())
                     if not unicodedata.combining(c)) for name in names]
    numeric_columns = [i for i,v in enumerate(data) if numeric(v)]
    chosen = []
    for aliases in keys[:count]:
        options = [i for i,name in enumerate(names) if any(
            name == k or (len(k)>1 and name.startswith(k)) for k in aliases)]
        chosen.append(next((i for i in options+numeric_columns+list(range(max(count,len(data))))
                            if i not in chosen), 0))
    return Mapping(sep, header, tuple(chosen), block)


def sample(path):
    return list(islice(read_rows(path), 15))
