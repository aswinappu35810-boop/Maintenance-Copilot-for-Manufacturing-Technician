"""Add (or remove) a login account from the command line.

(Accounts can also be made on the site: Login page, "Sign up".)

Run:  python add_user.py                 add an account (asks for the details)
      python add_user.py --remove NAME   remove the account NAME

The password is typed hidden and saved ONLY as a bcrypt hash in config.yaml.
"""
import getpass
import sys

from utils.accounts import create_account, load_config, save_config


def add_user():
    username = input("Username (no spaces): ")
    name = input("Full name (shown in the app): ")
    email = input("Email (optional, press Enter to skip): ")
    password = getpass.getpass("Password (at least 8 characters, hidden): ")
    again = getpass.getpass("Type it again: ")
    problem = create_account(username, name, password, again, email)
    if problem:
        sys.exit(f"{problem} Nothing was saved.")
    print(f"Added '{username.strip().lower()}'. The password is stored only as a hash.")


def remove_user(username):
    config = load_config()
    if config["credentials"]["usernames"].pop(username, None) is None:
        sys.exit(f"No account called '{username}'.")
    save_config(config)
    print(f"Removed '{username}'.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--remove":
        remove_user(sys.argv[2])
    else:
        add_user()
