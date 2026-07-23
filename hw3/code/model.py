"""Simplified SelfGNN model for toy demo.

Core components:
- Per-time-slot embeddings with LightGCN message passing
- GRU temporal fusion across time slots
- Multi-head self-attention over item sequences
- Personalized self-supervised denoising loss
"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from config import Config


class SelfGNNToy(nn.Module):
    def __init__(self, num_users: int, num_items: int, cfg: Config):
        super().__init__()
        T = cfg.graph_num
        D = cfg.emb_dim

        # ── Per-time-slot embedding tables ──
        self.u_embeds = nn.ParameterList([
            nn.Parameter(torch.randn(num_users, D) * 0.1) for _ in range(T)
        ])
        self.i_embeds = nn.ParameterList([
            nn.Parameter(torch.randn(num_items, D) * 0.1) for _ in range(T)
        ])

        # ── Temporal fusion: GRU over time slots ──
        self.user_gru = nn.GRU(D, D, batch_first=True)
        self.item_gru = nn.GRU(D, D, batch_first=True)

        # ── Sequence encoder: multi-head self-attention ──
        self.pos_embed = nn.Parameter(torch.randn(cfg.max_seq_len, D) * 0.02)
        self.self_attn = nn.MultiheadAttention(
            D, cfg.att_heads, dropout=cfg.dropout, batch_first=True
        )

        # ── Personalized SSL weight MLP ──
        # Input: [long ⊙ short | long | short] → 3*D
        self.ssl_mlp = nn.Sequential(
            nn.Linear(D * 3, cfg.ssl_dim),
            nn.LeakyReLU(0.5),
            nn.Dropout(cfg.dropout),
            nn.Linear(cfg.ssl_dim, 1),
            nn.Sigmoid(),
        )

        self.T = T
        self.D = D
        self.num_users = num_users
        self.num_items = num_items
        self.gnn_layers = cfg.gnn_layers
        self.max_seq_len = cfg.max_seq_len

    def compute_representations(self, sub_adj):
        """Compute per-time-slot and long-term user/item representations.

        Bipartite LightGCN: users and items alternate message passing.
        E_u^{(k+1)} = A_norm @ E_i^{(k)},  E_i^{(k+1)} = A_norm^T @ E_u^{(k)}
        Final = sum of all layer outputs (with residual connections).

        Args:
            sub_adj: list of T normalized sparse adj matrices (user × item)
        Returns:
            u_per_t, i_per_t: lists of T tensors (N, D)
            u_long, i_long: long-term fused tensors (N, D)
        """
        u_per_t, i_per_t = [], []

        for t in range(self.T):
            u_cur = self.u_embeds[t]   # (U, D)
            i_cur = self.i_embeds[t]   # (I, D)

            u_layers = [u_cur]
            i_layers = [i_cur]

            for _ in range(self.gnn_layers):
                # User update: aggregate from neighboring items
                u_new = sub_adj[t] @ i_cur
                # Item update: aggregate from neighboring users
                i_new = sub_adj[t].t() @ u_cur

                u_cur = u_new + u_layers[-1]   # residual connection
                i_cur = i_new + i_layers[-1]

                u_layers.append(u_cur)
                i_layers.append(i_cur)

            u_per_t.append(torch.stack(u_layers).sum(0))
            i_per_t.append(torch.stack(i_layers).sum(0))

        # ── GRU temporal fusion ──
        u_stack = torch.stack(u_per_t, dim=1)   # (U, T, D)
        i_stack = torch.stack(i_per_t, dim=1)   # (I, T, D)
        u_temporal, _ = self.user_gru(u_stack)
        i_temporal, _ = self.item_gru(i_stack)
        u_long = u_temporal[:, -1, :]            # last-step output
        i_long = i_temporal[:, -1, :]

        return u_per_t, i_per_t, u_long, i_long

    def encode_sequence(self, i_long, batch_seqs, seq_mask):
        """Encode user behavior sequences with self-attention.

        Args:
            i_long: (num_items, D) item long-term embeddings
            batch_seqs: (B, S) padded item id sequences
            seq_mask: (B, S) binary mask, 1=valid token
        Returns:
            seq_user: (B, D) sequence-aggregated user representation
        """
        B, S = batch_seqs.shape
        S = min(S, self.max_seq_len)
        batch_seqs = batch_seqs[:, :S]
        seq_mask = seq_mask[:, :S]

        seq_emb = i_long[batch_seqs]                       # (B, S, D)
        seq_emb = seq_emb + self.pos_embed[:S].unsqueeze(0)  # add position

        # key_padding_mask: True = ignore this position
        attn_mask = (seq_mask == 0)
        attn_out, _ = self.self_attn(
            seq_emb, seq_emb, seq_emb, key_padding_mask=attn_mask
        )
        # Mean pooling over sequence dimension
        lengths = seq_mask.sum(dim=1, keepdim=True).clamp(min=1)
        seq_user = attn_out.sum(dim=1) / lengths
        return seq_user

    def predict(self, u_long, i_long, seq_user, batch_users, batch_items):
        """Compute prediction scores for (user, item) pairs.

        Score = <u_long, i> + <seq_user, i>
        """
        u = u_long[batch_users]       # (B, D)
        i = i_long[batch_items]       # (B, D)
        main_score = (u * i).sum(-1)

        if seq_user is not None:
            main_score = main_score + (seq_user * i).sum(-1)

        return main_score

    def compute_ssl_loss(self, u_per_t, i_per_t, u_long, i_long,
                         batch_users, batch_pos, batch_neg):
        """Personalized self-supervised denoising loss.

        For each time slot t, compares short-term and long-term score rankings.
        If short-term and long-term disagree on pos > neg, a penalty is applied,
        weighted by a learned per-user, per-slot reliability score.

        L_ssl = Σ max(0, 1 - w(u,t) · d_long · d_short)

        where d_long  = S_long(pos) - S_long(neg)
              d_short = S_short_t(pos) - S_short_t(neg)
              w(u,t)  = sigmoid(MLP([u_long⊙u_short | u_long | u_short]))
        """
        # Stop gradient on long-term view (teacher signal)
        u_long_detach = u_long.detach()
        i_long_detach = i_long.detach()

        ssl_loss = 0.0
        for t in range(self.T):
            u_short = u_per_t[t]         # (U, D)
            i_short = i_per_t[t]         # (I, D)

            # Short-term scores
            u_s = u_short[batch_users]
            i_pos_s = i_short[batch_pos]
            i_neg_s = i_short[batch_neg]
            s_pos = (u_s * i_pos_s).sum(-1)
            s_neg = (u_s * i_neg_s).sum(-1)
            d_short = s_pos - s_neg      # (B,)

            # Long-term scores (teacher, detached)
            u_l = u_long_detach[batch_users]
            i_pos_l = i_long_detach[batch_pos]
            i_neg_l = i_long_detach[batch_neg]
            l_pos = (u_l * i_pos_l).sum(-1)
            l_neg = (u_l * i_neg_l).sum(-1)
            d_long = l_pos - l_neg       # (B,)

            # Personalized weight w(u, t)
            meta = torch.cat([
                u_long_detach[batch_users] * u_short[batch_users],
                u_long_detach[batch_users],
                u_short[batch_users],
            ], dim=-1)                    # (B, 3D)
            weight = self.ssl_mlp(meta).squeeze(-1)  # (B,)

            # SSL margin loss: penalize when d_long and d_short disagree
            ssl_loss += F.relu(1.0 - weight * d_long * d_short).mean()

        return ssl_loss / self.T

    def forward(self, sub_adj, batch_users, batch_pos, batch_neg,
                batch_seqs, seq_mask, compute_ssl=True):
        """Full forward pass.

        Args:
            sub_adj: list of T sparse normalized adjacency matrices
            batch_users: (B,) user ids
            batch_pos: (B,) positive item ids
            batch_neg: (B,) negative item ids
            batch_seqs: (B, S) padded item sequences
            seq_mask: (B, S) sequence mask

        Returns:
            pred_pos: (B,) positive item scores
            pred_neg: (B,) negative item scores
            ssl_loss: scalar SSL loss (0 if compute_ssl=False)
        """
        u_per_t, i_per_t, u_long, i_long = self.compute_representations(sub_adj)

        seq_user = self.encode_sequence(i_long, batch_seqs, seq_mask)

        pred_pos = self.predict(u_long, i_long, seq_user, batch_users, batch_pos)
        pred_neg = self.predict(u_long, i_long, seq_user, batch_users, batch_neg)

        if compute_ssl:
            ssl_loss = self.compute_ssl_loss(
                u_per_t, i_per_t, u_long, i_long,
                batch_users, batch_pos, batch_neg
            )
        else:
            ssl_loss = torch.tensor(0.0, device=pred_pos.device)

        return pred_pos, pred_neg, ssl_loss
