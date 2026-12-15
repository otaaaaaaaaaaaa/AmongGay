
import io
import logging
from pathlib import Path

from PIL import Image

from config.line_client import (
    create_rich_menu,
    upload_rich_menu_image,
    link_rich_menu,
    unlink_rich_menu,
)

from services.game_state_service import (
    get_rich_menu_ids,
    save_rich_menu_ids,
    get_value,
    set_value,
)

from services.user_service import get_all_users
from services.player_service import get_players

logger = logging.getLogger(__name__)


# =====================================
# 設定
# =====================================

MENU_SIZE = {
    "width": 2500,
    "height": 1686,
}

BASE_DIR = Path(__file__).resolve().parent.parent

# 新しい画像ファイル
MENU_FILES = {
    "common": BASE_DIR / "assets" / "common2.jpeg",
    "crew": BASE_DIR / "assets" / "crew2.jpeg",
    "imposter": BASE_DIR / "assets" / "imposter2.jpeg",
}


# =====================================
# 画像処理
# =====================================

def _prepare_image(path):
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(
            f"リッチメニュー画像がありません: {path}"
        )

    logger.info(
        "リッチメニュー画像読み込み開始: %s",
        path
    )

    try:
        with open(path, "rb") as file:
            raw_data = file.read()

        logger.info(
            "画像ファイル情報: path=%s size=%s bytes header=%s",
            path,
            len(raw_data),
            raw_data[:16].hex()
        )

        if not raw_data:
            raise ValueError("画像ファイルが空です")

        with Image.open(io.BytesIO(raw_data)) as original:
            logger.info(
                "画像認識成功: format=%s size=%s mode=%s",
                original.format,
                original.size,
                original.mode
            )

            original.load()

            image = original.convert("RGB")

            image = image.resize(
                (
                    MENU_SIZE["width"],
                    MENU_SIZE["height"]
                ),
                Image.Resampling.LANCZOS
            )

            output = io.BytesIO()

            image.save(
                output,
                format="PNG",
                optimize=True
            )

            data = output.getvalue()

            # PNGが1MBを超えた場合は減色して再圧縮
            if len(data) > 1_000_000:
                logger.warning(
                    "PNGが1MBを超えたため減色します: %s",
                    path
                )

                image = image.quantize(
                    colors=256,
                    method=Image.Quantize.MEDIANCUT
                )

                output = io.BytesIO()

                image.save(
                    output,
                    format="PNG",
                    optimize=True
                )

                data = output.getvalue()

            if len(data) > 1_000_000:
                raise ValueError(
                    f"画像サイズが1MBを超えています: "
                    f"{len(data)} bytes"
                )

            logger.info(
                "画像変換成功: %s / %s bytes",
                path,
                len(data)
            )

            return data

    except Exception:
        logger.exception(
            "リッチメニュー画像の処理に失敗: %s",
            path
        )
        raise


# =====================================
# エリア定義
# =====================================

def _area(x, y, width, height, action):
    return {
        "bounds": {
            "x": x,
            "y": y,
            "width": width,
            "height": height
        },
        "action": {
            "type": "postback",
            "data": f"action={action}"
        }
    }


def _common_areas():
    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(0, 0, cell_w, top_h, "status"),
        _area(cell_w, 0, cell_w, top_h, "meeting"),
        _area(cell_w * 2, 0, 2500 - cell_w * 2, top_h, "vote"),

        _area(0, top_h, cell_w, 843, "settings"),
        _area(cell_w, top_h, cell_w, 843, "role_menu"),
        _area(cell_w * 2, top_h, 2500 - cell_w * 2, 843, "role_menu"),
    ]


def _crew_areas():
    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(0, 0, cell_w, top_h, "task_list"),
        _area(cell_w, 0, cell_w, top_h, "resolve_sabotage"),
        _area(cell_w * 2, 0, 2500 - cell_w * 2, top_h, "task_list"),

        _area(0, top_h, 2500, 843, "common_menu"),
    ]


def _imposter_areas():
    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(0, 0, cell_w, top_h, "kill"),
        _area(cell_w, 0, cell_w, top_h, "sabotage"),
        _area(cell_w * 2, 0, 2500 - cell_w * 2, top_h, "task_list"),

        _area(0, top_h, 2500, 843, "common_menu"),
    ]


# =====================================
# リッチメニュー定義
# =====================================

def _build_menu(name, areas):
    return {
        "size": MENU_SIZE,
        "selected": True,
        "name": name,
        "chatBarText": "メニュー",
        "areas": areas
    }


MENU_DEFINITIONS = {
    "common": _build_menu(
        "Among Gay メインメニュー",
        _common_areas()
    ),
    "crew": _build_menu(
        "Among Gay アナルーメニュー",
        _crew_areas()
    ),
    "imposter": _build_menu(
        "Among Gay チンポスターメニュー",
        _imposter_areas()
    ),
}


# =====================================
# メニュー作成
# =====================================

