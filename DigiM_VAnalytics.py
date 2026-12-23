import os
import ast
import re
import logging
import pandas as pd
import numpy as np
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import rcParams

# Scatter legends carry Japanese query previews, so prefer a CJK-capable
# family over DejaVu Sans (which renders every Japanese glyph as tofu).
# Only families actually installed are kept, otherwise matplotlib logs a
# findfont warning for each miss on every figure.
def _pick_cjk_font_families():
    _wanted = ["IPAexGothic", "Noto Sans CJK JP", "Hiragino Sans",
               "Yu Gothic", "Meiryo", "TakaoPGothic"]
    try:
        from matplotlib import font_manager as _fm
        _have = {f.name for f in _fm.fontManager.ttflist}
    except Exception:
        _have = set()
    return [f for f in _wanted if f in _have] + ["DejaVu Sans"]


rcParams["font.family"] = _pick_cjk_font_families()
rcParams["axes.unicode_minus"] = False
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.cluster import KMeans, DBSCAN, AgglomerativeClustering
import chromadb
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import DigiM_Agent as dma
import DigiM_Context as dmc
import DigiM_Execute as dme
import DigiM_Util as dmu
import DigiM_MstStore as dmms

logger = logging.getLogger(__name__)

# Load folder paths and other settings from setting.yaml
system_setting_dict = dmu.read_yaml_file("setting.yaml")
mst_folder_path = system_setting_dict["MST_FOLDER"]
rag_folder_db_path = system_setting_dict["RAG_FOLDER_DB"]

# Simple agent execution
def genLLMAgentSimple(service_info, user_info, session_id, session_name, agent_file, model_type="LLM", sub_seq=1, query="", import_contents=[], situation={}, overwrite_items={}, add_knowledge=[], prompt_temp_cd="No Template", execution={}, seq_limit="", sub_seq_limit=""):
    # Get model_name after applying overwrite
    agent = dma.DigiM_Agent(agent_file)
    dma.apply_overwrite(agent, overwrite_items)
    model_name = agent.agent["ENGINE"][model_type]["MODEL"]

    # Execution settings
    execution = {}
    execution["CONTENTS_SAVE"] = False
    execution["MEMORY_SAVE"] = False
    execution["STREAM_MODE"] = True
    execution["SAVE_DIGEST"] = False

    # Run the LLM
    response = ""
    for response_service_info, response_user_info, response_chunk, export_contents, knowledge_ref in dme.DigiMatsuExecute(service_info, user_info, session_id, session_name, agent_file, model_type, sub_seq, query, import_contents, situation=situation, overwrite_items=overwrite_items, add_knowledge=add_knowledge, prompt_temp_cd=prompt_temp_cd, execution=execution, seq_limit=seq_limit, sub_seq_limit=sub_seq_limit):
        if response_chunk and not str(response_chunk).startswith("[STATUS]"):
            response += response_chunk

    return response_service_info, response_user_info, response, model_name, export_contents, knowledge_ref

# META_SEARCH stamps the applied multiplier into QUERY_MODE as
# "(META_SEARCH:0.5)"; NORMAL rows carry no multiplier.
_META_MODE_RE = re.compile(r"META_SEARCH\s*:\s*([0-9.]+)")


def _meta_bonus(query_mode):
    """Multiplier a chunk received from META_SEARCH, or None when the chunk
    was not matched by any condition."""
    m = _META_MODE_RE.search(str(query_mode or ""))
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


# Build the knowledge-utility chart
def create_similarity_plot_file(file_title, analytics_file_path, rag_name, group):
    fig, ax = plt.subplots(figsize=(24, 8))
    bar_height = 0.4  # Adjust bar height to separate the bars
    y_positions = range(len(group))

    ax.barh([y - bar_height / 2 for y in y_positions], group['similarity_Q'], height=bar_height, color=group["q_colors"], label='similarity_Q')
    ax.barh([y + bar_height / 2 for y in y_positions], group['similarity_A'], height=bar_height, color='orange', label='similarity_A')

    ax.set_xlabel('Similarity Distance', fontsize=12)
    ax.set_ylabel('Title', fontsize=12)
    ax.set_title(f'{rag_name} - Similarity_Q vs Similarity_A (Sorted by Similarity_Q Desc)', fontsize=14)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(group['title'], fontsize=8)
    ax.legend()

    # Stamp the META_SEARCH multiplier at the right edge, one per row. The
    # y-axis transform keeps x in axes fraction (so the column stays put
    # whatever the data range) while y stays in data coordinates. Colored by
    # direction: distance shrinks when the multiplier is < 1 (boost) and
    # grows when it is > 1 (penalty).
    _bonuses = [_meta_bonus(m) for m in group["QUERY_MODE"]] if "QUERY_MODE" in group else []
    if any(b is not None for b in _bonuses):
        for _y, _b in zip(y_positions, _bonuses):
            if _b is None:
                continue
            ax.text(1.005, _y, f"({_b:g})",
                    transform=ax.get_yaxis_transform(),
                    va="center", ha="left", fontsize=11, fontweight="bold",
                    color=("seagreen" if _b < 1 else "crimson" if _b > 1 else "gray"))
        ax.text(1.005, 1.01, "META", transform=ax.transAxes,
                va="bottom", ha="left", fontsize=10, color="dimgray")

    similarity_plot_file = f"{file_title}_KUtilPlot_{rag_name}.png"    
    filename = str(Path(analytics_file_path) / similarity_plot_file)
    plt.savefig(filename, bbox_inches="tight")
    plt.close(fig)

    return similarity_plot_file

