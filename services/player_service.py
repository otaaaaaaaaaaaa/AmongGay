
import json
import logging

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


def _decode_tasks(value):
    if isinstance(value, dict):
        return value

    if isinstance(value, list):
        return {"items": value}

    if isinstance(value, str):
        try:
            decoded = json.loads(value)
            if isinstance(decoded, dict):
                return decoded
            if isinstance(decoded, list):
                return {"items": decoded}
        except (TypeError, ValueError):
            pass

    return {"items": []}


def _convert_player(row):
    tasks = _decode_tasks(row.get("tasks"))

    return {
        "userId": row.get("user_id"),
        "displayName": row.get("display_name", "Unknown"),
        "role": row.get("role", ""),
        "alive": "TRUE" if row.get("alive", True) else "FALSE",
        "tasks": json.dumps(tasks, ensure_ascii=False),
        "completedTasks": int(row.get("completed_tasks") or 0),
        "vote": row.get("vote"),
    }


def get_players():
    response = (
        supabase.table("players")
        .select("*")
        .order("created_at")
        .execute()
    )
    return [_convert_player(row) for row in (response.data or [])]


def get_alive_players():
    response = (
        supabase.table("players")
        .select("*")
        .eq("alive", True)
        .order("created_at")
        .execute()
    )
    return [_convert_player(row) for row in (response.data or [])]


def get_player_by_user_id(user_id):
    if not user_id:
        return None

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
    """互換用。新しい処理ではユーザーIDを使うこと。"""
    if not display_name:
        return None

    response = (
        supabase.table("players")
        .select("*")
        .eq("display_name", display_name)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return _convert_player(response.data[0])


def is_player_alive(user_id):
    player = get_player_by_user_id(user_id)
    return bool(player and player["alive"] == "TRUE")


def clear_players():
    response = (
        supabase.table("players")
        .delete()
        .neq("user_id", "")
        .execute()
    )
    return response.data or []


def add_player(user_id, display_name, role, tasks=None):
    if not user_id:
        raise ValueError("user_id が指定されていません")

    task_data = _decode_tasks(tasks)

    response = (
        supabase.table("players")
        .upsert(
            {
                "user_id": str(user_id),
                "display_name": display_name or "Unknown",
                "role": role or "",
                "alive": True,
                "tasks": task_data,
                "completed_tasks": 0,
                "vote": None,
            },
            on_conflict="user_id",
        )
        .execute()
    )

    if not response.data:
        return get_player_by_user_id(user_id)

    return _convert_player(response.data[0])


def kill_player_by_user_id(user_id):
    if not user_id:
        return False

    player = get_player_by_user_id(user_id)
    if not player or player["alive"] != "TRUE":
        return False

    (
        supabase.table("players")
        .update({"alive": False})
        .eq("user_id", str(user_id))
        .execute()
    )

    return True


def kill_player(display_name):
    """旧コードとの互換用。新規処理では kill_player_by_user_id を使う。"""
    player = get_player_by_name(display_name)
    if not player:
        return False

    return kill_player_by_user_id(player["userId"])


def set_vote(voter_user_id, target_user_id):
    voter = get_player_by_user_id(voter_user_id)
    target = get_player_by_user_id(target_user_id)

    if not voter or not target:
        return False

    if voter["alive"] != "TRUE" or target["alive"] != "TRUE":
        return False

    if str(voter_user_id) == str(target_user_id):
        return False

    (
        supabase.table("players")
        .update({"vote": str(target_user_id)})
        .eq("user_id", str(voter_user_id))
        .execute()
    )

    return True


def clear_votes():
    (
        supabase.table("players")
        .update({"vote": None})
        .neq("user_id", "")
        .execute()
    )


def get_voted_players():
    players = get_players()

    return [
        {
            "userId": player["userId"],
            "displayName": player["displayName"],
            "targetUserId": player["vote"],
        }
        for player in players
        if player["alive"] == "TRUE" and player["vote"]
    ]


def get_vote_result():
    """
    生存者の投票を集計する。
    戻り値:
      {
        "target_user_id": 投票先ID,
        "votes": 得票数,
        "is_tie": 同数票かどうか
      }
    """
    players = get_players()
    alive_ids = {
        str(player["userId"])
        for player in players
        if player["alive"] == "TRUE"
    }

    counts = {}

    for player in players:
        if player["alive"] != "TRUE":
            continue

        target_id = player.get("vote")
        if not target_id or str(target_id) not in alive_ids:
            continue

        target_id = str(target_id)
        counts[target_id] = counts.get(target_id, 0) + 1

    if not counts:
        return {
            "target_user_id": None,
            "votes": 0,
            "is_tie": False,
        }

    highest = max(counts.values())
    winners = [
        user_id
        for user_id, count in counts.items()
        if count == highest
    ]

    if len(winners) != 1:
        return {
            "target_user_id": None,
            "votes": highest,
            "is_tie": True,
        }

    return {
        "target_user_id": winners[0],
        "votes": highest,
        "is_tie": False,
    }


def get_alive_imposters():
    return [
        player for player in get_alive_players()
        if player["role"] == "imposter"
    ]


def get_alive_crews():
    return [
        player for player in get_alive_players()
        if player["role"] == "crew"
    ]


def get_role_text(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return "役職情報が見つかりません。"

    if player["role"] == "imposter":
        allies = [
            other["displayName"]
            for other in get_players()
            if other["role"] == "imposter"
            and other["userId"] != str(user_id)
        ]

        if allies:
            return "あなたの役職：チンポスター\n仲間：" + "、".join(allies)

        return "あなたの役職：チンポスター"

    return "あなたの役職：アナルー"


def build_alive_list():
    players = get_alive_players()

    if not players:
        return "生存者はいません。"

    return "【生存者一覧】\n" + "\n".join(
        f"・{player['displayName']}"
        for player in players
    )
