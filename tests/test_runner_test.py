"""Protect true-inference runs against import-time contract stubs."""
import sys
import types
import unittest
from unittest.mock import Mock, patch

from tests import run_tests


class TestRunnerIsolation(unittest.TestCase):
    def run_with(self, argv, enabled):
        utils = types.ModuleType('tests.utils')
        utils.add_extension_paths = Mock()
        utils.should_run_model_tests = lambda: enabled
        loader = Mock()
        loader.loadTestsFromName.side_effect = lambda name: unittest.TestSuite()
        runner = Mock()
        runner.run.return_value.wasSuccessful.return_value = True
        with patch.dict(sys.modules, {'tests.utils': utils}), \
                patch.object(sys, 'argv', argv), \
                patch.object(run_tests.unittest, 'TestLoader', return_value=loader), \
                patch.object(run_tests.unittest, 'TextTestRunner', return_value=runner), \
                patch.object(run_tests.subprocess, 'run') as child:
            child.return_value.returncode = 0
            success = run_tests.run_all_tests()
        return success, loader, child

    def test_selected_model_does_not_import_contract_tests(self):
        name = 'tests.model.sd_model_test.TestSD1Model'
        success, loader, child = self.run_with(['runner', '--test', name], True)
        self.assertTrue(success)
        loader.loadTestsFromName.assert_called_once_with(name)
        loader.discover.assert_not_called()
        child.assert_not_called()

    def test_short_test_names_remain_supported(self):
        success, loader, _ = self.run_with(["runner", "--test", "ss_executor_test"], False)
        self.assertTrue(success)
        loader.loadTestsFromName.assert_called_once_with("tests.ss_executor_test")

    def assert_wan_isolation(self, loader, child):
        expected = ['tests.wan_dual_test', 'tests.wan_training_test']
        for call in loader.loadTestsFromName.call_args_list:
            self.assertNotIn(call.args[0], expected)
        modules = []
        for call in child.call_args_list:
            command = call.args[0]
            self.assertEqual(command[0], sys.executable)
            self.assertEqual(command[-2], '--test')
            modules.append(command[-1])
        self.assertCountEqual([m for m in modules if not m.startswith('tests.model.')], expected)
        return [m for m in modules if m.startswith('tests.model.')]

    def test_real_models_use_clean_interpreters(self):
        success, loader, child = self.run_with(['runner'], True)
        self.assertTrue(success)
        self.assertTrue(self.assert_wan_isolation(loader, child))
        for call in loader.loadTestsFromName.call_args_list:
            self.assertFalse(call.args[0].startswith('tests.model.'))

    def test_default_does_not_launch_real_models(self):
        success, loader, child = self.run_with(['runner'], False)
        self.assertTrue(success)
        self.assertEqual(self.assert_wan_isolation(loader, child), [])
