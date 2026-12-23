"""Synthetic, deterministic projects for the public rule-patch track.

Each function is a trusted transition oracle, never a submitted expression.
Inputs are tuples of bounded integers, not objects from the user's computer.
"""
from dataclasses import dataclass
from itertools import product
from random import Random
from typing import Callable


@dataclass(frozen=True)
class Case:
    title: str
    brief: str
    fields: tuple
    initial: tuple
    inputs: tuple
    old: tuple
    sample: tuple
    traces: tuple
    advance: Callable


CASES = {}


def task(key, title, brief, fields, initial, inputs, old, sample, *traces):
    def install(advance):
        if key in CASES:
            raise RuntimeError("Duplicate case")
        CASES[key] = Case(title, brief, tuple(fields.split()), initial, tuple(inputs.split()),
                          old, tuple(sample), tuple(tuple(t) for t in traces), advance)
        return advance
    return install


def varied(seed, *axes):
    rng = Random(seed)
    return [tuple(rng.choice(axis) for axis in axes) for _ in range(96)]


def unary(*values):
    return [(v,) for v in values]


# Backend and data processing

@task("code-01", "修复列表接口的越界分页",
      "每次请求独立。记录数 total 非负。把 skip 限制在 0 到 total 作为 start，"
      "把请求条数 take 限制在 1 到 100。stop 是不超过 total 的结束下标（不含），后面还有数据时 more 为 1。",
      "start stop more", (0, 0, 0), "total skip take",
      ("skip", "skip+take", "skip+take<=total"),
      [(35, -2, 40), (55, 12, 5)],
      product((0, 1, 72, 180), (-1, 0, 1, 68, 181), (-9, 0, 1, 4, 99, 100, 101)),
      varied(101, range(2000), range(-30, 500), range(-5, 120)))
def page_slice(start, stop, more, total, skip, take):
    begin = min(total, max(skip, 0))
    end = min(total, begin + max(1, min(100, take)))
    return begin, end, int(end < total)


@task("code-02", "修复仓库库存的整单拒收",
      "delta 为本次库存变动，可正可负。变动后 stock 必须在 0 到 500 之间（含两端）。"
      "超出时拒绝本次整笔变动，保留原库存，并将累计拒绝次数 refused 加 1。",
      "stock refused", (25, 0), "delta", ("max(0, min(500,stock+delta))", "refused"),
      unary(-26, -25, 500), unary(475, 0, 1, -501, -500, 400, 100, 100),
      varied(102, range(-600, 601)))
def inventory(stock, refused, delta):
    if not 0 <= stock + delta <= 500:
        return stock, refused + 1
    return stock + delta, refused


@task("code-03", "让批量导入订单支持重复提交",
      "每次收到一笔订单，oid 为 0 到 15，cents 是金额。金额为负的记录完全忽略。"
      "只接受该 oid 的第一条有效记录，把 seen 第 oid 位设为 1，并更新已收订单数 orders 和总金额 gross。"
      "二进制最低位为第 0 位。再次出现同一 oid 时保留首次金额。",
      "seen orders gross", (0, 0, 0), "oid cents",
      ("seen | (1<<oid)", "orders+1", "gross+cents"),
      [(1, 200), (1, 99), (3, 0)],
      [(15, -1), (15, 0), (15, 20), (0, 0), (0, 2), (3, -20), (3, 22)],
      varied(103, range(16), (-4, 0, 1, 7, 41, 865, 90032)))
def order_batch(seen, orders, gross, oid, cents):
    bit = 1 << oid
    if cents < 0 or seen & bit:
        return seen, orders, gross
    return seen | bit, orders + 1, gross + cents


@task("code-04", "修正同步服务的退避计时器",
      "每次经过 dt 秒（非负）后尝试同步。先从剩余等待 wait 扣去 dt，最小为 0。"
      "仍需等待则略过这次尝试，即使 ok=1 也无效。可尝试时，成功 ok=1 清零 failures 和 wait。"
      "失败 ok=0 则连续失败次数 failures 加 1，上限 5，接下来分别等 1、2、4、8、16 秒。",
      "failures wait", (0, 0), "dt ok", ("0 if ok else failures+1", "0 if ok else 1"),
      [(0, 0), (1, 0), (1, 1), (1, 1)],
      [(0, 0), (0, 0), (1, 0), (2, 0), (4, 0), (8, 0), (16, 0), (15, 1), (1, 1)],
      varied(104, (0, 1, 2, 3, 4, 7, 8, 15, 16, 90), (0, 0, 0, 1)))
