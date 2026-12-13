
import random


def assign_roles(participants, imposter_count):
    if not participants:
        return []

    if imposter_count < 1:
        raise ValueError(
            "チンポスターは最低1人必要です"
        )

    if imposter_count >= len(participants):
        raise ValueError(
            "チンポスター人数が多すぎます"
        )

    imposters = random.sample(
        participants,
        imposter_count
    )

    imposter_ids = {
        str(player["userId"])
        for player in imposters
    }

    result = []

    for player in participants:
        user_id = str(player["userId"])

        role = (
            "imposter"
            if user_id in imposter_ids
            else "crew"
        )

        result.append({
            "userId": user_id,
            "displayName": player["displayName"],
            "role": role,
        })

    return result


def get_imposter_names(assigned_players):
    return [
        player["displayName"]
        for player in assigned_players
        if player["role"] == "imposter"
    ]


def get_imposter_ids(assigned_players):
    return [
        player["userId"]
        for player in assigned_players
        if player["role"] == "imposter"
    ]


def build_role_message(player, assigned_players):
    if player["role"] == "imposter":
        allies = [
            name
            for name in get_imposter_names(assigned_players)
            if name != player["displayName"]
        ]

        if allies:
            ally_text = "\n".join(allies)
        else:
            ally_text = "仲間はいません"

        return (
            "【あなたはチンポスターです】\n\n"
            "チンポスターの仲間:\n"
            f"{ally_text}"
        )

    return "【あなたはアナルーです】"
