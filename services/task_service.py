
import json
import logging
import random

from config.supabase_client import supabase

from services.game_state_service import (
    add_game_event,
    get_total_tasks,
    get_completed_tasks,
    set_completed_tasks,
)

logger = logging.getLogger(__name__)


# =====================================
# タスク取得・割り当て
# =====================================

def get_enabled_tasks():
    response = (
        supabase.table("tasks")
        .select("name")
        .eq("enabled", True)
        .order("id")
        .execute()
    )

    return [
        row["name"]
        for row in (response.data or [])
    ]


def assign_tasks(count=3):
    tasks = get_enabled_tasks()

    if not tasks:
        return []

    return random.sample(
        tasks,
        min(count, len(tasks))
    )


def encode_tasks(tasks):
    return json.dumps(
        {
            "items": [
                {
                    "name": task,
                    "completed": False,
                }
                for task in tasks
            ]
        },
        ensure_ascii=False
    )


# =====================================
# タスクデータ変換
# =====================================

def _decode_task_records(tasks):
    if tasks is None:
        return []

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            tasks = [
                item
                for item in tasks.split("|")
                if item
            ]

    if isinstance(tasks, dict):
        tasks = tasks.get("items", [])

    if not isinstance(tasks, list):
        return []

    result = []

    for item in tasks:
        if isinstance(item, str):
            result.append({
                "name": item,
                "completed": False,
            })

        elif isinstance(item, dict):
            name = str(item.get("name") or "").strip()

            if not name:
                continue

            result.append({
                "name": name,
                "completed": bool(item.get("completed", False)),
            })

    return result


# =====================================
# プレイヤーのタスク取得
# =====================================

def get_player_tasks(user_id):
    response = (
        supabase.table("players")
        .select("tasks")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    if not response.data:
        return []

    return _decode_task_records(
        response.data[0].get("tasks")
    )


def get_completed_task_numbers(user_id):
    tasks = get_player_tasks(user_id)

    return [
        index
        for index, task in enumerate(tasks, 1)
        if task["completed"]
    ]


def get_completed_count(user_id):
    return len(get_completed_task_numbers(user_id))


def get_task_progress(user_id):
    tasks = get_player_tasks(user_id)

    personal_completed = sum(
        1
        for task in tasks
        if task["completed"]
    )

    personal_total = len(tasks)

    global_completed = get_completed_tasks()
    global_total = get_total_tasks()

    return {
        "personal_completed": personal_completed,
        "personal_total": personal_total,
        "personal_remaining": max(
            0,
            personal_total - personal_completed
        ),
        "global_completed": global_completed,
        "global_total": global_total,
        "global_remaining": max(
            0,
            global_total - global_completed
        ),
    }


# =====================================
# 全体タスク進捗
# =====================================

def _increment_global_completed_tasks():
    current = get_completed_tasks()
    total = get_total_tasks()

    if current >= total:
        return current

    new_value = current + 1

    set_completed_tasks(new_value)

    return new_value


# =====================================
# タスク完了
# =====================================

def complete_task(user_id, task_number):
    user_id = str(user_id)

    try:
        task_number = int(task_number)
    except (ValueError, TypeError):
        return None

    response = (
        supabase.table("players")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    player = response.data[0]

    tasks = _decode_task_records(
        player.get("tasks")
    )

    if task_number < 1 or task_number > len(tasks):
        return None

    task = tasks[task_number - 1]

    if task["completed"]:
        return False

    task["completed"] = True

    completed_count = sum(
        1
        for item in tasks
        if item["completed"]
    )

    (
        supabase.table("players")
        .update({
            "tasks": {"items": tasks},
            "completed_tasks": completed_count,
        })
        .eq("user_id", user_id)
        .execute()
    )

    role = str(player.get("role") or "").lower()

    # アナルーのタスクだけ全体進捗に加算
    if role == "crew":
        _increment_global_completed_tasks()

    display_name = str(
        player.get("display_name") or "プレイヤー"
    )

    task_name = task["name"]

    add_game_event(
        f"{display_name} がタスク「{task_name}」を完了"
    )

    logger.info(
        "タスク完了: %s / %s",
        user_id,
        task_name
    )

    return completed_count


# =====================================
# タスク表示
# =====================================

def build_task_message(tasks):
    records = _decode_task_records(tasks)

    if not records:
        return "現在、割り当てられたタスクはありません。"

    lines = ["【タスク一覧】"]

    for index, task in enumerate(records, 1):
        mark = "☑" if task["completed"] else "□"

        lines.append(
            f"{mark} {index}. {task['name']}"
        )

    completed = sum(
        1
        for task in records
        if task["completed"]
    )

    lines.append("")
    lines.append(
        f"個人進捗：{completed}/{len(records)}"
    )

    progress = get_task_progress_for_records(records)

    lines.append(
        f"全体進捗：{progress['global_completed']}"
        f"/{progress['global_total']}"
    )

    return "\n".join(lines)


def get_task_progress_for_records(records):
    return {
        "global_completed": get_completed_tasks(),
        "global_total": get_total_tasks(),
    }