# Compute PCA/TSNE and generate plot files
# Color per QUERY_SEQ (query type):
#   "0" = raw input                       -> deepskyblue
#   "1" = input + chat history            -> blue
#   "2"+ = RAG-Query-Gen variations       -> purple family (one shade per generator)
# Tuples are (NORMAL=dark color, others (e.g., period-filtered)=light color).
# Keys are strings; normalize with str() so QUERY_SEQ as int/str both work.
QUERY_SEQ_COLOR_MAP = {
    "0": ("deepskyblue", "lightskyblue"),
    "1": ("blue", "cornflowerblue"),
    "2": ("purple", "plum"),
    "default": ("gray", "lightgray"),
}
_GEN_PURPLES = [
    ("purple", "plum"),
    ("darkviolet", "violet"),
    ("mediumorchid", "thistle"),
    ("indigo", "mediumpurple"),
]


def _seq_color_pair(seq):
    """(NORMAL, non-NORMAL) colors for a QUERY_SEQ. 0/1 are the raw and
    history-augmented user queries; 2+ are generated query variations, all
    purple with the hue rotating per generator."""
    _s = str(seq)
    if _s in ("0", "1"):
        return QUERY_SEQ_COLOR_MAP[_s]
    try:
        _i = int(float(_s))
    except (TypeError, ValueError):
        return QUERY_SEQ_COLOR_MAP["default"]
    if _i < 2:
        return QUERY_SEQ_COLOR_MAP["default"]
    return _GEN_PURPLES[(_i - 2) % len(_GEN_PURPLES)]


def _plot_query_markers(ax, q_xy, query_points):
    """Overlay the queries' own positions on a scatter and return legend
    handles. Each query is drawn as a numbered star in the QUERY_SEQ color
    (0 = raw input, 1 = +history, 2+ = generated variations in purple), so
    the marker colors line up with how the retrieved chunks are colored."""
    handles = []
    for _i, _qp in enumerate(query_points):
        if _i >= len(q_xy):
            break
        _seq = _qp.get("seq", _i)
        _color = _seq_color_pair(_seq)[0]
        _x, _y = float(q_xy[_i][0]), float(q_xy[_i][1])
        ax.scatter([_x], [_y], marker="*", s=520, c=_color,
                   edgecolors="black", linewidths=1.2, zorder=6)
        # Number sits inside the star so the point is identifiable even
        # when the legend is scrolled out of view in a narrow layout.
        ax.annotate(str(_seq), (_x, _y), color="white", fontsize=9,
                    fontweight="bold", ha="center", va="center", zorder=7)
        _preview = (_qp.get("preview") or "").strip()[:20]
        _kind = _qp.get("kind", "")
        _label = f"[{_seq}] {_kind}: {_preview}" if _kind else f"[{_seq}] {_preview}"
        handles.append(plt.Line2D([0], [0], marker="*", color="w", label=_label,
                                   markersize=14, markerfacecolor=_color,
                                   markeredgecolor="black"))
    return handles


def plot_rag_scatter(file_title, analytics_file_path, rag_name, rag_data_list, mode={"method":"PCA", "params":{}}, category_map={}, query_points=None):
    scatter_plot_file_category = ""
    scatter_plot_file_ref = ""
    scatter_plot_file_csv = ""

    df = pd.DataFrame(rag_data_list)
    vectors = np.array(df["vector_data_value_text"].tolist(), dtype=np.float32)

    method = mode["method"]
    params = mode["params"]
    xcol, ycol = "X1", "X2"

    # Query vectors projected into the same 2D space as the chunks. PCA can
    # `transform()` unseen points directly; t-SNE has no out-of-sample
    # transform, so the queries are fitted together with the chunks and
    # split back out afterwards.
    query_points = [q for q in (query_points or []) if q.get("vec") is not None]
    q_vectors = (np.array([q["vec"] for q in query_points], dtype=np.float32)
                 if query_points else None)
    if q_vectors is not None and (q_vectors.ndim != 2 or q_vectors.shape[1] != vectors.shape[1]):
        q_vectors, query_points = None, []
    q_xy = []

    # Explained-variance string for the title
    pca_info_text = ""

    if method == "PCA":
        model = PCA(n_components=2)
        emb = model.fit_transform(vectors)
        if q_vectors is not None:
            q_xy = model.transform(q_vectors)

        # PC1/PC2 explained variance and cumulative
        pc1_ratio = model.explained_variance_ratio_[0]
        pc2_ratio = model.explained_variance_ratio_[1]
        cumulative_ratio = pc1_ratio + pc2_ratio

        pca_info_text = (
            f"\nPC1: {pc1_ratio:.2%}, "
            f"PC2: {pc2_ratio:.2%}, "
            f"PC1+PC2 Coverage: {cumulative_ratio:.2%}"
        )

    elif method == "t-SNE":
        _fit_input = vectors if q_vectors is None else np.vstack([vectors, q_vectors])
        n = len(_fit_input)
        perplexity = min(params["perplexity"], max(2, n - 1))
        random_state = 0

        model = TSNE(
            n_components=2,
            perplexity=perplexity,
            init="pca",
            learning_rate="auto",
            random_state=random_state,
        )
        _emb_all = model.fit_transform(_fit_input)
        emb = _emb_all[:len(vectors)]
        if q_vectors is not None:
            q_xy = _emb_all[len(vectors):]
    else:
        raise ValueError(f"Unknown method: {method} (use 'PCA' or 't-SNE')")

    df[xcol] = emb[:, 0]
    df[ycol] = emb[:, 1]

    # Legend goes outside the axes (right side) so it never covers the plot;
    # the figure widens when a query legend is present to keep the plotting
    # area the same size.
    _has_q = bool(len(q_xy)) and bool(query_points)
    _figsize = (13.5, 8) if _has_q else (10, 8)

    # --- Reference scatter ---
    scatter_plot_file_ref = f"{file_title}_ScatterRefPlot({method})_{rag_name}.png"
    scatter_plot_filename_ref = str(Path(analytics_file_path) / scatter_plot_file_ref)

    fig_ref, ax_ref = plt.subplots(figsize=_figsize)
    ax_ref.scatter(df[xcol], df[ycol], c=df["ref_color"], alpha=0.7)
    ax_ref.set_title(f"{method} Analysis(Ref): {rag_name}{pca_info_text}")
    ax_ref.grid(True)
    if _has_q:
        _q_handles = _plot_query_markers(ax_ref, q_xy, query_points)
        ax_ref.legend(handles=_q_handles, loc="upper left", bbox_to_anchor=(1.01, 1),
                      title=f"Queries ({len(_q_handles)})", fontsize=8, title_fontsize=9,
                      borderaxespad=0.0)
    fig_ref.savefig(scatter_plot_filename_ref, dpi=150, bbox_inches="tight")
    plt.close(fig_ref)

    # Category scatter
    if "category_color" in df.columns:
        scatter_plot_file_category = f"{file_title}_ScatterCategoryPlot({method})_{rag_name}.png"
        scatter_plot_filename_category = str(Path(analytics_file_path) / scatter_plot_file_category)

        fig_cat, ax_cat = plt.subplots(figsize=_figsize)
        ax_cat.scatter(df[xcol], df[ycol], c=df["category_color"], alpha=0.7)
        ax_cat.set_title(f"{method} Analysis(Category): {rag_name}{pca_info_text}")
        ax_cat.grid(True)

        category_handles = []
        if category_map:
            category_handles = [
                plt.Line2D([0], [0], marker="o", color="w", label=key, markersize=10, markerfacecolor=color)
                for key, color in category_map.items()
            ]
            category_handles.append(
                plt.Line2D([0], [0], marker="o", color="w", label="Other", markersize=10, markerfacecolor="gray")
            )
        if _has_q:
            category_handles += _plot_query_markers(ax_cat, q_xy, query_points)
        if category_handles:
            ax_cat.legend(handles=category_handles, loc="upper left", bbox_to_anchor=(1.01, 1),
                          title="Category / Queries", fontsize=8, title_fontsize=9,
                          borderaxespad=0.0)

        fig_cat.savefig(scatter_plot_filename_category, dpi=150, bbox_inches="tight")
        plt.close(fig_cat)

    # Data plotted on the scatter (saved as CSV)
    if "category_color" in df.columns:
        display_items = ["id", "title", "create_date", xcol, ycol, "category_color", "category_sum", "category", "db", "value_text"]
    else:
        display_items = ["id", "title", "create_date", xcol, ycol, "value_text"]

    existing_items = [c for c in display_items if c in df.columns]
    df_csv = df.loc[df["ref_color"] != "gray", existing_items].sort_values(by=[xcol, ycol], ascending=[True, True])

    scatter_plot_file_csv = f"{file_title}_ScatterData({method})_{rag_name}.csv"
    scatter_plot_filename_csv = str(Path(analytics_file_path) / scatter_plot_file_csv)
    df_csv.to_csv(scatter_plot_filename_csv, index=True, encoding="utf-8-sig")

    return scatter_plot_file_category, scatter_plot_file_ref, scatter_plot_file_csv

