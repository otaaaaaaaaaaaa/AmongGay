
import asyncio
import json
import logging
from datetime import timedelta
from urllib.parse import parse_qs

from fastapi import FastAPI, Request, HTTPException
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent,
    PostbackEvent,
    TextMessage,
)

from config.line_client import (
    handler,
    reply_text,
    push_text,
    reply_flex,
    push_flex,
    line_bot_api,
)
from config.settings import ADMIN_ID

from services.user_service import (
    save_user,
    get_all_users,
    get_display_name,
    join_user,
    leave_user,
    is_joined,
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
    add_game_event,
    get_game_events,
    schedule_kill_notification,
    get_pending_kill_notification,
    clear_pending_kill_notification,
    is_meeting_active,
    stop_meeting,
    is_sabotage_active,
    stop_sabotage,
)

from services.player_service import (
    clear_players,
    add_player,
    get_players,
    get_alive_players,
    get_player_by_user_id,
    kill_player_by_user_id,
    set_vote,
    clear_votes,
    get_voted_players,
    get_role_text,
)

from services.task_service import (
    assign_tasks,
    encode_tasks,
    get_player_tasks,
    get_completed_count,
    get_completed_task_numbers,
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
    clear_waiting_users,
)

from services.win_service import (
    check_win_condition,
)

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
    switch_to_common,
    switch_to_role,
)

logger = logging.getLogger(__name__)

app = FastAPI()

# --------------------------------------------------
# メモリ上の一時状態
# --------------------------------------------------

waiting_task_users = set()
waiting_sabotage_users = set()


# --------------------------------------------------
# 共通処理
# --------------------------------------------------

def game_is_running():
    return str(get_value("gameRunning")).upper() == "TRUE"


def get_group_id():
    return get_value("groupId")


def send_group_message(message):
    group_id = get_group_id()

    if not group_id:
        logger.warning("通知先グループが設定されていません。")
        return False

    try:
        push_text(group_id, message)
        return True
    except Exception:
        logger.exception("グループへの通知に失敗しました。")
        return False


def reply_message(event, message):
    reply_text(event.reply_token, message)


def reply_flex_message(event, message):
    reply_flex(event.reply_token, message)


def push_flex_message(user_id, message):
    push_flex(user_id, message)


def is_alive(player):
    return (
        player is not None
        and str(player.get("alive", "FALSE")).upper() == "TRUE"
    )


def is_imposter(player):
    return player is not None and player.get("role") == "imposter"


def is_crew(player):
    return player is not None and player.get("role") == "crew"


def get_player_name(user_id):
    player = get_player_by_user_id(user_id)

    if player:
        return player.get("displayName", "Unknown")

    return get_display_name(user_id) or "Unknown"


def notify_win_if_needed():
    if not game_is_running():
        return False

    players = get_players()

    if not players:
        return False

    won, message = check_win_condition()

    if won:
        end_game(message)
        return True

    return False


def get_task_records(user_id):
    """
    task_serviceの返却形式に依存しすぎないよう、
    dict形式・文字列形式の両方を扱う。
    """
    tasks = get_player_tasks(user_id)
    completed = get_completed_task_numbers(user_id)

    result = []

    for index, task in enumerate(tasks, start=1):
        if isinstance(task, dict):
            number = int(task.get("number", index))
            name = str(task.get("name", task.get("task", "タスク")))
            is_done = bool(task.get("completed", False))
        else:
            number = index
            name = str(task)
            is_done = False

        if number in completed:
            is_done = True

        result.append({
            "number": number,
            "name": name,
            "completed": is_done,
        })

    return result


def get_task_progress_text(user_id):
    tasks = get_task_records(user_id)

    total = len(tasks)
    completed = sum(1 for task in tasks if task["completed"])

    global_total = get_total_tasks()
    global_completed = get_completed_tasks()

    return (
        f"個人：{completed}/{total} 件完了\n"
        f"全体：{global_completed}/{global_total} 件完了"
    )


def record_event(message):
    try:
        add_game_event(message)
    except Exception:
        logger.exception("イベント履歴の保存に失敗しました。")


# --------------------------------------------------
# ゲーム開始・終了
# --------------------------------------------------

