"""Pure deterministic metrics. None means not scored, never a zero score."""

import re
import string
from collections import Counter


def evidence_scores(retrieved, gold, k, mappable=True):
    if not gold or not mappable:
        return None, None
    gold = set(gold)
    hits = len(set(retrieved[:k]) & gold)
    return hits / len(gold), float(hits == len(gold))


def normalized_token_f1(prediction, reference):
    """Custom SQuAD-style token F1; NOT the official stemmed LoCoMo scorer."""
    if prediction is None or reference is None:
        return None

    def tokens(value):
        value = value.lower().translate(str.maketrans("", "", string.punctuation))
        return re.sub(r"\b(a|an|the)\b", " ", value).split()

    p, r = tokens(prediction), tokens(reference)
    common = sum((Counter(p) & Counter(r)).values())
    return 2 * common / (len(p) + len(r)) if common else 0.0


def choice_accuracy(prediction, options, reference):
    """Missing prediction unscored; supplied but unparseable counts as wrong."""
    if reference is None or reference not in options or not options or prediction is None:
        return None, False
    prediction = prediction.strip()
    if prediction in options:
        return int(prediction == reference), False
    # Require an unambiguous final marker, or a bare letter; no substring guessing.
    letters = re.findall(r"(?im)^\s*Final Answer:\s*\[?([A-Z])\]?[.\s]*$", prediction)
    if not letters and re.fullmatch(r"[A-Z][.]?", prediction, re.I):
        letters = [prediction[0]]
    if len(letters) != 1:
        return 0, True
    index = ord(letters[0].upper()) - ord("A")
    if not 0 <= index < len(options):
        return 0, True
    return int(options[index] == reference), False


def score_answer(case, prediction):
    if case.dataset == "personamem-v2":
        score, invalid = choice_accuracy(prediction, case.options, case.reference_answer)
        return {"answer_score": score, "answer_metric": "mcq_accuracy", "unparseable_answer": invalid}
    # Adversarial questions often have no answer; do not invent one or score F1.
    score = None if case.category == "adversarial" else normalized_token_f1(prediction, case.reference_answer)
    return {"answer_score": score, "answer_metric": "normalized_token_f1", "unparseable_answer": False}