# Knowledge Explorer: vector dimensionality reduction (returns scatter coordinates)
def reduce_dimensions(df, vector_col="vector_data_value_text", method="PCA", params={}):
    """Reduce the DataFrame's vector column to 2D, add X1/X2 columns, and return. Also returns an info string."""
    vectors_raw = df[vector_col].tolist()
    # Parse strings into lists
    vectors = []
    for v in vectors_raw:
        if isinstance(v, str):
            vectors.append(ast.literal_eval(v))
        elif isinstance(v, list):
            vectors.append(v)
        else:
            vectors.append(v)
    vectors = np.array(vectors, dtype=np.float32)

    info_text = ""
    if method == "PCA":
        model = PCA(n_components=2)
        emb = model.fit_transform(vectors)
        pc1 = model.explained_variance_ratio_[0]
        pc2 = model.explained_variance_ratio_[1]
        info_text = f"PC1: {pc1:.2%}, PC2: {pc2:.2%}, Coverage: {pc1+pc2:.2%}"
    elif method == "t-SNE":
        n = len(df)
        perplexity = min(params.get("perplexity", 30), max(2, n - 1))
        model = TSNE(n_components=2, perplexity=perplexity, init="pca", learning_rate="auto", random_state=0)
        emb = model.fit_transform(vectors)
        info_text = f"t-SNE (perplexity={perplexity})"
    else:
        raise ValueError(f"Unknown method: {method}")

    df_result = df.copy()
    df_result["X1"] = emb[:, 0]
    df_result["X2"] = emb[:, 1]
    return df_result, info_text

# Knowledge Explorer: DBSCAN eps auto-estimation (k-distance method)
def estimate_dbscan_eps(df, k=5):
    """Estimate optimal eps from the k-th nearest-neighbor distance on X1/X2 coordinates."""
    from sklearn.neighbors import NearestNeighbors
    coords = df[["X1", "X2"]].values
    k = min(k, len(coords) - 1)
    nn = NearestNeighbors(n_neighbors=k)
    nn.fit(coords)
    distances, _ = nn.kneighbors(coords)
    k_distances = np.sort(distances[:, -1])
    # The point with the maximum second derivative ("acceleration") = where distance suddenly rises
    if len(k_distances) < 3:
        return float(np.median(k_distances))
    diffs = np.diff(k_distances)
    diffs2 = np.diff(diffs)
    if len(diffs2) == 0:
        return float(np.median(k_distances))
    elbow_idx = np.argmax(diffs2) + 2
    eps = float(k_distances[min(elbow_idx, len(k_distances) - 1)])
    # Enforce a floor (too close to zero makes everything noise)
    eps = max(eps, float(np.percentile(k_distances, 10)))
    return round(eps, 2)

