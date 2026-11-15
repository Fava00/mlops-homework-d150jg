"""Run each DVC stage by hand with python -m mlops_project.pipeline STAGE."""
import argparse
import sys


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['validate', 'prepare', 'train', 'evaluate', 'gate'])
    args = parser.parse_args()
    if args.stage == 'validate':
        from .validation import validate
        validate()
    elif args.stage == 'prepare':
        from .preparation import prepare
        prepare()
    elif args.stage == 'train':
        from .training import train
        train()
    elif args.stage == 'evaluate':
        from .evaluation import evaluate
        evaluate()
    else:
        from .gate import run_gate
        run_gate()


if __name__ == '__main__':
    main()
