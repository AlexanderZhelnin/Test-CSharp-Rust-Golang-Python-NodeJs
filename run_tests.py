import subprocess
import re
import csv
from pathlib import Path
from time import sleep
import requests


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
        'test_map_rust': 'Map **Rust**',
        'test_map_go': 'Map **Go**',
        'test_map_python': 'Map **Python**',
        'test_map_python_pypy': 'Map **Python** JIT Pypy',
        'test_map_python_no-gil': 'Map **Python** NO-GIL',
        'test_map_node': 'Map **NodeJs**',
        'test_map_java': 'Map **Java**',
        'test_map_with_json_sharp': 'Map JSON **C#**',
        'test_map_with_json_sharp_blazing': 'Map JSON **C# Blazing**',
        'test_map_with_json_rust': 'Map JSON **Rust**',
        'test_map_with_json_go': 'Map JSON **Go**',
        'test_map_with_json_python': 'Map JSON **Python**',
        'test_map_with_json_python_pypy': 'Map JSON **Python** JIT Pypy',
        'test_map_with_json_python_no-gil': 'Map JSON **Python** NO-GIL',
        'test_map_with_json_node': 'Map JSON **NodeJs**',
        'test_map_with_json_java': 'Map JSON **Java**',
        'test_naturalsort_sharp': 'Natural Sort JSON **C#**',
        'test_naturalsort_sharp_blazing': 'Natural Sort JSON **C#**',
        'test_naturalsort_rust': 'Natural Sort JSON **Rust**',
        'test_naturalsort_go': 'Natural Sort JSON **Go Blazing**',
        'test_naturalsort_python': 'Natural Sort JSON **Python**',
        'test_naturalsort_python_pypy': 'Natural Sort JSON **Python** JIT Pypy',
        'test_naturalsort_python_no-gil': 'Natural Sort JSON **Python** NO-GIL',
        'test_naturalsort_node': 'Natural Sort JSON **NodeJs**',
        'test_naturalsort_java': 'Natural Sort JSON **Java**',
        'test_stress_map_sharp': 'Stress Map JSON **C#**',
        'test_stress_map_rust': 'Stress Map JSON **Rust**',
        'test_stress_map_go': 'Stress Map JSON **Go**',
        'test_stress_map_python': 'Stress Map JSON **Python**',
        'test_stress_map_node': 'Stress Map JSON **NodeJs**',
        'test_stress_map_java': 'Stress Map JSON **java**',
    }

    return test_descriptions.get(name, name)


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
    requests.get(test_url)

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


def generate_markdown(results: list[dict[str, str]], output_file: str = 'results_table.md') -> None:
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

        f.write("| Тест | Запросов/c | % Ошибки |\n")
        f.write("|------|-----------|--------|\n")

        for result in results:
            test_name = result.get('test_name', '')

            http_reqs = result.get('http_reqs', 'N/A')

            data_failed = result.get('data_failed', 'N/A')

            f.write(f"| {test_name} | {http_reqs} | {data_failed} |\n")


def run_file(filename: str, results: list[dict[str, str]]) -> None:
    result = run_test(filename)
    results.append(result)
    if 'http_reqs' in result:
        print(f"  ✓ http_reqs: {result['http_reqs']}")
    else:
        print(f"  ✗ {result.get('status', 'No data')}")


def main() -> None:
    """Основная функция программы."""
    print("=" * 60)
    print("Запуск тестов k6 и объединение результатов в таблицу")
    print("=" * 60)

    print("\n" + "=" * 60)

    results: list[dict[str, str]] = []

    # Запускаем каждый тест последовательно
    run_file("test_map_sharp.js", results)
    run_file("test_map_sharp_blazing.js", results)
    run_file("test_map_rust.js", results)
    run_file("test_map_go.js", results)
    run_file("test_map_python.js", results)
    run_file("test_map_python_pypy.js", results)
    run_file("test_map_python_no-gil.js", results)
    run_file("test_map_node.js", results)
    run_file("test_map_java.js", results)

    run_file("test_map_with_json_sharp.js", results)
    run_file("test_map_with_json_sharp_blazing.js", results)
    run_file("test_map_with_json_rust.js", results)
    run_file("test_map_with_json_go.js", results)
    run_file("test_map_with_json_python.js", results)
    run_file("test_map_with_json_python_pypy.js", results)
    run_file("test_map_with_json_python_no-gil.js", results)
    run_file("test_map_with_json_node.js", results)
    run_file("test_map_with_json_java.js", results)

    run_file("test_naturalsort_sharp.js", results)
    run_file("test_naturalsort_sharp_blazing.js", results)
    run_file("test_naturalsort_rust.js", results)
    run_file("test_naturalsort_go.js", results)
    run_file("test_naturalsort_python.js", results)
    run_file("test_naturalsort_python_pypy.js", results)
    run_file("test_naturalsort_python_no-gil.js", results)
    run_file("test_naturalsort_node.js", results)
    run_file("test_naturalsort_java.js", results)

    run_file("test_stress_map_sharp.js", results)
    run_file("test_stress_map_rust.js", results)
    run_file("test_stress_map_go.js", results)
    run_file("test_stress_map_python.js", results)
    run_file("test_stress_map_node.js", results)
    run_file("test_stress_map_java.js", results)

    # Генерируем выходные файлы
    print("\n" + "=" * 60)
    # generate_csv(results, 'results_table.csv')
    generate_markdown(results, 'results_table.md')

    print("\nГотово!")


if __name__ == '__main__':
    main()
