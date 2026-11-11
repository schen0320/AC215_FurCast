"""Execute the packaged Austin trainer with packaged configuration files."""
import sys
from pathlib import Path


def main():
    from los_cox.scripts.train import main as train
    args = sys.argv[1:]
    if '--config' in args:
        i = args.index('--config') + 1
        config = args[i]
        if not config.startswith('gs://') and not Path(config).is_absolute():
            args[i] = str(Path(__file__).resolve().parents[1]/'los_cox'/config)
    train(args)


if __name__ == '__main__':
    main()
