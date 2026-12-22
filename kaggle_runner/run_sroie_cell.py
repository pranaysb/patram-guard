# Single-cell runner for SROIE-25 (CC-BY-4.0 real-world scanned receipts) on Kaggle 2xT4
import os, shutil
from pathlib import Path

!pip install -q "transformers==4.57.6" "huggingface-hub<1.0" accelerate einops datasets opencv-python-headless pydantic requests

work_dir = Path('/kaggle/working/patram-guard-sroie')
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

%cd /kaggle/working/patram-guard-sroie
!python3 scripts/eval_sroie_public.py --n 25 --split test --out-dir results_sroie

for name in ('sroie_summary.json', 'sroie_rows.jsonl'):
    src = work_dir / 'results_sroie' / name
    if src.exists():
        shutil.copy2(src, Path('/kaggle/working') / name)
        print('Exported', name, src.stat().st_size, 'bytes')
