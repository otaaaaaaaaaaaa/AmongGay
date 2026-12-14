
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
    get_players,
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
    """

    if is_meeting_active():
        return False

    if len(get_alive_players()) < 2:
        return False

    clear_votes()

    end_time = (
        now_jst()
        + timedelta(minutes=MEETING_DURATION_MINUTES)
    )

    success = start_meeting(end_time)

    if not success:
        return False

    # add_game_eventは引数を1つだけ受け取る
    add_game_event("会議が開始されました。")

    logger.info("会議を開始しました。終了予定時刻: %s", end_time)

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
        target_id,
    )

    if not result:
        return False

    # add_game_eventは引数を1つだけ受け取る
    add_game_event("投票が行われました。")

    logger.info(
        "投票登録: voter=%s target=%s",
        voter_id,
        target_id,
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
# 投票結果の文章作成
# =====================================

def build_vote_result_message(vote_result, players):
    """
    投票数と追放結果をグループ通知用の文章にする。
    """

    votes = vote_result.get("votes", {})

    player_names = {
        str(player.get("userId")): player.get(
            "displayName",
            "不明なプレイヤー",
        )
        for player in players
    }

    lines = ["【投票結果】", ""]

    if votes:
        for user_id, count in sorted(
            votes.items(),
            key=lambda item: (-item[1], player_names.get(item[0], "")),
        ):
            name = player_names.get(
                str(user_id),
                "不明なプレイヤー",
            )

            lines.append(f"・{name}：{count}票")
    else:
        lines.append("投票はありませんでした。")

    return "\n".join(lines)


# =====================================
# 会議終了
# =====================================

def finish_meeting():
    """
    投票結果を集計し、追放者の役職を含めて結果を返す。
    """

    if not is_meeting_active():
        return {
            "finished": False,
            "message": "会議は進行していません。",
            "ejected": None,
        }

    # 追放処理より先に全プレイヤー情報を取得
    players = get_players()

    vote_result = get_vote_result()

    target_id = vote_result.get("target_user_id")
    is_tie = vote_result.get("is_tie", False)

    # 投票数の表示を作成
    message = build_vote_result_message(
        vote_result,
        players,
    )

    message += "\n\n"

    ejected = None

    # ---------------------------------
    # 同票
    # ---------------------------------

    if is_tie:
        message += (
            "【追放結果】\n"
            "投票が同数だったため、追放者はいません。"
        )

    # ---------------------------------
    # 投票なし
    # ---------------------------------

    elif not target_id:
        message += (
            "【追放結果】\n"
            "投票がなかったため、追放者はいません。"
        )

    # ---------------------------------
    # 追放処理
    # ---------------------------------

    else:
        ejected = kill_player_by_user_id(target_id)

        if ejected:
            display_name = ejected.get(
                "displayName",
                "不明なプレイヤー",
            )

            role = ejected.get("role")

            if role == "imposter":
                role_text = "チンポスター"
            elif role == "crew":
                role_text = "アナルー"
            else:
                role_text = "不明"

            message += (
                "【追放結果】\n"
                f"{display_name}が追放されました。\n\n"
                "【正体公開】\n"
                f"{display_name}の正体は……\n"
                f"「{role_text}」でした！"
            )

            add_game_event(
                f"{display_name}が追放されました。正体：{role_text}"
            )

            logger.info(
                "追放成功: user=%s name=%s role=%s",
                target_id,
                display_name,
                role_text,
            )

        else:
            message += (
                "【追放結果】\n"
                "追放処理に失敗しました。"
            )

            logger.error(
                "追放処理失敗: target=%s",
                target_id,
            )

    # ---------------------------------
    # 会議終了
    # ---------------------------------

    stop_meeting()

    add_game_event("会議が終了しました。")

    logger.info("会議を終了しました。")

    return {
        "finished": True,
        "message": message,
        "ejected": ejected,
        "vote_result": vote_result,
    }
