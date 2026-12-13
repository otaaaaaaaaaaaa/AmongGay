
import argparse
import logging
import sys
from pathlib import Path

# プロジェクトのルートをPythonの検索パスに追加
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from services.rich_menu_service import (
    create_all_rich_menus,
)

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s "
        "%(levelname)s "
        "%(name)s: "
        "%(message)s"
    )
)


def main():
    parser = argparse.ArgumentParser(
        description="Among Gay のリッチメニューを作成"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="既存のメニューを作り直す"
    )

    args = parser.parse_args()

    result = create_all_rich_menus(
        force=args.force
    )

    print("")
    print("リッチメニュー作成完了")
    print("")

    for name, rich_menu_id in result.items():
        print(f"{name}: {rich_menu_id}")


if __name__ == "__main__":
    main()
