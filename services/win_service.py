import logging

from services.player_service import (
    get_players,
    get_alive_imposters,
    get_alive_crews,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
)

logger = logging.getLogger(__name__)


def crew_win_by_vote():
    players = get_players()

    if not players:
        return False

    return len(get_alive_imposters()) == 0


def crew_win_by_task():
    total_tasks = get_total_tasks()
    completed_tasks = get_completed_tasks()

    if total_tasks <= 0:
        return False

    return completed_tasks >= total_tasks


def impostor_win_by_count():
    alive_imposters = len(get_alive_imposters())
    alive_crews = len(get_alive_crews())

    if alive_imposters <= 0:
        return False

    return alive_imposters >= alive_crews


def check_win_condition():
    players = get_players()

    if not players:
        return False, None

    if crew_win_by_vote():
        logger.info("アナルーの勝利: チンポスター全員追放")

        return (
            True,
            "🏆 CREWMATE WIN\n\n"
            "全てのチンポスターが追放されました",
        )

    if crew_win_by_task():
        logger.info("アナルーの勝利: 全タスク完了")

        return (
            True,
            "🏆 CREWMATE WIN\n\n"
            "全タスク完了",
        )

    if impostor_win_by_count():
        logger.info("チンポスターの勝利: 人数条件達成")

        return (
            True,
            "💀 IMPOSTOR WIN\n\n"
            "チンポスターがアナルーと同数になりました",
        )

    return False, None
