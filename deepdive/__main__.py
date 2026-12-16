"""Entry point. The installed app also starts its helper processes through here."""
import sys


def run():
    if sys.argv[1:2] == ["--child"]:
        if sys.argv[2] == "pet":
            from deepdive import pet as part
        else:
            from deepdive import overlay as part
        part.serve()
        return
    if sys.argv[1:2] == ["--uninstall"]:
        from deepdive.uninstall import main
    else:
        from deepdive.app import main
    main()


if __name__ == "__main__":
    run()
