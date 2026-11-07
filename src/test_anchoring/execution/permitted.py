"""Positive syntax contract for a future sandbox-side pytest admission step.

This module never executes/imports suite bytes and is not an isolation boundary.
Only fixed, trusted source fixtures may be parsed on the host. Production parsing
of model output must occur inside the verified resource-limited sandbox. Acceptance
also assumes separately reviewed primitive-only implementations; it does not prove
that requirement, authenticate pytest reports, or enable public execution.
"""

from __future__ import annotations

import ast
import hashlib
import io
import keyword
import re
import tokenize
from dataclasses import dataclass

from .preparation import MAX_INPUT_BYTES

GRAMMAR_VERSION = "restricted-pytest-v1-candidate"
MAX_AST_NODES = 10_000
MAX_AST_DEPTH = 64
PURE_BUILTINS = frozenset({"len", "sorted", "min", "max", "sum", "abs", "round"})
APPROVED_EXCEPTIONS = frozenset(
    {
        "AssertionError",
        "ValueError",
        "TypeError",
        "IndexError",
        "KeyError",
        "ZeroDivisionError",
        "OverflowError",
    }
)
PYTEST_MODULE_NAMES = frozenset(
    {
        "pytestmark",
        "collect_ignore",
        "collect_ignore_glob",
        "setup_module",
        "teardown_module",
        "setup_function",
        "teardown_function",
        "setup",
        "teardown",
        "setUpModule",
        "tearDownModule",
        "setup_class",
        "teardown_class",
        "setup_method",
        "teardown_method",
        "setUp",
        "tearDown",
        "setUpClass",
        "tearDownClass",
        "load_tests",
    }
)
PRIMITIVE_TYPES = (type(None), bool, int, float, complex, str, bytes)
BINOPS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.LShift,
    ast.RShift,
    ast.BitOr,
    ast.BitXor,
    ast.BitAnd,
)
UNARYOPS = (ast.UAdd, ast.USub, ast.Not, ast.Invert)
CMPOPS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot, ast.In, ast.NotIn)


class SuiteRejected(ValueError):
    """The entire raw suite is outside this candidate contract; never repair it."""


@dataclass(frozen=True)
class SuiteAdmission:
    """Static prediction bound to exact input bytes, not execution evidence."""

    suite_sha256: str
    tests: tuple[tuple[str, int], ...]
    grammar_version: str = GRAMMAR_VERSION

    @property
    def predicted_cases(self) -> int:
        return sum(count for _, count in self.tests)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise SuiteRejected(reason)


def _name(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", value) is not None and not keyword.iskeyword(value)


def _docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and type(statement.value.value) is str
    )


def _path(node: ast.expr) -> tuple[str, ...]:
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        return (*_path(node.value), node.attr)
    return ()


def _literal(node: ast.expr, *, numeric: bool = False) -> None:
    if isinstance(node, ast.Constant):
        allowed = (int, float, complex) if numeric else PRIMITIVE_TYPES
        _require(type(node.value) in allowed, "unsupported literal")
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        _require(isinstance(node.operand, ast.Constant), "literal sign needs a numeric constant")
        _literal(node.operand, numeric=True)
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        _require(not numeric or not isinstance(node, ast.Set), "approx expects numeric values or sequences")
        for element in node.elts:
            _literal(element, numeric=numeric)
    elif isinstance(node, ast.Dict) and not numeric:
        for key, value in zip(node.keys, node.values, strict=True):
            _require(key is not None, "dictionary unpacking is forbidden")
            assert key is not None
            _literal(key)
            _literal(value)
    else:
        raise SuiteRejected("expected literal data")


