
import logging
from datetime import timedelta

from services.game_state_service import (
    start_meeting,
    stop_meeting,
    get_value,
    is_meeting_active,
    now_jst,
    parse_jst,
    add_game_event,
)
from services.player_service import (
    set_vote,
    clear_votes,
    get_vote_result,
    kill_player_by_user_id,
    get_player_by_user_id,
)

logger = logging.getLogger(__name__)

MEETING_DURATION_MINUTES = 5


def begin_meeting():
    if is_meeting_active():
        return False

    end_time = now_jst() + timedelta(
        minutes=MEETING_DURATION_MINUTES
    )

    start_meeting(end_time.isoformat())

    clear_votes()

    add_game_event("会議が開始されました。")

    return end_time


def register_vote(voter_user_id, target_user_id):
    if not is_meeting_active():
        return False

    success = set_vote(
        voter_user_id,
        target_user_id,
    )

    if success:
        voter = get_player_by_user_id(voter_user_id)
        target = get_player_by_user_id(target_user_id)

        voter_name = (
            voter["displayName"] if voter else "不明な参加者"
        )
        target_name = (
            target["displayName"] if target else "不明な参加者"
        )

        add_game_event(
            f"{voter_name} が投票しました。"
        )

        logger.info(
            "投票登録: %s -> %s",
            voter_name,
            target_name,
        )

    return success


def meeting_expired():
    if not is_meeting_active():
        return False

    end_time_value = get_value("meetingEndTime")

    if not end_time_value:
        return False

    try:
        end_time = parse_jst(end_time_value)
        return now_jst() >= end_time
    except Exception:
        logger.exception("会議終了時刻の確認に失敗しました")
        return False


def finish_meeting():
    if not is_meeting_active():
        return {
            "finished": False,
            "message": "会議は開催されていません。",
            "ejected": None,
        }

    result = get_vote_result()

    ejected = None

    if result["is_tie"]:
        message = (
            f"投票は同数でした（{result['votes']}票）。"
            "今回は追放者なしです。"
        )

    elif not result["target_user_id"]:
        message = "投票がありませんでした。追放者なしです。"

    else:
        target_id = result["target_user_id"]
        target = get_player_by_user_id(target_id)

        if target and kill_player_by_user_id(target_id):
            ejected = target
            message = (
                f"{target['displayName']} が追放されました。"
            )
            add_game_event(message)
        else:
            message = "投票先を処理できませんでした。"

    stop_meeting()
    clear_votes()

    add_game_event("会議が終了しました。")

    return {
        "finished": True,
        "message": message,
        "ejected": ejected,
    }
