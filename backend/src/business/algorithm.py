from .allocation import USE, allocate
from .estimate import PaperEstimate
from .jobs import features, split_jobs
from .release import release_conclusion


def analyze(rows, parameter):
    training, holdout, candidates = split_jobs(rows)
    estimate = PaperEstimate(training, parameter)
    holdout_predictions = estimate.predict(features(holdout))
    allocated = allocate(candidates, estimate)
    used = sum(row["decision"] == USE for row in allocated)
    release = release_conclusion(rows, holdout, holdout_predictions)
    return {
        "summary": f"{len(allocated)} 条待排曲谱，{used} 条可以使用指定余卷；{release['label']}。",
        "metrics": estimate.metrics(holdout, holdout_predictions),
        "release": release,
        "rows": allocated,
        "notes": [
            "按待排工单在文件中的先后顺序扣减卷芯余量。",
            "超训练范围的曲目保留预算供人工参考，并不占用当前卷芯。",
            "放行门槛：总覆盖率不低于 88%，且有留出实耗的纸宽各自不低于 85%。",
            "某个纸宽缺少留出实耗时单列未验证，其余纸宽照常判定。",
        ],
    }
