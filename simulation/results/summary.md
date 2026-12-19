# Simulation results (SIMULATED)

Model of 1000 head-injury patients per run, 30 runs. Values are means with the 5th–95th percentile across runs. These are outputs of a model with stated assumptions, not field data.

| Measure | Today | Rules + specialist, no safety net | Refer-or-Retain with safety net |
|---|---|---|---|
| Median minutes to definitive care (patients needing surgery) | 107 (97–121) | 67 (67–67) | 67 (67–67) |
| 90th-percentile minutes to definitive care | 217 (212–251) | 190 (117–207) | 158 (89–207) |
| Transfers per 1,000 head-injury patients | 568 (543–590) | 237 (211–261) | 237 (211–261) |
| Unnecessary transfers per 1,000 | 443 (406–473) | 111 (98–126) | 111 (98–126) |
| Share of transfers that were unnecessary | 0.78 (0.74–0.81) | 0.47 (0.43–0.53) | 0.47 (0.43–0.53) |
| Patients bounced (extra hospital hop) per 1,000 | 159 (141–176) | 23 (14–30) | 23 (14–30) |
| Hospital hops per transferred patient | 1.28 (1.25–1.31) | 1.10 (1.06–1.12) | 1.10 (1.06–1.12) |
| Neurosurgeon alerts per 1,000 | 0 (0–0) | 882 (839–926) | 882 (839–926) |
| Automatic hub fallbacks per 1,000 | 0 (0–0) | 13 (7–18) | 13 (7–18) |
| Needed surgery but marked low-risk by rules, per 1,000 | 0.0 (0.0–0.0) | 2.7 (0.0–6.5) | 2.7 (0.0–6.5) |

## Sensitivity: how the result moves when assumptions change

Refer-or-Retain here means the full system, with the safety net.

| Changed assumption | Value | Median min to care: today → RoR | 90th-percentile min: today → RoR | Unnecessary transfers /1000: today → RoR | Hops: today → RoR |
|---|---|---|---|---|---|
| safety_net_detection_min | 25 | 107 → 67 | 217 → 152 | 443 → 111 | 1.28 → 1.10 |
| safety_net_detection_min | 40 | 107 → 67 | 217 → 158 | 443 → 111 | 1.28 → 1.10 |
| safety_net_detection_min | 70 | 107 → 67 | 217 → 170 | 443 → 111 | 1.28 → 1.10 |
| p_defensive | 0.3 | 103 → 67 | 215 → 158 | 262 → 111 | 1.28 → 1.10 |
| p_defensive | 0.5 | 107 → 67 | 217 → 158 | 443 → 111 | 1.28 → 1.10 |
| p_defensive | 0.7 | 103 → 67 | 216 → 158 | 619 → 111 | 1.28 → 1.10 |
| hub_accept | 0.3 | 178 → 67 | 259 → 158 | 436 → 111 | 1.49 → 1.10 |
| hub_accept | 0.5 | 107 → 67 | 217 → 158 | 443 → 111 | 1.28 → 1.10 |
| hub_accept | 0.7 | 90 → 67 | 204 → 158 | 436 → 111 | 1.14 → 1.10 |
| p_no_reply | 0.1 | 107 → 67 | 217 → 143 | 443 → 103 | 1.28 → 1.09 |
| p_no_reply | 0.3 | 107 → 67 | 217 → 158 | 443 → 111 | 1.28 → 1.10 |
| p_no_reply | 0.5 | 107 → 67 | 217 → 139 | 443 → 137 | 1.28 → 1.10 |
| specialist_specificity | 0.6 | 107 → 67 | 217 → 148 | 443 → 184 | 1.28 → 1.10 |
| specialist_specificity | 0.8 | 107 → 67 | 217 → 158 | 443 → 111 | 1.28 → 1.10 |
| specialist_specificity | 0.9 | 107 → 67 | 217 → 141 | 443 → 75 | 1.28 → 1.10 |

## Assumptions used

| Assumption | Value |
|---|---|
| share_mild | 0.8 |
| share_moderate | 0.1 |
| share_severe | 0.1 |
| need_mild_low_risk | 0.005 |
| need_mild_risk | 0.05 |
| need_moderate | 0.35 |
| need_severe | 0.7 |
| share_mild_with_risk | 0.4 |
| p_defensive | 0.5 |
| hub_accept | 0.5 |
| call_minutes | 25.0 |
| p_send_unannounced | 0.4 |
| hold_on_refusal_min | 60.0 |
| p_no_reply | 0.3 |
| system_accept | 0.9 |
| specialist_sensitivity | 0.95 |
| specialist_specificity | 0.8 |
| missed_detection_min | 120.0 |
| safety_net_detection_min | 40.0 |
| stabilise_min | 15.0 |
| patients | 1000 |
| runs | 30 |
