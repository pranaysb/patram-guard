# PatramGuard Evaluation Summary

- **Backend:** `replay:patram_traces.jsonl`
- **Benchmark:** 32 synthetic Indian GST documents (320 fields, zero real PII), `--seed 42`
- **Paired Bootstrap 95% CI (SER reduction, E vs A):** **10.01 pp** (95% CI: `[6.88, 13.44]` pp, 2,000 resamples)

| System | Cov | SelAcc | Silent Err (↓) | BadFAR (↓) | Clean Accept (↑) | AbsF1 (↑) | AURC (↓) | ECE (↓) | Brier (↓) | ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | 10.0% (32) | 100.0% | 100.0% | 0.0% | 0.182 | 0.100 | 0.100 | 20556 |
| **B: Native Abstention** | 87.5% | 97.9% | 1.9% (6) | 57.1% | 100.0% | 64.7% | 0.035 | 0.113 | 0.070 | 24159 |
| **C: Rules + Quality** | 76.2% | 99.2% | 0.6% (2) | 0.0% | 87.5% | 76.2% | 0.022 | 0.069 | 0.073 | 20239 |
| **D: PatramGuard v1** | 75.9% | 99.6% | 0.3% (1) | 0.0% | 87.5% | 77.2% | 0.022 | 0.063 | 0.070 | 31168 |
| **E: PatramGuard v2** | 75.0% | 100.0% | 0.0% (0) | 0.0% | 87.5% | 76.9% | 0.022 | 0.067 | 0.070 | 31163 |
