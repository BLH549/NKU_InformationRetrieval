"""Data loading and preprocessing for MovieLens-100K toy demo.

Preprocessing pipeline:
1. Download MovieLens-100K (if not cached)
2. 5-core filtering
3. Split into T time-interval sub-graphs
4. Build user behavior sequences
5. Temporal train / val / test split
"""

import os
import zipfile
import urllib.request
from collections import defaultdict

import numpy as np
import scipy.sparse as sp
import torch

from config import Config

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
ML_URL = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"
ML_DIR = os.path.join(DATA_DIR, "ml-100k")
ML_FILE = os.path.join(DATA_DIR, "ml-100k.zip")


def _download_ml100k():
    """Download and extract MovieLens-100K if not present."""
    if os.path.exists(ML_DIR):
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(ML_FILE):
        print("Downloading MovieLens-100K...")
        urllib.request.urlretrieve(ML_URL, ML_FILE)
    print("Extracting MovieLens-100K...")
    with zipfile.ZipFile(ML_FILE, "r") as zf:
        zf.extractall(DATA_DIR)


def load_ml100k(cfg: Config):
    """Load raw ratings as list of (user, item, timestamp)."""
    _download_ml100k()
    ratings = []
    filepath = os.path.join(ML_DIR, "u.data")
    with open(filepath, "r") as f:
        for line in f:
            u, i, r, ts = line.strip().split("\t")
            ratings.append((int(u), int(i), int(ts)))
    return ratings


def _k_core_filter(ratings, min_user, min_item):
    """Iteratively remove users/items with fewer than k interactions."""
    while True:
        u_cnt = defaultdict(int)
        i_cnt = defaultdict(int)
        for u, i, _ in ratings:
            u_cnt[u] += 1
            i_cnt[i] += 1
        keep_users = {u for u, c in u_cnt.items() if c >= min_user}
        keep_items = {i for i, c in i_cnt.items() if c >= min_item}
        filtered = [(u, i, t) for u, i, t in ratings
                     if u in keep_users and i in keep_items]
        if len(filtered) == len(ratings):
            break
        ratings = filtered
    return ratings


def _reindex(ratings):
    """Map original user/item ids to contiguous [0, N) range."""
    users = sorted({r[0] for r in ratings})
    items = sorted({r[1] for r in ratings})
    u2idx = {u: idx for idx, u in enumerate(users)}
    i2idx = {i: idx for idx, i in enumerate(items)}
    reindexed = [(u2idx[u], i2idx[i], ts) for u, i, ts in ratings]
    return reindexed, len(users), len(items)


def _build_time_splits(ratings, num_users, num_items, T):
    """Split interactions into T equal-duration sub-graphs.

    Returns:
        sub_mats: list of T sparse matrices (user x item), binary
        time_boundaries: list of T+1 timestamps marking interval edges
    """
    timestamps = [ts for _, _, ts in ratings]
    t_min, t_max = min(timestamps), max(timestamps)
    # Create T equal-duration intervals
    boundaries = np.linspace(t_min, t_max + 1, T + 1)

    sub_mats = []
    for t in range(T):
        rows, cols = [], []
        for u, i, ts in ratings:
            if boundaries[t] <= ts < boundaries[t + 1]:
                rows.append(u)
                cols.append(i)
        mat = sp.coo_matrix(
            (np.ones(len(rows)), (rows, cols)),
            shape=(num_users, num_items)
        ).tocsr()
        sub_mats.append(mat)

    return sub_mats


def _build_sequences(ratings, num_users):
    """Build per-user interaction sequences sorted by time."""
    user_seqs = defaultdict(list)
    for u, i, ts in ratings:
        user_seqs[u].append((i, ts))
    sequences = []
    for u in range(num_users):
        items = sorted(user_seqs.get(u, []), key=lambda x: x[1])
        sequences.append([it for it, _ in items])
    return sequences


