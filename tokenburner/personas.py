# -*- coding: utf-8 -*-
"""请求内容生成。

拟人模式不再是一条条孤立的问题，而是以"会话"为单位：
一个会话 = 一个虚构项目的开发过程，包含需求、贴代码、报错、纠错、追问、
让他重写、让他解释 diff……上下文逐轮增长，输入 token 才是消耗的大头。

机器模式继续走批量结构化任务，单条更长。
"""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field

# ---------------------------------------------------------------- 素材

_PROJECTS = [
    ("订单服务", "Python 3.12 + FastAPI + PostgreSQL 16", "要给订单加一个幂等创建接口"),
    ("日志采集器", "Go 1.22 + Kafka", "要处理上游突发流量并且不丢日志"),
    ("前端工作台", "React 19 + TypeScript + Vite", "搜索框输入时卡顿严重"),
    ("数据清洗脚本", "Python + pandas", "要把一批脏 CSV 整理成结构化 JSON"),
    ("网关限流", "Node 20 + Redis", "要支持突发流量且不能误伤正常用户"),
    ("移动端同步", "Kotlin + Room + Retrofit", "离线编辑后同步冲突处理不对"),
    ("推荐服务", "Java 21 + Spring Boot", "召回链路偶发超时，需要定位"),
    ("CLI 工具", "Rust + clap", "要加进度条和断点续传"),
    ("监控面板", "Vue 3 + ECharts", "大数据量下图表渲染很慢"),
    ("文件服务", "Python + boto3 + S3", "大文件分片上传经常失败"),
    ("支付回调", "PHP 8.3 + Laravel", "重复回调导致重复发货"),
    ("任务调度", "Python + Celery", "周期性任务偶发不执行"),
]

_STYLES = [
    "直接给能跑的代码，别绕。",
    "先说结论，再给代码，最后说注意点。",
    "按生产标准来，异常处理要完整。",
    "我比较急，先给最小可用版本。",
    "如果有多种方案，列一下取舍。",
    "注释写清楚，团队里有新人。",
    "不要解释基础概念，我懂。",
]

_COMPLAINTS = [
    "这段跑不起来，报错了。",
    "能跑，但是结果不对。",
    "性能还是不行，比之前更慢。",
    "这里有个边界情况没覆盖到。",
    "线上出现了一个我没想过的输入。",
    "同事 review 说这样写有问题。",
    "我按你说的改了，现在编译不过。",
    "这个方案在并发下会出问题吧？",
]

_FOLLOWUPS = [
    "再帮我加一下重试和超时。",
    "如果 QPS 涨十倍，哪里会先崩？",
    "帮我写对应的单元测试。",
    "把这个逻辑抽成一个函数。",
    "加一下日志，方便排查。",
    "这个能不能做成可配置的？",
    "帮我改写成异步版本。",
    "如果我要支持多租户呢？",
    "给我解释一下你刚才那几行。",
    "再给我一个更简单的写法。",
    "这个错误处理是不是太重了？",
    "帮我把这段加到文档里。",
]

_ERRORS = [
    ("TypeError: 'NoneType' object is not subscriptable", "第 42 行"),
    ("sqlalchemy.exc.IntegrityError: duplicate key value violates unique constraint", "插入那段"),
    ("ConnectionResetError: [WinError 10054]", "请求那一层"),
    ("panic: runtime error: index out of range [3] with length 3", "解析那段"),
    ("Uncaught (in promise) TypeError: Cannot read properties of undefined", "组件里"),
    ("java.util.concurrent.TimeoutException: null", "调用下游时"),
    ("ValueError: shapes (0,) and (3,) not aligned", "拼接的时候"),
    ("ECONNREFUSED 127.0.0.1:6379", "启动时"),
]

_CODE_SNIPPETS = [
    "def create_order(payload):\n    order = Order(**payload)\n    db.session.add(order)\n    db.session.commit()\n    return order.id\n",
    "func handle(c *gin.Context) {\n\tvar req Req\n\tif err := c.ShouldBindJSON(&req); err != nil {\n\t\treturn\n\t}\n\tgo process(req)\n\tc.JSON(200, gin.H{\"ok\": true})\n}\n",
    "const result = items.map(i => i.value).filter(Boolean).reduce((a, b) => a + b)\n",
    "async function sync() {\n  const local = await loadLocal()\n  for (const row of local) {\n    await api.push(row)\n  }\n}\n",
    "SELECT user_id, COUNT(*) FROM events WHERE ts > now() - interval '1 day' GROUP BY user_id\n",
]

