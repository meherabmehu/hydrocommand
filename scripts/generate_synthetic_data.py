#!/usr/bin/env python3
"""
Deterministic Synthetic Data Generation Pipeline (synth_v1.0) for HydroCommand.
1. Generates 90-day historical baseline (720 rows: 8 DMAs x 90 days before 2025-11-28)
   preserving exact official DMA baseline anchors and calibrated with DS-11 real demand priors.
2. Generates episode-separated Train (~40,000), Validation (~10,000), and Test (~10,000)
   tabular datasets with strictly causal rolling features (no future leakage, no generator IDs
   in features, held-out DMA scales and anomaly ranges in val/test).
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SYNTH_DIR = ROOT / "data" / "synthetic"
PRIORS_PATH = ROOT / "data" / "external" / "external_priors.json"

GENERATOR_VERSION = "synth_v1.0"
BASELINE_SEED = 202604

# Normal operating anchors derived strictly from baseline non-anomaly rows of official samples/dma_metrics.csv
DMA_BASELINES = {
    "DMA-GUL-014": {"metered": 700.0, "night_flow": 18.0, "inflow": 734.0},
    "DMA-DHN-003": {"metered": 381.0, "night_flow": 12.4, "inflow": 391.0},
    "DMA-MDP-007": {"metered": 510.0, "night_flow": 15.0, "inflow": 520.0},
    "DMA-JTR-002": {"metered": 445.0, "night_flow": 14.1, "inflow": 460.0},
    "DMA-UTT-011": {"metered": 398.0, "night_flow": 11.2, "inflow": 405.0},
    "DMA-BRD-005": {"metered": 378.0, "night_flow": 8.5, "inflow": 400.0},
    "DMA-MOT-012": {"metered": 238.0, "night_flow": 7.1, "inflow": 250.0},
    "DMA-MDP-019": {"metered": 590.0, "night_flow": 16.2, "inflow": 600.0},
}


def load_priors() -> dict:
    if PRIORS_PATH.exists():
        return json.loads(PRIORS_PATH.read_text(encoding="utf-8"))
    return {}


def generate_90d_historical_baseline(priors: dict) -> pd.DataFrame:
    rng = np.random.default_rng(BASELINE_SEED)
    wknd_ratio = priors.get("DS-11_german_demand", {}).get("weekend_to_weekday_ratio", 0.95)
    # Dampen weekend factor modestly for municipal residential/mixed DMAs
    wknd_factor = 1.0 - (1.0 - wknd_ratio) * 0.45

    end_day = datetime(2025, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    start_day = end_day - timedelta(days=89)  # 90 days inclusive: 2025-08-30 .. 2025-11-27

    rows = []
    for dma_id, base in DMA_BASELINES.items():
        base_loss = base["inflow"] - base["metered"]
        for d in range(90):
            ts = start_day + timedelta(days=d)
            # Mild seasonal wave (late monsoon to dry early winter) + weekend factor + realistic noise
            seasonal = 1.0 + 0.015 * np.sin(2 * np.pi * d / 60.0)
            dow_mult = wknd_factor if ts.weekday() in (4, 5) else 1.0  # Fri/Sat weekend in Dhaka
            noise_c = rng.normal(0.0, 0.014)
            noise_nf = rng.normal(0.0, 0.018)
            noise_loss = rng.normal(0.0, max(1.2, base_loss * 0.07))

            metered = max(10.0, base["metered"] * seasonal * dow_mult * (1.0 + noise_c))
            loss = max(2.0, base_loss + noise_loss)
            inflow = metered + loss
            night_flow = max(1.0, base["night_flow"] * (1.0 + noise_nf))
            # Physical consistency: night flow must stay below average hourly inflow
            night_flow = min(night_flow, (inflow / 24.0) * 0.85)

            # Inject 1 realistic historical billing_batch event on day 45 for DMA-DHN-003 (well before eval)
            flags = "ok"
            if dma_id == "DMA-DHN-003" and d == 45:
                metered = round(metered * 1.28, 2)
                flags = "billing_batch"

            rows.append({
                "dma_id": dma_id,
                "ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "metered_consumption_kl": round(float(metered), 2),
                "night_flow_kl_h": round(float(night_flow), 2),
                "inflow_kl": round(float(inflow), 2),
                "data_quality_flags": flags,
                "ground_truth_tag": "",
                "source_provenance": "synthetic_baseline_extension",
                "generator_version": GENERATOR_VERSION,
                "generator_seed": BASELINE_SEED,
            })

    df = pd.DataFrame(rows)
    return df


def compute_causal_episode_features(ep_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute strictly causal rolling features using ONLY past observations (t-1 and earlier)
    for baseline statistics, avoiding any future leakage.
    """
    ep = ep_df.copy().reset_index(drop=True)
    n = len(ep)
    ep["apparent_loss_kl"] = ep["inflow_kl"] - ep["metered_consumption_kl"]

    # Initialize causal arrays
    nf_med = np.zeros(n)
    nf_mad = np.zeros(n)
    al_med = np.zeros(n)
    al_mad = np.zeros(n)
    mc_med = np.zeros(n)
    in_med = np.zeros(n)
    nf_ewma = np.zeros(n)
    nf_cusum = np.zeros(n)
    nf_slope3 = np.zeros(n)
    nf_persist = np.zeros(n)

    nf_vals = ep["night_flow_kl_h"].values
    al_vals = ep["apparent_loss_kl"].values
    mc_vals = ep["metered_consumption_kl"].values
    in_vals = ep["inflow_kl"].values
    flags_list = ep["data_quality_flags"].values

    alpha = 0.25
    cusum_pos = 0.0
    persist_cnt = 0

    for t in range(n):
        start = max(0, t - 28)
        hist_slice = slice(start, max(1, t))  # strictly past window; t=0 uses self as bootstrap
        if t == 0:
            nf_med[t] = nf_vals[0]
            nf_mad[t] = max(0.35, nf_vals[0] * 0.025)
            al_med[t] = al_vals[0]
            al_mad[t] = max(2.5, abs(al_vals[0]) * 0.12)
            mc_med[t] = mc_vals[0]
            in_med[t] = in_vals[0]
            nf_ewma[t] = nf_vals[0]
            nf_cusum[t] = 0.0
            nf_slope3[t] = 0.0
            nf_persist[t] = 0
            continue

        # Exclude known billing_batch days from normal baseline median
        valid_idx = [i for i in range(start, t) if "billing_batch" not in str(flags_list[i])]
        if len(valid_idx) < 5:
            valid_idx = list(range(start, t))

        h_nf = nf_vals[valid_idx]
        h_al = al_vals[valid_idx]
        h_mc = mc_vals[valid_idx]
        h_in = in_vals[valid_idx]

        med_nf = float(np.median(h_nf))
        mad_nf = float(np.median(np.abs(h_nf - med_nf))) * 1.4826
        mad_nf = max(mad_nf, max(0.30, med_nf * 0.02))

        med_al = float(np.median(h_al))
        mad_al = float(np.median(np.abs(h_al - med_al))) * 1.4826
        med_in = float(np.median(h_in))
        mad_al = max(mad_al, max(2.0, med_in * 0.015))

        nf_med[t] = med_nf
        nf_mad[t] = mad_nf
        al_med[t] = med_al
        al_mad[t] = mad_al
        mc_med[t] = float(np.median(h_mc))
        in_med[t] = med_in

        nf_ewma[t] = alpha * nf_vals[t] + (1.0 - alpha) * nf_ewma[t - 1]
        z_nf = (nf_vals[t] - med_nf) / mad_nf
        # One-sided CUSUM with slack k=0.75 sigma, decaying slowly when back to normal
        if z_nf > 0.75:
            cusum_pos = min(30.0, cusum_pos + (z_nf - 0.75))
            persist_cnt = min(14, persist_cnt + 1)
        else:
            cusum_pos = max(0.0, cusum_pos * 0.5 - 0.5)
            persist_cnt = 0
        nf_cusum[t] = cusum_pos
        nf_persist[t] = persist_cnt

        if t >= 3:
            nf_slope3[t] = (nf_vals[t] - nf_vals[t - 3]) / max(1.0, med_nf)
        else:
            nf_slope3[t] = (nf_vals[t] - nf_vals[0]) / max(1.0, med_nf)

    ep["nf_baseline_med"] = nf_med
    ep["night_flow_pct_change"] = (nf_vals - nf_med) / np.maximum(1.0, nf_med)
    ep["night_flow_zscore_mad"] = np.clip((nf_vals - nf_med) / np.maximum(0.25, nf_mad), -10.0, 25.0)
    ep["night_flow_ewma_diff"] = (nf_ewma - nf_med) / np.maximum(1.0, nf_med)
    ep["night_flow_cusum"] = nf_cusum
    ep["night_flow_slope_3d"] = nf_slope3
    ep["night_flow_persistence_days"] = nf_persist

    ep["apparent_loss_delta_kl"] = al_vals - al_med
    ep["apparent_loss_zscore_mad"] = np.clip((al_vals - al_med) / np.maximum(1.5, al_mad), -20.0, 30.0)
    ep["apparent_loss_ratio_inflow"] = al_vals / np.maximum(1.0, in_vals)
    ep["is_negative_apparent_loss"] = (al_vals < -5.0).astype(int)

    ep["consumption_pct_change"] = (mc_vals - mc_med) / np.maximum(1.0, mc_med)
    ep["inflow_pct_change"] = (in_vals - in_med) / np.maximum(1.0, in_med)
    ep["inflow_consumption_gap_pct"] = ep["inflow_pct_change"] - ep["consumption_pct_change"]
    ep["night_to_avg_inflow_ratio"] = nf_vals / np.maximum(1.0, in_vals / 24.0)

    ep["has_billing_batch_flag"] = ep["data_quality_flags"].astype(str).str.contains("billing_batch").astype(int)
    ep["has_stale_flag"] = ep["data_quality_flags"].astype(str).str.contains("stale").astype(int)
    return ep


