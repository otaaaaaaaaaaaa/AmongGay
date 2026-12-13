import json
import logging
import random

from config.supabase_client import supabase

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
    set_completed_tasks,
    add_game_event,
)

logger = logging.getLogger(__name__)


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
        if row.get("name")
    ]


def assign_tasks(count=3):
    available_tasks = get_enabled_tasks()

    if not available_tasks:
        return []

    count = max(1, int(count))
    count = min(count, len(available_tasks))

    return random.sample(available_tasks, count)


def encode_tasks(tasks):
    return json.dumps(
        {
            "items": [
                {
                    "name": str(task),
                    "completed": False,
                }
                for task in tasks
            ]
        },
        ensure_ascii=False,
    )


def _decode_task_records(tasks):
    if tasks is None:
        return []

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            # 旧形式の文字列にも対応
            tasks = [
                item.strip()
                for item in tasks.split("|")
                if item.strip()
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


def get_task_progress(user_id):
    tasks = get_player_tasks(user_id)

    personal_completed = sum(
        1 for task in tasks if task["completed"]
    )

    personal_total = len(tasks)

    global_completed = get_completed_tasks()
    global_total = get_total_tasks()

    return {
        "personal_completed": personal_completed,
        "personal_total": personal_total,
        "personal_remaining": max(
            0,
            personal_total - personal_completed,
        ),
        "global_completed": global_completed,
        "global_total": global_total,
        "global_remaining": max(
            0,
            global_total - global_completed,
        ),
    }


def get_completed_task_numbers(user_id):
    tasks = get_player_tasks(user_id)

    return [
        index
        for index, task in enumerate(tasks, 1)
        if task["completed"]
    ]


def get_completed_count(user_id):
    tasks = get_player_tasks(user_id)

    return sum(
        1 for task in tasks if task["completed"]
    )


def complete_task(user_id, task_number):
    """
    タスクを完了扱いにする。

    戻り値:
      None  プレイヤーまたは番号が不正
      False すでに完了済み
      int   完了後の個人タスク数

    アナルーのタスクだけが全体進捗に加算される。
    """
    user_id = str(user_id)

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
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

    row = response.data[0]
    tasks = _decode_task_records(row.get("tasks"))

    if task_number < 1 or task_number > len(tasks):
        return None

    selected_task = tasks[task_number - 1]

    if selected_task["completed"]:
        return False

    selected_task["completed"] = True

    completed_count = sum(
        1 for task in tasks if task["completed"]
    )

    update_response = (
        supabase.table("players")
        .update({
            "tasks": {"items": tasks},
            "completed_tasks": completed_count,
        })
        .eq("user_id", user_id)
        .execute()
    )

    if not update_response.data:
        logger.error(
            "タスク更新に失敗しました: user_id=%s",
            user_id,
        )
        return None

    role = str(row.get("role") or "").lower()
    display_name = str(row.get("display_name") or "プレイヤー")
    task_name = selected_task["name"]

    if role == "crew":
        current_completed = get_completed_tasks()
        set_completed_tasks(current_completed + 1)

    try:
        add_game_event(
            f"{display_name} がタスク「{task_name}」を完了"
        )
    except Exception:
        logger.exception("タスク履歴の記録に失敗しました。")

    logger.info(
        "タスク完了: user_id=%s task=%s",
        user_id,
        task_name,
    )

    return completed_count


def build_task_message(tasks):
    records = _decode_task_records(tasks)

    if not records:
        return "割り当てられたタスクはありません。"

    lines = ["【あなたのタスク】"]

    for index, task in enumerate(records, 1):
        mark = "✅" if task["completed"] else "⬜"
        lines.append(
            f"{index}. {mark} {task['name']}"
        )

    completed = sum(
        1 for task in records if task["completed"]
    )

    lines.append("")
    lines.append(
        f"個人進捗: {completed} / {len(records)}"
    )

    return "\n".join(lines)
