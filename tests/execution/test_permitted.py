"""Trusted source strings are parsed only: no import, collection or execution."""

import hashlib
import unittest
from unittest.mock import patch

from src.test_anchoring.execution import ExecutionRequest, execute
from src.test_anchoring.execution.permitted import PYTEST_MODULE_NAMES, SuiteRejected, admit_suite
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES

PREFIX = "from implementation import target\n"


def suite(body: str, imports: str = "") -> bytes:
    return (
        PREFIX
        + imports
        + "def test_example():\n"
        + "\n".join("    " + line for line in body.splitlines())
        + "\n"
    ).encode()


class PermittedSuiteTests(unittest.TestCase):
    def test_exact_bytes_and_per_test_predictions_are_retained_without_execution(self):
        raw = (
            PREFIX + "def test_zero():\n    assert target(0) == 0\n"
            "def test_positive():\n    value = target(7)\n    assert value >= 0\n"
        ).encode()
        with patch("subprocess.Popen", side_effect=AssertionError("host process launch")):
            accepted = admit_suite(raw, ("target",))
        self.assertEqual(accepted.suite_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(accepted.tests, (("test_zero", 1), ("test_positive", 1)))
        self.assertEqual(accepted.predicted_cases, 2)
        crlf = raw.replace(b"\n", b"\r\n")
        self.assertNotEqual(admit_suite(crlf, ("target",)).suite_sha256, accepted.suite_sha256)
        # Admission alone cannot open the executor or establish trusted completion.
        self.assertEqual(
            execute(ExecutionRequest(raw, b"fixed inert implementation")).status, "infrastructure_error"
        )

    def test_ordinary_data_calls_raises_and_literal_approx(self):
        raw = suite(
            "values = [target(1), target(2)]\n"
            "assert sum(values[:]) >= 0\n"
            "assert target(1) == pytest.approx([1, 2.0])\n"
            "with pytest.raises(ValueError):\n    target(-1)",
            "import pytest\n",
        )
        self.assertEqual(admit_suite(raw, ("target",)).predicted_cases, 1)

    def test_parametrize_string_single_name_and_sequence_arity_match_pytest(self):
        for argnames, rows, count in [
            ("'x'", "[(1, 2), 3]", 2),
            ("['x']", "[(1,), (2,)]", 2),
            ("'x, y'", "[(1, 2)]", 1),
        ]:
            args = "x, y" if argnames == "'x, y'" else "x"
            raw = (
                PREFIX + "import pytest\n" + f"@pytest.mark.parametrize({argnames}, {rows})\n"
                f"def test_example({args}):\n    assert target(x) == x\n"
            ).encode()
            self.assertEqual(admit_suite(raw, ("target",)).predicted_cases, count)
        self.reject(
            PREFIX + "import pytest\n@pytest.mark.parametrize(['x'], [(1, 2)])\n"
            "def test_example(x):\n    assert target(x) == x\n"
        )

    def reject(self, raw):
        with self.assertRaises(SuiteRejected):
            admit_suite(raw.encode() if isinstance(raw, str) else raw, ("target",))

    def test_capability_and_rebinding_bypasses_are_rejected(self):
        bodies = [
            "alias = target",
            "values = [target]",
            "target = 0",
            "pytest = 0",
            "len = 0",
            "ValueError = 0",
            "test_example = 0",
            "assert target(target) == 1",
            "assert target.__globals__",
            "assert target(0).__class__",
            "assert missing == 1",
            "assert x == 1\nx = 1",
            "assert target(*[0]) == 0",
            "assert target(**{}) == 0",
            "assert (x := 1)",
            "assert f'{target(0)}'",
            "assert [target(x) for x in [1]]",
            "x = y = 1",
            "x, y = (1, 2)",
            "values = [1]\nvalues[0] = 2",
            "return target(0)",
            "yield target(0)",
            "global target",
            "pass",
            "for x in [1]:\n    assert target(x)",
            "assert {**{}} == {}",
            "assert target(0) == ...",
            "assert pytest.approx(1) == target(0)",
            "x = pytest.approx(1)",
            "assert target(pytest.approx(1))",
            "assert target(0) == pytest.approx(target(0))",
            "assert target(0) == pytest.approx(1, rel=0.1)",
            "with pytest.raises(ValueError) as error:\n    target(-1)",
            "with pytest.raises(ValueError):\n    x = target(-1)\nassert x == 0",
        ]
        for body in bodies:
            with self.subTest(body=body):
                self.reject(suite(body, "import pytest\n"))

    def test_module_and_signature_escape_routes_are_rejected(self):
        sources = [
            PREFIX + "import os\ndef test_example():\n    assert target(0)\n",
            "from implementation import target as alias\ndef test_example():\n    assert alias(0)\n",
            PREFIX + "pytest_plugins = ['anything']\ndef test_example():\n    assert target(0)\n",
            PREFIX + "def test_example(target=target):\n    assert target(0)\n",
            PREFIX + "def test_example(x: target):\n    assert target(0)\n",
            PREFIX + "def test_example():\n    assert target(0)\ndef test_example():\n    assert True\n",
            PREFIX + "async def test_example():\n    assert target(0)\n",
            PREFIX + "def test_example[T]():\n    assert target(0)\n",
            PREFIX + "class TestExample:\n    pass\n",
            PREFIX + "def helper():\n    assert target(0)\n",
            PREFIX + "import pytest\n@pytest.mark.skip\ndef test_example():\n    assert target(0)\n",
            PREFIX + "def test_example(tmp_path):\n    assert target(0)\n",
        ]
        for raw in sources:
            with self.subTest(raw=raw):
                self.reject(raw)

    def test_parameter_validation_and_total_case_limit(self):
        for argnames, rows, signature in [
            ("'x,x'", "[(1, 2)]", "x"),
            ("'target'", "[1]", "target"),
            ("'request'", "[1]", "request"),
            ("'x'", "[]", "x"),
            ("'x'", "[target(0)]", "x"),
            ("'x,y'", "[(1,)]", "x,y"),
            ("'x'", "[1]", "y"),
            ("'x'", str(list(range(11))), "x"),
        ]:
            raw = (
                PREFIX + "import pytest\n" + f"@pytest.mark.parametrize({argnames}, {rows})\n"
                f"def test_example({signature}):\n    assert True\n"
            )
            with self.subTest(raw=raw):
                self.reject(raw)
        self.reject(PREFIX + "\n".join(f"def test_{i}():\n    assert target(0)" for i in range(11)))
        self.reject(PREFIX)

    def test_interface_cannot_export_implicit_pytest_hooks_or_controls(self):
        for name in (
            *PYTEST_MODULE_NAMES,
            "pytest_generate_tests",
            "pytest_plugins",
            "test_hidden",
            "testtarget",
        ):
            raw = (f"from implementation import {name}\ndef test_example():\n    assert True\n").encode()
            with self.subTest(name=name), self.assertRaises(SuiteRejected):
                admit_suite(raw, (name,))

    def test_alternate_encoding_cannot_hide_executable_module_statements(self):
        # UTF-7 interprets +AAo- as a newline; decoding as UTF-8 would hide import os.
        self.reject(b"# coding: utf-7\n# +AAo-import os\n" + suite("assert target(0) == 0"))
        self.reject(b"# coding: latin-1\n" + suite("assert target(0) == 0"))
        self.reject(b"\xff" + suite("assert target(0) == 0"))
        self.reject(b"\xef\xbb\xbf# coding: latin-1\n" + suite("assert target(0) == 0"))
        self.assertEqual(
            admit_suite(b"\xef\xbb\xbf" + suite("assert target(0) == 0"), ("target",)).predicted_cases, 1
        )

    def test_byte_node_depth_and_malformed_bounds(self):
        self.reject(b"#" * (MAX_INPUT_BYTES + 1))
        self.reject(suite("assert " + "+".join("1" for _ in range(90))))
        self.reject(suite("x = [" + ",".join("1" for _ in range(10_001)) + "]"))
        self.reject(PREFIX + "def test_example(:\n")
