import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from cryptography.fernet import Fernet
from cyclopts import App

encrypted_password_prefix = "$ENCRYPTED$"

key_path = Path.home().joinpath("secret.key")
config_path = Path.home().joinpath("vestel_charger_config.yaml")


def generate_key():
    """Generate a key and instantiate a Fernet object."""
    key = Fernet.generate_key()
    key_path.write_bytes(key)
    return key


def load_key():
    """Load the previously generated key."""
    if not key_path.exists():
        return generate_key()
    return key_path.read_bytes()


def encrypt_message(message, key):
    """Encrypts a message using the provided key."""
    encoded_message = message.encode()
    f = Fernet(key)
    encrypted_message = f.encrypt(encoded_message)
    return encrypted_message.decode("utf-8")


def decrypt_message(encrypted_message, key):
    """Decrypts an encrypted message using the provided key."""
    f = Fernet(key)
    decrypted_message = f.decrypt(encrypted_message.encode())
    return decrypted_message.decode("utf-8")


@dataclass
class Config:
    host: str
    port: int
    user: str
    password: str
    _password: str = field(repr=False, init=False, default="")

    @property
    def password(self):
        assert self._password, "Password is not set"
        return self._password

    @password.setter
    def password(self, value):
        key = load_key()
        if value.startswith(encrypted_password_prefix):
            self._password = value
        else:
            self._password = "$ENCRYPTED$" + encrypt_message(value, key)

    def get_password_decrypted(self):
        assert self._password.startswith(encrypted_password_prefix), "Password is not encrypted"
        key = load_key()
        return decrypt_message(self._password[len(encrypted_password_prefix) :], key)

    @classmethod
    def from_yaml(cls, path: Path):
        dct = yaml.safe_load(path.read_text())
        return cls(**dct)

    def to_yaml(self, path: Path):
        path.write_text(yaml.dump({k.replace("_password", "password"): v for k, v in self.__dict__.items()}))


def get_config():
    if config_path.exists():
        config = Config.from_yaml(config_path)

    else:
        # create via commandline input
        host = input("Enter host: ")
        port = int(input("Enter port: "))
        user = input("Enter user: ")
        # read password securely and hide input from commandline
        password = input("Enter password: ")
        config = Config(host, port, user, password)
        config.to_yaml(config_path)
    return config


def generate_key_test():
    # Usage example
    _key = generate_key()  # Save this key to use for decryption
    encrypted_password = encrypt_message("my_super_secret_password", _key)
    print("Encrypted:", encrypted_password)

    # To decrypt
    decrypted_password = decrypt_message(encrypted_password, _key)
    print("Decrypted:", decrypted_password)


app = App()


class Timer:
    def __init__(self, name="Timer"):
        self.name = name
        self.start = None

    def __enter__(self):
        self.start = time.perf_counter()

    def __exit__(self, exc_type, exc_val, exc_tb):
        print(f"{self.name} took: {time.perf_counter() - self.start:.2f} seconds")


@app.default()
async def test_get_and_set_phases_and_current():
    from vestel_ecv04_client import get_phases_and_current_selection, login, query_main_page, set_phases_and_current

    config = get_config()
    cookies = await login(config.host, config.user, config.get_password_decrypted())
    if cookies is None:
        print("Login failed")
        return

    with Timer("Query main page"):
        html_content = await query_main_page(config.host, cookies)

    print("Here's the main page:\n\n", html_content[:100])
    phases_and_current = get_phases_and_current_selection(html_content)
    print("phases and current: ", phases_and_current)
    new_phases = 1 if phases_and_current.num_phases == 3 else 3
    result = await set_phases_and_current(
        config.host, cookies, new_phases, max(6, (phases_and_current.current + 1) % 17)
    )
    print("Set phases and current to:", result)


if __name__ == "__main__":
    app()
