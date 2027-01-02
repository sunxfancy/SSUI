import unittest
from unittest.mock import patch

from ssui import annotation


class WorkflowAnnotationTest(unittest.TestCase):
    def test_builtin_names_and_unevaluated_expressions(self):
        with patch.object(annotation, "callables", []):
            @annotation.workflow
            def example(text: "str", count: "int", other: "1 / 0") -> "bool":
                return True

            _, params, result = annotation.callables[0]
            self.assertEqual(params, {"text": str, "count": int, "other": "1 / 0"})
            self.assertIs(result, bool)
