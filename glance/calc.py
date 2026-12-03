"""Safe calculator: evaluates arithmetic via a whitelisted AST (no eval of arbitrary code)."""

import ast
import math
import operator
import re

_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "π": math.pi}
_FUNCS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x),
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2,
    "exp": math.exp, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
    "factorial": math.factorial, "deg": math.degrees, "rad": math.radians,
    "min": min, "max": max, "pow": pow,
}
_LOOKS_LIKE_MATH = re.compile(r"[\d)π]\s*[-+*/^%×÷]|[a-z]+\s*\(|^\s*[-+]?\s*(pi|e|tau|π)\b", re.I)


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("exponent too large")
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        args = [_eval(a) for a in node.args]
        if node.func.id == "factorial" and (args[0] > 500 or args[0] != int(args[0])):
            raise ValueError("factorial out of range")
        if node.func.id == "factorial":
            args[0] = int(args[0])
        return _FUNCS[node.func.id](*args)
    raise ValueError("unsupported expression")


def format_number(value) -> str:
    if isinstance(value, bool):
        raise ValueError
    if isinstance(value, int):
        return str(value) if abs(value) < 10**30 else f"{value:.12e}"
    if math.isnan(value) or math.isinf(value):
        raise ValueError("not finite")
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.12g}"


def evaluate(query: str):
    """Return the formatted result string, or None if the query isn't math."""
    expr = query.strip().rstrip("=").strip()
    if not expr or not _LOOKS_LIKE_MATH.search(expr):
        return None
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace("π", "pi")
    expr = re.sub(r"(\d)\s*\(", r"\1*(", expr)  # 2(3+4) -> 2*(3+4)
    try:
        return format_number(_eval(ast.parse(expr, mode="eval")))
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError, RecursionError):
        return None