_DEEP_TOPICS = [
    "为什么这里要用幂等键而不是唯一索引？",
    "这个锁的粒度还能再小一点吗？",
    "这个重试会不会把上游打挂？",
    "如果进程在 commit 之后、返回之前挂了怎么办？",
    "缓存和数据库不一致的时间窗有多大？",
    "这个方案在跨时区的时候会不会出错？",
    "为什么不用消息队列解耦？",
    "这里的背压是怎么传导的？",
]

_MACHINE_TASKS = [
    ("生成测试数据", "生成 {n} 条用户记录，字段包含 id、name、email、created_at、status，输出 JSON 数组。"),
    ("批量翻译", "把下面 {n} 条英文短语翻译成中文，保持编号，输出对照表。"),
    ("结构化抽取", "从一段产品描述里抽取名称、价格、规格、适用人群、卖点，输出 JSON。"),
    ("代码注释", "给下面这段函数逐行加中文注释，输出带注释的完整代码。"),
    ("枚举组合", "列出 {n} 种常见排序算法，给出时间复杂度、空间复杂度、稳定性、适用场景。"),
    ("改写扩写", "把下面这段话改写成三种不同语气，每种不少于 200 字。"),
    ("格式化转换", "把 CSV 数据转换成 Markdown 表格，保留所有列，空值填 -。"),
    ("测试用例", "生成 {n} 条软件测试用例，覆盖正常、边界、异常三类，输出表格。"),
    ("摘要压缩", "把下面这段长文压缩成 5 条要点，每条不超过 30 字。"),
    ("命名建议", "为这个模块给出 {n} 个候选命名，附一句理由。"),
    ("字段映射", "把下面的中文表头映射成英文变量名，并说明命名风格。"),
    ("正则生成", "为下面 {n} 种格式分别写一条正则，并给出匹配和不匹配的例子。"),
]

_LOREM = (
    "在一个分布式系统里，请求会经过网关、鉴权、路由、缓存和存储等多层组件，"
    "每一层都可能引入延迟或失败，因此需要统一的超时、重试和降级策略；"
    "同时可观测性必须跟上，否则故障只能靠猜。"
)

SYSTEM_HUMAN = (
    "你是一个资深软件工程师，正在和一位同事结对开发。"
    "回答要准确、可执行，代码要能直接运行，遇到不确定的地方要说明。"
)
SYSTEM_MACHINE = (
    "你是一个批量数据处理助手，严格按用户要求的格式输出，不要添加额外解释。"
)


def _rid() -> str:
    return uuid.uuid4().hex[:10]


# ---------------------------------------------------------------- 会话式拟人

@dataclass
class _Turn:
    role: str
    content: str


