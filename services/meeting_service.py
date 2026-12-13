
from datetime import timedelta

from services.game_state_service import (
    start_meeting,
    stop_meeting,
    get_value,
    is_meeting_active,
    now_jst,
    parse_jst,
)

from services.player_service import (
    set_vote,
    clear_votes,
    get_vote_result,
    kill_player,
    get_role_text,
    get_player_by_name,
)


def begin_meeting():
    """
    5分間の会議を開始する。
    """
    if is_meeting_active():
        raise RuntimeError("すでに会議中です。")

    end_time = now_jst() + timedelta(minutes=5)

    clear_votes()
    start_meeting(end_time.isoformat())

    return end_time


def register_vote(user_id, target_user_id):
    """
    投票者IDと投票先IDを保存する。
    """
    if not is_meeting_active():
        raise RuntimeError("現在会議中ではありません。")

    if not user_id or not target_user_id:
        raise ValueError("投票者または投票先が不正です。")

    if str(user_id) == str(target_user_id):
        raise ValueError("自分自身には投票できません。")

    set_vote(
        str(user_id),
        str(target_user_id),
    )


def meeting_expired():
    """
    会議の制限時間を過ぎたか確認する。
    """
    if not is_meeting_active():
        return False

    end_time = get_value("meetingEndTime")

    if not end_time:
        return False

    try:
        deadline = parse_jst(end_time)
        return now_jst() >= deadline
    except Exception:
        return False


def finish_meeting():
    """
    投票を集計し、最多票のプレイヤーを追放する。
    同票の場合は追放しない。
    """
    if not is_meeting_active():
        return "現在会議中ではありません。"

    result = get_vote_result()

    # 集計後に会議を終了
    stop_meeting()

    if not result:
        clear_votes()
        return (
            "🗳️ 投票結果\n\n"
            "有効な投票がありませんでした。\n"
            "誰も追放されませんでした。"
        )

    # player_serviceの現在の返却仕様は追放対象の表示名
    target_name = str(result)

    target = get_player_by_name(target_name)

    if not target:
        clear_votes()
        return (
            "🗳️ 投票結果\n\n"
            "投票先のプレイヤーを確認できませんでした。\n"
            "誰も追放されませんでした。"
        )

    if str(target.get("alive", "FALSE")).upper() != "TRUE":
        clear_votes()
        return (
            "🗳️ 投票結果\n\n"
            "投票先はすでに脱落しています。\n"
            "誰も追放されませんでした。"
        )

    role = target.get("role")

    if not kill_player(target_name):
        clear_votes()
        return (
            "🗳️ 投票結果\n\n"
            "追放処理に失敗しました。\n"
            "誰も追放されませんでした。"
        )

    role_text = "アナルー"

    if role == "imposter":
        role_text = "チンポスター"

    clear_votes()

    return (
        "🗳️ 投票結果\n\n"
        f"{target_name} が追放されました。\n\n"
        f"{target_name} は\n"
        f"{role_text}でした。"
    )
