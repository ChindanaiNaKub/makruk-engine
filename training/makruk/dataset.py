"""JSONL corpus or compact binary cache -> batched tensors, with whole-game
80/10/10 split (spec §3). Never splits inside a game: bucket = crc32(game_id)
% 10; bucket 0 = val, bucket 1 = test, buckets 2..9 = train.

Two on-disk forms:
  * JSONL (the original datagen output) — parsed on every load.
  * cache directory written by `python -m training.prepare_data` — raw typed
    arrays per split, memory-light to build and fast to load. Use this on a
    16 GB Mac; `load_data` auto-detects a directory.
"""

import json
import os
import zlib

import numpy as np
import torch

from .features import encode_row, N_CHANNELS, N_FEATURES

FLUSH_EVERY = 200_000  # rows per chunk (keeps python-list memory bounded)
MAX_PIECES = 32
CACHE_VERSION = 1

SPLITS = {
    "train": frozenset(range(2, 10)),
    "val": frozenset({0}),
    "test": frozenset({1}),
}

# name -> (dtype, width) ; width 1 means one scalar per row
_CACHE_ARRAYS = {
    "indices": ("<u2", 1),
    "offsets": ("<i4", 1),
    "channels": ("<f2", N_CHANNELS),
    "eval": ("<f2", 1),
    "eval_mask": ("u1", 1),
    "wdl": ("i1", 1),
    "w": ("<f2", 1),
}


def bucket_of(game: str) -> int:
    return zlib.crc32(game.encode()) % 10


def split_of(game: str) -> str:
    b = bucket_of(game)
    for name, buckets in SPLITS.items():
        if b in buckets:
            return name
    raise ValueError(f"bucket {b} has no split")


def load_rows(path: str, buckets: set[int]):
    idx_list, offs, chans, evals, masks, wdls, ws = [], [], [], [], [], [], []
    idx_chunks, chan_chunks, eval_chunks, mask_chunks, wdl_chunks, w_chunks = [], [], [], [], [], []
    offset = 0
    seen = 0

    def flush():
        if wdls:
            idx_chunks.append(np.array(idx_list, dtype=np.int32))
            chan_chunks.append(np.array(chans, dtype=np.float32))
            eval_chunks.append(np.array(evals, dtype=np.float32))
            mask_chunks.append(np.array(masks, dtype=np.float32))
            wdl_chunks.append(np.array(wdls, dtype=np.int64))
            w_chunks.append(np.array(ws, dtype=np.float32))
            idx_list.clear()
            chans.clear()
            evals.clear()
            masks.clear()
            wdls.clear()
            ws.clear()

    with open(path) as f:
        for line in f:
            row = json.loads(line)
            if bucket_of(row["game"]) not in buckets:
                continue
            idxs, ch, ev, wdl, _game = encode_row(row)
            if not idxs:
                continue
            idx_list.extend(idxs)
            offs.append(offset)
            offset += len(idxs)
            chans.append(ch)
            if ev is None:
                evals.append(0.0)
                masks.append(0.0)
            else:
                evals.append(ev)
                masks.append(1.0)
            wdls.append(wdl)
            ws.append(float(row.get("w", 1.0)))
            seen += 1
            if seen % FLUSH_EVERY == 0:
                flush()
    flush()
    offs.append(offset)

    return {
        "indices": torch.from_numpy(np.concatenate(idx_chunks)),
        "offsets": torch.tensor(offs, dtype=torch.long),
        "channels": torch.from_numpy(np.concatenate(chan_chunks)),
        "eval": torch.from_numpy(np.concatenate(eval_chunks)),
        "eval_mask": torch.from_numpy(np.concatenate(mask_chunks)),
        "wdl": torch.from_numpy(np.concatenate(wdl_chunks)),
        "w": torch.from_numpy(np.concatenate(w_chunks)),
        "n": len(offs) - 1,
    }


def prepare_cache(jsonl_path: str, out_dir: str):
    """Stream JSONL -> raw typed arrays per split. Low memory, resumable by rerun."""
    os.makedirs(out_dir, exist_ok=True)
    files = {}
    counts = {name: {"rows": 0, "indices": 0} for name in SPLITS}
    for name in SPLITS:
        for arr in _CACHE_ARRAYS:
            files[(name, arr)] = open(os.path.join(out_dir, f"{name}_{arr}.bin"), "wb")

    buf = {name: {arr: [] for arr in _CACHE_ARRAYS} for name in SPLITS}
    pending = {name: 0 for name in SPLITS}

    def flush(name):
        if pending[name] == 0:
            return
        for arr, (dtype, width) in _CACHE_ARRAYS.items():
            vals = buf[name][arr]
            np.asarray(vals, dtype=dtype).tofile(files[(name, arr)])
            vals.clear()
        pending[name] = 0

    with open(jsonl_path) as f:
        for line in f:
            row = json.loads(line)
            idxs, ch, ev, wdl, game = encode_row(row)
            if not idxs:
                continue
            name = split_of(game)
            b = buf[name]
            b["indices"].extend(idxs)
            b["offsets"].append(counts[name]["indices"])
            b["channels"].extend(ch)
            if ev is None:
                b["eval"].append(0.0)
                b["eval_mask"].append(0)
            else:
                b["eval"].append(ev)
                b["eval_mask"].append(1)
            b["wdl"].append(wdl)
            b["w"].append(float(row.get("w", 1.0)))
            counts[name]["rows"] += 1
            counts[name]["indices"] += len(idxs)
            pending[name] += 1
            if pending[name] >= FLUSH_EVERY:
                flush(name)
    for name in SPLITS:
        flush(name)
        for arr in _CACHE_ARRAYS:
            files[(name, arr)].close()

    meta = {
        "version": CACHE_VERSION,
        "features": N_FEATURES,
        "channels": N_CHANNELS,
        "splits": {
            name: {"rows": counts[name]["rows"], "indices": counts[name]["indices"]}
            for name in SPLITS
        },
    }
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    return meta


