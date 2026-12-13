
import argparse
import logging

from services.rich_menu_service import (
    create_all_rich_menus,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)


def main():
    parser = argparse.ArgumentParser(
        description="Among Gay のリッチメニューを作成します"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="既存のリッチメニューを作り直します"
    )

    args = parser.parse_args()

    result = create_all_rich_menus(
        force=args.force
    )

    print("リッチメニューの登録が完了しました。")

    for name, rich_menu_id in result.items():
        print(f"{name}: {rich_menu_id}")


if __name__ == "__main__":
    main()
