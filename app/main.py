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
)

from config.settings import ADMIN_ID, IMPOSTER_COUNT

from services.user_service import (
    save_user,
    join_user,
    leave_user,
    get_lobby_users,
)

from services.game_service import (
    assign_roles,
    build_role_message,
)

from services.game_state_service import (
    get_value,
    set_value,
    reset_game_state,
    now_jst,
    schedule_kill_notification,
    get_pending_kill_notification,
    clear_pending_kill_notification,
    get_total_tasks,
    get_completed_tasks,
    get_game_events,
    clear_game_events,
    stop_meeting,
    stop_sabotage,
    is_meeting_active,
)

from services.player_service import (
    add_player,
    clear_players,
    get_players,
    get_alive_players,
    get_player_by_user_id,
    get_voted_players,
    kill_player_by_user_id,
)

from services.task_service import (
    assign_tasks,
    get_player_tasks,
    get_task_progress,
    complete_task,
    build_task_message,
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
    clear_waiting_users,
    activate_sabotage,
    resolve_sabotage,
    sabotage_failed,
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
)

from services.rich_menu_service import (
    create_all_rich_menus,
    switch_user_menu,
    switch_to_common,
    switch_to_role,
)


# =====================================
# 基本設定
# =====================================

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)

app = FastAPI()

timer_task = None


def game_is_running():
    return get_value("status") == "running"


def get_group_id():
    return get_value("groupId")


def get_user_id(event):
    return getattr(
        event.source,
        "user_id",
        None
    )


def is_admin(user_id):
    """
    管理者IDが設定されている場合のみ許可する。
    """

    if not ADMIN_ID:
        return False

    return str(user_id) == str(ADMIN_ID)


def is_imposter(user_id):
    player = get_player_by_user_id(user_id)

    return bool(
        player
        and player.get("role") == "imposter"
        and player.get("alive") == "TRUE"
    )


def is_alive_player(user_id):
    player = get_player_by_user_id(user_id)

    return bool(
        player
        and player.get("alive") == "TRUE"
    )


def send_group_message(message):
    group_id = get_group_id()

    if not group_id:
        logger.warning(
            "グループIDが設定されていません。"
        )
        return False

    try:
        push_text(
            group_id,
            message
        )
        return True

    except Exception:
        logger.exception(
            "グループメッセージ送信エラー"
        )
        return False


# =====================================
# ゲーム終了
# =====================================

def end_game(message=None):
    if not game_is_running():
        return False

    set_value("status", "finished")

    stop_meeting()
    stop_sabotage()
    clear_waiting_users()
    clear_pending_kill_notification()

    if message:
        send_group_message(message)

    logger.info("ゲームを終了しました。")

    return True


def check_and_announce_win():
    if not game_is_running():
        return False

    won, message = check_win_condition()

    if won:
        end_game(message)
        return True

    return False


# =====================================
# ゲーム開始
# =====================================

def start_game():
    if game_is_running():
        return False, "すでにゲームが進行中です。"

    group_id = get_group_id()

    if not group_id:
        return False, "ゲームを開始するグループが設定されていません。"

    users = get_lobby_users()

    if len(users) < 3:
        return False, "ゲーム開始には3人以上の参加が必要です。"

    try:
        imposter_count = int(IMPOSTER_COUNT)
    except (TypeError, ValueError):
        imposter_count = 1

    if imposter_count < 1 or imposter_count >= len(users):
        return False, "インポスター人数の設定が不正です。"

    try:
        assigned_players = assign_roles(
            users,
            imposter_count
        )

        reset_game_state()
        clear_players()
        clear_waiting_users()
        clear_game_events()

        set_value("groupId", group_id)
        set_value("status", "starting")

        total_task_count = 0
        saved_players = []

        for player in assigned_players:
            tasks = assign_tasks()

            if player["role"] == "crew":
                total_task_count += len(tasks)

            success = add_player(
                player["userId"],
                player["displayName"],
                player["role"],
                tasks
            )

            if not success:
                raise RuntimeError(
                    f"プレイヤー登録に失敗: {player['userId']}"
                )

            saved_players.append({
                **player,
                "tasks": tasks
            })

        set_value(
            "totalTasks",
            str(total_task_count)
        )

        set_value(
            "completedTasks",
            "0"
        )

        set_value("status", "running")

        for player in saved_players:
            user_id = player["userId"]

            role_message = build_role_message(
                player,
                saved_players
            )

            push_text(
                user_id,
                role_message
            )

            if player["role"] == "crew":
                switch_user_menu(
                    user_id,
                    "crew"
                )
            else:
                switch_user_menu(
                    user_id,
                    "imposter"
                )

            task_message = build_task_message(
                player.get("tasks", [])
            )

            if task_message:
                push_text(
                    user_id,
                    task_message
                )

        send_group_message(
            "ゲームを開始しました！\n"
            f"参加者：{len(saved_players)}人\n"
            f"インポスター：{imposter_count}人\n\n"
            "各自、自分の役職を確認してください。"
        )

        return True, "ゲームを開始しました。"

    except Exception:
        logger.exception(
            "ゲーム開始エラー"
        )

        set_value("status", "waiting")

        return False, "ゲーム開始に失敗しました。ログを確認してください。"


