
import asyncio
import logging
import re
from urllib.parse import parse_qs

from fastapi import FastAPI, Request, HTTPException

from linebot.models import (
    MessageEvent,
    TextMessage,
    PostbackEvent,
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
    now_jst,
    schedule_kill_notification,
    get_pending_kill_notification,
    clear_pending_kill_notification,
    is_meeting_active,
    is_sabotage_active,
    add_game_event,
    get_game_events,
)

from services.player_service import (
    clear_players,
    add_player,
    get_players,
    get_alive_players,
    get_player_by_user_id,
    kill_player_by_user_id,
    build_alive_list,
    get_alive_crews,
    get_alive_imposters,
    get_voted_players,
)

from services.task_service import (
    assign_tasks,
    encode_tasks,
    build_task_message,
    get_player_tasks,
    get_completed_count,
    complete_task,
    get_task_progress,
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

from services.rich_menu_service import (
    switch_to_common_menu,
    switch_to_crew_menu,
    switch_to_imposter_menu,
)

from services.flex_message_service import (
    build_settings_menu,
    build_participants_menu,
    build_role_menu,
    build_rules_menu,
    build_status_menu,
    build_task_selection,
    build_task_confirmation,
    build_task_completed,
    build_vote_selection,
    build_vote_confirmation,
    build_kill_selection,
    build_kill_confirmation,
    build_notice,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

game_finishing = False


# ==================================================
# 共通処理
# ==================================================

def get_group_id():
    return get_value("groupId")


def save_source_group(event):
    source = event.source
    group_id = (
        getattr(source, "group_id", None)
        or getattr(source, "room_id", None)
    )

    if group_id:
        set_value("groupId", group_id)


def send_group_message(message):
    group_id = get_group_id()

    if not group_id:
        logger.warning("グループIDが保存されていません。")
        return False

    try:
        push_text(group_id, message)
        return True
    except Exception:
        logger.exception("グループへの送信に失敗しました。")
        return False


def send_group_flex(title, contents):
    group_id = get_group_id()

    if not group_id:
        logger.warning("グループIDが保存されていません。")
        return False

    try:
        push_flex(group_id, title, contents)
        return True
    except Exception:
        logger.exception("グループへのFlex送信に失敗しました。")
        return False


def reply_flex_message(event, title, contents):
    reply_flex(
        event.reply_token,
        title,
        contents,
    )


def game_is_running():
    return str(get_value("status")).lower() == "running"


def is_private_chat(event):
    source = event.source

    return not (
        getattr(source, "group_id", None)
        or getattr(source, "room_id", None)
    )


def get_player(user_id):
    if not user_id:
        return None

    return get_player_by_user_id(str(user_id))


def is_alive_player(user_id):
    player = get_player(user_id)

    return bool(
        player
        and str(player.get("alive", "")).upper() == "TRUE"
    )


def is_imposter(user_id):
    player = get_player(user_id)

    return bool(
        player
        and str(player.get("role", "")).lower() == "imposter"
    )


def is_alive_imposter(user_id):
    return is_imposter(user_id) and is_alive_player(user_id)


def is_crew(user_id):
    player = get_player(user_id)

    return bool(
        player
        and str(player.get("role", "")).lower() == "crew"
    )


def is_admin(user_id):
    return bool(ADMIN_ID and str(user_id) == str(ADMIN_ID))


def add_event(message):
    try:
        add_game_event(message)
    except Exception:
        logger.exception("イベント履歴の記録に失敗しました。")


def end_game(message):
    global game_finishing

    if not game_is_running() or game_finishing:
        return False

    game_finishing = True

    try:
        set_value("status", "finished")
        set_value("meetingActive", "FALSE")
        set_value("meetingEndTime", "")
        set_value("sabotageActive", "FALSE")
        set_value("sabotageText", "")
        set_value("sabotageEndTime", "")

        clear_pending_kill_notification()

        add_event("ゲームが終了しました。")
        send_group_message(message)

        return True

    finally:
        game_finishing = False


def check_and_announce_win():
    if not game_is_running():
        return

    won, message = check_win_condition()

    if won and message:
        end_game(message)


def get_vote_targets(user_id):
    return [
        player
        for player in get_alive_players()
        if player.get("userId") != str(user_id)
    ]


def get_kill_targets():
    return get_alive_crews()


def process_pending_kill_notification():
    pending = get_pending_kill_notification()

    if not pending:
        return

    if now_jst() < pending["notifyAt"]:
        return

    display_name = pending["displayName"]

    sent = send_group_message(
        f"🔔 {display_name} がゲームから脱落しました。"
    )

    if sent:
        clear_pending_kill_notification()
        logger.info(
            "脱落通知を送信しました: %s",
            display_name,
        )


def reset_game_operations():
    clear_pending_kill_notification()

    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")

    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")


# ==================================================
# FastAPI
# ==================================================

@app.get("/")
def root():
    return {"status": "ok"}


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


# ==================================================
# タイマー監視
# ==================================================

async def timer_monitor():
    while True:
        try:
            process_pending_kill_notification()

            if game_is_running():

                if meeting_expired():
                    result_message = finish_meeting()

                    add_event("会議が終了しました。")
                    send_group_message(result_message)

                    check_and_announce_win()

                if game_is_running() and sabotage_failed():
                    sabotage_text = get_value("sabotageText")
                    resolve_sabotage()

                    add_event("サボタージュの制限時間が終了しました。")

                    end_game(
                        "💀 IMPOSTOR WIN\n\n"
                        "サボタージュの制限時間を超過しました。\n\n"
                        f"{sabotage_text}\n\n"
                        "アナルーが2時間以内に対処できなかったため、"
                        "チンポスターの勝利です。"
                    )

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


# ==================================================
# Flex送信処理
# ==================================================

def send_settings(event, user_id):
    reply_flex_message(
        event,
        "設定メニュー",
        build_settings_menu(is_admin(user_id)),
    )


def send_status(event, user_id):
    if not game_is_running():
        reply_flex_message(
            event,
            "ゲーム状況",
            build_notice(
                "ゲーム状況",
                "現在ゲームは進行していません。",
            ),
        )
        return

    player = get_player(user_id)

    if not player:
        reply_text(
            event.reply_token,
            "現在のゲームに参加していません。",
        )
        return

    progress = get_task_progress(user_id)

    reply_flex_message(
        event,
        "ゲーム状況",
        build_status_menu(
            get_alive_players(),
            get_game_events(3),
            get_voted_players(),
            progress,
        ),
    )


def send_tasks(event, user_id):
    if not game_is_running():
        reply_text(event.reply_token, "現在ゲームは進行していません。")
        return

    player = get_player(user_id)

    if not player:
        reply_text(event.reply_token, "現在のゲームに参加していません。")
        return

    role = str(player.get("role", "")).lower()

    if role == "imposter" and not is_alive_player(user_id):
        reply_text(
            event.reply_token,
            "死亡したチンポスターはタスクを実行できません。",
        )
        return

    tasks = get_player_tasks(user_id)

    if not tasks:
        reply_text(
            event.reply_token,
            "あなたに割り当てられたタスクがありません。",
        )
        return

    reply_flex_message(
        event,
        "タスク一覧",
        build_task_selection(tasks),
    )


def send_vote_selection(event, user_id):
    if not game_is_running():
        reply_text(event.reply_token, "現在ゲームは進行していません。")
        return

    if not is_alive_player(user_id):
        reply_text(
            event.reply_token,
            "生存しているプレイヤーのみ投票できます。",
        )
        return

    if not is_meeting_active():
        reply_text(
            event.reply_token,
            "現在投票できる会議はありません。",
        )
        return

    if meeting_expired():
        result = finish_meeting()
        send_group_message(result)
        check_and_announce_win()

        reply_text(
            event.reply_token,
            "投票時間が終了しました。",
        )
        return

    reply_flex_message(
        event,
        "投票",
        build_vote_selection(get_vote_targets(user_id)),
    )


def send_kill_selection(event, user_id):
    if not game_is_running():
        reply_text(event.reply_token, "現在ゲームは進行していません。")
        return

    if not is_private_chat(event):
        reply_text(
            event.reply_token,
            "殺害操作はチンポスターの個人チャットで行ってください。",
        )
        return

    if not is_alive_imposter(user_id):
        reply_text(
            event.reply_token,
            "生存しているチンポスターのみ操作できます。",
        )
        return

    if get_pending_kill_notification():
        reply_text(
            event.reply_token,
            "前の脱落通知がまだ保留中です。"
            "通知後に次の操作を行ってください。",
        )
        return

    reply_flex_message(
        event,
        "対象選択",
        build_kill_selection(get_kill_targets()),
    )


# ==================================================
# ゲーム開始
# ==================================================

def start_game(event, user_id):
    if not is_admin(user_id):
        reply_text(
            event.reply_token,
            "ゲームを開始できるのは運営者のみです。",
        )
        return

    if game_is_running():
        reply_text(
            event.reply_token,
            "すでにゲームが進行中です。",
        )
        return

    users = get_all_users()

    if len(users) < 3:
        reply_text(
            event.reply_token,
            "参加者が不足しています。"
            "最低3人が「参加」している必要があります。",
        )
        return

    try:
        imposter_count = int(get_value("imposterCount") or 1)
    except (TypeError, ValueError):
        imposter_count = 1

    if imposter_count < 1 or imposter_count >= len(users):
        reply_text(
            event.reply_token,
            "チンポスター人数が不正です。",
        )
        return

    if not assign_tasks():
        reply_text(
            event.reply_token,
            "tasksテーブルに有効なタスクがありません。",
        )
        return

    try:
        roles = assign_roles(users, imposter_count)
        prepared_players = []

        for player in roles:
            player_tasks = assign_tasks()

            if not player_tasks:
                reply_text(
                    event.reply_token,
                    "タスクを割り当てられませんでした。"
                    "tasksテーブルを確認してください。",
                )
                return

            prepared_players.append({
                **player,
                "tasks": player_tasks,
                "encoded_tasks": encode_tasks(player_tasks),
            })

    except ValueError as exc:
        reply_text(event.reply_token, str(exc))
        return

    clear_players()

    assigned_task_total = sum(
        len(player["tasks"])
        for player in prepared_players
        if str(player["role"]).lower() == "crew"
    )

    for player in prepared_players:
        add_player(
            player["userId"],
            player["displayName"],
            player["role"],
            player["encoded_tasks"],
        )

    set_value("status", "running")
    set_value("imposterCount", imposter_count)
    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")
    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")

    set_total_tasks(assigned_task_total)
    set_completed_tasks(0)

    clear_pending_kill_notification()

    add_event("ゲームが開始しました。")

    saved_players = get_players()

    for player in saved_players:
        try:
            role_message = build_role_message(
                player,
                saved_players,
            )

            tasks = get_player_tasks(player["userId"])
            task_message = build_task_message(tasks)

            push_text(
                player["userId"],
                role_message + "\n\n" + task_message,
            )

            role = str(player.get("role", "")).lower()

            if role == "imposter":
                switch_to_imposter_menu(player["userId"])
            else:
                switch_to_crew_menu(player["userId"])

        except Exception:
            logger.exception(
                "プレイヤーへの開始通知に失敗しました: %s",
                player.get("displayName"),
            )

    send_group_message(
        f"🎮 ゲーム開始！\n\n"
        f"参加人数: {len(saved_players)}人\n"
        f"チンポスター: {imposter_count}人\n\n"
        "役職とタスクを個人チャットへ送信しました。"
    )

    reply_text(
        event.reply_token,
        "ゲームを開始しました。",
    )


# ==================================================
# ゲーム終了
# ==================================================

def force_end_game(event, user_id):
    if not is_admin(user_id):
        reply_text(
            event.reply_token,
            "ゲームを終了できるのは運営者のみです。",
        )
        return

    if not game_is_running():
        reply_text(
            event.reply_token,
            "現在ゲームは進行していません。",
        )
        return

    end_game(
        "🛑 ゲーム強制終了\n\n"
        "運営者によってゲームが終了されました。"
    )

    reset_game_operations()

    reply_text(
        event.reply_token,
        "ゲームを強制終了しました。",
    )


# ==================================================
# Postback処理
# ==================================================

def handle_postback(event):
    user_id = getattr(event.source, "user_id", None)

    if not user_id:
        return

    save_source_group(event)
    save_user(user_id)

    data = parse_qs(event.postback.data or "")
    action = data.get("action", [""])[0]

    def param(name):
        return data.get(name, [None])[0]

    # ----------------------------------------------
    # 設定
    # ----------------------------------------------

    if action == "settings":
        send_settings(event, user_id)
        return

    if action == "participants":
        reply_flex_message(
            event,
            "参加者一覧",
            build_participants_menu(get_all_users()),
        )
        return

    if action == "rules":
        reply_flex_message(
            event,
            "ゲームルール",
            build_rules_menu(),
        )
        return

    if action == "join":
        if game_is_running():
            reply_text(
                event.reply_token,
                "ゲーム中は新しく参加できません。",
            )
            return

        if join_user(user_id):
            try:
                switch_to_common_menu(user_id)
            except Exception:
                logger.exception("共通メニュー切り替えに失敗しました。")

            reply_text(
                event.reply_token,
                "参加登録しました。",
            )
        else:
            reply_text(
                event.reply_token,
                "参加登録に失敗しました。もう一度お試しください。",
            )
        return

    if action == "leave":
        if game_is_running():
            reply_text(
                event.reply_token,
                "ゲーム中は離脱できません。",
            )
            return

        if leave_user(user_id):
            reply_text(
                event.reply_token,
                "参加登録を解除しました。",
            )
        else:
            reply_text(
                event.reply_token,
                "参加登録を解除できませんでした。",
            )
        return

    if action == "my_role":
        if not game_is_running():
            reply_text(
                event.reply_token,
                "現在ゲームは進行していません。",
            )
            return

        player = get_player(user_id)

        if not player:
            reply_text(
                event.reply_token,
                "現在のゲームに参加していません。",
            )
            return

        reply_flex_message(
            event,
            "あなたの役職",
            build_role_menu(
                player,
                get_players(),
            ),
        )
        return

    if action == "start_game":
        start_game(event, user_id)
        return

    if action == "end_game":
        force_end_game(event, user_id)
        return

    # ----------------------------------------------
    # リッチメニュー切り替え
    # ----------------------------------------------

    if action in ("main_menu", "switch_menu"):
        player = get_player(user_id)

        try:
            if action == "main_menu":
                success = switch_to_common_menu(user_id)
            elif player and str(player.get("role")).lower() == "imposter":
                success = switch_to_imposter_menu(user_id)
            elif player:
                success = switch_to_crew_menu(user_id)
            else:
                success = switch_to_common_menu(user_id)

            reply_text(
                event.reply_token,
                "メニューを切り替えました。"
                if success
                else "メニューを切り替えられませんでした。",
            )
        except Exception:
            logger.exception("メニュー切り替えに失敗しました。")
            reply_text(
                event.reply_token,
                "メニュー切り替えに失敗しました。",
            )
        return

    # ----------------------------------------------
    # ゲーム状況
    # ----------------------------------------------

    if action == "status":
        send_status(event, user_id)
        return

    # ----------------------------------------------
    # 会議
    # ----------------------------------------------

    if action == "meeting":
        if not game_is_running():
            reply_text(event.reply_token, "現在ゲームは進行していません。")
            return

        if not is_alive_player(user_id):
            reply_text(
                event.reply_token,
                "生存しているプレイヤーのみ会議を開始できます。",
            )
            return

        if is_meeting_active():
            reply_text(
                event.reply_token,
                "すでに会議中です。",
            )
            return

        end_time = begin_meeting()

        if not end_time:
            reply_text(
                event.reply_token,
                "会議を開始できませんでした。",
            )
            return

        add_event("緊急会議が開始しました。")

        send_group_message(
            "🚨 緊急会議\n\n"
            "投票を開始します。\n"
            "共通メニューの「投票」から投票してください。\n\n"
            "制限時間: 5分\n"
            f"締切予定: {end_time.strftime('%H:%M:%S')}（JST）"
        )

        reply_text(
            event.reply_token,
            "会議を開始しました。5分以内に投票してください。",
        )
        return

    # ----------------------------------------------
    # 投票
    # ----------------------------------------------

    if action == "vote":
        send_vote_selection(event, user_id)
        return

    if action == "vote_select":
        if not game_is_running() or not is_alive_player(user_id):
            reply_text(
                event.reply_token,
                "現在投票できません。",
            )
            return

        if not is_meeting_active() or meeting_expired():
            reply_text(
                event.reply_token,
                "投票時間が終了しています。",
            )
            return

        target_id = param("target_id")
        target = get_player(target_id) if target_id else None

        if (
            not target
            or not is_alive_player(target_id)
            or target_id == user_id
        ):
            reply_text(
                event.reply_token,
                "投票対象が無効です。",
            )
            return

        reply_flex_message(
            event,
            "投票確認",
            build_vote_confirmation(target),
        )
        return

    if action == "vote_confirm":
        if not game_is_running() or not is_alive_player(user_id):
            reply_text(
                event.reply_token,
                "現在投票できません。",
            )
            return

        if not is_meeting_active() or meeting_expired():
            reply_text(
                event.reply_token,
                "投票時間が終了しています。",
            )
            return

        target_id = param("target_id")
        target = get_player(target_id) if target_id else None

        if (
            not target
            or not is_alive_player(target_id)
            or target_id == user_id
        ):
            reply_text(
                event.reply_token,
                "投票対象が無効です。",
            )
            return

        if not register_vote(user_id, target_id):
            reply_text(
                event.reply_token,
                "投票を登録できませんでした。",
            )
            return

        add_event(
            f"{get_player(user_id)['displayName']} が投票しました。"
        )

        reply_text(
            event.reply_token,
            f"{target['displayName']} への投票を受け付けました。",
        )
        return

    # ----------------------------------------------
    # タスク
    # ----------------------------------------------

    if action == "tasks":
        send_tasks(event, user_id)
        return

    if action == "task_select":
        if not game_is_running():
            reply_text(event.reply_token, "現在ゲームは進行していません。")
            return

        player = get_player(user_id)

        if not player:
            reply_text(event.reply_token, "ゲームの参加者ではありません。")
            return

        if (
            str(player.get("role", "")).lower() == "imposter"
            and not is_alive_player(user_id)
        ):
            reply_text(
                event.reply_token,
                "死亡したチンポスターはタスクを実行できません。",
            )
            return

        try:
            task_number = int(param("task_number"))
        except (TypeError, ValueError):
            reply_text(event.reply_token, "タスク番号が不正です。")
            return

        tasks = get_player_tasks(user_id)

        if task_number < 1 or task_number > len(tasks):
            reply_text(event.reply_token, "タスク番号が不正です。")
            return

        task = tasks[task_number - 1]

        if task.get("completed"):
            reply_text(
                event.reply_token,
                "このタスクはすでに完了しています。",
            )
            return

        reply_flex_message(
            event,
            "タスク完了確認",
            build_task_confirmation(
                task_number,
                task["name"],
            ),
        )
        return

    if action == "task_confirm":
        if not game_is_running():
            reply_text(event.reply_token, "現在ゲームは進行していません。")
            return

        player = get_player(user_id)

        if not player:
            reply_text(event.reply_token, "ゲームの参加者ではありません。")
            return

        role = str(player.get("role", "")).lower()

        if role == "imposter" and not is_alive_player(user_id):
            reply_text(
                event.reply_token,
                "死亡したチンポスターはタスクを実行できません。",
            )
            return

        try:
            task_number = int(param("task_number"))
        except (TypeError, ValueError):
            reply_text(event.reply_token, "タスク番号が不正です。")
            return

        tasks = get_player_tasks(user_id)

        if task_number < 1 or task_number > len(tasks):
            reply_text(event.reply_token, "タスク番号が不正です。")
            return

        task = tasks[task_number - 1]

        if task.get("completed"):
            reply_text(
                event.reply_token,
                "このタスクはすでに完了しています。",
            )
            return

        result = complete_task(user_id, task_number)

        if result is False:
            reply_text(
                event.reply_token,
                "このタスクはすでに完了しています。",
            )
            return

        if result is None:
            reply_text(
                event.reply_token,
                "タスクを記録できませんでした。",
            )
            return

        progress = get_task_progress(user_id)

        reply_flex_message(
            event,
            "タスク完了",
            build_task_completed(
                task["name"],
                progress["personal_completed"],
                progress["personal_total"],
                progress["global_completed"],
                progress["global_total"],
            ),
        )

        send_group_message(
            "📈 タスク進捗\n\n"
            f"{progress['global_completed']} / "
            f"{progress['global_total']} 完了"
        )

        check_and_announce_win()
        return

    # ----------------------------------------------
    # 殺害対象選択
    # ----------------------------------------------

    if action == "kill":
        send_kill_selection(event, user_id)
        return

    if action == "kill_select":
        if not game_is_running() or not is_private_chat(event):
            reply_text(
                event.reply_token,
                "現在この操作はできません。",
            )
            return

        if not is_alive_imposter(user_id):
            reply_text(
                event.reply_token,
                "生存しているチンポスターのみ操作できます。",
            )
            return

        if get_pending_kill_notification():
            reply_text(
                event.reply_token,
                "前の通知がまだ保留中です。",
            )
            return

        target_id = param("target_id")
        target = get_player(target_id) if target_id else None

        if (
            not target
            or not is_alive_player(target_id)
            or str(target.get("role", "")).lower() != "crew"
        ):
            reply_text(
                event.reply_token,
                "対象が無効です。",
            )
            return

        reply_flex_message(
            event,
            "操作確認",
            build_kill_confirmation(target),
        )
        return

    if action == "kill_confirm":
        if not game_is_running() or not is_private_chat(event):
            reply_text(
                event.reply_token,
                "現在この操作はできません。",
            )
            return

        if not is_alive_imposter(user_id):
            reply_text(
                event.reply_token,
                "生存しているチンポスターのみ操作できます。",
            )
            return

        if get_pending_kill_notification():
            reply_text(
                event.reply_token,
                "前の通知がまだ保留中です。",
            )
            return

        target_id = param("target_id")
        target = get_player(target_id) if target_id else None

        if (
            not target
            or not is_alive_player(target_id)
            or str(target.get("role", "")).lower() != "crew"
        ):
            reply_text(
                event.reply_token,
                "対象が無効です。",
            )
            return

        if not kill_player_by_user_id(target_id):
            reply_text(
                event.reply_token,
                "対象の状態を更新できませんでした。",
            )
            return

        notify_at = schedule_kill_notification(
            user_id=target_id,
            display_name=target["displayName"],
            killer_id=user_id,
        )

        add_event(
            f"{target['displayName']} がゲームから脱落しました。"
        )

        reply_text(
            event.reply_token,
            "操作を受け付けました。\n"
            "グループへの通知は5分後に行われます。\n"
            f"通知予定時刻: {notify_at.strftime('%H:%M:%S')}（JST）",
        )

        check_and_announce_win()
        return

    # ----------------------------------------------
    # サボタージュ開始
    # ----------------------------------------------

    if action == "sabotage":
        if not game_is_running() or not is_alive_imposter(user_id):
            reply_text(
                event.reply_token,
                "生存しているチンポスターのみ使用できます。",
            )
            return

        if is_sabotage_active():
            reply_text(
                event.reply_token,
                "すでにサボタージュが発生しています。",
            )
            return

        begin_sabotage_input(user_id)

        reply_text(
            event.reply_token,
            "サボタージュの内容をメッセージで入力してください。",
        )
        return

    # ----------------------------------------------
    # サボタージュ対処
    # ----------------------------------------------

    if action == "resolve_sabotage":
        if not game_is_running() or not is_sabotage_active():
            reply_text(
                event.reply_token,
                "現在、解決するサボタージュはありません。",
            )
            return

        if not is_crew(user_id):
            reply_text(
                event.reply_token,
                "サボタージュを解決できるのはアナルーのみです。",
            )
            return

        sabotage_text = get_value("sabotageText")

        if not resolve_sabotage():
            reply_text(
                event.reply_token,
                "サボタージュを解決できませんでした。",
            )
            return

        add_event("サボタージュが解決しました。")

        send_group_message(
            "✅ サボタージュ解決\n\n"
            f"{sabotage_text}\n\n"
            "アナルーがサボタージュに対処しました。"
        )

        reply_text(
            event.reply_token,
            "サボタージュを解決済みにしました。",
        )
        return

    logger.warning("未知のPostback action: %s", action)

    reply_text(
        event.reply_token,
        "この操作は認識できませんでした。メニューから選び直してください。",
    )


@handler.add(PostbackEvent)
def handle_postback_event(event):
    try:
        handle_postback(event)
    except Exception:
        logger.exception("Postback処理に失敗しました。")

        try:
            reply_text(
                event.reply_token,
                "処理中にエラーが発生しました。"
                "管理者にログを確認してもらってください。",
            )
        except Exception:
            logger.exception("Postbackエラー通知にも失敗しました。")


# ==================================================
# メッセージ処理
# ==================================================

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
        logger.exception("BotのユーザーIDを取得できませんでした。")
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

        if is_self is True or mentioned_user_id == bot_user_id:
            return True

    return False


@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = getattr(event.source, "user_id", None)
    text = (event.message.text or "").strip()

    if not is_bot_mentioned(event):
        return

    source = event.source
    group_id = getattr(source, "group_id", None)
    room_id = getattr(source, "room_id", None)

    if group_id or room_id:
        text = re.sub(r"@\S+", "", text).strip()

    if user_id:
        save_user(user_id)

    save_source_group(event)

    try:
        handle_text_message(event, user_id, text)
    except Exception:
        logger.exception("メッセージ処理に失敗しました。")

        try:
            reply_text(
                event.reply_token,
                "処理中にエラーが発生しました。"
                "管理者にログを確認してもらってください。",
            )
        except Exception:
            logger.exception("エラー通知にも失敗しました。")


def handle_text_message(event, user_id, text):

    # ----------------------------------------------
    # ヘルプ
    # ----------------------------------------------

    if text in ("こんにちは", "こん", "ヘルプ", "help"):
        reply_text(
            event.reply_token,
            "🎮 Among Gay\n\n"
            "基本操作はリッチメニューから行います。\n\n"
            "共通メニュー：ゲーム状況・会議・投票・設定\n"
            "アナルー：タスク・対処完了\n"
            "チンポスター：殺害・サボタージュ・タスク\n\n"
            "サボタージュの内容入力だけは、"
            "ボタンを押した後にメッセージで入力してください。",
        )
        return

    # ----------------------------------------------
    # サボタージュ内容入力
    # ----------------------------------------------

    if user_id and waiting_for_text(user_id):
        if not game_is_running() or not is_alive_imposter(user_id):
            finish_input(user_id)
            reply_text(
                event.reply_token,
                "現在サボタージュを開始できません。",
            )
            return

        if is_sabotage_active():
            finish_input(user_id)
            reply_text(
                event.reply_token,
                "すでにサボタージュが発生しています。",
            )
            return

        if not text:
            reply_text(
                event.reply_token,
                "サボタージュの内容を入力してください。",
            )
            return

        finish_input(user_id)
        deadline = activate_sabotage(text)

        if not deadline:
            reply_text(
                event.reply_token,
                "サボタージュを開始できませんでした。",
            )
            return

        add_event("サボタージュが発生しました。")

        send_group_message(
            "🚨 サボタージュ発生\n\n"
            f"{text}\n\n"
            "制限時間: 2時間\n"
            f"期限: {deadline.strftime('%Y-%m-%d %H:%M:%S')}（JST）\n\n"
            "アナルーは2時間以内に対処してください。"
        )

        reply_text(
            event.reply_token,
            "サボタージュをグループへ通知しました。",
        )
        return

    # ----------------------------------------------
    # 管理者用の旧テキスト操作
    # ----------------------------------------------

    if text.startswith("開始 "):
        if not is_admin(user_id):
            reply_text(
                event.reply_token,
                "ゲームを開始できるのは運営者のみです。",
            )
            return

        try:
            count = int(text.split()[1])
        except (IndexError, ValueError):
            reply_text(
                event.reply_token,
                "使用方法: 開始 2",
            )
            return

        set_value("imposterCount", count)
        start_game(event, user_id)
        return

    if text == "終了":
        force_end_game(event, user_id)
        return

    # ----------------------------------------------
    # 旧操作名への案内
    # ----------------------------------------------

    if text in (
        "生存者一覧",
        "会議",
        "投票開始",
        "タスク完了",
        "対処完了",
        "殺害",
        "サボタージュ",
    ):
        reply_text(
            event.reply_token,
            "この操作はリッチメニューから行ってください。",
        )
        return

    reply_text(
        event.reply_token,
        "メニューから操作してください。\n"
        "「ヘルプ」で操作方法を確認できます。",
    )
