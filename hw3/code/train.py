"""Training, evaluation, and visualization for SelfGNN toy demo."""

import math
import random
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn.functional as F
from sklearn.manifold import TSNE
from tqdm import tqdm

from config import Config
from data_loader import DataHandler
from model import SelfGNNToy


# ═══════════════════════════════════════════════════════════════════
#  Utility: set seeds
# ═══════════════════════════════════════════════════════════════════

def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# ═══════════════════════════════════════════════════════════════════
#  Evaluation metrics: HR@K, NDCG@K
# ═══════════════════════════════════════════════════════════════════

@torch.no_grad()
def evaluate(model, sub_adj, data, target_dict, valid_users, cfg: Config):
    """Compute HR@K and NDCG@K.

    For each valid user, rank the ground-truth item against 99 random
    negative items (standard sampled-metric protocol for efficiency).

    Args:
        target_dict: dict {user_id: target_item_id}, e.g. data.val_seqs or data.test_seqs
    """
    model.eval()

    u_per_t, i_per_t, u_long, i_long = model.compute_representations(sub_adj)

    hits = {k: 0 for k in cfg.topk}
    ndcgs = {k: 0 for k in cfg.topk}
    total = 0

    for u in valid_users:
        if u not in target_dict:
            continue
        target_item = target_dict[u]

        # Sample 99 random negatives + the positive
        negs = []
        while len(negs) < 99:
            ni = np.random.randint(0, model.num_items)
            # Ensure negative is not in user's training set
            train_items = set(data.train_seqs[u]) if u < len(data.train_seqs) else set()
            if ni != target_item and ni not in train_items:
                negs.append(ni)

        items = [target_item] + negs  # positive first

        # Build dummy sequence
        seq = data.train_seqs[u][-cfg.max_seq_len:] if u < len(data.train_seqs) else []
        seq_padded = np.zeros(cfg.max_seq_len, dtype=np.int64)
        mask = np.zeros(cfg.max_seq_len, dtype=np.float32)
        if seq:
            seq_padded[-len(seq):] = seq
            mask[-len(seq):] = 1.0

        seq_t = torch.LongTensor(seq_padded).unsqueeze(0).to(cfg.device)
        mask_t = torch.FloatTensor(mask).unsqueeze(0).to(cfg.device)
        users_t = torch.LongTensor([u] * len(items)).to(cfg.device)
        items_t = torch.LongTensor(items).to(cfg.device)

        seq_user = model.encode_sequence(i_long, seq_t, mask_t)
        scores = model.predict(u_long, i_long, seq_user, users_t, items_t)

        # Rank by score (descending)
        rank = (scores > scores[0]).sum().item() + 1  # rank of positive (1-indexed)

        for k in cfg.topk:
            if rank <= k:
                hits[k] += 1
                ndcgs[k] += 1.0 / math.log2(rank + 1)

        total += 1

    return {f"HR@{k}": hits[k] / total for k in cfg.topk}, \
           {f"NDCG@{k}": ndcgs[k] / total for k in cfg.topk}


# ═══════════════════════════════════════════════════════════════════
#  Training
# ═══════════════════════════════════════════════════════════════════

def sample_batch(data, cfg: Config):
    """Sample a batch of (user, pos_item, neg_item, sequence, mask)."""
    valid_users = data.valid_users
    users = np.random.choice(valid_users, cfg.batch_size, replace=True)

    pos_items, neg_items = [], []
    seqs = np.zeros((cfg.batch_size, cfg.max_seq_len), dtype=np.int64)
    masks = np.zeros((cfg.batch_size, cfg.max_seq_len), dtype=np.float32)

    for idx, u in enumerate(users):
        train_seq = data.train_seqs[u]

        # Positive: sample from training items
        pos = np.random.choice(train_seq)
        pos_items.append(pos)

        # Negative: random item not in user's training set
        train_set = set(train_seq)
        while True:
            neg = np.random.randint(0, data.num_items)
            if neg not in train_set:
                break
        neg_items.append(neg)

        # Sequence (exclude last item to prevent label leakage)
        hist = train_seq[:-1] if len(train_seq) > 1 else train_seq
        hist = hist[-cfg.max_seq_len:]
        if hist:
            seqs[idx, -len(hist):] = hist
            masks[idx, -len(hist):] = 1

    return (torch.LongTensor(users), torch.LongTensor(pos_items),
            torch.LongTensor(neg_items), torch.LongTensor(seqs),
            torch.FloatTensor(masks))