def start_game():
    if game_is_running():
        return False, "すでにゲームが進行中です。"

    users = get_all_users()

    participants = []

    for user in users:
        user_id = user.get("user_id") or user.get("userId")
        display_name = user.get("display_name") or user.get("displayName")

        if user_id and display_name:
            participants.append({
                "userId": str(user_id),
                "displayName": str(display_name),
            })

    if len(participants) < 3:
        return False, "ゲーム開始には3人以上の参加者が必要です。"

    # 役職を割り当てる
    roles = assign_roles(participants)

    if not roles:
        return False, "役職の割り当てに失敗しました。"

    clear_players()

    total_task_count = 0

    for player in roles:
        user_id = str(player["userId"])
        display_name = player["displayName"]
        role = player["role"]

        tasks = assign_tasks()

        # チンポスターのタスクは個人用の偽タスク
        task_data = [
            {
                "number": index,
                "name": task,
                "completed": False,
            }
            for index, task in enumerate(tasks, start=1)
        ]

        if role == "crew":
            total_task_count += len(task_data)

        add_player(
            user_id,
            display_name,
            role,
            encode_tasks(task_data),
        )

    set_total_tasks(total_task_count)
    set_completed_tasks(0)

    set_value("gameRunning", "TRUE")
    set_value("meetingActive", "FALSE")
    set_value("sabotageActive", "FALSE")

    clear_pending_kill_notification()
    clear_votes()
    clear_waiting_users()

    waiting_task_users.clear()
    waiting_sabotage_users.clear()

    record_event("ゲームが開始されました。")

    # 各プレイヤーに役職を個別通知
    for player in roles:
        user_id = str(player["userId"])
        role = player["role"]

        role_message = build_role_message(
            role,
            roles,
            user_id,
        )

        try:
            push_text(user_id, role_message)
        except Exception:
            logger.exception(
                "役職通知に失敗しました: %s",
                user_id,
            )

        try:
            switch_to_role(user_id, role)
        except Exception:
            logger.exception(
                "リッチメニュー切り替えに失敗しました: %s",
                user_id,
            )

        # タスク一覧を個別送信
        if role == "crew":
            try:
                push_flex_message(
                    user_id,
                    build_task_list(get_task_records(user_id)),
                )
            except Exception:
                logger.exception("タスク通知に失敗しました。")

    send_group_message(
        "🎮 ゲーム開始！\n\n"
        f"参加人数：{len(roles)}人\n"
        "各自、LINEに届いた役職を確認してください。"
    )

    return True, "ゲームを開始しました。"


def end_game(message="ゲームが終了しました。"):
    if not game_is_running():
        return False

    set_value("gameRunning", "FALSE")

    clear_pending_kill_notification()
    stop_meeting()
    stop_sabotage()
    clear_votes()
    clear_waiting_users()

    waiting_task_users.clear()
    waiting_sabotage_users.clear()

    record_event("ゲームが終了しました。")

    # 全員のメニューを共通メニューに戻す
    for player in get_players():
        user_id = player.get("userId")

        if not user_id:
            continue

        try:
            switch_to_common(user_id)
        except Exception:
            logger.exception("共通メニューへの切り替えに失敗しました。")

    send_group_message(message)

    return True


# --------------------------------------------------
# 状況表示
# --------------------------------------------------

def show_status(event, user_id):
    if not game_is_running():
        reply_message(event, "現在ゲームは進行していません。")
        return

    players = get_players()
    events = get_game_events(3)
    voted_players = get_voted_players()

    progress = get_task_progress_text(user_id)

    message = build_status(
        players,
        events,
        voted_players,
        progress,
    )

    reply_flex_message(event, message)


# --------------------------------------------------
# タスク
# --------------------------------------------------

