import argparse
from pathlib import Path
import subprocess
import sys
import unittest


def run_all_tests():
    """Run contracts and real inference in separate processes.

    Contract tests install fake third-party modules at import time. Importing
    them before real-model discovery can turn a GPU regression into a fake pass.
    Selected tests must also be loaded without discovering unrelated modules.
    """
    tests_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(tests_dir.parent))
    from tests.utils import add_extension_paths, should_run_model_tests
    add_extension_paths()

    parser = argparse.ArgumentParser(description='运行测试')
    parser.add_argument('--test', type=str, help='指定要运行的单个测试名称')
    args = parser.parse_args()
    loader = unittest.TestLoader()
    runner = unittest.TextTestRunner(verbosity=2)
    if args.test:
        name = args.test if args.test.startswith("tests.") else f"tests.{args.test}"
        return runner.run(loader.loadTestsFromName(name)).wasSuccessful()

    # These CPU tests import the vendored DiffSynth implementation. Discovery
    # of the other contracts installs incompatible stubs in sys.modules.
    isolated = [tests_dir / name for name in ('wan_dual_test.py', 'wan_training_test.py')]
    suite = unittest.TestSuite(
        loader.loadTestsFromName(f'tests.{path.stem}')
        for path in sorted(tests_dir.glob('*_test.py')) if path not in isolated
    )
    success = runner.run(suite).wasSuccessful()
    if should_run_model_tests():
        isolated.extend(sorted((tests_dir / 'model').glob('*_test.py')))
    for path in isolated:
        module = '.'.join(path.relative_to(tests_dir.parent).with_suffix('').parts)
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), '--test', module],
            cwd=tests_dir.parent,
        )
        success = result.returncode == 0 and success
    return success


if __name__ == '__main__':
    sys.exit(0 if run_all_tests() else 1)