def train(cfg: Config):
    set_seed(cfg.seed)
    device = torch.device(cfg.device if torch.cuda.is_available() else "cpu")
    cfg.device = device
    print(f"Using device: {device}")

    # ── Load data ──
    data = DataHandler(cfg)
    sub_adj = [adj.to(device) for adj in data.get_sub_adj()]

    # ── Build model ──
    model = SelfGNNToy(data.num_users, data.num_items, cfg).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr,
                                 weight_decay=cfg.weight_decay)

    print(f"Model params: {sum(p.numel() for p in model.parameters()):,}")

    # ── Training loop ──
    history = defaultdict(list)
    best_hr10 = 0.0

    pbar = tqdm(range(1, cfg.epochs + 1), desc="Training")
    for epoch in pbar:
        model.train()

        # Sample and train one batch
        users, pos, neg, seqs, masks = sample_batch(data, cfg)
        users, pos, neg = users.to(device), pos.to(device), neg.to(device)
        seqs, masks = seqs.to(device), masks.to(device)

        pred_pos, pred_neg, ssl_loss = model(
            sub_adj, users, pos, neg, seqs, masks, compute_ssl=True
        )

        # BPR loss
        bpr_loss = -F.logsigmoid(pred_pos - pred_neg).mean()
        total_loss = bpr_loss + cfg.ssl_reg * ssl_loss

        optimizer.zero_grad()
        total_loss.backward()
        optimizer.step()

        history["bpr_loss"].append(bpr_loss.item())
        history["ssl_loss"].append(ssl_loss.item())
        history["total_loss"].append(total_loss.item())

        # ── Evaluation every 5 epochs (on validation set) ──
        if epoch % 5 == 0 or epoch == 1 or epoch == cfg.epochs:
            hr, ndcg = evaluate(model, sub_adj, data, data.val_seqs,
                                data.valid_users, cfg)
            for k in cfg.topk:
                history[f"HR@{k}"].append(hr[f"HR@{k}"])
                history[f"NDCG@{k}"].append(ndcg[f"NDCG@{k}"])
            history["eval_epoch"].append(epoch)

            if hr["HR@10"] > best_hr10:
                best_hr10 = hr["HR@10"]

            pbar.set_postfix({
                "Loss": f"{bpr_loss.item():.3f}",
                "HR@10": f"{hr['HR@10']:.4f}",
                "NDCG@10": f"{ndcg['NDCG@10']:.4f}",
            })

    print(f"\nBest HR@10: {best_hr10:.4f}")

    # ── Final test evaluation ──
    print("\n── Final Test Results ──")
    hr, ndcg = evaluate(model, sub_adj, data, data.test_seqs,
                        data.valid_users, cfg)
    for k in cfg.topk:
        print(f"  HR@{k}: {hr[f'HR@{k}']:.4f}  NDCG@{k}: {ndcg[f'NDCG@{k}']:.4f}")

    return model, data, sub_adj, history


# ═══════════════════════════════════════════════════════════════════
#  Visualization
# ═══════════════════════════════════════════════════════════════════

def plot_results(history, cfg: Config, save_dir: str):
    """Generate training curves and embedding visualization."""
    os.makedirs(save_dir, exist_ok=True)

    # ── Figure 1: Loss curves ──
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))

    ax = axes[0]
    ax.plot(history["bpr_loss"], alpha=0.5, color="tab:blue", label="BPR (per step)")
    # Smooth with moving average
    if len(history["bpr_loss"]) > 20:
        ma = np.convolve(history["bpr_loss"], np.ones(10)/10, mode="valid")
        ax.plot(range(9, len(history["bpr_loss"])), ma, color="tab:blue", label="BPR (MA 10)")
    ax.plot(history["ssl_loss"], alpha=0.5, color="tab:orange", label="SSL")
    ax.set_xlabel("Step")
    ax.set_ylabel("Loss")
    ax.set_title("Training Loss (per step)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    ax = axes[1]
    ax.plot(history["total_loss"], alpha=0.5, color="tab:red")
    if len(history["total_loss"]) > 20:
        ma = np.convolve(history["total_loss"], np.ones(10)/10, mode="valid")
        ax.plot(range(9, len(history["total_loss"])), ma, color="tab:red", label="Total (MA 10)")
    ax.set_xlabel("Step")
    ax.set_ylabel("Loss")
    ax.set_title("Total Loss = BPR + λ·SSL")
    ax.legend()
    ax.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "loss.png"), dpi=150)
    plt.close(fig)

    # ── Figure 2: Metrics curves ──
    if "eval_epoch" in history:
        fig, axes = plt.subplots(1, 2, figsize=(12, 4))
        evals = history["eval_epoch"]

        ax = axes[0]
        for k in cfg.topk:
            ax.plot(evals, history[f"HR@{k}"], marker="o", label=f"HR@{k}")
        ax.set_xlabel("Epoch")
        ax.set_ylabel("Hit Rate")
        ax.set_title("Hit Rate over Training")
        ax.legend()
        ax.grid(True, alpha=0.3)

        ax = axes[1]
        for k in cfg.topk:
            ax.plot(evals, history[f"NDCG@{k}"], marker="s", label=f"NDCG@{k}")
        ax.set_xlabel("Epoch")
        ax.set_ylabel("NDCG")
        ax.set_title("NDCG over Training")
        ax.legend()
        ax.grid(True, alpha=0.3)

        fig.tight_layout()
        fig.savefig(os.path.join(save_dir, "metrics.png"), dpi=150)
        plt.close(fig)

    print(f"Plots saved to {save_dir}")



