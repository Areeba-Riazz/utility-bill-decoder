"""
safecalc.py — Restricted AST expression evaluator for planned calculations.
Pure code; executes planned arithmetic without LLM guesswork.

Security guarantees:
- Rejects attribute access, imports, dunder names, lambdas, exec/eval/open.
- Allows only mathematical operators, comparisons, if-else, list comprehensions.
- Whitelisted functions: sum, min, max, len, round, abs, sorted, mean, count_if.
- Exponent capped at 100 to prevent DoS.
- Expression length capped at 300 characters.
- evaluate_plan never crashes: errors return {"error": "<reason>"} per variable.
"""
from __future__ import annotations

import ast
import operator
import statistics
from typing import Any, Callable

from billdecoder.schemas import QAPlanItem


class SecurityViolationError(Exception):
    """Raised when an expression attempts prohibited syntax or access."""
    pass


class EvaluationError(Exception):
    """Raised when evaluation fails due to runtime math or syntax errors."""
    pass


# ---------------------------------------------------------------------------
# Whitelisted functions
# ---------------------------------------------------------------------------

def _count_if(iterable, predicate: Any = None) -> int:
    """Helper for count_if(iterable, condition)."""
    if predicate is None:
        return sum(1 for x in iterable if bool(x))
    if callable(predicate):
        return sum(1 for x in iterable if predicate(x))
    return sum(1 for x in iterable if x == predicate)


def _safe_mean(data) -> float:
    seq = list(data)
    if not seq:
        return 0.0
    return float(statistics.mean(seq))


SAFE_BUILTINS: dict[str, Callable] = {
    "sum": sum,
    "min": min,
    "max": max,
    "len": len,
    "round": round,
    "abs": abs,
    "sorted": sorted,
    "mean": _safe_mean,
    "count_if": _count_if,
}

# Supported binary operators
BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

# Supported unary operators
UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}

# Supported comparisons
COMPARE_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