# Knowledge Explorer: run clustering
def apply_clustering(df, method="K-Means", params={}):
    """Cluster on the X1/X2 coordinates and append a Cluster column. Also returns an info string."""
    coords = df[["X1", "X2"]].values
    info = ""

    if method == "K-Means":
        n_clusters = params.get("n_clusters", 5)
        model = KMeans(n_clusters=n_clusters, random_state=0, n_init=10)
        labels = model.fit_predict(coords)
        info = f"K-Means (k={n_clusters})"
    elif method == "DBSCAN":
        eps = params.get("eps")
        min_samples = params.get("min_samples", 5)
        if eps is None or eps <= 0:
            eps = estimate_dbscan_eps(df, k=min_samples)
        model = DBSCAN(eps=eps, min_samples=min_samples)
        labels = model.fit_predict(coords)
        n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
        n_noise = (labels == -1).sum()
        info = f"DBSCAN (eps={eps}, min_samples={min_samples}) -> {n_clusters} clusters, {n_noise} noise"
    elif method == "Hierarchical":
        n_clusters = params.get("n_clusters", 5)
        model = AgglomerativeClustering(n_clusters=n_clusters)
        labels = model.fit_predict(coords)
        info = f"Hierarchical (k={n_clusters})"
    else:
        raise ValueError(f"Unknown method: {method}")

    df_result = df.copy()
    df_result["Cluster"] = labels
    return df_result, info

# Build a per-cluster summary (context for LLM explanation)
def build_cluster_summary(df, text_col="value_text", max_samples=5):
    """Summarize sample data per cluster as text."""
    summary_lines = []
    for cluster_id in sorted(df["Cluster"].unique()):
        cluster_df = df[df["Cluster"] == cluster_id]
        label = f"Cluster {cluster_id}" if cluster_id >= 0 else "Noise (unclassified)"
        summary_lines.append(f"\n[{label}] ({len(cluster_df)} items)")
        if "category" in cluster_df.columns:
            cat_dist = cluster_df["category"].value_counts().head(5).to_dict()
            summary_lines.append("  Category distribution: " + ", ".join(f"{k}:{v}" for k, v in cat_dist.items()))
        # Sample text
        _col = text_col if text_col in cluster_df.columns else "title" if "title" in cluster_df.columns else None
        if _col:
            samples = cluster_df[_col].dropna().head(max_samples).tolist()
            for s in samples:
                summary_lines.append(f"  - {str(s)[:120]}")
    return "\n".join(summary_lines)

# Knowledge Explorer: sensitivity analysis (cosine distance of every chunk vs. input + period bonus)
def sensitivity_analysis(df, query_text, vector_col="vector_data_value_text", top_n=20,
                         date_from=None, date_to=None, date_bonus=0.0):
    """Embed the input text -> compute cosine distance against every chunk -> apply period bonus -> rank by score."""
    query_vec = dmu.embed_text(query_text.replace("\n", ""))

    distances = []
    for _, row in df.iterrows():
        vec = row[vector_col]
        if isinstance(vec, str):
            vec = ast.literal_eval(vec)
        dist = dmu.calculate_cosine_distance(query_vec, vec)
        distances.append(dist)

    df_result = df.copy()
    df_result["cos_distance"] = distances

    # Apply the period bonus
    df_result["bonus_applied"] = False
    if date_from and date_to and date_bonus > 0 and "create_date" in df_result.columns:
        _dates = pd.to_datetime(df_result["create_date"], errors="coerce")
        _in_range = (_dates >= pd.Timestamp(date_from)) & (_dates <= pd.Timestamp(date_to) + pd.Timedelta(days=1))
        df_result.loc[_in_range, "bonus_applied"] = True

    # Score: bonus targets get cos_distance * bonus (lower is better)
    df_result["score"] = df_result.apply(
        lambda r: r["cos_distance"] * date_bonus if r["bonus_applied"] else r["cos_distance"], axis=1)
    df_result = df_result.sort_values("score", ascending=True)

    # Columns for display (vectors excluded)
    _exclude = [c for c in df_result.columns if "vector_data" in c]
    df_display = df_result.drop(columns=_exclude, errors="ignore")

    # Per-cluster mean score (when a Cluster column exists)
    cluster_stats = None
    if "Cluster" in df_result.columns:
        cluster_stats = df_result.groupby("Cluster")["score"].agg(["mean", "min", "count"]).reset_index()
        cluster_stats.columns = ["Cluster", "avg_score", "min_score", "count"]
        cluster_stats = cluster_stats.sort_values("avg_score", ascending=True)

    return df_display.head(top_n), cluster_stats

