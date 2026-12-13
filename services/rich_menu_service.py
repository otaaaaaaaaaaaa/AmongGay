
import io
import logging
import os

from PIL import Image, ImageDraw, ImageFont

from linebot.models import (
    RichMenu,
    RichMenuSize,
    RichMenuArea,
    RichMenuBounds,
    PostbackAction,
)

from config.line_client import (
    create_rich_menu,
    upload_rich_menu_image,
    link_rich_menu,
)

from services.game_state_service import (
    save_rich_menu_ids,
    get_rich_menu_ids,
)

logger = logging.getLogger(__name__)

IMAGE_WIDTH = 2500
IMAGE_HEIGHT = 1686

BACKGROUND = "#171923"
BUTTON_COLORS = [
    "#343A50",
    "#3E4964",
    "#485675",
    "#536486",
    "#3C5260",
    "#5B4968",
]

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "C:/Windows/Fonts/msgothic.ttc",
]


def _load_font(size):
    configured = os.getenv("RICH_MENU_FONT")

    candidates = (
        [configured] if configured else []
    ) + FONT_CANDIDATES

    for path in candidates:
        if not path:
            continue

        if os.path.exists(path):
            try:
                return ImageFont.truetype(
                    path,
                    size=size
                )
            except OSError:
                pass

    raise RuntimeError(
        "日本語フォントが見つかりません。"
        "RICH_MENU_FONT に日本語フォントのパスを設定してください。"
    )