# =====================================
# タスク
# =====================================

def show_tasks(user_id, reply_token):
    if not game_is_running():
        reply_text(
            reply_token,
            "ゲームが進行していません。"
        )
        return

    if is_meeting_active():
        reply_text(
            reply_token,
            "会議中はタスクを操作できません。"
        )
        return

    player = get_player_by_user_id(user_id)

    if not player:
        reply_text(
            reply_token,
            "プレイヤー情報がありません。"
        )
        return

    if player.get("alive") != "TRUE":
        reply_text(
            reply_token,
            "脱落しているため操作できません。"
        )
        return

    if player.get("role") != "crew":
        reply_text(
            reply_token,
            "この操作はクルーのみ利用できます。"
        )
        return

    tasks = get_player_tasks(user_id)

    reply_flex(
        reply_token,
        build_task_list(tasks)
    )


def confirm_task(user_id, task_number, reply_token):
    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中はタスクを完了できません。")
        return

    player = get_player_by_user_id(user_id)

    if not player or player.get("alive") != "TRUE":
        reply_text(reply_token, "操作できるプレイヤーではありません。")
        return

    if player.get("role") != "crew":
        reply_text(reply_token, "クルーのみタスクを完了できます。")
        return

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        reply_text(reply_token, "タスク番号が不正です。")
        return

    result = complete_task(
        user_id,
        task_number
    )

    if not result:
        reply_text(
            reply_token,
            "タスクを完了できませんでした。\n"
            "すでに完了しているか、番号が不正です。"
        )
        return

    progress = get_task_progress(user_id)

    reply_text(
        reply_token,
        "タスクを完了しました！\n\n"
        f"個人タスク：{progress.get('completed', 0)}/{progress.get('total', 0)}\n"
        f"全体タスク：{get_completed_tasks()}/{get_total_tasks()}"
    )

    check_and_announce_win()


# =====================================
# 会議・投票
# =====================================

def show_vote_selection(user_id, reply_token):
    """
    投票画面を本人だけに送る。
    """

    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if not is_meeting_active():
        reply_text(reply_token, "現在、会議は開かれていません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存者のみ投票できます。")
        return

    voted_players = get_voted_players()

    if any(
        str(player.get("userId")) == str(user_id)
        for player in voted_players
    ):
        reply_text(reply_token, "あなたはすでに投票済みです。")
        return

    players = get_alive_players()

    selectable_players = [
        player
        for player in players
        if str(player.get("userId")) != str(user_id)
    ]

    if not selectable_players:
        reply_text(reply_token, "投票できる相手がいません。")
        return

    reply_flex(
        reply_token,
        build_player_selection(
            "投票する相手を選択してください。",
            selectable_players,
            "vote"
        )
    )


