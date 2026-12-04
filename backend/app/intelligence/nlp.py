from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any, Optional
import joblib
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import CitizenReport, ComplaintCluster, DMA, LandmarkGazetteer
from app.intelligence.features import ensure_utc


AMBIGUOUS_TOKENS = {"mirpur", "মিরপুর", "dhaka", "ঢাকা", "wasa", "ওয়াসা"}

GENERIC_WATER_STOPWORDS = {
    "water", "wasa", "dhaka", "supply", "line", "area", "road", "today", "since",
    "morning", "from", "near", "the", "and", "for", "in", "on", "of", "to", "is", "are",
    "পানি", "পানির", "ওয়াসা", "ওয়াসার", "ঢাকা", "এলাকায়", "এলাকা", "থেকে", "আজ", "সকাল",
    "রাস্তায়", "লাইন", "লাইনে", "হচ্ছে", "আসছে", "করে", "এবং", "ও", "এর", "এ", "নম্বরে",
    "pani", "panir", "wasa", "area", "te", "er", "e", "theke", "ajke", "shokal", "rasta",
}

DHAKA_ZONE_PATTERNS = {
    "mirpur": ["mirpur", "মিরপুর", "pallabi", "পল্লবী"],
    "dhanmondi": ["dhanmondi", "ধানমন্ডি"],
    "gulshan": ["gulshan", "গুলশান"],
    "uttara": ["uttara", "উত্তরা"],
    "jatrabari": ["jatrabari", "যাত্রাবাড়ী", "kadamtali", "কদমতলী"],
    "badda": ["badda", "বাড্ডা"],
    "motijheel": ["motijheel", "মতিঝিল"],
    "mohammadpur": ["mohammadpur", "মোহাম্মদপুর", "beribadh", "বেড়িবাঁধ", "বেড়িবাধ"],
}

CONCEPT_LEXICONS = {
    "leak": [
        "ফেটে", "লিক", "ভাঙা", "ভেঙে", "গড়িয়ে", "অপচয়", "ছিদ্র", "ফাটা", "পাইপ ফেটে", "রাস্তায় পানি",
        "leak", "burst", "broken", "gushing", "flooding", "cracked", "hydrant", "fete", "noshto", "ber hocche", "vije",
    ],
    "no_water": [
        "পানি নেই", "পানি নাই", "পানি আসে না", "পানি আসছেনা", "সরবরাহ বন্ধ", "পানি পাচ্ছি না", "পানি পাচ্ছিনা",
        "পানি পাওয়া যাচ্ছে না", "পানির সংকট", "তীব্র সংকট", "পানি শূন্য", "পানি বন্ধ", "একদম পানি",
        "no water", "line dry", "dry tap", "dry taps", "zero water", "supply stopped", "pani nei", "pani nai", "shukno", "bondho",
    ],
    "low_pressure": [
        "চাপ কম", "পানির চাপ", "কম পানি", "পানি কম", "প্রেসার", "স্বল্পতা", "ধীরে", "অল্প পানি", "নিম্নচাপ", "ফোঁটা", "দোতলায়",
        "low pressure", "weak pressure", "trickle", "weak flow", "pressure", "pani kom", "chap kom", "aste", "uthe na",
    ],
    "quality_or_billing": [
        "দুর্গন্ধ", "ময়লা", "কাদা", "পোকা", "খাওয়ার অনুপযুক্ত", "খাওয়ার উপযুক্ত নয়", "বিল", "মিটার", "ড্রেন", "জলাবদ্ধতা", "বকেয়া", "টাকা",
        "dirty", "smell", "smelly", "brown", "mud", "chlorine", "rust", "bill", "billing", "meter", "statement", "drain", "stormwater",
        "moyla", "gondho", "bokea", "jolaboddho",
    ],
}


