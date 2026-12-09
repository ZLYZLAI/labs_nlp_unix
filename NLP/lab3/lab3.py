import argparse
import re

import torch
from torch.nn import functional as F
from transformers import BertForMaskedLM, BertTokenizer


MODEL_NAME = "ai-forever/ruBert-base"
TARGET_WORDS = ("сессия", "ужас")
EXAMPLE = "И тут начинается [MASK], потому что впереди пять экзаменов подряд."
TOP_K = 10


def predict_words(sentence, tokenizer, model):
    inputs = tokenizer(sentence, return_tensors="pt")
    mask_positions = torch.where(inputs["input_ids"][0] == tokenizer.mask_token_id)[0]
    if mask_positions.numel() != 1:
        raise ValueError("В предложении должна быть ровно одна маска [MASK].")
    if inputs["input_ids"].shape[1] > model.config.max_position_embeddings:
        raise ValueError("Предложение слишком длинное для модели BERT.")

    with torch.inference_mode():
        logits = model(**inputs).logits[0, mask_positions.item()]
        probabilities = F.softmax(logits, dim=-1)

    # Оставляем русские слова из одного токена, без пунктуации и частей слов
    words = {
        token_id: token
        for token, token_id in tokenizer.get_vocab().items()
        if re.fullmatch(r"[А-Яа-яЁё]+", token)
    }
    word_ids = list(words)
    top = torch.topk(probabilities[word_ids], TOP_K)
    return [
        (words[word_ids[index]], probability)
        for index, probability in zip(top.indices.tolist(), top.values.tolist())
    ]


def main():
    parser = argparse.ArgumentParser(
        description="Подстановка русских слов на место [MASK] с помощью BERT."
    )
    parser.add_argument(
        "sentence", nargs="?", default=EXAMPLE, help="предложение с одной маской [MASK]"
    )
    parser.add_argument("--model-path", default=MODEL_NAME, help="каталог со скачанной моделью")
    args = parser.parse_args()

    if args.sentence.count("[MASK]") != 1:
        parser.error("В предложении должна быть ровно одна маска [MASK].")

    tokenizer = BertTokenizer.from_pretrained(args.model_path, do_lower_case=False)
    model = BertForMaskedLM.from_pretrained(args.model_path).eval()
    try:
        predictions = predict_words(args.sentence, tokenizer, model)
    except ValueError as error:
        parser.error(str(error))

    print(f"Предложение: {args.sentence}\n")
    for rank, (word, probability) in enumerate(predictions, 1):
        marker = " ← заданное слово" if word in TARGET_WORDS else ""
        print(f"{rank:2}. {word:<20} {probability:8.4%}{marker}")

    ranks = {word: rank for rank, (word, _) in enumerate(predictions, 1)}
    print()
    for word in TARGET_WORDS:
        result = f"место {ranks[word]}" if word in ranks else "вне первой десятки"
        print(f"«{word}» — {result}")


if __name__ == "__main__":
    main()
