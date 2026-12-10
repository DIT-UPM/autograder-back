# SPDX-License-Identifier: AGPL-3.0-or-later
"""Organizations and their tokens from the environment."""
import pytest

from autograder.infrastructure.settings import (
    ConfigError,
    Settings,
    read_organizations,
    token_variable,
)


def test_each_organization_has_its_token_or_the_default():
    env = {"GITHUB_ORGANIZATIONS": "prog-2026, redes.lab ,Sistemas",
           "GITHUB_TOKEN_PROG_2026": "a", "GITHUB_TOKEN": "default"}
    with pytest.raises(ConfigError, match="not a GitHub organization name"):
        read_organizations(env)
    env["GITHUB_ORGANIZATIONS"] = "prog-2026, redes-lab ,Sistemas"
    assert read_organizations(env) == {"prog-2026": "a", "redes-lab": "default",
                                       "Sistemas": "default"}
    assert token_variable("redes-lab") == "GITHUB_TOKEN_REDES_LAB"


@pytest.mark.parametrize("env, error", [
    ({}, "GITHUB_ORGANIZATIONS is empty"),
    ({"GITHUB_ORGANIZATIONS": "a-b"}, "no token for a-b: set GITHUB_TOKEN_A_B or GITHUB_TOKEN"),
    ({"GITHUB_ORGANIZATIONS": "prog,PROG", "GITHUB_TOKEN": "t"}, "listed twice"),
])
def test_wrong_configurations(env, error):
    with pytest.raises(ConfigError, match=error):
        read_organizations(env)


def test_secrets_are_not_in_repr():
    settings = Settings(organizations={"prog": "ghp_secret"}, api_token="admin-secret",
                        database_url="postgresql://u:dbpass@h/db")
    shown = repr(settings)
    assert "ghp_secret" not in shown and "admin-secret" not in shown and "dbpass" not in shown
