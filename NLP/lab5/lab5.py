# У нас тут подозрительная бабушка на скамейке
import argparse
from pathlib import Path

import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    GenerationConfig,
    LogitsProcessor,
    LogitsProcessorList,
    StoppingCriteria,
    StoppingCriteriaList,
)


MODEL_NAME = "ai-forever/rugpt3large_based_on_gpt2"
REVISION = "29c569320be2e08f29757898ec3866413725acd7"
LOCAL_MODEL = Path(__file__).resolve().parents[1] / ".cache" / MODEL_NAME.split("/")[-1]
PROMPTS = (
    "Почтальон сверил адрес на конверте и позвонил в дверь.",
    "За окном весь день шёл дождь, и сосед позвонил в дверь.",
    "Перед началом репетиции музыканты собрались в небольшом зале.",
)

# Сначала поощряем детали двора, затем лексику подозрений
PLACES = ("скамейке", "лавке", "подъезде", "подъезда", "дворе")
YARD = PLACES + ("соседи", "соседей", "кот", "сидела", "наблюдала")
SUSPICIONS = ("подозрительно", "подозрения", "шпион", "шпиона", "допрос", "пароль", "заговор", "нынче")
SUPPRESS = ("администрация", "граждане", "мероприятие", "постановление", "отчёт", "дедушка", "дедушкой")
OPENING_BONUS = 18.0
WORD_BONUS = 11.0
PENALTY = 5.0


def single_token_ids(tokenizer, words):
    # Берём целые однотокенные слова с начальным пробелом
    ids = [tokenizer.encode(" " + word, add_special_tokens=False) for word in words]
    return {sequence[0] for sequence in ids if len(sequence) == 1}


class GrannyLogitsProcessor(LogitsProcessor):
    def __init__(self, tokenizer, prompt_length, starts_sentence):
        self.prompt_length = prompt_length
        self.starts_sentence = starts_sentence
        self.granny = single_token_ids(tokenizer, ("Бабушка", "Старушка", "Бабуля"))
        self.yard = single_token_ids(tokenizer, YARD)
        self.places = single_token_ids(tokenizer, PLACES)
        self.suspicions = single_token_ids(tokenizer, SUSPICIONS)
        self.suppressed = sorted(single_token_ids(tokenizer, SUPPRESS))

    def __call__(self, input_ids, scores):
        for row, generated in enumerate(input_ids[:, self.prompt_length:].tolist()):
            # В начале продолжения даём заметный бонус слову "персонажа"
            if not generated and self.starts_sentence:
                scores[row, sorted(self.granny)] += OPENING_BONUS
                continue

            scores[row, self.suppressed] -= PENALTY
            # После слова из группы подозрений на несколько шагов убираем бонус
            if self.suspicions.intersection(generated[-5:]):
                continue

            used = set(generated)
            words = self.suspicions if used & self.places or len(generated) >= 12 else self.yard
            candidates = sorted(words - used)
            # Усиливаем словарное слово, если модель уже считает его допустимым продолжением
            logits = scores[row, candidates]
            plausible = logits >= scores[row].max() - 12
            scores[row, candidates] += WORD_BONUS * plausible
        return scores


class SentenceEnd(StoppingCriteria):
    def __init__(self, tokenizer, prompt_length):
        self.tokenizer = tokenizer
        self.prompt_length = prompt_length

    def __call__(self, input_ids, scores, **kwargs):
        generated = input_ids[:, self.prompt_length:]
        if generated.shape[1] < 28:
            return torch.zeros(input_ids.shape[0], dtype=torch.bool, device=input_ids.device)
        texts = self.tokenizer.batch_decode(generated.tolist(), skip_special_tokens=True)
        finished = [text.rstrip().endswith((".", "!", "?", "…", ".»", "!»", "?»")) for text in texts]
        return torch.tensor(finished, device=input_ids.device)


def check(tokenizer):
    # Проверяем изменение логита на нулевом векторе, без весов модели
    processor = GrannyLogitsProcessor(tokenizer, prompt_length=1, starts_sentence=True)
    bench, = single_token_ids(tokenizer, ("скамейке",))
    blank = torch.zeros(1, len(tokenizer))
    for word, context, expected in (
        ("Бабушка", [0], OPENING_BONUS),
        ("скамейке", [0, 1], WORD_BONUS),
        ("шпион", [0, bench], WORD_BONUS),
        ("мероприятие", [0, 1], -PENALTY),
    ):
        token, = tokenizer.encode(" " + word, add_special_tokens=False)
        result = processor(torch.tensor([context]), blank.clone())
        delta = result[0, token].item()
        torch.testing.assert_close(delta, expected)
        print(f"{word}: {delta:+g}")
    print("Проверка пройдена.")


def main():
    parser = argparse.ArgumentParser(description="Бабушка у подъезда")
    parser.add_argument("--prompt", help="одно начало для обоих продолжений")
    parser.add_argument("--model-path", help="папка модели или её имя на Hugging Face")
    parser.add_argument("--tokens", type=int, default=60, help="максимум новых токенов")
    parser.add_argument("--check", action="store_true", help="проверить логиты без весов модели")
    args = parser.parse_args()
    if args.tokens < 1 or (args.prompt is not None and not args.prompt.strip()):
        parser.error("Нужен непустой промпт и положительное число токенов")

    cached = LOCAL_MODEL / "pytorch_model.bin"
    source = args.model_path or (str(LOCAL_MODEL) if cached.is_file() else MODEL_NAME)
    revision = REVISION if source == MODEL_NAME else None
    tokenizer = AutoTokenizer.from_pretrained(source, revision=revision)
    if args.check:
        check(tokenizer)
        return

    torch.set_num_threads(min(4, torch.get_num_threads()))
    model = AutoModelForCausalLM.from_pretrained(source, revision=revision).eval()
    config = GenerationConfig(max_new_tokens=args.tokens, do_sample=False)
    prompts = PROMPTS if args.prompt is None else (args.prompt,)
    for prompt in prompts:
        inputs = tokenizer(prompt, return_tensors="pt")
        length = inputs.input_ids.shape[1]
        starts_sentence = prompt.rstrip().endswith((".", "!", "?", "…"))
        processor = GrannyLogitsProcessor(tokenizer, length, starts_sentence)
        stopping = StoppingCriteriaList([SentenceEnd(tokenizer, length)])
        print(f"\nПромпт: {prompt}", flush=True)
        # Один и тот же промпт и параметры, во втором запуске добавляем только своё правило
        for label, rules in (("Без обработчика", []), ("С обработчиком", [processor])):
            with torch.inference_mode():
                result = model.generate(
                    **inputs, generation_config=config, use_model_defaults=False,
                    logits_processor=LogitsProcessorList(rules), stopping_criteria=stopping,
                )
            text = tokenizer.decode(result[0, length:], skip_special_tokens=True)
            print(f"{label}:\n{text}", flush=True)


if __name__ == "__main__":
    main()