class _Grammar:
    def __init__(self, public: tuple[str, ...], tests: set[str], pytest_imported: bool) -> None:
        self.public = frozenset(public)
        self.reserved = self.public | PURE_BUILTINS | APPROVED_EXCEPTIONS | tests | {"pytest", "request"}
        self.pytest_imported = pytest_imported

    def local(self, name: str) -> None:
        _require(_name(name) and name not in self.reserved, "reserved or invalid local name")

    def expr(self, node: ast.expr, bound: set[str]) -> None:
        if isinstance(node, ast.Constant):
            _literal(node)
        elif isinstance(node, ast.Name):
            _require(node.id in bound, "unbound name or callable/module used as data")
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            for item in node.elts:
                self.expr(item, bound)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                _require(key is not None, "dictionary unpacking is forbidden")
                assert key is not None
                self.expr(key, bound)
                self.expr(value, bound)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, BINOPS):
            self.expr(node.left, bound)
            self.expr(node.right, bound)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, UNARYOPS):
            self.expr(node.operand, bound)
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            for item in node.values:
                self.expr(item, bound)
        elif isinstance(node, ast.Compare):
            _require(all(isinstance(op, CMPOPS) for op in node.ops), "unsupported comparison")
            for item in (node.left, *node.comparators):
                self.expr(item, bound)
        elif isinstance(node, ast.Subscript):
            self.expr(node.value, bound)
            if isinstance(node.slice, ast.Slice):
                for slice_part in (node.slice.lower, node.slice.upper, node.slice.step):
                    if slice_part is not None:
                        self.expr(slice_part, bound)
            else:
                self.expr(node.slice, bound)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            _require(node.func.id in self.public | PURE_BUILTINS, "unapproved direct call")
            for arg in node.args:
                self.expr(arg, bound)
            for kw in node.keywords:
                _require(kw.arg is not None and _name(kw.arg), "keyword unpacking/private name forbidden")
                self.expr(kw.value, bound)
        else:
            raise SuiteRejected("unsupported data expression")

    def assertion(self, node: ast.expr, bound: set[str]) -> None:
        # approx creates a pytest object. Keep it out of locals, containers and calls.
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.Eq, ast.NotEq))
            and isinstance(node.comparators[0], ast.Call)
            and _path(node.comparators[0].func) == ("pytest", "approx")
        ):
            self.expr(node.left, bound)
            call = node.comparators[0]
            _require(
                self.pytest_imported and len(call.args) == 1 and not call.keywords,
                "approx requires one literal expected argument and import pytest",
            )
            _literal(call.args[0], numeric=True)
        else:
            self.expr(node, bound)

    def assert_statement(self, node: ast.Assert, bound: set[str]) -> None:
        self.assertion(node.test, bound)
        if node.msg is not None:
            self.expr(node.msg, bound)

    def body(self, statements: list[ast.stmt], bound: set[str], *, docstring: bool = False) -> None:
        if docstring and statements and _docstring(statements[0]):
            statements = statements[1:]
        _require(bool(statements), "empty test body")
        for statement in statements:
            if isinstance(statement, ast.Assign):
                _require(
                    len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name),
                    "assignment must bind one local name",
                )
                target = statement.targets[0]
                assert isinstance(target, ast.Name)
                self.local(target.id)
                self.expr(statement.value, bound)
                bound.add(target.id)
            elif isinstance(statement, ast.Assert):
                self.assert_statement(statement, bound)
            elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
                self.expr(statement.value, bound)
            elif isinstance(statement, ast.With):
                _require(
                    len(statement.items) == 1 and statement.type_comment is None,
                    "only one raises context is allowed",
                )
                item = statement.items[0]
                call = item.context_expr
                _require(
                    item.optional_vars is None and isinstance(call, ast.Call), "raises cannot bind an alias"
                )
                assert isinstance(call, ast.Call)
                _require(
                    self.pytest_imported
                    and _path(call.func) == ("pytest", "raises")
                    and len(call.args) == 1
                    and not call.keywords
                    and isinstance(call.args[0], ast.Name)
                    and call.args[0].id in APPROVED_EXCEPTIONS,
                    "raises requires one approved built-in exception",
                )
                # The expected exception can skip assignments, so new names don't escape.
                self.body(statement.body, set(bound))
            else:
                raise SuiteRejected("unsupported test statement")

    def test(self, node: ast.FunctionDef) -> int:
        args = node.args
        _require(
            not (
                args.posonlyargs
                or args.kwonlyargs
                or args.defaults
                or args.kw_defaults
                or args.vararg
                or args.kwarg
                or node.returns
                or node.type_comment
                or getattr(node, "type_params", [])
            ),
            "unsupported function signature",
        )
        names = [arg.arg for arg in args.args]
        _require(
            len(names) == len(set(names)) and all(arg.annotation is None for arg in args.args),
            "duplicate or annotated parameters",
        )
        for name in names:
            self.local(name)
        count = 1
        if node.decorator_list:
            _require(len(node.decorator_list) == 1, "stacked decorators forbidden")
            decorator = node.decorator_list[0]
            _require(isinstance(decorator, ast.Call), "unsupported decorator")
            assert isinstance(decorator, ast.Call)
            _require(
                self.pytest_imported
                and _path(decorator.func) == ("pytest", "mark", "parametrize")
                and len(decorator.args) == 2
                and not decorator.keywords,
                "parametrize requires exactly two literal arguments",
            )
            argnames, rows = decorator.args
            string_names = isinstance(argnames, ast.Constant) and type(argnames.value) is str
            if string_names:
                assert isinstance(argnames, ast.Constant) and isinstance(argnames.value, str)
                parameters = [name.strip() for name in argnames.value.split(",")]
            else:
                _require(isinstance(argnames, (ast.List, ast.Tuple)), "literal argnames required")
                assert isinstance(argnames, (ast.List, ast.Tuple))
                _require(
                    all(isinstance(arg, ast.Constant) and type(arg.value) is str for arg in argnames.elts),
                    "literal argnames required",
                )
                parameters = [
                    arg.value
                    for arg in argnames.elts
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                ]
            _require(
                bool(parameters)
                and len(parameters) == len(set(parameters))
                and set(parameters) == set(names),
                "parametrize names must match signature",
            )
            _require(
                isinstance(rows, (ast.List, ast.Tuple)) and 1 <= len(rows.elts) <= 10,
                "parametrize needs 1..10 literal rows",
            )
            assert isinstance(rows, (ast.List, ast.Tuple))
            for row in rows.elts:
                if not (string_names and len(parameters) == 1):
                    _require(
                        isinstance(row, (ast.List, ast.Tuple)) and len(row.elts) == len(parameters),
                        "parameter row arity mismatch",
                    )
                _literal(row)
            count = len(rows.elts)
        else:
            _require(not names, "fixture parameters forbidden")
        self.body(node.body, set(names), docstring=True)
        return count


