from urllib.parse import urlencode


# =====================================
# 基本部品
# =====================================

def _text(
    value,
    size="sm",
    color="#333333",
    weight="regular",
    wrap=True
):
    return {
        "type": "text",
        "text": str(value),
        "size": size,
        "color": color,
        "weight": weight,
        "wrap": wrap,
    }


def _button(
    label,
    data,
    style="secondary"
):
    return {
        "type": "button",
        "style": style,
        "height": "sm",
        "action": {
            "type": "postback",
            "label": str(label),
            "data": str(data),
            "displayText": str(label),
        },
    }


def _bubble(
    body,
    footer=None
):
    bubble = {
        "type": "bubble",
        "body": {
            "type": "box",
            "layout": "vertical",
            "spacing": "md",
            "contents": body,
        },
    }

    if footer:
        bubble["footer"] = {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "contents": footer,
        }

    return bubble


def flex_message(contents, alt_text="Among Gay"):
    """
    Flex Message送信用の形式に変換する。
    """

    return {
        "type": "flex",
        "altText": str(alt_text),
        "contents": contents,
    }


def _postback_data(action, **kwargs):
    data = {
        "action": action,
    }

    for key, value in kwargs.items():
        if value is not None:
            data[key] = str(value)

    return urlencode(data)


# =====================================
# 状況
# =====================================

def build_status(
    players,
    events,
    voted_players,
    task_progress
):
    """
    ゲーム状況を表示する。
    """

    alive_players = [
        player
        for player in players
        if player.get("alive") == "TRUE"
    ]

    alive_names = [
        player.get("displayName", "Unknown")
        for player in alive_players
    ]

    voted_names = [
        player.get("displayName", "Unknown")
        for player in voted_players
    ]

    contents = [
        _text(
            "現在のゲーム状況",
            size="xl",
            weight="bold"
        ),
        _text(
            f"生存者：{len(alive_players)}人"
        ),
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "生存者一覧",
            weight="bold"
        ),
    ]

    if alive_names:
        contents.append(
            _text(
                "\n".join(
                    f"・{name}"
                    for name in alive_names
                )
            )
        )
    else:
        contents.append(
            _text("生存者はいません。")
        )

    contents.extend([
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "投票状況",
            weight="bold"
        ),
    ])

    if voted_names:
        contents.append(
            _text(
                "\n".join(
                    f"・{name}"
                    for name in voted_names
                )
            )
        )
    else:
        contents.append(
            _text("まだ投票した人はいません。")
        )

    contents.extend([
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "あなたのタスク進捗",
            weight="bold"
        ),
        _text(
            f"{task_progress.get('completed', 0)}"
            f"/{task_progress.get('total', 0)}"
            f" 完了"
        ),
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "最近のイベント",
            weight="bold"
        ),
    ])

    if events:
        for event in events[:3]:
            message = event.get(
                "message",
                ""
            )

            contents.append(
                _text(message)
            )
    else:
        contents.append(
            _text("まだイベントはありません。")
        )

    return flex_message(
        _bubble(contents),
        "ゲーム状況"
    )


# =====================================
# タスク
# =====================================

def build_task_list(tasks):
    """
    タスク一覧を表示する。
    """

    contents = [
        _text(
            "あなたのタスク",
            size="xl",
            weight="bold"
        ),
        _text(
            "完了したタスクを選択してください。"
        ),
    ]

    footer = []

    if not tasks:
        contents.append(
            _text("タスクはありません。")
        )

    for task in tasks:
        number = task.get("number")
        name = task.get("name", "不明なタスク")
        completed = task.get("completed", False)

        if completed:
            status = "完了"
            color = "#16A34A"
        else:
            status = "未完了"
            color = "#D97706"

            footer.append(
                _button(
                    f"{number}. {name}",
                    _postback_data(
                        "task_select",
                        task_number=number
                    )
                )
            )

        contents.append(
            _text(
                f"{number}. {name}  [{status}]",
                color=color
            )
        )

    if not footer:
        footer.append(
            _text("すべてのタスクが完了しています。")
        )

    return flex_message(
        _bubble(
            contents,
            footer
        ),
        "タスク一覧"
    )


def build_task_confirmation(
    tasks,
    task_number
):
    """
    タスク完了確認画面を表示する。
    """

    try:
        task_number = int(task_number)
    except (TypeError, ValueError):
        return build_simple(
            "エラー",
            "タスク番号が不正です。"
        )

    target = None

    for task in tasks:
        if task.get("number") == task_number:
            target = task
            break

    if not target:
        return build_simple(
            "エラー",
            "タスクが見つかりません。"
        )

    if target.get("completed"):
        return build_simple(
            "完了済み",
            "このタスクはすでに完了しています。"
        )

    contents = [
        _text(
            "タスク完了確認",
            size="xl",
            weight="bold"
        ),
        _text(
            f"「{target.get('name', 'タスク')}」"
        ),
        _text(
            "このタスクを完了しますか？"
        ),
    ]

    footer = [
        _button(
            "完了する",
            _postback_data(
                "task_confirm",
                task_number=task_number
            ),
            "primary"
        ),
    ]

    return flex_message(
        _bubble(
            contents,
            footer
        ),
        "タスク完了確認"
    )


# =====================================
# プレイヤー選択
# =====================================

