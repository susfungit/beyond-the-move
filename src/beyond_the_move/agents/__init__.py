from pathlib import Path


def prompt(role):
    return (Path(__file__).parent / "prompts" / (role + ".txt")).read_text().strip()