@dataclass
class HumanSession:
    """一个虚构项目的开发会话，上下文逐轮增长。"""

    rng: random.Random
    name: str = ""
    stack: str = ""
    goal: str = ""
    turns: list[_Turn] = field(default_factory=list)
    step: int = 0
    max_steps: int = 0
    goal_turns: int = 0

    def __post_init__(self) -> None:
        r = self.rng
        p = r.choice(_PROJECTS)
        self.name, self.stack, self.goal = p
        self.max_steps = r.randint(4, 12)
        self.goal_turns = r.randint(8, 26)

    @property
    def alive(self) -> bool:
        return self.goal_turns > 0

    def _history(self, limit: int = 40) -> list[dict]:
        msgs = list(self.turns[-limit:])
        return [{"role": t.role, "content": t.content} for t in msgs]

    def next_messages(self) -> list[dict]:
        r = self.rng
        if not self.turns:
            first = (
                f"我在做一个{self.name}，技术栈是 {self.stack}。{self.goal}。{r.choice(_STYLES)}\n"
                f"先给我一个最小可用的实现。"
            )
            self.turns.append(_Turn("user", first))
            out = [{"role": "system", "content": SYSTEM_HUMAN}] + self._history()
            self.goal_turns -= 1
            return out

        # 让模型先"回答"上一轮，再插入新的追问，构造连续对话
        kind = r.choices(
            ["code", "error", "followup", "deep", "rewrite", "test", "review"],
            weights=[20, 20, 25, 12, 10, 8, 5],
        )[0]

        if kind == "error":
            err, where = r.choice(_ERRORS)
            user = f"{r.choice(_COMPLAINTS)}\n{where}报的是：\n{err}\n帮我定位一下。"
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", user))
        elif kind == "code":
            snippet = r.choice(_CODE_SNIPPETS)
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", f"现在这段是我写的：\n```\n{snippet}```\n你看有什么问题？顺便改一版。"))
        elif kind == "followup":
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", r.choice(_FOLLOWUPS)))
        elif kind == "deep":
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", r.choice(_DEEP_TOPICS)))
        elif kind == "rewrite":
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", "这个版本我不太满意，换个思路重写，别在原来的基础上打补丁。"))
        elif kind == "test":
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", "帮我针对上面的实现写测试，重点覆盖并发和重复提交。"))
        else:
            self.turns.append(_Turn("assistant", _fake_answer(r, self)))
            self.turns.append(_Turn("user", "我准备把这段合并进主分支了，你从头到尾审一遍，列出风险点。"))

        self.goal_turns -= 1
        return [{"role": "system", "content": SYSTEM_HUMAN}] + self._history()


def _fake_answer(rng: random.Random, s: HumanSession) -> str:
    """模型侧的历史回复。不追求真实，只要形态和长度像。"""
    n = rng.choice([1, 1, 2, 2, 3])
    blocks: list[str] = []
    for _ in range(n):
        blocks.append(
            rng.choice([
                f"先确认一下：{s.name}这里的关键约束是先保证不重复，再考虑吞吐。",
                "我建议把副作用收在一处，外面只做参数校验，这样重试是安全的。",
                "这里不要用全局锁，改成按 key 分段，冲突概率会低很多。",
                "超时和重试要一起设，否则重试只是把故障放大。",
                "边界条件：空输入、重复提交、进程中途退出，这三个都要覆盖。",
                "如果上游不稳定，加一个小的本地队列做缓冲，但要有上限。",
            ])
        )
        if rng.random() < 0.5:
            blocks.append("```python\n" + rng.choice(_CODE_SNIPPETS) + "```")
    blocks.append("如果这块还有疑问，把报错贴给我。")
    return "\n\n".join(blocks)


class SessionManager:
    """管理多个并发 worker 的会话，会话结束后自动换一个新项目。"""

    def __init__(self, persona: str, seed: int = 0) -> None:
        self.persona = persona
        self._seed = seed
        self._sessions: dict[int, HumanSession] = {}

    def messages(self, worker: int, rng: random.Random) -> list[dict]:
        if self.persona == "machine":
            return build_machine_messages(rng)
        s = self._sessions.get(worker)
        if s is None or not s.alive:
            s = HumanSession(rng)
            self._sessions[worker] = s
        return s.next_messages()


# ---------------------------------------------------------------- 机器模式

def machine_prompt(rng: random.Random) -> str:
    name, tpl = rng.choice(_MACHINE_TASKS)
    n = rng.choice([8, 12, 20, 30, 50, 80])
    body = tpl.format(n=n)
    filler_count = rng.randint(2, 6)
    filler = (_LOREM + " ") * filler_count
    tail = f"\n\n参考材料：{filler}\n批次编号 {_rid()}，请严格按格式输出，不要省略任何一行。"
    return body + tail


def build_machine_messages(rng: random.Random) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_MACHINE},
        {"role": "user", "content": machine_prompt(rng)},
    ]


# ---------------------------------------------------------------- 兼容旧接口

def build_prompt(persona: str, rng: random.Random) -> tuple[str, str]:
    if persona == "machine":
        return SYSTEM_MACHINE, machine_prompt(rng)
    s = HumanSession(rng)
    return SYSTEM_HUMAN, s.next_messages()[-1]["content"]


def build_messages(persona: str, rng: random.Random) -> list[dict]:
    if persona == "machine":
        return build_machine_messages(rng)
    s = HumanSession(rng)
    return s.next_messages()