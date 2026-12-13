
import asyncio
import logging
from urllib.parse import parse_qs

from fastapi import FastAPI, Request, HTTPException
from linebot.models import (
    MessageEvent,
    TextMessage,
    PostbackEvent,
    FollowEvent,
    JoinEvent,
)

from config.line_client import (
    handler,
    reply_text,
    push_text,
    reply_flex,
    push_flex,
)

from config.settings import ADMIN_ID

from services.user_service import (
    save_user,
    join_user,
    leave_user,
    is_joined,
    get_all_users,
    get_lobby_users,
    get_display_name,
)

from services.game_service import (
    assign_roles,
    build_role_message,
)

from services.game_state_service import (
    get_value,
    set_value,
    set_total_tasks,
    set_completed_tasks,
    get_total_tasks,
    get_completed_tasks,
    now_jst,
    parse_jst,
    schedule_kill_notification,
    get_pending_kill_notification,
    clear_pending_kill_notification,
    get_game_events,
    add_game_event,
    stop_meeting,
    stop_sabotage,
)

from services.player_service import (
    clear_players,
    add_player,
    get_players,
    get_alive_players,
    get_player_by_user_id,
    kill_player_by_user_id,
    get_voted_players,
    build_alive_list,
)

from services.task_service import (
    assign_tasks,
    encode_tasks,
    get_player_tasks,
    get_task_progress,
    complete_task,
)

from services.meeting_service import (
    begin_meeting,
    register_vote,
    meeting_expired,
    finish_meeting,
)

from services.sabotage_service import (
    begin_sabotage_input,
    waiting_for_text,
    finish_input,
    activate_sabotage,
    resolve_sabotage,
    sabotage_failed,
)

from services.win_service import check_win_condition

from services.flex_message_service import (
    build_status,
    build_task_list,
    build_task_confirmation,
    build_player_selection,
    build_action_confirmation,
    build_settings,
    build_participants,
    build_role,
    build_rules,
    build_simple,
)

