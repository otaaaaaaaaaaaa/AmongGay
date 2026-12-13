
import json
import logging
import random

from config.supabase_client import supabase
from services.player_service import get_player_by_user_id
from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
    set_completed_tasks,
    add_game_event,
)

logger = logging.getLogger(__name__)

TASKS_PER_PLAYER = 3


def get_enabled_tasks():
    response = (
        supabase.table("tasks")
        .select("id,name")
        .eq("enabled", True)
        .order("id")
        .execute()
    )

    return response.data or []


def assign_tasks(count=TASKS_PER_PLAYER):
    available = get_enabled_tasks()

    if not available:
        logger.warning("有効なタスクが登録されていません")
        return []

    selected = random.sample(
        available,
        min(max(0, int(count)), len(available)),
    )

    return [task["name"] for task in selected]


def encode_tasks(task_data):
    """
    タスク名のリスト、タスク辞書、JSON文字列を
    Supabase JSONB用の辞書に統一する。
    """
    if isinstance(task_data, str):
        try:
            task_data = json.loads(task_data)
        except (TypeError, ValueError):
            task_data = []

    if isinstance(task_data, dict):
        raw_items = task_data.get("items", [])
    elif isinstance(task_data, list):
        raw_items = task_data
    else:
        raw_items = []

    items = []

    for index, item in enumerate(raw_items, start=1):
        if isinstance(item, str):
            name = item
            completed = False
            number = index
        elif isinstance(item, dict):
            name = item.get("name", "")
            completed = bool(item.get("completed", False))
            number = int(item.get("number", index))
        else:
            continue

        if not name:
            continue

        items.append({
            "number": number,
            "name": str(name),
            "completed": completed,
        })

    return {"items": items}


def _decode_task_records(value):
    return encode_tasks(value)["items"]


def get_player_tasks(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return []

    return _decode_task_records(player.get("tasks"))


def get_task_progress(user_id):
    tasks = get_player_tasks(user_id)

    completed = sum(
        1 for task in tasks
        if task.get("completed")
    )

    total = len(tasks)

    return {
        "completed": completed,
        "total": total,
        "remaining": total - completed,
    }


def get_completed_task_numbers(user_id):
    return [
        task["number"]
        for task in get_player_tasks(user_id)
        if task.get("completed")
    ]


def get_completed_count(user_id):
    return get_task_progress(user_id)["completed"]


def complete_task(user_id, task_number):
    """
    指定番号のタスクを完了扱いにする。
    成功時 True、失敗時 False。
    """
    player = get_player_by_user_id(user_id)

    if not player:
        return False

    if player["alive"] != "TRUE":
        return False

    if player["role"] != "crew":
        return False

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return False

    tasks = get_player_tasks(user_id)

    target = next(
        (
            task for task in tasks
            if task["number"] == task_number
        ),
        None,
    )

    if not target or target.get("completed"):
        return False

    target["completed"] = True

    new_task_data = {"items": tasks}

    (
        supabase.table("players")
        .update({
            "tasks": new_task_data,
            "completed_tasks": sum(
                1 for task in tasks
                if task.get("completed")
            ),
        })
        .eq("user_id", str(user_id))
        .execute()
    )

    # クルーのタスクだけ全体進捗に加算する
    current_completed = int(get_completed_tasks() or 0)
    set_completed_tasks(current_completed + 1)

    add_game_event(
        f"{player['displayName']} がタスクを完了しました。"
    )

    return True


def build_task_message(tasks):
    task_records = _decode_task_records(tasks)

    if not task_records:
        return "タスクはありません。"

    lines = ["【あなたのタスク】"]

    for task in task_records:
        mark = "済" if task.get("completed") else "未"
        lines.append(
            f"{task['number']}. {task['name']} [{mark}]"
        )

    completed = sum(
        1 for task in task_records
        if task.get("completed")
    )

    lines.append("")
    lines.append(
        f"個人進捗：{completed}/{len(task_records)}"
    )

    total = int(get_total_tasks() or 0)
    global_completed = int(get_completed_tasks() or 0)

    lines.append(
        f"全体進捗：{global_completed}/{total}"
    )

    return "\n".join(lines)