# Knowledge Explorer: time-series analysis (per-period keywords + category trend)
def temporal_analysis(df, period="month", top_n_keywords=10, text_col="value_text", category_col="category"):
    """Aggregate by create_date period and return TF-IDF keywords + the structure of the specified column."""
    if "create_date" not in df.columns or text_col not in df.columns:
        return None, None, ""

    df_work = df.copy()
    df_work["_date"] = pd.to_datetime(df_work["create_date"], errors="coerce")
    df_work = df_work.dropna(subset=["_date"])
    if df_work.empty:
        return None, None, ""

    # Build period labels
    if period == "year":
        df_work["_period"] = df_work["_date"].dt.strftime("%Y")
    elif period == "quarter":
        df_work["_period"] = df_work["_date"].dt.to_period("Q").astype(str)
    else:
        df_work["_period"] = df_work["_date"].dt.strftime("%Y-%m")
    periods = sorted(df_work["_period"].unique())

    # Category (specified column) trend
    category_pivot = None
    if category_col and category_col in df_work.columns:
        cat_cross = df_work.groupby(["_period", category_col]).size().reset_index(name="count")
        category_pivot = cat_cross.pivot_table(index="_period", columns=category_col, values="count", fill_value=0)
        category_pivot = category_pivot.reindex(periods)

    # Per-period TF-IDF keyword extraction
    period_texts = df_work.groupby("_period")[text_col].apply(lambda x: " ".join(x.dropna().astype(str))).to_dict()
    all_texts = list(period_texts.values())
    if not all_texts or all(t.strip() == "" for t in all_texts):
        return category_pivot, None, ""

    # Extract nouns only and drop common terms via stop words
    _stop_words = [
        # Formal nouns and pronouns
        "こと", "もの", "ため", "それ", "これ", "あれ", "ここ", "そこ", "どこ",
        "よう", "ところ", "とき", "なか", "うち", "ほう", "わけ", "はず", "つもり",
        "ほか", "まま", "あと", "とおり", "せい", "おかげ", "くせ",
        # Overly common nouns
        "人", "自分", "相手", "方", "さん", "たち", "みんな", "皆",
        "今", "前", "後", "上", "下", "中", "内", "外", "間", "先", "次", "最初", "最後",
        "場合", "必要", "可能", "重要", "大切", "意味", "問題", "結果", "状況", "状態",
        "全体", "部分", "一部", "一つ", "一方", "両方", "以上", "以下", "程度",
        "感じ", "形", "点", "面", "側", "度", "回", "件", "個", "本", "種", "数",
        "目", "手", "力", "気", "声", "話", "言葉", "名前", "時間", "日", "月", "年",
        "的", "性", "化", "用", "系", "式", "型", "版", "別", "向け",
        # Nominalizations of actions/states
        "対応", "実行", "実現", "実施", "実装", "利用", "活用", "使用", "導入", "設定",
        "確認", "理解", "認識", "判断", "検討", "議論", "説明", "表現", "表示", "提供",
        "作成", "生成", "構築", "開発", "設計", "管理", "運用", "処理", "変更", "更新",
        "追加", "削除", "取得", "選択", "指定", "定義", "評価", "分析", "比較", "改善",
        "影響", "関係", "関連", "連携", "統合", "機能", "役割", "目的", "効果", "価値",
        "情報", "データ", "内容", "対象", "範囲", "条件", "基準", "観点", "視点", "傾向",
        # Suffix-like words
        "こちら", "そちら", "あちら", "どちら",
    ]
    vectorizer = dmu.fit_tfidf(all_texts, stop_words=_stop_words, grammer=('名詞',))
    keyword_rows = []
    for p in periods:
        text = period_texts.get(p, "")
        if not text.strip():
            keyword_rows.append({"period": p, "count": 0, "keywords": ""})
            continue
        count = len(df_work[df_work["_period"] == p])
        _, tfidf_topN, tfidf_str = dmu.get_tfidf_list(text, vectorizer, top_n_keywords)
        keywords = ", ".join([w for w, s in tfidf_topN])
        keyword_rows.append({"period": p, "count": count, "keywords": keywords})
    keyword_df = pd.DataFrame(keyword_rows)

    # Summary for LLM explanation
    summary_lines = [f"Period: {periods[0]} - {periods[-1]} ({len(periods)} periods, {len(df_work)} rows)"]
    for row in keyword_rows:
        if row["keywords"]:
            summary_lines.append(f"  {row['period']} ({row['count']} rows): {row['keywords']}")
    summary_text = "\n".join(summary_lines)

    return category_pivot, keyword_df, summary_text

# Knowledge reference and utilization analysis
def _sample_variance(x):
    # One reference (an AgentSearch speaker, a query generator's block) has no
    # spread, and the NaN np.var gives for it cannot be stored in the
    # PostgreSQL history (JSONB rejects NaN).
    return float(np.var(x, ddof=1)) if len(x) > 1 else None


def _json_safe(obj):
    """NaN / inf -> None, so the result can be saved in the turn's history."""
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def analytics_knowledge(agent_file, ref_timestamp, title, reference, analytics_file_path,
                         ak_mode="Default", dim_mode={"method":"PCA", "params":{}},
                         persona=None, exec_info=None, query_points=None):