def build_player_selection(
    title,
    players,
    action
):
    """
    プレイヤー選択画面を表示する。
    """

    contents = [
        _text(
            title,
            size="xl",
            weight="bold"
        ),
        _text(
            "対象のプレイヤーを選択してください。"
        ),
    ]

    footer = []

    if not players:
        contents.append(
            _text("選択できるプレイヤーがいません。")
        )

    for player in players:
        user_id = player.get("userId")
        display_name = player.get(
            "displayName",
            "Unknown"
        )

        footer.append(
            _button(
                display_name,
                _postback_data(
                    f"{action}_select",
                    target_id=user_id
                )
            )
        )

    return flex_message(
        _bubble(
            contents,
            footer
        ),
        title
    )


# =====================================
# 操作確認
# =====================================

def build_action_confirmation(
    action,
    target_id,
    target_name
):
    """
    投票・殺害の確認画面を表示する。
    """

    if action == "vote":
        title = "投票確認"
        description = (
            f"{target_name}に投票しますか？"
        )
        confirm_action = "vote_confirm"

    elif action == "kill":
        title = "操作確認"
        description = (
            f"{target_name}を対象にしますか？"
        )
        confirm_action = "kill_confirm"

    else:
        return build_simple(
            "エラー",
            "不明な操作です。"
        )

    contents = [
        _text(
            title,
            size="xl",
            weight="bold"
        ),
        _text(description),
    ]

    footer = [
        _button(
            "確定する",
            _postback_data(
                confirm_action,
                target_id=target_id
            ),
            "primary"
        ),
    ]

    return flex_message(
        _bubble(
            contents,
            footer
        ),
        title
    )


# =====================================
# 設定
# =====================================

def build_settings():
    """
    設定メニューを表示する。
    """

    contents = [
        _text(
            "設定・メニュー",
            size="xl",
            weight="bold"
        ),
        _text(
            "操作したい項目を選択してください。"
        ),
    ]

    footer = [
        _button(
            "参加者一覧",
            _postback_data("participants")
        ),
        _button(
            "役職確認",
            _postback_data("role")
        ),
        _button(
            "ルール確認",
            _postback_data("rules")
        ),
        _button(
            "参加",
            _postback_data("join")
        ),
        _button(
            "離脱",
            _postback_data("leave")
        ),
        _button(
            "ゲーム開始",
            _postback_data("start"),
            "primary"
        ),
        _button(
            "ゲーム終了",
            _postback_data("end"),
            "secondary"
        ),
    ]

    return flex_message(
        _bubble(
            contents,
            footer
        ),
        "設定"
    )


# =====================================
# 参加者一覧
# =====================================

def build_participants(players):
    """
    ロビー参加者一覧を表示する。
    """

    contents = [
        _text(
            "参加者一覧",
            size="xl",
            weight="bold"
        ),
    ]

    if not players:
        contents.append(
            _text("参加者はいません。")
        )

    else:
        for index, player in enumerate(players, start=1):
            contents.append(
                _text(
                    f"{index}. "
                    f"{player.get('displayName', 'Unknown')}"
                )
            )

    return flex_message(
        _bubble(contents),
        "参加者一覧"
    )


# =====================================
# 役職
# =====================================

def build_role(player, allies=None):
    """
    自分の役職を表示する。
    """

    role = player.get("role")

    contents = [
        _text(
            "あなたの役職",
            size="xl",
            weight="bold"
        ),
    ]

    if role == "imposter":
        contents.append(
            _text(
                "チンポスター",
                size="xxl",
                color="#DC2626",
                weight="bold"
            )
        )

        contents.append(
            _text(
                "他のプレイヤーに正体を知られないように行動してください。"
            )
        )

        if allies:
            contents.append(
                _text(
                    "仲間のインポスター",
                    weight="bold"
                )
            )

            for ally in allies:
                contents.append(
                    _text(
                        f"・{ally.get('displayName', 'Unknown')}"
                    )
                )

        else:
            contents.append(
                _text("あなたは単独のインポスターです。")
            )

    elif role == "crew":
        contents.append(
            _text(
                "アナルー",
                size="xxl",
                color="#2563EB",
                weight="bold"
            )
        )

        contents.append(
            _text(
                "タスクを進めながら、インポスターを見つけてください。"
            )
        )

    else:
        contents.append(
            _text("役職を確認できません。")
        )

    return flex_message(
        _bubble(contents),
        "役職確認"
    )


# =====================================
# ルール
# =====================================

def build_rules():
    """
    ゲームルールを表示する。
    """

    contents = [
        _text(
            "ゲームルール",
            size="xl",
            weight="bold"
        ),
        _text(
            "【アナルー】"
            "\n・タスクを完了させる"
            "\n・インポスターを見つけて投票する"
            "\n・インポスターを全員追放するか、全タスクを完了すると勝利"
        ),
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "【チンポスター】"
            "\n・正体を隠して行動する"
            "\n・サボタージュを利用する"
            "\n・インポスターの人数がクルー以上になると勝利"
        ),
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "【会議・投票】"
            "\n・会議中に投票する"
            "\n・最多得票者が追放される"
            "\n・同数の場合は追放されない"
        ),
    ]

    return flex_message(
        _bubble(contents),
        "ゲームルール"
    )


# =====================================
# 汎用メッセージ
# =====================================

def build_simple(title, message):
    """
    汎用メッセージをFlex Messageにする。
    """

    contents = [
        _text(
            title,
            size="xl",
            weight="bold"
        ),
        _text(message),
    ]

    return flex_message(
        _bubble(contents),
        title
    )
