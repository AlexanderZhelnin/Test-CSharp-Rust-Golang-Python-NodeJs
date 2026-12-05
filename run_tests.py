from concurrent.futures import ThreadPoolExecutor
import subprocess
import re
import csv
from pathlib import Path
from time import sleep
import requests
import sys


def add_num_ratio_column_to_markdown(filepath: str, base: str) -> None:
    """
    Добавляет колонку "Соотношение" и "№" в каждую таблицу markdown файла.

    Args:
        filepath: Путь к файлу markdown с таблицами

    Returns:
        None
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        lines = content.split('\n')
        result_lines: list[str] = []
        i = 0

        while i < len(lines):
            line = lines[i]

            # Проверяем, является ли строка заголовком таблицы с нужными колонками
            if '| Тест | Запросов/c | % Ошибки |' in line:
                # Начало таблицы - находим все строки таблицы
                table_lines: list[str] = []

                table_lines.append(line)
                table_lines.append(lines[i + 1])

                i += 2  # Пропускаем строки заголовки таблицы

                # Собираем все строки таблицы
                while i < len(lines):
                    current_line = lines[i]
                    if current_line.strip().startswith('|') and '|' in current_line:
                        table_lines.append(current_line)
                        i += 1
                    else:
                        break

                # Обрабатываем таблицу
                processed_table = process_table(table_lines, base)
                result_lines.extend(processed_table)
            else:
                result_lines.append(line)
                i += 1

        # Записываем результат обратно в файл
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(result_lines))

    except Exception as e:
        print(f"  Ошибка при выполнении обработки таблицы: {e}")


def process_table(table_lines: list[str], base: str) -> list[str]:
    """
    Обрабатывает одну таблицу: удаляет колонку "Соотношение" если есть,
    и добавляет новую с вычисленными значениями.

    Args:
        table_lines: Список строк таблицы

    Returns:
        Обработанный список строк таблицы
    """
    if len(table_lines) < 3:
        return table_lines

    # Проверяем наличие колонки "Соотношение" в заголовке
    header_line = table_lines[0]

    # Удаляем колонку "Соотношение" если она существует
    if '| Соотношение |' in header_line:
        ratio_index = -1
        # Находим индекс колонки "Соотношение"
        parts = header_line.split('|')
        for idx, part in enumerate(parts):
            if 'Соотношение' == part.strip():
                ratio_index = idx
                break

        if ratio_index > 0:
            # Удаляем колонку из всех строк таблицы
            new_table_lines: list[str] = []
            for line in table_lines:
                parts = line.split('|')
                if len(parts) > ratio_index:
                    del parts[ratio_index]
                    new_line = '|'.join(parts)
                    new_table_lines.append(new_line)
                else:
                    new_table_lines.append(line)
            table_lines = new_table_lines

    # Удаляем колонку "№" если она существует
        if '| № |' in header_line:
            num_index = -1
            # Находим индекс колонки "Соотношение"
            parts = header_line.split('|')
            for idx, part in enumerate(parts):
                if '№' == part.strip():
                    num_index = idx
                    break

            if num_index > 0:
                # Удаляем колонку из всех строк таблицы
                new_table_lines: list[str] = []
                for line in table_lines:
                    parts = line.split('|')
                    if len(parts) > num_index:
                        del parts[num_index]
                        new_line = '|'.join(parts)
                        new_table_lines.append(new_line)
                    else:
                        new_table_lines.append(line)
                table_lines = new_table_lines

    if len(table_lines) < 3:
        return table_lines

    result: list[str] = []

    # Добавляем новую колонку "№"..."Соотношение"
    result.append(f"| № {table_lines[0]} Соотношение |")
    result.append(f"| -------- {table_lines[1]} -------- |")

    http_reqs_index = -1
    data_failed_index = -1

    parts_header = table_lines[0].split('|')
    # Находим индекс колонки "Запросов/c"
    if '| Запросов/c |' in table_lines[0]:
        for idx, part in enumerate(parts_header):
            if 'Запросов/c' in part.strip():
                http_reqs_index = idx
                break

    # Находим индекс колонки "% Ошибки"
    if '| % Ошибки |' in table_lines[0]:
        parts = header_line.split('|')
        for idx, part in enumerate(parts_header):
            if '% Ошибки' in part.strip():
                data_failed_index = idx
                break

    if http_reqs_index == -1 or data_failed_index == -1:
        return table_lines

    base_index = [i for i, x in enumerate(table_lines[2:]) if base in x]
    if len(base_index) == 0:
        return result

    http_reqs_base = float(table_lines[2:][base_index[0]].split('|')[http_reqs_index].strip()[:-2])

    lines = table_lines[2:]
    # lines.sort(key=lambda: line: 1, reverse=True)

    lines.sort(key=lambda line: row_sort_argument(line, http_reqs_index, data_failed_index), reverse=True)

    for index, line in enumerate(lines):
        parts = line.split('|')
        http_reqs_str = parts[http_reqs_index].strip()

        if http_reqs_str == "" or http_reqs_str.isspace():
            result.append(f"| {index} {line}")
            continue

        if parts[data_failed_index].strip() != "0.00%":
            result.append(f"| {index} {line}")
            continue

        http_reqs = float(http_reqs_str[:-2])
        parts.insert(1, f" {index + 1} ")
        parts.insert(len(parts) - 1, f" {str(round(http_reqs / http_reqs_base, 4))} ")

        result.append('|'.join(parts))

    return result


def row_sort_argument(line: str, http_reqs_index: int, data_failed_index: int) -> float:
    parts = line.split('|')
    http_reqs_str = parts[http_reqs_index].strip()

    if http_reqs_str == "" or http_reqs_str.isspace():
        return -1

    if parts[data_failed_index].strip() != "0.00%":
        return -1

    return float(http_reqs_str[:-2])


def parse_k6_output(output: str) -> dict[str, str]:
    """
    Парсит вывод k6 и извлекает метрики.

    Args:
        output: Строковый вывод команды k6 run

    Returns:
        Словарь с метриками
    """
    metrics: dict[str, str] = {}

    # Ищем основные метрики в выводе
    # http_reqs - количество HTTP запросов
    match = re.search(
        r'http_reqs\.*:\s+\d+\s*(?P<http_reqs>\d+(\.)?\d*\/s)', output)
    if match:
        metrics['http_reqs'] = match.group(1)

    match = re.search(
        r'data_received\.*:\s+(?P<data_received>\d+(\.)?\d* (GB|MB|kB)\s+\d+(\.)?\d* (GB|MB|kB)\/s)', output)
    if match:
        metrics['data_received'] = match.group(1)

    match = re.search(
        r'data_sent\.*:\s+(?P<data_sent>\d+(\.)?\d* (GB|MB|kB)\s+\d+(\.)?\d* (GB|MB|kB)\/s)', output)
    if match:
        metrics['data_sent'] = match.group(1)

    match = re.search(
        r'http_req_failed\.*:\s+(?P<failed>\d+(\.)?\d*%)', output)
    if match:
        metrics['data_failed'] = match.group(1)

    # iteration_duration - длительность итерации
    # match = re.search(r'iteration_duration\.*:\s+(\d+\.?\d*)ms', output)
    # if match:
    #     metrics['iteration_duration_ms'] = float(match.group(1))

    # http_req_duration - длительность HTTP запросов
    # match = re.search(r'http_req_duration\s+(\d+\.?\d*)ms', output)
    # if match:
    #     metrics['http_req_duration_ms'] = float(match.group(1))

    # # checks - процент успешных проверок
    # match = re.search(r'checks\s+(\d+\.?\d*)%', output)
    # if match:
    #     metrics['checks_percent'] = float(match.group(1))

    # # rate - скорость выполнения
    # match = re.search(r'rate\s+(\d+\.?\d*)\s*per second', output)
    # if match:
    #     metrics['rate_per_second'] = float(match.group(1))

    # vus - количество виртуальных пользователей
    # match = re.search(r'vus\s+(\d+)', output)
    # if match:
    #     metrics['vus'] = int(match.group(1))

    return metrics


def extract_test_name(filename: str) -> str:
    """
    Извлекает понятное имя теста из имени файла.

    Args:
        filename: Имя файла с тестом

    Returns:
        Понятное имя теста
    """
    # Убираем путь и расширение
    name = filename.replace('.js', '')

    # Заменяем номер на понятное описание
    test_descriptions = {
        'test_map_sharp': 'Map **C#**',
        'test_map_sharp_blazing': 'Map **C# Blazing**',
        'test_map_rust': 'Map **Rust Blazing**',
        'test_map_rust_blazing': 'Map **Rust**',
        'test_map_go': 'Map **Go**',
        'test_map_go_blazing': 'Map **Go Blazing**',
        'test_map_php': 'Map **PHP**',
        'test_map_python': 'Map **Python**',
        'test_map_python_pypy': 'Map **Python** JIT Pypy',
        'test_map_python_no-gil': 'Map **Python** NO-GIL',
        'test_map_node': 'Map **NodeJs**',
        'test_map_java': 'Map **Java**',
        'test_map_java_blazing': 'Map **Java Blazing**',
        'test_map_with_json_sharp': 'Map JSON **C#**',
        'test_map_with_json_sharp_blazing': 'Map JSON **C# Blazing**',
        'test_map_with_json_rust': 'Map JSON **Rust**',
        'test_map_with_json_rust_blazing': 'Map JSON **Rust Blazing**',
        'test_map_with_json_go': 'Map JSON **Go**',
        'test_map_with_json_go_blazing': 'Map JSON **Go Blazing**',
        'test_map_with_json_php': 'Map JSON **PHP**',
        'test_map_with_json_python': 'Map JSON **Python**',
        'test_map_with_json_python_pypy': 'Map JSON **Python** JIT Pypy',
        'test_map_with_json_python_no-gil': 'Map JSON **Python** NO-GIL',
        'test_map_with_json_node': 'Map JSON **NodeJs**',
        'test_map_with_json_java': 'Map JSON **Java**',
        'test_map_with_json_java_blazing': 'Map JSON **Java Blazing**',
        'test_naturalsort_sharp': 'Natural Sort **C#**',
        'test_naturalsort_sharp_blazing': 'Natural Sort **C# Blazing**',
        'test_naturalsort_rust': 'Natural Sort **Rust**',
        'test_naturalsort_rust_blazing': 'Natural Sort **Rust Blazing**',
        'test_naturalsort_go': 'Natural Sort **Go**',
        'test_naturalsort_go_blazing': 'Natural Sort **Go Blazing**',
        'test_naturalsort_python': 'Natural Sort **Python**',
        'test_naturalsort_python_pypy': 'Natural Sort **Python** JIT Pypy',
        'test_naturalsort_python_no-gil': 'Natural Sort **Python** NO-GIL',
        'test_naturalsort_node': 'Natural Sort **NodeJs**',
        'test_naturalsort_java': 'Natural Sort **Java**',
        'test_stress_map_sharp': 'Stress Map JSON **C#**',
        'test_stress_map_rust': 'Stress Map JSON **Rust**',
        'test_stress_map_go': 'Stress Map JSON **Go**',
        'test_stress_map_php': 'Stress Map JSON **PHP**',
        'test_stress_map_python': 'Stress Map JSON **Python**',
        'test_stress_map_node': 'Stress Map JSON **NodeJs**',
        'test_stress_map_java': 'Stress Map JSON **java**',
    }

    return test_descriptions.get(name, name)


def make_request(url: str) -> requests.Response:
    return requests.get(url)


def run_test(filename: str) -> dict[str, str]:
    """
    Запускает тест k6 и возвращает результаты.

    Args:
        filename: Имя файла с тестом

    Returns:
        Словарь с результатами
    """
    print(f"Запуск теста: {filename}")

    test_url = ""
    for line in Path(filename).read_text().splitlines():
        match = re.search(
            r"http\.get\('(?P<url>.*)'\);", line)
        if match:
            test_url = match.group(1)
            break

    print("Первый запуск для оптимизации")
    with ThreadPoolExecutor(max_workers=50) as executor:
        for _ in range(200):
            executor.submit(make_request, test_url)
        # futures = [executor.submit(make_request, f"http://example.com/api{i}") for i in range(10)]
    # for _ in range(200):
    #     requests.get(test_url)

    print("Ждём 5 секунд")
    sleep(5)

    print("Тест")
    try:
        # Запускаем k6 run с файлом
        result = subprocess.run(
            ['k6', 'run', filename],
            capture_output=True,
            text=True,
            timeout=10000
        )

        output = result.stdout + result.stderr

        # Извлекаем метрики из вывода
        metrics = parse_k6_output(output)

        # Добавляем информацию о статусе выполнения
        metrics['status'] = 'success' if result.returncode == 0 else f'failed (exit code: {result.returncode})'
        metrics['test_name'] = extract_test_name(filename)
        metrics['filename'] = filename

        return metrics

    except subprocess.TimeoutExpired:
        print("  Таймаут выполнения теста")
        return {
            'status': 'timeout',
            'test_name': extract_test_name(filename),
            'filename': filename
        }
    except FileNotFoundError:
        print("Ошибка: k6 не найден. Убедитесь, что k6 установлен и доступен в PATH.")
        raise
    except Exception as e:
        print(f"  Ошибка при выполнении теста: {e}")
        return {
            'status': f'error: {str(e)}',
            'test_name': extract_test_name(filename),
            'filename': filename
        }


def generate_csv(results: list[dict[str, str]], output_file: str = 'results_table.csv') -> None:
    """
    Генерирует CSV файл с результатами.

    Args:
        results: Список результатов тестов
        output_file: Имя выходного файла
    """
    if not results:
        print("Нет результатов для сохранения")
        return

    # Определяем поля для CSV
    fieldnames = ['test_name', 'filename', 'status', 'http_reqs', 'iteration_duration_ms',
                  'http_req_duration_ms', 'checks_percent', 'rate_per_second', 'vus']

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for result in results:
            row = {field: result.get(field, '') for field in fieldnames}
            writer.writerow(row)

    print(f"CSV файл сохранен: {output_file}")


def generate_markdown(results: dict[str, list[dict[str, str]]], output_file: str = 'results_table.md') -> None:
    """
    Генерирует Markdown файл с результатами в виде таблицы.

    Args:
        results: Список результатов тестов
        output_file: Имя выходного файла
    """
    if not results:
        print("Нет результатов для сохранения")
        return

    with open(output_file, 'w', encoding='utf-8') as f:
        # Заголовок таблицы
        f.write("# Результаты тестирования k6\n\n")

        for test in results.items():

            f.write("\n")
            f.write(f"## {test[0]}\n")
            f.write("\n")

            f.write("| № | Тест | Запросов/c | % Ошибки | Соотношение |\n")

            f.write("| --- | ------ | ----------- | -------- | -------- |\n")

            http_reqs_base = float(test[1][0].get('http_reqs', "N/A")[:-2])

            for idx, result in enumerate(test[1]):
                test_name = result.get('test_name', '')

                http_reqs = result.get('http_reqs', "N/A")

                data_failed = result.get('data_failed', "N/A")

                ratio = str(round(http_reqs_base / float(http_reqs[:-2]), 4)) if data_failed == "0.00%" and http_reqs != "N/A" else ''

                f.write(f"| {idx + 1} | {test_name} | {http_reqs} | {data_failed} | {ratio} |\n")


def run_file(filename: str, results: list[dict[str, str]]) -> None:
    result = run_test(filename)
    results.append(result)
    if 'http_reqs' in result:
        print(f"  ✓ http_reqs: {result['http_reqs']}")
    else:
        print(f"  ✗ {result.get('status', 'No data')}")


def find_index_try_except[T](lst: list[T], target: T) -> int:
    try:
        return lst.index(target)
    except ValueError:
        return -1


def main() -> None:

    base = "**C#**"
    tests = ["**C#**", "**C# Blazing**", "**Rust**", "**Go**", "**Go Blazing**", "**Java**", "**Java Blazing**", "**NodeJs**", "**PHP**", "**Python**", "**Python JIT Pypy**", "**Python NO-GIL**"]

    args = sys.argv[1:]

    if len(args):
        if '?' in args:
            print("Commands:")
            print('     -ord-table   (Пересортировать таблицу, вычислить "Соотношение")')
            print('     -base   (Базовый тест)')
            print('     -tests   (Через запятую перечень тестов)')
            print('     Без команды   (Запускаются тесты)')
            print()
            print('Примеры:')
            print('     python run_tests.py -ord-table -base "**C#**" # Пересортировать таблицу базовый тест C#')
            print('     python run_tests.py -ord-table # Пересортировать таблицу базовый тест по умолчанию C#')
            print('     python run_tests.py -ord-table -base "**Rust**" # Пересортировать таблицу базовый тест Rust')
            print('     python run_tests.py # Запуск всех тестов')
            print('     python3 run_tests.py -tests "**C#**","**C# Blazing**","**Rust**","**Rust Blazing**","**Go**","**Go Blazing**","**Java**","**Java Blazing**"')

            return

        base_index = find_index_try_except(args, "-base")
        if (base_index > -1 and base_index < len(args) - 1):
            base = args[base_index + 1]

        if (find_index_try_except(args, "-ord-table") > -1):
            # add_num_ratio_column_to_markdown("results_table.md", base)
            # add_num_ratio_column_to_markdown("Результаты-замеров-Widows.md", base)
            # add_num_ratio_column_to_markdown("Результаты-замеров-Linux.md", base)
            add_num_ratio_column_to_markdown("Результаты-замеров-иишки.md", base)
            return

        tests_index = find_index_try_except(args, "-tests")
        if (tests_index > -1 and tests_index < len(args) - 1):
            tests = args[tests_index + 1].split(',')

    """Основная функция программы."""
    print("=" * 60)
    print("Запуск тестов k6 и объединение результатов в таблицу")
    print("=" * 60)

    print("\n" + "=" * 60)

    results_tests: dict[str, list[dict[str, str]]] = {}

    # Запускаем каждый тест последовательно

    results: list[dict[str, str]] = []
    results_tests["Тест Отсечение точек -> Оптимизация точек -> Преобразование координат к экранным -> Возврат количественного результата"] = results

    if "**C#**" in tests:
        run_file("test_map_sharp.js", results)
    if "**C# Blazing**" in tests:
        run_file("test_map_sharp_blazing.js", results)
    if "**Rust**" in tests:
        run_file("test_map_rust.js", results)
    if "**Rust Blazing**" in tests:
        run_file("test_map_rust_blazing.js", results)
    if "**Go**" in tests:
        run_file("test_map_go.js", results)
    if "**Go Blazing**" in tests:
        run_file("test_map_go_blazing.js", results)
    if "**PHP**" in tests:
        run_file("test_map_php.js", results)
    if "**Python**" in tests:
        run_file("test_map_python.js", results)
    if "**Python JIT Pypy**" in tests:
        run_file("test_map_python_pypy.js", results)
    if "**Python NO-GIL**" in tests:
        run_file("test_map_python_no-gil.js", results)
    if "**NodeJs**" in tests:
        run_file("test_map_node.js", results)
    if "**Java**" in tests:
        run_file("test_map_java.js", results)
    if "**Java Blazing**" in tests:
        run_file("test_map_java_blazing.js", results)

    results = []
    results_tests["Тест Отсечение точек -> Оптимизация точек -> Преобразование координат к экранным -> Возврат реального результата"] = results

    if "**C#**" in tests:
        run_file("test_map_with_json_sharp.js", results)
    if "**C# Blazing**" in tests:
        run_file("test_map_with_json_sharp_blazing.js", results)
    if "**Rust**" in tests:
        run_file("test_map_with_json_rust.js", results)
    if "**Rust Blazing**" in tests:
        run_file("test_map_with_json_rust_blazing.js", results)
    if "**Go**" in tests:
        run_file("test_map_with_json_go.js", results)
    if "**Go Blazing**" in tests:
        run_file("test_map_with_json_go_blazing.js", results)
    if "**PHP**" in tests:
        run_file("test_map_with_json_php.js", results)
    if "**Python**" in tests:
        run_file("test_map_with_json_python.js", results)
    if "**Python JIT Pypy**" in tests:
        run_file("test_map_with_json_python_pypy.js", results)
    if "**Python NO-GIL**" in tests:
        run_file("test_map_with_json_python_no-gil.js", results)
    if "**NodeJs**" in tests:
        run_file("test_map_with_json_node.js", results)
    if "**Java**" in tests:
        run_file("test_map_with_json_java.js", results)
    if "**Java Blazing**" in tests:
        run_file("test_map_with_json_java_blazing.js", results)

    results = []
    results_tests["Натуральное сравнение строк"] = results

    if "**C#**" in tests:
        run_file("test_naturalsort_sharp.js", results)
    if "**C# Blazing**" in tests:
        run_file("test_naturalsort_sharp_blazing.js", results)
    if "**Rust**" in tests:
        run_file("test_naturalsort_rust.js", results)
    if "**Rust Blazing**" in tests:
        run_file("test_naturalsort_rust_blazing.js", results)
    if "**Go**" in tests:
        run_file("test_naturalsort_go.js", results)
    if "**Go Blazing**" in tests:
        run_file("test_naturalsort_go_blazing.js", results)
    if "**PHP**" in tests:
        run_file("test_naturalsort_php.js", results)
    if "**Python**" in tests:
        run_file("test_naturalsort_python.js", results)
    if "**Python JIT Pypy**" in tests:
        run_file("test_naturalsort_python_pypy.js", results)
    if "**Python NO-GIL**" in tests:
        run_file("test_naturalsort_python_no-gil.js", results)
    if "**NodeJs**" in tests:
        run_file("test_naturalsort_node.js", results)
    if "**Java**" in tests:
        run_file("test_naturalsort_java.js", results)

    # results = []
    # results_tests["Стресс тестирование"] = results

    # if "**C#**" in tests:
    #     run_file("test_stress_map_sharp.js", results)
    # if "**Rust**" in tests:
    #     run_file("test_stress_map_rust.js", results)
    # if "**Go**" in tests:
    #     run_file("test_stress_map_go.js", results)
    # if "**Python**" in tests:
    #     run_file("test_stress_map_python.js", results)
    # if "**NodeJs**" in tests:
    #     run_file("test_stress_map_node.js", results)
    # if "**Java**" in tests:
    #     run_file("test_stress_map_java.js", results)

    # Генерируем выходные файлы
    print("\n" + "=" * 60)
    generate_markdown(results_tests, "results_table.md")

    # Обрабатываем файл "results_table.md"
    print("Расчитываем соотношения")
    add_num_ratio_column_to_markdown("results_table.md", base)

    print("\nГотово!")


if __name__ == '__main__':
    main()
