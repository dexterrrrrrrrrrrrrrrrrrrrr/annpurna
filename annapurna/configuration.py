"""Load only this project's .env; process-manager settings always take precedence."""
import os
from pathlib import Path
from dotenv import dotenv_values


def environment():
    path=Path(os.environ.get('ANNAPURNA_ENV_FILE') or Path(__file__).resolve().parent.parent/'.env')
    # Do not expand ${...}: API keys and secrets are literal data, never shell code.
    values=dotenv_values(path,interpolate=False) if path.is_file() else {}
    return {**{key:value for key,value in values.items() if value is not None},**os.environ}