def generate_episode_partition(
    n_episodes: int,
    days_per_episode: int,
    seed: int,
    partition_name: str,
    priors: dict,
    scale_range: tuple[float, float],
    leak_range: tuple[float, float],
) -> pd.DataFrame:
    """
    Generate independent synthetic DMA episodes with realistic overlapping noise,
    subtle anomalies, and multi-cause events. Drops first 20 warmup days per episode
    so rolling baselines are mature and non-leaky.
    """
    rng = np.random.default_rng(seed)
    wknd_ratio = priors.get("DS-11_german_demand", {}).get("weekend_to_weekday_ratio", 0.95)
    wknd_factor = 1.0 - (1.0 - wknd_ratio) * 0.45
    heat_prior = priors.get("DS-11_german_demand", {}).get("p90_heat_demand_uplift", 0.19)

    warmup = 20
    total_days = warmup + days_per_episode
    all_frames = []

    for ep_idx in range(n_episodes):
        base_metered = rng.uniform(scale_range[0], scale_range[1])
        base_loss_ratio = rng.uniform(0.02, 0.065)
        base_loss = base_metered * base_loss_ratio
        base_inflow = base_metered + base_loss
        nf_ratio = rng.uniform(0.45, 0.72)  # Synthetic DMA night flow ratio
        base_nf = (base_inflow / 24.0) * nf_ratio
        base_pressure = rng.uniform(152.0, 178.0)

        # Schedule 1-3 distinct realistic events in [warmup, total_days)
        event_labels = ["normal"] * total_days
        has_leak = np.zeros(total_days, dtype=int)
        has_heat = np.zeros(total_days, dtype=int)
        has_billing = np.zeros(total_days, dtype=int)

        nf_add = np.zeros(total_days)
        loss_add = np.zeros(total_days)
        heat_mult = np.ones(total_days)
        bill_mult = np.ones(total_days)
        flags = ["ok"] * total_days
        pressure_sev = np.zeros(total_days)
        pressure_kpa = np.full(total_days, base_pressure)
        feed_degraded = np.zeros(total_days, dtype=int)
        wo_age = np.zeros(total_days)
        wo_sla_urg = np.zeros(total_days)
        rep_clusters = np.zeros(total_days)

        # Inject realistic routine/maintenance open work orders and nuisance pressure dips
        # across ALL regimes so models NEVER learn open_wo_age_days > 0 as a spurious leak shortcut!
        if rng.random() < 0.22:
            wo_st = int(rng.integers(warmup, total_days - 5))
            wo_dur = int(rng.integers(3, 14))
            base_age = rng.uniform(0.5, 10.0)
            urg = rng.uniform(0.25, 0.85)
            for t in range(wo_st, min(total_days, wo_st + wo_dur)):
                wo_age[t] = max(wo_age[t], base_age + (t - wo_st))
                wo_sla_urg[t] = max(wo_sla_urg[t], urg)

        for t in range(warmup, total_days):
            if rng.random() < 0.035:
                pressure_sev[t] = max(pressure_sev[t], 1.0)
                pressure_kpa[t] -= rng.uniform(4.0, 12.0)

        n_events = int(rng.choice([1, 2, 3], p=[0.30, 0.45, 0.25]))
        for _ in range(n_events):
            etype = rng.choice(
                ["gradual_leak", "sudden_leak", "billing_artifact", "heat_surge", "combined_stress", "report_flood"],
                p=[0.24, 0.20, 0.16, 0.16, 0.14, 0.10],
            )
            start_t = int(rng.integers(warmup + 2, total_days - 8))
            dur = int(rng.integers(3, 12))
            end_t = min(total_days, start_t + dur)

            if etype == "gradual_leak":
                peak_pct = rng.uniform(leak_range[0], leak_range[1])
                has_existing_wo = rng.random() < 0.35  # Most leaks occur BEFORE a WO is opened!
                for t in range(start_t, end_t):
                    frac = (t - start_t + 1) / max(1, (end_t - start_t))
                    # Subtle early onset -> realistic non-trivial detection!
                    nf_inc = base_nf * peak_pct * (0.25 + 0.75 * frac)
                    nf_add[t] = max(nf_add[t], nf_inc)
                    loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(16.0, 23.0))
                    has_leak[t] = 1
                    if frac > 0.45 and rng.random() < 0.70:
                        pressure_sev[t] = max(pressure_sev[t], rng.choice([1.0, 2.0]))
                        pressure_kpa[t] -= rng.uniform(8.0, 26.0)
                    if frac > 0.35 and rng.random() < 0.65:
                        rep_clusters[t] += rng.integers(1, 5)
                    if has_existing_wo and frac > 0.4:
                        wo_age[t] = max(wo_age[t], (t - start_t) + rng.uniform(0, 6))
                        wo_sla_urg[t] = max(wo_sla_urg[t], rng.uniform(0.3, 0.9))

            elif etype == "sudden_leak":
                peak_pct = rng.uniform(leak_range[0] * 1.1, leak_range[1] * 1.25)
                has_existing_wo = rng.random() < 0.40
                for t in range(start_t, end_t):
                    nf_inc = base_nf * peak_pct * rng.uniform(0.88, 1.12)
                    nf_add[t] = max(nf_add[t], nf_inc)
                    loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(17.0, 24.0))
                    has_leak[t] = 1
                    if rng.random() < 0.80:
                        pressure_sev[t] = max(pressure_sev[t], rng.choice([2.0, 3.0]))
                        pressure_kpa[t] -= rng.uniform(14.0, 38.0)
                    rep_clusters[t] += rng.integers(1, 6)
                    if has_existing_wo:
                        wo_age[t] = max(wo_age[t], (t - start_t) + rng.uniform(1, 10))
                        wo_sla_urg[t] = max(wo_sla_urg[t], rng.uniform(0.5, 1.0))

            elif etype == "billing_artifact":
                # 1-2 day billing cycle batch spike in metered consumption ONLY
                b_end = min(total_days, start_t + int(rng.integers(1, 3)))
                mult = rng.uniform(1.14, 1.50)
                for t in range(start_t, b_end):
                    bill_mult[t] = max(bill_mult[t], mult)
                    has_billing[t] = 1
                    # 65% flagged billing_batch, 35% unflagged so model learns true water-balance signature!
                    if rng.random() < 0.65:
                        flags[t] = "billing_batch"

            elif etype == "heat_surge":
                uplift = rng.uniform(0.06, min(0.24, heat_prior + 0.05))
                for t in range(start_t, end_t):
                    heat_mult[t] = max(heat_mult[t], 1.0 + uplift * rng.uniform(0.8, 1.15))
                    has_heat[t] = 1
                    if rng.random() < 0.35:
                        pressure_sev[t] = max(pressure_sev[t], 1.0)
                        pressure_kpa[t] -= rng.uniform(4.0, 12.0)

            elif etype == "combined_stress":
                # Leak + Heat surge together (like Scenario D)
                peak_pct = rng.uniform(leak_range[0] * 1.05, leak_range[1] * 1.15)
                uplift = rng.uniform(0.07, 0.20)
                has_existing_wo = rng.random() < 0.45
                for t in range(start_t, end_t):
                    nf_inc = base_nf * peak_pct * rng.uniform(0.85, 1.12)
                    nf_add[t] = max(nf_add[t], nf_inc)
                    loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(17.0, 23.0))
                    heat_mult[t] = max(heat_mult[t], 1.0 + uplift * rng.uniform(0.85, 1.15))
                    has_leak[t] = 1
                    has_heat[t] = 1
                    if rng.random() < 0.80:
                        pressure_sev[t] = max(pressure_sev[t], rng.choice([2.0, 3.0]))
                        pressure_kpa[t] -= rng.uniform(12.0, 32.0)
                    rep_clusters[t] += rng.integers(1, 5)
                    if has_existing_wo:
                        wo_age[t] = max(wo_age[t], (t - start_t) + rng.uniform(1, 10))
                        wo_sla_urg[t] = max(wo_sla_urg[t], rng.uniform(0.4, 0.95))

            elif etype == "report_flood":
                # Citizen complaints burst while metrics stay normal (Scenario B analog)
                r_end = min(total_days, start_t + int(rng.integers(1, 3)))
                for t in range(start_t, r_end):
                    rep_clusters[t] += rng.integers(3, 8)

        # Occasional stale/missing sensor simulation (10% of episodes)
        if rng.random() < 0.12:
            st = int(rng.integers(warmup, total_days - 3))
            for t in range(st, min(total_days, st + 3)):
                if flags[t] == "ok":
                    flags[t] = "stale"
                feed_degraded[t] = 1

        # Simulate daily observations with realistic measurement noise
        ep_rows = []
        for t in range(total_days):
            seasonal = 1.0 + 0.025 * np.sin(2 * np.pi * t / 45.0)
            dow_mult = wknd_factor if (t % 7) in (4, 5) else 1.0
            noise_c = rng.normal(0.0, 0.022)
            noise_nf = rng.normal(0.0, 0.032)
            noise_loss = rng.normal(0.0, max(2.2, base_loss * 0.12))

            true_demand = max(20.0, base_metered * seasonal * dow_mult * heat_mult[t] * (1.0 + noise_c))
            true_loss = max(2.0, base_loss + loss_add[t] + noise_loss)
            inflow = true_demand + true_loss
            metered = true_demand * bill_mult[t]
            night_flow = max(1.0, (base_nf + nf_add[t]) * (1.0 + noise_nf))
            night_flow = min(night_flow, (inflow / 24.0) * 0.94)

            p_kpa = max(85.0, pressure_kpa[t] + rng.normal(0.0, 3.5))
            p_dev = (p_kpa - base_pressure) / base_pressure

            # Assign primary multi-class label honestly from ground-truth causal regime
            if has_billing[t] and not has_leak[t]:
                label = "billing_artifact"
            elif has_leak[t] and has_heat[t]:
                label = "combined_stress"
            elif has_leak[t]:
                label = "physical_leak"
            elif has_heat[t]:
                label = "heat_demand_surge"
            else:
                label = "normal"

            ep_rows.append({
                "metered_consumption_kl": round(float(metered), 2),
                "night_flow_kl_h": round(float(night_flow), 2),
                "inflow_kl": round(float(inflow), 2),
                "data_quality_flags": flags[t],
                "pressure_drop_severity_num": float(pressure_sev[t]),
                "pressure_kpa_dev": round(float(p_dev), 4),
                "feed_degraded_flag": int(feed_degraded[t]),
                "open_wo_age_days": round(float(wo_age[t]), 2),
                "open_wo_sla_urgency": round(float(wo_sla_urg[t]), 4),
                "unique_report_clusters": int(rep_clusters[t]),
                "label_class": label,
                "label_is_leak": int(has_leak[t]),
            })

        ep_df = pd.DataFrame(ep_rows)
        feat_df = compute_causal_episode_features(ep_df)
        # Drop warmup rows so every kept row has mature 20-28d causal baselines
        all_frames.append(feat_df.iloc[warmup:].reset_index(drop=True))

    result = pd.concat(all_frames, ignore_index=True)
    return result


