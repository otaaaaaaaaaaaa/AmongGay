
import json
import logging
import random

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# 有効なタスク一覧を取得
# =====================================

def get_enabled_tasks():
    """
    Supabaseのtasksテーブルから
    有効になっているタスク名を取得する。
    """

    response = (
        supabase
        .table("tasks")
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


# =====================================
# タスク割り当て
# =====================================

def assign_tasks(count=3):
    """
    有効なタスクから指定数をランダムに割り当てる。
    """

    available_tasks = get_enabled_tasks()

    if not available_tasks:
        return []

    actual_count = min(
        int(count),
        len(available_tasks)
    )

    return random.sample(
        available_tasks,
        actual_count
    )


# =====================================
# タスクデータのJSON変換
# =====================================

def encode_tasks(tasks):
    """
    タスク一覧をJSON文字列に変換する。
    """

    records = [
        {
            "name": task,
            "completed": False
        }
        for task in tasks
    ]

    return json.dumps(
        {"items": records},
        ensure_ascii=False
    )


# =====================================
# タスクデータの読み込み
# =====================================

def _decode_task_records(tasks):
    """
    JSON形式のタスクデータを読み込む。

    旧形式のパイプ区切り文字列にも対応する。
    """

    if not tasks:
        return []

    # 文字列の場合はJSONとして読み込む
    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            # 旧形式への互換対応
            return [
                {
                    "name": name.strip(),
                    "completed": False
                }
                for name in tasks.split("|")
                if name.strip()
            ]

    # JSONオブジェクト
    if isinstance(tasks, dict):
        items = tasks.get("items", [])

    # リスト形式
    elif isinstance(tasks, list):
        items = tasks

    else:
        return []

    if not isinstance(items, list):
        return []

    records = []

    for item in items:
        if isinstance(item, str):
            records.append({
                "name": item,
                "completed": False
            })

        elif isinstance(item, dict):
            name = item.get("name")

            if not name:
                continue

            records.append({
                "name": str(name),
                "completed": bool(
                    item.get("completed", False)
                )
            })

    return records


# =====================================
# プレイヤーのタスク取得
# =====================================

def get_player_tasks(user_id):
    """
    指定したプレイヤーのタスク一覧を取得する。
    """

    user_id = str(user_id)

    response = (
        supabase
        .table("players")
        .select("tasks")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return []

    return _decode_task_records(
        response.data[0].get("tasks")
    )


# =====================================
# 完了済みタスク番号取得
# =====================================

def get_completed_task_numbers(user_id):
    """
    完了済みタスクの番号を取得する。
    番号は1から始まる。
    """

    tasks = get_player_tasks(user_id)

    return [
        index
        for index, task in enumerate(tasks, start=1)
        if task.get("completed")
    ]


# =====================================
# 完了済みタスク数取得
# =====================================

def get_completed_count(user_id):
    """
    指定したプレイヤーの完了済みタスク数を取得する。
    """

    tasks = get_player_tasks(user_id)

    return sum(
        1
        for task in tasks
        if task.get("completed")
    )


# =====================================
# 全体の完了タスク数を加算
# =====================================

def _increment_global_completed_tasks():
    """
    game_stateのcompletedTasksを1増やす。
    """

    response = (
        supabase
        .table("game_state")
        .select("value")
        .eq("key", "completedTasks")
        .limit(1)
        .execute()
    )

    if response.data:
        current_value = int(
            response.data[0].get("value") or 0
        )

        new_value = current_value + 1

        supabase.table("game_state").update({
            "value": str(new_value)
        }).eq(
            "key", "completedTasks"
        ).execute()

    else:
        supabase.table("game_state").insert({
            "key": "completedTasks",
            "value": "1"
        }).execute()

    logger.info(
        "全体タスク完了数を更新しました"
    )


# =====================================
# タスク完了処理
# =====================================

def complete_task(user_id, task_number):
    """
    指定したプレイヤーのタスクを完了状態にする。

    戻り値：
    None  = プレイヤーが存在しない、または番号が不正
    False = すでに完了している
    int   = 完了後のタスク数
    """

    user_id = str(user_id)

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return None

    if task_number < 1:
        return None

    # プレイヤー取得
    response = (
        supabase
        .table("players")
        .select("user_id, role, tasks, completed_tasks")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    player = response.data[0]

    # タスク一覧取得
    tasks = _decode_task_records(
        player.get("tasks")
    )

    if task_number > len(tasks):
        return None

    # 対象タスク
    target_task = tasks[task_number - 1]

    # 二重完了防止
    if target_task["completed"]:
        return False

    # 完了状態に変更
    target_task["completed"] = True

    completed_count = sum(
        1
        for task in tasks
        if task["completed"]
    )

    # SupabaseのJSONBへ保存
    supabase.table("players").update({
        "tasks": {
            "items": tasks
        },
        "completed_tasks": completed_count
    }).eq(
        "user_id", user_id
    ).execute()

    # クルーのタスクだけ全体進捗に加算
    if player.get("role") == "crew":
        _increment_global_completed_tasks()

    logger.info(
        "タスク完了: user_id=%s task=%s",
        user_id,
        task_number
    )

    return completed_count


# =====================================
# タスク一覧メッセージ作成
# =====================================

def build_task_message(tasks):
    """
    タスク一覧をLINE送信用の文章にする。
    """

    records = _decode_task_records(tasks)

    if not records:
        return "現在、割り当てられているタスクはありません。"

    lines = ["【タスク一覧】"]

    for index, task in enumerate(records, start=1):
        if task["completed"]:
            status = "完了"
        else:
            status = "未完了"

        lines.append(
            f"{index}. {task['name']} [{status}]"
        )

    completed_count = sum(
        1
        for task in records
        if task["completed"]
    )

    lines.append("")
    lines.append(
        f"進捗：{completed_count}/{len(records)}"
    )

    return "\n".join(lines)