def start_meeting_process(user_id, reply_token):
    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存者のみ会議を開始できます。")
        return

    end_time = begin_meeting()

    if not end_time:
        reply_text(reply_token, "すでに会議が進行中です。")
        return

    send_group_message(
        "会議が開始されました。\n"
        "5分以内に投票してください。\n"
        "各自、リッチメニューの「投票」から投票できます。"
    )

    show_vote_selection(
        user_id,
        reply_token
    )


def finish_meeting_process():
    result = finish_meeting()

    if not result.get("finished"):
        return

    send_group_message(
        result.get(
            "message",
            "会議が終了しました。"
        )
    )

    check_and_announce_win()


# =====================================
# 殺害処理
# =====================================

def begin_kill(user_id, target_id, reply_token):
    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中は操作できません。")
        return

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ操作できます。")
        return

    if not is_alive_player(target_id):
        reply_text(reply_token, "対象は生存していません。")
        return

    if str(user_id) == str(target_id):
        reply_text(reply_token, "自分自身は選択できません。")
        return

    target = get_player_by_user_id(target_id)

    if not target:
        reply_text(reply_token, "対象が見つかりません。")
        return

    if get_pending_kill_notification():
        reply_text(reply_token, "すでに脱落予約が存在します。")
        return

    success = schedule_kill_notification(
        target_id,
        target.get("displayName", "プレイヤー"),
        user_id
    )

    if not success:
        reply_text(reply_token, "脱落予約に失敗しました。")
        return

    reply_text(
        reply_token,
        "操作を受け付けました。\n"
        "5分後にグループへ通知されます。"
    )


def process_pending_kill():
    if not game_is_running():
        return

    pending = get_pending_kill_notification()

    if not pending:
        return

    notify_at = pending.get("notifyAt")

    if not notify_at or now_jst() < notify_at:
        return

    target_id = pending.get("userId")
    display_name = pending.get(
        "displayName",
        "プレイヤー"
    )

    if not target_id:
        clear_pending_kill_notification()
        return

    if not is_alive_player(target_id):
        clear_pending_kill_notification()
        return

    result = kill_player_by_user_id(target_id)

    clear_pending_kill_notification()

    if not result:
        return

    send_group_message(
        f"{display_name}が脱落しました。"
    )

    check_and_announce_win()


# =====================================
# サボタージュ
# =====================================

def begin_sabotage(user_id, reply_token):
    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中は操作できません。")
        return

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ操作できます。")
        return

    if get_value("sabotageActive") == "true":
        reply_text(reply_token, "すでにサボタージュが発生しています。")
        return

    begin_sabotage_input(user_id)

    reply_text(
        reply_token,
        "サボタージュの内容を入力してください。"
    )


def handle_sabotage_text(user_id, text, reply_token):
    if not waiting_for_text(user_id):
        return False

    finish_input(user_id)

    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return True

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ操作できます。")
        return True

    deadline = activate_sabotage(text)

    if not deadline:
        reply_text(reply_token, "サボタージュを開始できませんでした。")
        return True

    send_group_message(
        "サボタージュが発生しました！\n\n"
        f"内容：{text}\n\n"
        "制限時間内に対処してください。"
    )

    reply_text(reply_token, "サボタージュを発動しました。")

    return True


def handle_resolve_sabotage(user_id, reply_token):
    if not game_is_running():
        reply_text(reply_token, "ゲームが進行していません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存者のみ操作できます。")
        return

    result = resolve_sabotage()

    if not result:
        reply_text(reply_token, "現在サボタージュは発生していません。")
        return

    send_group_message("サボタージュが解除されました！")

    reply_text(reply_token, "サボタージュを解除しました。")


# =====================================
# タイマー
# =====================================

async def timer_monitor():
    while True:
        try:
            if game_is_running():

                if meeting_expired():
                    finish_meeting_process()

                process_pending_kill()

                if sabotage_failed():
                    resolve_sabotage()

                    end_game(
                        "サボタージュの制限時間が終了しました。\n"
                        "インポスター陣営の勝利です！"
                    )

        except Exception:
            logger.exception(
                "タイマー監視エラー"
            )

        await asyncio.sleep(10)


# =====================================
# Postback
# =====================================

