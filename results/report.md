# PatramGuard Evaluation Summary

- **Backend:** `simulated_vlm_dryrun`
- **Benchmark:** 32 synthetic Indian GST documents (zero real PII), `--seed 42`

> **NOTE:** These numbers come from `SimulatedPatramBackend` (an offline pipeline dry-run verifying code correctness on CPU). Re-run with `--backend hf` or `--backend vllm` on a 20GB+ GPU to record **real `bharatgenai/Patram1.5-7B` results** before final submission!

| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) | Mean Latency |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 92.5% | 7.5% | 100.0% | 0.0% | 0.108 | 420 ms |
| **B: Native Abstention** | 91.2% | 98.6% | 1.2% | 42.9% | 31.6% | 0.029 | 480 ms |
| **C: Rules + Quality** | 60.9% | 99.5% | 0.3% | 0.0% | 52.6% | 0.014 | 410 ms |
| **D: PatramGuard (Full)** | 60.6% | 100.0% | 0.0% | 0.0% | 53.5% | 0.013 | 726 ms |
