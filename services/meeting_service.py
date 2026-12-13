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


MEETING_DURATION_MINUTES = 5


def begin_meeting():
    """
    会議を開始する。
    """

    if is_meeting_active():
        return False

    end_time = now_jst() + timedelta(
        minutes=MEETING_DURATION_MINUTES
    )

    clear_votes()
    start_meeting(end_time)

    add_game_event("会議が開始されました。")

    return end_time


def register_vote(voter_user_id, target_user_id):
    """
    投票を登録する。
    """

    if not is_meeting_active():
        return False

    voter = get_player_by_user_id(voter_user_id)

    if not voter:
        return False

    if voter.get("alive") != "TRUE":
        return False

    target = get_player_by_user_id(target_user_id)

    if not target:
        return False

    if target.get("alive") != "TRUE":
        return False

    if str(voter_user_id) == str(target_user_id):
        return False

    result = set_vote(
        voter_user_id,
        target_user_id
    )

    if not result:
        return False

    add_game_event(
        f"{voter.get('displayName', 'プレイヤー')}が投票しました。"
    )

    return True


def meeting_expired():
    """
    会議の制限時間を過ぎたか確認する。
    """

    if not is_meeting_active():
        return False

    end_time_value = get_value("meetingEndTime")

    if not end_time_value:
        return False

    end_time = parse_jst(end_time_value)

    if not end_time:
        return False

    return now_jst() >= end_time


def finish_meeting():
    """
    投票を集計して会議を終了する。

    戻り値:
    {
        "finished": bool,
        "message": str,
        "ejected": dict or None
    }
    """

    if not is_meeting_active():
        return {
            "finished": False,
            "message": "現在、会議は行われていません。",
            "ejected": None,
        }

    result = get_vote_result()

    stop_meeting()

    if not result:
        message = "投票結果を取得できませんでした。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    target_user_id = result.get("target_user_id")
    votes = result.get("votes", 0)
    is_tie = result.get("is_tie", False)

    if not target_user_id:
        message = "投票がありませんでした。追放者はいません。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    if is_tie:
        message = "投票が同数になりました。追放者はいません。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    target = get_player_by_user_id(target_user_id)

    if not target:
        message = "投票対象のプレイヤーが見つかりませんでした。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    if target.get("alive") != "TRUE":
        message = "投票対象はすでに脱落しています。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    ejected = kill_player_by_user_id(target_user_id)

    if not ejected:
        message = "追放処理に失敗しました。"

        add_game_event(message)

        return {
            "finished": True,
            "message": message,
            "ejected": None,
        }

    display_name = target.get(
        "displayName",
        "プレイヤー"
    )

    message = (
        f"投票の結果、{display_name}が追放されました。"
        f"\n得票数：{votes}"
    )

    add_game_event(message)

    return {
        "finished": True,
        "message": message,
        "ejected": target,
    }