def handle_postback(event):
    user_id = get_user_id(event)
    reply_token = event.reply_token

    if not user_id:
        reply_text(reply_token, "ユーザー情報を取得できませんでした。")
        return

    data = parse_qs(
        event.postback.data
    )

    action = data.get("action", [""])[0]
    target_id = data.get("target_id", [""])[0]
    task_number = data.get("task_number", [""])[0]

    # 状況
    if action == "status":
        players = get_players()
        events = get_game_events(3)
        voted_players = get_voted_players()
        task_progress = get_task_progress(user_id)

        reply_flex(
            reply_token,
            build_status(
                players,
                events,
                voted_players,
                task_progress
            )
        )
        return

    # 会議開始
    if action == "meeting":
        start_meeting_process(
            user_id,
            reply_token
        )
        return

    # 投票画面
    if action == "vote":
        show_vote_selection(
            user_id,
            reply_token
        )
        return

    # 投票対象選択
    if action == "vote_select":
        if not game_is_running() or not is_meeting_active():
            reply_text(reply_token, "現在は投票できません。")
            return

        if not is_alive_player(user_id):
            reply_text(reply_token, "生存者のみ投票できます。")
            return

        if not is_alive_player(target_id):
            reply_text(reply_token, "対象は生存していません。")
            return

        if str(user_id) == str(target_id):
            reply_text(reply_token, "自分自身には投票できません。")
            return

        voted_players = get_voted_players()

        if any(
            str(player.get("userId")) == str(user_id)
            for player in voted_players
        ):
            reply_text(reply_token, "すでに投票済みです。")
            return

        target = get_player_by_user_id(target_id)

        if not target:
            reply_text(reply_token, "対象が見つかりません。")
            return

        reply_flex(
            reply_token,
            build_action_confirmation(
                "vote",
                target_id,
                target.get("displayName", "プレイヤー")
            )
        )
        return

    # 投票確定
    if action == "vote_confirm":
        if not game_is_running() or not is_meeting_active():
            reply_text(reply_token, "現在は投票できません。")
            return

        if not is_alive_player(user_id):
            reply_text(reply_token, "生存者のみ投票できます。")
            return

        if not is_alive_player(target_id):
            reply_text(reply_token, "対象は生存していません。")
            return

        if str(user_id) == str(target_id):
            reply_text(reply_token, "自分自身には投票できません。")
            return

        result = register_vote(
            user_id,
            target_id
        )

        if result:
            reply_text(reply_token, "投票を受け付けました。")
        else:
            reply_text(reply_token, "投票できませんでした。")

        return

    # タスク一覧
    if action == "task_list":
        show_tasks(
            user_id,
            reply_token
        )
        return

    # タスク選択
    if action == "task_select":
        if not game_is_running() or is_meeting_active():
            reply_text(reply_token, "現在はタスクを操作できません。")
            return

        player = get_player_by_user_id(user_id)

        if (
            not player
            or player.get("role") != "crew"
            or player.get("alive") != "TRUE"
        ):
            reply_text(reply_token, "クルーの生存者のみ利用できます。")
            return

        tasks = get_player_tasks(user_id)

        reply_flex(
            reply_token,
            build_task_confirmation(
                tasks,
                task_number
            )
        )
        return

    # タスク完了
    if action == "task_confirm":
        confirm_task(
            user_id,
            task_number,
            reply_token
        )
        return

    # 殺害対象選択画面
    if action == "kill":
        if not game_is_running() or is_meeting_active():
            reply_text(reply_token, "現在は操作できません。")
            return

        if not is_imposter(user_id):
            reply_text(reply_token, "インポスターのみ操作できます。")
            return

        players = [
            player
            for player in get_alive_players()
            if str(player.get("userId")) != str(user_id)
        ]

        reply_flex(
            reply_token,
            build_player_selection(
                "対象を選択してください。",
                players,
                "kill"
            )
        )
        return

    # 殺害対象決定
    if action == "kill_select":
        if not game_is_running() or is_meeting_active():
            reply_text(reply_token, "現在は操作できません。")
            return

        if not is_imposter(user_id):
            reply_text(reply_token, "インポスターのみ操作できます。")
            return

        if not is_alive_player(target_id):
            reply_text(reply_token, "対象は生存していません。")
            return

        if str(user_id) == str(target_id):
            reply_text(reply_token, "自分自身は選択できません。")
            return

        target = get_player_by_user_id(target_id)

        if not target:
            reply_text(reply_token, "対象が見つかりません。")
            return

        reply_flex(
            reply_token,
            build_action_confirmation(
                "kill",
                target_id,
                target.get("displayName", "プレイヤー")
            )
        )
        return

    # 殺害確定
    if action == "kill_confirm":
        begin_kill(
            user_id,
            target_id,
            reply_token
        )
        return

    # サボタージュ
    if action == "sabotage":
        begin_sabotage(
            user_id,
            reply_token
        )
        return

    # サボタージュ解除
    if action == "resolve_sabotage":
        handle_resolve_sabotage(
            user_id,
            reply_token
        )
        return

    # 設定
    if action == "settings":
        reply_flex(
            reply_token,
            build_settings()
        )
        return

    # 参加者一覧
    if action == "participants":
        reply_flex(
            reply_token,
            build_participants(
                get_lobby_users()
            )
        )
        return

    # 役職確認
    if action == "role":
        player = get_player_by_user_id(user_id)

        if not player:
            reply_text(reply_token, "役職情報がありません。")
            return

        allies = [
            member
            for member in get_players()
            if (
                member.get("role") == "imposter"
                and str(member.get("userId")) != str(user_id)
            )
        ]

        reply_flex(
            reply_token,
            build_role(
                player,
                allies
            )
        )
        return

    # ルール確認
    if action == "rules":
        reply_flex(
            reply_token,
            build_rules()
        )
        return

    # 参加
    if action == "join":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は参加できません。")
            return

        result = join_user(user_id)

        reply_text(
            reply_token,
            "ロビーに参加しました。"
            if result
            else "参加できませんでした。"
        )
        return

    # 離脱
    if action == "leave":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は離脱できません。")
            return

        result = leave_user(user_id)

        reply_text(
            reply_token,
            "ロビーから離脱しました。"
            if result
            else "離脱できませんでした。"
        )
        return

    # 開始
    if action == "start":
        if not is_admin(user_id):
            reply_text(
                reply_token,
                "管理者権限がありません。ADMIN_IDの設定を確認してください。"
            )
            return

        success, message = start_game()

        reply_text(reply_token, message)
        return

    # 終了
    if action == "end":
        if not is_admin(user_id):
            reply_text(
                reply_token,
                "管理者権限がありません。ADMIN_IDの設定を確認してください。"
            )
            return

        if not game_is_running():
            reply_text(reply_token, "ゲームは進行していません。")
            return

        end_game("管理者によってゲームが終了しました。")

        reply_text(reply_token, "ゲームを終了しました。")
        return

    # メインメニュー
    if action == "common_menu":
        switch_to_common(user_id)

        reply_text(
            reply_token,
            "メインメニューに切り替えました。"
        )
        return

    # 役職別メニュー
    if action == "role_menu":
        player = get_player_by_user_id(user_id)

        if not player:
            reply_text(reply_token, "役職情報がありません。")
            return

        switch_to_role(
            user_id,
            player.get("role")
        )

        reply_text(
            reply_token,
            "役職別メニューに切り替えました。"
        )
        return

    reply_text(
        reply_token,
        "不明な操作です。"
    )


