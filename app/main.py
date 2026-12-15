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

from config.settings import ADMIN_ID

from services.user_service import (
    save_user,
    join_user,
    leave_user,
    get_lobby_users,
    get_all_users,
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
    parse_jst,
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
    switch_to_common,
    switch_to_role,
    is_rich_menu_enabled,
    pause_all_user_menus,
    resume_all_user_menus,
)


# =====================================
# 基本設定
# =====================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

timer_task = None

# 開始時のインポスター人数入力待ち
pending_start_user_id = None


# =====================================
# 共通処理
# =====================================

def game_is_running():
    return get_value("status") == "running"


def get_group_id():
    return get_value("groupId")


def is_admin(user_id):
    if not ADMIN_ID:
        return False

    return str(user_id) == str(ADMIN_ID)


def is_imposter(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return False

    return (
        player.get("role") == "imposter"
        and player.get("alive") == "TRUE"
    )


def is_alive_player(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return False

    return player.get("alive") == "TRUE"


def can_use_tasks(player):
    """
    タスクを利用できるプレイヤーか判定する。

    ・クルー：生死を問わず利用可能
    ・インポスター：生存中のみ利用可能
    """

    if not player:
        return False

    role = player.get("role")
    alive = player.get("alive") == "TRUE"

    if role == "crew":
        return True

    if role == "imposter" and alive:
        return True

    return False


def send_group_message(message):
    group_id = get_group_id()

    if not group_id:
        logger.warning("グループIDが設定されていません")
        return False

    try:
        push_text(group_id, message)
        return True

    except Exception:
        logger.exception("グループメッセージ送信エラー")
        return False


def send_private_message(user_id, message):
    try:
        push_text(user_id, message)
        return True

    except Exception:
        logger.exception("個別メッセージ送信エラー")
        return False


def normalize_command_text(text):
    return " ".join(str(text).split()).strip()


def get_player_name(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return "不明なプレイヤー"

    return player.get("displayName", "不明なプレイヤー")


# =====================================
# ユーザー別リッチメニュー初期化
# =====================================

def initialize_user_menus():
    if not is_rich_menu_enabled():
        logger.info("リッチメニュー停止中のため起動時の再紐付けをスキップします")
        return

    try:
        if game_is_running():
            players = get_players()

            for player in players:
                user_id = player.get("userId")
                role = player.get("role")

                if not user_id:
                    continue

                try:
                    switch_to_role(user_id, role)

                    logger.info(
                        "役職別メニュー紐付け成功: %s / %s",
                        user_id,
                        role,
                    )

                except Exception:
                    logger.exception(
                        "役職別メニュー紐付け失敗: %s",
                        user_id,
                    )

        else:
            users = get_all_users()

            for user in users:
                user_id = (
                    user.get("user_id")
                    or user.get("userId")
                )

                if not user_id:
                    continue

                try:
                    switch_to_common(user_id)

                    logger.info(
                        "共通メニュー紐付け成功: %s",
                        user_id,
                    )

                except Exception:
                    logger.exception(
                        "共通メニュー紐付け失敗: %s",
                        user_id,
                    )

    except Exception:
        logger.exception("ユーザーメニュー初期化エラー")


# =====================================
# メンション処理
# =====================================

def get_mentionee_value(mentionee, snake_name, camel_name=None):
    if isinstance(mentionee, dict):
        if snake_name in mentionee:
            return mentionee.get(snake_name)

        if camel_name:
            return mentionee.get(camel_name)

        return None

    value = getattr(mentionee, snake_name, None)

    if value is not None:
        return value

    if camel_name:
        value = getattr(mentionee, camel_name, None)

        if value is not None:
            return value

    try:
        raw = vars(mentionee)

        if snake_name in raw:
            return raw.get(snake_name)

        if camel_name:
            return raw.get(camel_name)

    except TypeError:
        pass

    return None


def is_bot_mentioned(event, destination=None):
    """
    グループ・ルームではBOTへのメンションを必須にする。
    個人チャットではメンション不要。
    """

    source_type = getattr(event.source, "type", "")

    if source_type not in ("group", "room"):
        return True

    mention = getattr(event.message, "mention", None)

    if not mention:
        logger.info("メンション情報なし")
        return False

    mentionees = getattr(mention, "mentionees", [])

    if isinstance(mention, dict):
        mentionees = mention.get("mentionees", [])

    if not mentionees:
        logger.info("メンション対象なし")
        return False

    for mentionee in mentionees:
        is_self = get_mentionee_value(
            mentionee,
            "is_self",
            "isSelf",
        )

        mention_user_id = get_mentionee_value(
            mentionee,
            "user_id",
            "userId",
        )

        mention_type = get_mentionee_value(
            mentionee,
            "type",
        )

        logger.info(
            "メンション対象確認: is_self=%s type=%s user_id=%s destination=%s",
            is_self,
            mention_type,
            mention_user_id,
            destination,
        )

        if is_self is True:
            logger.info("BOTへのメンションを確認しました（isSelf）")
            return True

        if (
            destination
            and mention_user_id
            and str(mention_user_id) == str(destination)
        ):
            logger.info("BOTへのメンションを確認しました（userId）")
            return True

    logger.info("BOTへのメンションではありません")
    return False


def utf16_index_to_python_index(text, index):
    try:
        target = int(index)
    except (TypeError, ValueError):
        return 0

    units = 0

    for position, char in enumerate(text):
        if units >= target:
            return position

        units += len(char.encode("utf-16-le")) // 2

    return len(text)


def remove_mentions_from_text(event):
    text = event.message.text

    mention = getattr(event.message, "mention", None)

    if not mention:
        return text

    mentionees = getattr(mention, "mentionees", [])

    if isinstance(mention, dict):
        mentionees = mention.get("mentionees", [])

    ranges = []

    for mentionee in mentionees:
        index = get_mentionee_value(mentionee, "index")
        length = get_mentionee_value(mentionee, "length")

        if index is None or length is None:
            continue

        try:
            start_utf16 = int(index)
            end_utf16 = start_utf16 + int(length)

            start = utf16_index_to_python_index(
                text,
                start_utf16,
            )

            end = utf16_index_to_python_index(
                text,
                end_utf16,
            )

            if end > start:
                ranges.append((start, end))

        except (TypeError, ValueError):
            logger.exception("メンション位置の変換エラー")

    for start, end in sorted(ranges, reverse=True):
        text = text[:start] + " " + text[end:]

    return text


# =====================================
# ゲーム終了
# =====================================

def end_game(message):
    """
    ゲームを終了する。

    5分後の殺害通知予約は消さない。
    ゲーム終了後でも、予約時刻になれば通知するため。
    """

    global pending_start_user_id

    set_value("status", "finished")

    pending_start_user_id = None

    stop_meeting()
    stop_sabotage()

    clear_waiting_users()

    send_group_message(
        "【ゲーム終了】\n\n" + message
    )


# =====================================
# 勝利判定
# =====================================

def check_and_announce_win():
    finished, message = check_win_condition()

    if finished:
        end_game(message)
        return True

    return False


# =====================================
# ゲーム開始人数の受付
# =====================================

def request_game_start(reply_token, user_id):
    global pending_start_user_id

    if not is_admin(user_id):
        reply_text(reply_token, "管理者のみ実行できます。")
        return

    if get_value("status") in ("running", "starting"):
        reply_text(reply_token, "すでにゲームが進行中です。")
        return

    if pending_start_user_id is not None:
        if str(pending_start_user_id) == str(user_id):
            reply_text(
                reply_token,
                "すでにインポスター人数の入力待ちです。\n"
                "人数を数字で入力してください。\n"
                "取り消す場合は「キャンセル」と送信してください。",
            )
        else:
            reply_text(
                reply_token,
                "別の管理者による開始処理が進行中です。",
            )
        return

    lobby_users = get_lobby_users()

    if len(lobby_users) < 3:
        reply_text(
            reply_token,
            "ゲーム開始には3人以上の参加が必要です。",
        )
        return

    if not get_group_id():
        reply_text(
            reply_token,
            "グループIDが取得できていません。",
        )
        return

    pending_start_user_id = str(user_id)

    reply_text(
        reply_token,
        "チンポスターは何人にしますか？\n\n"
        f"参加人数：{len(lobby_users)}人\n"
        f"入力できる人数：1〜{len(lobby_users) - 1}人\n\n"
        "数字だけで入力してください。\n"
        "取り消す場合は「キャンセル」と送信してください。",
    )


def handle_imposter_count_input(reply_token, user_id, text):
    global pending_start_user_id

    if pending_start_user_id is None:
        return False

    if str(user_id) != str(pending_start_user_id):
        return False

    if text == "キャンセル":
        pending_start_user_id = None

        reply_text(
            reply_token,
            "ゲーム開始をキャンセルしました。",
        )
        return True

    if not text.isdecimal():
        reply_text(
            reply_token,
            "人数は半角または全角の数字で入力してください。\n"
            "取り消す場合は「キャンセル」と送信してください。",
        )
        return True

    try:
        imposter_count = int(text)
    except (TypeError, ValueError):
        reply_text(
            reply_token,
            "人数を正しく読み取れませんでした。数字で入力してください。",
        )
        return True

    lobby_users = get_lobby_users()
    player_count = len(lobby_users)

    if imposter_count < 1 or imposter_count >= player_count:
        reply_text(
            reply_token,
            "インポスター人数が不正です。\n"
            f"現在の参加人数は{player_count}人です。\n"
            f"1〜{player_count - 1}人で入力してください。",
        )
        return True

    pending_start_user_id = None

    success, message = start_game(imposter_count)

    reply_text(reply_token, message)

    return True


# =====================================
# ゲーム開始
# =====================================

def start_game(imposter_count):
    if get_value("status") in ("running", "starting"):
        return False, "すでにゲームが進行中です。"

    lobby_users = get_lobby_users()

    if len(lobby_users) < 3:
        return False, "ゲーム開始には3人以上の参加が必要です。"

    try:
        imposter_count = int(imposter_count)
    except (TypeError, ValueError):
        return False, "インポスター人数が正しくありません。"

    if imposter_count < 1 or imposter_count >= len(lobby_users):
        return False, "インポスター人数が不正です。"

    group_id = get_group_id()

    if not group_id:
        return False, "グループIDが取得できていません。"

    try:
        assigned_players = assign_roles(
            lobby_users,
            imposter_count,
        )

        if len(assigned_players) != len(lobby_users):
            raise RuntimeError(
                "役職の割り当て人数が一致しません。"
            )

        # ---------------------------------
        # 全員分のタスクを先に確保
        # ---------------------------------

        tasks_by_user = {}
        total_tasks = 0

        for player in assigned_players:
            user_id = str(player["userId"])
            role = player["role"]

            tasks = assign_tasks(3)

            if len(tasks) != 3:
                raise RuntimeError(
                    f"{user_id} のタスクが3件確保できませんでした。"
                )

            tasks_by_user[user_id] = tasks

            if role == "crew":
                total_tasks += len(tasks)

        crew_count = len(assigned_players) - imposter_count

        if total_tasks != crew_count * 3:
            raise RuntimeError(
                "全体タスク数の計算に失敗しました。"
            )

        # ---------------------------------
        # DBのゲーム状態を初期化
        # ---------------------------------

        reset_result = reset_game_state()

        if reset_result is False:
            raise RuntimeError(
                "ゲーム状態の初期化に失敗しました。"
            )

        if set_value("groupId", group_id) is False:
            raise RuntimeError(
                "グループIDの保存に失敗しました。"
            )

        if set_value("status", "starting") is False:
            raise RuntimeError(
                "ゲーム開始状態の保存に失敗しました。"
            )

        clear_result = clear_players()

        if clear_result is False:
            raise RuntimeError(
                "プレイヤー情報の初期化に失敗しました。"
            )

        clear_waiting_users()
        clear_game_events()
        clear_pending_kill_notification()

        # ---------------------------------
        # 全プレイヤーをDBに登録
        # ---------------------------------

        for player in assigned_players:
            user_id = str(player["userId"])
            display_name = player["displayName"]
            role = player["role"]
            tasks = tasks_by_user[user_id]

            result = add_player(
                user_id,
                display_name,
                role,
                tasks,
            )

            if not result:
                raise RuntimeError(
                    f"プレイヤー登録に失敗しました: {user_id}"
                )

            saved_tasks = get_player_tasks(user_id)

            if len(saved_tasks) != 3:
                raise RuntimeError(
                    f"プレイヤーのタスク保存を確認できません: {user_id}"
                )

        # ---------------------------------
        # 全体タスク数を保存
        # ---------------------------------

        if set_value("totalTasks", str(total_tasks)) is False:
            raise RuntimeError(
                "全体タスク数の保存に失敗しました。"
            )

        if set_value("completedTasks", "0") is False:
            raise RuntimeError(
                "完了タスク数の初期化に失敗しました。"
            )

        if set_value("status", "running") is False:
            raise RuntimeError(
                "ゲーム開始状態の保存に失敗しました。"
            )

        # ---------------------------------
        # 個別通知・リッチメニュー設定
        # ---------------------------------

        for player in assigned_players:
            user_id = player["userId"]
            role = player["role"]

            role_message = build_role_message(
                player,
                assigned_players,
            )

            send_private_message(
                user_id,
                role_message,
            )

            try:
                switch_to_role(user_id, role)

            except Exception:
                logger.exception(
                    "リッチメニュー切り替えエラー: %s",
                    user_id,
                )

            tasks = get_player_tasks(user_id)

            if tasks:
                task_message = build_task_message(tasks)

                send_private_message(
                    user_id,
                    task_message,
                )

        # ---------------------------------
        # グループに開始通知
        # ---------------------------------

        send_group_message(
            "【ゲーム開始】\n\n"
            f"参加人数：{len(assigned_players)}人\n"
            f"チンポスター：{imposter_count}人\n"
            f"アナルー：{crew_count}人\n\n"
            "ゲームを開始しました。",
        )

        logger.info(
            "ゲーム開始: players=%s imposters=%s crews=%s total_tasks=%s",
            len(assigned_players),
            imposter_count,
            crew_count,
            total_tasks,
        )

        return True, "ゲームを開始しました。"

    except Exception:
        logger.exception("ゲーム開始エラー")

        try:
            clear_players()
        except Exception:
            logger.exception(
                "ゲーム開始失敗後のプレイヤー初期化エラー"
            )

        try:
            set_value("totalTasks", "0")
            set_value("completedTasks", "0")
            set_value("status", "waiting")
        except Exception:
            logger.exception(
                "ゲーム開始失敗後の状態復旧エラー"
            )

        return (
            False,
            "ゲーム開始中にエラーが発生しました。\n"
            "タスク登録数やRenderのログを確認してください。",
        )


# =====================================
# タスク
# =====================================

def show_tasks(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中はタスクを確認できません。")
        return

    player = get_player_by_user_id(user_id)

    if not can_use_tasks(player):
        reply_text(
            reply_token,
            "このプレイヤーはタスクを利用できません。",
        )
        return

    tasks = get_player_tasks(user_id)

    if not tasks:
        reply_text(reply_token, "現在、タスクはありません。")
        return

    reply_flex(
        reply_token,
        build_task_list(tasks),
    )


def show_task_confirmation(reply_token, user_id, task_number):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中はタスクを確認できません。")
        return

    player = get_player_by_user_id(user_id)

    if not can_use_tasks(player):
        reply_text(
            reply_token,
            "このプレイヤーはタスクを利用できません。",
        )
        return

    tasks = get_player_tasks(user_id)

    if not tasks:
        reply_text(reply_token, "現在、タスクはありません。")
        return

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        reply_text(reply_token, "タスク番号が不正です。")
        return

    target = next(
        (
            task
            for task in tasks
            if task["number"] == task_number
        ),
        None,
    )

    if target is None:
        reply_text(reply_token, "指定されたタスクが見つかりません。")
        return

    if target["completed"]:
        reply_text(reply_token, "このタスクはすでに完了しています。")
        return

    reply_flex(
        reply_token,
        build_task_confirmation(
            tasks,
            task_number,
        ),
    )


def confirm_task(reply_token, user_id, task_number):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中はタスクを完了できません。")
        return

    player = get_player_by_user_id(user_id)

    if not can_use_tasks(player):
        reply_text(
            reply_token,
            "このプレイヤーはタスクを利用できません。",
        )
        return

    result = complete_task(
        user_id,
        task_number,
    )

    if not result or not result.get("success"):
        message = (
            result.get("message", "タスクを完了できませんでした。")
            if isinstance(result, dict)
            else "タスクを完了できませんでした。"
        )

        reply_text(reply_token, message)
        return

    progress = get_task_progress(user_id)

    reply_text(
        reply_token,
        result.get("message", "タスクを完了しました。")
        + "\n\n"
        + f"個人タスク：{progress['completed']}/{progress['total']}\n"
        + f"全体タスク：{get_completed_tasks()}/{get_total_tasks()}",
    )

    check_and_announce_win()


# =====================================
# 会議・投票
# =====================================

def show_vote_selection(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if not is_meeting_active():
        reply_text(reply_token, "現在、会議は行われていません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存しているプレイヤーのみ投票できます。")
        return

    voted_players = get_voted_players()

    for voter in voted_players:
        if str(voter.get("userId")) == str(user_id):
            reply_text(reply_token, "あなたはすでに投票しています。")
            return

    alive_players = get_alive_players()

    targets = [
        player
        for player in alive_players
        if str(player.get("userId")) != str(user_id)
    ]

    if not targets:
        reply_text(reply_token, "投票できるプレイヤーがいません。")
        return

    reply_flex(
        reply_token,
        build_player_selection(
            "投票するプレイヤーを選択",
            targets,
            "vote",
        ),
    )


def start_meeting_process(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存しているプレイヤーのみ会議を開始できます。")
        return

    result = begin_meeting()

    if not result:
        reply_text(reply_token, "会議を開始できませんでした。")
        return

    send_group_message(
        "【会議開始】\n\n"
        "会議を開始しました。\n"
        "投票を行ってください。",
    )

    show_vote_selection(
        reply_token,
        user_id,
    )


def finish_meeting_process():
    result = finish_meeting()

    if not result or not result.get("finished"):
        return

    send_group_message(
        result.get("message", "会議が終了しました。")
    )

    check_and_announce_win()


# =====================================
# 殺害処理
# =====================================

def begin_kill(reply_token, user_id, target_id):
    """
    殺害操作を確定する。

    ・確定時点で対象者を脱落させる
    ・グループ通知は5分後
    ・通知予約が残っている間は次の殺害を禁止
    """

    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中はこの操作を行えません。")
        return

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ利用できます。")
        return

    if str(user_id) == str(target_id):
        reply_text(reply_token, "自分自身は選択できません。")
        return

    target = get_player_by_user_id(target_id)

    if not target or target.get("alive") != "TRUE":
        reply_text(reply_token, "対象のプレイヤーは選択できません。")
        return

    # 既存予約があればクールタイム中
    pending = get_pending_kill_notification()

    if pending:
        notify_at = parse_jst(
            pending.get("notifyAt")
        )

        if notify_at:
            remaining = max(
                0,
                int((notify_at - now_jst()).total_seconds()) + 1
            )

            minutes = remaining // 60
            seconds = remaining % 60

            reply_text(
                reply_token,
                "現在、殺害のクールタイム中です。\n"
                f"残り約{minutes}分{seconds}秒です。",
            )
        else:
            reply_text(
                reply_token,
                "現在、別の行動が予約されています。",
            )

        return

    # ---------------------------------
    # 5分後の通知を先に予約
    # ---------------------------------

    result = schedule_kill_notification(
        target_id,
        target.get("displayName", "不明"),
        user_id,
    )

    if not result:
        reply_text(
            reply_token,
            "行動を予約できませんでした。",
        )
        return

    # ---------------------------------
    # 対象者を即時脱落させる
    # ---------------------------------

    killed_player = kill_player_by_user_id(target_id)

    if not killed_player:
        clear_pending_kill_notification()

        reply_text(
            reply_token,
            "対象者の脱落処理に失敗したため、殺害を取り消しました。",
        )
        return

    logger.info(
        "殺害確定: killer=%s target=%s notify_at=%s",
        user_id,
        target_id,
        result.get("notifyAt"),
    )

    reply_text(
        reply_token,
        "殺害操作を受け付けました。\n"
        "対象者は脱落しました。\n"
        "グループへの通知は5分後に行われます。\n"
        "次の殺害も5分後まで実行できません。",
    )


def process_pending_kill():
    """
    予約時刻になったらグループに脱落通知を送る。

    脱落処理自体はbegin_kill()で完了しているため、
    ここでは二重に脱落処理を行わない。
    """

    pending = get_pending_kill_notification()

    if not pending:
        return

    try:
        notify_at = pending.get("notifyAt")

        if not notify_at:
            clear_pending_kill_notification()
            return

        notify_time = parse_jst(notify_at)

        if not notify_time:
            clear_pending_kill_notification()
            return

        if now_jst() < notify_time:
            return

        target_id = pending.get("targetId")
        target_name = pending.get("targetDisplayName")

        if not target_id:
            clear_pending_kill_notification()
            return

        target = get_player_by_user_id(target_id)

        if not target:
            clear_pending_kill_notification()
            return

        if target.get("alive") == "TRUE":
            logger.error(
                "通知予約対象が生存状態です。通知のみ実行します: %s",
                target_id,
            )

        # 通知に成功した場合のみ予約を解除する
        sent = send_group_message(
            "【プレイヤー脱落】\n\n"
            f"{target_name or target.get('displayName', 'プレイヤー')}が脱落しました。",
        )

        if not sent:
            logger.warning(
                "脱落通知の送信に失敗しました。次回の監視で再試行します。"
            )
            return

        clear_pending_kill_notification()

        logger.info(
            "殺害通知送信完了: target=%s",
            target_id,
        )

        # ゲーム進行中の場合だけ勝利判定
        if game_is_running():
            check_and_announce_win()

    except Exception:
        logger.exception("殺害通知処理エラー")


# =====================================
# サボタージュ
# =====================================

def begin_sabotage(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中は利用できません。")
        return

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ利用できます。")
        return

    if get_value("sabotageActive") == "true":
        reply_text(reply_token, "すでにサボタージュが発生しています。")
        return

    begin_sabotage_input(user_id)

    reply_text(
        reply_token,
        "サボタージュの内容を入力してください。",
    )


def handle_sabotage_text(reply_token, user_id, text):
    if not waiting_for_text(user_id):
        return False

    finish_input(user_id)

    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return True

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ利用できます。")
        return True

    result = activate_sabotage(text)

    if not result or not result.get("success"):
        message = (
            result.get("message", "サボタージュを開始できませんでした。")
            if isinstance(result, dict)
            else "サボタージュを開始できませんでした。"
        )

        reply_text(reply_token, message)
        return True

    reply_text(
        reply_token,
        result.get("message", "サボタージュを開始しました。"),
    )

    send_group_message(
        "【サボタージュ発生】\n\n" + text
    )

    return True


def handle_resolve_sabotage(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存しているプレイヤーのみ利用できます。")
        return

    result = resolve_sabotage()

    if not result or not result.get("success"):
        message = (
            result.get("message", "対処できませんでした。")
            if isinstance(result, dict)
            else "対処できませんでした。"
        )

        reply_text(reply_token, message)
        return

    reply_text(
        reply_token,
        result.get("message", "サボタージュに対処しました。"),
    )

    send_group_message(
        "【サボタージュ解除】\n\n"
        "サボタージュが解除されました。",
    )


# =====================================
# 状況表示
# =====================================

def show_status(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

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
            task_progress,
        ),
    )


# =====================================
# 設定画面
# =====================================

def show_settings(reply_token):
    reply_flex(
        reply_token,
        build_settings(),
    )


def show_participants(reply_token):
    participants = get_lobby_users()

    reply_flex(
        reply_token,
        build_participants(participants),
    )


def show_role(reply_token, user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        reply_text(reply_token, "現在、役職はありません。")
        return

    players = get_players()

    imposters = [
        p.get("displayName", "不明")
        for p in players
        if p.get("role") == "imposter"
    ]

    reply_flex(
        reply_token,
        build_role(
            player,
            imposters,
        ),
    )


def show_rules(reply_token):
    reply_flex(
        reply_token,
        build_rules(),
    )


# =====================================
# 投票確定
# =====================================

def confirm_vote(reply_token, user_id, target_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if not is_meeting_active():
        reply_text(reply_token, "現在、会議は行われていません。")
        return

    if not is_alive_player(user_id):
        reply_text(reply_token, "生存しているプレイヤーのみ投票できます。")
        return

    target = get_player_by_user_id(target_id)

    if not target or target.get("alive") != "TRUE":
        reply_text(reply_token, "投票対象が見つかりません。")
        return

    result = register_vote(
        user_id,
        target_id,
    )

    if not result:
        reply_text(reply_token, "投票できませんでした。")
        return

    reply_text(
        reply_token,
        "投票を受け付けました。",
    )


# =====================================
# 殺害対象選択
# =====================================

def show_kill_selection(reply_token, user_id):
    if not game_is_running():
        reply_text(reply_token, "ゲーム中ではありません。")
        return

    if is_meeting_active():
        reply_text(reply_token, "会議中は利用できません。")
        return

    if not is_imposter(user_id):
        reply_text(reply_token, "インポスターのみ利用できます。")
        return

    pending = get_pending_kill_notification()

    if pending:
        notify_at = parse_jst(
            pending.get("notifyAt")
        )

        if notify_at:
            remaining = max(
                0,
                int((notify_at - now_jst()).total_seconds()) + 1
            )

            minutes = remaining // 60
            seconds = remaining % 60

            reply_text(
                reply_token,
                "現在、殺害のクールタイム中です。\n"
                f"残り約{minutes}分{seconds}秒です。",
            )
        else:
            reply_text(
                reply_token,
                "現在、別の行動が予約されています。",
            )

        return

    targets = [
        player
        for player in get_alive_players()
        if str(player.get("userId")) != str(user_id)
    ]

    if not targets:
        reply_text(reply_token, "対象となるプレイヤーがいません。")
        return

    reply_flex(
        reply_token,
        build_player_selection(
            "対象を選択",
            targets,
            "kill",
        ),
    )


# =====================================
# Postback処理
# =====================================

def handle_postback(event):
    user_id = event.source.user_id
    reply_token = event.reply_token

    params = parse_qs(event.postback.data)

    action = params.get("action", [""])[0]
    target_id = params.get("target_id", [""])[0]
    task_number = params.get("task_number", [""])[0]

    if action == "status":
        show_status(reply_token, user_id)
        return

    if action == "meeting":
        start_meeting_process(reply_token, user_id)
        return

    if action == "vote":
        show_vote_selection(reply_token, user_id)
        return

    if action == "vote_select":
        if not game_is_running() or not is_meeting_active():
            reply_text(reply_token, "現在、投票できません。")
            return

        target = get_player_by_user_id(target_id)

        if not target or target.get("alive") != "TRUE":
            reply_text(reply_token, "対象のプレイヤーが見つかりません。")
            return

        reply_flex(
            reply_token,
            build_action_confirmation(
                "vote",
                target_id,
                target.get("displayName", "不明"),
            ),
        )
        return

    if action == "vote_confirm":
        confirm_vote(
            reply_token,
            user_id,
            target_id,
        )
        return

    if action == "task_list":
        show_tasks(reply_token, user_id)
        return

    if action == "task_select":
        if not task_number.isdigit():
            reply_text(reply_token, "タスク番号が不正です。")
            return

        show_task_confirmation(
            reply_token,
            user_id,
            int(task_number),
        )
        return

    if action == "task_confirm":
        if not task_number.isdigit():
            reply_text(reply_token, "タスク番号が不正です。")
            return

        confirm_task(
            reply_token,
            user_id,
            int(task_number),
        )
        return

    if action == "kill":
        show_kill_selection(reply_token, user_id)
        return

    if action == "kill_select":
        if not game_is_running() or not is_imposter(user_id):
            reply_text(reply_token, "この操作はできません。")
            return

        if is_meeting_active():
            reply_text(reply_token, "会議中は利用できません。")
            return

        if get_pending_kill_notification():
            reply_text(
                reply_token,
                "現在、殺害のクールタイム中です。",
            )
            return

        target = get_player_by_user_id(target_id)

        if not target or target.get("alive") != "TRUE":
            reply_text(reply_token, "対象のプレイヤーが見つかりません。")
            return

        reply_flex(
            reply_token,
            build_action_confirmation(
                "kill",
                target_id,
                target.get("displayName", "不明"),
            ),
        )
        return

    if action == "kill_confirm":
        begin_kill(
            reply_token,
            user_id,
            target_id,
        )
        return

    if action == "sabotage":
        begin_sabotage(
            reply_token,
            user_id,
        )
        return

    if action == "resolve_sabotage":
        handle_resolve_sabotage(
            reply_token,
            user_id,
        )
        return

    if action == "settings":
        show_settings(reply_token)
        return

    if action == "participants":
        show_participants(reply_token)
        return

    if action == "role":
        show_role(reply_token, user_id)
        return

    if action == "rules":
        show_rules(reply_token)
        return

    if action == "join":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は参加できません。")
            return

        result = join_user(user_id)

        if result:
            reply_text(reply_token, "参加しました。")
        else:
            reply_text(reply_token, "参加できませんでした。")

        return

    if action == "leave":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は離脱できません。")
            return

        result = leave_user(user_id)

        if result:
            reply_text(reply_token, "離脱しました。")
        else:
            reply_text(reply_token, "離脱できませんでした。")

        return

    if action == "start":
        request_game_start(
            reply_token,
            user_id,
        )
        return

    if action == "end":
        if not is_admin(user_id):
            reply_text(reply_token, "管理者のみ実行できます。")
            return

        if not game_is_running():
            reply_text(reply_token, "ゲーム中ではありません。")
            return

        end_game("管理者によってゲームが終了しました。")

        reply_text(reply_token, "ゲームを終了しました。")
        return

    if action == "common_menu":
        try:
            switch_to_common(user_id)
            reply_text(reply_token, "メインメニューに切り替えました。")
        except Exception:
            logger.exception("メニュー切り替えエラー")
            reply_text(reply_token, "メニューを切り替えられませんでした。")

        return

    if action == "role_menu":
        player = get_player_by_user_id(user_id)

        if not player:
            reply_text(reply_token, "役職別メニューを利用できません。")
            return

        try:
            switch_to_role(
                user_id,
                player.get("role"),
            )

            reply_text(reply_token, "役職別メニューに切り替えました。")

        except Exception:
            logger.exception("役職別メニュー切り替えエラー")
            reply_text(reply_token, "メニューを切り替えられませんでした。")

        return

    logger.warning(
        "未対応のPostback action: %s",
        action,
    )


# =====================================
# テキストメッセージ処理
# =====================================

def handle_message(event, destination=None):
    user_id = event.source.user_id
    reply_token = event.reply_token

    mentioned = is_bot_mentioned(
        event,
        destination,
    )

    logger.info(
        "メッセージ受信: source=%s user=%s destination=%s mentioned=%s",
        getattr(event.source, "type", "unknown"),
        user_id,
        destination,
        mentioned,
    )

    if not mentioned:
        logger.info(
            "BOTへのメンションがないため無視: user=%s",
            user_id,
        )
        return

    text = normalize_command_text(
        remove_mentions_from_text(event)
    )

    logger.info(
        "コマンド処理: user=%s text=%s",
        user_id,
        text,
    )

    if not text:
        reply_text(
            reply_token,
            "ご用件を入力してください。\n"
            "「ヘルプ」で操作方法を確認できます。",
        )
        return

    # インポスター人数の入力待ちを優先
    if pending_start_user_id is not None:
        handled = handle_imposter_count_input(
            reply_token,
            user_id,
            text,
        )

        if handled:
            return

    # サボタージュ入力待ち
    if waiting_for_text(user_id):
        handled = handle_sabotage_text(
            reply_token,
            user_id,
            text,
        )

        if handled:
            return

    # リッチメニュー管理（管理者専用）
    if text == "リッチメニュー停止":
        if not is_admin(user_id):
            reply_text(reply_token, "管理者のみ実行できます。")
            return

        result = pause_all_user_menus()
        if result.get("success"):
            reply_text(
                reply_token,
                "リッチメニューを一時停止しました。\n"
                f"解除したユーザー数：{result.get('unlinked', 0)}人\n"
                "メニュー本体・画像・設定は削除していません。\n"
                "再開する場合は「リッチメニュー再開」と送信してください。",
            )
        else:
            reply_text(
                reply_token,
                "停止処理は一部完了しましたが、失敗したユーザーがいます。\n"
                f"解除成功：{result.get('unlinked', 0)}人\n"
                f"失敗：{result.get('failed', 0)}人\n"
                "Renderのログを確認してください。",
            )
        return

    if text == "リッチメニュー再開":
        if not is_admin(user_id):
            reply_text(reply_token, "管理者のみ実行できます。")
            return

        result = resume_all_user_menus()
        if result.get("success"):
            reply_text(
                reply_token,
                "リッチメニューを再開しました。\n"
                f"再設定したユーザー数：{result.get('linked', 0)}人",
            )
        else:
            reply_text(
                reply_token,
                "再開処理は一部完了しましたが、失敗したユーザーがいます。\n"
                f"再設定成功：{result.get('linked', 0)}人\n"
                f"失敗：{result.get('failed', 0)}人\n"
                "Renderのログを確認してください。",
            )
        return

    if text == "リッチメニュー状態":
        if not is_admin(user_id):
            reply_text(reply_token, "管理者のみ実行できます。")
            return

        status_text = "停止中" if not is_rich_menu_enabled() else "有効"
        reply_text(reply_token, f"現在のリッチメニュー：{status_text}")
        return

    # ヘルプ
    if text in ("ヘルプ", "help"):
        reply_text(
            reply_token,
            "【操作方法】\n\n"
            "参加：ゲームに参加\n"
            "離脱：参加を取り消す\n"
            "設定：設定メニューを表示\n"
            "開始：ゲーム開始（管理者のみ）\n"
            "終了：ゲーム終了（管理者のみ）\n\n"
            "ゲーム中の操作はリッチメニューから行えます。",
        )
        return

    # 参加
    if text == "参加":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は参加できません。")
            return

        result = join_user(user_id)

        if result:
            reply_text(reply_token, "参加しました。")
        else:
            reply_text(reply_token, "参加できませんでした。")

        return

    # 離脱
    if text == "離脱":
        if game_is_running():
            reply_text(reply_token, "ゲーム中は離脱できません。")
            return

        result = leave_user(user_id)

        if result:
            reply_text(reply_token, "離脱しました。")
        else:
            reply_text(reply_token, "離脱できませんでした。")

        return

    # 設定
    if text == "設定":
        show_settings(reply_token)
        return

    # ゲーム開始
    if text == "開始":
        request_game_start(
            reply_token,
            user_id,
        )
        return

    # ゲーム終了
    if text == "終了":
        if not is_admin(user_id):
            reply_text(reply_token, "管理者のみ実行できます。")
            return

        if not game_is_running():
            reply_text(reply_token, "ゲーム中ではありません。")
            return

        end_game("管理者によってゲームが終了しました。")

        reply_text(reply_token, "ゲームを終了しました。")
        return

    reply_text(
        reply_token,
        "コマンドが認識できません。\n"
        "「ヘルプ」と送信すると操作方法を確認できます。",
    )


# =====================================
# LINEイベント登録
# =====================================

@handler.add(MessageEvent, message=TextMessage)
def on_message(event, destination=None):
    try:
        handle_message(
            event,
            destination,
        )

    except Exception:
        logger.exception("メッセージ処理エラー")


@handler.add(PostbackEvent)
def on_postback(event):
    try:
        handle_postback(event)

    except Exception:
        logger.exception("Postback処理エラー")


@handler.add(FollowEvent)
def on_follow(event):
    try:
        user_id = event.source.user_id

        profile = None

        try:
            from config.line_client import get_profile
            profile = get_profile(user_id)
        except Exception:
            logger.exception("プロフィール取得エラー")

        display_name = (
            profile.display_name
            if profile
            else "Unknown"
        )

        save_user(
            user_id,
            display_name,
        )

        try:
            linked = switch_to_common(user_id)
            if linked is not False:
                logger.info("友だち追加時のメニュー紐付け成功: %s", user_id)
            else:
                logger.info("リッチメニュー停止中のため友だち追加時の紐付けをスキップ: %s", user_id)

        except Exception:
            logger.exception(
                "友だち追加時のメニュー紐付けエラー"
            )

        push_text(
            user_id,
            "Among Gayへようこそ！\n\n"
            "ゲームに参加する場合は「参加」と送信してください。\n"
            "「ヘルプ」で操作方法を確認できます。",
        )

    except Exception:
        logger.exception("FollowEvent処理エラー")


@handler.add(JoinEvent)
def on_join(event):
    try:
        group_id = getattr(event.source, "group_id", None)

        if group_id:
            set_value("groupId", group_id)

        logger.info(
            "Botがグループに参加しました: %s",
            group_id,
        )

    except Exception:
        logger.exception("JoinEvent処理エラー")


# =====================================
# タイマー監視
# =====================================

async def timer_monitor():
    while True:
        try:
            # 殺害通知はゲーム終了後でも処理する
            process_pending_kill()

            if game_is_running():

                if meeting_expired():
                    finish_meeting_process()

                if sabotage_failed():
                    end_game(
                        "サボタージュの制限時間を超過しました。\n"
                        "インポスター側の勝利です。"
                    )

        except Exception:
            logger.exception("タイマー監視エラー")

        await asyncio.sleep(5)


# =====================================
# FastAPI
# =====================================

@app.get("/")
async def root():
    return {
        "status": "ok",
        "service": "Among Gay",
    }


@app.head("/")
async def root_head():
    return {}


@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get("X-Line-Signature", "")

    body = await request.body()
    body_text = body.decode("utf-8")

    try:
        handler.handle(
            body_text,
            signature,
        )

    except Exception as error:
        logger.exception("Webhook処理エラー")

        raise HTTPException(
            status_code=400,
            detail="Webhook error",
        ) from error

    return "OK"


# =====================================
# 起動・終了処理
# =====================================

@app.on_event("startup")
async def startup_event():
    global timer_task

    logger.info("Among Gay 起動")

    try:
        create_all_rich_menus()

        logger.info("リッチメニュー初期化完了")

        initialize_user_menus()

        logger.info("ユーザー別メニュー初期化完了")

    except Exception:
        logger.exception("リッチメニュー初期化エラー")

    timer_task = asyncio.create_task(
        timer_monitor()
    )


@app.on_event("shutdown")
async def shutdown_event():
    global timer_task
    global pending_start_user_id

    pending_start_user_id = None

    if timer_task:
        timer_task.cancel()

        try:
            await timer_task

        except asyncio.CancelledError:
            pass

    logger.info("Among Gay 停止")