def load_cache(cache_dir: str, buckets: set[int]):
    with open(os.path.join(cache_dir, "meta.json")) as f:
        meta = json.load(f)
    if meta.get("version") != CACHE_VERSION:
        raise ValueError(f"cache version {meta.get('version')} != {CACHE_VERSION}; rebuild it")
    wanted = frozenset(buckets)
    name = next((n for n, b in SPLITS.items() if b == wanted), None)
    if name is None:
        raise ValueError(f"cache supports the standard splits only, got buckets {sorted(buckets)}")
    rows = meta["splits"][name]["rows"]
    n_idx = meta["splits"][name]["indices"]
    out = {}
    for arr, (dtype, width) in _CACHE_ARRAYS.items():
        path = os.path.join(cache_dir, f"{name}_{arr}.bin")
        n = n_idx if arr == "indices" else rows
        flat = np.memmap(path, dtype=dtype, mode="r", shape=(n * width,))
        if arr == "offsets":
            # offsets are per-row starts; append the end sentinel
            starts = torch.from_numpy(np.array(flat, dtype=np.int64))
            offsets = torch.empty(rows + 1, dtype=torch.long)
            offsets[:-1] = starts
            offsets[-1] = n_idx
            out[arr] = offsets
        elif width == 1:
            out[arr] = torch.from_numpy(np.array(flat))
        else:
            out[arr] = torch.from_numpy(np.array(flat).reshape(rows, width))
    out["n"] = rows
    return out


def load_data(path: str, buckets: set[int]):
    """Load a JSONL corpus or a prepared cache directory."""
    if os.path.isdir(path):
        return load_cache(path, buckets)
    return load_rows(path, buckets)


def take_rows(data: dict, keep: torch.Tensor):
    """Row-subset view of a ragged corpus (replay subsampling)."""
    sel = keep.to(torch.long)
    start = data["offsets"][sel]
    end = data["offsets"][sel + 1]
    lens = end - start
    total = int(lens.sum())
    cum = torch.cumsum(lens, 0) - lens
    src = torch.repeat_interleave(start, lens) + (torch.arange(total) - torch.repeat_interleave(cum, lens))
    return {
        "indices": data["indices"][src],
        "offsets": torch.cat([torch.zeros(1, dtype=torch.long), torch.cumsum(lens, 0)]),
        "channels": data["channels"][sel],
        "eval": data["eval"][sel],
        "eval_mask": data["eval_mask"][sel],
        "wdl": data["wdl"][sel],
        "w": data["w"][sel],
        "n": len(sel),
    }


def batch_tensors(data: dict, perm: torch.Tensor, i: int, bs: int, device):
    """Build a padded [B, 32] feature-index tensor (pad id = N_FEATURES) plus targets."""
    sel = perm[i : i + bs]
    n = int(sel.numel())
    start = data["offsets"][sel]
    end = data["offsets"][sel + 1]
    lens = (end - start).to(torch.long)
    total = int(lens.sum())
    row_ids = torch.repeat_interleave(torch.arange(n), lens)
    cum = torch.cumsum(lens, 0) - lens
    col = torch.arange(total) - torch.repeat_interleave(cum, lens)
    src = torch.repeat_interleave(start.to(torch.long), lens) + col
    padded = torch.full((n, MAX_PIECES), N_FEATURES, dtype=torch.long)
    if total:
        padded[row_ids, col] = data["indices"][src].to(torch.long)
    return {
        "indices": padded.to(device),
        "channels": data["channels"][sel].float().to(device),
        "eval": data["eval"][sel].float().to(device),
        "eval_mask": data["eval_mask"][sel].float().to(device),
        "wdl": data["wdl"][sel].long().to(device),
        "w": data["w"][sel].float().to(device),
    }


def iter_batches(data: dict, bs: int, shuffle: bool, device):
    n = data["n"]
    perm = torch.randperm(n) if shuffle else torch.arange(n)
    for i in range(0, n, bs):
        yield batch_tensors(data, perm, i, bs, device)
