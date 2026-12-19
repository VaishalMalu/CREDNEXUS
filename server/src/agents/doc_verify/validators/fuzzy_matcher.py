"""Deterministic fuzzy matching for Indian MSME entity names and addresses.

Uses `rapidfuzz` when installed for high performance, with a deterministic
pure-Python fallback implementing token-sort, token-set, and sequence ratios.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz as _rf_fuzz  # type: ignore

    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    _rf_fuzz = None
    RAPIDFUZZ_AVAILABLE = False

_PUNCT_RE = re.compile(r"[^a-z0-9\s]")
_SPACE_RE = re.compile(r"\s+")

_LEGAL_SUFFIX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bm\s*/\s*s\.?\b", re.I),
    re.compile(r"\bprivate\s+limited\b", re.I),
    re.compile(r"\bpvt\.?\s*ltd\.?\b", re.I),
    re.compile(r"\blimited\s+liability\s+partnership\b", re.I),
    re.compile(r"\bllp\b", re.I),
    re.compile(r"\blimited\b", re.I),
    re.compile(r"\bltd\.?\b", re.I),
    re.compile(r"\band\s+co\.?\b", re.I),
    re.compile(r"\b&\s*co\.?\b", re.I),
    re.compile(r"\bcompany\b", re.I),
    re.compile(r"\benterprises?\b", re.I),
    re.compile(r"\bindustries\b", re.I),
    re.compile(r"\btraders?\b", re.I),
    re.compile(r"\bproprietorship\b", re.I),
    re.compile(r"\bshri\b|\bsmt\b|\bmr\.?\b|\bmrs\.?\b|\bms\.?\b", re.I),
)

_ADDRESS_ABBREVS: dict[str, str] = {
    "rd": "road",
    "st": "street",
    "str": "street",
    "ave": "avenue",
    "ngr": "nagar",
    "indl": "industrial",
    "ind": "industrial",
    "est": "estate",
    "dist": "district",
    "opp": "opposite",
    "nr": "near",
    "flr": "floor",
    "bldg": "building",
    "apt": "apartment",
    "blk": "block",
    "sec": "sector",
    "ph": "phase",
    "po": "post office",
    "tn": "tamil nadu",
    "mh": "maharashtra",
    "ka": "karnataka",
    "dl": "delhi",
    "gj": "gujarat",
    "up": "uttar pradesh",
}


@dataclass(frozen=True)
class FuzzyMatchResult:
    score: float  # 0..100
    exact_normalized: bool
    normalized_left: str
    normalized_right: str
    algorithm: str


def normalize_entity_name(name: str, *, strip_legal_suffixes: bool = True) -> str:
    """Normalize business or person name for comparison."""
    text = (name or "").lower().strip()
    if strip_legal_suffixes:
        for pat in _LEGAL_SUFFIX_PATTERNS:
            text = pat.sub(" ", text)
    text = text.replace("&", " and ")
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    return text


def normalize_address(address: str) -> str:
    """Normalize Indian postal addresses by expanding standard abbreviations."""
    text = (address or "").lower().strip()
    text = _PUNCT_RE.sub(" ", text)
    tokens = [_ADDRESS_ABBREVS.get(tok, tok) for tok in _SPACE_RE.sub(" ", text).split()]
    return " ".join(tokens).strip()


def _py_token_sort_ratio(a: str, b: str) -> float:
    sa = " ".join(sorted(a.split()))
    sb = " ".join(sorted(b.split()))
    return SequenceMatcher(None, sa, sb).ratio() * 100.0


def _py_token_set_ratio(a: str, b: str) -> float:
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return 0.0
    common = sorted(ta & tb)
    diff_a = sorted(ta - tb)
    diff_b = sorted(tb - ta)
    t0 = " ".join(common)
    t1 = " ".join(common + diff_a).strip()
    t2 = " ".join(common + diff_b).strip()
    scores = [
        SequenceMatcher(None, t0, t1).ratio() * 100.0 if t0 else 0.0,
        SequenceMatcher(None, t0, t2).ratio() * 100.0 if t0 else 0.0,
        SequenceMatcher(None, t1, t2).ratio() * 100.0,
    ]
    return max(scores)


def compute_similarity(left: str, right: str) -> tuple[float, str]:
    """Return (0..100 score, engine_name) blending token_sort and token_set ratios."""
    if not left or not right:
        return 0.0, "empty"
    if left == right:
        return 100.0, "exact"

    if RAPIDFUZZ_AVAILABLE and _rf_fuzz is not None:
        sort_score = float(_rf_fuzz.token_sort_ratio(left, right))
        set_score = float(_rf_fuzz.token_set_ratio(left, right))
        # Blend to avoid over-crediting tiny subset matches like "Sri" vs "Sri Murugan Textiles"
        blended = round((0.6 * sort_score) + (0.4 * set_score), 2)
        return blended, "rapidfuzz"

    sort_score = _py_token_sort_ratio(left, right)
    set_score = _py_token_set_ratio(left, right)
    blended = round((0.6 * sort_score) + (0.4 * set_score), 2)
    return blended, "stdlib_difflib"


def match_names(left: str, right: str) -> FuzzyMatchResult:
    """Compare two person or business names."""
    norm_l = normalize_entity_name(left, strip_legal_suffixes=True)
    norm_r = normalize_entity_name(right, strip_legal_suffixes=True)
    # Fallback to non-stripped if stripping removed everything (e.g. "ABC Enterprises")
    if not norm_l:
        norm_l = normalize_entity_name(left, strip_legal_suffixes=False)
    if not norm_r:
        norm_r = normalize_entity_name(right, strip_legal_suffixes=False)
    score, algo = compute_similarity(norm_l, norm_r)
    return FuzzyMatchResult(
        score=score,
        exact_normalized=bool(norm_l and norm_l == norm_r),
        normalized_left=norm_l,
        normalized_right=norm_r,
        algorithm=algo,
    )


def match_addresses(left: str, right: str) -> FuzzyMatchResult:
    """Compare two Indian postal/business addresses."""
    norm_l = normalize_address(left)
    norm_r = normalize_address(right)
    score, algo = compute_similarity(norm_l, norm_r)
    return FuzzyMatchResult(
        score=score,
        exact_normalized=bool(norm_l and norm_l == norm_r),
        normalized_left=norm_l,
        normalized_right=norm_r,
        algorithm=algo,
    )
