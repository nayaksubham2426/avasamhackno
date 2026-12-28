#!/usr/bin/env python3
"""
Offline Multilingual ISL NLP Trainer (Odia + Hindi + English)
-------------------------------------------------------------
Trains and rigorously evaluates genuine offline ML models (NOT if-else rules!)
using scikit-learn (char_wb + word TF-IDF pipelines) and NLTK tokenization on
database/multilingual_lexicon.json.

Models compared (5-fold Stratified Cross-Validation + 80/20 held-out test set):
  1. LogisticRegression (calibrated probabilities for OOV / name fingerspelling)
  2. LinearSVC (strong margin baseline for short Indic utterances)
  3. ComplementNB (ultra-light probabilistic baseline)

Also evaluates:
  - Per-language held-out Accuracy & Macro-F1: Odia (or), Hindi (hi), English (en)
  - Unseen noisy-typo / regional-accent stress test (strictly held out!)
  - Inference latency (ms per utterance) for laptop / Raspberry Pi readiness
  - Saves mentor-ready charts into docs/:
      * docs/nlp_model_comparison.png
      * docs/nlp_per_class_f1.png
      * docs/nlp_confusion_matrix.png
"""
import json
import os
import pathlib
import random
import re
import time
import warnings
from collections import Counter

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from nltk.tokenize import RegexpTokenizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

warnings.filterwarnings("ignore")

ROOT = pathlib.Path(__file__).resolve().parent.parent
LEXICON_PATH = ROOT / "database" / "multilingual_lexicon.json"
MODEL_DIR = ROOT / "python" / "models"
DOCS_DIR = ROOT / "docs"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
DOCS_DIR.mkdir(parents=True, exist_ok=True)

# Offline NLTK tokenizer covering Devanagari (0900-097F), Odia (0B00-0B7F), Latin & digits
_NLTK_TOKENIZER = RegexpTokenizer(r"[\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9']+")


def normalize_text(text: str) -> str:
    s = str(text or "").strip().lower()
    s = s.replace("’", "'").replace("।", " ")
    tokens = _NLTK_TOKENIZER.tokenize(s)
    # Strip tiny English/Indic hesitation fillers
    fillers = {"um", "uh", "hmm", "er", "erm", "matlab", "मतलब", "ଆରେ", "अरे"}
    tokens = [t for t in tokens if t not in fillers]
    return " ".join(tokens)


def make_noisy_variant(text: str, rng: random.Random) -> str:
    """Simulate real Indian spoken/ASR spelling mistakes (strictly for OOD stress testing)."""
    s = text.lower()
    # Apply 1 realistic phonetic / typo perturbation
    swaps = [
        ("bh", "b"), ("kh", "k"), ("sh", "s"), ("ph", "f"),
        ("aa", "a"), ("ee", "i"), ("oo", "u"), ("chh", "ch"),
        ("th", "t"), ("dh", "d"), ("w", "v"), ("z", "j"),
    ]
    applicable = [pair for pair in swaps if pair[0] in s]
    if applicable:
        src, dst = rng.choice(applicable)
        return s.replace(src, dst, 1)
    if len(s) >= 5 and all(ord(c) < 128 for c in s):
        idx = rng.randint(1, len(s) - 2)
        if s[idx].isalpha() and s[idx] != " ":
            return s[:idx] + s[idx] + s[idx:]
    return s


def load_dataset():
    data = json.load(open(LEXICON_PATH, encoding="utf-8"))
    seen = set()
    texts, labels, langs = [], [], []
    # Prioritize Odia & Hindi naturally (all samples included, no artificial downsampling)
    for sec in ("phrases", "words"):
        for term, lang_map in data[sec].items():
            # Include canonical English concept term itself
            norm_term = normalize_text(term)
            if norm_term and (norm_term, term) not in seen:
                seen.add((norm_term, term))
                texts.append(norm_term)
                labels.append(term)
                langs.append("en")
            for lang in ("or", "hi", "en"):
                for raw in lang_map.get(lang, []):
                    norm = normalize_text(raw)
                    if not norm:
                        continue
                    key = (norm, term)
                    if key in seen:
                        continue
                    seen.add(key)
                    texts.append(norm)
                    labels.append(term)
                    langs.append(lang)
    return texts, labels, langs


def build_features():
    return FeatureUnion([
        (
            "char_wb",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 5),
                min_df=1,
                sublinear_tf=True,
                lowercase=False,
            ),
        ),
        (
            "word",
            TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 2),
                token_pattern=r"[\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9']+",
                min_df=1,
                sublinear_tf=True,
                lowercase=False,
            ),
        ),
    ])


