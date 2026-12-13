import json
import logging
import random

from config.supabase_client import supabase

from services.player_service import (
    get_player_by_user_id,
    is_player_alive,
)

from services.game_state_service import (
    get_total_tasks,
    get_completed_tasks,
    increment_completed_tasks,
    add_game_event,
)

logger = logging.getLogger(__name__)


# =====================================
# タスク取得・割り当て
# =====================================

def get_enabled_tasks():
    """
    有効なタスク一覧を取得する。
    """

    try:
        result = (
            supabase
            .table("tasks")
            .select("id, name")
            .eq("enabled", True)
            .execute()
        )

        return result.data or []

    except Exception:
        logger.exception("タスク一覧の取得に失敗しました")
        return []


def assign_tasks(count=3):
    """
    プレイヤーに割り当てるタスク名をランダムに取得する。
    """

    tasks = get_enabled_tasks()

    if not tasks:
        return []

    count = max(0, int(count))
    count = min(count, len(tasks))

    selected = random.sample(tasks, count)

    return [
        task["name"]
        for task in selected
    ]


# =====================================
# タスクデータ変換
# =====================================

def _decode_task_records(tasks):
    """
    保存形式の違いを吸収してタスク一覧に変換する。
    """

    if tasks is None:
        return []

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            tasks = []

    if isinstance(tasks, dict):
        tasks = tasks.get("items", [])

    if not isinstance(tasks, list):
        return []

    decoded = []

    for index, task in enumerate(tasks, start=1):

        if isinstance(task, str):
            decoded.append({
                "number": index,
                "name": task,
                "completed": False,
            })

        elif isinstance(task, dict):
            name = task.get("name", "")

            if not name:
                continue

            try:
                number = int(task.get("number", index))
            except (TypeError, ValueError):
                number = index

            decoded.append({
                "number": number,
                "name": str(name),
                "completed": bool(task.get("completed", False)),
            })

    return decoded


def encode_tasks(tasks):
    """
    Supabase保存用のJSON形式に変換する。
    """

    return {
        "items": _decode_task_records(tasks)
    }


# =====================================
# プレイヤーのタスク取得
# =====================================

def get_player_tasks(user_id):
    """
    指定プレイヤーのタスク一覧を取得する。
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
        1 for task in tasks
        if task["completed"]
    )

    return {
        "completed": completed,
        "total": total,
        "remaining": total - completed,
    }


def get_completed_task_numbers(user_id):
    """
    完了済みタスク番号を取得する。
    """

    tasks = get_player_tasks(user_id)

    return [
        task["number"]
        for task in tasks
        if task["completed"]
    ]


def get_completed_count(user_id):
    """
    個人の完了済みタスク数を取得する。
    """

    return get_task_progress(user_id)["completed"]


# =====================================
# タスク完了処理
# =====================================

def complete_task(user_id, task_number):
    """
    タスクを完了する。

    ・クルーは個人進捗と全体進捗を更新
    ・チンポスターは個人進捗のみ更新
    ・二重完了や不正な番号を防止する
    """

    user_id = str(user_id)

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return {
            "success": False,
            "message": "タスク番号が正しくありません。",
        }

    player = get_player_by_user_id(user_id)

    if not player:
        return {
            "success": False,
            "message": "プレイヤーが見つかりません。",
        }

    if not is_player_alive(user_id):
        return {
            "success": False,
            "message": "脱落したプレイヤーはタスクを実行できません。",
        }

    role = player.get("role")

    if role not in ("crew", "imposter"):
        return {
            "success": False,
            "message": "このプレイヤーはタスクを実行できません。",
        }

    tasks = _decode_task_records(
        player.get("tasks")
    )

    target_task = None

    for task in tasks:
        if task["number"] == task_number:
            target_task = task
            break

    if target_task is None:
        return {
            "success": False,
            "message": "指定されたタスクが見つかりません。",
        }

    if target_task["completed"]:
        return {
            "success": False,
            "message": "このタスクはすでに完了しています。",
        }

    target_task["completed"] = True

    completed_count = sum(
        1 for task in tasks
        if task["completed"]
    )

    try:
        result = (
            supabase
            .table("players")
            .update({
                "tasks": encode_tasks(tasks),
                "completed_tasks": completed_count,
            })
            .eq("user_id", user_id)
            .eq("alive", True)
            .execute()
        )

        if not result.data:
            return {
                "success": False,
                "message": "タスクの更新に失敗しました。",
            }

    except Exception:
        logger.exception("タスク更新に失敗しました")

        return {
            "success": False,
            "message": "タスクの更新中にエラーが発生しました。",
        }

    # 全体進捗を増やすのはクルーだけ
    if role == "crew":
        increment_completed_tasks()

    # イベント記録
    add_game_event(
        f"{player.get('displayName', 'プレイヤー')}がタスクを完了しました。"
    )

    progress = get_task_progress(user_id)

    return {
        "success": True,
        "message": "タスクを完了しました。",
        "task": target_task,
        "completed": progress["completed"],
        "total": progress["total"],
        "global_completed": get_completed_tasks(),
        "global_total": get_total_tasks(),
    }


# =====================================
# タスク表示メッセージ
# =====================================

def build_task_message(tasks):
    """
    タスク一覧と進捗を表示する文章を作成する。
    """

    tasks = _decode_task_records(tasks)

    if not tasks:
        return "現在、割り当てられているタスクはありません。"

    completed = sum(
        1 for task in tasks
        if task["completed"]
    )

    lines = [
        "【タスク一覧】",
        "",
    ]

    for task in tasks:

        if task["completed"]:
            mark = "✓"
            status = "完了"
        else:
            mark = "□"
            status = "未完了"

        lines.append(
            f"{mark} {task['number']}. {task['name']}（{status}）"
        )

    lines.extend([
        "",
        f"個人進捗：{completed}/{len(tasks)}",
        f"全体進捗：{get_completed_tasks()}/{get_total_tasks()}",
    ])

    return "\n".join(lines)
