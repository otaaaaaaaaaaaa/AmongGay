
import json
import logging

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# データ変換
# =====================================

def _convert_player(row):
    tasks = row.get("tasks")

    if tasks is None:
        tasks = {"items": []}

    if isinstance(tasks, str):
        try:
            tasks = json.loads(tasks)
        except (json.JSONDecodeError, TypeError):
            tasks = {"items": []}

    if not isinstance(tasks, dict):
        tasks = {"items": []}

    return {
        "userId": str(row.get("user_id") or ""),
        "displayName": str(row.get("display_name") or ""),
        "role": str(row.get("role") or ""),
        "alive": "TRUE" if row.get("alive") else "FALSE",
        "tasks": json.dumps(tasks, ensure_ascii=False),
        "completedTasks": int(row.get("completed_tasks") or 0),
        "vote": row.get("vote"),
    }


def _get_player_rows():
    response = (
        supabase.table("players")
        .select("*")
        .order("created_at")
        .execute()
    )

    return response.data or []


# =====================================
# プレイヤー取得
# =====================================

def get_players():
    return [
        _convert_player(row)
        for row in _get_player_rows()
    ]


def get_alive_players():
    response = (
        supabase.table("players")
        .select("*")
        .eq("alive", True)
        .order("created_at")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


def get_player_by_user_id(user_id):
    response = (
        supabase.table("players")
        .select("*")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return _convert_player(response.data[0])


def get_player_by_name(display_name):
    response = (
        supabase.table("players")
        .select("*")
        .eq("display_name", str(display_name).strip())
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return _convert_player(response.data[0])


def is_player_alive(user_id):
    player = get_player_by_user_id(user_id)

    return bool(
        player
        and player["alive"] == "TRUE"
    )


def get_alive_imposters():
    response = (
        supabase.table("players")
        .select("*")
        .eq("alive", True)
        .eq("role", "imposter")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


def get_alive_crews():
    response = (
        supabase.table("players")
        .select("*")
        .eq("alive", True)
        .eq("role", "crew")
        .execute()
    )

    return [
        _convert_player(row)
        for row in (response.data or [])
    ]


def get_role_text(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return None

    return player["role"]


# =====================================
# プレイヤー登録・削除
# =====================================

def clear_players():
    (
        supabase.table("players")
        .delete()
        .neq("user_id", "")
        .execute()
    )

    logger.info("プレイヤー情報を全削除しました")


def add_player(
    user_id,
    display_name,
    role,
    tasks=None
):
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
        "vote": None,
    }

    response = (
        supabase.table("players")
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
# 生死管理
# =====================================

def kill_player_by_user_id(user_id):
    response = (
        supabase.table("players")
        .update({"alive": False})
        .eq("user_id", str(user_id))
        .eq("alive", True)
        .execute()
    )

    if not response.data:
        return False

    logger.info(
        "プレイヤー死亡: user_id=%s",
        user_id
    )

    return True


# 旧コードとの互換用
def kill_player(display_name):
    response = (
        supabase.table("players")
        .update({"alive": False})
        .eq("display_name", str(display_name).strip())
        .eq("alive", True)
        .execute()
    )

    if not response.data:
        return False

    logger.info(
        "プレイヤー死亡（旧方式）: %s",
        display_name
    )

    return True


# =====================================
# 投票
# =====================================

def set_vote(user_id, target_user_id):
    user_id = str(user_id)
    target_user_id = str(target_user_id)

    voter = get_player_by_user_id(user_id)

    if not voter or voter["alive"] != "TRUE":
        return False

    target = get_player_by_user_id(target_user_id)

    if not target or target["alive"] != "TRUE":
        return False

    if user_id == target_user_id:
        return False

    response = (
        supabase.table("players")
        .update({"vote": target_user_id})
        .eq("user_id", user_id)
        .eq("alive", True)
        .execute()
    )

    return bool(response.data)


def clear_votes():
    (
        supabase.table("players")
        .update({"vote": None})
        .neq("user_id", "")
        .execute()
    )


def get_voted_players():
    """
    投票済みプレイヤーの名前だけを返す。
    誰に投票したかは公開しない。
    """

    players = get_players()

    return [
        player
        for player in players
        if (
            player["alive"] == "TRUE"
            and player.get("vote")
        )
    ]


def get_vote_result():
    """
    生存者の投票だけを集計する。
    """

    players = get_alive_players()

    votes = [
        str(player["vote"])
        for player in players
        if player.get("vote")
    ]

    if not votes:
        return None

    counts = {}

    for target_user_id in votes:
        counts[target_user_id] = (
            counts.get(target_user_id, 0) + 1
        )

    max_votes = max(counts.values())

    winners = [
        user_id
        for user_id, count in counts.items()
        if count == max_votes
    ]

    if len(winners) != 1:
        return "__SKIP__"

    return winners[0]


# =====================================
# 一覧表示
# =====================================

def build_alive_list():
    players = get_alive_players()

    if not players:
        return "生存者はいません。"

    lines = ["【生存者一覧】"]

    for index, player in enumerate(players, 1):
        lines.append(
            f"{index}. {player['displayName']}"
        )

    return "\n".join(lines)
