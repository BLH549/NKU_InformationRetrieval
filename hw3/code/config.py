"""Configuration for SelfGNN toy demo."""


class Config:
    # ── Data ──
    dataset = "ml-100k"               # MovieLens-100K
    min_user_inter = 5                # 5-core filtering
    min_item_inter = 5
    graph_num = 3                     # number of time-split short-term graphs
    max_seq_len = 50                  # max length of user behavior sequence

    # ── Model ──
    emb_dim = 64                      # embedding / latent dimension
    gnn_layers = 2                    # LightGCN propagation layers
    att_heads = 4                     # multi-head attention heads
    att_layers = 2                    # self-attention layers on sequences
    ssl_dim = 32                      # hidden dim for personalized weight MLP
    dropout = 0.3                     # dropout rate

    # ── Training ──
    lr = 1e-3
    weight_decay = 1e-5
    epochs = 50
    batch_size = 1024
    ssl_reg = 0.01                    # SSL loss weight
    topk = [10, 20]                   # evaluate HR@K, NDCG@K
    test_batch_size = 256
    device = "cuda"                   # or "cpu"

    # ── Reproducibility ──
    seed = 42
