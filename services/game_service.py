import random


CREW_ROLE = "crew"
IMPOSTER_ROLE = "imposter"


def assign_roles(participants, imposter_count=1):
    """
    参加者に役職を割り当てる。

    戻り値:
        [
            {
                "user_id": "...",
                "display_name": "...",
                "role": "crew" または "imposter"
            }
        ]
    """

    if not participants:
        raise ValueError("参加者がいません。")

    try:
        imposter_count = int(imposter_count)
    except (TypeError, ValueError):
        raise ValueError("インポスター人数が不正です。")

    if imposter_count < 1:
        raise ValueError(
            "インポスターは1人以上必要です。"
        )

    if imposter_count >= len(participants):
        raise ValueError(
            "インポスター人数は参加者数より少なくしてください。"
        )

    imposter_indexes = set(
        random.sample(
            range(len(participants)),
            imposter_count
        )
    )

    assigned_players = []

    for index, participant in enumerate(participants):
        role = (
            IMPOSTER_ROLE
            if index in imposter_indexes
            else CREW_ROLE
        )

        assigned_players.append({
            "userId": str(participant["user_id"]),
            "displayName": participant.get(
                "display_name",
                "Unknown"
            ),
            "role": role,
        })

    return assigned_players


def get_imposter_names(players):
    """
    インポスターの名前一覧を取得する。
    """

    return [
        player.get("displayName", "Unknown")
        for player in players
        if player.get("role") == IMPOSTER_ROLE
    ]


def get_imposter_ids(players):
    """
    インポスターのユーザーID一覧を取得する。
    """

    return [
        str(player.get("userId"))
        for player in players
        if player.get("role") == IMPOSTER_ROLE
    ]


def build_role_message(player, assigned_players):
    """
    個人に送信する役職通知を作成する。
    """

    role = player.get("role")

    if role == IMPOSTER_ROLE:
        allies = [
            member.get("displayName", "Unknown")
            for member in assigned_players
            if (
                member.get("role") == IMPOSTER_ROLE
                and str(member.get("userId"))
                != str(player.get("userId"))
            )
        ]

        message = (
            "あなたの役職は【チンポスター】です。\n\n"
            "他のプレイヤーに正体を知られないように "
            "ゲームを進めてください。"
        )

        if allies:
            message += (
                "\n\n仲間のインポスター：\n"
                + "\n".join(allies)
            )
        else:
            message += "\n\nあなたは単独のインポスターです。"

        return message

    return (
        "あなたの役職は【アナルー】です。\n\n"
        "タスクを進めながら、 "
        "インポスターを見つけてください。"
    )
