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
    Supabaseから有効なタスクを取得する。
    """

    try:
        response = (
            supabase
            .table("tasks")
            .select("id, name")
            .eq("enabled", True)
            .execute()
        )

        tasks = response.data or []

        result = []

        for task in tasks:
            name = str(task.get("name") or "").strip()

            if name:
                result.append(name)

        logger.info(
            "有効タスク取得成功: %s件",
            len(result),
        )

        return result

    except Exception:
        logger.exception(
            "有効タスクの取得に失敗しました"
        )
        raise


def assign_tasks(count=3):
    """
    指定数のタスクをランダムに割り当てる。

    指定数を確保できない場合は例外にする。
    """

    try:
        count = int(count)
    except (TypeError, ValueError):
        raise ValueError("タスク数が不正です。")

    if count <= 0:
        raise ValueError("タスク数は1以上にしてください。")

    tasks = get_enabled_tasks()

    if len(tasks) < count:
        raise ValueError(
            "有効なタスクが不足しています。"
            f"必要数:{count}件 / 登録数:{len(tasks)}件"
        )

    return random.sample(tasks, count)


# =====================================
# タスクデータ変換
# =====================================

def _decode_task_records(tasks):
    """
    DBに保存されたタスクを統一形式に変換する。
    """

    if tasks is None:
        return []

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (TypeError, ValueError):
            logger.exception(
                "タスクデータのJSON解析に失敗しました"
            )
            return []

    if isinstance(tasks, dict):
        tasks = tasks.get("items", [])

    if not isinstance(tasks, list):
        return []

    result = []

    for index, task in enumerate(tasks, start=1):
        if isinstance(task, str):
            name = task
            completed = False
            number = index

        elif isinstance(task, dict):
            name = str(
                task.get("name", "不明なタスク")
            )

            completed = bool(
                task.get("completed", False)
            )

            try:
                number = int(
                    task.get("number", index)
                )
            except (TypeError, ValueError):
                number = index

        else:
            continue

        result.append({
            "number": number,
            "name": name,
            "completed": completed,
        })

    return result


def encode_tasks(tasks):
    """
    DB保存用の形式に変換する。
    """

    return {
        "items": _decode_task_records(tasks)
    }


# =====================================
# プレイヤーのタスク取得
# =====================================

def get_player_tasks(user_id):
    """
    プレイヤー個人のタスク一覧を取得する。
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

    completed = sum(
        1 for task in tasks
        if task["completed"]
    )

    total = len(tasks)

    return {
        "completed": completed,
        "total": total,
        "remaining": total - completed,
    }


# =====================================
# タスク完了
# =====================================

def complete_task(user_id, task_number):
    """
    指定されたタスクを完了する。

    クルー:
        個人進捗と全体進捗の両方を更新する。

    インポスター:
        個人進捗だけを更新する。
    """

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return {
            "success": False,
            "message": "タスク番号が不正です。",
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
            "message": "脱落したプレイヤーはタスクを完了できません。",
        }

    role = player.get("role")

    if role not in ("crew", "imposter"):
        return {
            "success": False,
            "message": "プレイヤーの役職を確認できません。",
        }

    tasks = _decode_task_records(
        player.get("tasks")
    )

    target = None

    for task in tasks:
        if task["number"] == task_number:
            target = task
            break

    if target is None:
        return {
            "success": False,
            "message": "指定されたタスクが見つかりません。",
        }

    if target["completed"]:
        return {
            "success": False,
            "message": "このタスクはすでに完了しています。",
        }

    target["completed"] = True

    completed_count = sum(
        1 for task in tasks
        if task["completed"]
    )

    # ---------------------------------
    # 個人タスクの状態をDBに保存
    # ---------------------------------

    try:
        response = (
            supabase
            .table("players")
            .update({
                "tasks": encode_tasks(tasks),
                "completed_tasks": completed_count,
            })
            .eq("user_id", str(user_id))
            .eq("alive", True)
            .select("user_id")
            .execute()
        )

        if not response.data:
            return {
                "success": False,
                "message": "タスクの保存に失敗しました。",
            }

    except Exception:
        logger.exception(
            "タスク保存失敗: user_id=%s",
            user_id,
        )

        return {
            "success": False,
            "message": "タスクの保存中にエラーが発生しました。",
        }

    # ---------------------------------
    # クルーだけ全体進捗を加算
    # ---------------------------------

    if role == "crew":
        try:
            increment_completed_tasks()

        except Exception:
            logger.exception(
                "全体タスク進捗の更新に失敗しました"
            )

            return {
                "success": False,
                "message": (
                    "個人タスクは保存されましたが、"
                    "全体進捗の更新に失敗しました。"
                    "管理者に確認してください。"
                ),
            }

    # ---------------------------------
    # イベント記録
    # ---------------------------------

    try:
        add_game_event(
            "task",
            f"{player.get('displayName', 'プレイヤー')}がタスクを完了しました。",
        )

    except Exception:
        logger.exception(
            "タスク完了イベントの記録に失敗しました"
        )

    global_total = get_total_tasks()
    global_completed = get_completed_tasks()

    return {
        "success": True,
        "message": "タスクを完了しました。",
        "role": role,
        "tasks": tasks,
        "personal_completed": completed_count,
        "personal_total": len(tasks),
        "global_completed": global_completed,
        "global_total": global_total,
    }


# =====================================
# タスク表示用メッセージ
# =====================================

def build_task_message(tasks):
    """
    タスク一覧と進捗をテキスト形式で作成する。
    """

    tasks = _decode_task_records(tasks)

    lines = ["【あなたのタスク】"]

    if not tasks:
        lines.append("タスクはありません。")

    else:
        for task in tasks:
            status = (
                "完了"
                if task["completed"]
                else "未完了"
            )

            lines.append(
                f'{task["number"]}. {task["name"]} [{status}]'
            )

    completed = sum(
        1 for task in tasks
        if task["completed"]
    )

    lines.append("")
    lines.append(
        f"個人進捗：{completed}/{len(tasks)} 完了"
    )

    lines.append(
        f"全体進捗：{get_completed_tasks()}/{get_total_tasks()} 完了"
    )

    return "\n".join(lines)
