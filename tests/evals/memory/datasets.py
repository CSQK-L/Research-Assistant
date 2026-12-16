"""Local-only public dataset loaders. Labels never cross the request boundary."""

import ast
import csv
import hashlib
import json
import random
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

# LoCoMo task_eval/evaluation.py and evaluation_stats.py (see README).
LOCOMO_CATEGORIES = {1: "multi_hop", 2: "temporal", 3: "open_domain", 4: "single_hop", 5: "adversarial"}


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


@dataclass(frozen=True)
class HistoryTurn:
    source_id: str
    session: str
    speaker: str
    text: str
    timestamp: str | None = None

    def memory_text(self):
        return f"[{self.source_id} | {self.session} | {self.timestamp or 'undated'}] {self.speaker}: {self.text}"


@dataclass(frozen=True)
class RetrievalRequest:
    case_id: str
    user_id: str
    query: str
    history: tuple[HistoryTurn, ...]


@dataclass(frozen=True)
class MemoryEvalCase:
    case_id: str
    dataset: str
    user_id: str
    query: str
    reference_answer: str | None
    history: tuple[HistoryTurn, ...]
    evidence_ids: tuple[str, ...] = ()
    category: str | None = None
    metadata: dict = field(default_factory=dict)
    options: tuple[str, ...] = ()
    evidence_mappable: bool = False

    def request(self):
        return RetrievalRequest(self.case_id, self.user_id, self.query, self.history)


