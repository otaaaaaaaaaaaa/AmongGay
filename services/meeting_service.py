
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


# =====================================
# 会議開始
# =====================================

def begin_meeting():
    if is_meeting_active():
        return None

    end_time = now_jst() + timedelta(minutes=5)

    clear_votes()
    start_meeting(end_time)

    add_game_event("会議が開始されました")

    logger.info("会議を開始しました")

    return end_time


# =====================================
# 投票
# =====================================

def register_vote(user_id, target_user_id):
    if not is_meeting_active():
        return False

    user_id = str(user_id)
    target_user_id = str(target_user_id)

    result = set_vote(
        user_id,
        target_user_id
    )

    if result:
        logger.info(
            "投票登録: voter=%s target=%s",
            user_id,
            target_user_id
        )

    return result


# =====================================
# 会議終了判定
# =====================================

def meeting_expired():
    if not is_meeting_active():
        return False

    end_time = get_value("meetingEndTime")

    if not end_time:
        return False

    deadline = parse_jst(end_time)

    if deadline is None:
        return False

    return now_jst() >= deadline


# =====================================
# 会議終了・投票結果
# =====================================

def finish_meeting():
    if not is_meeting_active():
        return "会議はすでに終了しています。"

    target_user_id = get_vote_result()

    stop_meeting()

    add_game_event("会議が終了しました")

    if not target_user_id:
        return (
            "🗳️ 投票結果\n\n"
            "有効な投票がありませんでした。\n"
            "誰も追放されませんでした。"
        )

    if target_user_id == "__SKIP__":
        return (
            "🗳️ 投票結果\n\n"
            "最多得票が同数だったため、"
            "スキップになりました。\n"
            "誰も追放されませんでした。"
        )

    target = get_player_by_user_id(target_user_id)

    if not target:
        return (
            "🗳️ 投票結果\n\n"
            "追放対象のプレイヤーを"
            "確認できませんでした。\n"
            "誰も追放されませんでした。"
        )

    if target["alive"] != "TRUE":
        return (
            "🗳️ 投票結果\n\n"
            f"{target['displayName']} は"
            "すでに死亡しています。\n"
            "誰も追放されませんでした。"
        )

    role = str(target.get("role", "")).lower()

    if role not in ("imposter", "crew"):
        return (
            "🗳️ 投票結果\n\n"
            "追放対象の役職を"
            "確認できませんでした。\n"
            "誰も追放されませんでした。"
        )

    killed = kill_player_by_user_id(target_user_id)

    if not killed:
        return (
            "🗳️ 投票結果\n\n"
            f"{target['displayName']} の"
            "追放処理に失敗しました。\n"
            "誰も追放されませんでした。"
        )

    display_name = target["displayName"]

    role_text = (
        "チンポスター"
        if role == "imposter"
        else "アナルー"
    )

    add_game_event(
        f"{display_name} が投票によって追放されました"
    )

    logger.info(
        "会議による追放: %s (%s)",
        display_name,
        target_user_id
    )

    return (
        "🗳️ 投票結果\n\n"
        f"{display_name} が追放されました。\n\n"
        f"{display_name} は\n"
        f"{role_text}でした。"
    )