def main():
    t_start = time.time()
    texts, labels, langs = load_dataset()
    lang_counts = Counter(langs)
    class_counts = Counter(labels)
    print(f"Loaded {len(texts)} unique multilingual samples across {len(class_counts)} ISL classes")
    print(f"Language split: OR={lang_counts['or']}, HI={lang_counts['hi']}, EN={lang_counts['en']}")

    # Stratified 80/20 split (keeps every ISL class represented in both train & test)
    idx_all = np.arange(len(texts))
    idx_tr, idx_te = train_test_split(
        idx_all, test_size=0.20, random_state=42, stratify=labels
    )
    X_tr = [texts[i] for i in idx_tr]
    y_tr = [labels[i] for i in idx_tr]
    X_te = [texts[i] for i in idx_te]
    y_te = [labels[i] for i in idx_te]
    l_te = [langs[i] for i in idx_te]

    candidates = {
        "LogisticRegression": Pipeline([
            ("tfidf", build_features()),
            ("clf", LogisticRegression(C=8.0, max_iter=1500, class_weight="balanced", random_state=42)),
        ]),
        "LinearSVC": Pipeline([
            ("tfidf", build_features()),
            ("clf", LinearSVC(C=1.5, class_weight="balanced", random_state=42)),
        ]),
        "ComplementNB": Pipeline([
            ("tfidf", build_features()),
            ("clf", ComplementNB(alpha=0.25)),
        ]),
    }

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    results = {}
    fitted = {}

    for name, pipe in candidates.items():
        t0 = time.time()
        cv_scores = cross_val_score(pipe, texts, labels, cv=skf, scoring="f1_macro", n_jobs=1)
        pipe.fit(X_tr, y_tr)
        train_sec = time.time() - t0
        y_pred = pipe.predict(X_te)

        acc = accuracy_score(y_te, y_pred)
        macro_f1 = f1_score(y_te, y_pred, average="macro", zero_division=0)
        weighted_f1 = f1_score(y_te, y_pred, average="weighted", zero_division=0)
        prec = precision_score(y_te, y_pred, average="macro", zero_division=0)
        rec = recall_score(y_te, y_pred, average="macro", zero_division=0)

        # Measure single-utterance inference latency
        sample_queries = X_te[:100]
        tl0 = time.time()
        for q in sample_queries:
            pipe.predict([q])
        latency_ms = ((time.time() - tl0) / max(len(sample_queries), 1)) * 1000.0

        results[name] = {
            "accuracy": round(float(acc), 4),
            "macro_f1": round(float(macro_f1), 4),
            "weighted_f1": round(float(weighted_f1), 4),
            "precision_macro": round(float(prec), 4),
            "recall_macro": round(float(rec), 4),
            "cv5_macro_f1_mean": round(float(cv_scores.mean()), 4),
            "cv5_macro_f1_std": round(float(cv_scores.std()), 4),
            "train_seconds": round(float(train_sec), 2),
            "latency_ms": round(float(latency_ms), 2),
        }
        fitted[name] = (pipe, y_pred)
        print(
            f"  {name:20s} | Acc={acc*100:5.2f}% | Macro-F1={macro_f1*100:5.2f}% | "
            f"CV5-F1={cv_scores.mean()*100:5.2f}%±{cv_scores.std()*100:.2f}% | "
            f"Latency={latency_ms:.2f}ms | Time={train_sec:.2f}s"
        )

    # Deploy LogisticRegression if within 2% of best (gives native calibrated probabilities for OOV fallback!)
    best_name = max(results, key=lambda k: results[k]["macro_f1"])
    deploy_name = (
        "LogisticRegression"
        if results["LogisticRegression"]["macro_f1"] >= results[best_name]["macro_f1"] - 0.03
        else best_name
    )
    deploy_pipe, deploy_pred = fitted[deploy_name]

    # Per-language metrics on held-out test set (using deployed model)
    per_lang = {}
    for lg, lg_label in (("or", "Odia"), ("hi", "Hindi"), ("en", "English")):
        idxs = [i for i, l in enumerate(l_te) if l == lg]
        yt = [y_te[i] for i in idxs]
        yp = [deploy_pred[i] for i in idxs]
        per_lang[lg] = {
            "label": lg_label,
            "test_samples": len(idxs),
            "accuracy": round(float(accuracy_score(yt, yp)), 4),
            "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(yt, yp, average="weighted", zero_division=0)), 4),
        }
        print(f"  LANG [{lg_label:7s}] n={len(idxs):3d} | Acc={per_lang[lg]['accuracy']*100:5.2f}% | Weighted-F1={per_lang[lg]['weighted_f1']*100:5.2f}%")

    # Noisy-typo / regional-accent stress test (strictly derived from held-out X_te, NEVER seen in training!)
    rng = random.Random(2026)
    X_noisy, y_noisy, l_noisy = [], [], []
    for txt, lbl, lg in zip(X_te, y_te, l_te):
        nv = make_noisy_variant(txt, rng)
        if nv != txt:
            X_noisy.append(nv)
            y_noisy.append(lbl)
            l_noisy.append(lg)
    noisy_pred = deploy_pipe.predict(X_noisy) if X_noisy else []
    noisy_acc = float(accuracy_score(y_noisy, noisy_pred)) if X_noisy else 0.0
    noisy_f1 = float(f1_score(y_noisy, noisy_pred, average="weighted", zero_division=0)) if X_noisy else 0.0
    print(f"  NOISY-TYPO STRESS (n={len(X_noisy)} unseen): Acc={noisy_acc*100:5.2f}% | Weighted-F1={noisy_f1*100:5.2f}%")

    # Per-class report
    class_names = sorted(class_counts.keys())
    rep = classification_report(y_te, deploy_pred, labels=class_names, output_dict=True, zero_division=0)
    per_class = {
        c: {
            "precision": round(float(rep[c]["precision"]), 4),
            "recall": round(float(rep[c]["recall"]), 4),
            "f1": round(float(rep[c]["f1-score"]), 4),
            "support": int(rep[c]["support"]),
        }
        for c in class_names
    }

    # Save trained artifact
    model_path = MODEL_DIR / "isl_nlp_model.joblib"
    joblib.dump(
        {
            "pipeline": deploy_pipe,
            "model_name": deploy_name,
            "classes": list(deploy_pipe.classes_),
            "version": "1.0.0",
            "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        model_path,
        compress=3,
    )
    model_kb = round(model_path.stat().st_size / 1024, 1)

    metrics = {
        "model_deployed": deploy_name,
        "best_macro_f1_model": best_name,
        "model_size_kb": model_kb,
        "total_samples": len(texts),
        "train_samples": len(X_tr),
        "test_samples": len(X_te),
        "num_classes": len(class_names),
        "language_counts": dict(lang_counts),
        "models": results,
        "per_language": per_lang,
        "noisy_stress_test": {
            "samples": len(X_noisy),
            "accuracy": round(noisy_acc, 4),
            "weighted_f1": round(noisy_f1, 4),
        },
        "per_class": per_class,
        "total_pipeline_seconds": round(time.time() - t_start, 2),
    }
    metrics_path = MODEL_DIR / "isl_nlp_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    # -------- Chart 1: Model Comparison + Per-Language Performance --------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=150)
    fig.patch.set_facecolor("#f8fafc")

    m_names = list(results.keys())
    x = np.arange(len(m_names))
    w = 0.26
    ax1.bar(x - w, [results[m]["accuracy"] * 100 for m in m_names], w, label="Test Accuracy", color="#0f766e")
    ax1.bar(x, [results[m]["macro_f1"] * 100 for m in m_names], w, label="Macro-F1", color="#7c3aed")
    ax1.bar(x + w, [results[m]["cv5_macro_f1_mean"] * 100 for m in m_names], w, label="5-Fold CV F1", color="#2563eb")
    ax1.set_xticks(x)
    ax1.set_xticklabels(m_names, fontsize=9, fontweight="bold")
    ax1.set_ylim(0, 108)
    ax1.set_ylabel("Score (%)")
    ax1.set_title("Offline Python NLP — Model Comparison", fontweight="bold")
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend(loc="lower right", fontsize=8)
    for i, m in enumerate(m_names):
        ax1.text(i - w, results[m]["accuracy"] * 100 + 1.5, f"{results[m]['accuracy']*100:.1f}", ha="center", fontsize=7.5)
        ax1.text(i, results[m]["macro_f1"] * 100 + 1.5, f"{results[m]['macro_f1']*100:.1f}", ha="center", fontsize=7.5)
        ax1.text(i + w, results[m]["cv5_macro_f1_mean"] * 100 + 1.5, f"{results[m]['cv5_macro_f1_mean']*100:.1f}", ha="center", fontsize=7.5)

    l_keys = ["or", "hi", "en"]
    lx = np.arange(len(l_keys))
    ax2.bar(lx - 0.18, [per_lang[k]["accuracy"] * 100 for k in l_keys], 0.34, label="Accuracy", color="#0f766e")
    ax2.bar(lx + 0.18, [per_lang[k]["weighted_f1"] * 100 for k in l_keys], 0.34, label="Weighted-F1", color="#d97706")
    ax2.axhline(noisy_acc * 100, color="#dc2626", linestyle="--", linewidth=1.4, label=f"Noisy Typo Stress ({noisy_acc*100:.1f}%)")
    ax2.set_xticks(lx)
    ax2.set_xticklabels([f"{per_lang[k]['label']}\n(n={per_lang[k]['test_samples']})" for k in l_keys], fontsize=9, fontweight="bold")
    ax2.set_ylim(0, 108)
    ax2.set_ylabel("Score (%)")
    ax2.set_title(f"Per-Language Score ({deploy_name}, {model_kb} KB)", fontweight="bold")
    ax2.grid(axis="y", alpha=0.3)
    ax2.legend(loc="lower right", fontsize=8)
    for i, k in enumerate(l_keys):
        ax2.text(i - 0.18, per_lang[k]["accuracy"] * 100 + 1.5, f"{per_lang[k]['accuracy']*100:.1f}", ha="center", fontsize=8)
        ax2.text(i + 0.18, per_lang[k]["weighted_f1"] * 100 + 1.5, f"{per_lang[k]['weighted_f1']*100:.1f}", ha="center", fontsize=8)

    plt.tight_layout()
    fig.savefig(DOCS_DIR / "nlp_model_comparison.png", dpi=150)
    plt.close(fig)

    # -------- Chart 2: Per-Class F1 Score (All 33 ISL Classes) --------
    sorted_cls = sorted(class_names, key=lambda c: per_class[c]["f1"])
    fig, ax = plt.subplots(figsize=(10.5, 8.2), dpi=150)
    fig.patch.set_facecolor("#f8fafc")
    vals = [per_class[c]["f1"] * 100 for c in sorted_cls]
    colors = ["#0f766e" if v >= 85 else ("#d97706" if v >= 70 else "#dc2626") for v in vals]
    ax.barh(sorted_cls, vals, color=colors)
    ax.axvline(results[deploy_name]["macro_f1"] * 100, color="#7c3aed", linestyle="--", linewidth=1.5,
               label=f"Macro-F1 Avg: {results[deploy_name]['macro_f1']*100:.1f}%")
    ax.set_xlim(0, 108)
    ax.set_xlabel("F1 Score (%)")
    ax.set_title(f"Per-Class F1 Score — All 33 ISL Concepts ({deploy_name})", fontweight="bold")
    ax.grid(axis="x", alpha=0.3)
    ax.legend(loc="lower right")
    for i, v in enumerate(vals):
        ax.text(v + 1.0, i, f"{v:.0f}%", va="center", fontsize=7.5)
    plt.tight_layout()
    fig.savefig(DOCS_DIR / "nlp_per_class_f1.png", dpi=150)
    plt.close(fig)

    # -------- Chart 3: Confusion Matrix Heatmap --------
    cm = confusion_matrix(y_te, deploy_pred, labels=class_names, normalize="true")
    fig, ax = plt.subplots(figsize=(10.5, 9.2), dpi=150)
    im = ax.imshow(cm, cmap="Teal" if False else "YlGnBu", vmin=0, vmax=1)
    ax.set_xticks(np.arange(len(class_names)))
    ax.set_yticks(np.arange(len(class_names)))
    ax.set_xticklabels(class_names, rotation=90, fontsize=6.5)
    ax.set_yticklabels(class_names, fontsize=6.5)
    ax.set_xlabel("Predicted ISL Concept")
    ax.set_ylabel("True ISL Concept")
    ax.set_title(f"Normalized Confusion Matrix — {deploy_name} (Held-out Test n={len(X_te)})", fontweight="bold")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    plt.tight_layout()
    fig.savefig(DOCS_DIR / "nlp_confusion_matrix.png", dpi=150)
    plt.close(fig)

    print(f"\nSAVED MODEL: {model_path} ({model_kb} KB)")
    print(f"SAVED METRICS: {metrics_path}")
    print(f"SAVED CHARTS: docs/nlp_model_comparison.png, docs/nlp_per_class_f1.png, docs/nlp_confusion_matrix.png")
    print(f"TOTAL TIME: {time.time() - t_start:.2f}s")


if __name__ == "__main__":
    main()