def _create_image(buttons, layout):
    image = Image.new(
        "RGB",
        (IMAGE_WIDTH, IMAGE_HEIGHT),
        BACKGROUND
    )

    draw = ImageDraw.Draw(image)

    title_font = _load_font(90)
    button_font = _load_font(76)

    draw.text(
        (IMAGE_WIDTH // 2, 120),
        "AMONG GAY",
        fill="#FFFFFF",
        font=title_font,
        anchor="mm"
    )

    if layout == "grid":
        columns = 3
        rows = 2

        top = 300
        bottom = IMAGE_HEIGHT - 100

        cell_width = IMAGE_WIDTH // columns
        cell_height = (bottom - top) // rows

        for index, button in enumerate(buttons):
            row = index // columns
            column = index % columns

            x1 = column * cell_width + 22
            y1 = top + row * cell_height + 22
            x2 = (column + 1) * cell_width - 22
            y2 = top + (row + 1) * cell_height - 22

            draw.rounded_rectangle(
                (x1, y1, x2, y2),
                radius=36,
                fill=BUTTON_COLORS[
                    index % len(BUTTON_COLORS)
                ],
                outline="#8792A8",
                width=5
            )

            draw.text(
                ((x1 + x2) // 2, (y1 + y2) // 2),
                button["label"],
                fill="#FFFFFF",
                font=button_font,
                anchor="mm"
            )

    elif layout == "rows":
        top = 300
        bottom = IMAGE_HEIGHT - 80
        cell_height = (bottom - top) // len(buttons)

        for index, button in enumerate(buttons):
            y1 = top + index * cell_height + 15
            y2 = top + (index + 1) * cell_height - 15

            draw.rounded_rectangle(
                (30, y1, IMAGE_WIDTH - 30, y2),
                radius=32,
                fill=BUTTON_COLORS[
                    index % len(BUTTON_COLORS)
                ],
                outline="#8792A8",
                width=5
            )

            draw.text(
                (IMAGE_WIDTH // 2, (y1 + y2) // 2),
                button["label"],
                fill="#FFFFFF",
                font=button_font,
                anchor="mm"
            )

    output = io.BytesIO()

    image.save(
        output,
        format="PNG"
    )

    return output.getvalue()


def _postback_area(
    x,
    y,
    width,
    height,
    action,
    label
):
    return RichMenuArea(
        bounds=RichMenuBounds(
            x=x,
            y=y,
            width=width,
            height=height
        ),
        action=PostbackAction(
            data=f"action={action}",
            display_text=label
        )
    )


def _build_menu(name, buttons, layout):
    if layout == "grid":
        columns = 3
        rows = 2

        top = 300
        bottom = IMAGE_HEIGHT - 100

        cell_width = IMAGE_WIDTH // columns
        cell_height = (bottom - top) // rows

        areas = []

        for index, button in enumerate(buttons):
            row = index // columns
            column = index % columns

            areas.append(
                _postback_area(
                    x=column * cell_width,
                    y=top + row * cell_height,
                    width=cell_width,
                    height=cell_height,
                    action=button["action"],
                    label=button["label"]
                )
            )

    else:
        top = 300
        bottom = IMAGE_HEIGHT - 80
        cell_height = (bottom - top) // len(buttons)

        areas = []

        for index, button in enumerate(buttons):
            areas.append(
                _postback_area(
                    x=0,
                    y=top + index * cell_height,
                    width=IMAGE_WIDTH,
                    height=cell_height,
                    action=button["action"],
                    label=button["label"]
                )
            )

    return RichMenu(
        size=RichMenuSize(
            width=IMAGE_WIDTH,
            height=IMAGE_HEIGHT
        ),
        selected=True,
        name=name,
        chat_bar_text=name,
        areas=areas
    )


def _create_one_menu(name, buttons, layout):
    rich_menu = _build_menu(
        name,
        buttons,
        layout
    )

    rich_menu_id = create_rich_menu(rich_menu)

    if not rich_menu_id:
        raise RuntimeError(
            f"{name} のリッチメニュー作成に失敗しました"
        )

    image_bytes = _create_image(
        buttons,
        layout
    )

    upload_rich_menu_image(
        rich_menu_id,
        image_bytes
    )

    logger.info(
        "リッチメニュー作成完了: %s / %s",
        name,
        rich_menu_id
    )

    return rich_menu_id


def create_all_rich_menus(force=False):
    old_ids = get_rich_menu_ids()

    if (
        not force
        and old_ids.get("common")
        and old_ids.get("crew")
        and old_ids.get("imposter")
    ):
        logger.info(
            "リッチメニューはすでに登録されています"
        )
        return old_ids

    common_buttons = [
        {"label": "状況", "action": "status"},
        {"label": "会議", "action": "meeting"},
        {"label": "投票", "action": "vote"},
        {"label": "設定", "action": "settings"},
        {"label": "メニュー切り替え", "action": "switch_menu"},
        {"label": "メニュー切り替え", "action": "switch_menu"},
    ]

    crew_buttons = [
        {"label": "タスク", "action": "tasks"},
        {"label": "対処完了", "action": "resolve_sabotage"},
        {"label": "メインメニューへ", "action": "main_menu"},
    ]

    imposter_buttons = [
        {"label": "殺害", "action": "kill"},
        {"label": "サボタージュ", "action": "sabotage"},
        {"label": "タスク", "action": "tasks"},
        {"label": "メインメニューへ", "action": "main_menu"},
    ]

    created_ids = {}

    try:
        created_ids["common"] = _create_one_menu(
            "Among Gay 共通メニュー",
            common_buttons,
            "grid"
        )

        created_ids["crew"] = _create_one_menu(
            "Among Gay アナルーメニュー",
            crew_buttons,
            "rows"
        )

        created_ids["imposter"] = _create_one_menu(
            "Among Gay チンポスターメニュー",
            imposter_buttons,
            "rows"
        )

        save_rich_menu_ids(
            created_ids["common"],
            created_ids["crew"],
            created_ids["imposter"]
        )

        # 新しい3種類を作成できた後に古いメニューを削除
        for old_id in old_ids.values():
            if old_id and old_id not in created_ids.values():
                try:
                    from config.line_client import delete_rich_menu
                    delete_rich_menu(old_id)
                except Exception:
                    logger.exception(
                        "古いリッチメニュー削除失敗: %s",
                        old_id
                    )

        return created_ids

    except Exception:
        logger.exception(
            "リッチメニュー作成中にエラーが発生しました"
        )

        # 作成途中のメニューを削除
        from config.line_client import delete_rich_menu

        for rich_menu_id in created_ids.values():
            try:
                delete_rich_menu(rich_menu_id)
            except Exception:
                logger.exception(
                    "作成途中メニューの削除失敗: %s",
                    rich_menu_id
                )

        raise


def switch_to_common_menu(user_id):
    ids = get_rich_menu_ids()

    if not ids.get("common"):
        return False

    link_rich_menu(
        str(user_id),
        ids["common"]
    )

    return True


def switch_to_crew_menu(user_id):
    ids = get_rich_menu_ids()

    if not ids.get("crew"):
        return False

    link_rich_menu(
        str(user_id),
        ids["crew"]
    )

    return True


def switch_to_imposter_menu(user_id):
    ids = get_rich_menu_ids()

    if not ids.get("imposter"):
        return False

    link_rich_menu(
        str(user_id),
        ids["imposter"]
    )

    return True
