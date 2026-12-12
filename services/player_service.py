
import json
import logging

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# 内部処理
# =====================================

def _convert_player(row):
    """
    Supabaseのデータを既存コードと互換性のある形式に変換する。
    """

    tasks = row.get("tasks")

    if tasks is None:
        tasks = {"items": []}

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            tasks = {"items": []}

    return {
        "userId": str(row.get("user_id") or ""),
        "displayName": str(row.get("display_name") or ""),
        "role": str(row.get("role") or ""),
        "alive": "TRUE" if row.get("alive") else "FALSE",
        "tasks": json.dumps(tasks, ensure_ascii=False),
        "completedTasks": int(row.get("completed_tasks") or 0),
        "vote": row.get("vote")
    }


def _get_player_rows():
    response = (
        supabase
        .table("players")
        .select("*")
        .order("created_at")
        .execute()
    )

    return response.data or []


# =====================================
# プレイヤー一覧取得
# =====================================

def get_players():
    rows = _get_player_rows()

    return [
        _convert_player(row)
        for row in rows
    ]


# =====================================
# 生存プレイヤー一覧取得
# =====================================

def get_alive_players():
    response = (
        supabase
        .table("players")
        .select("*")
        .eq("alive", True)
        .order("created_at")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


# =====================================
# 表示名からプレイヤー取得
# =====================================

def get_player_by_name(display_name):
    display_name = str(display_name).strip()

    response = (
        supabase
        .table("players")
        .select("*")
        .eq("display_name", display_name)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return _convert_player(response.data[0])


# =====================================
# LINEユーザーIDからプレイヤー取得
# =====================================

def get_player_by_user_id(user_id):
    user_id = str(user_id)

    response = (
        supabase
        .table("players")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return _convert_player(response.data[0])


# =====================================
# 生存確認
# =====================================

def is_player_alive(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return False

    return player["alive"] == "TRUE"


# =====================================
# プレイヤー全削除
# =====================================

def clear_players():
    """
    現在のゲームのプレイヤー情報を全削除する。
    """

    supabase.table("players").delete().neq(
        "user_id", ""
    ).execute()

    logger.info("プレイヤー情報を全削除しました")


# =====================================
# プレイヤー追加
# =====================================

def add_player(
    user_id,
    display_name,
    role,
    tasks=None
):
    """
    ゲームにプレイヤーを追加する。
    """

    user_id = str(user_id)

    if tasks is None:
        tasks_data = {"items": []}

    elif isinstance(tasks, str):
        try:
            tasks_data = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            tasks_data = {"items": []}

    elif isinstance(tasks, dict):
        tasks_data = tasks

    else:
        tasks_data = {"items": []}

    data = {
        "user_id": user_id,
        "display_name": str(display_name),
        "role": str(role),
        "alive": True,
        "tasks": tasks_data,
        "completed_tasks": 0,
        "vote": None
    }

    response = (
        supabase
        .table("players")
        .insert(data)
        .execute()
    )

    logger.info(
        "プレイヤー追加: %s (%s)",
        display_name,
        user_id
    )

    return response.data[0] if response.data else None


# =====================================
# プレイヤーを死亡状態にする
# =====================================

def kill_player(display_name):
    display_name = str(display_name).strip()

    response = (
        supabase
        .table("players")
        .update({"alive": False})
        .eq("display_name", display_name)
        .eq("alive", True)
        .execute()
    )

    if not response.data:
        return False

    logger.info(
        "プレイヤー死亡: %s",
        display_name
    )

    return True


# =====================================
# 投票登録
# =====================================

def set_vote(user_id, target_name):
    user_id = str(user_id)

    response = (
        supabase
        .table("players")
        .update({"vote": str(target_name)})
        .eq("user_id", user_id)
        .eq("alive", True)
        .execute()
    )

    return bool(response.data)


# =====================================
# 投票全削除
# =====================================

def clear_votes():
    supabase.table("players").update({
        "vote": None
    }).neq(
        "user_id", ""
    ).execute()


# =====================================
# 投票結果取得
# =====================================

def get_vote_result():
    """
    生存プレイヤーの投票を集計する。

    投票なし：None
    同票：__SKIP__
    それ以外：最多得票者の表示名
    """

    players = get_alive_players()

    votes = [
        player["vote"]
        for player in players
        if player.get("vote")
    ]

    if not votes:
        return None

    vote_counts = {}

    for vote in votes:
        vote_counts[vote] = vote_counts.get(vote, 0) + 1

    max_votes = max(vote_counts.values())

    winners = [
        name
        for name, count in vote_counts.items()
        if count == max_votes
    ]

    if len(winners) != 1:
        return "__SKIP__"

    return winners[0]


# =====================================
# 生存中のインポスター取得
# =====================================

def get_alive_imposters():
    response = (
        supabase
        .table("players")
        .select("*")
        .eq("alive", True)
        .eq("role", "imposter")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


# =====================================
# 生存中のクルー取得
# =====================================

def get_alive_crews():
    response = (
        supabase
        .table("players")
        .select("*")
        .eq("alive", True)
        .eq("role", "crew")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


# =====================================
# 役職表示
# =====================================

def get_role_text(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return None

    return player.get("role")


# =====================================
# 生存者一覧メッセージ
# =====================================

def build_alive_list():
    players = get_alive_players()

    if not players:
        return "生存者はいません。"

    lines = ["【生存者一覧】"]

    for index, player in enumerate(players, start=1):
        lines.append(
            f"{index}. {player['displayName']}"
        )

    return "\n".join(lines)
