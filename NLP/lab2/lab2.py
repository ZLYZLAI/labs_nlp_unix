import gensim


POSITIVE = ("комитет", "страх")
NEGATIVE = ("тон",)
TARGETS = ("комиссия", "ужас")
TOP_N = 10


def nearest_nouns(model):
    # метки существительных в модели
    positive = [f"{word}_NOUN" for word in POSITIVE]
    negative = [f"{word}_NOUN" for word in NEGATIVE]
    limit = min(20, len(model))

    while True:
        neighbors = model.most_similar(positive=positive, negative=negative, topn=limit)
        nouns = [
            (word.removesuffix("_NOUN"), score)
            for word, score in neighbors
            if word.endswith("_NOUN")
        ]
        if len(nouns) >= TOP_N:
            return nouns[:TOP_N]
        if limit == len(model):
            raise ValueError("В выдаче меньше десяти существительных")
        # берём больше соседей
        limit = min(limit * 2, len(model))


def main():
    model = gensim.models.KeyedVectors.load_word2vec_format("cbow.txt", binary=False)
    results = nearest_nouns(model)

    formula = " + ".join(POSITIVE) + "".join(f" − {word}" for word in NEGATIVE)
    print(formula)
    for rank, (word, score) in enumerate(results, 1):
        marker = "  (целевое слово)" if word in TARGETS else ""
        print(f"{rank:2d}. {word:<16} {score:.4f}{marker}")

    # проверяем обе цели
    found = {word for word, _ in results}
    missing = [word for word in TARGETS if word not in found]
    if missing:
        raise SystemExit(f"В десятку не попали: {', '.join(missing)}")
    print("Оба целевых слова вошли в десятку.")


if __name__ == "__main__":
    main()
