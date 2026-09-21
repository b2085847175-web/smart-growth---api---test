import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def parse_args() -> tuple[argparse.Namespace, list[str]]:
    """解析 pytest 命令行参数，兼容原来按环境和文件筛选的执行习惯。"""
    parser = argparse.ArgumentParser(description="Run API tests with pytest.")
    parser.add_argument("--env", default=None, help="Test environment, for example dev or console.")
    parser.add_argument("--start-dir", default="testcases", help="Directory used by pytest discovery.")
    parser.add_argument("--pattern", default="test_*.py", help="Discovery filename pattern.")
    parser.add_argument("--top-level-dir", default=None, help="Project root added to PYTHONPATH.")
    parser.add_argument("--failfast", action="store_true", help="Stop after the first failure.")
    parser.add_argument("--buffer", action="store_true", help="Keep for compatibility; pytest captures output by default.")
    parser.add_argument("-q", "--quiet", action="store_true", help="Use quiet output.")
    parser.add_argument("-v", "--verbose", action="count", default=1, help="Increase output verbosity.")
    parser.add_argument("--allure", action="store_true", help="Collect allure results and generate the HTML report.")
    parser.add_argument("--allure-dir", default="outputs/allure-results", help="Directory for raw allure results.")
    parser.add_argument(
        "--allure-report-dir",
        default="outputs/allure-report",
        help="Directory for the generated allure HTML report.",
    )
    return parser.parse_known_args()


def _resolve_output_dir(raw_dir: str, project_root: Path) -> Path:
    path = Path(raw_dir)
    return path if path.is_absolute() else project_root / path


def _generate_allure_report(results_dir: Path, report_dir: Path) -> None:
    """把 allure 原始结果生成为 HTML 报告；没装 allure 命令行时只提示命令。"""
    executable = shutil.which("allure")
    if not executable:
        print(
            f"未找到 allure 命令行，原始结果已写入 {results_dir}。\n"
            f'安装后执行：allure generate "{results_dir}" -o "{report_dir}" --clean'
        )
        return

    completed = subprocess.run(
        [executable, "generate", str(results_dir), "-o", str(report_dir), "--clean"],
        capture_output=True,
        text=True,
    )
    if completed.returncode == 0:
        print(f'Allure 报告已生成：{report_dir}\n查看报告：allure open "{report_dir}"')
        return

    detail = (completed.stderr or completed.stdout or "").strip()
    print(f"allure generate 失败（exit {completed.returncode}）：{detail[:800]}")


def _discover_pytest_targets(start_dir: Path, pattern: str) -> list[str]:
    if start_dir.is_file():
        return [str(start_dir)]
    if not start_dir.exists():
        raise FileNotFoundError(f"test start directory not found: {start_dir}")
    return [
        str(path)
        for path in sorted(start_dir.rglob("*.py"))
        if fnmatch.fnmatch(path.name, pattern)
    ]


def main() -> int:
    """pytest 命令行入口：设置环境变量、发现测试、执行并返回进程退出码。"""
    args, passthrough_args = parse_args()
    project_root = Path(__file__).resolve().parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    if args.env:
        os.environ["ENV"] = args.env
        # suite 未声明 target_env 时的兜底只看这个变量（.env 的 ENV 不再参与），
        # 避免忘了写 target_env 的用例直接落到正式环境。
        os.environ["RUN_TARGET_ENV"] = args.env

    top_level_dir = Path(args.top_level_dir).resolve() if args.top_level_dir else project_root
    if str(top_level_dir) not in sys.path:
        sys.path.insert(0, str(top_level_dir))

    start_dir = Path(args.start_dir)
    if not start_dir.is_absolute():
        start_dir = project_root / start_dir
    targets = _discover_pytest_targets(start_dir, args.pattern)

    pytest_args: list[str] = []
    if args.quiet:
        pytest_args.append("-q")
    else:
        pytest_args.append("-" + ("v" * max(args.verbose, 1)))
    if args.failfast:
        pytest_args.append("-x")

    results_dir: Path | None = None
    if args.allure:
        results_dir = _resolve_output_dir(args.allure_dir, project_root)
        if results_dir.exists():
            shutil.rmtree(results_dir)
        results_dir.mkdir(parents=True, exist_ok=True)
        pytest_args.extend(["--alluredir", str(results_dir)])

    pytest_args.extend(passthrough_args)
    pytest_args.extend(targets or [str(start_dir)])

    exit_code = pytest.main(pytest_args)

    if args.allure and results_dir is not None:
        _generate_allure_report(results_dir, _resolve_output_dir(args.allure_report_dir, project_root))

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
