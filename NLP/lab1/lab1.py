import argparse
import re
from itertools import pairwise
from pathlib import Path

from pymorphy3 import MorphAnalyzer
from razdel import sentenize, tokenize


WORD = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*")
HYPHENS = str.maketrans({"‐": "-", "‑": "-"})
CASES = {"gen1": "gent", "gen2": "gent", "acc2": "accs", "loc1": "loct", "loc2": "loct"}
FUNCTION_POS = {"PREP", "CONJ", "PRCL", "INTJ"}


def word_parses(word, morph):
    word = word.translate(HYPHENS)
    if not WORD.fullmatch(word):
        return []

    parses = morph.parse(word)
    if parses[0].tag.POS in FUNCTION_POS:
        return []

    return [
        parse for parse in parses
        if parse.tag.POS == "NOUN"
        or (parse.tag.POS == "ADJF" and "Apro" not in parse.tag and "Anum" not in parse.tag)
    ]


def genders(tag):
    if "ms-f" in tag:
        return {"masc", "femn"}
    return {tag.gender} if tag.gender else set()


def agree(left, right):
    left_case = CASES.get(left.case, left.case)
    right_case = CASES.get(right.case, right.case)
    if left_case is None or left_case != right_case:
        return False
    if left.number is None or left.number != right.number:
        return False

    # Во множественном числе формы прилагательных не различаются по роду.
    return left.number == "plur" or bool(genders(left) & genders(right))


def find_pairs(text):
    morph = MorphAnalyzer()
    for sentence in sentenize(text):
        parses = (word_parses(token.text, morph) for token in tokenize(sentence.text))
        for left_parses, right_parses in pairwise(parses):
            matches = (
                (left, right)
                for left in left_parses
                for right in right_parses
                if agree(left.tag, right.tag)
            )
            best = max(matches, key=lambda pair: pair[0].score * pair[1].score, default=None)
            if best is not None:
                left, right = best
                yield left.normal_form, right.normal_form


def main():
    parser = argparse.ArgumentParser(description="Поиск соседних согласованных слов")
    parser.add_argument("file", type=Path, nargs="?", default=Path(__file__).with_name("text.txt"))
    args = parser.parse_args()
    try:
        text = args.file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        parser.error(f"Не удалось прочитать файл {args.file}: {error}")

    for left, right in find_pairs(text):
        print(left, right)


if __name__ == "__main__":
    main()