# =====================================
# テキスト処理
# =====================================

def handle_text_message(event):
    user_id = get_user_id(event)
    text = event.message.text.strip()
    reply_token = event.reply_token

    if not user_id:
        return

    if waiting_for_text(user_id):
        handle_sabotage_text(
            user_id,
            text,
            reply_token
        )
        return

    command = " ".join(text.split())

    if command == "ヘルプ":
        reply_text(
            reply_token,
            "Among Gay 操作一覧\n\n"
            "参加・離脱：ロビーへの参加と離脱\n"
            "設定：各種設定・参加者一覧・ルール確認\n"
            "状況：生存者・投票状況・タスク進捗\n"
            "会議：会議を開始\n"
            "投票：投票先を選択\n"
            "役職別メニュー：タスク・殺害・サボタージュ"
        )
        return

    if command == "参加":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は参加できません。")
            return

        result = join_user(user_id)

        reply_text(
            reply_token,
            "ロビーに参加しました。"
            if result
            else "参加できませんでした。"
        )
        return

    if command == "離脱":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は離脱できません。")
            return

        result = leave_user(user_id)

        reply_text(
            reply_token,
            "ロビーから離脱しました。"
            if result
            else "離脱できませんでした。"
        )
        return

    if command == "設定":
        reply_flex(
            reply_token,
            build_settings()
        )
        return

    if command == "開始":
        if not is_admin(user_id):
            reply_text(
                reply_token,
                "管理者権限がありません。ADMIN_IDの設定を確認してください。"
            )
            return

        success, message = start_game()

        reply_text(reply_token, message)
        return

    if command == "終了":
        if not is_admin(user_id):
            reply_text(
                reply_token,
                "管理者権限がありません。ADMIN_IDの設定を確認してください。"
            )
            return

        if not game_is_running():
            reply_text(reply_token, "ゲームは進行していません。")
            return

        end_game("管理者によってゲームが終了しました。")

        reply_text(reply_token, "ゲームを終了しました。")
        return

    reply_text(
        reply_token,
        "操作はリッチメニューから行ってください。\n"
        "「ヘルプ」で操作一覧を確認できます。"
    )