class MultilingualConceptTransformer(BaseEstimator, TransformerMixin):
    """Lightweight CPU-only Bangla/Banglish/English utility concept indicator features."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        from scipy import sparse

        rows = []
        for text in X:
            s = normalize_multilingual_text(text)
            vec = []
            for key in ("leak", "no_water", "low_pressure", "quality_or_billing"):
                hits = sum(1 for kw in CONCEPT_LEXICONS[key] if kw in s)
                vec.append(float(hits > 0))
                vec.append(float(min(hits, 4)) / 4.0)
            # Script indicators (helps calibrate Bangla vs Banglish vs English priors)
            has_bn = 1.0 if re.search(r"[\u0980-\u09FF]", s) else 0.0
            has_lat = 1.0 if re.search(r"[a-z]", s) else 0.0
            vec.extend([has_bn, has_lat])
            rows.append(vec)
        return sparse.csr_matrix(np.asarray(rows, dtype=float))


def extract_zone_markers(text: str) -> set[str]:
    """Extract normalized Dhaka zone identifiers present in a complaint."""
    s = normalize_multilingual_text(text)
    found = set()
    for zone, aliases in DHAKA_ZONE_PATTERNS.items():
        if any(a in s for a in aliases):
            found.add(zone)
    return found


def strip_generic_water_tokens(text: str) -> str:
    """Remove generic utility/location stopwords so duplicate scoring focuses on substantive issue content."""
    s = normalize_multilingual_text(text)
    zone_words = {w for aliases in DHAKA_ZONE_PATTERNS.values() for w in aliases}
    toks = [t for t in s.split() if t not in GENERIC_WATER_STOPWORDS and t not in zone_words and len(t) > 1]
    return " ".join(toks) if toks else s


def compute_pair_duplicate_score(
    text_a: str,
    text_b: str,
    cat_a: str,
    cat_b: str,
    char_sim: float,
    content_sim: float,
) -> float:
    """
    Category-, Zone-, and Content-Aware Multilingual Duplicate Score (0..1).
    Prevents two different issues in the same DMA or same issue in two different DMAs
    from falsely collapsing into a single duplicate cluster.
    """
    zones_a = extract_zone_markers(text_a)
    zones_b = extract_zone_markers(text_b)
    if zones_a and zones_b and not zones_a.intersection(zones_b):
        return max(0.0, 0.25 * content_sim - 0.30)

    base_sim = 0.55 * char_sim + 0.45 * content_sim
    if cat_a == cat_b:
        base_sim += 0.14
    else:
        base_sim -= 0.28

    # Boost if both explicitly match the same zone AND same category
    if zones_a and zones_b and zones_a.intersection(zones_b) and cat_a == cat_b:
        base_sim += 0.08

    return float(np.clip(base_sim, 0.0, 1.0))

BANGLISH_MARKERS = {
    "pani", "kom", "nei", "nai", "matro", "chap", "chhap", "fete", "geche",
    "ase", "asena", "ashena", "rasta", "elaka", "basa", "basha", "rat", "sokal",
    "bikal", "khub", "ekdom", "onek", "dorkar", "paip", "kono", "thake",
}

LEXICON_SEVERITY = {
    "no_water": "high",
    "suspected_leak": "high",
    "low_pressure": "medium",
    "water_quality_or_other": "low",
}


def detect_language(text: str) -> str:
    """Detect actual script/language: 'bn' (Bangla), 'banglish' (Romanized Bangla), 'mixed', or 'en'."""
    raw = str(text or "")
    has_bn = bool(re.search(r"[\u0980-\u09FF]", raw))
    latin_tokens = re.findall(r"[a-zA-Z]+", raw.lower())
    has_latin = len(latin_tokens) > 0
    if has_bn and has_latin:
        return "mixed"
    if has_bn:
        return "bn"
    token_set = set(latin_tokens)
    if token_set.intersection(BANGLISH_MARKERS) or re.search(r"\b(?:road|mirpur|dhanmondi|gulshan|uttara)\s+\d*\s*e\b", raw.lower()):
        return "banglish"
    return "en"


def normalize_multilingual_text(text: str) -> str:
    """Shared multilingual normalizer (Bangla, English, Banglish) stripping ZWJ/ZWNJ & punctuation."""
    t = str(text).replace("\u200c", "").replace("\u200d", "").replace("।", " ")
    t = t.lower().strip()
    t = re.sub(r"[^\w\s\u0980-\u09FF-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


# Backward-compatible alias
_normalize_text = normalize_multilingual_text


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = np.radians(lat2 - lat1), np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return float(2 * r * np.arcsin(np.sqrt(a)))


class CitizenReportNLPIntelligence:
    """
    Module 3: Multilingual Citizen Report Intelligence (Bangla, English, Banglish).
    - Classifies complaint issue category using trained Word+Char TF-IDF + LogisticRegression
    - Resolves DMA via hint -> landmark_gazetteer aliases -> coordinates, preserving ambiguity
    - Performs 2-stage deduplication (explicit duplicate_of + char n-gram cosine + temporal window)
      WITHOUT deleting original reports
    - Persists clusters and emits per-DMA raw vs independent evidence summaries
    """

    def __init__(self, artifacts_dir: Optional[Path] = None):
        self.artifacts_dir = artifacts_dir or get_settings().artifacts_dir
        self.artifact = None
        self.model_version = "nlp-lexicon-fallback-v1.0"
        self.load_error: Optional[str] = None
        self._load()

    def _load(self):
        path = self.artifacts_dir / "nlp_model.joblib"
        if path.exists():
            try:
                self.artifact = joblib.load(path)
                self.model_version = self.artifact.get("model_version", "nlp-multilingual-tfidf-v1.0")
                self.load_error = None
            except Exception as exc:
                self.artifact = None
                self.load_error = str(exc)
        else:
            self.load_error = "Model artifact nlp_model.joblib not found"

    @property
    def is_model_available(self) -> bool:
        return self.artifact is not None

    def classify_text(self, text: str) -> tuple[str, str]:
        low = _normalize_text(text)
        # Strong domain keyword overrides for short Banglish/Bangla phrases
        if any(k in low for k in ["পানি নেই", "পানি নাই", "পানি আসে না", "no water", "line dry", "pani nei", "pani nai"]):
            return "no_water", "high"
        if any(k in low for k in ["চাপ", "trickle", "low pressure", "pani kom", "প্রেসার", "pressure"]):
            return "low_pressure", "medium"
        if any(k in low for k in ["ফেটে", "লিক", "leak", "burst", "gushing", "pipe fete"]):
            return "suspected_leak", "high"

        if self.artifact is not None:
            pipe = self.artifact["pipeline"]
            cat = str(pipe.predict([low])[0])
            return cat, LEXICON_SEVERITY.get(cat, "medium")

        return "low_pressure", "medium"

    def resolve_location(
        self,
        report: CitizenReport,
        gazetteer: list[LandmarkGazetteer],
        dmas: dict[str, DMA],
    ) -> tuple[Optional[str], float, bool]:
        """Resolve report DMA using manual override -> dma_id_hint -> gazetteer aliases -> lat/lon."""
        if report.location_override_by and report.resolved_dma_id:
            return report.resolved_dma_id, 0.98, False

        if report.dma_id_hint and report.dma_id_hint in dmas:
            return report.dma_id_hint, 0.90, False

        # Search landmark + text against gazetteer aliases
        search_blob = _normalize_text(f"{report.landmark or ''} {report.text or ''}")
        matched_dmas = set()
        for entry in gazetteer:
            candidates = [entry.landmark] + list(entry.aliases or [])
            for alias in candidates:
                norm_alias = _normalize_text(alias)
                if norm_alias and norm_alias in search_blob:
                    matched_dmas.add(entry.dma_id)
                    break

        if len(matched_dmas) == 1:
            return next(iter(matched_dmas)), 0.78, False
        if len(matched_dmas) > 1:
            return None, 0.30, True

        # Check explicit ambiguous bare region terms (e.g. 'Mirpur' alone matches MDP-007 & MDP-019)
        tokens = set(search_blob.split())
        if tokens.intersection({"mirpur", "মিরপুর"}):
            return None, 0.25, True

        # Coordinate nearest-centroid fallback within 2.5 km
        if report.lat is not None and report.lon is not None:
            best_dma, best_dist = None, 999.0
            for dma_id, dma in dmas.items():
                d = _haversine_km(report.lat, report.lon, dma.centroid_lat, dma.centroid_lon)
                if d < best_dist:
                    best_dist = d
                    best_dma = dma_id
            if best_dma and best_dist <= 2.5:
                return best_dma, round(max(0.50, 0.85 - best_dist * 0.12), 2), False

        return None, 0.15, True

    def process_all_reports(self, db: Session, replay_clock: datetime, persist: bool = True) -> dict[str, Any]:
        """
        Analyze, resolve, deduplicate, and cluster all reports up to replay_clock.
        Preserves every original CitizenReport row.
        When persist=True (ingestion/replay/override), safely updates cluster linkage & ComplaintCluster
        using a PostgreSQL advisory transaction lock to prevent concurrent UniqueViolation races.
        When persist=False (concurrent read-cache refreshes), computes purely in memory with zero DB writes.
        """
        clock = ensure_utc(replay_clock)
        dmas = {d.dma_id: d for d in db.query(DMA).all()}
        gazetteer = db.query(LandmarkGazetteer).all()
        reports = (
            db.query(CitizenReport)
            .order_by(CitizenReport.ts.asc(), CitizenReport.report_id.asc())
            .all()
        )
        # Keep only reports at or before replay clock (or within +12h window if clock is baseline)
        active_reports = [r for r in reports if ensure_utc(r.ts) <= clock]

        if not active_reports:
            return {"per_dma": {}, "clusters": [], "ambiguous_count": 0, "total_reports": 0}

        # 1. Classify and resolve location for every report in local state (avoiding dirty ORM writes when persist=False)
        state: dict[str, dict[str, Any]] = {}
        for r in active_reports:
            cat, sev = self.classify_text(r.text)
            dma_id, loc_conf, is_ambig = self.resolve_location(r, gazetteer, dmas)
            state[r.report_id] = {
                "issue_category": cat,
                "severity_est": sev,
                "resolved_dma_id": dma_id,
                "location_confidence": loc_conf,
                "location_ambiguous": is_ambig,
                "inferred_duplicate_of": None,
                "cluster_id": None,
            }

        # 2. Compute dual-view (char_wb + stopword-stripped content) cosine similarity matrices
        texts = [_normalize_text(r.text) for r in active_reports]
        content_texts = [strip_generic_water_tokens(r.text) for r in active_reports]
        vec_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        vec_content = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        try:
            char_mat = vec_char.fit_transform(texts)
            char_sim_mat = (char_mat @ char_mat.T).toarray()
        except ValueError:
            char_sim_mat = np.eye(len(active_reports))
        try:
            cont_mat = vec_content.fit_transform(content_texts)
            cont_sim_mat = (cont_mat @ cont_mat.T).toarray()
        except ValueError:
            cont_sim_mat = char_sim_mat

        # 3. 2-Stage Deduplication (Explicit duplicate_of + Multi-Signal Category/Zone/Text similarity)
        report_by_id = {r.report_id: r for r in active_reports}
        dup_threshold = (self.artifact or {}).get("dup_similarity_threshold", 0.45)

        for i, r in enumerate(active_reports):
            if r.duplicate_of and r.duplicate_of in report_by_id:
                continue  # Already explicitly linked
            st_r = state[r.report_id]
            # Look back at earlier reports in same DMA within 6 hours
            for j in range(i):
                prev = active_reports[j]
                st_p = state[prev.report_id]
                if st_r["resolved_dma_id"] != st_p["resolved_dma_id"]:
                    continue
                dt_hours = abs((ensure_utc(r.ts) - ensure_utc(prev.ts)).total_seconds()) / 3600.0
                if dt_hours > 6.0:
                    continue
                same_text = _normalize_text(r.text) == _normalize_text(prev.text)
                sim = compute_pair_duplicate_score(
                    r.text,
                    prev.text,
                    st_r["issue_category"],
                    st_p["issue_category"],
                    float(char_sim_mat[i, j]),
                    float(cont_sim_mat[i, j]),
                )
                same_social_burst = (
                    r.channel == "social"
                    and prev.channel == "social"
                    and st_r["issue_category"] == st_p["issue_category"]
                    and dt_hours <= 0.5
                    and sim >= 0.34
                )
                if same_text or sim >= dup_threshold or same_social_burst:
                    root_id = prev.duplicate_of or st_p["inferred_duplicate_of"] or prev.report_id
                    st_r["inferred_duplicate_of"] = root_id
                    break

        # Group into operational clusters by (resolved_dma_id, issue_category)
        # Keep explicit duplicate_of linked to its parent's category so duplicates never inflate independent counts
        for r in active_reports:
            st_r = state[r.report_id]
            if r.duplicate_of and r.duplicate_of in report_by_id:
                st_r["issue_category"] = state[r.duplicate_of]["issue_category"]
            elif st_r["inferred_duplicate_of"] and st_r["inferred_duplicate_of"] in report_by_id:
                st_r["issue_category"] = state[st_r["inferred_duplicate_of"]]["issue_category"]

        clusters_map: dict[tuple[Optional[str], str], list[CitizenReport]] = {}
        for r in active_reports:
            st_r = state[r.report_id]
            key = (st_r["resolved_dma_id"], st_r["issue_category"] or "low_pressure")
            clusters_map.setdefault(key, []).append(r)

        if persist:
            from sqlalchemy import text as sa_text
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                db.execute(sa_text("SELECT pg_advisory_xact_lock(942101)"))
            db.query(ComplaintCluster).delete()

        per_dma: dict[str, dict[str, Any]] = {}

        for idx, ((dma_id, cat), group) in enumerate(sorted(clusters_map.items(), key=lambda x: (x[0][0] or "ZZZ", x[0][1])), start=1):
            cid = f"CLU-{dma_id or 'AMBIG'}-{idx:02d}"
            raw_cnt = len(group)
            dup_cnt = sum(1 for r in group if r.duplicate_of or state[r.report_id]["inferred_duplicate_of"])
            # Independent evidence counts unique non-duplicate reports, weighting multi-channel diversity
            unique_reports = [r for r in group if not (r.duplicate_of or state[r.report_id]["inferred_duplicate_of"])]
            channels = {r.channel for r in unique_reports}
            indep_cnt = max(1, len(unique_reports))
            # If all reports are social-only burst in <30 min, discount independent witness count conservatively
            span_mins = (ensure_utc(group[-1].ts) - ensure_utc(group[0].ts)).total_seconds() / 60.0
            if channels == {"social"} and raw_cnt >= 4 and span_mins <= 45:
                indep_cnt = min(indep_cnt, max(2, int(np.ceil(len(unique_reports) * 0.6))))

            avg_loc_conf = float(np.mean([state[r.report_id]["location_confidence"] for r in group]))
            sev = "high" if any(state[r.report_id]["severity_est"] == "high" for r in group) else "medium"
            is_ambig = dma_id is None or any(state[r.report_id]["location_ambiguous"] for r in group)

            if persist:
                for r in group:
                    st_r = state[r.report_id]
                    r.issue_category = st_r["issue_category"]
                    r.severity_est = st_r["severity_est"]
                    r.resolved_dma_id = st_r["resolved_dma_id"]
                    r.location_confidence = st_r["location_confidence"]
                    r.location_ambiguous = st_r["location_ambiguous"]
                    r.inferred_duplicate_of = st_r["inferred_duplicate_of"]
                    r.cluster_id = cid

                cl = ComplaintCluster(
                    cluster_id=cid,
                    dma_id=dma_id,
                    issue_category=cat,
                    raw_report_count=raw_cnt,
                    independent_evidence_count=indep_cnt,
                    duplicate_count=dup_cnt,
                    severity_est=sev,
                    mapping_reliability=round(avg_loc_conf, 3),
                    is_ambiguous=is_ambig,
                    representative_text=group[0].text,
                    first_ts=ensure_utc(group[0].ts),
                    last_ts=ensure_utc(group[-1].ts),
                )
                db.add(cl)

            if dma_id:
                entry = per_dma.setdefault(
                    dma_id,
                    {
                        "raw_report_count": 0,
                        "independent_evidence_count": 0,
                        "duplicate_count": 0,
                        "channels": set(),
                        "categories": [],
                        "clusters": [],
                        "mapping_reliabilities": [],
                        "latest_report_ts": None,
                        "sample_texts": [],
                    },
                )
                entry["raw_report_count"] += raw_cnt
                entry["independent_evidence_count"] += indep_cnt
                entry["duplicate_count"] += dup_cnt
                entry["channels"].update(r.channel for r in group)
                entry["categories"].append(cat)
                entry["clusters"].append({
                    "cluster_id": cid,
                    "issue_category": cat,
                    "raw_count": raw_cnt,
                    "independent_count": indep_cnt,
                    "duplicate_count": dup_cnt,
                    "severity": sev,
                    "representative_text": group[0].text,
                })
                entry["mapping_reliabilities"].append(avg_loc_conf)
                entry["sample_texts"].append(group[0].text)
                last_iso = ensure_utc(group[-1].ts).isoformat()
                if not entry["latest_report_ts"] or last_iso > entry["latest_report_ts"]:
                    entry["latest_report_ts"] = last_iso

        if persist:
            db.commit()

        return {
            "per_dma": per_dma,
            "ambiguous_count": sum(1 for r in active_reports if state[r.report_id]["location_ambiguous"]),
            "total_reports": len(active_reports),
            "total_duplicates": sum(1 for r in active_reports if r.duplicate_of or state[r.report_id]["inferred_duplicate_of"]),
        }

    def evaluate_dma(
        self,
        dma_id: str,
        nlp_summary: dict[str, Any],
        force_unavailable: bool = False,
    ) -> dict[str, Any]:
        if force_unavailable:
            return {
                "role": "citizen_report_nlp",
                "status": "unavailable",
                "fallback_used": True,
                "model_version": "role-unavailable",
                "report_signal_score": None,
                "reliability": 0.0,
                "raw_report_count": 0,
                "independent_evidence_count": 0,
                "duplicate_count": 0,
                "evidence": ["Citizen report NLP service is currently unavailable."],
            }

        entry = (nlp_summary.get("per_dma") or {}).get(dma_id)
        if not entry:
            return {
                "role": "citizen_report_nlp",
                "status": "ok",
                "fallback_used": not self.is_model_available,
                "model_version": self.model_version,
                "report_signal_score": 0.0,
                "reliability": 0.70,
                "raw_report_count": 0,
                "independent_evidence_count": 0,
                "duplicate_count": 0,
                "duplicate_ratio": 0.0,
                "channels": [],
                "clusters": [],
                "evidence": ["No citizen complaints mapped to this DMA in the active window."],
            }

        raw_cnt = entry["raw_report_count"]
        indep_cnt = entry["independent_evidence_count"]
        dup_cnt = entry["duplicate_count"]
        dup_ratio = dup_cnt / max(1, raw_cnt)
        channels = sorted(entry["channels"])
        channel_diversity_bonus = 0.12 if len(channels) >= 2 else 0.0

        # Score driven by INDEPENDENT evidence count, NOT inflated by viral duplicates!
        base_score = float(np.clip(indep_cnt / 6.0, 0.0, 0.85) + channel_diversity_bonus)
        report_score = round(float(np.clip(base_score, 0.0, 0.95)), 4)

        avg_map_rel = float(np.mean(entry["mapping_reliabilities"]))
        # High duplicate ratio lowers report reliability (viral amplification guard)
        reliability = avg_map_rel * (1.0 - 0.35 * dup_ratio)
        if len(channels) >= 2:
            reliability = min(0.88, reliability + 0.08)
        reliability = round(float(np.clip(reliability, 0.25, 0.88)), 3)

        evidence = [
            f"{raw_cnt} citizen report(s) received across {', '.join(channels)} — deduplicated to {indep_cnt} independent evidence item(s) ({dup_cnt} duplicate/repeated removed, {dup_ratio*100:.0f}% duplication)."
        ]
        if dup_cnt >= 3:
            evidence.append(
                "High duplicate rate detected; viral/repeated social posts are treated as verification prompts rather than proof of a physical leak."
            )

        return {
            "role": "citizen_report_nlp",
            "status": "ok" if self.is_model_available else "degraded_fallback",
            "fallback_used": not self.is_model_available,
            "model_version": self.model_version,
            "report_signal_score": report_score,
            "reliability": reliability,
            "raw_report_count": raw_cnt,
            "independent_evidence_count": indep_cnt,
            "duplicate_count": dup_cnt,
            "duplicate_ratio": round(dup_ratio, 3),
            "channels": channels,
            "clusters": entry["clusters"],
            "latest_report_ts": entry["latest_report_ts"],
            "evidence": evidence,
        }