def create_menu(menu_type):
    if menu_type not in MENU_DEFINITIONS:
        raise ValueError(
            f"不明なメニュータイプ: {menu_type}"
        )

    # 先に画像を完全に読み込む
    image_data = _prepare_image(
        MENU_FILES[menu_type]
    )

    definition = MENU_DEFINITIONS[menu_type]

    logger.info(
        "LINEリッチメニュー作成開始: %s",
        menu_type
    )

    menu_id = create_rich_menu(definition)

    if not menu_id:
        raise RuntimeError(
            f"{menu_type} のリッチメニュー作成に失敗しました"
        )

    logger.info(
        "LINEリッチメニュー作成成功: %s / %s",
        menu_type,
        menu_id
    )

    upload_rich_menu_image(
        menu_id,
        image_data
    )

    logger.info(
        "リッチメニュー画像アップロード成功: %s",
        menu_type
    )

    return menu_id


def create_all_rich_menus():
    """
    未作成のメニューだけ作成する。

    1つ作成するごとにSupabaseへ保存する。
    既存IDがある場合は再利用する。
    """

    menu_ids = get_rich_menu_ids() or {}

    if not isinstance(menu_ids, dict):
        logger.warning(
            "richMenuIdsの形式が不正です。初期化します。"
        )
        menu_ids = {}

    for menu_type in MENU_DEFINITIONS:

        if menu_ids.get(menu_type):
            logger.info(
                "既存リッチメニューを再利用: %s",
                menu_type
            )
            continue

        logger.info(
            "リッチメニューを作成します: %s",
            menu_type
        )

        menu_id = create_menu(menu_type)

        menu_ids[menu_type] = menu_id

        # 1件ずつ保存する
        save_rich_menu_ids(menu_ids)

        logger.info(
            "リッチメニューID保存成功: %s",
            menu_type
        )

    logger.info(
        "全リッチメニューの準備が完了しました: %s",
        menu_ids
    )

    return menu_ids


# =====================================
# メニューID取得
# =====================================

def get_menu_id(menu_type):
    menu_ids = get_rich_menu_ids() or {}

    menu_id = menu_ids.get(menu_type)

    if not menu_id:
        raise RuntimeError(
            f"リッチメニューが未作成です: {menu_type}"
        )

    return menu_id


# =====================================
# リッチメニューの一時停止・再開
# =====================================

def is_rich_menu_enabled():
    """未設定の既存環境は従来どおり有効として扱う。"""
    return str(
        get_value("richMenusEnabled", "true")
    ).lower() != "false"


def pause_all_user_menus():
    """全ユーザーの紐付けだけを解除し、メニュー本体は保持する。"""
    if not set_value("richMenusEnabled", "false"):
        return {"success": False, "unlinked": 0, "failed": 0}

    unlinked = 0
    failed = []

    for user in get_all_users():
        user_id = user.get("user_id") or user.get("userId")
        if not user_id:
            continue

        try:
            unlink_user_menu(user_id)
            unlinked += 1
        except Exception:
            logger.exception("リッチメニュー停止エラー: %s", user_id)
            failed.append(str(user_id))

    return {
        "success": len(failed) == 0,
        "unlinked": unlinked,
        "failed": len(failed),
    }


def resume_all_user_menus():
    """現在のゲーム状態に応じて、全ユーザーのメニューを再設定する。"""
    if not set_value("richMenusEnabled", "true"):
        return {"success": False, "linked": 0, "failed": 0}

    linked = 0
    failed = []

    if get_value("status") == "running":
        for player in get_players():
            user_id = player.get("userId")
            role = player.get("role")
            if not user_id or role not in ("crew", "imposter"):
                continue

            try:
                switch_to_role(user_id, role)
                linked += 1
            except Exception:
                logger.exception("リッチメニュー再開エラー: %s", user_id)
                failed.append(str(user_id))
    else:
        for user in get_all_users():
            user_id = user.get("user_id") or user.get("userId")
            if not user_id:
                continue

            try:
                switch_to_common(user_id)
                linked += 1
            except Exception:
                logger.exception("リッチメニュー再開エラー: %s", user_id)
                failed.append(str(user_id))

    return {
        "success": len(failed) == 0,
        "linked": linked,
        "failed": len(failed),
    }


# =====================================
# ユーザーのメニュー切り替え
# =====================================

def switch_user_menu(user_id, menu_type):
    if not is_rich_menu_enabled():
        logger.info("リッチメニュー停止中のため紐付けをスキップ: %s", user_id)
        return False

    menu_id = get_menu_id(menu_type)

    return link_rich_menu(
        str(user_id),
        menu_id
    )


def switch_to_common(user_id):
    return switch_user_menu(
        user_id,
        "common"
    )


def switch_to_role(user_id, role):
    if role == "crew":
        menu_type = "crew"

    elif role == "imposter":
        menu_type = "imposter"

    else:
        raise ValueError(
            f"不明な役職です: {role}"
        )

    return switch_user_menu(
        user_id,
        menu_type
    )


def unlink_user_menu(user_id):
    return unlink_rich_menu(
        str(user_id)
    )