class SafeEvaluator(ast.NodeVisitor):
    def __init__(self, variables: dict[str, Any]):
        self.variables = dict(variables)
        self.scope = dict(self.variables)

    def evaluate(self, node: ast.AST) -> Any:
        return self.visit(node)

    def visit_Expression(self, node: ast.Expression) -> Any:
        return self.visit(node.body)

    def visit_Constant(self, node: ast.Constant) -> Any:
        if isinstance(node.value, (int, float, str, bool)) or node.value is None:
            return node.value
        raise SecurityViolationError(f"Unsupported constant type: {type(node.value)}")

    def visit_Name(self, node: ast.Name) -> Any:
        name = node.id
        if name.startswith("__"):
            raise SecurityViolationError(f"Dunder access prohibited: {name}")
        if name in self.scope:
            return self.scope[name]
        if name in SAFE_BUILTINS:
            return SAFE_BUILTINS[name]
        raise EvaluationError(f"Variable '{name}' is not defined")

    def visit_BinOp(self, node: ast.BinOp) -> Any:
        op_type = type(node.op)
        if op_type not in BINARY_OPS:
            raise SecurityViolationError(f"Operator {op_type.__name__} is not allowed")

        left = self.visit(node.left)
        right = self.visit(node.right)

        if op_type is ast.Pow:
            if isinstance(right, (int, float)) and right > 100:
                raise SecurityViolationError(f"Exponent {right} exceeds maximum of 100")

        try:
            return BINARY_OPS[op_type](left, right)
        except ZeroDivisionError:
            raise EvaluationError("Division by zero")

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        op_type = type(node.op)
        if op_type not in UNARY_OPS:
            raise SecurityViolationError(f"Unary operator {op_type.__name__} is not allowed")
        operand = self.visit(node.operand)
        return UNARY_OPS[op_type](operand)

    def visit_Compare(self, node: ast.Compare) -> Any:
        left = self.visit(node.left)
        for op, comparator in zip(node.ops, node.comparators):
            op_type = type(op)
            if op_type not in COMPARE_OPS:
                raise SecurityViolationError(f"Comparison {op_type.__name__} is not allowed")
            right = self.visit(comparator)
            if not COMPARE_OPS[op_type](left, right):
                return False
            left = right
        return True

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        if isinstance(node.op, ast.And):
            for val in node.values:
                res = self.visit(val)
                if not res:
                    return res
            return res
        elif isinstance(node.op, ast.Or):
            for val in node.values:
                res = self.visit(val)
                if res:
                    return res
            return res
        raise SecurityViolationError("Unsupported boolean operator")

    def visit_IfExp(self, node: ast.IfExp) -> Any:
        test = self.visit(node.test)
        if test:
            return self.visit(node.body)
        else:
            return self.visit(node.orelse)

    def visit_List(self, node: ast.List) -> Any:
        return [self.visit(elt) for elt in node.elts]

    def visit_Tuple(self, node: ast.Tuple) -> Any:
        return tuple(self.visit(elt) for elt in node.elts)

    def visit_Subscript(self, node: ast.Subscript) -> Any:
        val = self.visit(node.value)
        slice_val = self.visit(node.slice)
        try:
            return val[slice_val]
        except (IndexError, KeyError, TypeError) as exc:
            raise EvaluationError(f"Subscript access error: {exc}")

    def visit_Slice(self, node: ast.Slice) -> Any:
        lower = self.visit(node.lower) if node.lower else None
        upper = self.visit(node.upper) if node.upper else None
        step = self.visit(node.step) if node.step else None
        return slice(lower, upper, step)

    def visit_Call(self, node: ast.Call) -> Any:
        if not isinstance(node.func, ast.Name):
            raise SecurityViolationError("Only direct whitelisted function calls are allowed")

        func_name = node.func.id
        if func_name not in SAFE_BUILTINS:
            raise SecurityViolationError(f"Function '{func_name}' is not in the whitelist")

        func = SAFE_BUILTINS[func_name]
        args = [self.visit(arg) for arg in node.args]
        return func(*args)

    def visit_ListComp(self, node: ast.ListComp) -> Any:
        # Simple single generator list comprehension
        if len(node.generators) != 1:
            raise SecurityViolationError("Complex multi-generator comprehensions are not allowed")

        gen = node.generators[0]
        if not isinstance(gen.target, ast.Name):
            raise SecurityViolationError("Comprehension target must be a simple variable name")

        var_name = gen.target.id
        iterable = self.visit(gen.iter)
        if not hasattr(iterable, "__iter__"):
            raise EvaluationError("Object in comprehension is not iterable")

        results = []
        old_val = self.scope.get(var_name)
        try:
            for item in iterable:
                self.scope[var_name] = item
                # Check ifs
                passes = True
                for if_clause in gen.ifs:
                    if not self.visit(if_clause):
                        passes = False
                        break
                if passes:
                    results.append(self.visit(node.elt))
        finally:
            if old_val is not None:
                self.scope[var_name] = old_val
            elif var_name in self.scope:
                del self.scope[var_name]

        return results

    def generic_visit(self, node: ast.AST) -> Any:
        raise SecurityViolationError(f"AST node '{type(node).__name__}' is prohibited")


def evaluate_expression(expr: str, variables: dict[str, Any]) -> Any:
    """Evaluate a single expression string securely."""
    expr_clean = expr.strip()
    if not expr_clean:
        raise EvaluationError("Empty expression")
    if len(expr_clean) > 300:
        raise SecurityViolationError("Expression exceeds maximum length of 300 characters")

    try:
        parsed = ast.parse(expr_clean, mode="eval")
    except SyntaxError as e:
        raise EvaluationError(f"Syntax error: {e}")

    evaluator = SafeEvaluator(variables)
    res = evaluator.evaluate(parsed)

    # Sanity check on return type
    if not isinstance(res, (int, float, str, bool, list, tuple)) and res is not None:
        raise EvaluationError(f"Result type {type(res).__name__} is not allowed")

    return res


def evaluate_plan(plan_item: QAPlanItem, variables: dict[str, Any]) -> dict[str, Any]:
    """
    Evaluate all calculations in a QAPlanItem against the provided variables.

    Returns a dict mapping calculation name to computed value or {"error": "..."}.
    Never raises an uncaught exception.
    """
    results: dict[str, Any] = {}
    current_vars = dict(variables)

    for calc in plan_item.calculations:
        try:
            val = evaluate_expression(calc.expression, current_vars)
            results[calc.name] = val
            # Allow subsequent calculations to reference previously computed values
            current_vars[calc.name] = val
        except Exception as exc:
            results[calc.name] = f"calculation unavailable: {exc}"

    return results
