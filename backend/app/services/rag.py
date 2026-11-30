import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.config import settings

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "passport_kb.json"
CUSTOM_SOURCES_PATH = settings.LOCAL_DATA_DIR / "custom_sources.json"


_STOP_WORDS = {
    "what", "are", "the", "for", "how", "can", "could", "do", "does", "is", "my",
    "to", "a", "an", "in", "of", "and", "or", "on", "with", "if", "i", "you",
    "me", "tell", "about", "there", "this", "that", "which", "when", "where",
    "who", "why", "take", "long", "much", "many", "get", "know", "answer",
}

_GENERIC_DOMAIN_TOKENS = {
    "passport", "document", "documents", "card", "india", "indian",
    "apply", "application", "required", "require", "need", "valid", "proof",
}

_SYNONYMS = {
    "aadhar": "aadhaar",
    "tatkal": "tatkaal",
    "ecnr": "non-ecr",
    "fees": "fee",
    "cost": "fee",
    "price": "fee",
    "charge": "fee",
    "charges": "fee",
    "payment": "fee",
    "kids": "minor",
    "kid": "minor",
    "child": "minor",
    "children": "minor",
    "baby": "minor",
    "duration": "processing",
    "days": "processing",
    "weeks": "processing",
    "time": "processing",
    "renew": "reissue",
    "renewal": "reissue",
    "10th": "matriculation",
    "matric": "matriculation",
    "eligible": "eligibility",
    "qualify": "eligibility",
    "track": "status",
    "tracking": "status",
}

MIN_RELEVANCE_SCORE = 0.14


def _normalize_tokens(text: str) -> set:
    tokens = set()
    for raw in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()):
        if raw in _STOP_WORDS or len(raw) <= 1:
            continue
        mapped = _SYNONYMS.get(raw, raw)
        if len(mapped) > 3 and mapped.endswith("s") and not mapped.endswith("ss"):
            mapped = mapped[:-1]
        tokens.add(mapped)
    return tokens


