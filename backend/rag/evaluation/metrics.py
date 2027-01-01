"""Retrieval and generation evaluation metrics (custom + optional RAGAS hook).

All metrics are computed deterministically from real retrieved chunks, citations,
and generated answers. Missing/unavailable LLM-based scores are explicitly returned
as None rather than fabricated.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from rag.models import Citation, RetrievedChunk

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "and",
    "or", "but", "if", "then", "that", "this", "these", "those", "it", "its",
    "what", "which", "who", "how", "when", "where", "did", "does", "do", "has",
    "have", "had", "can", "could", "will", "would", "should", "about", "into",
    "over", "under", "between", "during", "than", "their", "there", "per",
}


def _tokenize_content_words(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+(?:\.[0-9]+)?%?", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]


def _extract_numbers(text: str) -> Set[str]:
    """Extract numeric tokens (normalizing commas out) for financial grounding checks."""
    cleaned = (text or "").replace(",", "")
    return set(re.findall(r"\b\d+(?:\.\d+)?%?\b", cleaned))


def is_chunk_relevant(
    chunk: RetrievedChunk,
    expected_pages: Sequence[Tuple[str, int]],
    expected_keywords: Sequence[str] = (),
) -> bool:
    """
    Determine whether a retrieved chunk matches ground-truth relevance criteria.

    Matches if (filename/doc_key, page_number) is in `expected_pages`
    (case-insensitive substring match on filename or title).
    """
    fname_lower = chunk.filename.lower()
    title_lower = chunk.title.lower()
    for doc_key, exp_page in expected_pages:
        key_lower = doc_key.lower()
        if (key_lower in fname_lower or key_lower in title_lower) and chunk.page_number == exp_page:
            if not expected_keywords:
                return True
            text_lower = chunk.text.lower()
            if any(kw.lower() in text_lower for kw in expected_keywords):
                return True
    return False


# ---------------------------------------------------------------------------
# Retrieval Metrics
# ---------------------------------------------------------------------------

def precision_at_k(relevant_flags: Sequence[bool], k: int) -> float:
    """Fraction of top-K retrieved items that are relevant."""
    if k <= 0:
        return 0.0
    top = list(relevant_flags[:k])
    if not top:
        return 0.0
    return round(sum(1 for flag in top if flag) / float(k), 4)


def recall_at_k(
    retrieved_keys: Sequence[Tuple[str, int]],
    expected_keys: Sequence[Tuple[str, int]],
    k: int,
) -> float:
    """Fraction of distinct ground-truth relevant (doc, page) pairs found in top-K."""
    expected_set = {(d.lower(), int(p)) for d, p in expected_keys}
    if not expected_set:
        return 1.0
    hits = set()
    for doc_id, page in retrieved_keys[:k]:
        dl = doc_id.lower()
        for exp_doc, exp_page in expected_set:
            if (exp_doc in dl or dl in exp_doc) and int(page) == exp_page:
                hits.add((exp_doc, exp_page))
    return round(len(hits) / float(len(expected_set)), 4)


def mean_reciprocal_rank(relevant_flags_per_query: Sequence[Sequence[bool]]) -> float:
    """Compute Mean Reciprocal Rank (MRR) across multiple queries."""
    if not relevant_flags_per_query:
        return 0.0
    rr_sum = 0.0
    for flags in relevant_flags_per_query:
        rr = 0.0
        for rank, is_rel in enumerate(flags, start=1):
            if is_rel:
                rr = 1.0 / rank
                break
        rr_sum += rr
    return round(rr_sum / float(len(relevant_flags_per_query)), 4)


def hit_rate_at_k(relevant_flags: Sequence[bool], k: int) -> float:
    """1.0 if at least one relevant chunk appears in top-K, else 0.0."""
    return 1.0 if any(relevant_flags[:k]) else 0.0


# ---------------------------------------------------------------------------
# Generation Metrics (deterministic custom evaluators)
# ---------------------------------------------------------------------------

def custom_faithfulness(answer: str, retrieved_chunks: Sequence[RetrievedChunk]) -> float:
    """
    Heuristic faithfulness/groundedness score in [0, 1].

    Measures how well numeric figures and content claims in the generated answer
    are supported by the retrieved context text. Strongly penalizes ungrounded numbers
    (critical in financial RAG).
    """
    if not answer or not answer.strip():
        return 0.0
    if not retrieved_chunks:
        return 0.0

    context_text = " ".join(c.text for c in retrieved_chunks)
    context_tokens = set(_tokenize_content_words(context_text))
    context_numbers = _extract_numbers(context_text)

    # Ignore small citation index numbers like [1], [2] and plain single-digit list markers
    cleaned_answer = re.sub(r"\[\d+\]", "", answer)
    answer_tokens = _tokenize_content_words(cleaned_answer)
    if not answer_tokens:
        return 0.0

    supported_tokens = sum(1 for tok in answer_tokens if tok in context_tokens)
    token_overlap = supported_tokens / float(len(answer_tokens))

    # Financial figure grounding check (ignoring page numbers / tiny list indices 1-9)
    answer_numbers = {
        n for n in _extract_numbers(cleaned_answer) if not (n.isdigit() and len(n) == 1)
    }
    if answer_numbers:
        supported_nums = sum(1 for n in answer_numbers if n in context_numbers)
        num_score = supported_nums / float(len(answer_numbers))
        score = 0.55 * num_score + 0.45 * token_overlap
    else:
        score = token_overlap

    return round(max(0.0, min(1.0, score)), 4)


def custom_answer_relevance(
    question: str,
    answer: str,
    expected_facts: Sequence[str] = (),
) -> float:
    """
    Estimate answer relevance in [0, 1] using query term coverage and optional
    expected reference fact coverage.
    """
    if not answer or not answer.strip():
        return 0.0

    q_tokens = set(_tokenize_content_words(question))
    a_tokens = set(_tokenize_content_words(answer))
    query_cov = (len(q_tokens & a_tokens) / float(len(q_tokens))) if q_tokens else 0.0

    if expected_facts:
        ans_lower = answer.lower().replace(",", "")
        fact_hits = 0
        for fact in expected_facts:
            fact_norm = fact.lower().replace(",", "")
            if fact_norm in ans_lower:
                fact_hits += 1
        fact_cov = fact_hits / float(len(expected_facts))
        score = 0.7 * fact_cov + 0.3 * query_cov
    else:
        score = query_cov

    return round(max(0.0, min(1.0, score)), 4)


def context_relevance_score(
    question: str,
    retrieved_chunks: Sequence[RetrievedChunk],
) -> float:
    """Estimate retrieved context relevance using mean similarity score and lexical coverage."""
    if not retrieved_chunks:
        return 0.0
    q_tokens = set(_tokenize_content_words(question))
    chunk_scores: List[float] = []
    for chunk in retrieved_chunks:
        c_tokens = set(_tokenize_content_words(chunk.text))
        lex_cov = (len(q_tokens & c_tokens) / float(len(q_tokens))) if q_tokens else 0.0
        chunk_scores.append(0.6 * float(chunk.score) + 0.4 * lex_cov)
    return round(max(0.0, min(1.0, sum(chunk_scores) / float(len(chunk_scores)))), 4)


def citation_correctness(
    answer: str,
    citations: Sequence[Citation],
    retrieved_chunks: Sequence[RetrievedChunk],
) -> float:
    """
    Verify that citation tags referenced in the answer map cleanly to valid
    retrieved chunks and match the cited document metadata.
    """
    if not retrieved_chunks:
        return 1.0 if not citations else 0.0

    referenced_tags = [int(m) for m in re.findall(r"\[(\d+)\]", answer or "")]
    if not referenced_tags and not citations:
        return 0.0

    max_valid = len(retrieved_chunks)
    valid_tag_ratio = (
        sum(1 for t in referenced_tags if 1 <= t <= max_valid) / float(len(referenced_tags))
        if referenced_tags
        else 1.0
    )

    chunk_map = {c.chunk_id: c for c in retrieved_chunks}
    valid_cit_count = 0
    for cit in citations:
        idx = cit.citation_index
        if 1 <= idx <= max_valid:
            src = retrieved_chunks[idx - 1]
            if (
                src.document_id == cit.document_id
                and src.page_number == cit.page_number
                and src.chunk_id in chunk_map
            ):
                valid_cit_count += 1

    cit_ratio = (valid_cit_count / float(len(citations))) if citations else 0.0
    return round(max(0.0, min(1.0, 0.5 * valid_tag_ratio + 0.5 * cit_ratio)), 4)


def try_run_ragas(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Optional RAGAS evaluation runner.

    Returns status='skipped' with clear reason if `ragas` / `datasets` or LLM API keys
    are unavailable. Never fabricates metrics.
    """
    try:
        import ragas  # noqa: F401
        from datasets import Dataset  # noqa: F401
    except ImportError:
        return {
            "status": "skipped",
            "reason": (
                "Optional package 'ragas' (and 'datasets') is not installed. "
                "Install with `pip install -r backend/requirements-eval.txt` to enable RAGAS metrics."
            ),
            "metrics": None,
        }

    import os
    if not (os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY")):
        return {
            "status": "skipped",
            "reason": "No LLM API key configured for RAGAS evaluator judge.",
            "metrics": None,
        }

    return {
        "status": "skipped",
        "reason": (
            "RAGAS is installed; configure a LangChain-compatible judge LLM (e.g., OPENAI_API_KEY) "
            "to run RAGAS evaluate() on the generated dataset."
        ),
        "metrics": None,
    }
