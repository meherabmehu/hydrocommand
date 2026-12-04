from typing import Any


ISSUE_DISPLAY = {
    "persistent_physical_leak": ("Suspected Physical Leak (Persistent)", "High"),
    "physical_leak_onset": ("Suspected Physical Leak Onset", "High"),
    "combined_leak_and_demand": ("Combined Stress: Suspected Leak + Demand Surge", "High"),
    "report_driven_verification": ("Citizen Report Surge — Verification Needed", "Medium"),
    "billing_batch_artifact": ("Possible Billing-Cycle Artifact (Not Physical Leak)", "Low"),
    "heat_demand_surge": ("Unusual Daytime Demand Surge (Heat)", "Low"),
    "pressure_stress": ("Localized Pressure Stress", "Medium"),
    "normal_operation": ("Normal Operation", "Low"),
    "degraded_insufficient_data": ("Insufficient / Unavailable Telemetry — Manual Review", "Medium"),
}

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def _to_bn_num(val: Any) -> str:
    return str(val).translate(BN_DIGITS)


def confidence_band_label(conf: float) -> tuple[str, str]:
    if conf >= 0.78:
        return "High", "উচ্চ"
    if conf >= 0.52:
        return "Moderate", "মাঝারি"
    return "Low", "কম"


def build_grounded_explanations(
    dma: dict[str, Any],
    temporal: dict[str, Any],
    hydraulic: dict[str, Any],
    nlp: dict[str, Any],
    impact: dict[str, Any],
    fusion_meta: dict[str, Any],
) -> dict[str, Any]:
    """
    Deterministic, evidence-grounded explainer (English + Bangla operational alert).
    Every number is strictly bound to actual backend outputs; never fabricates readings
    and never makes punitive or theft-proof claims.
    """
    issue = fusion_meta["suspected_issue"]
    conf = fusion_meta["confidence"]
    conf_en, conf_bn = confidence_band_label(conf)
    degraded = fusion_meta["degraded_mode"]
    conflict_type = fusion_meta.get("conflict_type")
    missing_roles = fusion_meta.get("missing_roles", [])

    # 1. Supporting & conflicting evidence lists
    supporting = []
    conflicting = []

    if temporal.get("status") != "unavailable":
        supporting.extend(temporal.get("evidence", []))
    else:
        conflicting.append("Temporal water loss model is unavailable; relying on remaining signals.")

    if hydraulic.get("status") != "unavailable":
        if hydraulic.get("feed_status") in ("stale", "offline"):
            conflicting.extend(hydraulic.get("evidence", []))
        else:
            supporting.extend(hydraulic.get("evidence", []))
    else:
        conflicting.append("Hydraulic & operational stress module is unavailable.")

    if nlp.get("status") != "unavailable":
        if nlp.get("raw_report_count", 0) > 0:
            if conflict_type == "report_vs_scada_conflict":
                conflicting.extend(nlp.get("evidence", []))
            else:
                supporting.extend(nlp.get("evidence", []))
    else:
        conflicting.append("Citizen report NLP service is unavailable.")

    supporting.extend(impact.get("evidence", []))

    # 2. Disagreement narrative
    if conflict_type == "report_vs_scada_conflict":
        disagreement = (
            f"Citizen complaints spiked ({nlp.get('raw_report_count', 0)} raw / "
            f"{nlp.get('independent_evidence_count', 0)} independent), but night flow "
            f"({temporal.get('night_flow_pct_change', 0):+.1f}%) and DMA water balance remain flat. "
            "This suggests a localized service issue, valve closure, or viral social-media reposting rather than a confirmed trunk leak. Verification on site is recommended first."
        )
    elif degraded and hydraulic.get("feed_status") in ("stale", "offline"):
        disagreement = (
            f"Pressure sensor ({hydraulic.get('sensor_id')}) is {hydraulic.get('feed_status').upper()} "
            f"(last live {hydraulic.get('staleness_minutes', 0):.0f} min ago at {hydraulic.get('last_live_at', 'unknown')}). "
            "Missing pressure data is NOT treated as safe; confidence is capped until telemetry resumes."
        )
    elif missing_roles:
        disagreement = (
            f"One or more intelligence roles are offline ({', '.join(missing_roles)}). "
            "Fusion is running in partial-role degraded mode with reduced confidence."
        )
    elif issue == "combined_leak_and_demand":
        disagreement = (
            "Two distinct drivers overlap: persistent night-flow uplift indicates suspected physical leakage, "
            "while elevated daytime metered consumption indicates a concurrent heat/demand surge."
        )
    elif issue == "billing_batch_artifact":
        disagreement = (
            "Metered consumption jumped sharply while DMA inflow stayed stable, resulting in negative apparent loss. "
            "This accounting imbalance conflicts with physical leakage behavior."
        )
    else:
        disagreement = "No major disagreement detected across available data streams."

    # 3. Alternatives considered
    alternatives = []
    if issue in ("persistent_physical_leak", "physical_leak_onset"):
        alternatives.append("Billing-cycle artifact: ruled out because apparent loss widened positively alongside rising night flow.")
        alternatives.append("Pure daytime demand surge: ruled out because minimum overnight flow increased significantly above baseline.")
    elif issue == "billing_batch_artifact":
        alternatives.append("Physical pipeline leak: considered and discounted because inflow did not increase and night flow stayed stable.")
    elif issue == "report_driven_verification":
        alternatives.append("Major physical trunk leak: not supported by current flat night-flow and inflow telemetry; requires field verification.")
        alternatives.append("Viral social media amplification: partially supported by duplicate report rate; deduplicated count is used instead of raw volume.")
    elif issue == "combined_leak_and_demand":
        alternatives.append("Heat demand surge alone: ruled out because night flow also jumped sharply and apparent loss widened.")
        alternatives.append("Physical leak alone: daytime metered consumption also rose noticeably, confirming combined demand pressure.")
    elif issue == "heat_demand_surge":
        alternatives.append("Physical leak: ruled out because overnight minimum flow stayed near baseline and apparent loss did not widen.")
    else:
        alternatives.append("Active physical loss: no persistent deviation observed against the historical baseline.")

    # 4. Plain-language confidence explanation
    conf_reasons = []
    if degraded:
        conf_reasons.append("reduced due to stale/offline telemetry or degraded fallback mode")
    if conflict_type == "report_vs_scada_conflict":
        conf_reasons.append("capped because citizen complaints disagree with flat SCADA flow metrics")
    if missing_roles:
        conf_reasons.append(f"penalized because {len(missing_roles)} intelligence role(s) are unavailable")
    if not conf_reasons:
        if conf >= 0.78:
            conf_reasons.append("supported by live telemetry, mature historical baseline, and consistent multi-source signals")
        else:
            conf_reasons.append("moderate evidence reliability based on current signal strength and source coverage")
    confidence_explanation = (
        f"{conf_en} reliability ({int(round(conf * 100))}% heuristic evidence score) — {'; '.join(conf_reasons)}."
    )

    # 5. Recommended next step (strictly safe operational wording)
    if issue == "billing_batch_artifact":
        next_step = "Route to Meter Audit / Billing Review — do not dispatch night leak excavation crew."
        bn_action = "মিটার ও বিলিং অডিট টিমের মাধ্যমে তথ্য যাচাই করুন; রাতের লিক খনন দল পাঠানোর প্রয়োজন নেই।"
    elif conflict_type == "report_vs_scada_conflict":
        next_step = "Verification-first: inspect local valves and conduct quick pressure check before any excavation."
        bn_action = "খননের আগে মাঠ পর্যায়ে পানির চাপ ও ভালভ যাচাই করতে পরিদর্শন দল পাঠান।"
    elif issue in ("persistent_physical_leak", "physical_leak_onset", "combined_leak_and_demand"):
        if degraded:
            next_step = "Human review required before dispatch — pressure telemetry is delayed/offline; confirm sensor status and schedule acoustic verification."
            bn_action = "চাপ সেন্সরের তথ্য বিলম্বিত থাকায় মানবিক পর্যালোচনা সাপেক্ষে শব্দ শনাক্তকারী দল দিয়ে লিক যাচাই করুন।"
        else:
            next_step = "Assign acoustic survey crew to verify suspected leak before any excavation."
            bn_action = "খননের আগে শব্দ শনাক্তকারী যন্ত্র (acoustic survey) দিয়ে পাইপে লিক আছে কিনা যাচাই করতে দল পাঠান।"
    elif issue == "heat_demand_surge":
        next_step = "Monitor daytime demand balance and valve pressure; no leak excavation required."
        bn_action = "দিনের চাহিদা বৃদ্ধি পর্যবেক্ষণ করুন; এই মুহূর্তে লিক খননের প্রয়োজন নেই।"
    else:
        next_step = "Continue routine monitoring."
        bn_action = "নিয়মিত পর্যবেক্ষণ চালিয়ে যান।"

    # 6. Human decision boundary
    human_decisions = [
        "Confirm local operational context (planned maintenance, valve schedules, or pump downtime).",
        "Approve or decline field crew assignment — HydroCommand never dispatches crews or controls valves automatically.",
        "Record field verification findings to update case status and improve future prioritization.",
    ]

    # 7. Grounded Bangla operational alert (every figure directly from real telemetry/NLP)
    bn_parts = [f"{dma['name']} ({dma['dma_id']}) এলাকায় বর্তমান অবস্থা:"]
    raw_r = nlp.get("raw_report_count", 0)
    ind_r = nlp.get("independent_evidence_count", 0)
    if raw_r > 0:
        bn_parts.append(
            f"নাগরিকদের কাছ থেকে {_to_bn_num(raw_r)}টি অভিযোগ এসেছে (ডুপ্লিকেট বাদে স্বতন্ত্র অভিযোগ {_to_bn_num(ind_r)}টি)।"
        )
    if temporal.get("status") != "unavailable" and temporal.get("night_flow_pct_change") is not None:
        nf_pct = temporal["night_flow_pct_change"]
        sign_bn = "বেশি" if nf_pct >= 0 else "কম"
        bn_parts.append(
            f"রাতের সর্বনিম্ন পানি প্রবাহ স্বাভাবিক গড়ের চেয়ে {_to_bn_num(abs(nf_pct))}% {sign_bn}।"
        )
    if issue == "billing_batch_artifact":
        bn_parts.append("মিটারকৃত ব্যবহার হঠাৎ বাড়লেও মূল প্রবাহ স্থির থাকায় এটি বিলিং ব্যাচ সংক্রান্ত অসঙ্গতি বলে ধারণা করা হচ্ছে।")
    if hydraulic.get("feed_status") == "stale":
        mins = int(round(hydraulic.get("staleness_minutes", 0)))
        bn_parts.append(f"পানির চাপ মাপার সেন্সর থেকে তথ্য আসতে {_to_bn_num(mins)} মিনিট দেরি হচ্ছে।")
    elif hydraulic.get("feed_status") == "offline":
        bn_parts.append("পানির চাপ মাপার সেন্সর বর্তমানে অফলাইনে রয়েছে।")
    bn_parts.append(f"এই মূল্যায়নের ওপর নির্ভরযোগ্যতা {conf_bn} ({_to_bn_num(int(round(conf * 100)))}%)।")
    bn_parts.append(f"পরবর্তী নিরাপদ পদক্ষেপ: {bn_action}")

    return {
        "issue_label": ISSUE_DISPLAY.get(issue, (issue.replace("_", " ").title(), "Medium"))[0],
        "supporting_evidence": supporting,
        "conflicting_evidence": conflicting,
        "what_signals_disagree": disagreement,
        "alternatives_considered": alternatives,
        "confidence_explanation": confidence_explanation,
        "recommended_next_step": next_step,
        "human_decision_boundary": human_decisions,
        "bangla_alert": " ".join(bn_parts),
    }
