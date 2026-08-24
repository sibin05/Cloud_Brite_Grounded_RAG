import re
from typing import List, Dict, Any, Optional
from src.retriever import extract_claim_date


class ClauseVerifier:
    """
    Stage 2 Verification & Refusal Engine:
    Inspects candidate clauses retrieved in Stage 1 and applies date-aware policies for:
    1. Substantive relevance & out-of-scope detection
    2. Policy contradiction detection (handled per claim_date & Amendment 2026-01)
    3. Dangling cross-reference detection (e.g. §7.1.3 referencing non-existent student rules in §5.4)
    4. Ambiguity / missing fact detection
    """

    OUT_OF_SCOPE_KEYWORDS = [
        "tax", "commercial", "passport", "weather", "sports", "python", "france",
        "recipe", "dmv", "pet", "dog", "cat", "marathon", "relativity", "photosynthesis",
        "node.js", "rest api", "kubernetes", "docker", "ssl", "world series", "baseball", "football", "basketball", "llm"
    ]

    AMBIGUOUS_PATTERNS = [
        r"^does my family qualify( for assistance)?\??$",
        r"^can i get help\??$",
        r"^am i eligible\??$"
    ]

    def verify(self, query: str, candidates: List[Dict[str, Any]], claim_date: Optional[str] = None) -> Dict[str, Any]:
        """
        Evaluates candidate clauses and returns a verification result dict:
        {
            "status": "supported" | "contradiction" | "dangling_reference" | "out_of_scope" | "ambiguous",
            "claim_date": str or None,
            "supporting_chunks": [...],
            "conflicting_chunks": [...],
            "routing": str
        }
        """
        target_date = claim_date if claim_date is not None else extract_claim_date(query)
        query_lower = query.lower().strip()

        # These rules changed on 1 March 2026; without a date, choosing one is guessing.
        date_sensitive = ("earning" in query_lower or "disregard" in query_lower or
                          "threshold" in query_lower or "sanction" in query_lower or
                          ("report" in query_lower and "change" in query_lower))
        if target_date is None and date_sensitive:
            return {
                "status": "ambiguous",
                "claim_date": None,
                "supporting_chunks": candidates,
                "routing": "Please provide the claim, determination, or change date; then refer unresolved cases to a Senior Policy Supervisor under §12.0.1."
            }

        # 0. Check Ambiguity / Missing Facts
        for pattern in self.AMBIGUOUS_PATTERNS:
            if re.search(pattern, query_lower):
                return {
                    "status": "ambiguous",
                    "claim_date": target_date,
                    "supporting_chunks": [],
                    "routing": "Refer to Senior Policy Supervisor under §12.0.1 for application intake assessment."
                }

        # 1. Check Out-of-Scope Domain Keywords using word boundaries
        for kw in self.OUT_OF_SCOPE_KEYWORDS:
            if re.search(r"\b" + re.escape(kw) + r"\b", query_lower):
                return {
                    "status": "out_of_scope",
                    "claim_date": target_date,
                    "supporting_chunks": [],
                    "routing": "Consult a Senior Policy Supervisor under §12.0.1 or contact the State Department of Human Services."
                }

        # 2. Detect the corpus' documented apparent gap only when its clause was retrieved.
        if "student" in query_lower and any(c["clause_id"] == "7.1.3" for c in candidates):
            dangling_clause = next(c for c in candidates if c["clause_id"] == "7.1.3")
            return {
                "status": "dangling_reference",
                "claim_date": target_date,
                "supporting_chunks": [dangling_clause],
                "routing": "Per §12.0.1, refer the student eligibility determination to a Senior Policy Supervisor."
            }

        # 3. Check Candidate Retrieval Threshold (0.20 score threshold)
        strongest_score = max((candidate.get("score", 0.0) for candidate in candidates), default=0.0)
        has_applicable_amendment = any(
            candidate.get("source_document") == "Amendment No. 2026-01.md"
            and candidate.get("effective_date") == "2026-03-01"
            for candidate in candidates
        )
        if not candidates or (strongest_score < 0.20 and not has_applicable_amendment):
            return {
                "status": "out_of_scope",
                "claim_date": target_date,
                "supporting_chunks": [],
                "routing": "Consult a Senior Policy Supervisor under §12.0.1 or contact the State Department of Human Services."
            }

        # 4. Detect the known reporting conflict from the retrieved source clauses.
        if target_date and target_date < "2026-03-01":
            conflicting = [c for c in candidates if c["clause_id"] in ("4.3.2", "9.1.4")]
            if len(conflicting) == 2 and ("report" in query_lower or "contradiction" in query_lower):
                return {
                    "status": "contradiction",
                    "claim_date": target_date,
                    "conflicting_chunks": conflicting,
                    "routing": "Per §12.0.1, caseworkers must not make unilateral determinations when manual provisions conflict. Escalate to a Senior Policy Supervisor for a written ruling."
                }

        # 5. Clean grounded candidates. Never claim support from a weak semantic match.
        top_candidates = [c for c in candidates if c["score"] >= 0.20 or
                  (has_applicable_amendment and c.get("source_document") == "Amendment No. 2026-01.md")][:3]

        if not top_candidates:
            return {
                "status": "insufficient_evidence",
                "claim_date": target_date,
                "supporting_chunks": [],
                "routing": "Refer to a Senior Policy Supervisor under §12.0.1 because the manual does not provide enough evidence."
            }
        
        return {
            "status": "supported",
            "claim_date": target_date,
            "supporting_chunks": top_candidates,
            "routing": ""
        }