def read_json(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Data file missing: {path}. Download official files manually; see README.md.")
    return json.loads(path.read_text(encoding="utf-8"))


def unique_cases(cases):
    if not cases or len({c.case_id for c in cases}) != len(cases):
        raise ValueError("Dataset is empty or contains duplicate case IDs")
    return cases


def load_locomo(path):
    rows = read_json(path)
    if not isinstance(rows, list):
        raise ValueError("LoCoMo requires an array of conversation samples")
    cases = []
    for sample in rows:
        if not isinstance(sample, dict) or not {"sample_id", "conversation", "qa"} <= sample.keys():
            raise ValueError("LoCoMo sample requires sample_id, conversation and qa")
        sid = text(sample["sample_id"], "sample_id")
        conv = sample["conversation"]
        if not isinstance(conv, dict) or not isinstance(sample["qa"], list):
            raise ValueError("LoCoMo requires a conversation object and qa array")
        sessions = sorted((k for k in conv if re.fullmatch(r"session_\d+", k)), key=lambda k: int(k[8:]))
        history = []
        for session in sessions:
            if not isinstance(conv[session], list):
                raise ValueError(f"{sid}/{session}: expected turns array")
            timestamp = conv.get(f"{session}_date_time")
            if timestamp is not None and not isinstance(timestamp, str):
                raise ValueError("Session timestamp must be a string")
            for turn in conv[session]:
                if not isinstance(turn, dict) or not {"dia_id", "speaker", "text"} <= turn.keys():
                    raise ValueError("LoCoMo turn requires dia_id, speaker and text")
                history.append(
                    HistoryTurn(
                        text(turn["dia_id"], "dia_id"),
                        session,
                        text(turn["speaker"], "speaker"),
                        text(turn["text"], "text"),
                        timestamp,
                    )
                )
        ids = {t.source_id for t in history}
        if not history or len(ids) != len(history):
            raise ValueError(f"{sid}: missing history or duplicate dia_id")
        for i, qa in enumerate(sample["qa"]):
            if not isinstance(qa, dict) or not {"category", "question"} <= qa.keys():
                raise ValueError("LoCoMo QA requires category and question")
            category = qa["category"]
            if type(category) is not int or category not in LOCOMO_CATEGORIES:
                raise ValueError(f"Unknown LoCoMo category: {category!r}")
            evidence = qa.get("evidence", [])
            valid = isinstance(evidence, list) and all(isinstance(e, str) for e in evidence)
            evidence = tuple(dict.fromkeys(evidence)) if valid else ()
            answer = qa.get("answer")
            if answer is not None and not isinstance(answer, (str, int, float)):
                raise ValueError("LoCoMo answer must be scalar")
            cases.append(
                MemoryEvalCase(
                    f"locomo/{sid}/qa_{i}",
                    "locomo",
                    sid,
                    text(qa["question"], "question"),
                    str(answer) if answer is not None else None,
                    tuple(history),
                    evidence,
                    LOCOMO_CATEGORIES[category],
                    {"category_id": category},
                    evidence_mappable=bool(valid and evidence and set(evidence) <= ids),
                )
            )
    return unique_cases(cases)


def parse_cell(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        # Official v2 CSV also contains Python dict literals. Never use eval().
        return ast.literal_eval(value)


def safe_history_path(root, relative):
    root = Path(root).resolve()
    relative = Path(text(relative, "chat_history_32k_link"))
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"History path escapes data root: {relative}")
    return path


def load_personamem(path, data_root=None, sample_size=None, seed=42):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Data file missing: {path}; expected official benchmark/text/benchmark.csv")
    root = Path(data_root) if data_root else path.parent
    # Large expanded-persona CSV cells exceed the standard csv default limit.
    csv.field_size_limit(16 * 1024 * 1024)
    cases = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"persona_id", "user_query", "correct_answer", "incorrect_answers", "chat_history_32k_link"}
        if not required <= set(reader.fieldnames or []):
            raise ValueError(f"Unsupported PersonaMem-v2 CSV; required columns: {sorted(required)}")
        for i, row in enumerate(reader):
            persona = text(row["persona_id"], "persona_id")
            query = parse_cell(row["user_query"])
            if not isinstance(query, dict) or query.get("role") != "user":
                raise ValueError("user_query must be a user role/content object")
            answer = text(row["correct_answer"], "correct_answer")
            distractors = parse_cell(row["incorrect_answers"])
            if not isinstance(distractors, list) or not 1 <= len(distractors) <= 25:
                raise ValueError("incorrect_answers must contain 1..25 choices")
            options = [answer, *(text(v, "incorrect_answer") for v in distractors)]
            if len(set(options)) != len(options):
                raise ValueError("Duplicate MCQ options")
            cid = f"personamem-v2/{persona}/qa_{i}"
            random.Random(int(digest(cid), 16)).shuffle(options)
            # Do not retain preference, expanded_persona, related snippet, or has_answer.
            cases.append(
                MemoryEvalCase(
                    cid,
                    "personamem-v2",
                    persona,
                    text(query["content"], "query"),
                    answer,
                    (),
                    category=row.get("pref_type") or row.get("conversation_scenario") or "unknown",
                    metadata={"history_path": row["chat_history_32k_link"]},
                    options=tuple(options),
                )
            )
    unique_cases(cases)
    if sample_size is not None:
        cases = sample_cases(cases, sample_size, seed)
    cache = {}
    owners = {}
    hydrated = []
    for case in cases:
        history_path = safe_history_path(root, case.metadata["history_path"])
        if history_path in owners and owners[history_path] != case.user_id:
            raise ValueError("History persona_id reused by different benchmark users")
        owners[history_path] = case.user_id
        if history_path not in cache:
            data = read_json(history_path)
            if not isinstance(data, dict) or not isinstance(data.get("chat_history"), list):
                raise ValueError("Expected official v2 history object with chat_history array")
            pid = data.get("metadata", {}).get("persona_id")
            if pid is not None and str(pid) != case.user_id:
                raise ValueError("History persona_id does not match benchmark row")
            turns = []
            for j, message in enumerate(data["chat_history"]):
                role = message.get("role")
                if role not in ("user", "assistant", "system"):
                    raise ValueError(f"Unsupported history role: {role}")
                turns.append(
                    HistoryTurn(f"message_{j}", "history_32k", role, text(message["content"], "history content"))
                )
            if not turns:
                raise ValueError("Empty PersonaMem history")
            cache[history_path] = tuple(turns)
        hydrated.append(replace(case, history=cache[history_path]))
    return hydrated


def sample_cases(cases, size, seed=42, max_groups=None):
    unique_cases(cases)
    if size <= 0:
        raise ValueError("sample-size must be positive")
    rng = random.Random(seed)
    groups = sorted({c.user_id for c in cases})
    rng.shuffle(groups)
    if max_groups is not None:
        if max_groups <= 0:
            raise ValueError("max_groups must be positive")
        groups = groups[:max_groups]
    pools = defaultdict(list)
    for case in sorted(cases, key=lambda c: c.case_id):
        if case.user_id in groups:
            pools[(case.user_id, case.category or "")].append(case)
    if size > sum(map(len, pools.values())):
        raise ValueError("sample-size exceeds available cases in selected groups")
    for pool in pools.values():
        rng.shuffle(pool)
    keys = sorted(pools)
    rng.shuffle(keys)
    chosen = []
    while len(chosen) < size:
        for key in keys:
            if pools[key] and len(chosen) < size:
                chosen.append(pools[key].pop())
    return sorted(chosen, key=lambda c: c.case_id)


def case_fingerprint(case):
    return digest(asdict(case))