class KnowledgeEngine:
    def __init__(self) -> None:
        self._load()

    def _load(self) -> None:
        with open(KB_PATH, "r", encoding="utf-8") as f:
            self.kb = json.load(f)

        self.sources: List[Dict[str, Any]] = list(self.kb.get("sources", []))
        if CUSTOM_SOURCES_PATH.exists():
            try:
                custom = json.loads(CUSTOM_SOURCES_PATH.read_text(encoding="utf-8"))
                self.sources.extend(custom)
            except Exception:
                pass

        self.source_map: Dict[str, Dict[str, Any]] = {s["id"]: s for s in self.sources}
        self.chunk_records: List[Dict[str, Any]] = []
        for src in self.sources:
            src_meta = {
                "id": src["id"],
                "title": src["title"],
                "authority": src["authority"],
                "official_url": src["official_url"],
                "category": src["category"],
                "last_verified_date": src["last_verified_date"],
                "conditions_exceptions": src.get("conditions_exceptions", ""),
                "is_sample_demo": src.get("is_sample_demo", False),
            }
            for idx, chunk in enumerate(src.get("chunks", [])):
                self.chunk_records.append(
                    {
                        "source_id": src["id"],
                        "chunk_index": idx,
                        "text": chunk,
                        "source": src_meta,
                    }
                )
            if src.get("conditions_exceptions"):
                self.chunk_records.append(
                    {
                        "source_id": src["id"],
                        "chunk_index": len(src.get("chunks", [])),
                        "text": f"{src['title']}: {src['conditions_exceptions']}",
                        "source": src_meta,
                    }
                )

        if self.chunk_records:
            self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            self.matrix = self.vectorizer.fit_transform([c["text"] for c in self.chunk_records])
        else:
            self.vectorizer = None
            self.matrix = None

    def add_source(self, source_data: Dict[str, Any]) -> Dict[str, Any]:
        custom = []
        if CUSTOM_SOURCES_PATH.exists():
            try:
                custom = json.loads(CUSTOM_SOURCES_PATH.read_text(encoding="utf-8"))
            except Exception:
                custom = []
        custom.append(source_data)
        CUSTOM_SOURCES_PATH.write_text(json.dumps(custom, indent=2), encoding="utf-8")
        self._load()
        return source_data

    def retrieve(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if not self.vectorizer or self.matrix is None or not query.strip():
            return []
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix).flatten()

        q_tokens = _normalize_tokens(query)
        specific_tokens = q_tokens - _GENERIC_DOMAIN_TOKENS
        if not specific_tokens and not q_tokens:
            return []

        overlap_counts = [0] * len(self.chunk_records)
        target_tokens = specific_tokens if specific_tokens else q_tokens
        for idx, rec in enumerate(self.chunk_records):
            c_tokens = _normalize_tokens(rec["text"])
            overlap = len(target_tokens & c_tokens)
            overlap_counts[idx] = overlap
            if overlap and specific_tokens:
                sims[idx] += 0.5 * (overlap / len(specific_tokens))

        top_idx = np.argsort(sims)[::-1][:top_k]
        results = []
        for idx in top_idx:
            score = float(sims[idx])
            # Never force an irrelevant result; require minimum score and specific token match if specific tokens exist
            if score >= MIN_RELEVANCE_SCORE and (not specific_tokens or overlap_counts[idx] > 0):
                rec = dict(self.chunk_records[idx])
                rec["score"] = round(score, 4)
                results.append(rec)
        return results

    def get_requirements(self, application_type: str = "fresh") -> List[Dict[str, Any]]:
        reqs = self.kb.get("requirements", {}).get(application_type, self.kb["requirements"]["fresh"])
        enriched = []
        for r in reqs:
            item = dict(r)
            item["source"] = self.source_map.get(r.get("source_id", ""), {})
            enriched.append(item)
        return enriched

    def evaluate_checklist(self, application_type: str, user_documents: List[Dict[str, Any]]) -> Dict[str, Any]:
        reqs = self.get_requirements(application_type)
        checklist = []
        mandatory_total = 0
        mandatory_satisfied = 0

        for req in reqs:
            if req["mandatory"]:
                mandatory_total += 1

            accepted = set(req.get("accepted_doc_types", []))
            matching_docs = [d for d in user_documents if d.get("doc_category") in accepted]

            matched_doc = None
            match_status = "missing"
            notes = "No matching document found in your private vault."

            if matching_docs:
                # Prefer confirmed & processed docs first
                matching_docs.sort(
                    key=lambda d: (
                        1 if d.get("user_confirmed") else 0,
                        1 if d.get("processing_status") == "processed" else 0,
                    ),
                    reverse=True,
                )
                matched_doc = matching_docs[0]
                proc_status = matched_doc.get("processing_status")

                if proc_status in ("unreadable", "failed"):
                    match_status = "unreadable"
                    notes = matched_doc.get("processing_error") or "Uploaded file could not be read cleanly."
                elif _is_expired(matched_doc.get("expiry_date")):
                    match_status = "potentially_outdated"
                    notes = f"Document appears expired ({matched_doc.get('expiry_date')}). Please verify validity."
                elif matched_doc.get("user_confirmed") and proc_status == "processed":
                    match_status = "available"
                    notes = f"Matched with your confirmed {matched_doc.get('doc_category').replace('_', ' ')} ({matched_doc.get('file_name')})."
                    if req["mandatory"]:
                        mandatory_satisfied += 1
                else:
                    match_status = "needs_user_confirmation"
                    notes = f"Matched with {matched_doc.get('file_name')}, awaiting your confirmation of extracted details."
                    if req["mandatory"]:
                        mandatory_satisfied += 0.5  # partial readiness

            checklist.append(
                {
                    "requirement_code": req["requirement_code"],
                    "document_name": req["document_name"],
                    "mandatory": req["mandatory"],
                    "match_status": match_status,
                    "why_required": req["why_required"],
                    "eligibility_conditions": req["eligibility_conditions"],
                    "matched_document": (
                        {
                            "id": matched_doc["id"],
                            "file_name": matched_doc["file_name"],
                            "doc_category": matched_doc["doc_category"],
                            "user_confirmed": matched_doc.get("user_confirmed", False),
                        }
                        if matched_doc
                        else None
                    ),
                    "notes": notes,
                    "alternatives": req.get("alternatives", []),
                    "source": req.get("source", {}),
                }
            )

        readiness = int((mandatory_satisfied / mandatory_total) * 100) if mandatory_total else 100
        return {
            "application_type": application_type,
            "readiness_score": readiness,
            "mandatory_total": mandatory_total,
            "checklist": checklist,
        }

    def get_form_schema(self) -> List[Dict[str, Any]]:
        return self.kb.get("form_fields_schema", [])


def _is_expired(expiry_str: Optional[str]) -> bool:
    if not expiry_str:
        return False
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(expiry_str.strip(), fmt)
            return dt < datetime.now()
        except ValueError:
            continue
    return False


knowledge_engine = KnowledgeEngine()