def generate_hard_stress_partition(
    n_episodes: int = 60,
    days_per_episode: int = 100,
    seed: int = 202699,
    priors: dict = None,
) -> pd.DataFrame:
    """
    Independent Hard Out-of-Distribution (OOD) Stress-Test Partition (stress_v1.0).
    NEVER used for training or model selection. Explicitly stresses:
      - weak_gradual_leak: incipient 4%-11% night-flow ramp under heavy noise
      - intermittent_leak: pressure-dependent / intermittent night-flow leakage
      - silent_billing_artifact: unflagged billing spikes (75% missing billing_batch flag)
      - noisy_heat_and_pressure: demand surges + nuisance pressure dips on normal days
      - combined_degraded_stress: moderate leak + demand uplift + degraded/stale telemetry
    """
    priors = priors or {}
    rng = np.random.default_rng(seed)
    wknd_ratio = priors.get("DS-11_german_demand", {}).get("weekend_to_weekday_ratio", 0.95)
    wknd_factor = 1.0 - (1.0 - wknd_ratio) * 0.45

    warmup = 20
    total_days = warmup + days_per_episode
    all_frames = []

    for _ in range(n_episodes):
        # Broader OOD DMA scales & baseline loss ratios
        base_metered = rng.uniform(130.0, 1050.0)
        base_loss_ratio = rng.uniform(0.015, 0.095)
        base_loss = base_metered * base_loss_ratio
        base_inflow = base_metered + base_loss
        nf_ratio = rng.uniform(0.38, 0.78)
        base_nf = (base_inflow / 24.0) * nf_ratio
        base_pressure = rng.uniform(140.0, 190.0)

        has_leak = np.zeros(total_days, dtype=int)
        has_heat = np.zeros(total_days, dtype=int)
        has_billing = np.zeros(total_days, dtype=int)
        stress_regime = ["noisy_normal"] * total_days

        nf_add = np.zeros(total_days)
        loss_add = np.zeros(total_days)
        heat_mult = np.ones(total_days)
        bill_mult = np.ones(total_days)
        flags = ["ok"] * total_days
        pressure_sev = np.zeros(total_days)
        pressure_kpa = np.full(total_days, base_pressure)
        feed_degraded = np.zeros(total_days, dtype=int)
        wo_age = np.zeros(total_days)
        wo_sla_urg = np.zeros(total_days)
        rep_clusters = np.zeros(total_days)

        # Inject routine open work orders on 20% of stress episodes & nuisance pressure jitter on 6% of normal days
        if rng.random() < 0.20:
            wo_st = int(rng.integers(warmup, total_days - 5))
            for t in range(wo_st, min(total_days, wo_st + int(rng.integers(3, 12)))):
                wo_age[t] = max(wo_age[t], rng.uniform(1.0, 9.0))
                wo_sla_urg[t] = max(wo_sla_urg[t], rng.uniform(0.3, 0.85))
        for t in range(warmup, total_days):
            if rng.random() < 0.06:
                pressure_sev[t] = rng.choice([1.0, 2.0], p=[0.75, 0.25])
                pressure_kpa[t] -= rng.uniform(5.0, 16.0)

        n_events = int(rng.choice([2, 3], p=[0.5, 0.5]))
        for _ in range(n_events):
            etype = rng.choice(
                [
                    "weak_gradual_leak",
                    "intermittent_leak",
                    "silent_billing_artifact",
                    "noisy_heat_surge",
                    "combined_degraded_stress",
                ],
                p=[0.24, 0.20, 0.20, 0.18, 0.18],
            )
            start_t = int(rng.integers(warmup + 2, total_days - 10))
            dur = int(rng.integers(4, 12))
            end_t = min(total_days, start_t + dur)

            if etype == "weak_gradual_leak":
                peak_pct = rng.uniform(0.045, 0.125)
                for t in range(start_t, end_t):
                    frac = (t - start_t + 1) / max(1, end_t - start_t)
                    nf_inc = base_nf * peak_pct * (0.35 + 0.65 * frac)
                    nf_add[t] = max(nf_add[t], nf_inc)
                    loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(13.0, 20.0))
                    has_leak[t] = 1
                    stress_regime[t] = "weak_gradual_leak"
                    if frac > 0.6 and rng.random() < 0.45:
                        pressure_sev[t] = max(pressure_sev[t], 1.0)
                        pressure_kpa[t] -= rng.uniform(5.0, 14.0)

            elif etype == "intermittent_leak":
                peak_pct = rng.uniform(0.09, 0.24)
                for t in range(start_t, end_t):
                    if rng.random() < 0.65:
                        nf_inc = base_nf * peak_pct * rng.uniform(0.75, 1.15)
                        nf_add[t] = max(nf_add[t], nf_inc)
                        loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(14.0, 21.0))
                        has_leak[t] = 1
                        stress_regime[t] = "intermittent_leak"
                        if rng.random() < 0.55:
                            pressure_sev[t] = max(pressure_sev[t], rng.choice([1.0, 2.0]))
                            pressure_kpa[t] -= rng.uniform(8.0, 22.0)

            elif etype == "silent_billing_artifact":
                b_end = min(total_days, start_t + int(rng.integers(1, 3)))
                mult = rng.uniform(1.10, 1.45)
                for t in range(start_t, b_end):
                    bill_mult[t] = max(bill_mult[t], mult)
                    has_billing[t] = 1
                    stress_regime[t] = "silent_billing_artifact"
                    # 75% UNFLAGGED billing spikes to test true water-balance discrimination!
                    if rng.random() < 0.25:
                        flags[t] = "billing_batch"

            elif etype == "noisy_heat_surge":
                uplift = rng.uniform(0.05, 0.26)
                for t in range(start_t, end_t):
                    heat_mult[t] = max(heat_mult[t], 1.0 + uplift * rng.uniform(0.75, 1.2))
                    has_heat[t] = 1
                    if stress_regime[t] == "noisy_normal":
                        stress_regime[t] = "noisy_heat_surge"
                    if rng.random() < 0.55:
                        pressure_sev[t] = max(pressure_sev[t], rng.choice([1.0, 2.0]))
                        pressure_kpa[t] -= rng.uniform(8.0, 20.0)

            elif etype == "combined_degraded_stress":
                peak_pct = rng.uniform(0.08, 0.22)
                uplift = rng.uniform(0.06, 0.20)
                for t in range(start_t, end_t):
                    nf_inc = base_nf * peak_pct * rng.uniform(0.8, 1.15)
                    nf_add[t] = max(nf_add[t], nf_inc)
                    loss_add[t] = max(loss_add[t], nf_inc * rng.uniform(14.0, 22.0))
                    heat_mult[t] = max(heat_mult[t], 1.0 + uplift * rng.uniform(0.8, 1.15))
                    has_leak[t] = 1
                    has_heat[t] = 1
                    stress_regime[t] = "combined_degraded_stress"
                    if rng.random() < 0.40:
                        feed_degraded[t] = 1
                        if flags[t] == "ok":
                            flags[t] = "stale"
                    if rng.random() < 0.70:
                        pressure_sev[t] = max(pressure_sev[t], rng.choice([2.0, 3.0]))
                        pressure_kpa[t] -= rng.uniform(10.0, 30.0)

        ep_rows = []
        for t in range(total_days):
            seasonal = 1.0 + 0.035 * np.sin(2 * np.pi * t / 40.0)
            dow_mult = wknd_factor if (t % 7) in (4, 5) else 1.0
            # ~2.0x higher measurement noise than training distribution
            noise_c = rng.normal(0.0, 0.042)
            noise_nf = rng.normal(0.0, 0.058)
            noise_loss = rng.normal(0.0, max(4.0, base_loss * 0.22))

            true_demand = max(20.0, base_metered * seasonal * dow_mult * heat_mult[t] * (1.0 + noise_c))
            true_loss = max(2.0, base_loss + loss_add[t] + noise_loss)
            inflow = true_demand + true_loss
            metered = true_demand * bill_mult[t]
            night_flow = max(1.0, (base_nf + nf_add[t]) * (1.0 + noise_nf))
            night_flow = min(night_flow, (inflow / 24.0) * 0.95)

            p_kpa = max(80.0, pressure_kpa[t] + rng.normal(0.0, 6.5))
            p_dev = (p_kpa - base_pressure) / base_pressure

            if has_billing[t] and not has_leak[t]:
                label = "billing_artifact"
            elif has_leak[t] and has_heat[t]:
                label = "combined_stress"
            elif has_leak[t]:
                label = "physical_leak"
            elif has_heat[t]:
                label = "heat_demand_surge"
            else:
                label = "normal"

            ep_rows.append({
                "metered_consumption_kl": round(float(metered), 2),
                "night_flow_kl_h": round(float(night_flow), 2),
                "inflow_kl": round(float(inflow), 2),
                "data_quality_flags": flags[t],
                "pressure_drop_severity_num": float(pressure_sev[t]),
                "pressure_kpa_dev": round(float(p_dev), 4),
                "feed_degraded_flag": int(feed_degraded[t]),
                "open_wo_age_days": round(float(wo_age[t]), 2),
                "open_wo_sla_urgency": round(float(wo_sla_urg[t]), 4),
                "unique_report_clusters": int(rep_clusters[t]),
                "label_class": label,
                "label_is_leak": int(has_leak[t]),
                "stress_regime": stress_regime[t],
            })

        ep_df = pd.DataFrame(ep_rows)
        feat_df = compute_causal_episode_features(ep_df)
        all_frames.append(feat_df.iloc[warmup:].reset_index(drop=True))

    return pd.concat(all_frames, ignore_index=True)


