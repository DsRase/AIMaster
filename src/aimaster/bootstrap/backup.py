import argparse
import os

from aimaster.adapters.sqlite.maintenance import backup, restore


def main():
    parser = argparse.ArgumentParser(description='Back up or restore the local AIMaster database')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('backup')
    restore_parser = sub.add_parser('restore')
    restore_parser.add_argument('backup_id')
    args = parser.parse_args()
    path = os.environ.get('AIMASTER_DB', '/data/aimaster.sqlite3')
    if args.command == 'backup':
        print(backup(path))
    else:
        restore(path, args.backup_id)
        print('Restored; any previous database was saved in backups.')


if __name__ == '__main__':
    main()