def validate_public_functions(public_functions: tuple[str, ...]) -> None:
    """Validate trusted interface data before attributing any source rejection."""
    _require(
        type(public_functions) is tuple
        and bool(public_functions)
        and all(type(name) is str for name in public_functions)
        and len(set(public_functions)) == len(public_functions)
        and all(
            type(name) is str
            and _name(name)
            and not name.startswith(("test", "pytest_"))
            and name not in PYTEST_MODULE_NAMES
            and name not in PURE_BUILTINS | APPROVED_EXCEPTIONS | {"pytest"}
            for name in public_functions
        ),
        "invalid trusted public interface",
    )


def admit_suite(raw: bytes, public_functions: tuple[str, ...]) -> SuiteAdmission:
    """Parse unchanged bytes against a candidate grammar; never execute the suite.

    ``public_functions`` is trusted manifest input, not supplied by generated code.
    A caller must separately establish implementation eligibility, actual collection
    matching this prediction, report integrity and verified isolation before scoring.
    """
    return _admit_suite(raw, public_functions, _Grammar, GRAMMAR_VERSION)


def _admit_suite(
    raw: bytes, public_functions: tuple[str, ...], grammar_type: type[_Grammar], grammar_version: str
) -> SuiteAdmission:
    """Shared inert parser; only reviewed request routing may select an extension."""
    _require(type(raw) is bytes and len(raw) <= MAX_INPUT_BYTES, "bounded immutable bytes required")
    validate_public_functions(public_functions)
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        _require(encoding in {"utf-8", "utf-8-sig"}, "only UTF-8 source is permitted")
        tree = ast.parse(raw.decode(encoding), filename="test_suite.py", mode="exec")
    except (SyntaxError, UnicodeError, RecursionError, MemoryError) as exc:
        raise SuiteRejected("malformed or excessive source") from exc
    pending: list[tuple[ast.AST, int]] = [(tree, 0)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        _require(count <= MAX_AST_NODES and depth <= MAX_AST_DEPTH, "AST size/depth limit")
        pending.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    body = tree.body[1:] if tree.body and _docstring(tree.body[0]) else tree.body
    imports = [node for node in body if isinstance(node, ast.ImportFrom)]
    _require(
        len(imports) == 1 and imports[0].module == "implementation" and imports[0].level == 0,
        "one exact public-interface import required",
    )
    imported = imports[0].names
    _require(
        len(imported) == len(public_functions)
        and not any(item.asname for item in imported)
        and {item.name for item in imported} == set(public_functions),
        "public import mismatch",
    )
    pytest_imports = [node for node in body if isinstance(node, ast.Import)]
    _require(
        len(pytest_imports) <= 1
        and all(
            len(node.names) == 1 and node.names[0].name == "pytest" and node.names[0].asname is None
            for node in pytest_imports
        ),
        "only import pytest allowed",
    )
    tests = [node for node in body if isinstance(node, ast.FunctionDef)]
    _require(len(tests) + len(imports) + len(pytest_imports) == len(body), "unsupported module statement")
    names = {node.name for node in tests}
    _require(
        bool(tests)
        and len(names) == len(tests)
        and all(_name(name) and name.startswith("test_") for name in names),
        "invalid test names",
    )
    grammar = grammar_type(public_functions, names, bool(pytest_imports))
    predicted = tuple((node.name, grammar.test(node)) for node in tests)
    _require(1 <= sum(count for _, count in predicted) <= 10, "suite must collect 1..10 cases")
    return SuiteAdmission(hashlib.sha256(raw).hexdigest(), predicted, grammar_version)