def show_task_list(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    player = get_player_by_user_id(user_id)

    if not is_alive(player):
        reply_message(event, "脱落したプレイヤーはタスクを実行できません。")
        return

    if is_imposter(player):
        # チンポスターの偽タスクも表示する
        pass
    elif not is_crew(player):
        reply_message(event, "役職を確認できません。")
        return

    tasks = get_task_records(user_id)

    reply_flex_message(
        event,
        build_task_list(tasks),
    )


def select_task(event, user_id, task_number):
    if not game_is_running():
        reply_message(event, "ゲームは終了しています。")
        return

    player = get_player_by_user_id(user_id)

    if not is_alive(player):
        reply_message(event, "脱落したプレイヤーは操作できません。")
        return

    tasks = get_task_records(user_id)

    selected = next(
        (
            task for task in tasks
            if task["number"] == task_number
        ),
        None,
    )

    if not selected:
        reply_message(event, "そのタスクは見つかりません。")
        return

    if selected["completed"]:
        reply_message(event, "このタスクはすでに完了しています。")
        return

    reply_flex_message(
        event,
        build_task_confirmation(
            task_number,
            selected["name"],
        ),
    )


def confirm_task(event, user_id, task_number):
    if not game_is_running():
        reply_message(event, "ゲームは終了しています。")
        return

    player = get_player_by_user_id(user_id)

    if not is_alive(player):
        reply_message(event, "脱落したプレイヤーは操作できません。")
        return

    tasks = get_task_records(user_id)

    selected = next(
        (
            task for task in tasks
            if task["number"] == task_number
        ),
        None,
    )

    if not selected:
        reply_message(event, "タスクが見つかりません。")
        return

    if selected["completed"]:
        reply_message(event, "このタスクはすでに完了しています。")
        return

    # サービス側でタスク完了処理
    result = complete_task(user_id, task_number)

    if not result:
        reply_message(event, "タスクを完了できませんでした。")
        return

    reply_text(
        event.reply_token,
        "✅ タスク完了！\n\n" + get_task_progress_text(user_id),
    )

    notify_win_if_needed()


# --------------------------------------------------
# 殺害
# --------------------------------------------------

def show_kill_targets(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    actor = get_player_by_user_id(user_id)

    if not is_alive(actor) or not is_imposter(actor):
        reply_message(event, "この操作は生存中のチンポスターのみ使用できます。")
        return

    if get_pending_kill_notification():
        reply_message(event, "現在、通知待ちの処理があります。")
        return

    targets = [
        player
        for player in get_alive_players()
        if player.get("role") == "crew"
    ]

    reply_flex_message(
        event,
        build_player_selection(
            "対象プレイヤーを選択",
            targets,
            "kill",
        ),
    )


def select_kill_target(event, user_id, target_id):
    actor = get_player_by_user_id(user_id)
    target = get_player_by_user_id(target_id)

    if not game_is_running():
        reply_message(event, "ゲームは終了しています。")
        return

    if not is_alive(actor) or not is_imposter(actor):
        reply_message(event, "この操作は生存中のチンポスターのみ使用できます。")
        return

    if not is_alive(target) or not is_crew(target):
        reply_message(event, "対象プレイヤーを選択できません。")
        return

    if get_pending_kill_notification():
        reply_message(event, "現在、通知待ちの処理があります。")
        return

    reply_flex_message(
        event,
        build_action_confirmation(
            "操作の確認",
            f"{target.get('displayName', '対象プレイヤー')}を対象にしますか？",
            "kill",
            target_id,
        ),
    )


def confirm_kill(event, user_id, target_id):
    actor = get_player_by_user_id(user_id)
    target = get_player_by_user_id(target_id)

    if not game_is_running():
        reply_message(event, "ゲームは終了しています。")
        return

    if not is_alive(actor) or not is_imposter(actor):
        reply_message(event, "この操作は生存中のチンポスターのみ使用できます。")
        return

    if not is_alive(target) or not is_crew(target):
        reply_message(event, "対象プレイヤーは選択できません。")
        return

    if get_pending_kill_notification():
        reply_message(event, "現在、通知待ちの処理があります。")
        return

    success = kill_player_by_user_id(target_id)

    if not success:
        reply_message(event, "対象プレイヤーの状態を変更できませんでした。")
        return

    # 5分後にグループへ通知
    schedule_kill_notification(
        target_id,
        target.get("displayName", "Unknown"),
        user_id,
    )

    record_event(
        f"{target.get('displayName', 'プレイヤー')}に関する処理が実行されました。"
    )

    reply_text(
        event.reply_token,
        "操作を受け付けました。",
    )

    notify_win_if_needed()


# --------------------------------------------------
# 会議・投票
# --------------------------------------------------

def start_meeting_action(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    player = get_player_by_user_id(user_id)

    if not is_alive(player):
        reply_message(event, "脱落したプレイヤーは会議を開始できません。")
        return

    if is_meeting_active():
        reply_message(event, "すでに会議中です。")
        return

    begin_meeting()

    record_event("会議が開始されました。")

    send_group_message(
        "📢 会議開始！\n\n"
        "会議時間は5分です。\n"
        "メニューの「投票」から投票してください。"
    )

    reply_message(event, "会議を開始しました。")


def show_vote_targets(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    if not is_meeting_active():
        reply_message(event, "現在会議中ではありません。")
        return

    voter = get_player_by_user_id(user_id)

    if not is_alive(voter):
        reply_message(event, "脱落したプレイヤーは投票できません。")
        return

    targets = [
        player
        for player in get_alive_players()
        if player.get("userId") != user_id
    ]

    reply_flex_message(
        event,
        build_player_selection(
            "投票先を選択",
            targets,
            "vote",
        ),
    )


def select_vote_target(event, user_id, target_id):
    if not game_is_running() or not is_meeting_active():
        reply_message(event, "現在投票できません。")
        return

    voter = get_player_by_user_id(user_id)
    target = get_player_by_user_id(target_id)

    if not is_alive(voter):
        reply_message(event, "脱落したプレイヤーは投票できません。")
        return

    if not is_alive(target) or target_id == user_id:
        reply_message(event, "そのプレイヤーには投票できません。")
        return

    reply_flex_message(
        event,
        build_action_confirmation(
            "投票確認",
            f"{target.get('displayName', '対象プレイヤー')}に投票しますか？",
            "vote",
            target_id,
        ),
    )


def confirm_vote(event, user_id, target_id):
    if not game_is_running() or not is_meeting_active():
        reply_message(event, "投票時間が終了しています。")
        return

    voter = get_player_by_user_id(user_id)
    target = get_player_by_user_id(target_id)

    if not is_alive(voter):
        reply_message(event, "脱落したプレイヤーは投票できません。")
        return

    if not is_alive(target) or target_id == user_id:
        reply_message(event, "そのプレイヤーには投票できません。")
        return

    # user_idで投票者を識別し、target_idで投票先を保存
    register_vote(user_id, target_id)

    reply_text(event.reply_token, "投票を受け付けました。")

    record_event(
        f"{voter.get('displayName', 'プレイヤー')}が投票しました。"
    )


# --------------------------------------------------
# サボタージュ
# --------------------------------------------------

def begin_sabotage(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    player = get_player_by_user_id(user_id)

    if not is_alive(player) or not is_imposter(player):
        reply_message(event, "生存中のチンポスターのみ使用できます。")
        return

    if is_sabotage_active():
        reply_message(event, "すでにサボタージュが発生しています。")
        return

    begin_sabotage_input(user_id)
    waiting_sabotage_users.add(user_id)

    reply_message(
        event,
        "サボタージュの内容をテキストで送信してください。",
    )


def handle_sabotage_text(event, user_id, text):
    if user_id not in waiting_sabotage_users:
        return False

    player = get_player_by_user_id(user_id)

    waiting_sabotage_users.discard(user_id)
    finish_input(user_id)

    if not game_is_running():
        reply_message(event, "ゲームは終了しています。")
        return True

    if not is_alive(player) or not is_imposter(player):
        reply_message(event, "サボタージュを実行できません。")
        return True

    if not text.strip():
        reply_message(event, "内容が空です。もう一度操作してください。")
        return True

    deadline = activate_sabotage(text.strip())

    record_event("サボタージュが発生しました。")

    send_group_message(
        "🚨 サボタージュ発生！\n\n"
        f"{text.strip()}\n\n"
        "アナルーは2時間以内に対処してください。"
    )

    reply_message(event, "サボタージュを送信しました。")

    return True


def resolve_sabotage_action(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ使用できます。")
        return

    player = get_player_by_user_id(user_id)

    if not is_crew(player):
        reply_message(event, "アナルーのみ対処できます。")
        return

    if not is_sabotage_active():
        reply_message(event, "現在対処が必要なサボタージュはありません。")
        return

    resolve_sabotage()

    record_event("サボタージュが対処されました。")

    send_group_message(
        "✅ サボタージュが対処されました！"
    )

    reply_message(event, "対処完了！")


# --------------------------------------------------
# 設定メニュー
# --------------------------------------------------

def show_settings(event):
    reply_flex_message(event, build_settings())


def show_participants(event):
    if not game_is_running():
        reply_message(event, "現在ゲームは進行していません。")
        return

    reply_flex_message(
        event,
        build_participants(get_players()),
    )


def show_my_role(event, user_id):
    player = get_player_by_user_id(user_id)

    if not game_is_running() or not player:
        reply_message(event, "役職を確認できません。")
        return

    allies = []

    if is_imposter(player):
        allies = [
            p.get("displayName", "Unknown")
            for p in get_players()
            if is_imposter(p) and p.get("userId") != user_id
        ]

    reply_flex_message(
        event,
        build_role(player.get("role"), allies),
    )


def join_action(event, user_id):
    save_user(user_id)

    result = join_user(user_id)

    if result:
        reply_message(event, "参加登録しました。")
    else:
        reply_message(event, "すでに参加登録されています。")


def leave_action(event, user_id):
    if game_is_running():
        reply_message(event, "ゲーム中は離脱できません。")
        return

    result = leave_user(user_id)

    if result:
        reply_message(event, "参加登録を解除しました。")
    else:
        reply_message(event, "参加登録されていません。")


def admin_start(event, user_id):
    if ADMIN_ID and user_id != ADMIN_ID:
        reply_message(event, "管理者のみ実行できます。")
        return

    success, message = start_game()
    reply_message(event, message)


def admin_end(event, user_id):
    if ADMIN_ID and user_id != ADMIN_ID:
        reply_message(event, "管理者のみ実行できます。")
        return

    if end_game("ゲームが終了しました。"):
        reply_message(event, "ゲームを終了しました。")
    else:
        reply_message(event, "ゲームは進行していません。")


# --------------------------------------------------
# メニュー切り替え
# --------------------------------------------------

def switch_common_menu(event, user_id):
    try:
        switch_to_common(user_id)
        reply_message(event, "共通メニューに切り替えました。")
    except Exception:
        logger.exception("メニュー切り替えに失敗しました。")
        reply_message(event, "メニュー切り替えに失敗しました。")


def switch_role_menu(event, user_id):
    if not game_is_running():
        reply_message(event, "ゲーム中のみ役職別メニューを使用できます。")
        return

    player = get_player_by_user_id(user_id)

    if not player:
        reply_message(event, "プレイヤー情報がありません。")
        return

    try:
        switch_to_role(user_id, player.get("role"))
        reply_message(event, "役職別メニューに切り替えました。")
    except Exception:
        logger.exception("メニュー切り替えに失敗しました。")
        reply_message(event, "メニュー切り替えに失敗しました。")


# --------------------------------------------------
# Postback処理
# --------------------------------------------------

def parse_postback_data(data):
    parsed = parse_qs(data, keep_blank_values=True)

    result = {}

    for key, values in parsed.items():
        result[key] = values[0] if values else ""

    return result


def handle_postback(event):
    user_id = getattr(event.source, "user_id", None)

    if not user_id:
        return

    data = parse_postback_data(event.postback.data)
    action = data.get("action", "")

    try:
        if action == "status":
            show_status(event, user_id)

        elif action == "settings":
            show_settings(event)

        elif action == "participants":
            show_participants(event)

        elif action == "my_role":
            show_my_role(event, user_id)

        elif action == "rules":
            reply_flex_message(event, build_rules())

        elif action == "join":
            join_action(event, user_id)

        elif action == "leave":
            leave_action(event, user_id)

        elif action == "start":
            admin_start(event, user_id)

        elif action == "end":
            admin_end(event, user_id)

        elif action == "meeting":
            start_meeting_action(event, user_id)

        elif action == "vote":
            show_vote_targets(event, user_id)

        elif action == "vote_select":
            target_id = data.get("target_id")
            select_vote_target(event, user_id, target_id)

        elif action == "vote_confirm":
            target_id = data.get("target_id")
            confirm_vote(event, user_id, target_id)

        elif action == "task_list":
            show_task_list(event, user_id)

        elif action == "task_select":
            number = int(data.get("task_number", "0"))
            select_task(event, user_id, number)

        elif action == "task_complete":
            number = int(data.get("task_number", "0"))
            confirm_task(event, user_id, number)

        elif action == "kill":
            show_kill_targets(event, user_id)

        elif action == "kill_select":
            target_id = data.get("target_id")
            select_kill_target(event, user_id, target_id)

        elif action == "kill_confirm":
            target_id = data.get("target_id")
            confirm_kill(event, user_id, target_id)

        elif action == "sabotage":
            begin_sabotage(event, user_id)

        elif action == "resolve_sabotage":
            resolve_sabotage_action(event, user_id)

        elif action == "common_menu":
            switch_common_menu(event, user_id)

        elif action == "role_menu":
            switch_role_menu(event, user_id)

        elif action == "cancel":
            reply_message(event, "操作をキャンセルしました。")

        else:
            reply_message(event, "不明な操作です。")

    except Exception:
        logger.exception(
            "Postback処理に失敗しました: action=%s",
            action,
        )

        try:
            reply_message(
                event,
                "処理中にエラーが発生しました。管理者にログを確認してもらってください。",
            )
        except Exception:
            logger.exception("エラー通知にも失敗しました。")


@handler.add(PostbackEvent)
def postback_handler(event):
    handle_postback(event)


# --------------------------------------------------
# メッセージ処理
# --------------------------------------------------

def is_bot_mentioned(event):
    source = event.source

    if not (
        getattr(source, "group_id", None)
        or getattr(source, "room_id", None)
    ):
        return True

    mention = getattr(event.message, "mention", None)
    mentionees = getattr(mention, "mentionees", []) if mention else []

    if not mentionees:
        return False

    try:
        bot_user_id = line_bot_api.get_bot_info().user_id
    except Exception:
        logger.exception("Bot情報の取得に失敗しました。")
        return False

    for mentionee in mentionees:
        if isinstance(mentionee, dict):
            mentioned_user_id = (
                mentionee.get("userId")
                or mentionee.get("user_id")
            )
            is_self = mentionee.get("is_self", False)
        else:
            mentioned_user_id = (
                getattr(mentionee, "user_id", None)
                or getattr(mentionee, "userId", None)
            )
            is_self = getattr(mentionee, "is_self", False)

        if is_self or mentioned_user_id == bot_user_id:
            return True

    return False


@handler.add(MessageEvent, message=TextMessage)
def message_handler(event):
    user_id = getattr(event.source, "user_id", None)
    text = event.message.text.strip()

    source = event.source
    group_id = getattr(source, "group_id", None)
    room_id = getattr(source, "room_id", None)

    if not is_bot_mentioned(event):
        return

    if group_id:
        set_value("groupId", group_id)
    elif room_id:
        set_value("groupId", room_id)

    if user_id:
        save_user(user_id)

    # サボタージュ入力待ちを優先
    if user_id and handle_sabotage_text(event, user_id, text):
        return

    # 通常メッセージは基本的にメニュー操作へ誘導
    if text in ("こんにちは", "こん", "ヘルプ", "help"):
        reply_text(
            event.reply_token,
            "Among Gayへようこそ！\n\n"
            "操作はリッチメニューから行えます。\n"
            "詳しい操作は「設定」を開いてください。",
        )
        return

    if text == "状況":
        show_status(event, user_id)
        return

    if text == "設定":
        show_settings(event)
        return

    if text == "開始":
        admin_start(event, user_id)
        return

    if text == "終了":
        admin_end(event, user_id)
        return

    reply_text(
        event.reply_token,
        "操作はリッチメニューから行ってください。",
    )


# --------------------------------------------------
# タイマー監視
# --------------------------------------------------

async def timer_monitor():
    while True:
        try:
            if game_is_running():

                # 殺害後5分の通知
                pending = get_pending_kill_notification()

                if pending:
                    notify_at = pending.get("notifyAt")

                    if notify_at and now_jst() >= notify_at:
                        send_group_message(
                            "📢 プレイヤー脱落\n\n"
                            f"{pending['displayName']} が脱落しました。"
                        )

                        clear_pending_kill_notification()

                        record_event(
                            f"{pending['displayName']}が脱落しました。"
                        )

                        notify_win_if_needed()

                # 会議終了
                if meeting_expired():
                    result_message = finish_meeting()

                    send_group_message(result_message)

                    record_event("会議が終了しました。")

                    notify_win_if_needed()

                # サボタージュの制限時間超過
                if sabotage_failed():
                    resolve_sabotage()

                    end_game(
                        "💀 チンポスターの勝利！\n\n"
                        "サボタージュの制限時間を超過しました。"
                    )

        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("タイマー監視中にエラーが発生しました。")

        await asyncio.sleep(10)


@app.on_event("startup")
async def startup_event():
    app.state.timer_task = asyncio.create_task(timer_monitor())


@app.on_event("shutdown")
async def shutdown_event():
    task = getattr(app.state, "timer_task", None)

    if task:
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass


# --------------------------------------------------
# FastAPI
# --------------------------------------------------

@app.get("/")
async def root():
    return {"status": "ok"}


@app.head("/")
async def root_head():
    return {}


@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get("X-Line-Signature", "")
    body = await request.body()

    try:
        handler.handle(body.decode("utf-8"), signature)
    except InvalidSignatureError:
        raise HTTPException(
            status_code=400,
            detail="Invalid signature",
        )
    except Exception:
        logger.exception("LINE Webhookの処理に失敗しました。")
        raise HTTPException(
            status_code=500,
            detail="Webhook processing failed",
        )

    return {"status": "ok"}