#    end_date_str = datetime.strptime(ref_timestamp, "%Y-%m-%d %H:%M:%S.%f").strftime("%Y-%m-%d")
    end_date_str = dmu.parse_date(ref_timestamp).strftime("%Y-%m-%d")
    df = pd.DataFrame(reference)

    # Normalize
    if ak_mode == "Norm(All)":
        max_val_Q = df["similarity_Q"].max()
        max_val_A = df["similarity_A"].max()
        df["similarity_Q"] = df["similarity_Q"]/max_val_Q
        df["similarity_A"] = df["similarity_A"]/max_val_A
    elif ak_mode == "Norm(Group)":
        df["similarity_Q"] = df["similarity_Q"] / df.groupby("rag")["similarity_Q"].transform("max")
        df["similarity_A"] = df["similarity_A"] / df.groupby("rag")["similarity_A"].transform("max")

    df['knowledge_utility'] = round(df['similarity_Q'] - df['similarity_A'], 3)
    file_title = dmu.sanitize_filename(title[:30])

    # Get the agent's KNOWLEDGE -> BOOK declaration order. When a persona was
    # the actor for this turn, load DigiM_Agent with that persona so the
    # resulting `self.define_code` reflects the persona's overrides — the
    # scatter-plot background will then be scoped to the persona-accessible
    # subset of each DB collection (matching what the persona could actually
    # have retrieved at chat time).
    # NB: both KNOWLEDGE and BOOK entries identify themselves with `RAG_NAME`
    # (NOT `NAME`). Using `NAME` here previously produced empty strings for
    # every KNOWLEDGE entry, which collapsed the intended ordering so BOOK
    # came out first and KNOWLEDGE fell into the unordered tail.
    agent = dma.DigiM_Agent(agent_file, persona=persona)
    rag_order = [k.get("RAG_NAME", "") for k in agent.knowledge] + [b.get("RAG_NAME", "") for b in agent.book]
    rag_order = [name for name in rag_order if name]

    # Compute similarity_Q statistics
    similarity_Q_stats = df.groupby('rag')['similarity_Q'].agg([
        ('min', 'min'),
        ('mean', 'mean'),
        ('median', 'median'),
        ('max', 'max'),
        ('variance', _sample_variance)
    ]).reset_index()

    # Compute similarity_A statistics
    similarity_A_stats = df.groupby('rag')['similarity_A'].agg([
        ('min', 'min'),
        ('mean', 'mean'),
        ('median', 'median'),
        ('max', 'max'),
        ('variance', _sample_variance)
    ]).reset_index()

    # Compute knowledge-utility statistics
    knowledge_utility_stats = df.groupby('rag')['knowledge_utility'].agg([
        ('min', 'min'),
        ('mean', 'mean'),
        ('median', 'median'),
        ('max', 'max'),
        ('variance', _sample_variance)
    ]).reset_index()

    # Compute per-RAG knowledge-utility (Q min - A min)
    knowledge_utility_stats_dict = dict(zip(similarity_Q_stats['rag'], knowledge_utility_stats['max']))

    # Convert to a dict for output (ordered by the agent's KNOWLEDGE declaration)
    def _order_dict_by_rag(d):
        """Reorder the dict according to rag_order."""
        ordered = {}
        for rn in rag_order:
            # When keys are rag names directly (similarity_rank, utility, etc.)
            if rn in d:
                ordered[rn] = d[rn]
            else:
                # When keys are int indices and the value has a rag field (stats-style)
                for k, v in d.items():
                    if isinstance(v, dict) and v.get('rag') == rn and k not in ordered.values():
                        ordered[k] = v
                        break
        for k, v in d.items():
            if k not in ordered:
                ordered[k] = v
        return ordered

    similarity_Q_stats_dict = _order_dict_by_rag(similarity_Q_stats.to_dict(orient='index'))
    similarity_A_stats_dict = _order_dict_by_rag(similarity_A_stats.to_dict(orient='index'))
    similarity_utility_dict = _order_dict_by_rag(knowledge_utility_stats_dict)
    # KUtilRanking is Vector-only. Graph refs carry hardcoded
    # similarity_Q=0/similarity_A=0 (the concept doesn't map onto graph
    # traversal — Graph coverage is scored separately via graph_recall_scores),
    # so keeping them in the ranking produces meaningless zero rows that
    # dominate the "lowest similarity_Q" head of the sort. Drop them here.
    _df_rank = df[df["DB"] != "Graph"] if "DB" in df.columns else df
    similarity_rank_raw = (_df_rank.sort_values(['rag', 'similarity_Q'], ascending=[True, True]).groupby('rag')[['DB', 'ID', 'title', 'similarity_Q', 'similarity_A','knowledge_utility', 'QUERY_SEQ', 'QUERY_MODE']].apply(lambda x: x.to_dict(orient='records')).to_dict())
    similarity_rank = _order_dict_by_rag(similarity_rank_raw)

    # Create the folder if missing
    if not os.path.exists(analytics_file_path):
        os.makedirs(analytics_file_path, exist_ok=True)

    # Save text file
    similarity_Q_stats_file = f"{file_title}_KUtilStats(Q).txt"
    similarity_A_stats_file = f"{file_title}_KUtilStats(A).txt"
    similarity_utility_file = f"{file_title}_KUtilStats(A-Q).txt"
    similarity_rank_file = f"{file_title}_KUtilRanking.txt"

    with open(Path(analytics_file_path) / similarity_Q_stats_file, "w", encoding="utf-8") as file:
        file.write(str(similarity_Q_stats_dict))
    with open(Path(analytics_file_path) / similarity_A_stats_file, "w", encoding="utf-8") as file:
        file.write(str(similarity_A_stats_dict))
    with open(Path(analytics_file_path) / similarity_utility_file, "w", encoding="utf-8") as file:
        file.write(str(similarity_utility_dict))
    with open(Path(analytics_file_path) / similarity_rank_file, "w", encoding="utf-8") as file:
        file.write(str(similarity_rank))

    # Sort data by similarity_Q in descending order within each rag
    sorted_plot_data = df.sort_values(by=['rag', 'similarity_Q'], ascending=[True, False])

    # Configure the font
    rcParams['font.family'] = 'Noto Sans CJK JP'

    # List of files to save
    scatter_plot_category_files = []
    scatter_plot_ref_files = []
    scatter_plot_csv_files = []
    similarity_plot_files = []

    category_map_json = dmms.load("category_map")
    category_map = {}
    if "CategoryColor" in category_map_json:
        category_map = category_map_json["CategoryColor"]

    # Process each Knowledge RAG dataset (output in the agent's KNOWLEDGE -> BOOK declaration order)
    db_client = dmc.get_chroma_client()
    knowledge_map = {k.get("RAG_NAME"): k for k in agent.knowledge}
    cat_category = category_map_json.get("Category", {})
    cat_color = category_map_json.get("CategoryColor", {})

    grouped = dict(list(sorted_plot_data.groupby('rag')))
    ordered_groups = [(name, grouped[name]) for name in rag_order if name in grouped]
    ordered_groups += [(name, grp) for name, grp in grouped.items() if name not in rag_order]

    # Pre-fetch required collection data in parallel.
    # Per-(rag_name, data_idx) cache so each DATA block honors its own FILTER:
    # when a persona was the actor, `where_limitation` is built from the
    # persona's `define_code` + the FILTER block, so the all-chunks fetch is
    # scoped to the persona-accessible subset (instead of the full collection).
    _exec_info_for_filter = exec_info or {
        "SERVICE_INFO": {"SERVICE_ID": ""},
        "USER_INFO":    {"USER_ID":    ""},
    }
    _data_caches = {}
    _fetch_specs = []
    for rag_name, group in ordered_groups:
        knowledge = knowledge_map.get(rag_name)
        if not knowledge:
            continue
        for _ri, rd in enumerate(knowledge["DATA"]):
            if rd.get("DATA_TYPE") != "DB":
                continue
            try:
                _where_list = dmc._build_where_limitation(
                    rd, _exec_info_for_filter, agent.define_code)
                _where = _where_list[0] if _where_list else None
            except Exception:
                _where = None
            _fetch_specs.append((rag_name, _ri, rd["DATA_NAME"], _where))

    def _fetch_one(spec):
        rag_name, _ri, col_name, where = spec
        try:
            col = db_client.get_collection(col_name)
            _kw = {"include": ["metadatas", "embeddings"]}
            if where:
                _kw["where"] = where
            return (rag_name, _ri), col.get(**_kw)
        except Exception:
            logger.warning(f"[SKIP] ChromaDB collection not found / filter failed: {col_name}")
            return (rag_name, _ri), None

    with ThreadPoolExecutor(max_workers=min(4, len(_fetch_specs) or 1)) as executor:
        for key, col_data in executor.map(_fetch_one, _fetch_specs):
            _data_caches[key] = col_data

    for rag_name, group in ordered_groups:
        group["q_colors"] = [
            _seq_color_pair(seq)[0 if str(mode) == "NORMAL" else 1]
            for seq, mode in zip(group["QUERY_SEQ"], group["QUERY_MODE"])
        ]

        knowledge = knowledge_map.get(rag_name)
        if knowledge:
            id_color_map = dict(zip(group["ID"], group["q_colors"]))

            rag_data_list = []
            for _ri, rag_data in enumerate(knowledge["DATA"]):
                if rag_data["DATA_TYPE"] != "DB":
                    continue
                rag_data_db = _data_caches.get((rag_name, _ri))
                if not rag_data_db:
                    continue

                ids = rag_data_db["ids"]
                metas = rag_data_db["metadatas"]
                embeddings = rag_data_db["embeddings"]

                for i in range(len(ids)):
                    meta = metas[i]
                    if meta.get("create_date", "")[:10] > end_date_str[:10]:
                        continue
                    v = {"id": ids[i]}
                    v |= meta
                    vec_str = v.get("vector_data_value_text", "")
                    v["vector_data_value_text"] = ast.literal_eval(vec_str) if isinstance(vec_str, str) else vec_str
                    v["vector_data_key_text"] = embeddings[i] if isinstance(embeddings[i], list) else embeddings[i].tolist()
                    v["ref_color"] = id_color_map.get(ids[i], "gray")
                    if "category" in v and cat_category:
                        v["category_sum"] = cat_category.get(v["category"], "Other")
                        v["category_color"] = cat_color.get(v["category_sum"], "gray")
                    rag_data_list.append(v)

            if rag_data_list:
                scatter_plot_category_file, scatter_plot_ref_file, scatter_plot_csv_file = plot_rag_scatter(file_title, analytics_file_path, rag_name, rag_data_list, dim_mode, category_map, query_points)
                if scatter_plot_category_file:
                    scatter_plot_category_files.append(scatter_plot_category_file)
                if scatter_plot_ref_file:
                    scatter_plot_ref_files.append(scatter_plot_ref_file)
                if scatter_plot_csv_file:
                    scatter_plot_csv_files.append(scatter_plot_csv_file)

        similarity_plot_files.append(create_similarity_plot_file(file_title, analytics_file_path, rag_name, group))

    result = {
        "similarity_Q_stats": similarity_Q_stats_dict,
        "similarity_A_stats": similarity_A_stats_dict,
        "similarity_utility": similarity_utility_dict,
        "similarity_rank": similarity_rank,
        "files": {
            "similarity_Q_stats_file": similarity_Q_stats_file,
            "similarity_A_stats_file": similarity_A_stats_file,
            "similarity_utility_file": similarity_utility_file,
            "similarity_rank_file": similarity_rank_file
            },
        "image_files": {
            "scatter_plot_file_category": scatter_plot_category_files,
            "scatter_plot_file_ref": scatter_plot_ref_files,
            "scatter_plot_file_csv": scatter_plot_csv_files,
            "similarity_plot_file": similarity_plot_files
            }
    }

    return _json_safe(result)


