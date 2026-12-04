from typing import Any, Optional
import numpy as np
from scipy.optimize import linear_sum_assignment


SITE_WEIGHTS = {
    "hospital": 0.45,
    "clinic": 0.30,
    "school": 0.20,
    "other": 0.10,
}

# Preferred crew capability per operational issue pattern
PATTERN_CREW_PREFERENCE = {
    "persistent_physical_leak": "acoustic_survey",
    "physical_leak_onset": "acoustic_survey",
    "combined_leak_and_demand": "acoustic_survey",
    "billing_batch_artifact": "meter_audit",
    "report_driven_verification": "pressure_survey",
    "pressure_stress": "pressure_survey",
    "heat_demand_surge": "pressure_survey",
    "normal_operation": "acoustic_survey",
}


class ImpactAndCrewIntelligence:
    """
    Module 4: Impact & Crew Prioritization Intelligence.
    - Computes explainable operational impact (population, critical sites, NRW loss band, SLA urgency)
    - Separates operational impact from crew availability (high-impact DMAs stay visible even when crews are busy!)
    - Runs SciPy linear_sum_assignment constrained crew optimization against actual crews.csv availability
    - Includes a documented deterministic fallback ranker
    """

    model_version = "impact-scipy-optimizer-v1.0"
    fallback_version = "impact-deterministic-fallback-v1.0"

    def evaluate_dma_impact(
        self,
        dma: dict[str, Any],
        critical_sites: list[dict[str, Any]],
        open_work_orders: list[dict[str, Any]],
        temporal_out: dict[str, Any],
        force_fallback: bool = False,
    ) -> dict[str, Any]:
        pop = float(dma.get("population_est") or 25000)
        pop_norm = float(np.clip(pop / 65000.0, 0.1, 1.0))

        site_score = 0.0
        site_names = []
        for s in critical_sites:
            site_score += SITE_WEIGHTS.get(s.get("site_type", "other"), 0.10)
            site_names.append(f"{s['name']} ({s['site_type']})")
        site_score = float(np.clip(site_score, 0.0, 1.0))

        # Open work order SLA urgency
        sla_score = 0.0
        for wo in open_work_orders:
            if wo.get("status") == "closed":
                continue
            rem = wo.get("sla_hours_remaining")
            if rem is not None:
                sla_score = max(sla_score, float(np.clip(1.0 - float(rem) / 144.0, 0.15, 1.0)))
            else:
                sla_score = max(sla_score, 0.35)

        # Excess NRW volume magnitude (from temporal delta when available)
        al_delta = float(temporal_out.get("apparent_loss_delta_kl") or 0.0)
        nrw_mag = float(np.clip(max(0.0, al_delta) / 120.0, 0.0, 1.0))

        # Weighted multi-criteria impact score (0..1)
        impact_score = round(
            float(
                np.clip(
                    0.35 * site_score + 0.25 * pop_norm + 0.22 * sla_score + 0.18 * nrw_mag,
                    0.05,
                    1.0,
                )
            ),
            4,
        )

        evidence = [
            f"Estimated population served: {int(pop):,} ({dma.get('pipe_km_est', 0)} km pipe network).",
        ]
        if site_names:
            evidence.append(f"Critical sites in DMA: {', '.join(site_names)}.")
        else:
            evidence.append("No registered hospitals, clinics, or schools inside this DMA.")
        if al_delta > 10:
            band = temporal_out.get("estimated_excess_nrw_band_kl_day", [0, 0])
            evidence.append(f"Estimated excess NRW band: {band[0]:.0f}–{band[1]:.0f} kL/day above baseline.")

        return {
            "role": "impact_and_crew_prioritization",
            "status": "degraded_fallback" if force_fallback else "ok",
            "fallback_used": force_fallback,
            "model_version": self.fallback_version if force_fallback else self.model_version,
            "impact_score": impact_score,
            "factors": {
                "critical_site_exposure": round(site_score, 3),
                "population_exposure": round(pop_norm, 3),
                "sla_urgency": round(sla_score, 3),
                "nrw_volume_magnitude": round(nrw_mag, 3),
            },
            "critical_sites": critical_sites,
            "evidence": evidence,
        }

    def optimize_crew_recommendations(
        self,
        ranked_dmas: list[dict[str, Any]],
        crews: list[dict[str, Any]],
        active_assignments_by_crew: dict[str, int],
        force_fallback: bool = False,
    ) -> dict[str, dict[str, Any]]:
        """
        Match top priority DMAs against available crew capacity slots using SciPy
        linear_sum_assignment (respecting status=='available', max_jobs_per_shift,
        capability fit, and zone proximity). Recommendations ALWAYS require human approval.
        """
        # Build individual open job slots from currently available crews
        slots = []
        for c in crews:
            if c.get("status") != "available":
                continue
            used = active_assignments_by_crew.get(c["crew_id"], 0)
            remaining = max(0, int(c.get("max_jobs_per_shift", 1)) - used)
            for slot_idx in range(remaining):
                slots.append({**c, "slot_idx": slot_idx, "remaining_capacity": remaining})

        # Candidate DMAs needing field action (exclude normal low-priority & billing artifacts from acoustic crew)
        eligible = [
            d for d in ranked_dmas
            if d["operational_priority"] >= 35.0 and d["suspected_issue"] != "billing_batch_artifact"
        ]

        recommendations: dict[str, dict[str, Any]] = {}

        if not slots or not eligible:
            for d in ranked_dmas:
                recommendations[d["dma_id"]] = self._no_slot_recommendation(d, crews)
            return recommendations

        if force_fallback:
            # Deterministic greedy fallback assignment
            used_slots = set()
            for d in eligible:
                best_idx = None
                for i, s in enumerate(slots):
                    if i not in used_slots:
                        best_idx = i
                        break
                if best_idx is not None:
                    used_slots.add(best_idx)
                    s = slots[best_idx]
                    recommendations[d["dma_id"]] = self._format_slot_recommendation(d, s, "deterministic_fallback")
                else:
                    recommendations[d["dma_id"]] = self._no_slot_recommendation(d, crews)
        else:
            # SciPy linear_sum_assignment maximizing (priority * capability_fit + zone_bonus)
            cost_matrix = np.zeros((len(eligible), len(slots)), dtype=float)
            for i, d in enumerate(eligible):
                pref_type = PATTERN_CREW_PREFERENCE.get(d["suspected_issue"], "acoustic_survey")
                for j, s in enumerate(slots):
                    cap_mult = 1.15 if s["crew_type"] == pref_type else 0.85
                    zone_bonus = 8.0 if s.get("base_zone_code") == d.get("zone_code") else 0.0
                    # Penalize recommending excavation crew when verification is needed first
                    if s["crew_type"] == "excavation_repair" and d.get("review_required"):
                        cap_mult = 0.25
                    utility = d["operational_priority"] * cap_mult + zone_bonus
                    cost_matrix[i, j] = -utility

            row_ind, col_ind = linear_sum_assignment(cost_matrix)
            assigned_map = {int(r): slots[int(c)] for r, c in zip(row_ind, col_ind)}

            for i, d in enumerate(eligible):
                if i in assigned_map:
                    recommendations[d["dma_id"]] = self._format_slot_recommendation(
                        d, assigned_map[i], "scipy_linear_sum_assignment"
                    )
                else:
                    recommendations[d["dma_id"]] = self._no_slot_recommendation(d, crews)

        # Fill remaining low-priority / billing DMAs
        for d in ranked_dmas:
            if d["dma_id"] not in recommendations:
                recommendations[d["dma_id"]] = self._no_slot_recommendation(d, crews)

        return recommendations

    def _format_slot_recommendation(self, dma_entry: dict[str, Any], slot: dict[str, Any], method: str) -> dict[str, Any]:
        needs_verify = dma_entry.get("review_required", False) or dma_entry.get("degraded_mode", False)
        return {
            "recommended_crew_id": slot["crew_id"],
            "recommended_crew_name": slot["crew_name"],
            "crew_type": slot["crew_type"],
            "shift": slot["shift"],
            "availability_status": "available_now",
            "requires_human_approval": True,
            "optimization_method": method,
            "rationale": (
                f"Recommend {slot['crew_name']} ({slot['crew_type'].replace('_', ' ')}) for on-site verification "
                f"(coordinator approval required; {'verification-first due to uncertainty/degraded data' if needs_verify else 'verify before any excavation'})."
            ),
        }

    def _no_slot_recommendation(self, dma_entry: dict[str, Any], crews: list[dict[str, Any]]) -> dict[str, Any]:
        issue = dma_entry.get("suspected_issue", "normal_operation")
        if issue == "billing_batch_artifact":
            meter_crew = next((c for c in crews if c.get("crew_type") == "meter_audit"), None)
            return {
                "recommended_crew_id": meter_crew["crew_id"] if meter_crew else None,
                "recommended_crew_name": meter_crew["crew_name"] if meter_crew else "Meter Audit Team",
                "crew_type": "meter_audit",
                "shift": "day",
                "availability_status": "queue_day_shift",
                "requires_human_approval": True,
                "optimization_method": "policy_routing",
                "rationale": "Route to day-shift Meter Audit / Billing team. Do not dispatch night leak crew for a billing-cycle artifact.",
            }
        if dma_entry["operational_priority"] < 35.0:
            return {
                "recommended_crew_id": None,
                "recommended_crew_name": None,
                "crew_type": None,
                "shift": None,
                "availability_status": "monitor_only",
                "requires_human_approval": True,
                "optimization_method": "policy_routing",
                "rationale": "Routine monitoring only; no immediate field crew dispatch needed.",
            }
        return {
            "recommended_crew_id": None,
            "recommended_crew_name": None,
            "crew_type": "acoustic_survey",
            "shift": "next_available",
            "availability_status": "capacity_constrained",
            "requires_human_approval": True,
            "optimization_method": "capacity_guard",
            "rationale": "High operational priority remains visible, but all suitable night crew slots are currently allocated. Queue for next available shift or reassign with coordinator approval.",
        }
