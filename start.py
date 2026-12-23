"""Compatibility entry point for the MiniJMP Web desktop."""
from runpy import run_module


def main():
    run_module('start_web', run_name='__main__')


if __name__ == '__main__':
    main()
