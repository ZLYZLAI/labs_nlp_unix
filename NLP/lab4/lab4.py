import argparse
import os
import re
from pathlib import Path

import torch
from pymorphy3 import MorphAnalyzer
from transformers import GPT2LMHeadModel, GPT2Tokenizer


MODEL_NAME = "ai-forever/rugpt3large_based_on_gpt2"
MODEL_REVISION = "29c569320be2e08f29757898ec3866413725acd7"
CACHED_MODEL = Path(__file__).resolve().parents[1] / ".cache" / MODEL_NAME.split("/")[-1]
TARGET_WORDS = ("диплом", "ужас")
# Выпускной подводит к первому слову, а то что этот момент страшный (надеюсь, не так будет) - ко второму слову. Результат получился, конечно, страшный
PROMPT = "Самый страшный момент на выпускном случился, когда декан вручил мне красный"
# Фиксируем seed, чтобы воспроизвести выборку
SEED = 43
NUM_SAMPLES = 16
CONTINUATION_TOKENS = 65
WORD = re.compile(r"\b[а-яё]+\b", re.IGNORECASE)


def load_tokenizer_and_model(model_name_or_path):
    revision = MODEL_REVISION if model_name_or_path == MODEL_NAME else None
    tokenizer = GPT2Tokenizer.from_pretrained(model_name_or_path, revision=revision)
    model = GPT2LMHeadModel.from_pretrained(model_name_or_path, revision=revision).eval()
    return tokenizer, model


def generate(
    model, tok, text, do_sample=True, max_length=100, repetition_penalty=5.0,
    top_k=5, top_p=0.95, temperature=1, num_beams=1, no_repeat_ngram_size=3,
    num_return_sequences=1,
):
    inputs = tok(text, return_tensors="pt").to(model.device)
    prompt_length = inputs["input_ids"].shape[1]
    if not prompt_length < max_length <= model.config.n_positions:
        raise ValueError(
            f"Максимальная длина должна быть больше длины промпта ({prompt_length}) "
            f"и не превышать размер контекста модели ({model.config.n_positions})."
        )

    sampling = dict(top_k=top_k, top_p=top_p, temperature=temperature) if do_sample else {}
    with torch.inference_mode():
        out = model.generate(
            **inputs,
            max_length=max_length,
            repetition_penalty=repetition_penalty,
            do_sample=do_sample,
            num_beams=num_beams,
            no_repeat_ngram_size=no_repeat_ngram_size,
            num_return_sequences=num_return_sequences,
            pad_token_id=model.config.pad_token_id,
            **sampling,
        )
    # Убираем токены промпта из результата model.generate
    return tok.batch_decode(out[:, prompt_length:], skip_special_tokens=True)


def get_forbidden_forms():
    # В промпте запрещены все словарные формы двух заданных слов
    morph = MorphAnalyzer()
    return {form.word for word in TARGET_WORDS for form in morph.parse(word)[0].lexeme}


def find_pair(prompt, continuation):
    first_target, second_target = TARGET_WORDS
    first = None
    # Ищем точные формы после промпта, учитывая границу слова на стыке текстов
    words = WORD.finditer(prompt + continuation, len(prompt))
    for position, match in enumerate(words, start=1):
        word = match.group()
        normalized = word.lower()
        if first is None and normalized == first_target:
            first = (position, word)
        elif first is not None and normalized == second_target:
            return first, (position, word)
    return None


def main():
    parser = argparse.ArgumentParser(description="Генерация продолжения текста с помощью RuGPT.")
    parser.add_argument("prompt", nargs="?", default=PROMPT, help="начало текста")
    parser.add_argument("--model-path", help="каталог с моделью или её имя на Hugging Face")
    args = parser.parse_args()

    if not args.prompt.strip():
        parser.error("Промпт не может быть пустым.")
    forbidden = sorted(get_forbidden_forms().intersection(WORD.findall(args.prompt.lower())))
    if forbidden:
        parser.error(f"В промпте найдены искомые словоформы ({', '.join(forbidden)}).")

    # Ограничиваем число потоков PyTorch на CPU на всякий случай
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model_path = args.model_path or MODEL_NAME
    if args.model_path is None and (CACHED_MODEL / "pytorch_model.bin").is_file():
        model_path = CACHED_MODEL
    tokenizer, model = load_tokenizer_and_model(model_path)
    torch.manual_seed(SEED)
    # max_length включает промпт и новые токены и ограничен контекстом модели
    max_length = min(
        len(tokenizer.encode(args.prompt)) + CONTINUATION_TOKENS, model.config.n_positions,
    )
    try:
        continuations = generate(
            model, tokenizer, args.prompt, max_length=max_length,
            repetition_penalty=1.1, top_k=20, top_p=0.95, temperature=0.85,
            num_return_sequences=NUM_SAMPLES,
        )
    except ValueError as error:
        parser.error(str(error))

    # Проверяем готовые варианты и берём первый с нужным порядком слов
    continuation = continuations[0]
    for variant, candidate in enumerate(continuations, start=1):
        pair = find_pair(args.prompt, candidate)
        if pair is not None:
            continuation = candidate
            break

    print(f"Модель {args.model_path or MODEL_NAME}")
    print(f"Промпт:\n{args.prompt}\n")
    print(f"Продолжение:\n{continuation.lstrip()}\n")
    if pair is None:
        print("Искомая пара в заданном порядке не найдена.")
        return

    print(f"Подошёл вариант {variant} из {len(continuations)} (seed = {SEED}).")
    for position, word in pair:
        print(f'"{word}" — слово № {position} в продолжении')
    print("Порядок слов соблюдён.")


if __name__ == "__main__":
    main()
