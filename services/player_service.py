import json
import logging

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# 内部処理
# =====================================

def _decode_tasks(tasks):
    if tasks is None:
        return {"items": []}

    if isinstance(tasks, dict):
        return tasks

    if isinstance(tasks, list):
        return {"items": tasks}

    if isinstance(tasks, str):
        try:
            decoded = json.loads(tasks)

            if isinstance(decoded, dict):
                return decoded

            if isinstance(decoded, list):
                return {"items": decoded}

        except (ValueError, TypeError):
            pass

    return {"items": []}


def _convert_player(row):
    if not row:
        return None

    return {
        "userId": str(row.get("user_id", "")),
        "displayName": row.get("display_name", "Unknown"),
        "role": row.get("role", ""),
        "alive": (
            "TRUE"
            if row.get("alive") is True
            else "FALSE"
        ),
        "tasks": json.dumps(
            _decode_tasks(row.get("tasks")),
            ensure_ascii=False
        ),
        "completedTasks": row.get(
            "completed_tasks",
            0
        ),
        "vote": row.get("vote")
    }


def _get_player_row(user_id):
    result = (
        supabase.table("players")
        .select("*")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    if not result.data:
        return None

    return result.data[0]


# =====================================
# プレイヤー取得
# =====================================

def get_players():
    try:
        result = (
            supabase.table("players")
            .select("*")
            .order("created_at")
            .execute()
        )

        return [
            _convert_player(row)
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception(
            "プレイヤー一覧取得エラー"
        )
        return []


def get_alive_players():
    try:
        result = (
            supabase.table("players")
            .select("*")
            .eq("alive", True)
            .order("created_at")
            .execute()
        )

        return [
            _convert_player(row)
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception(
            "生存プレイヤー取得エラー"
        )
        return []


def get_player_by_user_id(user_id):
    try:
        row = _get_player_row(user_id)

        return _convert_player(row)

    except Exception:
        logger.exception(
            "プレイヤー取得エラー: %s",
            user_id
        )
        return None


def get_player_by_name(display_name):
    try:
        result = (
            supabase.table("players")
            .select("*")
            .eq("display_name", str(display_name))
            .limit(1)
            .execute()
        )

        if not result.data:
            return None

        return _convert_player(result.data[0])

    except Exception:
        logger.exception(
            "名前によるプレイヤー取得エラー"
        )
        return None


def player_exists(user_id):
    return get_player_by_user_id(user_id) is not None


def is_player_alive(user_id):
    player = get_player_by_user_id(user_id)

    return bool(
        player
        and player.get("alive") == "TRUE"
    )


# =====================================
# プレイヤー登録・削除
# =====================================

def add_player(
    user_id,
    display_name,
    role,
    tasks=None
):
    try:
        if tasks is None:
            tasks = []

        task_data = _decode_tasks(tasks)

        (
            supabase.table("players")
            .upsert(
                {
                    "user_id": str(user_id),
                    "display_name": str(display_name),
                    "role": str(role),
                    "alive": True,
                    "tasks": task_data,
                    "completed_tasks": 0,
                    "vote": None
                },
                on_conflict="user_id"
            )
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "プレイヤー登録エラー: %s",
            user_id
        )
        return False


def clear_players():
    try:
        (
            supabase.table("players")
            .delete()
            .neq("user_id", "")
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "プレイヤー初期化エラー"
        )
        return False


# =====================================
# 脱落処理
# =====================================

def kill_player_by_user_id(user_id):
    try:
        result = (
            supabase.table("players")
            .update({
                "alive": False
            })
            .eq("user_id", str(user_id))
            .eq("alive", True)
            .execute()
        )

        if not result.data:
            return False

        return _convert_player(
            result.data[0]
        )

    except Exception:
        logger.exception(
            "プレイヤー脱落処理エラー"
        )
        return False


def kill_player(display_name):
    player = get_player_by_name(display_name)

    if not player:
        return False

    return kill_player_by_user_id(
        player["userId"]
    )


# =====================================
# 役職別取得
# =====================================

def get_alive_imposters():
    return [
        player
        for player in get_alive_players()
        if player.get("role") == "imposter"
    ]


def get_alive_crews():
    return [
        player
        for player in get_alive_players()
        if player.get("role") == "crew"
    ]


def get_role_text(user_id):
    player = get_player_by_user_id(user_id)

    if not player:
        return None

    role = player.get("role")

    if role == "imposter":
        return "インポスター"

    if role == "crew":
        return "クルー"

    return "不明"


# =====================================
# 投票
# =====================================

def set_vote(voter_id, target_id):
    """
    投票を登録する。

    ・投票者は生存者
    ・投票対象も生存者
    ・自分自身には投票できない
    ・一度投票したら変更できない
    """

    voter_id = str(voter_id)
    target_id = str(target_id)

    if voter_id == target_id:
        return False

    try:
        voter = _get_player_row(voter_id)
        target = _get_player_row(target_id)

        if not voter or not target:
            return False

        if voter.get("alive") is not True:
            return False

        if target.get("alive") is not True:
            return False

        if voter.get("vote"):
            return False

        result = (
            supabase.table("players")
            .update({
                "vote": target_id
            })
            .eq("user_id", voter_id)
            .eq("alive", True)
            .is_("vote", "null")
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception(
            "投票登録エラー"
        )
        return False


def clear_votes():
    try:
        (
            supabase.table("players")
            .update({
                "vote": None
            })
            .neq("user_id", "")
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "投票初期化エラー"
        )
        return False


def get_voted_players():
    """
    投票済みの生存プレイヤーを返す。
    """

    try:
        result = (
            supabase.table("players")
            .select("*")
            .not_.is_("vote", "null")
            .order("created_at")
            .execute()
        )

        return [
            _convert_player(row)
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception(
            "投票済みプレイヤー取得エラー"
        )
        return []


def get_vote_result():
    """
    投票結果を集計する。

    戻り値:
      target_user_id
      votes
      is_tie
    """

    players = get_alive_players()

    vote_counts = {}

    for player in players:
        target_id = player.get("vote")

        if not target_id:
            continue

        target = next(
            (
                member
                for member in players
                if member.get("userId") == str(target_id)
            ),
            None
        )

        if not target:
            continue

        vote_counts[str(target_id)] = (
            vote_counts.get(str(target_id), 0) + 1
        )

    if not vote_counts:
        return {
            "target_user_id": None,
            "votes": {},
            "is_tie": False
        }

    highest = max(vote_counts.values())

    winners = [
        user_id
        for user_id, count in vote_counts.items()
        if count == highest
    ]

    return {
        "target_user_id": (
            winners[0]
            if len(winners) == 1
            else None
        ),
        "votes": vote_counts,
        "is_tie": len(winners) > 1
    }


# =====================================
# 表示用
# =====================================

def build_alive_list():
    players = get_alive_players()

    if not players:
        return "生存者はいません。"

    lines = ["【生存者一覧】"]

    for player in players:
        lines.append(
            f"・{player['displayName']}"
        )

    return "\n".join(lines)
