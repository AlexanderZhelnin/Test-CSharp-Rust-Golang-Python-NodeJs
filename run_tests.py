import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from time import sleep

import requests
import yaml

PERFSCALE = shutil.which("perfscale") or "perfscale"
TEST_DEF = Path("perf/http-get.test.yaml")
CONFIG_ROOT = Path("perf/config")

TEST_DESCRIPTIONS: dict[str, str] = {
    "map/go": "Map **Go**",
    "map/java": "Map **Java**",
    "map/node": "Map **NodeJs**",
    "map/python": "Map **Python**",
    "map/python-pypy": "Map **Python** JIT Pypy",
    "map/python-no-gil": "Map **Python** NO-GIL",
    "map/rust": "Map **Rust**",
    "map/sharp": "Map **C#**",
    "map-json/go": "Map JSON **Go**",
    "map-json/java": "Map JSON **Java**",
    "map-json/node": "Map JSON **NodeJs**",
    "map-json/python": "Map JSON **Python**",
    "map-json/python-pypy": "Map JSON **Python** JIT Pypy",
    "map-json/python-no-gil": "Map JSON **Python** NO-GIL",
    "map-json/rust": "Map JSON **Rust**",
    "map-json/sharp": "Map JSON **C#**",
    "naturalsort/go": "Natural Sort JSON **Go**",
    "naturalsort/java": "Natural Sort JSON **Java**",
    "naturalsort/node": "Natural Sort JSON **NodeJs**",
    "naturalsort/python": "Natural Sort JSON **Python**",
    "naturalsort/python-pypy": "Natural Sort JSON **Python** JIT Pypy",
    "naturalsort/python-no-gil": "Natural Sort JSON **Python** NO-GIL",
    "naturalsort/rust": "Natural Sort JSON **Rust**",
    "naturalsort/rust-hack": "Natural Sort JSON **Rust** hack",
    "naturalsort/sharp": "Natural Sort JSON **C#**",
    "naturalsort/sharp-hack": "Natural Sort JSON **C#** hack",
    "stress-map/go": "Stress Map JSON **Go**",
    "stress-map/java": "Stress Map JSON **java**",
    "stress-map/node": "Stress Map JSON **NodeJs**",
    "stress-map/python": "Stress Map JSON **Python**",
    "stress-map/rust": "Stress Map JSON **Rust**",
    "stress-map/sharp": "Stress Map JSON **C#**",
}

# Same ramp as the old k6 `stages` block: +100 VUs every 5s, 1000 -> 10900.
STRESS_STAGES = [(5, vus) for vus in range(1000, 11000, 100)]


def extract_test_name(key: str) -> str:
    return TEST_DESCRIPTIONS.get(key, key)


def config_url(config_path: Path) -> str:
    return yaml.safe_load(config_path.read_text())["variables"]["url"]


