import logging
from datetime import timedelta

from services.game_state_service import (
    start_meeting,
    stop_meeting,
    is_meeting_active,
    get_meeting_end_time,
    now_jst,
    add_game_event,
)

from services.player_service import (
    get_alive_players,
    get_vote_result,
    set_vote,
    clear_votes,
    kill_player_by_user_id,
)

logger = logging.getLogger(__name__)

MEETING_DURATION_MINUTES = 5


# =====================================
# 会議開始
# =====================================

def begin_meeting():
    """
    会議を開始する。

    成功:
        終了予定時刻を返す

    失敗:
        False
    """

    if is_meeting_active():
        return False

    if len(get_alive_players()) < 2:
        return False

    clear_votes()

    end_time = (
        now_jst()
        + timedelta(
            minutes=MEETING_DURATION_MINUTES
        )
    )

    success = start_meeting(end_time)

    if not success:
        return False

    add_game_event(
        "meeting",
        "会議が開始されました。"
    )

    return end_time


# =====================================
# 投票
# =====================================

def register_vote(voter_id, target_id):
    """
    投票を登録する。
    """

    if not is_meeting_active():
        return False

    result = set_vote(
        voter_id,
        target_id
    )

    if not result:
        return False

    add_game_event(
        "vote",
        "投票が行われました。"
    )

    return True


# =====================================
# 会議終了判定
# =====================================

def meeting_expired():
    if not is_meeting_active():
        return False

    end_time = get_meeting_end_time()

    if not end_time:
        return False

    return now_jst() >= end_time


# =====================================
# 会議終了
# =====================================

def finish_meeting():
    """
    投票結果を集計して会議を終了する。
    """

    if not is_meeting_active():
        return {
            "finished": False,
            "message": "会議は進行していません。",
            "ejected": None
        }

    vote_result = get_vote_result()

    target_id = vote_result.get(
        "target_user_id"
    )

    is_tie = vote_result.get(
        "is_tie",
        False
    )

    ejected = None

    if is_tie:
        message = (
            "会議が終了しました。\n"
            "投票が同数だったため、追放者はいません。"
        )

    elif not target_id:
        message = (
            "会議が終了しました。\n"
            "投票がなかったため、追放者はいません。"
        )

    else:
        ejected = kill_player_by_user_id(
            target_id
        )

        if ejected:
            message = (
                "会議が終了しました。\n"
                f"{ejected['displayName']}が追放されました。"
            )

            add_game_event(
                "ejection",
                f"{ejected['displayName']}が追放されました。"
            )

        else:
            message = (
                "会議が終了しました。\n"
                "追放処理に失敗しました。"
            )

    stop_meeting()

    add_game_event(
        "meeting_end",
        "会議が終了しました。"
    )

    return {
        "finished": True,
        "message": message,
        "ejected": ejected,
        "vote_result": vote_result
    }
