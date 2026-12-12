
import logging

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
    kill_player_by_user_id,
    get_player_by_user_id,
)

logger = logging.getLogger(__name__)


# =====================================
# 会議開始
# =====================================

def begin_meeting():
    """5分間の会議を開始する。"""

    if is_meeting_active():
        return None

    end_time = now_jst() + timedelta(minutes=5)

    clear_votes()
    start_meeting(end_time)

    logger.info("会議を開始しました")

    return end_time


# =====================================
# 投票登録
# =====================================

def register_vote(user_id, target_user_id):
    """LINEユーザーIDを使って投票を登録する。"""

    if not is_meeting_active():
        return False

    user_id = str(user_id)
    target_user_id = str(target_user_id)

    result = set_vote(user_id, target_user_id)

    if result:
        logger.info(
            "投票登録: voter=%s target=%s",
            user_id,
            target_user_id,
        )

    return result


# =====================================
# 会議終了時間確認
# =====================================

def meeting_expired():
    """会議の制限時間が終了したか確認する。"""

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
# 会議終了・投票集計
# =====================================

def finish_meeting():
    """投票を集計し、必要に応じて追放する。"""

    if not is_meeting_active():
        return "会議はすでに終了しています。"

    # 投票結果を取得
    target_user_id = get_vote_result()

    # 二重集計を防ぐため、最初に会議を終了する
    stop_meeting()

    # 有効な投票がなかった場合
    if not target_user_id:
        return (
            "🗳️ 投票結果\n\n"
            "有効な投票がありませんでした。\n"
            "誰も追放されませんでした。"
        )

    # 同票の場合はスキップ
    if target_user_id == "__SKIP__":
        return (
            "🗳️ 投票結果\n\n"
            "最多得票が同数だったため、スキップになりました。\n"
            "誰も追放されませんでした。"
        )

    # 追放対象をLINEユーザーIDで取得
    target = get_player_by_user_id(target_user_id)

    if not target:
        return (
            "🗳️ 投票結果\n\n"
            "追放対象のプレイヤーを確認できませんでした。\n"
            "誰も追放されませんでした。"
        )

    if target["alive"] != "TRUE":
        return (
            "🗳️ 投票結果\n\n"
            f"{target['displayName']} はすでに死亡しています。\n"
            "誰も追放されませんでした。"
        )

    # 追放対象の役職を取得
    role = str(target.get("role", "")).lower()

    if role not in ("imposter", "crew"):
        return (
            "🗳️ 投票結果\n\n"
            "追放対象の役職を確認できませんでした。\n"
            "誰も追放されませんでした。"
        )

    # LINEユーザーIDで追放処理
    killed = kill_player_by_user_id(target_user_id)

    if not killed:
        return (
            "🗳️ 投票結果\n\n"
            f"{target['displayName']} の追放処理に失敗しました。\n"
            "誰も追放されませんでした。"
        )

    if role == "imposter":
        role_text = "チンポスター"
    else:
        role_text = "アナルー"

    logger.info(
        "会議による追放: %s (%s)",
        target["displayName"],
        target_user_id,
    )

    return (
        "🗳️ 投票結果\n\n"
        f"{target['displayName']} が追放されました。\n\n"
        f"{target['displayName']} は\n"
        f"{role_text}でした。"
    )
