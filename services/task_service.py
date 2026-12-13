import json
import logging
import random

from config.supabase_client import supabase

from services.player_service import (
    get_player_by_user_id,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
    increment_completed_tasks,
    add_game_event,
)


logger = logging.getLogger(__name__)

TABLE_NAME = "tasks"
PLAYER_TABLE = "players"

DEFAULT_TASK_COUNT = 3


# =====================================
# データ変換
# =====================================

def _decode_task_records(value):
    """
    タスクデータをリスト形式に変換する。
    """

    if value is None:
        return []

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(value, dict):
        value = value.get("items", [])

    if not isinstance(value, list):
        return []

    records = []

    for index, task in enumerate(value, start=1):

        if isinstance(task, str):
            records.append({
                "number": index,
                "name": task,
                "completed": False,
            })
            continue

        if not isinstance(task, dict):
            continue

        records.append({
            "number": int(
                task.get("number", index)
            ),
            "name": str(
                task.get("name", "不明なタスク")
            ),
            "completed": bool(
                task.get("completed", False)
            ),
        })

    return records


def encode_tasks(task_data):
    """
    タスクをSupabase保存用のJSON形式にする。
    """

    records = _decode_task_records(task_data)

    return {
        "items": records
    }


# =====================================
# タスク一覧
# =====================================

def get_enabled_tasks():
    """
    有効なタスク一覧を取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("id, name")
            .eq("enabled", True)
            .execute()
        )

        return [
            row.get("name")
            for row in (result.data or [])
            if row.get("name")
        ]

    except Exception:
        logger.exception("タスク一覧の取得に失敗しました")
        return []


def assign_tasks(count=DEFAULT_TASK_COUNT):
    """
    有効なタスクからランダムに割り当てる。

    戻り値:
        タスク名のリスト
    """

    try:
        count = int(count)
    except (TypeError, ValueError):
        count = DEFAULT_TASK_COUNT

    if count <= 0:
        return []

    tasks = get_enabled_tasks()

    if not tasks:
        logger.warning("有効なタスクが登録されていません。")
        return []

    selected_count = min(
        count,
        len(tasks)
    )

    return random.sample(
        tasks,
        selected_count
    )


# =====================================
# プレイヤータスク取得
# =====================================

def get_player_tasks(user_id):
    """
    プレイヤーに割り当てられたタスクを取得する。
    """

    player = get_player_by_user_id(user_id)

    if not player:
        return []

    return _decode_task_records(
        player.get("tasks")
    )


def get_task_progress(user_id):
    """
    個人のタスク進捗を取得する。
    """

    tasks = get_player_tasks(user_id)

    total = len(tasks)

    completed = sum(
        1
        for task in tasks
        if task.get("completed")
    )

    return {
        "completed": completed,
        "total": total,
        "remaining": total - completed,
    }


def get_completed_task_numbers(user_id):
    """
    完了済みタスク番号一覧を取得する。
    """

    tasks = get_player_tasks(user_id)

    return [
        task["number"]
        for task in tasks
        if task.get("completed")
    ]


def get_completed_count(user_id):
    """
    個人の完了済みタスク数を取得する。
    """

    progress = get_task_progress(user_id)

    return progress["completed"]


# =====================================
# タスク完了
# =====================================

def complete_task(user_id, task_number):
    """
    指定タスクを完了する。
    """

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return False

    player = get_player_by_user_id(user_id)

    if not player:
        return False

    if player.get("alive") != "TRUE":
        return False

    if player.get("role") != "crew":
        return False

    tasks = get_player_tasks(user_id)

    target_task = None

    for task in tasks:
        if task["number"] == task_number:
            target_task = task
            break

    if not target_task:
        return False

    if target_task.get("completed"):
        return False

    target_task["completed"] = True

    completed_count = sum(
        1
        for task in tasks
        if task.get("completed")
    )

    try:
        result = (
            supabase.table(PLAYER_TABLE)
            .update({
                "tasks": encode_tasks(tasks),
                "completed_tasks": completed_count,
            })
            .eq("user_id", str(user_id))
            .eq("alive", True)
            .execute()
        )

        if not result.data:
            return False

        increment_completed_tasks()

        task_name = target_task.get(
            "name",
            "タスク"
        )

        add_game_event(
            f"{player.get('displayName', 'プレイヤー')}が"
            f"タスク「{task_name}」を完了しました。"
        )

        return True

    except Exception:
        logger.exception("タスク完了処理に失敗しました")
        return False


# =====================================
# タスク表示
# =====================================

def build_task_message(tasks):
    """
    個人に送信するタスク一覧メッセージを作成する。
    """

    records = _decode_task_records(tasks)

    if not records:
        return "現在、割り当てられているタスクはありません。"

    completed = sum(
        1
        for task in records
        if task.get("completed")
    )

    total = len(records)

    lines = [
        "【あなたのタスク】",
        "",
    ]

    for task in records:
        number = task["number"]
        name = task["name"]

        if task.get("completed"):
            status = "完了"
        else:
            status = "未完了"

        lines.append(
            f"{number}. {name}  [{status}]"
        )

    lines.extend([
        "",
        f"個人進捗：{completed}/{total}",
        (
            "全体進捗："
            f"{get_completed_tasks()}/{get_total_tasks()}"
        ),
    ])

    return "\n".join(lines)
