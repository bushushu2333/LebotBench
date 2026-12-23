"""LebotBench's offline rule-patch judge. Never run submitted code or open user files."""
import ast
import json
import operator as op
import re

from challenges_cases import CASES

VERSION = "rules-1"
_MAX = 10**12
_UNARY = {ast.USub: op.neg, ast.UAdd: op.pos, ast.Not: op.not_, ast.Invert: op.invert}
_BINARY = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.FloorDiv: op.floordiv,
           ast.Mod: op.mod, ast.BitAnd: op.and_, ast.BitOr: op.or_, ast.BitXor: op.xor,
           ast.LShift: op.lshift, ast.RShift: op.rshift}
_CMP = {ast.Eq: op.eq, ast.NotEq: op.ne, ast.Lt: op.lt, ast.LtE: op.le,
        ast.Gt: op.gt, ast.GtE: op.ge}
_FUNCS = {"abs": abs, "min": min, "max": max, "int": int}
_RULES = """只返回一个 JSON 对象，键与原实现完全相同，值均为单行表达式字符串。整份答案最多 4096 个字符。不要附带解释。
每个事件更新一次。右侧只能读取事件字段和更新前的状态，各字段同时写入，不可引用刚算出的新值。
使用 Python 整数表达式。允许十进制整数、括号、+ - * // %、按位 & | ^ ~ << >>、比较、and or not、A if 条件 else B、min、max、abs、int。比较结果为 0 或 1。min 和 max 接收 2 到 16 个参数，移位量 0 到 31，整数绝对值最多 1000000000000。每个表达式最多 512 个 ASCII 字符、128 个语法节点、深度 24。"""


def _show(keys, values):
    return json.dumps(dict(zip(keys, values, strict=True)), separators=(',', ':'))


def _description(case):
    lines = [case.title, case.brief,
             "原实现（有缺陷） " + _show(case.fields, case.old),
             "一段连续回放，初始状态 " + _show(case.fields, case.initial)]
    state = case.initial
    for event in case.sample:
        state = case.advance(*state, *event)
        lines.append("输入 " + _show(case.inputs, event) + " → 更新后 " + _show(case.fields, state))
    lines.append(_RULES)
    return "\n".join(lines)


def catalog():
    """Return fresh, JSON-serializable public tasks. The judge's extra cases stay local."""
    items = []
    for key, case in CASES.items():
        category, number = key.split("-")
        difficulty = "easy" if int(number) < 3 else "medium" if int(number) < 7 else "hard"
        items.append(dict(id=key, category=category, title=case.title,
                          difficulty=difficulty, prompt=_description(case)))
    return items


def _check(node, names, depth=1):
    """Validate *all* branches, including those not taken in any given event."""
    if depth > 24:
        raise ValueError
    if type(node) is ast.Name and node.id in names:
        return
    if type(node) is ast.Constant and type(node.value) in (int, bool) and abs(node.value) <= _MAX:
        return
    if type(node) is ast.UnaryOp and type(node.op) in _UNARY:
        children = [node.operand]
    elif type(node) is ast.BinOp and type(node.op) in _BINARY:
        children = [node.left, node.right]
    elif type(node) is ast.BoolOp and type(node.op) in (ast.And, ast.Or):
        children = node.values
    elif type(node) is ast.Compare and all(type(c) in _CMP for c in node.ops):
        children = [node.left, *node.comparators]
    elif type(node) is ast.IfExp:
        children = [node.test, node.body, node.orelse]
    elif (type(node) is ast.Call and type(node.func) is ast.Name and
          node.func.id in _FUNCS and not node.keywords and
          (len(node.args) == 1 if node.func.id in ('abs', 'int') else 2 <= len(node.args) <= 16)):
        children = node.args
    else:
        raise ValueError
    for child in children:
        _check(child, names, depth + 1)


def _parse(expression, names):
    if type(expression) is not str or not 0 < len(expression) <= 512:
        raise ValueError
    if not re.fullmatch(r'[a-zA-Z0-9_ (),+*/%~&|^<>=!\-]+', expression):
        raise ValueError
    if re.search(r'\b0[xXoObB]|\d_\d', expression):
        raise ValueError
    tree = ast.parse(expression.strip(), mode="eval").body
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError
    _check(tree, names)
    return tree


def _read(node, env):
    """Interpret a previously checked arithmetic tree without dynamic name resolution."""
    kind = type(node)
    if kind is ast.Name:
        return env[node.id]
    if kind is ast.Constant:
        return int(node.value)
    if kind is ast.IfExp:
        return _read(node.body if _read(node.test, env) else node.orelse, env)
    if kind is ast.Compare:
        before = _read(node.left, env)
        for comparison, child in zip(node.ops, node.comparators):
            after = _read(child, env)
            if not _CMP[type(comparison)](before, after):
                return 0
            before = after
        return 1
    if kind is ast.BoolOp:
        for child in node.values:
            value = _read(child, env)
            if bool(value) == (type(node.op) is ast.Or):
                break
        return value
    if kind is ast.UnaryOp:
        value = _UNARY[type(node.op)](_read(node.operand, env))
    elif kind is ast.BinOp:
        left, right = _read(node.left, env), _read(node.right, env)
        if type(node.op) in (ast.LShift, ast.RShift) and not 0 <= right <= 31:
            raise ValueError
        value = _BINARY[type(node.op)](left, right)
    elif kind is ast.Call:
        value = _FUNCS[node.func.id](*(_read(child, env) for child in node.args))
    else:
        raise ValueError
    if abs(value) > _MAX:
        raise ValueError
    return int(value)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _answer(text, case):
    if type(text) is not str or not 1 <= len(text) <= 4096:
        raise ValueError
    text = text.strip()
    if text.startswith('```'):
        fenced = re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```', text, re.I | re.S)
        if not fenced:
            raise ValueError
        text = fenced[1]
    data = json.loads(text, object_pairs_hook=_unique)
    if type(data) is not dict or set(data) != set(case.fields):
        raise ValueError
    return [_parse(data[key], case.fields + case.inputs) for key in case.fields]


def grade(task_id: str, answer: str) -> dict:
    """Check every state transition. No model-produced text is returned to report templates."""
    case = CASES.get(task_id) if type(task_id) is str else None
    if not case:
        return dict(passed=False, reason="题目不存在", checks=0, total=0)
    traces = (case.sample, *case.traces)
    total = sum(map(len, traces))
    try:
        patch = _answer(answer, case)
    except (ValueError, RecursionError, SyntaxError, OverflowError):
        return dict(passed=False, reason="请检查 JSON 字段、表达式和长度限制", checks=0, total=total)
    checks = 0
    for trace in traces:
        state = case.initial
        for event in trace:
            before = dict(zip(case.fields + case.inputs, state + event, strict=True))
            state = case.advance(*state, *event)
            try:
                observed = tuple(_read(node, before) for node in patch)
            except (ArithmeticError, ValueError):
                return dict(passed=False, reason="除数、移位量或计算结果超出范围", checks=checks, total=total)
            checks += observed == state
    passed = checks == total
    return dict(passed=passed, reason="验收通过" if passed else "状态更新与需求不符",
                checks=checks, total=total)
