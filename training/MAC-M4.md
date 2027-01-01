# Train on an Apple Silicon Mac (M4, 16 GB)

The trainer runs on `mps` when CUDA is absent. Features are gathered and summed
over a padded `[B, 32]` index tensor, so no `EmbeddingBag` MPS kernel is needed.
Checkpoints are saved on CPU, so a run can move between Mac and Linux.

## 1. Setup (once)

```sh
# Apple Silicon Python 3.12 (python.org installer or brew)
python3.12 -m venv training/venv
training/venv/bin/pip install --upgrade pip
training/venv/bin/pip install torch numpy
```

Copy `tools/data/bootstrap-d6.jsonl` (1.2 GB, depth-6 teacher labels, 10M rows)
from the Linux machine, or clone the repo and copy just that file.

## 2. Get the compact cache (once)

Download the prebuilt cache from the GitHub release (69 MB download, 534 MB
unpacked) and extract it into `tools/data/`:

```sh
mkdir -p tools/data
curl -L -o /tmp/bootstrap-d6.cache.tar.gz \
  https://github.com/ChindanaiNaKub/makruk-engine/releases/download/data-bootstrap-d6/bootstrap-d6.cache.tar.gz
tar -xzf /tmp/bootstrap-d6.cache.tar.gz -C tools/data
```

To rebuild it from the 1.2 GB JSONL instead (same bytes):

```sh
training/venv/bin/python -m training.prepare_data \
  --data tools/data/bootstrap-d6.jsonl \
  --out  tools/data/bootstrap-d6.cache
```

## 3. Train

```sh
training/venv/bin/python -m training.train \
  --data tools/data/bootstrap-d6.cache \
  --epochs 32 --eval-weight 0.85 --sched cosine \
  --out out/m4-run1 --device mps
```

`--device auto` picks `mps`. Use `--bs 512` if memory is tight.
`--l1 256` is the only width the Rust runtime currently loads; other widths
train and export but cannot be played by the engine yet.

## 4. Export and gate on the Mac

```sh
training/venv/bin/python -m training.export --ckpt out/m4-run1/last.pt --out out/m4-run1
training/venv/bin/python -m training.eval_gate \
  --ckpt out/m4-run1/last.pt \
  --data tools/data/bootstrap-d6.cache \
  --manifest out/m4-run1/makruk-tiny-v1-*.json
```

## 5. Play the candidate on Linux

Copy the `.bin` and `.json` back. Arena gates need the Linux fairy binary:

```sh
# Gate A vs the current incumbent (classic eval)
MAKURUK_EVAL=net MAKURUK_WEIGHTS=out/m4-run1/makruk-tiny-v1-<hash>.bin \
  node scripts/match-arena.mjs --games 64 --movetime 100 --sprt

# Gate B vs fairy + official net at the current rung
FAIRY_EVAL=tools/fairy/makruk-a8c621e24a8c.nnue \
  node scripts/match-arena.mjs --games 32 --skill 5 --movetime 100
```

Select candidates by Gate A / ladder blocks, never by loss or probe score.
