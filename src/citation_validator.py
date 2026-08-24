import re
from typing import Any, Dict, Iterable, List


class CitationValidator:
    """Validates that output citations are real clauses in the retrieved evidence."""

    def __init__(self, corpus_chunks: Iterable[Dict[str, Any]]):
        self.corpus_by_id = {chunk["clause_id"]: chunk for chunk in corpus_chunks}

    def validate(self, citations: List[str], evidence: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        evidence_by_id = {chunk["clause_id"]: chunk for chunk in evidence}
        normalized = [citation.replace("§", "").strip() for citation in citations]
        invalid = [citation for citation in normalized if citation not in self.corpus_by_id]
        missing = [citation for citation in normalized if citation not in evidence_by_id]
        return {
            "valid": bool(normalized) and not invalid and not missing,
            "citations": normalized,
            "invalid": invalid,
            "missing_from_evidence": missing,
        }

    def citations_in_text(self, text: str) -> List[str]:
        return re.findall(r"§(\d+\.\d+(?:\.\d+)?)", text)