def run_perfscale(config_path: Path) -> tuple[int, dict | None, str]:
    """Run one `perfscale run` invocation and return (returncode, summary export, stderr)."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        summary_path = Path(tmp.name)

    try:
        result = subprocess.run(
            [
                PERFSCALE, "run",
                "-f", str(TEST_DEF),
                "-c", str(config_path),
                "--quiet",
                "--summary-export", str(summary_path),
            ],
            capture_output=True,
            text=True,
            timeout=10000,
        )
        try:
            export = json.loads(summary_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            export = None
        return result.returncode, export, result.stderr
    finally:
        summary_path.unlink(missing_ok=True)


def metrics_from_summary(export: dict | None, returncode: int) -> dict[str, str]:
    summary = (export or {}).get("summary") or {}
    metrics: dict[str, str] = {
        "status": "success" if returncode == 0 else f"failed (exit code: {returncode})",
    }
    if summary:
        metrics["http_reqs"] = f"{summary.get('requests_per_sec', 0):.6f}/s"
        metrics["data_failed"] = f"{summary.get('error_rate', 0) * 100:.2f}%"
    return metrics


def run_test(key: str, config_path: Path) -> dict[str, str]:
    print(f"Запуск теста: {key} ({config_path})")

    print("Первый запуск для оптимизации")
    requests.get(config_url(config_path))

    print("Ждём 5 секунд")
    sleep(5)

    print("Тест")
    try:
        returncode, export, stderr = run_perfscale(config_path)
        metrics = metrics_from_summary(export, returncode)
        if not export:
            metrics["status"] = f"error: no summary export ({stderr.strip()})"
        metrics["test_name"] = extract_test_name(key)
        metrics["filename"] = str(config_path)
        return metrics
    except subprocess.TimeoutExpired:
        print("  Таймаут выполнения теста")
        return {"status": "timeout", "test_name": extract_test_name(key), "filename": str(config_path)}
    except FileNotFoundError:
        print("Ошибка: perfscale не найден. Убедитесь, что perfscale установлен и доступен в PATH.")
        raise
    except Exception as e:
        print(f"  Ошибка при выполнении теста: {e}")
        return {"status": f"error: {e}", "test_name": extract_test_name(key), "filename": str(config_path)}


def run_stress_test(key: str, base_config_path: Path) -> dict[str, str]:
    """
    Emulates the old k6 `stages` ramp by re-running perfscale once per stage
    with an increasing `vus`, since the native engine's config only takes a
    flat vus/duration pair. Aggregates request counts and error rates across
    every stage into a single row, matching the shape of the old report.
    """
    print(f"Запуск stress-теста: {key} ({base_config_path})")
    url = config_url(base_config_path)

    print("Первый запуск для оптимизации")
    requests.get(url)

    print("Ждём 5 секунд")
    sleep(5)

    print(f"Тест (ramp): {len(STRESS_STAGES)} стадий, "
          f"{STRESS_STAGES[0][1]} -> {STRESS_STAGES[-1][1]} VUs")

    total_requests = 0.0
    total_failed = 0.0
    total_duration_s = 0
    try:
        for duration_s, vus in STRESS_STAGES:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".config.yaml", delete=False
            ) as stage_config_file:
                yaml.safe_dump(
                    {"vus": vus, "duration": f"{duration_s}s", "variables": {"url": url}},
                    stage_config_file,
                )
                stage_config_path = Path(stage_config_file.name)

            try:
                returncode, export, stderr = run_perfscale(stage_config_path)
            finally:
                stage_config_path.unlink(missing_ok=True)

            if returncode != 0 or not export:
                print(f"  Стадия {vus} VUs провалилась: {stderr.strip()}")
                continue

            summary = export.get("summary") or {}
            stage_requests = summary.get("total_requests", 0)
            total_requests += stage_requests
            total_failed += stage_requests * summary.get("error_rate", 0)
            total_duration_s += duration_s

        metrics = {
            "status": "success",
            "test_name": extract_test_name(key),
            "filename": str(base_config_path),
        }
        if total_duration_s:
            metrics["http_reqs"] = f"{total_requests / total_duration_s:.6f}/s"
            metrics["data_failed"] = (
                f"{(total_failed / total_requests * 100) if total_requests else 0:.2f}%"
            )
        return metrics
    except subprocess.TimeoutExpired:
        print("  Таймаут выполнения теста")
        return {"status": "timeout", "test_name": extract_test_name(key), "filename": str(base_config_path)}
    except Exception as e:
        print(f"  Ошибка при выполнении теста: {e}")
        return {"status": f"error: {e}", "test_name": extract_test_name(key), "filename": str(base_config_path)}


def generate_csv(results: list[dict[str, str]], output_file: str = "results_table.csv") -> None:
    if not results:
        print("Нет результатов для сохранения")
        return

    fieldnames = ["test_name", "filename", "status", "http_reqs", "data_failed"]

    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow({field: result.get(field, "") for field in fieldnames})

    print(f"CSV файл сохранен: {output_file}")


def generate_markdown(results: list[dict[str, str]], output_file: str = "results_table.md") -> None:
    if not results:
        print("Нет результатов для сохранения")
        return

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("# Результаты тестирования perfscale-oss\n\n")
        f.write("| Тест | Запросов/c | % Ошибки |\n")
        f.write("|------|-----------|--------|\n")
        for result in results:
            test_name = result.get("test_name", "")
            http_reqs = result.get("http_reqs", "N/A")
            data_failed = result.get("data_failed", "N/A")
            f.write(f"| {test_name} | {http_reqs} | {data_failed} |\n")

    print(f"Markdown файл сохранен: {output_file}")


def run_file(key: str, results: list[dict[str, str]]) -> None:
    config_path = CONFIG_ROOT / f"{key}.config.yaml"
    is_stress = key.startswith("stress-map/")
    result = run_stress_test(key, config_path) if is_stress else run_test(key, config_path)
    results.append(result)
    if "http_reqs" in result:
        print(f"  ✓ http_reqs: {result['http_reqs']}")
    else:
        print(f"  ✗ {result.get('status', 'No data')}")


def main() -> None:
    print("=" * 60)
    print("Запуск тестов perfscale-oss и объединение результатов в таблицу")
    print("=" * 60)

    print("\n" + "=" * 60)

    results: list[dict[str, str]] = []

    # Запускаем каждый тест последовательно
    # run_file("map/sharp", results)
    run_file("map/rust", results)
    # run_file("map/go", results)
    # run_file("map/python", results)
    # run_file("map/python-pypy", results)
    # run_file("map/python-no-gil", results)
    # run_file("map/node", results)
    # run_file("map/java", results)

    # run_file("map-json/sharp", results)
    run_file("map-json/rust", results)
    # run_file("map-json/go", results)
    # run_file("map-json/python", results)
    # run_file("map-json/python-pypy", results)
    # run_file("map-json/python-no-gil", results)
    # run_file("map-json/node", results)
    # run_file("map-json/java", results)

    # run_file("naturalsort/sharp", results)
    run_file("naturalsort/rust", results)
    # run_file("naturalsort/go", results)
    # run_file("naturalsort/python", results)
    # run_file("naturalsort/python-pypy", results)
    # run_file("naturalsort/python-no-gil", results)
    # run_file("naturalsort/node", results)
    # run_file("naturalsort/java", results)

    # run_file("stress-map/sharp", results)
    run_file("stress-map/rust", results)
    # run_file("stress-map/go", results)
    # run_file("stress-map/python", results)
    # run_file("stress-map/node", results)
    # run_file("stress-map/java", results)

    # Генерируем выходные файлы
    print("\n" + "=" * 60)
    # generate_csv(results, 'results_table.csv')
    generate_markdown(results, "results_table.md")

    print("\nГотово!")


if __name__ == "__main__":
    main()
