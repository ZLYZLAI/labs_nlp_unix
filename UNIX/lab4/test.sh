#!/bin/sh
set -eu

for i in $(seq 1 30); do
    printf '{"text":"Задание %s\\nПроверка баланса"}' "$i" |
        curl -fsS --max-time 10 http://localhost:8000/analyze \
            -H 'Content-Type: application/json' --data-binary @- > /dev/null
done

printf '%s\n' '30 requests accepted.'
