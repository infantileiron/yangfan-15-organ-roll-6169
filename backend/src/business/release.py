"""批次用纸放行判定。

放行门槛固定为：全部留出实耗的总覆盖率不低于 88%，且每一个有留出实耗的
纸宽覆盖率不低于 85%。覆盖率以留出工单的实耗是否落入预算（预测分位数）
来计，按“命中数 × 100 ≥ 门槛 × 样本数”做整数比较，避免浮点误差把临界
样本判错。

某个纸宽没有任何留出实耗时不拖累其他纸宽：该纸宽单列为“未验证”，其余
纸宽照常判定；总覆盖率仍以实际有实耗的留出工单为分母。
"""

TOTAL_THRESHOLD_PERCENT = 88.0
WIDTH_THRESHOLD_PERCENT = 85.0

PASS = "pass"
FAIL = "fail"
UNVERIFIED = "unverified"

STATUS_LABELS = {PASS: "达标", FAIL: "未达标", UNVERIFIED: "未验证"}
DECISION_LABELS = {"approve": "可以放行", "hold": "暂缓放行"}


def width_value(value):
    """宽幅按毫米取整展示；历史数据均登记为整数毫米。"""
    number = float(value)
    return int(number) if number.is_integer() else number


def _status(covered, samples, threshold):
    if samples <= 0:
        return UNVERIFIED
    return PASS if covered * 100 >= threshold * samples else FAIL


def _percent(covered, samples):
    return None if samples <= 0 else round(covered * 100.0 / samples, 2)


def _measure(covered, samples, holdout_samples, threshold):
    return {
        "coverage_percent": _percent(covered, samples),
        "covered": covered,
        "samples": samples,
        "holdout_samples": holdout_samples,
        "threshold_percent": threshold,
        "status": _status(covered, samples, threshold),
    }


def release_conclusion(rows, holdout, predicted):
    """按留出实耗给出整批与逐纸宽的放行结论。

    rows      本批全部工单，用于收集本批出现过的纸宽；
    holdout   留出工单；
    predicted 与 holdout 一一对应的预算米数（预测分位数）。
    """
    if len(holdout) != len(predicted):
        raise ValueError("留出工单数与预算数不一致。")

    evaluated = [(row, float(budget)) for row, budget in zip(holdout, predicted)
                 if row["actual_m"] is not None]
    widths = sorted({width_value(row["score_width"]) for row in rows})

    total_covered = sum(1 for row, budget in evaluated if row["actual_m"] <= budget)
    total = _measure(total_covered, len(evaluated), len(holdout), TOTAL_THRESHOLD_PERCENT)

    by_width = {}
    for row, budget in evaluated:
        key = width_value(row["score_width"])
        covered, samples = by_width.get(key, (0, 0))
        by_width[key] = (covered + (1 if row["actual_m"] <= budget else 0), samples + 1)

    width_holdout = {width: 0 for width in widths}
    for row in holdout:
        key = width_value(row["score_width"])
        width_holdout[key] = width_holdout.get(key, 0) + 1

    width_items = []
    for width in widths:
        covered, samples = by_width.get(width, (0, 0))
        holdout_samples = width_holdout.get(width, 0)
        item = _measure(covered, samples, holdout_samples, WIDTH_THRESHOLD_PERCENT)
        item["width"] = width
        width_items.append(item)

    failed_widths = [item["width"] for item in width_items if item["status"] == FAIL]
    unverified_widths = [item["width"] for item in width_items if item["status"] == UNVERIFIED]

    reasons = []
    if total["status"] == UNVERIFIED:
        reasons.append("没有留出实耗，总覆盖率未验证。")
    elif total["status"] == FAIL:
        reasons.append(f"总覆盖率 {total['coverage_percent']}% 低于 {TOTAL_THRESHOLD_PERCENT:g}%。")
    for item in width_items:
        if item["status"] == FAIL:
            reasons.append(
                f"{item['width']} mm 纸宽覆盖率 {item['coverage_percent']}% "
                f"低于 {WIDTH_THRESHOLD_PERCENT:g}%。"
            )
        elif item["status"] == UNVERIFIED:
            reasons.append(f"{item['width']} mm 纸宽没有留出实耗，未验证。")

    # 缺样纸宽只做提示，不阻断其他纸宽的放行判断；总覆盖率与其余纸宽都达标即可放行。
    decision = "approve" if total["status"] == PASS and not failed_widths else "hold"

    return {
        "decision": decision,
        "label": DECISION_LABELS[decision],
        "thresholds": {
            "total_percent": TOTAL_THRESHOLD_PERCENT,
            "width_percent": WIDTH_THRESHOLD_PERCENT,
        },
        "total": {**total, "label": STATUS_LABELS[total["status"]]},
        "widths": [{**item, "label": STATUS_LABELS[item["status"]]} for item in width_items],
        "failed_widths": failed_widths,
        "unverified_widths": unverified_widths,
        "reasons": reasons,
    }
