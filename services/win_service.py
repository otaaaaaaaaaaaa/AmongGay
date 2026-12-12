
from services.player_service import (
    get_alive_imposters,
    get_alive_crews,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
)


# =====================================
# アナルー側の勝利判定
# =====================================

def crew_win_by_vote():
    """全チンポスターが追放されたか確認する。"""

    imposters = get_alive_imposters()

    return len(imposters) == 0


def crew_win_by_task():
    """全タスクが完了したか確認する。"""

    total_tasks = get_total_tasks()
    completed_tasks = get_completed_tasks()

    if total_tasks == 0:
        return False

    return completed_tasks >= total_tasks


# =====================================
# チンポスター側の勝利判定
# =====================================

def impostor_win_by_count():
    """チンポスターがアナルー以上の人数になったか確認する。"""

    imposters = get_alive_imposters()
    crews = get_alive_crews()

    return len(imposters) >= len(crews)


# =====================================
# 総合勝利判定
# =====================================

def check_win_condition():
    """ゲームの勝利条件を確認する。"""

    # アナルー側：全チンポスター追放
    if crew_win_by_vote():
        return (
            True,
            "🏆 CREWMATE WIN\n\n"
            "全てのチンポスターが追放されました",
        )

    # アナルー側：全タスク完了
    if crew_win_by_task():
        return (
            True,
            "🏆 CREWMATE WIN\n\n"
            "全タスク完了",
        )

    # チンポスター側：人数が同数以上
    if impostor_win_by_count():
        return (
            True,
            "💀 IMPOSTOR WIN\n\n"
            "チンポスターがアナルーと同数になりました",
        )

    return (
        False,
        None,
    )
