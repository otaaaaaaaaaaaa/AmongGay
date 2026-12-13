import logging

from services.player_service import (
    get_alive_imposters,
    get_alive_crews,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
)

logger = logging.getLogger(__name__)


# =====================================
# 勝敗判定
# =====================================

def check_win_condition():
    """
    勝利条件を確認する。

    戻り値:
        (勝敗が決まったか, 結果メッセージ)
    """

    imposters = get_alive_imposters()
    crews = get_alive_crews()

    imposter_count = len(imposters)
    crew_count = len(crews)

    # プレイヤーが存在しない場合
    if imposter_count + crew_count == 0:
        return False, None

    # インポスターが全員脱落
    if imposter_count == 0:
        logger.info("クルー陣営の勝利")

        return (
            True,
            "【クルー陣営の勝利！】\n"
            "インポスターが全員脱落しました。",
        )

    # インポスター数がクルー数以上
    if imposter_count >= crew_count:
        logger.info("インポスター陣営の勝利")

        return (
            True,
            "【インポスター陣営の勝利！】\n"
            "インポスターの人数がクルー以上になりました。",
        )

    # 全タスク完了
    total_tasks = get_total_tasks()
    completed_tasks = get_completed_tasks()

    if total_tasks > 0 and completed_tasks >= total_tasks:
        logger.info("全タスク完了によるクルー勝利")

        return (
            True,
            "【クルー陣営の勝利！】\n"
            "すべてのタスクが完了しました。",
        )

    return False, None


# =====================================
# 勝敗情報
# =====================================

def get_win_status():
    """
    現在の勝敗判定に必要な情報を取得する。
    """

    imposters = get_alive_imposters()
    crews = get_alive_crews()

    total_tasks = get_total_tasks()
    completed_tasks = get_completed_tasks()

    return {
        "imposters": len(imposters),
        "crews": len(crews),
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "remaining_tasks": max(
            0,
            total_tasks - completed_tasks,
        ),
    }
