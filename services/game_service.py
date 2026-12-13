
import random


def assign_roles(participants, imposter_count):
    """
    参加者に役職を割り当てる。

    participants:
        [{"userId": "...", "displayName": "..."}, ...]

    imposter_count:
        インポスター人数
    """
    if not participants:
        raise ValueError("参加者がいません。")

    if not isinstance(imposter_count, int):
        raise ValueError("インポスター人数は整数で指定してください。")

    if imposter_count < 1:
        raise ValueError("インポスターは1人以上必要です。")

    if imposter_count >= len(participants):
        raise ValueError("インポスター人数が多すぎます。")

    user_ids = [str(player["userId"]) for player in participants]

    if len(user_ids) != len(set(user_ids)):
        raise ValueError("同じユーザーが複数登録されています。")

    imposters = random.sample(participants, imposter_count)

    imposter_ids = {
        str(player["userId"])
        for player in imposters
    }

    result = []

    for player in participants:
        user_id = str(player["userId"])

        result.append({
            "userId": user_id,
            "displayName": player.get("displayName", "Unknown"),
            "role": "imposter" if user_id in imposter_ids else "crew",
        })

    return result


def get_imposter_names(assigned_players):
    return [
        player.get("displayName", "Unknown")
        for player in assigned_players
        if player.get("role") == "imposter"
    ]


def get_imposter_ids(assigned_players):
    return [
        str(player["userId"])
        for player in assigned_players
        if player.get("role") == "imposter"
    ]


def build_role_message(player, assigned_players):
    """
    指定プレイヤーに送る役職メッセージ。
    引数順は (player, assigned_players)。
    """
    if player.get("role") == "imposter":
        friends = [
            name
            for name in get_imposter_names(assigned_players)
            if name != player.get("displayName")
        ]

        if friends:
            friend_text = "\n".join(friends)
        else:
            friend_text = "あなた以外の仲間はいません。"

        return (
            "【あなたはチンポスターです】\n\n"
            "味方のチンポスター：\n"
            f"{friend_text}"
        )

    return "【あなたはアナルーです】"