def retries(failures, wait, dt, ok):
    if wait > dt:
        return failures, wait - dt
    if ok:
        return 0, 0
    n = min(5, failures + 1)
    return n, (1, 2, 4, 8, 16)[n - 1]


@task("code-05", "修复分块读取文件时多算一行的问题",
      "每次收到 byte。CR=13 立即累计一行，LF=10 也累计一行，但紧随 CR 的 LF 不重复计数。"
      "其余 0 到 255 的字节都是正文。输入 -1 表示文件结束，若尚有正文未换行才补计一行。"
      "rows 跨文件累计。cr 表示上个输入是 CR。dirty 表示当前行已收到正文，换行和文件结束都将它清零。",
      "rows cr dirty", (0, 0, 0), "byte",
      ("rows+(byte==10)", "byte==13", "byte>0"),
      unary(65, 13, 10, 66, -1), unary(13, 13, 10, 10, -1, 0, -1, -1, 13, -1, 10),
      varied(105, (0, 9, 10, 13, 20, 85, 255, -1)))
def line_count(rows, cr, dirty, byte):
    if byte == -1:
        return rows + dirty, 0, 0
    if byte == 13:
        return rows + 1, 1, 0
    if byte == 10:
        return rows + 1 - cr, 0, 0
    return rows, 0, 1


@task("code-06", "统一结账页和发票的分币舍入",
      "每笔订单独立。金额单位为分。先算折后货款 net，即 amount 乘 rate 再除以 100，四舍五入到整数分。"
      "可用积分 points 每点抵 1 分，但 used 不能超过 net 的 20%（向下取整）。net 满 5000 免运费，"
      "否则加 600 分，连零元单也适用。pay 是抵扣后加上运费的应付额。所有输入非负，rate 在 0 到 100。",
      "net used pay", (0, 0, 0), "amount rate points",
      ("amount*rate//100", "points", "amount*rate//100-points"),
      [(9999, 50, 1200), (500, 100, 20)],
      product((0, 1, 5, 50, 4999, 5000, 10000), (0, 1, 50, 99, 100), (0, 1, 1000, 5000)),
      varied(106, range(100000), range(101), range(20000)))
