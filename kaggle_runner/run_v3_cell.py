# Paste into a cell in https://www.kaggle.com/code/pranaysb/notebook0f993d8dc3
# (Make sure HF_TOKEN secret is ON, and Save Version -> Save & Run All!)
import os, shutil
from pathlib import Path

!pip install -q "transformers==4.57.6" "huggingface-hub<1.0" accelerate einops opencv-python-headless matplotlib pydantic requests

work_dir = Path('/kaggle/working/patram-guard-v3')
input_dir = Path('/kaggle/input/patram-guard-code')
if not input_dir.exists():
    matches = list(Path('/kaggle/input').rglob('labels.jsonl'))
    input_dir = matches[0].parent.parent
if work_dir.exists():
    shutil.rmtree(work_dir)
shutil.copytree(input_dir, work_dir)

from kaggle_secrets import UserSecretsClient
tok = UserSecretsClient().get_secret('HF_TOKEN')
os.environ['HF_TOKEN'] = tok
os.environ['HUGGING_FACE_HUB_TOKEN'] = tok

%cd /kaggle/working/patram-guard-v3
!python3 scripts/record_v3_recovery_experiment.py --backend hf --model-id bharatgenai/Patram1.5-7B --out-dir results_v3

# Export results to /kaggle/working root for easy download
for name in ('v2_recovery_results.json', 'v3_patram_traces.jsonl'):
    src = work_dir / 'results_v3' / name
    if src.exists():
        shutil.copy2(src, Path('/kaggle/working') / name)
        print('Exported', name, src.stat().st_size, 'bytes')
