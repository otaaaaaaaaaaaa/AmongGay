
def _text(
    value,
    size="sm",
    color="#333333",
    weight="regular",
    wrap=True,
):
    return {
        "type": "text",
        "text": str(value),
        "size": size,
        "color": color,
        "weight": weight,
        "wrap": wrap,
    }


def _button(label, data, style="secondary"):
    return {
        "type": "button",
        "style": style,
        "height": "sm",
        "action": {
            "type": "postback",
            "label": str(label),
            "data": data,
            "displayText": str(label),
        },
    }


def _bubble(body, footer=None):
    result = {
        "type": "bubble",
        "body": {
            "type": "box",
            "layout": "vertical",
            "spacing": "md",
            "contents": body,
        },
    }

    if footer:
        result["footer"] = {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "contents": footer,
        }

    return result


def flex_message(contents):
    return {
        "type": "flex",
        "altText": "Among Gay",
        "contents": contents,
    }


def _separator():
    return {
        "type": "separator",
        "margin": "md",
    }


# =========================================================
# 状況
# =========================================================

def build_status(
    players,
    events,
    voted_players,
    task_progress,
):
    alive_players = [
        p for p in players
        if str(p.get("alive", "")).upper() == "TRUE"
    ]

    body = [
        _text("📊 現在の状況", "xl", weight="bold"),
        _text(
            f"生存者: {len(alive_players)}人",
            "md",
            weight="bold",
        ),
        _separator(),
        _text("🟢 生存者一覧", weight="bold"),
    ]

    if alive_players:
        names = [
            p.get("displayName", "Unknown")
            for p in alive_players
        ]

        body.append(
            _text("、".join(names), wrap=True)
        )
    else:
        body.append(_text("生存者はいません。"))

    body.extend([
        _separator(),
        _text("🗳️ 投票状況", weight="bold"),
    ])

    if voted_players:
        voter_names = [
            p.get("displayName", "Unknown")
            for p in voted_players
        ]

        body.append(
            _text(
                f"投票済み: {len(voted_players)}人"
            )
        )
        body.append(
            _text("、".join(voter_names))
        )
    else:
        body.append(_text("まだ投票はありません。"))

    body.extend([
        _separator(),
        _text("📋 自分のタスク進捗", weight="bold"),
    ])

    if task_progress:
        body.append(
            _text(
                f"{task_progress.get('completed', 0)} / "
                f"{task_progress.get('total', 0)} 完了"
            )
        )
        body.append(
            _text(
                f"残り {task_progress.get('remaining', 0)}個"
            )
        )
    else:
        body.append(_text("ゲーム参加者ではありません。"))

    body.extend([
        _separator(),
        _text("🕘 直近のイベント", weight="bold"),
    ])

    if events:
        for event in events[:3]:
            if isinstance(event, dict):
                message = event.get("message", "")
                time_text = event.get("time", "")

                if time_text:
                    body.append(
                        _text(
                            f"{time_text}\n{message}",
                            color="#666666",
                        )
                    )
                else:
                    body.append(_text(message))
            else:
                body.append(_text(str(event)))
    else:
        body.append(_text("イベントはありません。"))

    return flex_message(_bubble(body))


# =========================================================
# タスク
# =========================================================

def build_task_list(tasks):
    body = [
        _text("📋 タスク一覧", "xl", weight="bold"),
        _text("完了したいタスクを選択してください。"),
    ]

    footer = []

    for index, task in enumerate(tasks, start=1):
        if isinstance(task, dict):
            name = task.get("name", f"タスク{index}")
            completed = bool(task.get("completed", False))
            number = task.get("number", index)
        else:
            name = str(task)
            completed = False
            number = index

        if completed:
            body.append(
                _text(
                    f"✅ {number}. {name}",
                    color="#888888",
                )
            )
        else:
            footer.append(
                _button(
                    f"{number}. {name}",
                    f"action=task_select&task_number={number}",
                )
            )

    if not footer:
        body.append(
            _text("すべてのタスクが完了しています。")
        )

    return flex_message(
        _bubble(body, footer if footer else None)
    )


def build_task_confirmation(tasks, task_number):
    selected = None

    for index, task in enumerate(tasks, start=1):
        if isinstance(task, dict):
            number = task.get("number", index)
            name = task.get("name", f"タスク{number}")
            completed = bool(task.get("completed", False))
        else:
            number = index
            name = str(task)
            completed = False

        if int(number) == int(task_number):
            selected = {
                "number": number,
                "name": name,
                "completed": completed,
            }
            break

    if not selected:
        return flex_message(
            _bubble([
                _text("タスクが見つかりません。"),
            ])
        )

    if selected["completed"]:
        return flex_message(
            _bubble([
                _text("このタスクはすでに完了しています。"),
            ])
        )

    body = [
        _text("タスク完了確認", "xl", weight="bold"),
        _text(
            f"{selected['number']}. {selected['name']}",
            "md",
        ),
        _text("このタスクを完了として登録しますか？"),
    ]

    footer = [
        _button(
            "完了する",
            f"action=task_confirm&task_number={selected['number']}",
            "primary",
        ),
    ]

    return flex_message(_bubble(body, footer))


