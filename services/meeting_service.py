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


def begin_meeting():
    if is_meeting_active():
        return None

    end_time = now_jst() + timedelta(minutes=5)

    clear_votes()
    start_meeting(end_time)

    try:
        add_game_event("緊急会議が開始されました")
    except Exception:
        logger.exception("会議開始履歴の記録に失敗しました。")

    logger.info("会議を開始しました")

    return end_time


def register_vote(user_id, target_user_id):
    if not is_meeting_active():
        return False

    user_id = str(user_id)
    target_user_id = str(target_user_id)

    voter = get_player_by_user_id(user_id)
    target = get_player_by_user_id(target_user_id)

    if not voter or voter["alive"] != "TRUE":
        return False

    if not target or target["alive"] != "TRUE":
        return False

    if user_id == target_user_id:
        return False

    result = set_vote(user_id, target_user_id)

    if result:
        logger.info(
            "投票登録: voter=%s target=%s",
            user_id,
            target_user_id,
        )

    return result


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


def finish_meeting():
    if not is_meeting_active():
        return "会議はすでに終了しています。"

    target_user_id = get_vote_result()

    stop_meeting()

    if not target_user_id:
        result_message = (
            "🗳️ 投票結果\n\n"
            "有効な投票がありませんでした。\n"
            "誰も追放されませんでした。"
        )

    elif target_user_id == "__SKIP__":
        result_message = (
            "🗳️ 投票結果\n\n"
            "最多得票が同数だったため、スキップになりました。\n"
            "誰も追放されませんでした。"
        )

    else:
        target = get_player_by_user_id(target_user_id)

        if not target:
            result_message = (
                "🗳️ 投票結果\n\n"
                "追放対象のプレイヤーを確認できませんでした。\n"
                "誰も追放されませんでした。"
            )

        elif target["alive"] != "TRUE":
            result_message = (
                "🗳️ 投票結果\n\n"
                f"{target['displayName']} はすでに死亡しています。\n"
                "誰も追放されませんでした。"
            )

        else:
            role = str(target.get("role", "")).lower()

            if role not in ("imposter", "crew"):
                result_message = (
                    "🗳️ 投票結果\n\n"
                    "追放対象の役職を確認できませんでした。\n"
                    "誰も追放されませんでした。"
                )

            else:
                killed = kill_player_by_user_id(target_user_id)

                if not killed:
                    result_message = (
                        "🗳️ 投票結果\n\n"
                        f"{target['displayName']} の追放処理に失敗しました。\n"
                        "誰も追放されませんでした。"
                    )

                else:
                    role_text = (
                        "チンポスター"
                        if role == "imposter"
                        else "アナルー"
                    )

                    result_message = (
                        "🗳️ 投票結果\n\n"
                        f"{target['displayName']} が追放されました。\n\n"
                        f"{target['displayName']} は\n"
                        f"{role_text}でした。"
                    )

                    logger.info(
                        "会議による追放: %s (%s)",
                        target["displayName"],
                        target_user_id,
                    )

    try:
        add_game_event("会議が終了しました")
    except Exception:
        logger.exception("会議終了履歴の記録に失敗しました。")

    if target_user_id and target_user_id != "__SKIP__":
        target = get_player_by_user_id(target_user_id)

        if target and target.get("alive") == "FALSE":
            try:
                add_game_event(
                    f"{target['displayName']} が投票で追放されました"
                )
            except Exception:
                logger.exception("追放履歴の記録に失敗しました。")

    logger.info("会議を終了しました")

    return result_message