# =====================================
# LINEイベント
# =====================================

@handler.add(FollowEvent)
def handle_follow(event):
    user_id = get_user_id(event)

    if not user_id:
        return

    save_user(user_id)

    try:
        push_text(
            user_id,
            "Among Gayへようこそ！\n\n"
            "ゲームに参加する場合は「参加」と送信してください。\n"
            "「ヘルプ」で操作方法を確認できます。"
        )

    except Exception:
        logger.exception(
            "友だち追加メッセージ送信エラー"
        )


@handler.add(JoinEvent)
def handle_join(event):
    group_id = getattr(
        event.source,
        "group_id",
        None
    )

    if group_id:
        set_value("groupId", group_id)

        send_group_message(
            "Among Gayを開始できます！\n"
            "参加者は「参加」と送信してください。"
        )


@handler.add(MessageEvent, message=TextMessage)
def handle_message_event(event):
    try:
        handle_text_message(event)

    except Exception:
        logger.exception(
            "メッセージ処理エラー"
        )


@handler.add(PostbackEvent)
def handle_postback_event(event):
    try:
        handle_postback(event)

    except Exception:
        logger.exception(
            "Postback処理エラー"
        )

        try:
            reply_text(
                event.reply_token,
                "処理中にエラーが発生しました。"
            )
        except Exception:
            logger.exception(
                "エラー通知失敗"
            )


# =====================================
# FastAPI
# =====================================

@app.get("/")
async def root():
    return {
        "status": "ok",
        "game": "Among Gay"
    }


@app.head("/")
async def root_head():
    return {}


@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get(
        "X-Line-Signature",
        ""
    )

    body = await request.body()

    try:
        handler.handle(
            body.decode("utf-8"),
            signature
        )

    except Exception:
        logger.exception(
            "Webhook処理エラー"
        )

        raise HTTPException(
            status_code=400,
            detail="Webhook error"
        )

    return "OK"


# =====================================
# 起動・終了
# =====================================

@app.on_event("startup")
async def startup_event():
    global timer_task

    logger.info(
        "Among Gayを起動します。"
    )

    try:
        create_all_rich_menus()
    except Exception:
        logger.exception(
            "リッチメニュー作成エラー"
        )

    timer_task = asyncio.create_task(
        timer_monitor()
    )


@app.on_event("shutdown")
async def shutdown_event():
    global timer_task

    if timer_task:
        timer_task.cancel()

        try:
            await timer_task
        except asyncio.CancelledError:
            pass

    logger.info(
        "Among Gayを終了しました。"
    )