def invoice(net, used, pay, amount, rate, points):
    whole, fraction = divmod(amount * rate, 100)
    price = whole + int(fraction >= 50)
    redeemed = min(points, price // 5)
    return price, redeemed, price - redeemed + (0 if price >= 5000 else 600)


@task("code-07", "修复带余数的接口限流器",
      "令牌桶容量 10 枚，每 3 毫秒生成 1 枚。每次从上次请求后经过 dt 毫秒再请求 cost 枚。"
      "先补充，连同之前余下的毫秒数 rem 一起折算。达到或超过容量时，丢弃所有溢出和余数。"
      "足够则一次扣足 cost，不足则完全不扣并累计 denied。输出整数令牌 tokens、余数 rem（0 到 2）及拒绝次数。"
      "dt 非负，cost 在 1 到 12。",
      "tokens rem denied", (10, 0, 0), "dt cost",
      ("max(0,min(10,tokens+dt//3)-cost)", "dt%3", "denied+(tokens<cost)"),
      [(2, 10), (2, 1), (1, 1), (9, 4)],
      [(100, 12), (2, 9), (1, 3), (2, 2), (31, 9), (2, 2), (1, 2)],
      varied(107, (0, 1, 2, 3, 4, 5, 8, 13, 29, 30, 31), range(1, 13)))
def bucket(tokens, rem, denied, dt, cost):
    ticks = min(30, 3 * tokens + rem + dt)
    if ticks >= 3 * cost:
        ticks -= 3 * cost
    else:
        denied += 1
    return ticks // 3, ticks % 3, denied


@task("code-08", "修复乱序消息的滑动去重窗口",
      "消息序号 seq 为 0 到 10000。top 保存至今见过的最大序号。位图 mask 只保留最近 8 个序号的接收记录，"
      "第 i 位表示 top-i 已接收，最低位是第 0 位。更大序号使窗口前移。窗口内未收到过的新消息令 accepted 加 1。"
      "重复消息和比 top 小 8 或更多的旧消息不改变任何值。首条必接收。",
      "top mask accepted", (-1, 0, 0), "seq",
      ("max(top,seq)", "1", "accepted+(seq!=top)"),
      unary(2, 5, 4, 2, 12), unary(0, 0, 1, 8, 7, 0, 8, 1000, 999, 992, 993, 1001, 10000),
      [(32*i+j,) for i in range(12) for j in (0, 3, 6, 5, 1, 1, 2, 10, 3, 9, 4)])
def messages(top, mask, accepted, seq):
    window = {top - i for i in range(8) if mask & (1 << i)}
    if seq <= top - 8 or seq in window:
        return top, mask, accepted
    window.add(seq)
    new_top = max(window)
    return new_top, sum(1 << (new_top - n) for n in window if new_top - n < 8), accepted + 1


# UI state, layout and request handling

@task("web-01", "修复窄屏卡片列表的横向溢出",
      "每次收到非负的容器可用宽度 width，单位为像素。宽度小于 600 时 cols 为 1，"
      "600 到 999 为 2，1000 及以上为 4。相邻卡片间距 16，两端无额外间距。"
      "card 应是所有卡片等宽且不溢出的最大整数宽度。",
      "cols card", (1, 0), "width", ("2", "width//2"),
      unary(360, 800, 1440), unary(0, 1, 599, 600, 601, 999, 1000, 1001),
      varied(201, range(2560)))
def cards(cols, card, width):
    n = 1 if width < 600 else 2 if width < 1000 else 4
    return n, (width + 16) // n - 16


@task("web-02", "修复轮播图键盘导航",
      "每次先更新图片数 size（非负），再移动 step 张，可向前或向后多张。空列表时 index 一律为 -1。"
      "非空时先把旧 index 限制在 0 到 size-1，再移动并首尾循环。",
      "index", (0,), "size step", ("max(0,index+step)",),
      [(4, -1), (2, 1), (0, 2)],
      [(0, 0), (3, 0), (3, 4), (1, -11), (0, -1), (10, -2)],
      varied(202, range(10), range(-16, 17)))
def carousel(index, size, step):
    if not size:
        return (-1,)
    start = max(0, min(size - 1, index))
    return ((start + step) % size,)


@task("web-03", "筛选和刷新时恢复正确页码",
      "表格每页 10 条，下标从第 1 页开始。total 是筛选后的总条数，pages 为总页数，空表仍按 1 页算。"
      "op=0 刷新时保留旧页。op=1 筛选变化时回到第 1 页。op=2 跳转到指定 target 页。"
      "无论何种操作，最终 page 必须落在 1 到 pages 之间。",
      "pages page", (1, 1), "op total target", ("total//10", "target"),
      [(2, 47, 5), (0, 37, 0), (1, 37, 5)],
      product((0, 1, 2), (0, 1, 10, 11, 51), (-1, 0, 2, 10)),
      varied(203, (0, 1, 2), range(1000), range(-5, 120)))
def pager(pages, page, op, total, target):
    count = max(1, (total + 9) // 10)
    wanted = (page, 1, target)[op]
    return count, min(count, max(1, wanted))


@task("web-04", "避免旧搜索结果覆盖新页面",
      "op=0 发起搜索，rid 是新的请求编号。记录为 latest，busy 置 1，保留已显示的 result。"
      "op=1 收到成功结果，op=2 收到失败结果。只有当前仍在等待且 rid 等于 latest 时才处理返回，"
      "将 busy 清零，成功时把 result 更新为 value，失败时保留旧 result。其余返回完全忽略。",
      "latest busy result", (0, 0, -1), "op rid value",
      ("rid", "op==0", "value if op==1 else result"),
      [(0, 1, 0), (0, 2, 0), (1, 1, 8), (1, 2, 13)],
      [(1, 0, 1), (0, 7, 0), (2, 1, 0), (2, 7, 0), (1, 7, 34), (0, 3, 0), (1, 3, 0), (1, 3, 14)],
      [event for i in range(1, 24) for event in
       [(0, i, 0), (1, i - 1, i), (2 if i % 3 else 1, i, 17 * i), (1, i, 4)]])
def search(latest, busy, result, op, rid, value):
    if not op:
        return rid, 1, result
    if not busy or latest != rid:
        return latest, busy, result
    return latest, 0, value if op == 1 else result


@task("web-05", "保留表格跨页勾选状态",
      "用 16 位整数位图表示行，最低位是第 0 行。selected 表示已勾选的所有行，visible 表示当前页可见行。"
      "toggle=0 只切页，不改变勾选。toggle=1 点击本页全选框，如果可见行已全部勾选则清除本页，否则全选本页。"
      "不可见行始终保留。操作后若非空的本页已全选，checked=1，否则为 0。只勾选本页一部分时 partial=1，否则为 0。",
      "selected checked partial", (0, 0, 0), "visible toggle",
      ("visible if toggle else selected", "selected==visible", "0"),
      [(3, 1), (6, 0), (6, 1), (3, 1)],
      [(0, 1), (65535, 1), (32768, 1), (65535, 0), (0, 0), (1, 1), (32769, 0)],
      varied(205, range(65536), (0, 1)))
def select_rows(selected, checked, partial, visible, toggle):
    if toggle:
        if visible & selected == visible:
            selected &= ~visible
        else:
            selected |= visible
    shown = selected & visible
    return selected, int(shown == visible != 0), int(0 < shown < visible)


@task("web-06", "虚拟滚动列表补齐半行和预加载",
      "列表有 total 行，每行高 24 像素。每次收到顶部滚动 offset 和正的视口高度 height，先把 offset 限制到"
      " 0 至 max(0,total*24-height)，保存为 y。渲染与视口有正面积重叠的行，并在两端各预加载最多 2 行。"
      "first 为渲染起始下标，stop 为不含的结束下标，均限制在 0 到 total。空表两个下标都为 0。",
      "y first stop", (0, 0, 0), "total offset height",
      ("offset", "offset//24", "(offset+height)//24"),
      [(80, 74, 48), (3, 74, 60)],
      product((0, 1, 3, 50), (-1, 0, 23, 24, 120, 100000), (1, 23, 24, 25, 1000)),
      varied(206, range(1000), range(-50, 20000), range(1, 845)))
def virtual_list(y, first, stop, total, offset, height):
    scroll = max(0, min(offset, 24 * total - height))
    last = (scroll + height - 1) // 24
    return scroll, max(0, scroll // 24 - 2), min(total, last + 3)


@task("web-07", "重排看板时保持原卡片的键盘焦点",
      "看板有 12 张卡片，下标 0 到 11。focus 指向当前卡片。op=0 仅将焦点设置为 dst。"
      "op=1 把 src 卡片移到最终下标 dst，其他卡片保持相对顺序，焦点要继续指向同一张卡片。"
      "op=2 交换 src 与 dst 的卡片，焦点也跟随原卡片。op=0 时忽略 src。涉及的下标均有效。",
      "focus", (0,), "op src dst", ("dst if op==0 else focus",),
      [(0, 0, 3), (1, 0, 5), (2, 2, 6), (1, 6, 1)],
      [(op, a, b) for n in range(12) for op, a, b in
       [(0, 0, n), (1, 11, n), (2, 0, n), (1, 0, 11), (1, n, n), (2, n, 0)]],
      varied(207, (0, 1, 2), range(12), range(12)))
def board_focus(focus, op, src, dst):
    if not op:
        return (dst,)
    board = list(range(12))
    if op == 1:
        board.insert(dst, board.pop(src))
    else:
        board[src], board[dst] = board[dst], board[src]
    return (board.index(focus),)


@task("web-08", "退出嵌套弹窗后恢复焦点",
      "focus 为当前焦点编号，depth 为弹窗层数，上限 4。history 是每层 4 位的焦点栈，低 4 位保存最近一次打开前的焦点。"
      "op=0 直接把 focus 改为 target。op=1 打开新弹窗，先将旧焦点压栈，把 focus 改为 target，层数加 1。"
      "op=2 关闭最上层，从栈中弹出并恢复焦点，层数减 1。栈满时打开、栈空时关闭均不改变任何字段。target 在 0 到 15。",
      "focus depth history", (1, 0, 0), "op target",
      ("target", "depth+(op==1)-(op==2)", "focus"),
      [(1, 4), (0, 6), (1, 9), (2, 0)],
      [(2, 0), (0, 0), (1, 15), (1, 12), (1, 5), (1, 2), (1, 4)] + [(2, 0)] * 6,
      varied(208, (0, 1, 2), range(16)))
def modal_stack(focus, depth, history, op, target):
    stack = [(history >> (4 * i)) & 15 for i in reversed(range(depth))]
    if op == 0:
        focus = target
    elif op == 1 and depth < 4:
        stack.append(focus)
        focus = target
    elif op == 2 and depth:
        focus = stack.pop()
    packed = 0
    for value in stack:
        packed = (packed << 4) | value
    return focus, len(stack), packed


# Game mechanics. The host supplies deterministic input events, not wall time.

@task("game-01", "重开关卡后清空本局得分",
      "reset=1 时重新开始，本局 score 清零并忽略本次 points。reset=0 时将 points 加到 score，得分下限为 0。"
      "best 始终保存包括本次在内的历史最高分，重开不清除。",
      "score best", (0, 0), "reset points", ("score+points", "max(best,score)"),
      [(0, 7), (0, 5), (1, 9), (0, -1)],
      [(0, 1), (0, -50), (1, 0), (1, 45), (0, 22), (0, -1)],
      varied(301, (0, 0, 0, 1), range(-10, 25)))
def reset_level(score, best, reset, points):
    now = 0 if reset else max(0, score + points)
    return now, max(now, best)


@task("game-02", "限制玩家移动范围并保留角色尺寸",
      "画布为 640×360，角色宽 32 高 48，x、y 表示角色左上角。每帧分别移动 dx、dy 像素。"
      "两轴独立限制，必须让角色完整留在画布内，允许恰好贴边。",
      "x y", (300, 100), "dx dy", ("min(640,x+dx)", "min(360,y+dy)"),
      [(600, -200), (-8, 28)],
      [(308, 212), (1, 1), (-608, -312), (-1, -1), (640, 360)],
      varied(302, range(-500, 500), range(-400, 400)))
def screen(x, y, dx, dy):
    return min(608, max(0, x + dx)), min(312, max(0, y + dy))


@task("game-03", "暂停时冻结角色与关卡计时",
      "每帧先处理 toggle。为 1 时翻转暂停位 paused，为 0 时沿用。若本帧已暂停则剩余时间 left 和位置 x 均冻结。"
      "未暂停时，实际运动时长不超过剩余时间，从 left 扣去实际时长，x 增加 speed 乘实际时长。"
      "dt 是本帧时长，非负。speed 可为负。时间归零仍能切换暂停。",
      "paused left x", (0, 120, 0), "toggle dt speed",
      ("paused ^ toggle", "max(0,left-dt)", "x+speed*dt"),
      [(0, 5, 2), (1, 8, 2), (1, 200, -1)],
      [(1, 500, 1), (0, 1, 2), (1, 119, 1), (0, 2, 10), (0, 1, 20)],
      varied(303, (0, 1), range(7), range(-8, 9)))
def pause(paused, left, x, toggle, dt, speed):
    frozen = int(paused != toggle)
    elapsed = 0 if frozen else min(left, dt)
    return frozen, left - elapsed, x + speed * elapsed


@task("game-04", "防止高速移动时穿过障碍",
      "每次提供一条独立的一维运动轨迹。角色初始占据 [x,x+8)，墙占据 [wall,wall+4)，初始不重叠。"
      "角色希望向右移动 dx（负数为向左）。若路径会与墙重叠，停在首次贴墙位置并令 blocked=1。"
      "刚好贴墙且走完整段时 blocked=0。输出最终左边界 end 和 blocked，不限制场地边界。",
      "end blocked", (0, 0), "x wall dx",
      ("x+dx", "wall<=x+dx<wall+4"),
      [(0, 15, 35), (50, 16, -30), (0, 12, 4)],
      [(x, x + gap, dx) for x in (-15, 2, 34) for gap in (-18, -4, 8, 26)
       for dx in (-42, -14, -1, 0, 1, 14, 18, 19, 83)])
def sweep(end, blocked, x, wall, dx):
    target = x + dx
    if x < wall:
        reached = min(target, wall - 8)
    else:
        reached = max(target, wall + 4)
    return reached, int(reached != target)


@task("game-05", "修复受伤后的无敌时间和复活",
      "每次先从无敌剩余时间 shield 扣去 dt，最低 0。若 revive=1，直接回到 hp=100、shield=3，忽略伤害。"
      "否则仅当扣时后无护盾、hp 大于 0 且 damage 大于 0 才受伤。扣除 damage，hp 最少为 0。"
      "受伤后仍存活则重新获得 3 个时间单位护盾，死亡时护盾清零。dt、damage 非负。",
      "hp shield", (100, 0), "dt damage revive",
      ("max(0,hp-damage)", "3 if damage else shield"),
      [(0, 15, 0), (2, 60, 0), (1, 85, 0), (0, 9, 1)],
      [(0, 0, 0), (1, 1, 0), (3, 150, 0), (1, 1, 0), (4, 999, 1), (4, 30, 0)],
      varied(305, range(5), (0, 1, 30, 75, 100), (0, 0, 0, 0, 1)))
def damage(hp, shield, dt, damage, revive):
    if revive:
        return 100, 3
    timer = max(0, shield - dt)
    if timer or hp == 0 or damage == 0:
        return hp, timer
    left = max(0, hp - damage)
    return left, 3 if left else 0


@task("game-06", "把连续发射改为按下触发",
      "每帧先从冷却时间 cool 扣去 dt，最低 0。只有按键 key 从上一帧的 0 变为 1、冷却已结束、"
      "且弹药 ammo 大于 0 时才发射一发，ammo 减 1，cool 重置为 5。冷却中按下不排队，长按不能连发。"
      "如果 reload=1，本帧直接把 ammo 补到 6，保留扣时后的 cool，不发射。无论如何 held 更新为本帧 key。"
      "key、reload 为 0 或 1，dt 非负。",
      "ammo cool held", (6, 0, 0), "key dt reload",
      ("ammo-key", "5 if key else 0", "key"),
      [(1, 1, 0), (1, 8, 0), (0, 0, 0), (1, 0, 0)],
      [(1, 5, 0), (0, 0, 0)] * 9 + [(1, 0, 1), (1, 5, 0)],
      varied(306, (0, 1), (0, 1, 4, 5, 6), (0, 0, 0, 1)))
def trigger(ammo, cool, held, key, dt, reload):
    wait = max(0, cool - dt)
    if reload:
        ammo = 6
    elif key and not held and ammo and wait == 0:
        ammo -= 1
        wait = 5
    return ammo, wait, key


@task("game-07", "修复存档恢复与暂停冲突",
      "op=0 走一步，仅在未暂停时把 delta 加到 x，限制在 0 到 255。op=1 翻转 paused。"
      "op=2 保存当前位置 x 和暂停位 paused，编码为 2*x+paused 写入 slot。op=3 有存档时恢复 x、paused，保留存档。"
      "op=4 重新开始，x 和 paused 归零，保留存档。op=5 删除存档，仅把 slot 置为 -1。"
      "未存档时读取无效。暂停仅阻止走步。每次操作后若 x 超过历史最远位置 record 就更新它，任何操作都不能清空纪录。",
      "x paused slot record", (0, 0, -1, 0), "op delta",
      ("x+delta if op==0 else x", "paused ^ (op==1)", "x if op==2 else slot", "max(record,x)"),
      [(0, 9), (1, 0), (2, 0), (4, 0), (3, 0)],
      [(3, 8), (2, 1), (0, 300), (3, 0), (0, 17), (2, 0), (5, 0), (3, 0), (0, -18)],
      varied(307, (0, 0, 0, 1, 2, 3, 4, 5), range(-100, 400)))
def checkpoint(x, paused, slot, record, op, delta):
    if op == 0 and not paused:
        x = min(255, max(0, x + delta))
    if op == 1:
        paused = 1 - paused
    if op == 2:
        slot = 2 * x + paused
    if op == 3 and slot >= 0:
        x, paused = divmod(slot, 2)
    if op == 4:
        x, paused = 0, 0
    if op == 5:
        slot = -1
    return x, paused, slot, max(x, record)


@task("game-08", "修复掉帧后的多次反弹",
      "小球在一维闭区间 [0,100] 运动，direction=1 向右，-1 向左。每帧沿当前方向走 dist 个单位，"
      "遇到任一端点马上反向，走完剩余路程。恰好停在端点也要反向。输出最终位置 x、下一帧方向 direction "
      "和累积碰壁次数 hits。dist 为 0 到 10000 的整数，可能一帧多次碰壁。",
      "x direction hits", (15, 1, 0), "dist",
      ("(x+direction*dist)%100", "direction", "hits+(x+dist>=100)"),
      unary(85, 210, 90), unary(0, 84, 1, 0, 100, 100, 200, 10000, 9999, 1),
      varied(308, range(10001)))
def ricochet(x, direction, hits, dist):
    while dist:
        length = min(dist, 100 - x if direction > 0 else x)
        x += length * direction
        dist -= length
        if x in (0, 100):
            direction = -direction
            hits += 1
    return x, direction, hits
