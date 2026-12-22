# PatramGuard Evaluation Summary

- **Backend:** `replay:patram_traces.jsonl`
- **Benchmark:** 32 synthetic Indian GST documents (zero real PII), `--seed 42`

| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) | Mean Latency |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | 10.0% | 100.0% | 0.0% | 0.182 | 20556 ms |
| **B: Native Abstention** | 87.5% | 97.9% | 1.9% | 57.1% | 64.7% | 0.035 | 24159 ms |
| **C: Rules + Quality** | 76.2% | 99.2% | 0.6% | 0.0% | 76.2% | 0.022 | 20240 ms |
| **D: PatramGuard (Full)** | 75.9% | 99.6% | 0.3% | 0.0% | 77.2% | 0.022 | 31163 ms |
