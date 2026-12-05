#!/bin/sh
set -e

# Сообщение об ошибке
error_exit() {
    printf 'ОШИБКА: %s\n' "$1" >&2
    exit "${2:-1}"
}

# Очистка временного каталога
cleanup() {
    trap '' HUP INT QUIT TERM
    if [ -n "$BUILD_PID" ]; then
        kill -s KILL -- "-$BUILD_PID" 2>/dev/null ||
            kill -s KILL "$BUILD_PID" 2>/dev/null || :
        wait "$BUILD_PID" 2>/dev/null || :
    fi
    if [ -n "$TEMP_DIR" ]; then
        rm -rf "$TEMP_DIR"
    fi
}

# Завершение по сигналу
interrupt() {
    if [ "$STARTING" = yes ]; then
        INTERRUPTED=$1
    else
        exit "$1"
    fi
}

# Запуск компилятора во временном каталоге
compile() {
    if command -v setsid >/dev/null 2>&1; then
        set -- setsid "$@"
    fi
    STARTING=yes
    (cd "$TEMP_DIR" && exec "$@") &
    BUILD_PID=$!
    STARTING=no
    [ -z "$INTERRUPTED" ] || exit "$INTERRUPTED"

    result=0
    wait "$BUILD_PID" || result=$?
    BUILD_PID=
    return "$result"
}

# Количество аргументов
if [ "$#" -ne 1 ]; then
    error_exit "После $0 должен быть передан 1 аргумент"
fi

# Проверка исходного файла
case "$1" in
    /*) SOURCE_FILE=$1 ;;
    *) SOURCE_FILE=./$1 ;;
esac
if [ ! -f "$SOURCE_FILE" ] || [ ! -r "$SOURCE_FILE" ]; then
    error_exit "Исходный файл не найден или недоступен для чтения: $SOURCE_FILE"
fi
SOURCE_DIR=$(CDPATH= cd -P "$(dirname "$SOURCE_FILE")" && pwd -P)
SOURCE_FILENAME=$(basename "$SOURCE_FILE")
SOURCE_FILE=${SOURCE_DIR%/}/$SOURCE_FILENAME

# Считывание имени файла из комментария
OUTPUT_FILENAME=$(sed -n \
    -e 's|^[[:space:]]*//[[:space:]]*Output:[[:space:]]*||p' \
    -e 's|^[[:space:]]*/\*[[:space:]]*Output:[[:space:]]*\(.*\)\*/[[:space:]]*$|\1|p' \
    -e '/^[[:space:]]*\/\*[[:space:]]*$/,/^[[:space:]]*\*\//s|^[[:space:]]*\*[[:space:]]*Output:[[:space:]]*||p' \
    "$SOURCE_FILE" | sed 's/[[:space:]]*$//')

# Проверка имени результата
case "$OUTPUT_FILENAME" in
    '' | . | .. | */* | *'
'* | "$SOURCE_FILENAME")
        error_exit "Укажите один комментарий Output с отдельным именем файла." ;;
esac

# Обработчики выхода и сигналов
TEMP_DIR=
BUILD_PID=
INTERRUPTED=
STARTING=yes
trap cleanup 0
trap 'interrupt 129' HUP
trap 'interrupt 130' INT
trap 'interrupt 131' QUIT
trap 'interrupt 143' TERM

# Создание временного каталога
TEMP_DIR=$(trap '' HUP INT QUIT TERM; exec mktemp -d "${SOURCE_DIR%/}/.build.XXXXXX") ||
    error_exit "Не удалось создать временный каталог." 7
STARTING=no
[ -z "$INTERRUPTED" ] || exit "$INTERRUPTED"
TMPDIR=$TEMP_DIR
export TMPDIR

# Выбор компилятора
case "$SOURCE_FILENAME" in
    *.c)
        echo "Обнаружен файл C. Компиляция с помощью cc..."
        compile cc -o "$TEMP_DIR/$OUTPUT_FILENAME" "$SOURCE_FILE" ||
            error_exit "Ошибка компиляции файла C." 5
        ;;
    *.cpp | *.cxx | *.cc)
        echo "Обнаружен файл C++. Компиляция с помощью g++..."
        compile g++ -o "$TEMP_DIR/$OUTPUT_FILENAME" "$SOURCE_FILE" ||
            error_exit "Ошибка компиляции файла C++." 5
        ;;
    *)
        error_exit "Неподдерживаемый тип исходного файла: $SOURCE_FILENAME" 4
        ;;
esac

# Перенос результата к исходному файлу
if [ -f "$TEMP_DIR/$OUTPUT_FILENAME" ]; then
    mv -f "$TEMP_DIR/$OUTPUT_FILENAME" "$SOURCE_DIR/"
    echo "Компиляция успешно завершена. Результат: $SOURCE_DIR/$OUTPUT_FILENAME"
else
    error_exit "Скомпилированный файл не найден во временном каталоге." 6
fi
exit 0
