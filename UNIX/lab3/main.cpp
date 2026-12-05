#include <openssl/evp.h>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <system_error>
#include <unordered_map>
#include <vector>

using namespace std;

string sha1(const std::filesystem::path& path) {
    ifstream input(path, ios::binary);
    if (!input) {
        throw runtime_error("не удалось открыть файл");
    }

    EVP_MD_CTX* context = EVP_MD_CTX_new();
    bool ok = context && EVP_DigestInit_ex(context, EVP_sha1(), nullptr) == 1;

    char buffer[8192];
    while (ok && (input.read(buffer, sizeof(buffer)) || input.gcount() > 0)) {
        ok = EVP_DigestUpdate(context, buffer, static_cast<size_t>(input.gcount())) == 1;
    }

    unsigned char hash[EVP_MAX_MD_SIZE];
    unsigned int length = 0;
    ok = ok && input.eof() && !input.bad() && EVP_DigestFinal_ex(context, hash, &length) == 1;
    EVP_MD_CTX_free(context);

    if (!ok) {
        throw runtime_error("не удалось вычислить SHA-1");
    }
    return string(reinterpret_cast<const char*>(hash), length);
}

void replaceWithLink(const std::filesystem::path& original, const std::filesystem::path& duplicate) {
    std::filesystem::path temporary;
    error_code error;
    size_t number = 0;

    // Сначала создаём ссылку, чтобы при ошибке дубль остался на месте
    do {
        temporary = duplicate.parent_path() / (".dedup-" + to_string(number++));
        std::filesystem::create_hard_link(original, temporary, error);
    } while (error == errc::file_exists);

    if (error) {
        throw system_error(error, "не удалось создать жёсткую ссылку");
    }

    std::filesystem::rename(temporary, duplicate, error);
    if (error) {
        std::filesystem::remove(temporary);
        throw system_error(error, "не удалось заменить файл");
    }
}

int main(int argc, char* argv[]) {
    if (argc != 2) {
        cerr << "Использование: " << argv[0] << " КАТАЛОГ\n";
        return 1;
    }

    vector<std::filesystem::path> files;
    try {
        for (const auto& entry : std::filesystem::recursive_directory_iterator(argv[1])) {
            if (std::filesystem::is_regular_file(entry.symlink_status())) {
                files.push_back(entry.path());
            }
        }
    } catch (const exception& error) {
        cerr << "Ошибка обхода каталога: " << error.what() << '\n';
        return 1;
    }

    unordered_map<string, std::filesystem::path> originals;
    size_t checked = 0;
    size_t links = 0;
    bool hasErrors = false;

    for (const auto& file : files) {
        try {
            string hash = sha1(file);
            ++checked;
            auto original = originals.find(hash);
            if (original == originals.end()) {
                originals[hash] = file;
            } else if (!std::filesystem::equivalent(file, original->second)) {
                replaceWithLink(original->second, file);
                ++links;
                cout << "Заменён " << file << " -> " << original->second << '\n';
            }
        } catch (const exception& error) {
            cerr << "Ошибка для " << file << ": " << error.what() << '\n';
            hasErrors = true;
        }
    }

    cout << "Обработано файлов: " << checked << '\n'
         << "Создано жёстких ссылок: " << links << '\n';
    return hasErrors ? 1 : 0;
}
