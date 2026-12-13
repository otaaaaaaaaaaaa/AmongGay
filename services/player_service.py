import json
import logging

from config.supabase_client import supabase


logger = logging.getLogger(__name__)

TABLE_NAME = "players"


# =====================================
# データ変換
# =====================================

def _decode_tasks(value):
    """
    tasksのJSONデータを辞書形式に変換する。
    """

    if value is None:
        return {"items": []}

    if isinstance(value, dict):
        return value

    if isinstance(value, list):
        return {"items": value}

    if isinstance(value, str):
        try:
            decoded = json.loads(value)

            if isinstance(decoded, list):
                return {"items": decoded}

            if isinstance(decoded, dict):
                return decoded

        except (json.JSONDecodeError, TypeError):
            pass

    return {"items": []}


def _convert_player(row):
    """
    Supabaseの行データをアプリ内形式に変換する。
    """

    if not row:
        return None

    tasks = _decode_tasks(
        row.get("tasks")
    )

    alive = row.get("alive", True)

    return {
        "userId": str(row.get("user_id", "")),
        "displayName": row.get(
            "display_name",
            "Unknown"
        ),
        "role": row.get("role", ""),
        "alive": "TRUE" if alive else "FALSE",
        "tasks": json.dumps(
            tasks,
            ensure_ascii=False
        ),
        "completedTasks": int(
            row.get("completed_tasks") or 0
        ),
        "vote": row.get("vote"),
    }


# =====================================
# プレイヤー取得
# =====================================

def get_players():
    """
    全プレイヤーを取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("*")
            .order("created_at")
            .execute()
        )

        return [
            _convert_player(row)
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception("プレイヤー一覧の取得に失敗しました")
        return []


def get_alive_players():
    """
    生存中のプレイヤーを取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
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
        logger.exception("生存者一覧の取得に失敗しました")
        return []


def get_player_by_user_id(user_id):
    """
    ユーザーIDからプレイヤーを取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("*")
            .eq("user_id", str(user_id))
            .limit(1)
            .execute()
        )

        if not result.data:
            return None

        return _convert_player(
            result.data[0]
        )

    except Exception:
        logger.exception("プレイヤー取得に失敗しました")
        return None


def get_player_by_name(display_name):
    """
    表示名からプレイヤーを取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("*")
            .eq("display_name", str(display_name))
            .limit(1)
            .execute()
        )

        if not result.data:
            return None

        return _convert_player(
            result.data[0]
        )

    except Exception:
        logger.exception("プレイヤー取得に失敗しました")
        return None


def is_player_alive(user_id):
    """
    プレイヤーが生存しているか確認する。
    """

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
    """
    ゲーム参加プレイヤーを登録する。
    """

    task_data = _decode_tasks(tasks)

    data = {
        "user_id": str(user_id),
        "display_name": str(display_name),
        "role": str(role),
        "alive": True,
        "tasks": task_data,
        "completed_tasks": 0,
        "vote": None,
    }

    try:
        result = (
            supabase.table(TABLE_NAME)
            .upsert(
                data,
                on_conflict="user_id"
            )
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("プレイヤー登録に失敗しました")
        return False


def clear_players():
    """
    ゲームのプレイヤーデータをすべて削除する。
    """

    try:
        players = get_players()

        if not players:
            return True

        for player in players:
            supabase.table(TABLE_NAME).delete().eq(
                "user_id",
                player["userId"]
            ).execute()

        return True

    except Exception:
        logger.exception("プレイヤーデータ削除に失敗しました")
        return False


# =====================================
# 生存状態
# =====================================

def kill_player_by_user_id(user_id):
    """
    ユーザーIDを指定してプレイヤーを脱落させる。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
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
        logger.exception("プレイヤー脱落処理に失敗しました")
        return False


def kill_player(display_name):
    """
    表示名を指定してプレイヤーを脱落させる。
    旧コードとの互換用。
    """

    player = get_player_by_name(display_name)

    if not player:
        return False

    return kill_player_by_user_id(
        player["userId"]
    )


# =====================================
# 役職取得
# =====================================

def get_alive_imposters():
    """
    生存中のインポスター一覧を取得する。
    """

    return [
        player
        for player in get_alive_players()
        if player.get("role") == "imposter"
    ]


def get_alive_crews():
    """
    生存中のクルー一覧を取得する。
    """

    return [
        player
        for player in get_alive_players()
        if player.get("role") == "crew"
    ]


def get_role_text(user_id):
    """
    プレイヤーの役職を文字列で取得する。
    """

    player = get_player_by_user_id(user_id)

    if not player:
        return None

    if player.get("role") == "imposter":
        return "チンポスター"

    if player.get("role") == "crew":
        return "アナルー"

    return "不明"


# =====================================
# 投票
# =====================================

def set_vote(voter_user_id, target_user_id):
    """
    投票を登録する。
    """

    voter_user_id = str(voter_user_id)
    target_user_id = str(target_user_id)

    if voter_user_id == target_user_id:
        return False

    voter = get_player_by_user_id(voter_user_id)
    target = get_player_by_user_id(target_user_id)

    if not voter or not target:
        return False

    if voter.get("alive") != "TRUE":
        return False

    if target.get("alive") != "TRUE":
        return False

    try:
        result = (
            supabase.table(TABLE_NAME)
            .update({
                "vote": target_user_id
            })
            .eq("user_id", voter_user_id)
            .eq("alive", True)
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("投票登録に失敗しました")
        return False


def clear_votes():
    """
    全プレイヤーの投票をリセットする。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .update({
                "vote": None
            })
            .neq("user_id", "")
            .execute()
        )

        return bool(result.data is not None)

    except Exception:
        logger.exception("投票リセットに失敗しました")
        return False


def get_voted_players():
    """
    投票済みの生存プレイヤーを取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("user_id, display_name, vote")
            .eq("alive", True)
            .not_.is_("vote", "null")
            .execute()
        )

        return [
            {
                "userId": str(row["user_id"]),
                "displayName": row.get(
                    "display_name",
                    "Unknown"
                ),
                "targetUserId": row.get("vote"),
            }
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception("投票状況の取得に失敗しました")
        return []


def get_vote_result():
    """
    投票結果を集計する。

    戻り値:
    {
        "target_user_id": str or None,
        "votes": int,
        "is_tie": bool
    }
    """

    voted_players = get_voted_players()

    if not voted_players:
        return {
            "target_user_id": None,
            "votes": 0,
            "is_tie": False,
        }

    vote_counts = {}

    for player in voted_players:
        target_id = player.get("targetUserId")

        if not target_id:
            continue

        vote_counts[target_id] = (
            vote_counts.get(target_id, 0) + 1
        )

    if not vote_counts:
        return {
            "target_user_id": None,
            "votes": 0,
            "is_tie": False,
        }

    max_votes = max(
        vote_counts.values()
    )

    top_targets = [
        user_id
        for user_id, count in vote_counts.items()
        if count == max_votes
    ]

    return {
        "target_user_id": top_targets[0],
        "votes": max_votes,
        "is_tie": len(top_targets) > 1,
    }


# =====================================
# 表示用
# =====================================

def build_alive_list():
    """
    生存者一覧を文字列にする。
    """

    players = get_alive_players()

    if not players:
        return "生存者はいません。"

    names = [
        player.get("displayName", "Unknown")
        for player in players
    ]

    return (
        "【生存者一覧】\n"
        + "\n".join(names)
    )
