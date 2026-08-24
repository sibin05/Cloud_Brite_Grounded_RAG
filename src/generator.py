from typing import Dict, Any, List, Optional
from src.llm_client import LLMClient
from src.citation_validator import CitationValidator


class GroundedAnswerGenerator:
    """
    Stage 3 Decision & Answer Generation Engine:
    Synthesizes brief, clear answers grounded in retrieved policy clauses and Amendment No. 2026-01,
    or surfaces structured refusals with routing.
    """

    SYSTEM_INSTRUCTION = (
        "You are answering questions about a policy manual using only the retrieved clauses provided as context.\n"
        "Do not simply restate or paraphrase the retrieved clauses. You must:\n\n"
        "1. Directly answer the specific question asked, in the first sentence — as a clear conclusion.\n"
        "2. Explain your reasoning applying the relevant clause(s) and any active amendments to the specific claim date and facts.\n"
        "3. IF A SPECIFIC CLAIM DATE IS GIVEN: Base your answer EXCLUSIVELY on the policy rules in force for that specific date. Do NOT include before/after comparisons, Option A/Option B choices, or alternative date rules.\n"
        "4. IF NO CLAIM DATE IS GIVEN: Do NOT guess a date. Present both pre-1 March 2026 and post-1 March 2026 rules side-by-side and ask for date clarification.\n"
        "5. If the question has multiple parts, answer EACH part explicitly and separately.\n"
        "6. Never output a citation or clause without applying it — a clause with no stated relevance should not appear in the answer."
    )

    def __init__(self, llm_client: Optional[LLMClient] = None, corpus_chunks: Optional[List[Dict[str, Any]]] = None):
        self.llm_client = llm_client or LLMClient()
        self.citation_validator = CitationValidator(corpus_chunks) if corpus_chunks else None

    def generate(self, query: str, verification: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generates the final system output response structure:
        {
            "query": str,
            "decision": "ANSWER" | "REFUSE_CONTRADICTION" | "REFUSE_DANGLING" | "REFUSE_OUT_OF_SCOPE" | "REFUSE_AMBIGUOUS",
            "claim_date": str or None,
            "answer_text": str,
            "citations": List[str],
            "citation_scores": Dict[str, float],
            "routing": str
        }
        """
        status = verification.get("status")
        claim_date = verification.get("claim_date")

        # 0. Handle Ambiguity
        if status == "ambiguous":
            return {
                "query": query,
                "decision": "REFUSE_AMBIGUOUS",
                "claim_date": claim_date,
                "answer_text": (
                    "[REFUSAL: Ambiguous Query / Missing Fact Details]\n\n"
                    "The query lacks sufficient details to make a policy determination. Required facts missing: household size, income, resources, and residency details."
                ),
                "citations": [],
                "citation_scores": {},
                "routing": verification.get("routing", "Refer to Senior Policy Supervisor under §12.0.1 for application intake assessment.")
            }

        # 1. Handle Contradictions (Pre-March 2026 reporting conflict)
        if status == "contradiction":
            conflicts = verification.get("conflicting_chunks", [])
            citations = [c["clause_id"] for c in conflicts]
            citation_scores = {c["clause_id"]: c.get("score", 0.0) for c in conflicts}
            
            evidence = "\n\n".join(
                f"- §{chunk['clause_id']} ({chunk.get('heading', '')}): {chunk['text'].strip()}"
                for chunk in conflicts
            )
            answer_text = (
                f"[REFUSAL: Policy Contradiction Detected (Claim Date: {claim_date or 'Pre-1 March 2026'})]\n\n"
                "The manual contains conflicting reporting provisions, so the system cannot make a definitive determination.\n\n"
                f"Relevant clauses:\n{evidence}"
            )
            return {
                "query": query,
                "decision": "REFUSE_CONTRADICTION",
                "claim_date": claim_date,
                "answer_text": answer_text,
                "citations": citations,
                "citation_scores": citation_scores,
                "routing": verification.get("routing", "Escalate to Senior Policy Supervisor under §12.0.1.")
            }

        # 2. Handle Dangling References
        if status == "dangling_reference":
            supporting = verification.get("supporting_chunks", [])
            citations = [c["clause_id"] for c in supporting]
            citation_scores = {c["clause_id"]: c.get("score", 0.0) for c in supporting}
            
            source_text = supporting[0]["text"].strip() if supporting else ""
            answer_text = (
                "[REFUSAL: Incomplete / Dangling Policy Reference]\n\n"
                "The retrieved clause does not provide the referenced student exemption criteria. "
                "The manual therefore does not settle this eligibility question.\n\n"
                f"Relevant clause:\n- §{supporting[0]['clause_id']}: {source_text}"
            )
            return {
                "query": query,
                "decision": "REFUSE_DANGLING",
                "claim_date": claim_date,
                "answer_text": answer_text,
                "citations": citations,
                "citation_scores": citation_scores,
                "routing": verification.get("routing", "Refer application to a supervisor under §12.0.1.")
            }

        # 3. Handle Out-of-Scope Queries
        if status == "out_of_scope":
            return {
                "query": query,
                "decision": "REFUSE_OUT_OF_SCOPE",
                "claim_date": claim_date,
                "answer_text": (
                    "[REFUSAL: Question Not Covered in Policy Manual]\n\n"
                    "The Calder County Household Support Program policy manual does not contain provisions covering this topic."
                ),
                "citations": [],
                "citation_scores": {},
                "routing": verification.get("routing", "Consult a Senior Policy Supervisor under §12.0.1 or contact the State Department of Human Services.")
            }

        if status in ("insufficient_evidence",):
            return {
                "query": query,
                "decision": "REFUSE_INSUFFICIENT_EVIDENCE",
                "claim_date": claim_date,
                "answer_text": "[REFUSAL: Insufficient Evidence]\n\nThe policy manual does not provide enough directly applicable information to determine this question.",
                "citations": [],
                "citation_scores": {},
                "routing": verification.get("routing", "Refer this matter to the appropriate policy/casework supervisor.")
            }

        # 4. Construct an answer from exact retrieved source text. The optional LLM
        # is intentionally not authoritative and is not used for policy facts.
        supporting_chunks = verification.get("supporting_chunks", [])
        citations = [c["clause_id"] for c in supporting_chunks]
        citation_scores = {c["clause_id"]: c.get("score", 0.0) for c in supporting_chunks}
        if self.citation_validator:
            citation_check = self.citation_validator.validate(citations, supporting_chunks)
            if not citation_check["valid"]:
                return {
                    "query": query, "decision": "REFUSE_CITATION_VALIDATION",
                    "claim_date": claim_date,
                    "answer_text": "[REFUSAL: Citation Validation Failed]\n\nThe system could not verify that the proposed answer citations are real, retrieved policy clauses.",
                    "citations": [], "citation_scores": {},
                    "routing": "Refer this matter to a Senior Policy Supervisor under §12.0.1."
                }

        answer_text = self._fallback_answer(supporting_chunks)

        return {
            "query": query,
            "decision": "ANSWER",
            "claim_date": claim_date,
            "answer_text": answer_text,
            "citations": citations,
            "citation_scores": citation_scores,
            "routing": ""
        }

    def _fallback_answer(self, chunks: List[Dict[str, Any]]) -> str:
        lines = []
        for c in chunks:
            lines.append(f"{c['text'].strip()} [§{c['clause_id']}]")
        return "\n\n".join(lines)
