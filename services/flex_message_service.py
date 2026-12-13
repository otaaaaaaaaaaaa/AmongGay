
from urllib.parse import urlencode


# =====================================
# 共通パーツ
# =====================================

def _text(text, size="md", weight="regular", color="#333333"):
    return {
        "type": "text",
        "text": str(text),
        "size": size,
        "weight": weight,
        "color": color,
        "wrap": True,
    }


def _button(label, data, style="primary", color="#536DFE"):
    return {
        "type": "button",
        "style": style,
        "color": color,
        "action": {
            "type": "postback",
            "label": str(label)[:20],
            "data": data,
            "displayText": str(label),
        },
        "height": "sm",
    }


def _bubble(title, contents, footer=None):
    bubble = {
        "type": "bubble",
        "size": "mega",
        "body": {
            "type": "box",
            "layout": "vertical",
            "spacing": "md",
            "contents": [
                _text(title, "xl", "bold"),
                {
                    "type": "separator",
                    "margin": "md",
                },
                *contents,
            ],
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


def _flex(title, contents, footer=None):
    return {
        "type": "flex",
        "altText": title[:400],
        "contents": _bubble(
            title,
            contents,
            footer
        ),
    }


def _postback(action, **params):
    data = {
        "action": action,
        **{
            key: str(value)
            for key, value in params.items()
            if value is not None
        },
    }

    return urlencode(data)


# =====================================
# 設定メニュー
# =====================================

def build_settings_menu(is_admin=False):
    contents = [
        _text(
            "操作したい項目を選択してください。",
            "sm",
            color="#666666"
        ),
        _button(
            "参加者一覧",
            _postback("participants")
        ),
        _button(
            "役職確認",
            _postback("my_role")
        ),
        _button(
            "ルール確認",
            _postback("rules"),
            style="secondary",
            color="#607D8B"
        ),
        _button(
            "参加",
            _postback("join"),
            color="#2E7D32"
        ),
        _button(
            "離脱",
            _postback("leave"),
            style="secondary",
            color="#757575"
        ),
    ]

    if is_admin:
        contents.extend([
            {
                "type": "separator",
                "margin": "md",
            },
            _text(
                "管理者メニュー",
                "md",
                "bold"
            ),
            _button(
                "ゲーム開始",
                _postback("start_game"),
                color="#2E7D32"
            ),
            _button(
                "ゲーム終了",
                _postback("end_game"),
                color="#C62828"
            ),
        ])

    return _flex(
        "設定メニュー",
        contents
    )


# =====================================
# 参加者一覧
# =====================================

def build_participants_menu(participants):
    contents = []

    if not participants:
        contents.append(
            _text(
                "現在、参加登録している人はいません。",
                color="#777777"
            )
        )

    else:
        for index, player in enumerate(participants, 1):
            name = player.get(
                "displayName",
                "Unknown"
            )

            contents.append(
                _text(
                    f"{index}. {name}",
                    "md"
                )
            )

    return _flex(
        f"参加者一覧（{len(participants)}人）",
        contents
    )


# =====================================
# 役職確認
# =====================================

def build_role_menu(player, allies=None):
    role = str(
        player.get("role", "")
    ).lower()

    if role == "imposter":
        contents = [
            _text(
                "あなたはチンポスターです。",
                "lg",
                "bold",
                "#D32F2F"
            ),
            _text(
                "チンポスターの仲間",
                "md",
                "bold"
            ),
        ]

        allies = allies or []

        if allies:
            for ally in allies:
                if ally.get("userId") == player.get("userId"):
                    continue

                contents.append(
                    _text(
                        ally.get("displayName", "Unknown")
                    )
                )
        else:
            contents.append(
                _text("仲間はいません。")
            )

    else:
        contents = [
            _text(
                "あなたはアナルーです。",
                "lg",
                "bold",
                "#2E7D32"
            ),
        ]

    return _flex(
        "あなたの役職",
        contents
    )


# =====================================
# ルール確認
# =====================================

def build_rules_menu():
    contents = [
        _text(
            "ゲームの基本ルール",
            "md",
            "bold"
        ),
        _text(
            "・アナルーはタスクを完了させるか、"
            "チンポスターを全員追放すると勝利します。"
        ),
        _text(
            "・チンポスターはアナルーと同数になると勝利します。"
        ),
        _text(
            "・会議では投票によって追放者を決定します。"
        ),
        _text(
            "・タスクの全体進捗にはアナルーのタスクだけが加算されます。"
        ),
        _text(
            "・サボタージュが発生した場合は、"
            "アナルーが対処できます。"
        ),
        _text(
            "・死亡後の操作には制限があります。"
        ),
    ]

    return _flex(
        "ゲームルール",
        contents
    )


# =====================================
# ゲーム状況
# =====================================

def build_status_menu(
    alive_players,
    events,
    voted_players,
    task_progress
):
    contents = [
        _text(
            "生存者一覧",
            "md",
            "bold"
        ),
    ]

    if alive_players:
        for index, player in enumerate(alive_players, 1):
            contents.append(
                _text(
                    f"{index}. {player['displayName']}"
                )
            )
    else:
        contents.append(
            _text("生存者はいません。")
        )

    contents.append({
        "type": "separator",
        "margin": "md",
    })

    contents.append(
        _text(
            "投票状況",
            "md",
            "bold"
        )
    )

    if voted_players:
        for player in voted_players:
            contents.append(
                _text(
                    f"✓ {player['displayName']}"
                )
            )
    else:
        contents.append(
            _text("まだ投票した人はいません。")
        )

    contents.append({
        "type": "separator",
        "margin": "md",
    })

    contents.extend([
        _text(
            "自分のタスク進捗",
            "md",
            "bold"
        ),
        _text(
            f"個人：{task_progress['personal_completed']}"
            f"/{task_progress['personal_total']}"
        ),
        _text(
            f"全体：{task_progress['global_completed']}"
            f"/{task_progress['global_total']}"
        ),
    ])

    contents.append({
        "type": "separator",
        "margin": "md",
    })

    contents.append(
        _text(
            "直近のイベント",
            "md",
            "bold"
        )
    )

    if events:
        for event in events[-3:][::-1]:
            contents.append(
                _text(
                    f"・{event}",
                    "sm"
                )
            )
    else:
        contents.append(
            _text("イベント履歴はありません。")
        )

    return _flex(
        "ゲーム状況",
        contents
    )


# =====================================
# タスク一覧
# =====================================

def build_task_selection(tasks):
    contents = [
        _text(
            "完了したいタスクを選択してください。",
            "sm",
            color="#666666"
        )
    ]

    if not tasks:
        contents.append(
            _text("現在、タスクはありません。")
        )

    for index, task in enumerate(tasks, 1):
        if task["completed"]:
            contents.append(
                _text(
                    f"✓ {index}. {task['name']}",
                    color="#888888"
                )
            )
        else:
            contents.append(
                _button(
                    f"{index}. {task['name']}",
                    _postback(
                        "task_select",
                        task_number=index
                    ),
                    color="#00897B"
                )
            )

    return _flex(
        "タスク一覧",
        contents
    )


def build_task_confirmation(task_number, task_name):
    contents = [
        _text(
            f"「{task_name}」を完了しますか？",
            "md"
        ),
        _button(
            "完了する",
            _postback(
                "task_confirm",
                task_number=task_number
            ),
            color="#2E7D32"
        ),
        _button(
            "戻る",
            _postback("tasks"),
            style="secondary",
            color="#757575"
        ),
    ]

    return _flex(
        "タスク完了確認",
        contents
    )


def build_task_completed(
    task_name,
    personal_completed,
    personal_total,
    global_completed,
    global_total
):
    contents = [
        _text(
            f"「{task_name}」を完了しました。",
            "md",
            "bold",
            "#2E7D32"
        ),
        {
            "type": "separator",
            "margin": "md",
        },
        _text(
            "個人進捗",
            "sm",
            "bold"
        ),
        _text(
            f"{personal_completed}/{personal_total}",
            "xl",
            "bold"
        ),
        _text(
            "全体進捗",
            "sm",
            "bold"
        ),
        _text(
            f"{global_completed}/{global_total}",
            "xl",
            "bold"
        ),
    ]

    return _flex(
        "タスク完了",
        contents
    )


# =====================================
# 投票対象選択
# =====================================

def build_vote_selection(players):
    contents = [
        _text(
            "投票する相手を選択してください。",
            "sm",
            color="#666666"
        )
    ]

    if not players:
        contents.append(
            _text("投票できる相手がいません。")
        )

    for player in players:
        contents.append(
            _button(
                player["displayName"],
                _postback(
                    "vote_select",
                    target_id=player["userId"]
                ),
                color="#3949AB"
            )
        )

    return _flex(
        "投票",
        contents
    )


def build_vote_confirmation(target):
    contents = [
        _text(
            f"{target['displayName']} に投票しますか？",
            "md"
        ),
        _button(
            "投票する",
            _postback(
                "vote_confirm",
                target_id=target["userId"]
            ),
            color="#C62828"
        ),
        _button(
            "戻る",
            _postback("vote"),
            style="secondary",
            color="#757575"
        ),
    ]

    return _flex(
        "投票確認",
        contents
    )


# =====================================
# 殺害対象選択
# =====================================

def build_kill_selection(players):
    contents = [
        _text(
            "対象を選択してください。",
            "sm",
            color="#666666"
        )
    ]

    if not players:
        contents.append(
            _text("選択できる対象はいません。")
        )

    for player in players:
        contents.append(
            _button(
                player["displayName"],
                _postback(
                    "kill_select",
                    target_id=player["userId"]
                ),
                color="#C62828"
            )
        )

    return _flex(
        "対象選択",
        contents
    )


def build_kill_confirmation(target):
    contents = [
        _text(
            f"{target['displayName']} を対象にしますか？",
            "md"
        ),
        _text(
            "実行すると対象者の状態が変更され、"
            "グループへの通知は5分後に行われます。",
            "sm",
            color="#777777"
        ),
        _button(
            "実行する",
            _postback(
                "kill_confirm",
                target_id=target["userId"]
            ),
            color="#C62828"
        ),
        _button(
            "戻る",
            _postback("kill"),
            style="secondary",
            color="#757575"
        ),
    ]

    return _flex(
        "操作確認",
        contents
    )


# =====================================
# 汎用メッセージ
# =====================================

def build_notice(title, message):
    return _flex(
        title,
        [
            _text(message)
        ]
    )