# =========================================================
# プレイヤー選択
# =========================================================

def build_player_selection(title, players, action):
    body = [
        _text(title, "xl", weight="bold"),
        _text("対象のプレイヤーを選択してください。"),
    ]

    footer = []

    for player in players:
        user_id = str(player.get("userId", ""))
        name = player.get("displayName", "Unknown")

        if not user_id:
            continue

        footer.append(
            _button(
                name,
                f"action={action}_select&target_id={user_id}",
            )
        )

    if not footer:
        body.append(_text("選択できるプレイヤーがいません。"))

    return flex_message(
        _bubble(body, footer if footer else None)
    )


def build_action_confirmation(action, target_id, target_name):
    if action == "kill":
        title = "殺害確認"
        description = (
            f"{target_name}を対象にします。\n"
            "このアクションを実行しますか？"
        )
        confirm_action = "kill_confirm"

    elif action == "vote":
        title = "投票確認"
        description = (
            f"{target_name}に投票します。\n"
            "この内容で投票しますか？"
        )
        confirm_action = "vote_confirm"

    else:
        title = "確認"
        description = "この操作を実行しますか？"
        confirm_action = f"{action}_confirm"

    body = [
        _text(title, "xl", weight="bold"),
        _text(description, "md"),
    ]

    footer = [
        _button(
            "実行する",
            f"action={confirm_action}&target_id={target_id}",
            "primary",
        ),
    ]

    return flex_message(_bubble(body, footer))


# =========================================================
# 設定
# =========================================================

def build_settings():
    body = [
        _text("⚙️ 設定", "xl", weight="bold"),
        _text("操作を選択してください。"),
    ]

    footer = [
        _button("参加者一覧", "action=participants"),
        _button("役職確認", "action=role"),
        _button("ルール確認", "action=rules"),
        _button("参加", "action=join", "primary"),
        _button("離脱", "action=leave"),
        _button("ゲーム開始", "action=start", "primary"),
        _button("ゲーム終了", "action=end", "secondary"),
    ]

    return flex_message(_bubble(body, footer))


def build_participants(players):
    body = [
        _text("👥 参加者一覧", "xl", weight="bold"),
    ]

    if not players:
        body.append(_text("参加者はいません。"))
    else:
        for player in players:
            if isinstance(player, dict):
                name = player.get(
                    "displayName",
                    player.get("display_name", "Unknown"),
                )
            else:
                name = str(player)

            body.append(_text(f"・{name}"))

    return flex_message(_bubble(body))


# =========================================================
# 役職
# =========================================================

def build_role(player, allies=None):
    role = player.get("role", "crew")

    if role == "imposter":
        body = [
            _text("🔴 あなたの役職", "md"),
            _text("インポスター", "xxl", color="#D93025", weight="bold"),
            _separator(),
            _text("仲間のインポスター", weight="bold"),
        ]

        allies = allies or []

        if allies:
            for ally in allies:
                body.append(
                    _text(ally.get("displayName", "Unknown"))
                )
        else:
            body.append(_text("あなたのみです。"))

    else:
        body = [
            _text("🟢 あなたの役職", "md"),
            _text("クルー", "xxl", color="#188038", weight="bold"),
        ]

    return flex_message(_bubble(body))


# =========================================================
# ルール
# =========================================================

def build_rules():
    body = [
        _text("📖 ゲームルール", "xl", weight="bold"),
        _text(
            "【クルーの勝利条件】\n"
            "・すべてのインポスターを追放する\n"
            "・全員のタスクを完了する",
            wrap=True,
        ),
        _separator(),
        _text(
            "【インポスターの勝利条件】\n"
            "・生存インポスター数が生存クルー数以上になる\n"
            "・サボタージュが2時間以内に解決されない",
            wrap=True,
        ),
        _separator(),
        _text(
            "【会議・投票】\n"
            "会議開始後、5分間投票できます。\n"
            "最多票のプレイヤーが追放されます。",
            wrap=True,
        ),
        _separator(),
        _text(
            "【タスク】\n"
            "クルーは割り当てられたタスクを完了できます。",
            wrap=True,
        ),
        _separator(),
        _text(
            "【サボタージュ】\n"
            "インポスターが発生させます。\n"
            "クルーは2時間以内に対処してください。",
            wrap=True,
        ),
    ]

    return flex_message(_bubble(body))


def build_simple(title, message):
    return flex_message(
        _bubble([
            _text(title, "xl", weight="bold"),
            _text(message, wrap=True),
        ])
    )