# ===== Knowledge Explorer reconstruction helpers =====

# Stop words for the Trend tab (same as temporal_analysis; for noun TF-IDF extraction)
TEMPORAL_STOP_WORDS = [
    "こと", "もの", "ため", "それ", "これ", "あれ", "ここ", "そこ", "どこ",
    "よう", "ところ", "とき", "なか", "うち", "ほう", "わけ", "はず", "つもり",
    "ほか", "まま", "あと", "とおり", "せい", "おかげ", "くせ",
    "人", "自分", "相手", "方", "さん", "たち", "みんな", "皆",
    "今", "前", "後", "上", "下", "中", "内", "外", "間", "先", "次", "最初", "最後",
    "場合", "必要", "可能", "重要", "大切", "意味", "問題", "結果", "状況", "状態",
    "全体", "部分", "一部", "一つ", "一方", "両方", "以上", "以下", "程度",
    "感じ", "形", "点", "面", "側", "度", "回", "件", "個", "本", "種", "数",
    "目", "手", "力", "気", "声", "話", "言葉", "名前", "時間", "日", "月", "年",
    "的", "性", "化", "用", "系", "式", "型", "版", "別", "向け",
    "対応", "実行", "実現", "実施", "実装", "利用", "活用", "使用", "導入", "設定",
    "確認", "理解", "認識", "判断", "検討", "議論", "説明", "表現", "表示", "提供",
    "作成", "生成", "構築", "開発", "設計", "管理", "運用", "処理", "変更", "更新",
    "追加", "削除", "取得", "選択", "指定", "定義", "評価", "分析", "比較", "改善",
    "影響", "関係", "関連", "連携", "統合", "機能", "役割", "目的", "効果", "価値",
    "情報", "データ", "内容", "対象", "範囲", "条件", "基準", "観点", "視点", "傾向",
    "こちら", "そちら", "あちら", "どちら",
]

# Japanese font (for word cloud). None means alphanumeric only
IPA_FONT_PATH = "/usr/share/fonts/opentype/ipaexfont-gothic/ipaexg.ttf"


