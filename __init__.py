"""Vestel EVC04 client to interact with the charger web interface."""
from dataclasses import dataclass
import logging
from typing import Optional

import requests

from .core import (
    CurrentSelection,
    PhasesAndCurrent,
    PhasesSelection,
    get_phases_and_current_selection,
    login,
    query_main_page,
    set_phases_and_current,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class ECV04ClientConfig:
    """Dataclass for the configuration of the Vestel Charger."""

    host: str
    user: str
    password: str

    def __post_init__(self):
        """Post init method to ensure that the host has the correct format."""
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        if not self.host.endswith("/"):
            self.host += "/"


@dataclass
class VestelChargerClient:
    """Class to interact with the Vestel Charger."""

    config: ECV04ClientConfig
    cookies: Optional[requests.cookies.RequestsCookieJar] = None
    _last_state: Optional[PhasesAndCurrent] = None

    async def login(self):
        """Login to the Vestel Charger and store the session cookies."""
        self.cookies = await login(
            self.config.host, self.config.user, self.config.password
        )
        if self.cookies is None:
            # Proper logging should be added here
            _LOGGER.error("Login failed")
            return False
        return True

    async def get_phases_and_current(self) -> Optional[PhasesAndCurrent]:
        """Get the current phases and current setting from the charger."""
        html_content = await query_main_page(self.config.host, self.cookies)
        if html_content is None:
            await self.login()
            html_content = await query_main_page(self.config.host, self.cookies)
        self._last_state = get_phases_and_current_selection(html_content)
        return self._last_state

    async def get_current_state(self) -> Optional[PhasesAndCurrent]:
        """Return the last known state of the charger and try to update it if None."""
        if self._last_state is None:
            return await self.get_phases_and_current()
        return self._last_state

    async def set_phases_and_current(
        self,
        phases: Optional[PhasesSelection] = None,
        max_current: Optional[CurrentSelection] = None,
    ):
        """Set the charger's phases and current setting."""
        assert not (
            phases is None and max_current is None
        ), "Either phases or max_current must be set"

        if None in (phases, max_current):
            current_state = await self.get_current_state()
            assert current_state is not None, "Could not get current state"
            if phases is None:
                phases = current_state.num_phases
            if max_current is None:
                max_current = current_state.current

        # check if values are an enum instance, else wrap as enum instance
        if not isinstance(phases, PhasesSelection):
            phases = PhasesSelection(phases)
        if not isinstance(max_current, CurrentSelection):
            max_current = CurrentSelection(max_current)

        result = await set_phases_and_current(
            self.config.host, self.cookies, phases, max_current
        )

        if result is None:
            await self.login()
            result = await set_phases_and_current(
                self.config.host, self.cookies, phases, max_current
            )
            assert result is not None, "Setting the phases and current failed"

        return result