def _temporal_split(sequences, num_users):
    """Leave-one-out temporal split: last→test, second-last→val, rest→train."""
    train_seqs = [[] for _ in range(num_users)]
    val_seqs = {}
    test_seqs = {}

    for u, seq in enumerate(sequences):
        if len(seq) < 3:
            continue
        *tr, va, te = seq
        train_seqs[u] = tr
        val_seqs[u] = va
        test_seqs[u] = te

    return train_seqs, val_seqs, test_seqs


def _to_torch_sparse(csr_mat):
    """Convert scipy CSR to torch sparse COO tensor."""
    coo = csr_mat.tocoo()
    indices = torch.LongTensor(np.vstack([coo.row, coo.col]))
    values = torch.FloatTensor(coo.data)
    shape = torch.Size(coo.shape)
    return torch.sparse_coo_tensor(indices, values, shape).coalesce()


class DataHandler:
    """Processed data container for the SelfGNN toy demo."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        np.random.seed(cfg.seed)

        # ── 1. Load & clean ──
        raw = load_ml100k(cfg)
        raw = _k_core_filter(raw, cfg.min_user_inter, cfg.min_item_inter)
        raw, self.num_users, self.num_items = _reindex(raw)
        raw.sort(key=lambda x: x[2])  # sort globally by time

        print(f"Users: {self.num_users}, Items: {self.num_items}, "
              f"Interactions: {len(raw)}")

        # ── 2. Time-split sub-graphs ──
        self.sub_mats = _build_time_splits(
            raw, self.num_users, self.num_items, cfg.graph_num
        )
        for t, mat in enumerate(self.sub_mats):
            print(f"  Sub-graph {t}: {mat.nnz} edges")

        # ── 3. Build sequences ──
        sequences = _build_sequences(raw, self.num_users)
        self.train_seqs, self.val_seqs, self.test_seqs = _temporal_split(
            sequences, self.num_users
        )

        # Filter users with enough data
        self.valid_users = [u for u in range(self.num_users)
                            if len(self.train_seqs[u]) >= 2
                            and u in self.val_seqs
                            and u in self.test_seqs]
        self.num_valid_users = len(self.valid_users)
        print(f"Valid users (≥3 interactions): {self.num_valid_users}")

        # ── 4. Build full training matrix (for batching / evaluation) ──
        rows, cols = [], []
        for u in range(self.num_users):
            for i in self.train_seqs[u]:
                rows.append(u)
                cols.append(i)
        self.train_mat = sp.coo_matrix(
            (np.ones(len(rows)), (rows, cols)),
            shape=(self.num_users, self.num_items)
        ).tocsr()

        # ── 5. Convert sub-graphs to torch sparse ──
        self.sub_adj = [_to_torch_sparse(mat) for mat in self.sub_mats]
        # Build normalized adjacency for LightGCN propagation
        self.sub_norm_adj = [self._norm_adj(mat) for mat in self.sub_mats]

        print("Data ready.")

    def _norm_adj(self, csr_mat):
        """Symmetric normalization: D^{-1/2} A D^{-1/2} for LightGCN."""
        rowsum = np.array(csr_mat.sum(1)).flatten() + 1e-8
        colsum = np.array(csr_mat.sum(0)).flatten() + 1e-8
        d_inv_sqrt_row = np.power(rowsum, -0.5)
        d_inv_sqrt_col = np.power(colsum, -0.5)

        # Apply normalization to non-zero entries
        coo = csr_mat.tocoo()
        data = coo.data * d_inv_sqrt_row[coo.row] * d_inv_sqrt_col[coo.col]
        norm_mat = sp.coo_matrix((data, (coo.row, coo.col)), shape=coo.shape)
        return _to_torch_sparse(norm_mat).coalesce()

    def get_sub_adj(self):
        """Return list of normalized sparse adjacency matrices (one per time slice)."""
        return self.sub_norm_adj

    def get_train_data(self):
        return self.train_seqs, self.train_mat

    def get_valid_users(self):
        return self.valid_users

    def get_val_dict(self):
        return self.val_seqs

    def get_test_dict(self):
        return self.test_seqs
