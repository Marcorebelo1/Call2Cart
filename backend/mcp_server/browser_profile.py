"""Local browser configuration and exclusivity, independent of the agent vendor."""

import os
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
MARKER = ".call2cart-profile"
BROWSING_TOOLS = {"browser_navigate", "browser_navigate_back", "browser_snapshot", "browser_find",
                  "browser_click", "browser_type", "browser_press_key", "browser_select_option",
                  "browser_hover", "browser_tabs", "browser_wait_for", "browser_close"}


class ProfileBusy(RuntimeError):
    pass


def profile_directory(value: str | Path | None = None) -> Path:
    if value:
        result = Path(value).expanduser().resolve()
    elif os.name == "nt":
        result = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Call2Cart" / "browser-profile"
    else:
        result = Path.home() / ".local" / "share" / "Call2Cart" / "browser-profile"
    result = result.resolve()
    if result.is_relative_to(REPOSITORY):
        raise ValueError("O perfil persistente tem de ficar fora do repositório.")
    return result


class ProfileLease:
    """An OS lock between our tasks/manual preparation; never touch Chromium locks."""

    def __init__(self, directory: Path):
        self.directory = profile_directory(directory)
        self.stream = None

    def __enter__(self):
        self.directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stream = self.directory.with_name(self.directory.name + ".call2cart-lock").open("a+b")
        try:
            if stream.seek(0, 2) == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            stream.close()
            raise ProfileBusy("O perfil Call2Cart está ocupado. Fecha a outra tarefa ou preparação do browser e tenta novamente.") from error
        self.stream = stream
        try:
            prepare_profile_directory(self.directory)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *args):
        if self.stream:
            self.stream.close()  # OS releases the lock, including after a process crash.
            self.stream = None


def prepare_profile_directory(directory: Path):
    directory = profile_directory(directory)
    if directory.exists() and any(directory.iterdir()) and not (directory / MARKER).is_file():
        raise ValueError("O diretório não é um perfil dedicado do Call2Cart. Escolhe uma pasta nova e vazia.")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    (directory / MARKER).touch(exist_ok=True)


def browser_arguments(mode: str = "isolated", directory: Path | None = None, *, headed: bool = False) -> tuple[str, ...]:
    if mode not in {"isolated", "persistent"}:
        raise ValueError("Modo de browser inválido: usa isolated ou persistent.")
    if mode == "isolated" and directory is not None:
        raise ValueError("O modo isolado não aceita um diretório de perfil.")
    args = ["--no-webmcp", "--codegen", "none"]
    if not headed:
        args.append("--headless")
    if mode == "isolated":
        args.append("--isolated")
    else:
        args += ["--user-data-dir", str(profile_directory(directory)), "--snapshot-mode", "none", "--image-responses", "omit",
                 "--redact-url-params", "access_token,token,id_token,refresh_token,code,password"]
    return tuple(args)