def main():
    SYNTH_DIR.mkdir(parents=True, exist_ok=True)
    priors = load_priors()

    # 1. 90-day historical baseline for the 8 official DMAs (720 rows)
    hist_df = generate_90d_historical_baseline(priors)
    hist_path = SYNTH_DIR / "historical_baseline_90d.csv"
    hist_df.to_csv(hist_path, index=False)
    print(f"Generated 90-day historical baseline: {len(hist_df)} rows -> {hist_path.relative_to(ROOT)}")

    # 2. Independent episode-split Train (~40k), Val (~10k), Test (~10k)
    # Val & Test use distinct seeds AND shifted DMA/leak parameter ranges to prevent shortcut memorization
    train_df = generate_episode_partition(
        n_episodes=400,
        days_per_episode=100,
        seed=1001,
        partition_name="train",
        priors=priors,
        scale_range=(220.0, 760.0),
        leak_range=(0.08, 0.48),
    )
    val_df = generate_episode_partition(
        n_episodes=100,
        days_per_episode=100,
        seed=2002,
        partition_name="val",
        priors=priors,
        scale_range=(190.0, 820.0),
        leak_range=(0.07, 0.52),
    )
    test_df = generate_episode_partition(
        n_episodes=100,
        days_per_episode=100,
        seed=3003,
        partition_name="test",
        priors=priors,
        scale_range=(180.0, 850.0),
        leak_range=(0.07, 0.55),
    )
    stress_df = generate_hard_stress_partition(
        n_episodes=60,
        days_per_episode=100,
        seed=202699,
        priors=priors,
    )

    train_df.to_csv(SYNTH_DIR / "episodes_train.csv", index=False)
    val_df.to_csv(SYNTH_DIR / "episodes_val.csv", index=False)
    test_df.to_csv(SYNTH_DIR / "episodes_test.csv", index=False)
    stress_df.to_csv(SYNTH_DIR / "episodes_stress_test.csv", index=False)

    summary = {
        "generator_version": GENERATOR_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "historical_baseline_90d": {
            "rows": int(len(hist_df)),
            "dmas": int(hist_df["dma_id"].nunique()),
            "date_range": [str(hist_df["ts"].min()), str(hist_df["ts"].max())],
            "seed": BASELINE_SEED,
        },
        "partitions": {
            "train": {"rows": int(len(train_df)), "episodes": 400, "seed": 1001, "class_counts": train_df["label_class"].value_counts().to_dict()},
            "val": {"rows": int(len(val_df)), "episodes": 100, "seed": 2002, "class_counts": val_df["label_class"].value_counts().to_dict()},
            "test": {"rows": int(len(test_df)), "episodes": 100, "seed": 3003, "class_counts": test_df["label_class"].value_counts().to_dict()},
            "hard_stress_test_ood": {
                "rows": int(len(stress_df)),
                "episodes": 60,
                "seed": 202699,
                "class_counts": stress_df["label_class"].value_counts().to_dict(),
                "stress_regimes": stress_df["stress_regime"].value_counts().to_dict(),
            },
        },
    }
    (SYNTH_DIR / "generation_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Synthetic generation summary:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
