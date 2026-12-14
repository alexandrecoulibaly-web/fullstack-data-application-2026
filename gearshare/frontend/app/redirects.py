def safe_local_path(candidate: str | None) -> str:
    if (
        candidate
        and candidate.startswith("/")
        and not candidate.startswith(("//", "/\\"))
        and "\\" not in candidate
        and not any(ord(character) < 32 for character in candidate)
    ):
        return candidate
    return "/items"