# Knowledge Explorer (Overall): cluster Total + per Category column value
def cluster_by_category(df, category_col=None, method="K-Means", params={}, min_rows=3):
    """Run apply_clustering for Total and each value of the Category column.
    Returns: {"_total": (df_clustered, info, summary),
             "<category value>": (df_clustered, info, summary), ...}
    Skips values with too little data."""
    results = {}
    try:
        _dft, _it = apply_clustering(df, method=method, params=params)
        results["_total"] = (_dft, _it, build_cluster_summary(_dft))
    except Exception as e:
        results["_total"] = (None, f"error: {e}", "")

    if category_col and category_col in df.columns:
        _need = min_rows
        if method != "DBSCAN":
            _need = max(min_rows, int(params.get("n_clusters", 2)))
        for val in sorted(df[category_col].dropna().unique()):
            sub = df[df[category_col] == val]
            if len(sub) < _need:
                continue
            try:
                _dfc, _ic = apply_clustering(sub, method=method, params=params)
                results[str(val)] = (_dfc, _ic, build_cluster_summary(_dfc))
            except Exception as e:
                results[str(val)] = (None, f"error: {e}", "")
    return results


# Knowledge Explorer (Trend): keyword frequencies by Category column value x Period (for word cloud)
def temporal_keywords_by_category(df, category_col=None, period="month",
                                  top_n=30, text_col="value_text"):
    """Returns:
      periods: [period labels...] (ascending)
      by_cat: {category value: {period: {term: weight}}}
      no_period_rags: {rag_name: count}  # rows whose create_date cannot be parsed
    """
    if "create_date" not in df.columns or text_col not in df.columns:
        return [], {}, {}
    w = df.copy()
    w["_date"] = pd.to_datetime(w["create_date"], errors="coerce")

    # Aggregate rows with no period info (create_date unparseable)
    no_period_rags = {}
    _np = w[w["_date"].isna()]
    if not _np.empty:
        _rc = "rag_name" if "rag_name" in _np.columns else ("db" if "db" in _np.columns else None)
        if _rc:
            no_period_rags = _np[_rc].fillna("(unknown)").astype(str).value_counts().to_dict()
        else:
            no_period_rags = {"(all)": int(len(_np))}

    w = w.dropna(subset=["_date"])
    if w.empty:
        return [], {}, no_period_rags

    if period == "year":
        w["_period"] = w["_date"].dt.strftime("%Y")
    elif period == "quarter":
        w["_period"] = w["_date"].dt.to_period("Q").astype(str)
    else:
        w["_period"] = w["_date"].dt.strftime("%Y-%m")
    periods = sorted(w["_period"].unique())

    has_cat = bool(category_col) and category_col in w.columns
    cats = sorted(w[category_col].dropna().unique()) if has_cat else ["(all)"]

    by_cat = {}
    for cv in cats:
        sub = w[w[category_col] == cv] if has_cat else w
        per_text = sub.groupby("_period")[text_col].apply(
            lambda x: " ".join(x.dropna().astype(str))).to_dict()
        texts = [t for t in per_text.values() if t and t.strip()]
        if not texts:
            continue
        try:
            vec = dmu.fit_tfidf(texts, stop_words=TEMPORAL_STOP_WORDS, grammer=('名詞',))
        except Exception:
            continue
        pmap = {}
        for p in periods:
            t = per_text.get(p, "")
            if not t.strip():
                continue
            try:
                _, top_pairs, _ = dmu.get_tfidf_list(t, vec, top_n)
                freq = {str(_w): float(_s) for _w, _s in top_pairs if _s and float(_s) > 0}
                if freq:
                    pmap[p] = freq
            except Exception:
                continue
        if pmap:
            by_cat[str(cv)] = pmap
    return periods, by_cat, no_period_rags


# Knowledge Explorer (Topic): per-Category count/score statistics (for the overall chart)
def topic_category_stats(ranking_df, category_col):
    """From sensitivity_analysis ranking(df), return per-Category
    count / score total / mean / max (lower score = stronger relevance)."""
    if ranking_df is None or getattr(ranking_df, "empty", True):
        return None
    if "score" not in ranking_df.columns:
        return None
    if not category_col or category_col not in ranking_df.columns:
        return None
    g = ranking_df.groupby(category_col)["score"].agg(
        count="count", score_sum="sum", score_avg="mean", score_max="max").reset_index()
    g = g.rename(columns={category_col: "category"})
    return g.sort_values("count", ascending=False).reset_index(drop=True)


# Knowledge Explorer (Topic): per-Period count/score statistics (for the Total / per-RAG_NAME overall chart)
def topic_period_stats(ranking_df, period="month"):
    """From sensitivity_analysis ranking(df), return per-Period
    count / score total / mean / max (lower score = stronger relevance)."""
    if ranking_df is None or getattr(ranking_df, "empty", True):
        return None
    if "score" not in ranking_df.columns or "create_date" not in ranking_df.columns:
        return None
    w = ranking_df.copy()
    w["_date"] = pd.to_datetime(w["create_date"], errors="coerce")
    w = w.dropna(subset=["_date"])
    if w.empty:
        return None
    if period == "year":
        w["_period"] = w["_date"].dt.strftime("%Y")
    elif period == "quarter":
        w["_period"] = w["_date"].dt.to_period("Q").astype(str)
    else:
        w["_period"] = w["_date"].dt.strftime("%Y-%m")
    g = w.groupby("_period")["score"].agg(
        count="count", score_sum="sum", score_avg="mean", score_max="max").reset_index()
    g = g.rename(columns={"_period": "period"})
    return g.sort_values("period").reset_index(drop=True)


# Knowledge Explorer: build a matplotlib figure of a word cloud from a frequency dict
def make_wordcloud_figure(freq_dict, title="", width=360, height=260):
    """Return a matplotlib word-cloud figure from {term: weight}. Uses a Japanese font. Returns None when empty."""
    if not freq_dict:
        return None
    try:
        from wordcloud import WordCloud
    except Exception:
        return None
    _font = IPA_FONT_PATH if os.path.exists(IPA_FONT_PATH) else None
    try:
        wc = WordCloud(font_path=_font, background_color="white",
                       width=width, height=height, prefer_horizontal=0.95,
                       colormap="tab10").generate_from_frequencies(freq_dict)
    except Exception:
        return None
    fig, ax = plt.subplots(figsize=(width / 100.0, height / 100.0))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=10)
    fig.tight_layout(pad=0.2)
    return fig