from services.rich_menu_service import (
    create_all_rich_menus,
    switch_to_common,
    switch_to_role,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

game_finishing = False


# =========================================================
# 共通処理
# =========================================================

def game_is_running():
    return str(get_value("status") or "").lower() == "running"


def get_group_id():
    return get_value("groupId")


def send_group_message(message):
    group_id = get_group_id()

    if not group_id:
        logger.warning("グループIDが保存されていません。")
        return False

    try:
        push_text(group_id, str(message))
        return True
    except Exception:
        logger.exception("グループへの送信に失敗しました。")
        return False


def send_group_flex(contents):
    group_id = get_group_id()

    if not group_id:
        logger.warning("グループIDが保存されていません。")
        return False

    try:
        push_flex(group_id, contents)
        return True
    except Exception:
        logger.exception("グループへのFlex送信に失敗しました。")
        return False


def reply_flex_safe(reply_token, contents):
    try:
        reply_flex(reply_token, contents)
        return True
    except Exception:
        logger.exception("Flex Messageの返信に失敗しました。")
        return False


def reply_text_safe(reply_token, message):
    try:
        reply_text(reply_token, str(message))
        return True
    except Exception:
        logger.exception("テキスト返信に失敗しました。")
        return False


def is_alive(user_id):
    player = get_player_by_user_id(user_id)

    return bool(
        player
        and str(player.get("alive", "")).upper() == "TRUE"
    )


def get_player_role(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return None

    return player.get("role")


def is_alive_imposter(user_id):
    return (
        is_alive(user_id)
        and get_player_role(user_id) == "imposter"
    )


def is_alive_crew(user_id):
    return (
        is_alive(user_id)
        and get_player_role(user_id) == "crew"
    )


def get_player_name(user_id):
    player = get_player_by_user_id(user_id)

    if player:
        return player.get("displayName", "プレイヤー")

    return get_display_name(user_id) or "プレイヤー"


def add_event(message):
    try:
        add_game_event(message)
    except Exception:
        logger.exception("イベント履歴の保存に失敗しました。")


def check_and_announce_win():
    if not game_is_running():
        return

    won, message = check_win_condition()

    if won and message:
        end_game(message)


def end_game(message):
    global game_finishing

    if not game_is_running() or game_finishing:
        return

    game_finishing = True

    try:
        set_value("status", "finished")
        stop_meeting()
        stop_sabotage()

        clear_pending_kill_notification()

        for player in get_players():
            try:
                switch_to_common(player["userId"])
            except Exception:
                logger.exception(
                    "リッチメニュー切り替え失敗: %s",
                    player.get("userId"),
                )

        add_event("ゲーム終了")
        send_group_message(message)

    finally:
        game_finishing = False


def parse_postback(data):
    parsed = parse_qs(data or "")
    return {
        key: values[0]
        for key, values in parsed.items()
        if values
    }


def require_game(reply_token):
    if game_is_running():
        return True

    reply_text_safe(
        reply_token,
        "現在ゲームは進行していません。",
    )
    return False


def require_alive_player(user_id, reply_token):
    if is_alive(user_id):
        return True

    reply_text_safe(
        reply_token,
        "この操作は生存しているプレイヤーのみ利用できます。",
    )
    return False


def require_imposter(user_id, reply_token):
    if is_alive_imposter(user_id):
        return True

    reply_text_safe(
        reply_token,
        "この操作は生存しているインポスターのみ利用できます。",
    )
    return False


def get_task_records(user_id):
    tasks = get_player_tasks(user_id)

    if not tasks:
        return []

    if isinstance(tasks, dict):
        tasks = tasks.get("items", [])

    if isinstance(tasks, str):
        import json
        try:
            tasks = json.loads(tasks)
        except Exception:
            return []

        if isinstance(tasks, dict):
            tasks = tasks.get("items", [])

    return tasks if isinstance(tasks, list) else []


# =========================================================
# ゲーム開始・終了
# =========================================================

def start_game(reply_token):
    if not ADMIN_ID:
        reply_text_safe(
            reply_token,
            "ADMIN_IDが設定されていません。",
        )
        return

    if game_is_running():
        reply_text_safe(
            reply_token,
            "すでにゲームが進行中です。",
        )
        return

    users = get_all_users()

    if len(users) < 3:
        reply_text_safe(
            reply_token,
            "ゲーム開始には最低3人の参加が必要です。",
        )
        return

    try:
        imposter_count = int(
            __import__("os").getenv("IMPOSTER_COUNT", "1")
        )
    except ValueError:
        imposter_count = 1

    if imposter_count < 1 or imposter_count >= len(users):
        reply_text_safe(
            reply_token,
            "インポスター人数の設定が不正です。",
        )
        return

    # タスクが登録されていることを先に確認する。
    task_check = assign_tasks()

    if not task_check:
        reply_text_safe(
            reply_token,
            "有効なタスクがありません。Supabaseのtasksテーブルを確認してください。",
        )
        return

    try:
        roles = assign_roles(users, imposter_count)
    except Exception as exc:
        logger.exception("役職の割り当てに失敗しました。")
        reply_text_safe(reply_token, f"ゲームを開始できませんでした: {exc}")
        return

    clear_players()

    total_tasks = 0

    try:
        for player in roles:
            player_tasks = assign_tasks()

            if not player_tasks:
                raise RuntimeError("タスクを割り当てられませんでした。")

            encoded_tasks = encode_tasks(player_tasks)

            add_player(
                player["userId"],
                player["displayName"],
                player["role"],
                encoded_tasks,
            )

            if player["role"] == "crew":
                total_tasks += len(player_tasks)

    except Exception:
        logger.exception("プレイヤー作成に失敗しました。")
        clear_players()
        reply_text_safe(
            reply_token,
            "プレイヤー情報の作成に失敗しました。ログを確認してください。",
        )
        return

    set_value("status", "running")
    set_value("imposterCount", imposter_count)
    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")
    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")
    set_value("pendingKillUserId", "")
    set_value("pendingKillNotifyAt", "")

    set_total_tasks(total_tasks)
    set_completed_tasks(0)

    add_event("ゲーム開始")

    saved_players = get_players()

    for player in saved_players:
        user_id = player["userId"]
        role = player["role"]

        try:
            role_message = build_role_message(
                player,
                saved_players,
            )

            player_tasks = get_player_tasks(user_id)

            from services.task_service import build_task_message

            task_message = build_task_message(player_tasks)

            push_text(
                user_id,
                role_message + "\n\n" + task_message,
            )

            switch_to_role(user_id, role)

        except Exception:
            logger.exception(
                "開始時の個人通知に失敗: %s",
                user_id,
            )

    send_group_message(
        "🎮 ゲーム開始！\n\n"
        f"参加人数: {len(saved_players)}人\n"
        f"インポスター: {imposter_count}人\n\n"
        "役職とタスクを個人チャットへ送信しました。\n"
        "操作はリッチメニューから行えます。"
    )

    reply_text_safe(
        reply_token,
        "ゲームを開始しました。",
    )


# =========================================================
# Flex Message表示
# =========================================================

def show_status(user_id, reply_token):
    players = get_players()
    events = get_game_events(3)
    voted_players = get_voted_players()

    progress = None

    if get_player_by_user_id(user_id):
        progress = get_task_progress(user_id)

    contents = build_status(
        players,
        events,
        voted_players,
        progress,
    )

    reply_flex_safe(reply_token, contents)


def show_settings(reply_token):
    reply_flex_safe(
        reply_token,
        build_settings(),
    )


def show_participants(reply_token):
    reply_flex_safe(
        reply_token,
        build_participants(get_lobby_users()),
    )


def show_role(user_id, reply_token):
    player = get_player_by_user_id(user_id)

    if not player:
        reply_text_safe(
            reply_token,
            "現在のゲームに参加していません。",
        )
        return

    players = get_players()

    allies = [
        p for p in players
        if p.get("role") == "imposter"
        and p.get("userId") != user_id
    ]

    try:
        contents = build_role(player, allies)
        reply_flex_safe(reply_token, contents)
    except Exception:
        logger.exception("役職Flexの作成に失敗しました。")

        role_name = (
            "インポスター"
            if player.get("role") == "imposter"
            else "クルー"
        )

        message = f"あなたの役職は「{role_name}」です。"

        if player.get("role") == "imposter":
            names = [p["displayName"] for p in allies]
            message += "\n仲間: " + (
                "、".join(names) if names else "あなたのみ"
            )

        reply_text_safe(reply_token, message)


def show_rules(reply_token):
    reply_flex_safe(
        reply_token,
        build_rules(),
    )


# =========================================================
# 会議・投票
# =========================================================

def start_meeting_for_player(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    from services.game_state_service import is_meeting_active

    if is_meeting_active():
        reply_text_safe(
            reply_token,
            "すでに会議中です。",
        )
        return

    end_time = begin_meeting()

    if not end_time:
        reply_text_safe(
            reply_token,
            "会議を開始できませんでした。",
        )
        return

    add_event("緊急会議が開始されました")

    send_group_message(
        "🚨 緊急会議\n\n"
        "投票を開始します。\n"
        "リッチメニューの「投票」から投票先を選んでください。\n\n"
        "制限時間: 5分"
    )

    reply_text_safe(
        reply_token,
        "会議を開始しました。5分以内に投票してください。",
    )


def show_vote_targets(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    from services.game_state_service import is_meeting_active

    if not is_meeting_active():
        reply_text_safe(
            reply_token,
            "現在、投票できる会議はありません。",
        )
        return

    targets = [
        p for p in get_alive_players()
        if p["userId"] != user_id
    ]

    if not targets:
        reply_text_safe(
            reply_token,
            "投票できる相手がいません。",
        )
        return

    reply_flex_safe(
        reply_token,
        build_player_selection(
            "投票する相手を選択",
            targets,
            "vote",
        ),
    )


def confirm_vote(user_id, target_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    from services.game_state_service import is_meeting_active

    if not is_meeting_active():
        reply_text_safe(
            reply_token,
            "会議が終了しているため投票できません。",
        )
        return

    target = get_player_by_user_id(target_id)

    if not target or not is_alive(target_id):
        reply_text_safe(
            reply_token,
            "投票先が見つからないか、すでに脱落しています。",
        )
        return

    if target_id == user_id:
        reply_text_safe(
            reply_token,
            "自分自身には投票できません。",
        )
        return

    reply_flex_safe(
        reply_token,
        build_action_confirmation(
            "vote",
            target_id,
            target["displayName"],
        ),
    )


def register_vote_action(user_id, target_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    from services.game_state_service import is_meeting_active

    if not is_meeting_active():
        reply_text_safe(
            reply_token,
            "会議が終了しているため投票できません。",
        )
        return

    target = get_player_by_user_id(target_id)

    if (
        not target
        or not is_alive(target_id)
        or target_id == user_id
    ):
        reply_text_safe(
            reply_token,
            "この投票先は選択できません。",
        )
        return

    register_vote(user_id, target_id)

    add_event(
        f"{get_player_name(user_id)}が投票しました"
    )

    reply_text_safe(
        reply_token,
        f"{target['displayName']}への投票を受け付けました。",
    )


# =========================================================
# タスク
# =========================================================

def show_tasks(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    if get_player_role(user_id) != "crew":
        reply_text_safe(
            reply_token,
            "インポスターはタスクを実行できません。",
        )
        return

    tasks = get_task_records(user_id)

    if not tasks:
        reply_text_safe(
            reply_token,
            "割り当てられたタスクがありません。",
        )
        return

    reply_flex_safe(
        reply_token,
        build_task_list(tasks),
    )


def select_task(user_id, task_number, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    if get_player_role(user_id) != "crew":
        reply_text_safe(
            reply_token,
            "インポスターはタスクを実行できません。",
        )
        return

    try:
        number = int(task_number)
    except (TypeError, ValueError):
        reply_text_safe(reply_token, "タスク番号が不正です。")
        return

    tasks = get_task_records(user_id)

    if number < 1 or number > len(tasks):
        reply_text_safe(reply_token, "そのタスクは存在しません。")
        return

    reply_flex_safe(
        reply_token,
        build_task_confirmation(tasks, number),
    )


def complete_task_action(user_id, task_number, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    if get_player_role(user_id) != "crew":
        reply_text_safe(
            reply_token,
            "インポスターはタスクを実行できません。",
        )
        return

    try:
        number = int(task_number)
    except (TypeError, ValueError):
        reply_text_safe(reply_token, "タスク番号が不正です。")
        return

    result = complete_task(user_id, number)

    if not result:
        reply_text_safe(
            reply_token,
            "タスクを完了できませんでした。すでに完了しているか、番号が不正です。",
        )
        return

    progress = get_task_progress(user_id)

    completed = get_completed_tasks()
    total = get_total_tasks()

    add_event(
        f"{get_player_name(user_id)}がタスクを完了しました"
    )

    reply_text_safe(
        reply_token,
        "✅ タスク完了！\n\n"
        f"個人進捗: {progress['completed']} / {progress['total']}\n"
        f"全体進捗: {completed} / {total}",
    )

    send_group_message(
        "📈 全体タスク進捗\n\n"
        f"{completed} / {total} 完了"
    )

    check_and_announce_win()


# =========================================================
# 殺害
# =========================================================

def show_kill_targets(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_imposter(user_id, reply_token):
        return

    if get_pending_kill_notification():
        reply_text_safe(
            reply_token,
            "現在、処理待ちの殺害アクションがあります。",
        )
        return

    targets = [
        p for p in get_alive_players()
        if p.get("role") == "crew"
    ]

    if not targets:
        reply_text_safe(
            reply_token,
            "選択できるクルーがいません。",
        )
        return

    reply_flex_safe(
        reply_token,
        build_player_selection(
            "対象を選択",
            targets,
            "kill",
        ),
    )


def confirm_kill(user_id, target_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_imposter(user_id, reply_token):
        return

    if get_pending_kill_notification():
        reply_text_safe(
            reply_token,
            "現在、処理待ちの殺害アクションがあります。",
        )
        return

    target = get_player_by_user_id(target_id)

    if (
        not target
        or not is_alive(target_id)
        or target.get("role") != "crew"
    ):
        reply_text_safe(
            reply_token,
            "この対象は選択できません。",
        )
        return

    reply_flex_safe(
        reply_token,
        build_action_confirmation(
            "kill",
            target_id,
            target["displayName"],
        ),
    )


def execute_kill(user_id, target_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_imposter(user_id, reply_token):
        return

    if get_pending_kill_notification():
        reply_text_safe(
            reply_token,
            "現在、処理待ちの殺害アクションがあります。",
        )
        return

    target = get_player_by_user_id(target_id)

    if (
        not target
        or not is_alive(target_id)
        or target.get("role") != "crew"
    ):
        reply_text_safe(
            reply_token,
            "この対象は選択できません。",
        )
        return

    # 5分後に脱落処理とグループ通知を行う。
    schedule_kill_notification(
        target_id,
        target["displayName"],
        user_id,
    )

    add_event("殺害アクションが実行されました")

    reply_text_safe(
        reply_token,
        "アクションを受け付けました。\n"
        "処理は5分後に反映されます。",
    )


def process_pending_kill():
    pending = get_pending_kill_notification()

    if not pending:
        return

    notify_at = pending.get("notifyAt")

    if not notify_at:
        return

    if now_jst() < notify_at:
        return

    target_id = pending.get("userId")
    display_name = pending.get("displayName")

    target = get_player_by_user_id(target_id)

    if target and is_alive(target_id):
        kill_player_by_user_id(target_id)

        add_event(f"{display_name}が脱落しました")

        send_group_message(
            "💀 プレイヤーが脱落しました。\n\n"
            f"{display_name}"
        )

    clear_pending_kill_notification()
    check_and_announce_win()


# =========================================================
# サボタージュ
# =========================================================

def begin_sabotage(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_imposter(user_id, reply_token):
        return

    from services.game_state_service import is_sabotage_active

    if is_sabotage_active():
        reply_text_safe(
            reply_token,
            "すでにサボタージュが発生しています。",
        )
        return

    begin_sabotage_input(user_id)

    reply_text_safe(
        reply_token,
        "サボタージュの内容をメッセージで入力してください。",
    )


def handle_sabotage_text(user_id, text, reply_token):
    if not waiting_for_text(user_id):
        return False

    if not game_is_running() or not is_alive_imposter(user_id):
        finish_input(user_id)
        reply_text_safe(
            reply_token,
            "現在この操作は実行できません。",
        )
        return True

    if not text.strip():
        reply_text_safe(
            reply_token,
            "サボタージュの内容を入力してください。",
        )
        return True

    finish_input(user_id)

    deadline = activate_sabotage(text.strip())

    if not deadline:
        reply_text_safe(
            reply_token,
            "サボタージュを開始できませんでした。",
        )
        return True

    add_event("サボタージュが発生しました")

    send_group_message(
        "🚨 サボタージュ発生\n\n"
        f"{text.strip()}\n\n"
        "クルーは2時間以内に対処してください。"
    )

    reply_text_safe(
        reply_token,
        "サボタージュをグループへ通知しました。",
    )

    return True


def resolve_sabotage_action(user_id, reply_token):
    if not require_game(reply_token):
        return

    if not require_alive_player(user_id, reply_token):
        return

    if get_player_role(user_id) != "crew":
        reply_text_safe(
            reply_token,
            "クルーのみ対処できます。",
        )
        return

    from services.game_state_service import (
        is_sabotage_active,
        get_value,
    )

    if not is_sabotage_active():
        reply_text_safe(
            reply_token,
            "現在、対処するサボタージュはありません。",
        )
        return

    sabotage_text = get_value("sabotageText")

    if not resolve_sabotage():
        reply_text_safe(
            reply_token,
            "サボタージュを解決できませんでした。",
        )
        return

    add_event("サボタージュが解決されました")

    send_group_message(
        "✅ サボタージュ解決\n\n"
        f"{sabotage_text}\n\n"
        "クルーが対処しました。"
    )

    reply_text_safe(
        reply_token,
        "サボタージュを解決しました。",
    )


# =========================================================
# Postback処理
# =========================================================

@handler.add(PostbackEvent)
def handle_postback(event):
    user_id = getattr(event.source, "user_id", None)

    if not user_id:
        return

    data = parse_postback(event.postback.data)
    action = data.get("action", "")
    target_id = data.get("target_id", "")
    task_number = data.get("task_number", "")

    logger.info(
        "POSTBACK: user=%s action=%s",
        user_id,
        action,
    )

    try:
        if action == "status":
            show_status(user_id, event.reply_token)

        elif action == "meeting":
            start_meeting_for_player(user_id, event.reply_token)

        elif action == "vote":
            show_vote_targets(user_id, event.reply_token)

        elif action == "vote_select":
            confirm_vote(
                user_id,
                target_id,
                event.reply_token,
            )

        elif action == "vote_confirm":
            register_vote_action(
                user_id,
                target_id,
                event.reply_token,
            )

        elif action == "task_list":
            show_tasks(user_id, event.reply_token)

        elif action == "task_select":
            select_task(
                user_id,
                task_number,
                event.reply_token,
            )

        elif action == "task_confirm":
            complete_task_action(
                user_id,
                task_number,
                event.reply_token,
            )

        elif action == "kill":
            show_kill_targets(user_id, event.reply_token)

        elif action == "kill_select":
            confirm_kill(
                user_id,
                target_id,
                event.reply_token,
            )

        elif action == "kill_confirm":
            execute_kill(
                user_id,
                target_id,
                event.reply_token,
            )

        elif action == "sabotage":
            begin_sabotage(user_id, event.reply_token)

        elif action == "resolve_sabotage":
            resolve_sabotage_action(
                user_id,
                event.reply_token,
            )

        elif action == "settings":
            show_settings(event.reply_token)

        elif action == "participants":
            show_participants(event.reply_token)

        elif action == "role":
            show_role(user_id, event.reply_token)

        elif action == "rules":
            show_rules(event.reply_token)

        elif action == "join":
            join_user(user_id)
            reply_text_safe(
                event.reply_token,
                "参加登録しました。",
            )

        elif action == "leave":
            if game_is_running():
                reply_text_safe(
                    event.reply_token,
                    "ゲーム中は離脱できません。",
                )
                return

            leave_user(user_id)
            reply_text_safe(
                event.reply_token,
                "参加を取り消しました。",
            )

        elif action == "start":
            if user_id != ADMIN_ID:
                reply_text_safe(
                    event.reply_token,
                    "ゲームを開始できるのは管理者のみです。",
                )
                return

            start_game(event.reply_token)

        elif action == "end":
            if user_id != ADMIN_ID:
                reply_text_safe(
                    event.reply_token,
                    "ゲームを終了できるのは管理者のみです。",
                )
                return

            if not game_is_running():
                reply_text_safe(
                    event.reply_token,
                    "ゲームは進行していません。",
                )
                return

            end_game("🏁 管理者によってゲームが終了しました。")
            reply_text_safe(
                event.reply_token,
                "ゲームを終了しました。",
            )

        elif action == "common_menu":
            switch_to_common(user_id)
            reply_text_safe(
                event.reply_token,
                "メインメニューに切り替えました。",
            )

        elif action == "role_menu":
            if not game_is_running():
                reply_text_safe(
                    event.reply_token,
                    "ゲーム中のみ役職別メニューを利用できます。",
                )
                return

            role = get_player_role(user_id)

            if role:
                switch_to_role(user_id, role)
                reply_text_safe(
                    event.reply_token,
                    "役職別メニューに切り替えました。",
                )
            else:
                reply_text_safe(
                    event.reply_token,
                    "現在のゲームに参加していません。",
                )

        else:
            reply_text_safe(
                event.reply_token,
                "この操作はまだ対応していません。",
            )

    except Exception:
        logger.exception("Postback処理に失敗しました。")
        reply_text_safe(
            event.reply_token,
            "処理中にエラーが発生しました。ログを確認してください。",
        )


# =========================================================
# LINEメッセージ処理
# =========================================================

def get_source_id(source):
    group_id = getattr(source, "group_id", None)
    room_id = getattr(source, "room_id", None)

    return group_id or room_id


@handler.add(FollowEvent)
def handle_follow(event):
    user_id = event.source.user_id

    try:
        save_user(user_id)
        switch_to_common(user_id)
    except Exception:
        logger.exception("友だち追加処理に失敗しました。")

    reply_text_safe(
        event.reply_token,
        "Among Gayへようこそ！\n\n"
        "ゲームへの参加・設定はメニューから行えます。",
    )


@handler.add(JoinEvent)
def handle_join(event):
    source_id = get_source_id(event.source)

    if source_id:
        set_value("groupId", source_id)

    logger.info("Botがグループに参加しました: %s", source_id)


@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = getattr(event.source, "user_id", None)
    text = (event.message.text or "").strip()
    source_id = get_source_id(event.source)

    if not user_id:
        return

    if source_id:
        set_value("groupId", source_id)

    try:
        save_user(user_id)

        # サボタージュの説明入力待ちを優先する。
        if waiting_for_text(user_id):
            handle_sabotage_text(
                user_id,
                text,
                event.reply_token,
            )
            return

        # 旧コマンドとの互換性を最低限残す。
        if text in ("ヘルプ", "help", "こんにちは"):
            reply_text_safe(
                event.reply_token,
                "操作はリッチメニューから行えます。\n\n"
                "メインメニュー: 状況・会議・投票・設定\n"
                "クルーメニュー: タスク・対処完了\n"
                "インポスターメニュー: 殺害・サボタージュ",
            )
            return

        if text == "開始":
            if user_id != ADMIN_ID:
                reply_text_safe(
                    event.reply_token,
                    "ゲームを開始できるのは管理者のみです。",
                )
                return

            start_game(event.reply_token)
            return

        if text == "終了":
            if user_id != ADMIN_ID:
                reply_text_safe(
                    event.reply_token,
                    "ゲームを終了できるのは管理者のみです。",
                )
                return

            end_game("🏁 管理者によってゲームが終了しました。")
            reply_text_safe(
                event.reply_token,
                "ゲームを終了しました。",
            )
            return

        if text == "参加":
            join_user(user_id)
            reply_text_safe(
                event.reply_token,
                "参加登録しました。",
            )
            return

        if text == "離脱":
            if game_is_running():
                reply_text_safe(
                    event.reply_token,
                    "ゲーム中は離脱できません。",
                )
                return

            leave_user(user_id)
            reply_text_safe(
                event.reply_token,
                "参加を取り消しました。",
            )
            return

    except Exception:
        logger.exception("LINEメッセージ処理に失敗しました。")
        reply_text_safe(
            event.reply_token,
            "処理中にエラーが発生しました。",
        )


# =========================================================
# タイマー監視
# =========================================================

async def timer_monitor():
    while True:
        try:
            if game_is_running():
                process_pending_kill()

                if meeting_expired():
                    result = finish_meeting()

                    if isinstance(result, dict):
                        message = result.get(
                            "message",
                            "投票が終了しました。",
                        )
                    else:
                        message = str(result)

                    send_group_message(message)
                    add_event("会議が終了しました")
                    check_and_announce_win()

                if game_is_running() and sabotage_failed():
                    resolve_sabotage()

                    end_game(
                        "💀 IMPOSTOR WIN\n\n"
                        "サボタージュの制限時間を超過しました。\n"
                        "クルーが制限時間内に対処できなかったため、"
                        "インポスターの勝利です。"
                    )

        except Exception:
            logger.exception("タイマー監視中にエラーが発生しました。")

        await asyncio.sleep(10)


@app.on_event("startup")
async def startup_event():
    app.state.timer_task = asyncio.create_task(timer_monitor())

    # Rich Menuが未作成の場合に備え、作成処理を試みる。
    try:
        create_all_rich_menus()
    except Exception:
        logger.exception(
            "Rich Menuの作成に失敗しました。画像・LINE設定を確認してください。"
        )


@app.on_event("shutdown")
async def shutdown_event():
    task = getattr(app.state, "timer_task", None)

    if task:
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass


# =========================================================
# FastAPI
# =========================================================

@app.get("/")
def root():
    return {"status": "ok"}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "game_running": game_is_running(),
    }


@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get("X-Line-Signature")
    body = await request.body()

    try:
        handler.handle(
            body.decode("utf-8"),
            signature,
        )
    except Exception as exc:
        logger.exception("LINE webhookの処理に失敗しました。")
        raise HTTPException(
            status_code=400,
            detail="Webhook processing failed",
        ) from exc

    return "OK"