# ═══════════════════════════════════════════════════════════════════
#  Example recommendation display
# ═══════════════════════════════════════════════════════════════════

@torch.no_grad()
def show_examples(model, sub_adj, data, cfg: Config, num_examples=5):
    """Print recommendation examples for a few users."""
    model.eval()

    u_per_t, i_per_t, u_long, i_long = model.compute_representations(sub_adj)

    # Load movie titles for interpretability
    import os as _os
    titles = {}
    title_path = _os.path.join(_os.path.dirname(__file__),
                               "data", "ml-100k", "u.item")
    if _os.path.exists(title_path):
        with open(title_path, "r", encoding="latin-1") as f:
            for line in f:
                parts = line.strip().split("|")
                titles[int(parts[0])] = parts[1]

    print("\n" + "=" * 70)
    print("Example Recommendations")
    print("=" * 70)

    users_shown = 0
    for u in data.valid_users:
        if users_shown >= num_examples:
            break

        train_seq = data.train_seqs[u]
        if len(train_seq) < 5:
            continue

        target = data.test_seqs.get(u)
        if target is None:
            continue

        # Build sequence
        seq = train_seq[-cfg.max_seq_len:]
        seq_padded = np.zeros(cfg.max_seq_len, dtype=np.int64)
        mask = np.zeros(cfg.max_seq_len, dtype=np.float32)
        seq_padded[-len(seq):] = seq
        mask[-len(seq):] = 1

        seq_t = torch.LongTensor(seq_padded).unsqueeze(0).to(cfg.device)
        mask_t = torch.FloatTensor(mask).unsqueeze(0).to(cfg.device)
        users_t = torch.LongTensor([u]).to(cfg.device)

        seq_user = model.encode_sequence(i_long, seq_t, mask_t)

        # Score all items
        all_items = torch.arange(model.num_items, device=cfg.device)
        all_scores = model.predict(
            u_long, i_long,
            seq_user.expand(model.num_items, -1),
            users_t.expand(model.num_items),
            all_items
        )

        # Filter out training items
        train_set = set(train_seq)
        for ti in train_set:
            all_scores[ti] = -1e9

        top_scores, top_items = torch.topk(all_scores, 5)

        print(f"\n--- User #{u} ---")
        print(f"History ({len(train_seq)} items): "
              f"{[titles.get(i+1, f'Item{i+1}') for i in train_seq[-5:]]}")
        if target in titles:
            print(f"Ground truth: {titles[target]}")
        else:
            print(f"Ground truth: Item {target}")
        print("Top-5 recommendations:")
        for rank, (item, score) in enumerate(zip(top_items, top_scores), 1):
            name = titles.get(item.item() + 1, f"Item{item.item()+1}")
            print(f"  {rank}. {name}  (score: {score.item():.3f})")

        # Check if target is in top-k
        if target in top_items:
            rank = (top_items == target).nonzero(as_tuple=True)[0].item() + 1
            print(f"  >>> Ground truth ranked #{rank}")

        users_shown += 1


if __name__ == "__main__":
    import os

    cfg = Config()
    save_dir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(save_dir, exist_ok=True)

    model, data, sub_adj, history = train(cfg)

    plot_results(history, cfg, save_dir)
    show_examples(model, sub_adj, data, cfg)
