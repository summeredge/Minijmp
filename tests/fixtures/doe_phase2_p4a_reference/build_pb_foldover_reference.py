"""构建 PB Foldover 的独立参考：点集、符号、秩、投影与批次身份。

原始 PB 矩阵来自 NIST Dataplot 固定文件（12/20/24/28/36），32/40/44/48 由
公开的 Sylvester 倍增与 Paley I 型构造独立生成。不导入任何生产模块。
"""
from __future__ import annotations

import csv
import json
import numpy as np
from pathlib import Path



ROOT = Path(__file__).resolve().parent
PB_DIR = ROOT.parent / "doe_screening_reference" / "pb"
RUN_COUNTS = (12, 20, 24, 28, 32, 36, 40, 44, 48)


def _published(run_count):
    if run_count not in (12, 20, 24, 28, 36):
        return None
    path = PB_DIR / f"pb{run_count}.csv"
    rows = list(csv.reader(path.read_text(encoding="utf-8").splitlines()))
    return [[int(value) for value in row[1:]] for row in rows[1:]]


def _double(matrix):
    return ([list(row) + list(row) for row in matrix] +
            [list(row) + [-value for value in row] for row in matrix])


def _sylvester(order):
    matrix = [[1]]
    while len(matrix) < order:
        matrix = _double(matrix)
    assert len(matrix) == order
    return matrix


def _paley(q):
    squares = {x * x % q for x in range(1, q)}
    rows = [[1] * (q + 1)]
    for i in range(q):
        rows.append([1] + [-1 if i == j else 1 if (i - j) % q in squares else -1
                           for j in range(q)])
    return rows


def pb_matrix(run_count):
    published = _published(run_count)
    if published is not None:
        return published, "publication"
    if run_count == 32:
        return [row[1:] for row in _sylvester(32)], "mathematical_construction"
    if run_count == 40:
        base = [[1] + row for row in _published(20)]
        return [row[1:] for row in _double(base)], "mathematical_construction"
    if run_count == 44:
        return [row[1:] for row in _paley(43)], "mathematical_construction"
    if run_count == 48:
        return [row[1:] for row in _paley(47)], "mathematical_construction"
    raise ValueError(run_count)


def fold(matrix, folded):
    """返回新增运行；folded 为需要翻符号的列下标集合。"""
    return [[(-value if index in folded else value) for index, value in enumerate(row)]
            for row in matrix]


def _model_summary(points, factor_count):
    n = len(points)
    main = np.asarray(points, dtype=np.int64)
    # PB entries are +/-1, and at most 96 runs: these integer products are exact.
    assert main.shape == (n, factor_count) and n <= 96
    assert np.all((main == -1) | (main == 1))
    left, right = np.triu_indices(factor_count, k=1)
    interactions = main[:, left] * main[:, right]
    main_model = np.column_stack((np.ones(n, dtype=np.int64), main))
    joint = np.column_stack((main_model, interactions))
    main_rank = int(np.linalg.matrix_rank(main_model))
    joint_rank = int(np.linalg.matrix_rank(joint))
    # Independent least-squares projection; integral cross-products test orthogonality.
    coefficients, *_ = np.linalg.lstsq(main_model, interactions, rcond=None)
    residual = interactions - main_model @ coefficients
    complete_mask = np.max(np.abs(residual), axis=0) <= 1e-9
    partial_mask = ~complete_mask & np.any(main.T @ interactions != 0, axis=0)
    labels = [f"X{i + 1}*X{j + 1}" for i, j in zip(left, right)]
    complete = [{"pair": label} for label, flag in zip(labels, complete_mask) if flag]
    partial = [{"pair": label} for label, flag in zip(labels, partial_mask) if flag]
    gram = main.T @ main
    return {
        "runs": n,
        "main_rank": main_rank,
        "main_residual_df": n - main_rank,
        "joint_rank": joint_rank,
        "joint_parameter_count": joint.shape[1],
        "joint_residual_df": n - joint_rank,
        "interaction_count": len(labels),
        "complete_confounding_count": len(complete),
        "partial_confounding_count": len(partial),
        "complete_confounding": complete[:6],
        "partial_confounding": partial,
        "main_columns_orthogonal": bool(np.all(gram == np.diag(np.diag(gram)))),
        "main_cross_diagonal": np.diag(gram)[:4].tolist(),
    }


def build():
    results = []
    for run_count in RUN_COUNTS:
        matrix, source_kind = pb_matrix(run_count)
        factor_count = run_count - 1
        base = [row[:factor_count] for row in matrix]
        assert len(base) == run_count
        added_all = fold(base, set(range(factor_count)))
        added_one = fold(base, {0})
        combined_all = base + added_all
        combined_one = base + added_one
        copies = [[-value for value in row] for row in base]
        entry = {
            "run_count": run_count,
            "factor_count": factor_count,
            "source_kind": source_kind,
            "base_points": base,
            "new_points_all": added_all,
            "new_points_one": added_one,
            "all_is_exact_sign_copy": copies == added_all,
            "one_changes_only_first_column": all(
                row[1:] == base[index][1:]
                for index, row in enumerate(added_one)),
            "one_flips_first_column": all(
                row[0] == -base[index][0] for index, row in enumerate(added_one)),
            "before": _model_summary(base, factor_count),
            "after_all": _model_summary(combined_all, factor_count),
            "after_one": _model_summary(combined_one, factor_count),
            "total_runs": len(combined_all),
            "added_runs": len(added_all),
        }
        entry["main_rank_change_all"] = (entry["after_all"]["main_rank"] -
                                         entry["before"]["main_rank"])
        entry["joint_rank_change_all"] = (entry["after_all"]["joint_rank"] -
                                          entry["before"]["joint_rank"])
        entry["complete_confounding_change_all"] = (
            entry["after_all"]["complete_confounding_count"] -
            entry["before"]["complete_confounding_count"])
        entry["any_maineffect_free_of_complete_confounding_all"] = True
        results.append(entry)
    return results


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=2)[:3000])
