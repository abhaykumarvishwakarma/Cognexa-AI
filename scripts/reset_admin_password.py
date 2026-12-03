from getpass import getpass

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models.role import Role  # noqa: F401
from app.db.models.user import User
from app.db.models.user_role import UserRole
from app.db.session import SessionLocal


def main() -> None:
    print("\n=== Cognexa AI | Admin Password Reset ===\n")

    email = input("Admin email [admin@cognexa.com]: ").strip()
    if not email:
        email = "admin@cognexa.com"

    password = input("Enter new password: ")
    confirm_password = input("Confirm new password: ")

    if password != confirm_password:
        print("\nError: Passwords do not match.")
        return

    if len(password) < 12:
        print("\nError: Password must contain at least 12 characters.")
        return

    confirmation = input(
        "\nThis will replace the password hash for this account."
        "\nType RESET to confirm: "
    ).strip()

    if confirmation != "RESET":
        print("\nPassword reset cancelled.")
        return

    password_hasher = PasswordHash.recommended()

    with SessionLocal() as db:
        try:
            statement = (
                select(User)
                .options(
                    selectinload(User.roles).joinedload(UserRole.role)
                )
                .where(User.email == email)
            )

            user = db.scalar(statement)

            if user is None:
                print(f"\nError: No account found for {email}.")
                return

            role_names = {
                user_role.role.name
                for user_role in user.roles
            }

            if "admin" not in role_names:
                print("\nError: This account does not have the admin role.")
                return

            user.hashed_password = password_hasher.hash(password)

            db.commit()

            print("\nSuccess! Admin password updated.")
            print(f"Account: {user.email}")
            print("You can now log in using your new password.")

        except Exception:
            db.rollback()
            print("\nPassword reset failed. Database changes were rolled back.")
            raise


if __name__ == "__main__":
    main()

