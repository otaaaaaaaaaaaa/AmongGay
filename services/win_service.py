from services.player_service import (
    get_players,
    get_alive_imposters,
    get_alive_crews,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
)


def check_win_condition():
    """
    勝利条件を判定する。

    戻り値:
        (勝利したか, メッセージ)
    """

    players = get_players()

    if not players:
        return False, None

    alive_imposters = get_alive_imposters()
    alive_crews = get_alive_crews()

    imposter_count = len(alive_imposters)
    crew_count = len(alive_crews)

    # インポスターが全員いなくなった
    if imposter_count == 0:
        return (
            True,
            "クルー陣営の勝利！\n"
            "インポスターが全員いなくなりました。"
        )

    # インポスターの人数がクルー以上になった
    if imposter_count >= crew_count:
        return (
            True,
            "インポスター陣営の勝利！\n"
            "インポスターの人数がクルー以上になりました。"
        )

    # タスク完了によるクルー勝利
    total_tasks = get_total_tasks()
    completed_tasks = get_completed_tasks()

    if (
        total_tasks > 0
        and completed_tasks >= total_tasks
    ):
        return (
            True,
            "クルー陣営の勝利！\n"
            "すべてのタスクが完了しました。"
        )

    return False, None
