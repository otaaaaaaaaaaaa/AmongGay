
def _text(text, size="sm", color="#333333", weight="regular", wrap=True):
    return {
        "type": "text",
        "text": str(text),
        "size": size,
        "color": color,
        "weight": weight,
        "wrap": wrap,
    }


def _button(label, data, style="primary", color="#2878D0"):
    return {
        "type": "button",
        "style": style,
        "color": color if style == "primary" else None,
        "action": {
            "type": "postback",
            "label": str(label),
            "data": str(data),
            "displayText": str(label),
        },
        "height": "sm",
    }


def _bubble(title, body, footer=None, accent="#2878D0"):
    contents = [
        {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "16px",
            "spacing": "md",
            "contents": [
                {
                    "type": "text",
                    "text": title,
                    "weight": "bold",
                    "size": "xl",
                    "color": accent,
                    "wrap": True,
                },
                {
                    "type": "separator",
                    "margin": "md",
                },
                *body,
            ],
        }
    ]

    if footer:
        contents.append({
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "paddingAll": "12px",
            "contents": footer,
        })

    return {
        "type": "bubble",
        "size": "mega",
        "body": {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "0px",
            "contents": contents,
        },
    }


def flex_message(contents, alt_text="メッセージ"):
    return {
        "type": "flex",
        "altText": alt_text[:400],
        "contents": contents,
    }


def build_status(players, events, voted_players, task_progress):
    alive = [
        p.get("displayName", "Unknown")
        for p in players
        if str(p.get("alive", "TRUE")).upper() == "TRUE"
    ]

    body = [
        _text("生存者一覧", "md", weight="bold"),
        _text("、".join(alive) if alive else "生存者はいません"),
        {"type": "separator", "margin": "md"},
        _text("投票済み", "md", weight="bold"),
        _text(
            "、".join(
                p.get("displayName", "Unknown")
                for p in voted_players
            ) if voted_players else "まだ投票した人はいません"
        ),
        {"type": "separator", "margin": "md"},
        _text("自分のタスク進捗", "md", weight="bold"),
        _text(task_progress or "タスク情報を取得できませんでした"),
        {"type": "separator", "margin": "md"},
        _text("直近のイベント", "md", weight="bold"),
    ]

    if events:
        for event in events[-3:][::-1]:
            body.append(
                _text(
                    event.get("message", "イベント"),
                    "sm",
                    "#555555",
                )
            )
    else:
        body.append(_text("まだイベントはありません", "sm", "#777777"))

    return flex_message(
        _bubble("ゲーム状況", body),
        "現在のゲーム状況",
    )


def build_task_list(tasks):
    body = [
        _text("実行するタスクを選択してください。", "sm"),
    ]

    for task in tasks:
        number = task.get("number")
        name = task.get("name", "タスク")
        done = bool(task.get("completed"))

        if done:
            body.append(
                _text(f"✓ {number}. {name}（完了）", "sm", "#888888")
            )
        else:
            body.append(
                _button(
                    f"{number}. {name}",
                    f"action=task_select&task_number={number}",
                )
            )

    if len(body) == 1:
        body.append(_text("選択できるタスクがありません。"))

    return flex_message(_bubble("タスク一覧", body), "タスク一覧")


def build_task_confirmation(task_number, task_name):
    body = [
        _text(f"「{task_name}」を完了扱いにしますか？"),
        _button(
            "完了する",
            f"action=task_complete&task_number={task_number}",
        ),
        _button(
            "戻る",
            "action=task_list",
            style="secondary",
        ),
    ]
    return flex_message(
        _bubble("タスク完了の確認", body),
        "タスク完了確認",
    )


def build_player_selection(title, players, action):
    body = [_text("対象のプレイヤーを選択してください。")]

    for player in players:
        user_id = player.get("userId")
        name = player.get("displayName", "Unknown")

        if not user_id:
            continue

        body.append(
            _button(
                name,
                f"action={action}_select&target_id={user_id}",
            )
        )

    if len(body) == 1:
        body.append(_text("選択できるプレイヤーがいません。"))

    return flex_message(_bubble(title, body), title)


def build_action_confirmation(title, message, action, target_id):
    body = [
        _text(message),
        _button(
            "実行する",
            f"action={action}_confirm&target_id={target_id}",
        ),
        _button(
            "キャンセル",
            "action=cancel",
            style="secondary",
        ),
    ]
    return flex_message(_bubble(title, body), title)


def build_settings():
    items = [
        ("参加者一覧", "participants"),
        ("役職確認", "my_role"),
        ("ルール確認", "rules"),
        ("参加", "join"),
        ("離脱", "leave"),
        ("開始", "start"),
        ("終了", "end"),
    ]

    body = [
        _button(label, f"action={action}")
        for label, action in items
    ]

    return flex_message(_bubble("設定", body), "設定メニュー")


def build_participants(players):
    body = []

    for player in players:
        alive = str(player.get("alive", "TRUE")).upper() == "TRUE"
        status = "生存" if alive else "脱落"
        body.append(
            _text(
                f"{player.get('displayName', 'Unknown')}：{status}",
                "sm",
            )
        )

    if not body:
        body.append(_text("参加者はいません。"))

    return flex_message(
        _bubble("参加者一覧", body),
        "参加者一覧",
    )


def build_role(role, allies=None):
    if role == "imposter":
        body = [
            _text("あなたの役職はチンポスターです。", "md", "#D94A4A", "bold"),
            _text("味方のチンポスター"),
        ]

        if allies:
            body.extend(_text(name) for name in allies)
        else:
            body.append(_text("あなた以外の味方はいません。"))
    else:
        body = [
            _text("あなたの役職はアナルーです。", "md", "#2878D0", "bold"),
        ]

    return flex_message(_bubble("役職確認", body), "あなたの役職")


def build_rules():
    body = [
        _text("アナルー"),
        _text("タスクを進め、チンポスターを見つけます。"),
        {"type": "separator", "margin": "md"},
        _text("チンポスター"),
        _text("正体を隠しながらゲームを進めます。"),
        {"type": "separator", "margin": "md"},
        _text("会議・投票"),
        _text("会議中に投票し、最多票のプレイヤーが脱落します。"),
        {"type": "separator", "margin": "md"},
        _text("勝利条件"),
        _text("チンポスターがいなくなる、またはアナルーのタスクが完了するとアナルーの勝利です。チンポスターがアナルーと同数以上になるとチンポスターの勝利です。"),
    ]
    return flex_message(_bubble("ルール確認", body), "ゲームルール")


def build_simple(title, message):
    return flex_message(
        _bubble(title, [_text(message)]),
        title,
    )
