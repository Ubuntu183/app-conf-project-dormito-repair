from argparse import ArgumentParser
from getpass import getpass

from pydantic import ValidationError

from .accounts import Credentials, add_account
from .database import session_factory
from .models import Role


def main() -> None:
    parser = ArgumentParser(
        description="Создать учётную запись дежурного DormitoRepair"
    )
    parser.add_argument("email", help="Email дежурного")
    arguments = parser.parse_args()
    password = getpass("Пароль: ")
    if password != getpass("Повторите пароль: "):
        parser.error("Пароли не совпадают")
    try:
        credentials = Credentials.model_validate(
            {"email": arguments.email, "password": password}
        )
    except ValidationError:
        parser.error("Проверьте email и длину пароля: от 12 до 128 символов")

    with session_factory() as db:
        user = add_account(db, credentials, Role.DUTY)
        if user is None:
            parser.error("Учётная запись с этим email уже существует")
        db.commit()
    print("Учётная запись дежурного создана")


if __name__ == "__main__":
    main()
